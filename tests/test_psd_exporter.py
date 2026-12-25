import io
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from bin.psd_exporter import (
    PSDLayerSpec,
    export_card_side_to_psd_bytes,
    write_psd_bytes,
)
from bin.workspace_manager import WorkspaceManager


def _parse_psd_layer_names(psd_bytes: bytes):
    """Lightweight Photoshop PSD parser to verify header, DPI, layer count, and Unicode layer names."""
    assert psd_bytes[:4] == b"8BPS", "Missing 8BPS signature"
    version, _, channels, height, width, depth, color_mode = struct.unpack(">H6sHIIHH", psd_bytes[4:26])
    assert version == 1
    assert channels == 4
    assert depth == 8
    assert color_mode == 3  # RGB

    pos = 26
    # Color Mode Data
    color_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
    pos += 4 + color_len

    # Image Resources
    res_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
    res_end = pos + 4 + res_len
    pos += 4
    dpi_h = None
    while pos < res_end:
        sig = psd_bytes[pos:pos + 4]
        assert sig == b"8BIM", f"Bad resource signature {sig!r}"
        res_id = struct.unpack(">H", psd_bytes[pos + 4:pos + 6])[0]
        name_len = psd_bytes[pos + 6]
        name_padded = name_len + 1 + (1 if (name_len + 1) % 2 else 0)
        pos += 6 + name_padded
        data_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
        pos += 4
        if res_id == 0x03ED:
            h_res_fixed = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
            dpi_h = h_res_fixed / 65536.0
        pos += data_len + (data_len % 2)
    pos = res_end

    # Layer and Mask Information
    lm_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
    pos += 4
    layer_info_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
    pos += 4
    layer_count = abs(struct.unpack(">h", psd_bytes[pos:pos + 2])[0])
    pos += 2

    layers = []
    for _ in range(layer_count):
        top, left, bottom, right, ch_count = struct.unpack(">iiiiH", psd_bytes[pos:pos + 18])
        pos += 18
        pos += ch_count * 6
        blend_sig = psd_bytes[pos:pos + 4]
        assert blend_sig == b"8BIM"
        pos += 12  # 8BIM + blend(4) + opacity(1) + clipping(1) + flags(1) + filler(1)
        extra_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
        pos += 4
        extra_end = pos + extra_len
        mask_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
        pos += 4 + mask_len
        ranges_len = struct.unpack(">I", psd_bytes[pos:pos + 4])[0]
        pos += 4 + ranges_len
        pascal_len = psd_bytes[pos]
        pascal_total = 1 + pascal_len
        pascal_pad = (4 - (pascal_total % 4)) % 4
        pascal_name = psd_bytes[pos + 1:pos + 1 + pascal_len].decode("ascii", errors="replace")
        pos += pascal_total + pascal_pad

        unicode_name = None
        lsct_type = None
        while pos + 12 <= extra_end:
            sig = psd_bytes[pos:pos + 4]
            if sig != b"8BIM":
                break
            key = psd_bytes[pos + 4:pos + 8]
            blk_len = struct.unpack(">I", psd_bytes[pos + 8:pos + 12])[0]
            pos += 12
            blk_data = psd_bytes[pos:pos + blk_len]
            if key == b"luni" and len(blk_data) >= 4:
                char_count = struct.unpack(">I", blk_data[:4])[0]
                unicode_name = blk_data[4:4 + char_count * 2].decode("utf-16-be")
            elif key == b"lsct" and len(blk_data) >= 4:
                lsct_type = struct.unpack(">I", blk_data[:4])[0]
            pos += blk_len + (blk_len % 2)

        pos = extra_end
        layers.append({
            "name": unicode_name or pascal_name,
            "bbox": (left, top, right, bottom),
            "lsct": lsct_type,
        })

    return {
        "width": width,
        "height": height,
        "dpi": dpi_h,
        "layers": layers,
    }


class PsdExporterTest(unittest.TestCase):
    def test_write_psd_bytes_structure_and_pillow_readback(self):
        bg = Image.new("RGBA", (120, 80), (40, 60, 80, 255))
        overlay = Image.new("RGBA", (120, 80), (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle((20, 15, 90, 65), fill=(220, 40, 40, 255))

        psd_bytes = write_psd_bytes(
            120,
            80,
            [
                PSDLayerSpec("背景插画", bg),
                PSDLayerSpec("</Layer group>", divider_type=3),
                PSDLayerSpec("卡名与副标题", overlay),
                PSDLayerSpec("文字与图标", divider_type=1),
            ],
            dpi=300,
        )

        meta = _parse_psd_layer_names(psd_bytes)
        self.assertEqual((meta["width"], meta["height"]), (120, 80))
        self.assertAlmostEqual(meta["dpi"], 300.0, places=2)
        names = [layer["name"] for layer in meta["layers"]]
        self.assertEqual(names, ["背景插画", "</Layer group>", "卡名与副标题", "文字与图标"])
        self.assertEqual(meta["layers"][1]["lsct"], 3)
        self.assertEqual(meta["layers"][3]["lsct"], 1)

        # Pillow should open and decode the flattened composite accurately
        with Image.open(io.BytesIO(psd_bytes)) as opened:
            self.assertEqual(opened.size, (120, 80))
            rgba = opened.convert("RGBA")
            self.assertEqual(rgba.getpixel((5, 5)), (40, 60, 80, 255))
            self.assertEqual(rgba.getpixel((50, 40)), (220, 40, 40, 255))

    def test_export_asset_and_double_sided_card_to_layered_psd(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            wm = WorkspaceManager(tmpdir)

            # 1. Single-sided asset with default player back -> should export 1 PSD (skipping default back)
            asset_card = {
                "version": "2.0",
                "type": "支援卡",
                "name": "测试手电筒",
                "class": "中立",
                "cost": 2,
                "traits": ["道具", "工具"],
                "body": "使用（3补给）。\n<动作> 消耗1补给：调查。",
                "flavor": "一道划破迷雾的光束。",
                "illustrator": "Test Artist",
                "card_number": "1",
                "back": {"type": "玩家卡背"},
            }
            res_asset = wm.save_card_image_enhanced(asset_card, "test_asset", export_format="PSD")
            self.assertEqual(len(res_asset["saved_files"]), 1)
            self.assertTrue(res_asset["front_url"].endswith("test_asset.psd"))
            self.assertIsNone(res_asset["back_url"])

            asset_psd_path = Path(tmpdir) / res_asset["front_url"]
            asset_bytes = asset_psd_path.read_bytes()
            asset_meta = _parse_psd_layer_names(asset_bytes)
            layer_names = [l["name"] for l in asset_meta["layers"]]
            self.assertIn("卡框底板", layer_names)
            self.assertIn("文字与图标", layer_names)
            self.assertIn("卡名与副标题", layer_names)
            self.assertIn("正文与风味", layer_names)
            with Image.open(asset_psd_path) as img:
                self.assertEqual(img.size, (asset_meta["width"], asset_meta["height"]))

            # 2. Double-sided investigator -> should export both front & back PSDs
            inv_card = {
                "version": "2.0",
                "type": "调查员",
                "name": "测试调查员",
                "subtitle": "神秘学者",
                "class": "潜修者",
                "health": 6,
                "horror": 8,
                "attribute": [5, 2, 3, 2],
                "traits": ["巫师"],
                "body": "<免费> 测试调查员能力。",
                "flavor": "“魔术不过是障眼法。”",
                "back": {
                    "type": "调查员背面",
                    "name": "测试调查员",
                    "subtitle": "神秘学者",
                    "class": "潜修者",
                    "card_back": {
                        "size": 30,
                        "option": ["潜修者卡牌等级0-5", "中立卡牌等级0-5"],
                        "requirement": ["测试专属卡"],
                        "story": "一段测试背景故事。",
                    },
                },
            }
            res_inv = wm.save_card_image_enhanced(inv_card, "test_inv", export_format="PSD")
            self.assertEqual(len(res_inv["saved_files"]), 2)
            self.assertTrue(res_inv["front_url"].endswith("test_inv_front.psd"))
            self.assertTrue(res_inv["back_url"].endswith("test_inv_back.psd"))

            for rel in (res_inv["front_url"], res_inv["back_url"]):
                p = Path(tmpdir) / rel
                meta = _parse_psd_layer_names(p.read_bytes())
                self.assertGreaterEqual(len(meta["layers"]), 2)
                with Image.open(p) as img:
                    self.assertEqual(img.size, (meta["width"], meta["height"]))

            # 3. Advanced export_card_with_params with format='PSD'
            card_file = Path(tmpdir) / "inv.card"
            card_file.write_text(json.dumps(inv_card, ensure_ascii=False), encoding="utf-8")
            ok = wm.export_card_with_params("inv.card", "adv_inv", {"format": "PSD", "dpi": 600})
            self.assertTrue(ok)
            front_adv = Path(tmpdir) / "export" / "adv_inv_a.psd"
            back_adv = Path(tmpdir) / "export" / "adv_inv_b.psd"
            self.assertTrue(front_adv.exists())
            self.assertTrue(back_adv.exists())
            adv_meta = _parse_psd_layer_names(front_adv.read_bytes())
            self.assertAlmostEqual(adv_meta["dpi"], 600.0, places=2)


if __name__ == "__main__":
    unittest.main()

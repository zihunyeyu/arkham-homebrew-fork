import json
import os
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from ExportHelper import ExportHelper
from bin.incremental_export import DEFAULT_BACK_TYPES
from bin.pnp_exporter import PNPExporter
from bin.standard_export import has_custom_back
from bin.workspace_manager import WorkspaceManager


def _make_card_obj(size=(739, 1049), color=(20, 40, 80, 255)):
    img = Image.new("RGBA", size, color)
    obj = types.SimpleNamespace(image=img)
    return obj


class TestSkipDefaultCardbackExport(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.ws_path = self.tmpdir.name
        self.wm = WorkspaceManager.__new__(WorkspaceManager)
        self.wm.workspace_path = self.ws_path
        self.wm._export_helper = None
        self.wm.config = {}

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_standard_export_has_custom_back(self):
        for back_type in DEFAULT_BACK_TYPES:
            self.assertFalse(has_custom_back({"version": "2.0", "back": {"type": back_type}}))
        self.assertFalse(has_custom_back({"version": "2.0", "back": {}}))
        self.assertFalse(has_custom_back({"version": "2.0"}))
        self.assertTrue(has_custom_back({"version": "2.0", "back": {"type": "调查员背面"}}))
        self.assertTrue(has_custom_back({"version": "2.0", "back": {"type": "支援卡"}}))

    def test_save_card_image_enhanced_skips_default_backs_single_mode(self):
        for back_type in list(DEFAULT_BACK_TYPES) + [""]:
            card_data = {
                "version": "2.0",
                "type": "支援卡",
                "name": "测试支援",
                "back": {"type": back_type} if back_type else {},
            }
            fname = f"card_{back_type or 'empty'}"
            with patch.object(self.wm, "generate_card_image", return_value=_make_card_obj()) as mock_front, \
                 patch.object(self.wm, "generate_double_sided_card_image") as mock_double:
                res = self.wm.save_card_image_enhanced(
                    card_data, fname, export_format="JPG", quality=90, rotate_landscape=False
                )
            mock_front.assert_called_once()
            mock_double.assert_not_called()
            self.assertEqual(res["saved_files"], [f"{fname}.jpg"])
            self.assertEqual(res["front_url"], f"{fname}.jpg")
            self.assertEqual(res["original_front_url"], f"{fname}.jpg")
            self.assertIsNone(res["back_url"])
            self.assertIsNone(res["original_back_url"])
            self.assertIsNone(res["front_thumbnail_url"])
            self.assertIsNone(res["back_thumbnail_url"])
            self.assertTrue(os.path.exists(os.path.join(self.ws_path, f"{fname}.jpg")))

    def test_save_card_image_enhanced_skips_default_backs_rotate_mode(self):
        card_data = {
            "version": "2.0",
            "type": "调查员",
            "name": "横向测试",
            "back": {"type": "玩家卡背"},
        }
        with patch.object(self.wm, "generate_card_image", return_value=_make_card_obj((1049, 739))), \
             patch.object(self.wm, "generate_double_sided_card_image") as mock_double, \
             patch.object(self.wm, "_generate_thumbnail", return_value=_make_card_obj((200, 140))):
            res = self.wm.save_card_image_enhanced(
                card_data, "land_card", parent_path=".cards/pkg", export_format="JPG", quality=90, rotate_landscape=True
            )
        mock_double.assert_not_called()
        self.assertIsNotNone(res["front_url"])
        self.assertIsNotNone(res["original_front_url"])
        self.assertIsNotNone(res["front_thumbnail_url"])
        self.assertIsNone(res["back_url"])
        self.assertIsNone(res["original_back_url"])
        self.assertIsNone(res["back_thumbnail_url"])
        self.assertTrue(all("_back" not in p for p in res["saved_files"]))

    def test_save_card_image_enhanced_keeps_custom_back(self):
        card_data = {
            "version": "2.0",
            "type": "调查员",
            "name": "双面调查员",
            "back": {"type": "调查员背面", "name": "双面调查员"},
        }
        double_res = {
            "front": _make_card_obj((1049, 739)),
            "back": _make_card_obj((1049, 739), (80, 20, 40, 255)),
        }
        with patch.object(self.wm, "generate_double_sided_card_image", return_value=double_res) as mock_double:
            res = self.wm.save_card_image_enhanced(
                card_data, "inv", export_format="JPG", quality=90, rotate_landscape=False
            )
        mock_double.assert_called_once()
        self.assertEqual(res["front_url"], "inv_front.jpg")
        self.assertEqual(res["back_url"], "inv_back.jpg")
        self.assertEqual(len(res["saved_files"]), 2)

    def test_export_card_auto_skip_flag(self):
        helper = ExportHelper.__new__(ExportHelper)
        helper.workspace_manager = MagicMock()
        front_img = Image.new("RGB", (739, 1049), (10, 20, 30))
        back_img = Image.new("RGB", (739, 1049), (30, 20, 10))
        helper.export_card = MagicMock(return_value=front_img)
        helper.export_double_sided_card = MagicMock(return_value={"front": front_img, "back": back_img})

        for back_type in DEFAULT_BACK_TYPES:
            card_data = {"version": "2.0", "type": "支援卡", "back": {"type": back_type}}
            # skip_default_back=True -> single Image
            out_skip = helper.export_card_auto("a.card", card_data, skip_default_back=True)
            self.assertIsInstance(out_skip, Image.Image)
            # skip_default_back=False (default, for PNP PDF) -> dict with front & back
            out_full = helper.export_card_auto("a.card", card_data, skip_default_back=False)
            self.assertIsInstance(out_full, dict)
            self.assertIn("front", out_full)
            self.assertIn("back", out_full)

        custom_card = {"version": "2.0", "type": "调查员", "back": {"type": "调查员背面"}}
        out_custom = helper.export_card_auto("b.card", custom_card, skip_default_back=True)
        self.assertIsInstance(out_custom, dict)
        self.assertIn("front", out_custom)
        self.assertIn("back", out_custom)

    def test_export_card_with_params_skips_b_file_for_default_back(self):
        default_card_path = os.path.join(self.ws_path, "asset.card")
        with open(default_card_path, "w", encoding="utf-8") as f:
            json.dump({"version": "2.0", "type": "支援卡", "back": {"type": "玩家卡背"}}, f)
        custom_card_path = os.path.join(self.ws_path, "inv.card")
        with open(custom_card_path, "w", encoding="utf-8") as f:
            json.dump({"version": "2.0", "type": "调查员", "back": {"type": "调查员背面"}}, f)

        front_img = Image.new("RGB", (100, 140), (10, 20, 30))
        back_img = Image.new("RGB", (100, 140), (30, 20, 10))
        params = {
            "format": "PNG",
            "dpi": 300,
            "bleed": 0,
            "size": "63.5mm × 88.9mm (2.5″ × 3.5″)",
        }

        with patch("ExportHelper.ExportHelper.export_card", return_value=front_img), \
             patch("ExportHelper.ExportHelper.export_double_sided_card", return_value={"front": front_img, "back": back_img}):
            ok1 = self.wm.export_card_with_params("asset.card", "out_asset", params)
            ok2 = self.wm.export_card_with_params("inv.card", "out_inv", params)

        self.assertTrue(ok1)
        self.assertTrue(ok2)
        export_dir = os.path.join(self.ws_path, "export")
        self.assertTrue(os.path.exists(os.path.join(export_dir, "out_asset.png")))
        self.assertFalse(os.path.exists(os.path.join(export_dir, "out_asset_a.png")))
        self.assertFalse(os.path.exists(os.path.join(export_dir, "out_asset_b.png")))
        self.assertTrue(os.path.exists(os.path.join(export_dir, "out_inv_a.png")))
        self.assertTrue(os.path.exists(os.path.join(export_dir, "out_inv_b.png")))

    def test_pnp_exporter_images_mode_skips_default_back(self):
        exporter = PNPExporter.__new__(PNPExporter)
        exporter.export_params = {"prefix": "P_"}
        exporter.workspace_manager = self.wm
        exporter.logs = []
        exporter.log_callback = None
        exporter.encounter_group_mode = "range"
        exporter.export_helper = MagicMock()

        def fake_read(filename):
            if filename == "default.card":
                return {"version": "2.0", "type": "支援卡", "name": "默认卡", "card_number": "1", "back": {"type": "遭遇卡背"}}
            return {"version": "2.0", "type": "调查员", "name": "双面卡", "card_number": "2", "back": {"type": "调查员背面"}}

        def fake_export_auto(filename, card_data, skip_default_back=False):
            f_img = Image.new("RGB", (100, 140), (1, 2, 3))
            b_img = Image.new("RGB", (100, 140), (4, 5, 6))
            if filename == "default.card" and skip_default_back:
                return f_img
            return {"front": f_img, "back": b_img}

        exporter._read_card_json = fake_read
        exporter.card_reader = fake_read
        exporter.export_helper.export_card_auto.side_effect = fake_export_auto

        temp_dir = os.path.join(self.ws_path, "tmp")
        os.makedirs(temp_dir, exist_ok=True)
        out_dir = os.path.join(self.ws_path, "pnp_out")
        os.makedirs(out_dir, exist_ok=True)
        exporter._create_export_directory = lambda _name: out_dir

        cards = [
            {"filename": "default.card", "quantity": 1, "name": "默认卡"},
            {"filename": "custom.card", "quantity": 1, "name": "双面卡"},
        ]

        exported_images = exporter._export_card_images(cards, temp_dir, skip_default_back=True)
        self.assertEqual(len(exported_images), 2)
        self.assertIsNone(exported_images[0]["back_path"])
        self.assertFalse(exported_images[0]["is_double_sided"])
        self.assertIsNotNone(exported_images[1]["back_path"])
        self.assertTrue(exported_images[1]["is_double_sided"])

        exporter._export_images_mode(exported_images, "test_pack")
        files = sorted(os.listdir(out_dir))
        self.assertEqual(
            files,
            ["P_000101_front_1.png", "P_000201_back_1.png", "P_000201_front_1.png"],
        )

        # PDF mode passes skip_default_back=False and still gets both sides
        exported_pdf = exporter._export_card_images(cards[:1], temp_dir, skip_default_back=False)
        self.assertEqual(len(exported_pdf), 1)
        self.assertIsNotNone(exported_pdf[0]["back_path"])
        self.assertTrue(exported_pdf[0]["is_double_sided"])


if __name__ == "__main__":
    unittest.main()

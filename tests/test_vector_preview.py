import tempfile
import unittest
from pathlib import Path

from bin.vector_preview import build_vector_preview
from bin.workspace_manager import WorkspaceManager

SAMPLE_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M50 5 L90 50 L50 95 L10 50 Z" fill="#ffffff"/>
</svg>"""


class VectorPreviewTest(unittest.TestCase):
    def test_build_vector_preview_splits_text_fonts_and_svg_icons(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "icons").mkdir()
            (ws / "icons" / "enc.svg").write_bytes(SAMPLE_SVG)
            (ws / "set.svg").write_bytes(SAMPLE_SVG)

            wm = WorkspaceManager(tmpdir)
            wm.config["encounter_groups_dir"] = "icons"
            wm.config["footer_icon_dir"] = "set.svg"

            card_json = {
                "version": "2.0",
                "type": "诡计卡",
                "name": "矢量预览测试",
                "traits": ["恐怖"],
                "body": "显现 — 测试浏览器原生 SVG 矢量文字与矢量图标预览。",
                "encounter_group": "enc",
                "card_number": "7",
                "illustrator": "Tester",
                "back": {"type": "遭遇卡背"},
            }

            card = wm.generate_card_image(card_json, False)
            vp = build_vector_preview(wm, card, card_json)
            self.assertIsNotNone(vp)
            self.assertTrue(vp["base_image"].startswith("data:image/jpeg;base64,"))
            self.assertEqual((vp["width"], vp["height"]), card.image.size)
            self.assertGreaterEqual(len(vp["fonts"]), 2)
            self.assertTrue(all(f["url"].startswith("/api/font-file/") for f in vp["fonts"]))
            self.assertGreater(len(vp["text_items"]), 10)
            self.assertEqual(len(vp["svg_icons"]), 2)
            self.assertTrue(all(ic["data_uri"].startswith("data:image/svg+xml;base64,") for ic in vp["svg_icons"]))


if __name__ == "__main__":
    unittest.main()

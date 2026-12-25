import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from reportlab.pdfgen import canvas as rl_canvas

from ExportHelper import ExportHelper
from bin.card_icons import render_svg_image, svg_png_at_size
from bin.pdf_vector_svg import draw_svg_icon_on_canvas
from bin.pdf_vector_text import draw_vector_text_on_canvas
from bin.workspace_manager import WorkspaceManager

SAMPLE_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M50 5 L90 50 L50 95 L10 50 Z" fill="#112233"/>
  <circle cx="50" cy="50" r="16" fill="#ffffff"/>
</svg>"""

GRADIENT_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <defs><linearGradient id="g"><stop offset="0%" stop-color="#000"/><stop offset="100%" stop-color="#fff"/></linearGradient></defs>
  <rect width="100" height="100" fill="url(#g)"/>
</svg>"""


class PdfVectorSvgTest(unittest.TestCase):
    def test_direct_size_rasterization_and_invert(self):
        png_small = svg_png_at_size(SAMPLE_SVG, 27, 27, False)
        with Image.open(io.BytesIO(png_small)) as im:
            self.assertEqual(im.size, (27, 27))
            self.assertIsNotNone(im.getbbox())

        img_hi = render_svg_image(SAMPLE_SVG, 120, 120, invert=True)
        self.assertEqual(img_hi.size, (120, 120))
        self.assertEqual(img_hi.info.get("svg_source"), SAMPLE_SVG)
        # Center circle was white (#ffffff), after invert should be black (#000000)
        r, g, b, a = img_hi.getpixel((60, 60))
        self.assertGreater(a, 200)
        self.assertLess(r, 15)

    def test_draw_svg_icon_on_canvas_native_vector_paths(self):
        buf = io.BytesIO()
        c = rl_canvas.Canvas(buf, pagesize=(200, 200), pageCompression=0)
        ok = draw_svg_icon_on_canvas(c, SAMPLE_SVG, 20, 20, 40, 40, invert=False)
        self.assertTrue(ok)
        # Gradient SVG should return False so caller falls back to high-DPI raster
        ok_grad = draw_svg_icon_on_canvas(c, GRADIENT_SVG, 80, 20, 40, 40, invert=False)
        self.assertFalse(ok_grad)
        c.showPage()
        c.save()
        pdf_bytes = buf.getvalue()
        # Native PDF vector drawing emits move/line/curve/fill operators
        self.assertIn(b" m ", pdf_bytes)
        self.assertIn(b" l ", pdf_bytes)

    def test_end_to_end_card_high_dpi_and_pdf_vector_svg_icons(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ws = Path(tmpdir)
            (ws / "icons").mkdir()
            (ws / "icons" / "test_enc.svg").write_bytes(SAMPLE_SVG)
            (ws / "set_icon.svg").write_bytes(SAMPLE_SVG)

            wm = WorkspaceManager(tmpdir)
            wm.config["encounter_groups_dir"] = "icons"
            wm.config["footer_icon_dir"] = "set_icon.svg"

            card_json = {
                "version": "2.0",
                "type": "诡计卡",
                "name": "测试矢量图标诡计",
                "traits": ["恐怖"],
                "body": "显现 — 测试遭遇组图标与页脚图标矢量化。",
                "encounter_group": "test_enc",
                "encounter_group_number": "1/2",
                "card_number": "10",
                "illustrator": "Tester",
                "back": {"type": "遭遇卡背"},
            }
            card_file = ws / "test_svg.card"
            card_file.write_text(json.dumps(card_json, ensure_ascii=False), encoding="utf-8")

            rendered = wm.generate_card_image(card_json, False)
            self.assertGreaterEqual(len(rendered.vector_svg_icons), 2)
            kinds = {ic["kind"] for ic in rendered.vector_svg_icons}
            self.assertEqual(kinds, {"encounter", "footer"})

            # skip_svg_icons=True skips baking SVG icons into base card_map
            base_skipped = wm.generate_card_image(card_json, True, skip_svg_icons=True)
            self.assertEqual(len(base_skipped.vector_svg_icons), 0)

            # High-DPI ExportHelper PNG + PDF vector payload
            helper = ExportHelper({"dpi": 600, "bleed": 2, "format": "PNG"}, wm)
            out_vec = helper.export_card("test_svg.card", return_vector_text=True)
            payload = out_vec["vector_text"]
            self.assertEqual(len(payload["svg_icons"]), 2)

            # Render vector payload onto an uncompressed PDF canvas and verify vector ops
            pdf_buf = io.BytesIO()
            c = rl_canvas.Canvas(pdf_buf, pagesize=(300, 400), pageCompression=0)
            drawn = draw_vector_text_on_canvas(c, payload, 20, 20, 180, 250)
            c.showPage()
            c.save()
            self.assertGreater(drawn, 2)
            self.assertIn(b" m ", pdf_buf.getvalue())


if __name__ == "__main__":
    unittest.main()

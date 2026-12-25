import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from reportlab.pdfgen import canvas

from bin.pdf_vector_text import (
    draw_vector_text_on_canvas,
    register_pdf_ttf_font,
    split_vector_and_raster_items,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeFontManager:
    def __init__(self, mapping):
        self._mapping = mapping

    def get_font_path(self, name):
        return self._mapping.get(name)


class TestPdfVectorText(unittest.TestCase):
    def test_register_ttf_and_reject_otf(self):
        ttf_path = str(REPO_ROOT / "fonts" / "simfang.ttf")
        otf_path = str(REPO_ROOT / "fonts" / "ArnoPro-BoldDisplay.otf")

        font_name = register_pdf_ttf_font(ttf_path)
        self.assertIsNotNone(font_name)
        self.assertEqual(font_name, register_pdf_ttf_font(ttf_path))

        self.assertIsNone(register_pdf_ttf_font(otf_path))
        self.assertIsNone(register_pdf_ttf_font("/nonexistent/font.ttf"))

    def test_split_vector_and_raster_items(self):
        fm = _FakeFontManager({
            "simfang": str(REPO_ROOT / "fonts" / "simfang.ttf"),
            "otf_font": str(REPO_ROOT / "fonts" / "ArnoPro-BoldDisplay.otf"),
        })
        layer = [
            {"text": "普通矢量文字", "font": "simfang", "x": 10, "y": 20, "font_size": 24},
            {"text": "带描边矢量", "font": "simfang", "x": 10, "y": 50, "font_size": 24, "border_width": 2},
            {"text": "复杂特效回退", "font": "simfang", "x": 10, "y": 80, "font_size": 24, "effects": [{"type": "glow"}]},
            {"text": "OTF回退", "font": "otf_font", "x": 10, "y": 110, "font_size": 24},
            {"type": "image", "image": object(), "x": 0, "y": 0, "width": 20, "height": 20},
        ]
        vec, ras = split_vector_and_raster_items(layer, fm)
        self.assertEqual([i["text"] for i in vec], ["普通矢量文字", "带描边矢量"])
        self.assertEqual(len(ras), 3)

    def test_draw_vector_text_embeds_ttf_and_rotations(self):
        ttf_path = str(REPO_ROOT / "fonts" / "simfang.ttf")
        pdf_font = register_pdf_ttf_font(ttf_path)
        self.assertIsNotNone(pdf_font)

        payload = {
            "width_px": 1049,
            "height_px": 739,
            "items": [
                {
                    "text": "戴克斯特·德雷克",
                    "pdf_font": pdf_font,
                    "font_path": ttf_path,
                    "x_px": 120.0,
                    "y_baseline_px": 60.0,
                    "font_size_px": 42.0,
                    "horiz_scale_pct": 100.0,
                    "rgb": (20, 20, 20),
                    "opacity": 1.0,
                    "border_width_px": 1.5,
                    "border_rgb": (255, 255, 255),
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = os.path.join(tmp, "vec.pdf")
            c = canvas.Canvas(pdf_path, pagesize=(200, 300))
            self.assertEqual(draw_vector_text_on_canvas(c, payload, 0, 0, 200, 300, rotation_deg=90), 1)
            c.showPage()
            self.assertEqual(draw_vector_text_on_canvas(c, payload, 0, 0, 200, 300, rotation_deg=-90), 1)
            c.showPage()
            c.save()

            fonts_out = subprocess.check_output(["pdffonts", pdf_path], text=True)
            self.assertIn("TrueType", fonts_out)
            text_out = subprocess.check_output(["pdftotext", pdf_path, "-"], text=True)
            self.assertIn("戴克斯特", text_out)


if __name__ == "__main__":
    unittest.main()

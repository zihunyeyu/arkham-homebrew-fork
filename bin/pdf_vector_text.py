"""PDF vector text helpers for PNP export.

Splits text_layer_metadata into:
  - vectorizable TrueType text items (rendered directly onto the ReportLab PDF
    canvas with embedded subsetted TTF fonts so zooming stays razor-sharp)
  - raster fallback items (inline images, CFF/OTF fonts unsupported by ReportLab
    TTFont, or items with complex PIL-only EnhancedDraw effects)
"""

from __future__ import annotations

import hashlib
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

_FONT_REG_LOCK = threading.Lock()
_REGISTERED_TTF_CACHE: Dict[str, Optional[str]] = {}


def register_pdf_ttf_font(font_path: Optional[str]) -> Optional[str]:
    """Register a TrueType font with ReportLab once and return its PDF font name.

    Returns None for missing files or unsupported font formats (e.g. CFF .otf).
    """
    if not font_path or not isinstance(font_path, str):
        return None
    abs_path = os.path.abspath(font_path)
    with _FONT_REG_LOCK:
        if abs_path in _REGISTERED_TTF_CACHE:
            return _REGISTERED_TTF_CACHE[abs_path]

        if not os.path.isfile(abs_path):
            _REGISTERED_TTF_CACHE[abs_path] = None
            return None

        digest = hashlib.sha1(abs_path.encode("utf-8")).hexdigest()[:12]
        pdf_font_name = f"ah_ttf_{digest}"
        try:
            pdfmetrics.registerFont(TTFont(pdf_font_name, abs_path))
            _REGISTERED_TTF_CACHE[abs_path] = pdf_font_name
            return pdf_font_name
        except Exception:
            _REGISTERED_TTF_CACHE[abs_path] = None
            return None


def split_vector_and_raster_items(
    text_layer: Optional[List[Dict[str, Any]]],
    font_manager: Any,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Partition text_layer_metadata into (vector_items, raster_items).

    Each returned item in vector_items is a shallow copy with `_pdf_font` and
    `_font_path` attached.
    """
    vector_items: List[Dict[str, Any]] = []
    raster_items: List[Dict[str, Any]] = []

    if not text_layer:
        return vector_items, raster_items

    for item in text_layer:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "image":
            raster_items.append(item)
            continue

        text = item.get("text", "")
        if not isinstance(text, str) or not text:
            continue

        # Complex PIL-only effects (glow, shadow, multi-stroke) stay rasterized
        effects = item.get("effects")
        if isinstance(effects, list) and len(effects) > 0:
            raster_items.append(item)
            continue

        font_name = item.get("font", "default")
        font_path = None
        if font_manager is not None and hasattr(font_manager, "get_font_path"):
            try:
                font_path = font_manager.get_font_path(font_name)
            except Exception:
                font_path = None

        pdf_font = register_pdf_ttf_font(font_path)
        if not pdf_font:
            raster_items.append(item)
            continue

        vec_item = dict(item)
        vec_item["_pdf_font"] = pdf_font
        vec_item["_font_path"] = font_path
        vector_items.append(vec_item)

    return vector_items, raster_items


def draw_vector_text_on_canvas(
    c: Any,
    payload: Optional[Dict[str, Any]],
    draw_x_pt: float,
    draw_y_pt: float,
    draw_w_pt: float,
    draw_h_pt: float,
    rotation_deg: int = 0,
) -> int:
    """Draw a prepared vector text payload onto a ReportLab canvas.

    Args:
        c: ReportLab Canvas.
        payload: Dict produced by ExportHelper (`width_px`, `height_px`, `items`).
        draw_x_pt, draw_y_pt: Bottom-left of the drawn card image on the PDF page (in pt).
        draw_w_pt, draw_h_pt: Width and height of the drawn card image on the PDF page (in pt).
        rotation_deg: 0 for upright portrait, 90 for landscape front (PIL rotate(90)),
            -90 for landscape back (PIL rotate(-90)).

    Returns:
        Number of vector text items drawn.
    """
    if not payload or not isinstance(payload, dict):
        return 0
    items = payload.get("items") or []
    svg_icons = payload.get("svg_icons") or []
    if not items and not svg_icons:
        return 0

    width_px = float(payload.get("width_px") or 0)
    height_px = float(payload.get("height_px") or 0)
    if width_px <= 0 or height_px <= 0:
        return 0

    c.saveState()
    try:
        if rotation_deg == 90:
            c.translate(draw_x_pt + draw_w_pt, draw_y_pt)
            c.rotate(90)
            orig_w_pt = draw_h_pt
            orig_h_pt = draw_w_pt
        elif rotation_deg == -90:
            c.translate(draw_x_pt, draw_y_pt + draw_h_pt)
            c.rotate(-90)
            orig_w_pt = draw_h_pt
            orig_h_pt = draw_w_pt
        else:
            c.translate(draw_x_pt, draw_y_pt)
            orig_w_pt = draw_w_pt
            orig_h_pt = draw_h_pt

        pt_per_px_x = orig_w_pt / width_px
        pt_per_px_y = orig_h_pt / height_px

        drawn = 0
        for item in items:
            pdf_font = item.get("pdf_font")
            if not pdf_font:
                font_path = item.get("font_path")
                pdf_font = register_pdf_ttf_font(font_path)
            if not pdf_font:
                continue

            text = item.get("text", "")
            if not text:
                continue

            x_px = float(item.get("x_px", 0.0))
            y_baseline_px = float(item.get("y_baseline_px", 0.0))
            font_size_px = float(item.get("font_size_px", 12.0))
            if font_size_px <= 0:
                continue

            pdf_x = x_px * pt_per_px_x
            pdf_y = (height_px - y_baseline_px) * pt_per_px_y
            font_size_pt = font_size_px * pt_per_px_y
            horiz_scale = float(item.get("horiz_scale_pct", 100.0))

            r, g, b = item.get("rgb", (0, 0, 0))
            opacity = float(item.get("opacity", 1.0))
            border_width_px = float(item.get("border_width_px", 0.0))
            br, bg, bb = item.get("border_rgb", (255, 255, 255))

            c.saveState()
            try:
                if opacity < 1.0:
                    if hasattr(c, "setFillAlpha"):
                        c.setFillAlpha(opacity)
                    if hasattr(c, "setStrokeAlpha"):
                        c.setStrokeAlpha(opacity)

                if border_width_px > 0:
                    c.saveState()
                    try:
                        c.setStrokeColorRGB(br / 255.0, bg / 255.0, bb / 255.0)
                        c.setLineWidth(border_width_px * 2.0 * pt_per_px_y)
                        c.setLineJoin(1)  # round join avoids spiky corners on CJK strokes
                        stroke_obj = c.beginText(pdf_x, pdf_y)
                        stroke_obj.setFont(pdf_font, font_size_pt)
                        if abs(horiz_scale - 100.0) > 0.05:
                            stroke_obj.setHorizScale(horiz_scale)
                        stroke_obj.setStrokeColorRGB(br / 255.0, bg / 255.0, bb / 255.0)
                        stroke_obj.setTextRenderMode(1)  # stroke only
                        stroke_obj.textOut(text)
                        c.drawText(stroke_obj)
                    finally:
                        c.restoreState()

                c.setFillColorRGB(r / 255.0, g / 255.0, b / 255.0)
                text_obj = c.beginText(pdf_x, pdf_y)
                text_obj.setFont(pdf_font, font_size_pt)
                if abs(horiz_scale - 100.0) > 0.05:
                    text_obj.setHorizScale(horiz_scale)
                text_obj.setFillColorRGB(r / 255.0, g / 255.0, b / 255.0)
                text_obj.textOut(text)
                c.drawText(text_obj)
                drawn += 1
            finally:
                c.restoreState()

        # 绘制原生 PDF 矢量 SVG 图标（遭遇组图标 / 页脚 set icon）
        if svg_icons:
            from bin.pdf_vector_svg import draw_svg_icon_on_canvas
            from bin.card_icons import render_svg_image
            from reportlab.lib.utils import ImageReader
            import io

            for icon in svg_icons:
                svg_source = icon.get("svg_source")
                if not svg_source:
                    continue
                ix_pt = float(icon.get("x_px", 0.0)) * pt_per_px_x
                iy_top_px = float(icon.get("y_px", 0.0))
                iw_pt = float(icon.get("width_px", 0.0)) * pt_per_px_x
                ih_pt = float(icon.get("height_px", 0.0)) * pt_per_px_y
                iy_bottom_pt = orig_h_pt - (iy_top_px + float(icon.get("height_px", 0.0))) * pt_per_px_y
                inv = bool(icon.get("invert", False))

                ok = draw_svg_icon_on_canvas(c, svg_source, ix_pt, iy_bottom_pt, iw_pt, ih_pt, invert=inv)
                if not ok:
                    # 含渐变/蒙版等复杂 SVG 优雅降级为 1200 DPI 超清光栅图
                    hi_w = max(256, int(round(iw_pt * (1200.0 / 72.0))))
                    hi_h = max(256, int(round(ih_pt * (1200.0 / 72.0))))
                    hi_img = render_svg_image(svg_source, hi_w, hi_h, invert=inv)
                    buf = io.BytesIO()
                    hi_img.save(buf, format="PNG")
                    buf.seek(0)
                    c.drawImage(ImageReader(buf), ix_pt, iy_bottom_pt, width=iw_pt, height=ih_pt, mask="auto")
                drawn += 1

        return drawn
    finally:
        c.restoreState()

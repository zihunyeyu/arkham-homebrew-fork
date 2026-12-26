"""Native browser SVG vector preview builder.

Splits a rendered Card into:
  - `base_image`: clean raster card background (artwork + frame + any raster-only
    inline images / complex PIL glow/shadow effects, WITHOUT vector text or SVG icons)
  - `fonts`: deduplicated list of `@font-face` descriptors served via `/api/font-file/<name>`
  - `text_items`: exact per-glyph SVG `<text>` descriptors with Pillow-matched baseline Y
  - `svg_icons`: native SVG markup for encounter & footer set icons

This allows the web preview to render 100% native vector text and native vector SVG
icons on top of the raster card frame so zooming to any magnification stays razor-sharp.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
from copy import deepcopy
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

from bin.psd_exporter import _normalize_color

_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _rgb_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _prepare_inline_svg(svg_source: bytes) -> Optional[Dict[str, str]]:
    """Extract sanitized inner SVG content and viewBox for safe nested <svg> rendering."""
    try:
        text = svg_source.decode("utf-8-sig").strip()
        root = ET.fromstring(text)
    except Exception:
        return None

    # Strip XML declaration / DOCTYPE and extract viewBox
    vb = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if not vb:
        w_m = _NUM_RE.search(root.attrib.get("width") or "")
        h_m = _NUM_RE.search(root.attrib.get("height") or "")
        w_val = float(w_m.group(0)) if w_m else 512.0
        h_val = float(h_m.group(0)) if h_m else 512.0
        vb = f"0 0 {w_val:g} {h_val:g}"

    # Remove XML declaration if present so it embeds cleanly inside SVG / data URI
    clean_svg = re.sub(r"<\?xml[^>]*\?>", "", text, flags=re.I).strip()
    clean_svg = re.sub(r"<!DOCTYPE[^>]*>", "", clean_svg, flags=re.I).strip()
    data_uri = "data:image/svg+xml;base64," + base64.b64encode(clean_svg.encode("utf-8")).decode("ascii")
    return {"view_box": vb, "data_uri": data_uri}


def _composite_raster_fallbacks(
    base_image: Image.Image,
    fallback_items: List[Dict[str, Any]],
    font_manager: Any,
) -> Image.Image:
    """Draw any raster-only items (inline images or complex PIL effects) onto base_image."""
    if not fallback_items:
        return base_image

    from enhanced_draw import EnhancedDraw

    canvas = base_image.convert("RGBA")
    enhanced_items = []
    fast_items = []
    image_items = []

    for item in fallback_items:
        if item.get("type") == "image":
            img = item.get("image")
            if img is not None:
                x = int(round(float(item.get("x", 0)) + float(item.get("offset_x", 0))))
                y = int(round(float(item.get("y", 0)) + float(item.get("offset_y", 0))))
                w = max(1, int(item.get("width") or img.size[0]))
                h = max(1, int(item.get("height") or img.size[1]))
                resized = img.resize((w, h), Image.Resampling.LANCZOS) if img.size != (w, h) else img
                image_items.append((x, y, resized))
            continue

        text = item.get("text", "")
        if not text:
            continue
        x = float(item.get("x", 0)) + float(item.get("offset_x", 0))
        y = float(item.get("y", 0)) + float(item.get("offset_y", 0))
        font_size = max(6, int(item.get("font_size") or 16))
        font = font_manager.get_font(item.get("font", "default"), font_size) if font_manager else None
        if font is None:
            continue

        color = _normalize_color(item.get("color", "#000000"))
        border_color = _normalize_color(item.get("border_color", "#FFFFFF"))
        border_width = int(item.get("border_width") or 0)
        try:
            opacity = max(0, min(100, int(item.get("opacity", 100))))
        except (ValueError, TypeError):
            opacity = 100

        effects = []
        raw_effects = item.get("effects")
        if isinstance(raw_effects, list):
            for eff in raw_effects:
                if isinstance(eff, dict):
                    cfg = eff.copy()
                    if "color" in cfg:
                        cfg["color"] = _normalize_color(cfg["color"])
                    effects.append(cfg)

        use_enhanced = (opacity != 100) or bool(effects)
        if use_enhanced and border_width > 0:
            effects = [{"type": "stroke", "size": max(1, border_width), "opacity": 100, "color": border_color}] + effects

        if use_enhanced:
            enhanced_items.append(((x, y), text, font, color, opacity, effects))
        else:
            fast_items.append((x, y, text, font, color, border_width, border_color))

    if enhanced_items:
        drawer = EnhancedDraw(canvas)
        drawer.text_batch(enhanced_items)
        canvas = drawer.get_image()

    if fast_items:
        draw = ImageDraw.Draw(canvas)
        for x, y, text, font, fill, bw, bcol in fast_items:
            if bw > 0:
                for dx in range(-bw, bw + 1):
                    for dy in range(-bw, bw + 1):
                        if dx != 0 or dy != 0:
                            draw.text((x + dx, y + dy), text, font=font, fill=bcol)
            draw.text((x, y), text, font=font, fill=fill)

    for x, y, img in image_items:
        canvas.alpha_composite(img.convert("RGBA"), (x, y))

    return canvas


def build_vector_preview(
    workspace_manager: Any,
    card: Any,
    json_data: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Build a native SVG vector preview payload for a rendered Card."""
    if card is None or getattr(card, "image", None) is None:
        return None

    card_type = str((json_data or {}).get("type") or "")
    # Pure static cardbacks or external images have no vector layers
    if card_type in ("玩家卡背", "遭遇卡背", "定制卡背", "敌库卡背") or (json_data or {}).get("use_external_image") == 1:
        return None

    text_layer = card.get_text_layer_metadata() or []
    raw_svg_icons = getattr(card, "vector_svg_icons", None) or []
    if not text_layer and not raw_svg_icons:
        return None

    font_manager = getattr(workspace_manager, "font_manager", None)
    if font_manager is None:
        return None

    width, height = card.image.size
    fonts_map: Dict[str, Dict[str, str]] = {}
    text_items: List[Dict[str, Any]] = []
    raster_fallbacks: List[Dict[str, Any]] = []

    with workspace_manager.card_lock:
        font_manager.set_lang((json_data or {}).get("language", "zh"))
        for idx, item in enumerate(text_layer):
            if item.get("type") == "image":
                raster_fallbacks.append(item)
                continue

            text = item.get("text", "")
            if not isinstance(text, str) or not text:
                continue

            effects = item.get("effects")
            if isinstance(effects, list) and len(effects) > 0:
                raster_fallbacks.append(item)
                continue

            font_name = item.get("font", "default")
            font_path = font_manager.get_font_path(font_name) if hasattr(font_manager, "get_font_path") else None
            if not font_path or not os.path.isfile(font_path):
                raster_fallbacks.append(item)
                continue

            font_size = max(6, int(item.get("font_size") or 16))
            pil_font = font_manager.get_font(font_name, font_size)
            try:
                ascent = float(pil_font.getmetrics()[0]) if pil_font is not None else font_size * 0.8
            except Exception:
                ascent = font_size * 0.8

            basename = os.path.basename(font_path)
            family_id = f"ah-vf-{hashlib.sha1(basename.lower().encode('utf-8')).hexdigest()[:10]}"
            if family_id not in fonts_map:
                fonts_map[family_id] = {
                    "family": family_id,
                    "url": f"/api/font-file/{quote(basename)}",
                    "name": basename,
                }

            x = float(item.get("x", 0)) + float(item.get("offset_x", 0))
            y = float(item.get("y", 0)) + float(item.get("offset_y", 0))
            color_rgb = _normalize_color(item.get("color", "#000000"))
            border_rgb = _normalize_color(item.get("border_color", "#FFFFFF"))
            border_width = int(item.get("border_width") or 0)
            try:
                opacity = max(0, min(100, int(item.get("opacity", 100)))) / 100.0
            except (ValueError, TypeError):
                opacity = 1.0

            text_items.append({
                "idx": idx,
                "text": text,
                "x": round(x, 2),
                "y_baseline": round(y + ascent, 2),
                "font_family": family_id,
                "font_size": font_size,
                "color": _rgb_hex(color_rgb),
                "opacity": round(opacity, 3),
                "border_width": border_width,
                "border_color": _rgb_hex(border_rgb),
            })

        # Layout overrides may already have prepared this clean layer.
        base_img = getattr(card, "_preview_base_image", None)
        if base_img is not None:
            del card._preview_base_image
        else:
            clean_json = deepcopy(json_data)
            clean_json.pop("layout_overrides", None)
            base_card = workspace_manager.generate_card_image(clean_json, silence=True, skip_svg_icons=True)
            if base_card is None or base_card.image is None:
                return None
            base_img = base_card.image

        base_img = _composite_raster_fallbacks(base_img, raster_fallbacks, font_manager)

    # Convert base_img to JPEG data URL
    if base_img.mode in ("RGBA", "LA") or (base_img.mode == "P" and "transparency" in base_img.info):
        rgb = Image.new("RGB", base_img.size, (255, 255, 255))
        rgba = base_img.convert("RGBA")
        rgb.paste(rgba, mask=rgba.split()[3])
        base_img = rgb
    elif base_img.mode != "RGB":
        base_img = base_img.convert("RGB")

    buf = io.BytesIO()
    base_img.save(buf, format="JPEG", quality=95)
    base_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    svg_icons: List[Dict[str, Any]] = []
    for icon in raw_svg_icons:
        src = icon.get("svg_source")
        if not src:
            continue
        prepared = _prepare_inline_svg(src)
        if not prepared:
            continue
        svg_icons.append({
            "kind": icon.get("kind", "footer"),
            "data_uri": prepared["data_uri"],
            "view_box": prepared["view_box"],
            "x": round(float(icon.get("x", 0)), 2),
            "y": round(float(icon.get("y", 0)), 2),
            "width": round(float(icon.get("width", 27)), 2),
            "height": round(float(icon.get("height", 27)), 2),
            "invert": bool(icon.get("invert", False)),
        })

    return {
        "base_image": base_url,
        "width": width,
        "height": height,
        "fonts": list(fonts_map.values()),
        "text_items": text_items,
        "svg_icons": svg_icons,
    }

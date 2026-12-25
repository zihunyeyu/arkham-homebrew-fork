"""Zero-dependency Photoshop PSD layered exporter for Arkham Horror cards.

Produces standard Adobe Photoshop PSD (v1, 8-bit RGBA, PackBits RLE) files with:
  - 300 DPI (or custom DPI) ResolutionInfo image resource
  - UTF-16BE (`luni`) Unicode Chinese layer & folder names
  - Tight alpha bounding boxes per layer for easy nudging in Photoshop/Photopea/GIMP/Krita
  - Layer groups (`lsct` section dividers) organizing card regions:
      * 背景插画 (Artwork)
      * 卡框底板 (Card Frame with transparent art window)
      * 文字与图标/ (Group)
          - 装饰与图标 (Slots, encounter icons, badges)
          - 页脚与编号 (Illustrator, copyright, card number)
          - 正文与风味 (Body rules text, inline icons, flavor)
          - 特性 (Traits)
          - 数值与费用 (Cost, stats, health/sanity, shroud/clues)
          - 卡名与副标题 (Title & subtitle)
      * 水印 (Optional watermark layer)
  - Full flattened RGBA composite image data for instant OS/Pillow previews.
"""

from __future__ import annotations

import io
import struct
from copy import deepcopy
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from enhanced_draw import EnhancedDraw


# ---------------------------------------------------------------------------
# PackBits RLE encoder (Adobe Photoshop PSD Compression Type 1)
# ---------------------------------------------------------------------------

def _packbits_encode_row(row_bytes: bytes) -> bytes:
    """Encode a single scanline using Apple/Adobe PackBits RLE."""
    n = len(row_bytes)
    if n == 0:
        return b""
    out = bytearray()
    i = 0
    while i < n:
        # Check for a run of >= 3 identical bytes (or 2 at the very end)
        run_len = 1
        while i + run_len < n and run_len < 128 and row_bytes[i + run_len] == row_bytes[i]:
            run_len += 1
        if run_len >= 3:
            out.append((257 - run_len) & 0xFF)
            out.append(row_bytes[i])
            i += run_len
            continue

        # Literal run until we hit a repeat of >= 3 or 128 bytes
        lit_start = i
        i += 1
        while i < n and (i - lit_start) < 128:
            if i + 2 < n and row_bytes[i] == row_bytes[i + 1] == row_bytes[i + 2]:
                break
            i += 1
        lit_len = i - lit_start
        out.append(lit_len - 1)
        out.extend(row_bytes[lit_start:i])
    return bytes(out)


def _encode_channel_rle(channel_2d: np.ndarray) -> bytes:
    """Encode a 2D uint8 channel array as PSD PackBits (compression=1)."""
    h, w = channel_2d.shape
    if h == 0 or w == 0:
        return struct.pack(">H", 0)
    rows: List[bytes] = []
    lengths: List[int] = []
    for y in range(h):
        enc = _packbits_encode_row(channel_2d[y].tobytes())
        rows.append(enc)
        lengths.append(len(enc))
    header = struct.pack(">H", 1) + struct.pack(f">{h}H", *lengths)
    return header + b"".join(rows)


def _pad4(data: bytes) -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + b"\x00" * (4 - rem)


def _pad2(data: bytes) -> bytes:
    return data if (len(data) % 2 == 0) else data + b"\x00"


def _pascal_name_padded4(name: str) -> bytes:
    """Encode ASCII fallback Pascal string padded to a multiple of 4 bytes."""
    ascii_bytes = name.encode("ascii", errors="replace")[:255]
    raw = bytes([len(ascii_bytes)]) + ascii_bytes
    return _pad4(raw)


def _tagged_block(key: bytes, payload: bytes) -> bytes:
    """Build an 8BIM additional layer information block (padded to even length)."""
    padded = _pad4(payload)
    return b"8BIM" + key + struct.pack(">I", len(padded)) + padded


def _luni_block(name: str) -> bytes:
    """Unicode layer name (`luni`) block (UTF-16BE)."""
    utf16 = name.encode("utf-16-be")
    payload = struct.pack(">I", len(name)) + utf16
    return _tagged_block(b"luni", payload)


def _lsct_block(divider_type: int) -> bytes:
    """Section divider setting (`lsct`) block for layer groups.
    divider_type: 1 = open folder, 2 = closed folder, 3 = bounding divider (</Layer group>).
    """
    payload = struct.pack(">I4s4s", divider_type, b"8BIM", b"pass")
    return _tagged_block(b"lsct", payload)


def _resolution_resource(dpi: int) -> bytes:
    """Build Image Resource Block 0x03ED (ResolutionInfo) for Photoshop physical size."""
    fixed_dpi = int(round(dpi * 65536))
    payload = struct.pack(">IHHIHH", fixed_dpi, 1, 2, fixed_dpi, 1, 2)
    # Signature 8BIM, ID 0x03ED, empty Pascal name (2 bytes), size, payload
    return b"8BIM" + struct.pack(">HH", 0x03ED, 0) + struct.pack(">I", len(payload)) + payload


# ---------------------------------------------------------------------------
# PSD Layer Model & Writer
# ---------------------------------------------------------------------------

class PSDLayerSpec:
    """Represents either a pixel RGBA layer or a layer group marker."""

    def __init__(
        self,
        name: str,
        image: Optional[Image.Image] = None,
        *,
        opacity: int = 255,
        visible: bool = True,
        divider_type: Optional[int] = None,
    ):
        self.name = name
        self.image = image
        self.opacity = max(0, min(255, int(opacity)))
        self.visible = bool(visible)
        self.divider_type = divider_type  # None = normal pixel layer; 1/2/3 = group marker


def write_psd_bytes(
    width: int,
    height: int,
    layers_bottom_to_top: Sequence[PSDLayerSpec],
    composite: Optional[Image.Image] = None,
    dpi: int = 300,
) -> bytes:
    """Serialize layers into a standard Photoshop PSD binary buffer."""
    width = int(width)
    height = int(height)

    # Build merged composite if not supplied
    if composite is None:
        comp = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for spec in layers_bottom_to_top:
            if spec.divider_type is None and spec.visible and spec.image is not None:
                layer_rgba = spec.image.convert("RGBA")
                if layer_rgba.size != (width, height):
                    layer_rgba = layer_rgba.resize((width, height), Image.Resampling.LANCZOS)
                comp.alpha_composite(layer_rgba)
        composite = comp
    else:
        composite = composite.convert("RGBA")
        if composite.size != (width, height):
            composite = composite.resize((width, height), Image.Resampling.LANCZOS)

    # Prepare layer records & channel data
    layer_records = bytearray()
    channel_data_blobs = bytearray()
    layer_count = len(layers_bottom_to_top)

    for spec in layers_bottom_to_top:
        if spec.divider_type is not None or spec.image is None:
            top = left = bottom = right = 0
            ch_blobs = [
                (-1, struct.pack(">H", 0)),
                (0, struct.pack(">H", 0)),
                (1, struct.pack(">H", 0)),
                (2, struct.pack(">H", 0)),
            ]
        else:
            rgba = spec.image.convert("RGBA")
            if rgba.size != (width, height):
                rgba = rgba.resize((width, height), Image.Resampling.LANCZOS)
            bbox = rgba.getbbox()
            if bbox is None:
                top = left = bottom = right = 0
                ch_blobs = [
                    (-1, struct.pack(">H", 0)),
                    (0, struct.pack(">H", 0)),
                    (1, struct.pack(">H", 0)),
                    (2, struct.pack(">H", 0)),
                ]
            else:
                left, top, right, bottom = bbox
                crop = rgba.crop((left, top, right, bottom))
                arr = np.asarray(crop, dtype=np.uint8)
                # Channels: -1=Alpha, 0=R, 1=G, 2=B
                ch_blobs = [
                    (-1, _encode_channel_rle(arr[:, :, 3])),
                    (0, _encode_channel_rle(arr[:, :, 0])),
                    (1, _encode_channel_rle(arr[:, :, 1])),
                    (2, _encode_channel_rle(arr[:, :, 2])),
                ]

        # Layer rectangle + channel count + channel info
        layer_records.extend(struct.pack(">iiiiH", top, left, bottom, right, len(ch_blobs)))
        for ch_id, blob in ch_blobs:
            layer_records.extend(struct.pack(">hI", ch_id, len(blob)))
            channel_data_blobs.extend(blob)

        # Blend mode, opacity, clipping, flags, filler
        flags = 0x00 if spec.visible else 0x02
        if spec.divider_type is not None:
            flags |= 0x18  # bit 3+4: pixel data irrelevant to appearance
        layer_records.extend(struct.pack(">4s4sBBBB", b"8BIM", b"norm", spec.opacity, 0, flags, 0))

        # Extra data: mask(0) + blending ranges(0) + Pascal name + tagged blocks
        extra = bytearray()
        extra.extend(struct.pack(">II", 0, 0))
        extra.extend(_pascal_name_padded4(spec.name))
        extra.extend(_luni_block(spec.name))
        if spec.divider_type is not None:
            extra.extend(_lsct_block(spec.divider_type))
        layer_records.extend(struct.pack(">I", len(extra)))
        layer_records.extend(extra)

    # Layer Info section (negative layer count signals first alpha channel is transparency)
    layer_info_body = _pad2(struct.pack(">h", -layer_count) + bytes(layer_records) + bytes(channel_data_blobs))
    layer_info_section = struct.pack(">I", len(layer_info_body)) + layer_info_body
    # Global layer mask info (empty: 4 zero bytes)
    layer_and_mask_body = layer_info_section + struct.pack(">I", 0)
    layer_and_mask_section = struct.pack(">I", len(layer_and_mask_body)) + layer_and_mask_body

    # Image Resources section (ResolutionInfo for DPI)
    res_data = _resolution_resource(dpi)
    image_resources_section = struct.pack(">I", len(res_data)) + res_data

    # Merged Image Data section (planar R, G, B, A with PackBits RLE)
    comp_arr = np.asarray(composite, dtype=np.uint8)
    row_lengths: List[int] = []
    encoded_rows: List[bytes] = []
    for ch_idx in (0, 1, 2, 3):
        plane = comp_arr[:, :, ch_idx]
        for y in range(height):
            enc = _packbits_encode_row(plane[y].tobytes())
            row_lengths.append(len(enc))
            encoded_rows.append(enc)
    merged_image_section = (
        struct.pack(">H", 1)
        + struct.pack(f">{len(row_lengths)}H", *row_lengths)
        + b"".join(encoded_rows)
    )

    # Assemble full PSD
    buf = io.BytesIO()
    buf.write(struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, 4, height, width, 8, 3))
    buf.write(struct.pack(">I", 0))  # Color Mode Data
    buf.write(image_resources_section)
    buf.write(layer_and_mask_section)
    buf.write(merged_image_section)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Arkham Horror Card Regional Layer Builder
# ---------------------------------------------------------------------------

def _normalize_color(color_value: Any) -> Tuple[int, int, int]:
    if color_value is None:
        return (0, 0, 0)
    if isinstance(color_value, (tuple, list)) and len(color_value) >= 3:
        return (int(color_value[0]), int(color_value[1]), int(color_value[2]))
    if isinstance(color_value, int):
        try:
            return ImageColor.getrgb(f"#{color_value:06x}")
        except ValueError:
            return (0, 0, 0)
    if isinstance(color_value, str):
        try:
            return ImageColor.getrgb(color_value)
        except ValueError:
            return (0, 0, 0)
    return (0, 0, 0)


def _classify_metadata_item(item: Dict[str, Any], width: int, height: int, card_type: str) -> str:
    """Assign each text_layer_metadata item to a semantic editable card region."""
    if item.get("type") == "image":
        return "装饰与图标"

    text = str(item.get("text") or "").strip()
    x = float(item.get("x", 0)) + float(item.get("offset_x", 0))
    y = float(item.get("y", 0)) + float(item.get("offset_y", 0))
    font = str(item.get("font") or "").lower()
    font_size = float(item.get("font_size") or 12)
    is_landscape = width > height

    # 1. Footer zone (bottom strip: illustrator, copyright, card number, encounter number)
    if y >= height - 42:
        return "页脚与编号"

    # 2. Numeric / stat glyphs (Bolton numbers, cost, health/sanity, enemy stats, shroud/clues)
    is_bolton = "bolton" in font
    is_short_stat = len(text) <= 4 and any(ch.isdigit() or ch in ("X", "—", "-", "–") for ch in text)
    if is_bolton and is_short_stat:
        return "数值与费用"

    # 3. Title & subtitle zone
    if is_landscape:
        if y < 130:
            if x >= 540 and card_type in ("调查员", "调查员卡"):
                return "数值与费用"
            return "卡名与副标题"
    else:
        if y < 128 and font_size >= 24:
            if x < 110 and is_short_stat:
                return "数值与费用"
            return "卡名与副标题"
        # Event / Enemy / Treachery title bands sit in mid-card with large title font
        if ("汉仪" in font or "hanyi" in font or "arkhamic" in font or "teutonic" in font) and font_size >= 34:
            return "卡名与副标题"

    # 4. Traits zone (方正舒体 / founder-shuti or bold-italic traits line)
    if "舒体" in font or "shuti" in font:
        return "特性"

    # 5. Default: Body & Flavor text
    return "正文与风味"


def _render_metadata_items_to_layer(
    items: Sequence[Dict[str, Any]],
    width: int,
    height: int,
    font_manager: Any,
) -> Optional[Image.Image]:
    """Render a subset of text_layer_metadata onto a transparent RGBA canvas."""
    if not items:
        return None
    canvas_img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    enhanced_items = []
    fast_items = []
    image_items = []

    for item in items:
        if item.get("type") == "image":
            img = item.get("image")
            if img is None:
                continue
            x = int(item.get("x", 0) + item.get("offset_x", 0))
            y = int(item.get("y", 0) + item.get("offset_y", 0))
            w = max(1, int(item.get("width", img.size[0])))
            h = max(1, int(item.get("height", img.size[1])))
            resized = img.resize((w, h), Image.Resampling.LANCZOS) if img.size != (w, h) else img
            image_items.append((x, y, resized))
            continue

        text = item.get("text", "")
        if not text:
            continue
        x = float(item.get("x", 0) + item.get("offset_x", 0))
        y = float(item.get("y", 0) + item.get("offset_y", 0))
        font_name = item.get("font", "default")
        font_size = max(1, int(item.get("font_size", 12)))
        font = font_manager.get_font(font_name, font_size) if font_manager else None
        if font is None:
            continue

        color = _normalize_color(item.get("color", "#000000"))
        border_color = _normalize_color(item.get("border_color", "#FFFFFF"))
        border_width = int(item.get("border_width", 0) or 0)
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
        drawer = EnhancedDraw(canvas_img)
        drawer.text_batch(enhanced_items)
        canvas_img = drawer.get_image()

    if fast_items:
        draw = ImageDraw.Draw(canvas_img)
        for x, y, text, font, fill, bw, bcol in fast_items:
            if bw > 0:
                for dx in range(-bw, bw + 1):
                    for dy in range(-bw, bw + 1):
                        if dx != 0 or dy != 0:
                            draw.text((x + dx, y + dy), text, font=font, fill=bcol)
            draw.text((x, y), text, font=font, fill=fill)

    for x, y, img in image_items:
        rgba = img.convert("RGBA")
        canvas_img.alpha_composite(rgba, (x, y))

    return canvas_img if canvas_img.getbbox() is not None else None


def _render_artwork_only_layer(
    workspace_manager: Any,
    card_json: Dict[str, Any],
    width: int,
    height: int,
) -> Optional[Image.Image]:
    """Render ONLY the card's background illustration onto a transparent (W, H) canvas."""
    from Card import Card

    creator = getattr(workspace_manager, "creator", None)
    if creator is None:
        return None
    pic = workspace_manager.get_card_base64(card_json)
    if pic is None:
        return None

    data = creator._preprocessing_json(deepcopy(card_json))
    dp = creator._open_picture(data, pic)
    if dp is None:
        return None

    art_card = Card(
        width=width,
        height=height,
        font_manager=creator.font_manager,
        image_manager=creator.image_manager,
        card_type=data.get("type", "支援卡"),
        art_version=str(data.get("art_version", "1.0")),
        is_back=bool(data.get("is_back", False)),
    )
    creator._paste_background_image(art_card, pic, data, dp)
    return art_card.image if art_card.image and art_card.image.getbbox() is not None else None


def export_card_side_to_psd_bytes(
    workspace_manager: Any,
    card_json: Dict[str, Any],
    *,
    watermark: Any = None,
    is_back: bool = False,
    dpi: int = 300,
) -> bytes:
    """Render one card side into a region-layered PSD byte buffer."""
    from create_card import CardCreator

    full_card = workspace_manager.generate_card_image(deepcopy(card_json), False)
    if full_card is None or full_card.image is None:
        raise ValueError("生成卡图失败，无法导出 PSD")

    composite = full_card.image.convert("RGBA")
    width, height = composite.size
    text_layer = full_card.get_text_layer_metadata() or []

    # 1. Standalone artwork layer
    art_layer = _render_artwork_only_layer(workspace_manager, card_json, width, height)

    # 2. Standalone card frame layer (transparent art window, no text)
    frame_layer: Optional[Image.Image] = None
    try:
        transparent_creator = CardCreator(
            workspace_manager.font_manager,
            workspace_manager.image_manager,
            image_mode=0,
            transparent_background=True,
        )
        frame_data = deepcopy(card_json)
        pic = workspace_manager.get_card_base64(frame_data)
        with workspace_manager.card_lock:
            workspace_manager.font_manager.set_lang(frame_data.get("language", "zh"))
            frame_card = transparent_creator.create_card_bottom_map(frame_data, picture_path=pic)
        if frame_card and frame_card.image:
            frame_layer = frame_card.image.convert("RGBA")
    except Exception:
        # Fallback to text-free composite if a special card type lacks transparent_background support
        no_text_card = workspace_manager.generate_card_image(deepcopy(card_json), True)
        if no_text_card and no_text_card.image:
            frame_layer = no_text_card.image.convert("RGBA")
            art_layer = None

    # 3. Partition text_layer_metadata into semantic regions
    region_order = [
        "装饰与图标",
        "页脚与编号",
        "正文与风味",
        "特性",
        "数值与费用",
        "卡名与副标题",
    ]
    buckets: Dict[str, List[Dict[str, Any]]] = {name: [] for name in region_order}
    card_type = str(card_json.get("type") or "")
    for item in text_layer:
        region = _classify_metadata_item(item, width, height, card_type)
        buckets.setdefault(region, []).append(item)

    layers: List[PSDLayerSpec] = []
    if art_layer is not None:
        layers.append(PSDLayerSpec("背景插画", art_layer))
    if frame_layer is not None:
        layers.append(PSDLayerSpec("卡框底板", frame_layer))

    # Group: 文字与图标
    rendered_regions: List[PSDLayerSpec] = []
    for region_name in region_order:
        reg_img = _render_metadata_items_to_layer(
            buckets.get(region_name, []),
            width,
            height,
            workspace_manager.font_manager,
        )
        if reg_img is not None:
            rendered_regions.append(PSDLayerSpec(region_name, reg_img))

    if rendered_regions:
        layers.append(PSDLayerSpec("</Layer group>", divider_type=3))
        layers.extend(rendered_regions)
        layers.append(PSDLayerSpec("文字与图标", divider_type=1))

    # Optional watermark layer on top
    if watermark is not None:
        wm_canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        wm_layer = watermark.apply(wm_canvas, is_back)
        layers.append(PSDLayerSpec("水印", wm_layer))
        composite = watermark.apply(composite, is_back)

    # Guarantee at least one pixel layer for pure cardback/external-image cards
    if not any(l.divider_type is None for l in layers):
        layers.append(PSDLayerSpec("卡面", composite))

    return write_psd_bytes(width, height, layers, composite=composite, dpi=dpi)

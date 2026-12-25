"""Pure-Python SVG -> ReportLab PDF native vector path renderer.

Draws pure-vector SVG icons (encounter icons, set/footer icons) directly as
native PDF vector paths on a ReportLab Canvas so zooming in PDF viewers stays
razor-sharp at any magnification.

If an SVG relies on unsupported features (gradients, masks, clipPaths),
`draw_svg_icon_on_canvas` returns False so the caller can gracefully fall back
to high-DPI `resvg_py` rasterization.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

_NAMED_COLORS: Dict[str, Tuple[float, float, float]] = {
    "black": (0.0, 0.0, 0.0),
    "white": (1.0, 1.0, 1.0),
    "red": (1.0, 0.0, 0.0),
    "green": (0.0, 0.5, 0.0),
    "blue": (0.0, 0.0, 1.0),
    "gray": (0.5, 0.5, 0.5),
    "grey": (0.5, 0.5, 0.5),
    "silver": (0.753, 0.753, 0.753),
    "gold": (1.0, 0.843, 0.0),
    "yellow": (1.0, 1.0, 0.0),
    "orange": (1.0, 0.647, 0.0),
    "purple": (0.5, 0.0, 0.5),
    "brown": (0.647, 0.165, 0.165),
    "currentcolor": (0.0, 0.0, 0.0),
}

_PATH_TOKEN_RE = re.compile(
    r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
)
_TRANSFORM_RE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _parse_number(val: Optional[str], default: float = 0.0) -> float:
    if not val:
        return default
    m = _NUM_RE.search(val)
    return float(m.group(0)) if m else default


def _parse_color(val: Optional[str], invert: bool = False) -> Optional[Tuple[float, float, float]]:
    if not val:
        return None
    s = val.strip().lower()
    if s in ("none", "transparent"):
        return None
    if s.startswith("url("):
        return None
    rgb: Optional[Tuple[float, float, float]] = None
    if s in _NAMED_COLORS:
        rgb = _NAMED_COLORS[s]
    elif s.startswith("#"):
        hx = s[1:]
        if len(hx) == 3:
            rgb = tuple(int(c * 2, 16) / 255.0 for c in hx)
        elif len(hx) == 6:
            rgb = (int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0)
        elif len(hx) == 8:
            rgb = (int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0)
    elif s.startswith("rgb(") and s.endswith(")"):
        parts = [p.strip() for p in s[4:-1].split(",")]
        if len(parts) >= 3:
            vals = []
            for p in parts[:3]:
                if p.endswith("%"):
                    vals.append(max(0.0, min(1.0, float(p[:-1]) / 100.0)))
                else:
                    vals.append(max(0.0, min(1.0, float(p) / 255.0)))
            rgb = (vals[0], vals[1], vals[2])
    if rgb is None:
        return None
    if invert:
        return (1.0 - rgb[0], 1.0 - rgb[1], 1.0 - rgb[2])
    return rgb


def _parse_style_dict(node: ET.Element) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k in (
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-opacity",
        "stroke-linecap",
        "stroke-linejoin",
        "opacity",
        "display",
        "visibility",
    ):
        v = node.attrib.get(k)
        if v is not None:
            out[k] = v.strip()
    style = node.attrib.get("style")
    if style:
        for decl in style.split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                out[k.strip().lower()] = v.strip()
    return out


def _apply_transform(c: Any, transform_str: Optional[str]) -> None:
    if not transform_str:
        return
    for name, arg_str in _TRANSFORM_RE.findall(transform_str):
        nums = [float(n) for n in _NUM_RE.findall(arg_str)]
        fn = name.lower()
        if fn == "translate" and nums:
            tx = nums[0]
            ty = nums[1] if len(nums) > 1 else 0.0
            c.translate(tx, ty)
        elif fn == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) > 1 else sx
            c.scale(sx, sy)
        elif fn == "rotate" and nums:
            ang = nums[0]
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                c.translate(cx, cy)
                c.rotate(ang)
                c.translate(-cx, -cy)
            else:
                c.rotate(ang)
        elif fn == "matrix" and len(nums) >= 6:
            c.transform(nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
        elif fn == "skewx" and nums:
            c.transform(1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif fn == "skewy" and nums:
            c.transform(1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)


def _arc_to_beziers(
    x1: float,
    y1: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: int,
    sweep: int,
    x2: float,
    y2: float,
) -> List[Tuple[float, float, float, float, float, float]]:
    """Convert an SVG elliptical arc segment into one or more cubic Bézier curves."""
    if (x1 == x2 and y1 == y2) or rx == 0 or ry == 0:
        return []
    rx = abs(rx)
    ry = abs(ry)
    phi = math.radians(phi_deg % 360.0)
    cos_p = math.cos(phi)
    sin_p = math.sin(phi)

    dx2 = (x1 - x2) / 2.0
    dy2 = (y1 - y2) / 2.0
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s

    rx2, ry2 = rx * rx, ry * ry
    x1p2, y1p2 = x1p * x1p, y1p * y1p
    num = max(0.0, rx2 * ry2 - rx2 * y1p2 - ry2 * x1p2)
    den = rx2 * y1p2 + ry2 * x1p2
    coef = math.sqrt(num / den) if den > 1e-12 else 0.0
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p) / ry
    cyp = coef * -(ry * x1p) / rx

    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2.0
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2.0

    def _angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        cos_a = max(-1.0, min(1.0, dot / mag)) if mag > 1e-12 else 1.0
        ang = math.acos(cos_a)
        return -ang if (ux * vy - uy * vx) < 0 else ang

    theta1 = _angle(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dtheta = _angle(
        (x1p - cxp) / rx,
        (y1p - cyp) / ry,
        (-x1p - cxp) / rx,
        (-y1p - cyp) / ry,
    )
    if sweep == 0 and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif sweep == 1 and dtheta < 0:
        dtheta += 2.0 * math.pi

    segs = max(1, int(math.ceil(abs(dtheta) / (math.pi / 2.0))))
    delta = dtheta / segs
    alpha = (4.0 / 3.0) * math.tan(delta / 4.0)

    curves: List[Tuple[float, float, float, float, float, float]] = []
    t = theta1
    for _ in range(segs):
        t2 = t + delta
        cos_t, sin_t = math.cos(t), math.sin(t)
        cos_t2, sin_t2 = math.cos(t2), math.sin(t2)

        p1x = rx * (cos_t - alpha * sin_t)
        p1y = ry * (sin_t + alpha * cos_t)
        p2x = rx * (cos_t2 + alpha * sin_t2)
        p2y = ry * (sin_t2 - alpha * cos_t2)
        ex = rx * cos_t2
        ey = ry * sin_t2

        c1x = cos_p * p1x - sin_p * p1y + cx
        c1y = sin_p * p1x + cos_p * p1y + cy
        c2x = cos_p * p2x - sin_p * p2y + cx
        c2y = sin_p * p2x + cos_p * p2y + cy
        fx = cos_p * ex - sin_p * ey + cx
        fy = sin_p * ex + cos_p * ey + cy
        curves.append((c1x, c1y, c2x, c2y, fx, fy))
        t = t2
    return curves


def _build_pdf_path_from_d(c: Any, d: str) -> Any:
    tokens = _PATH_TOKEN_RE.findall(d)
    p = c.beginPath()
    i = 0
    n = len(tokens)
    cmd = ""
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    last_cp: Optional[Tuple[float, float]] = None
    last_qcp: Optional[Tuple[float, float]] = None

    def _next_float() -> float:
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < n:
        tok = tokens[i]
        if tok.isalpha():
            cmd = tok
            i += 1
            if cmd in ("Z", "z"):
                p.close()
                cx, cy = sx, sy
                last_cp = None
                last_qcp = None
            continue

        if cmd in ("M", "m"):
            rel = cmd == "m"
            x, y = _next_float(), _next_float()
            if rel:
                x += cx
                y += cy
            p.moveTo(x, y)
            cx, cy = x, y
            sx, sy = x, y
            cmd = "l" if rel else "L"
            last_cp = None
            last_qcp = None
        elif cmd in ("L", "l"):
            rel = cmd == "l"
            x, y = _next_float(), _next_float()
            if rel:
                x += cx
                y += cy
            p.lineTo(x, y)
            cx, cy = x, y
            last_cp = None
            last_qcp = None
        elif cmd in ("H", "h"):
            x = _next_float()
            if cmd == "h":
                x += cx
            p.lineTo(x, cy)
            cx = x
            last_cp = None
            last_qcp = None
        elif cmd in ("V", "v"):
            y = _next_float()
            if cmd == "v":
                y += cy
            p.lineTo(cx, y)
            cy = y
            last_cp = None
            last_qcp = None
        elif cmd in ("C", "c"):
            rel = cmd == "c"
            x1, y1, x2, y2, x, y = (_next_float() for _ in range(6))
            if rel:
                x1 += cx
                y1 += cy
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            p.curveTo(x1, y1, x2, y2, x, y)
            last_cp = (x2, y2)
            last_qcp = None
            cx, cy = x, y
        elif cmd in ("S", "s"):
            rel = cmd == "s"
            x2, y2, x, y = (_next_float() for _ in range(4))
            if rel:
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            if last_cp is not None:
                x1 = 2.0 * cx - last_cp[0]
                y1 = 2.0 * cy - last_cp[1]
            else:
                x1, y1 = cx, cy
            p.curveTo(x1, y1, x2, y2, x, y)
            last_cp = (x2, y2)
            last_qcp = None
            cx, cy = x, y
        elif cmd in ("Q", "q"):
            rel = cmd == "q"
            qx, qy, x, y = (_next_float() for _ in range(4))
            if rel:
                qx += cx
                qy += cy
                x += cx
                y += cy
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            p.curveTo(c1x, c1y, c2x, c2y, x, y)
            last_qcp = (qx, qy)
            last_cp = None
            cx, cy = x, y
        elif cmd in ("T", "t"):
            rel = cmd == "t"
            x, y = _next_float(), _next_float()
            if rel:
                x += cx
                y += cy
            if last_qcp is not None:
                qx = 2.0 * cx - last_qcp[0]
                qy = 2.0 * cy - last_qcp[1]
            else:
                qx, qy = cx, cy
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            p.curveTo(c1x, c1y, c2x, c2y, x, y)
            last_qcp = (qx, qy)
            last_cp = None
            cx, cy = x, y
        elif cmd in ("A", "a"):
            rel = cmd == "a"
            rx, ry, phi = _next_float(), _next_float(), _next_float()
            large_arc, sweep = int(_next_float()), int(_next_float())
            x, y = _next_float(), _next_float()
            if rel:
                x += cx
                y += cy
            for c1x, c1y, c2x, c2y, fx, fy in _arc_to_beziers(cx, cy, rx, ry, phi, large_arc, sweep, x, y):
                p.curveTo(c1x, c1y, c2x, c2y, fx, fy)
            cx, cy = x, y
            last_cp = None
            last_qcp = None
        else:
            i += 1
    return p


def _draw_styled_path(c: Any, path_obj: Any, style: Dict[str, str], invert: bool) -> None:
    fill_raw = style.get("fill", "#000000")
    stroke_raw = style.get("stroke", "none")
    fill_rgb = _parse_color(fill_raw, invert=invert)
    stroke_rgb = _parse_color(stroke_raw, invert=invert)

    do_fill = fill_rgb is not None
    do_stroke = stroke_rgb is not None
    if not do_fill and not do_stroke:
        return

    base_op = max(0.0, min(1.0, _parse_number(style.get("opacity"), 1.0)))
    fill_op = max(0.0, min(1.0, _parse_number(style.get("fill-opacity"), 1.0) * base_op))
    stroke_op = max(0.0, min(1.0, _parse_number(style.get("stroke-opacity"), 1.0) * base_op))

    c.saveState()
    try:
        if do_fill and fill_rgb is not None:
            c.setFillColorRGB(*fill_rgb)
            if hasattr(c, "setFillAlpha"):
                c.setFillAlpha(fill_op)
        if do_stroke and stroke_rgb is not None:
            c.setStrokeColorRGB(*stroke_rgb)
            if hasattr(c, "setStrokeAlpha"):
                c.setStrokeAlpha(stroke_op)
            c.setLineWidth(max(0.05, _parse_number(style.get("stroke-width"), 1.0)))
            lc = style.get("stroke-linecap", "").lower()
            if lc == "round":
                c.setLineCap(1)
            elif lc == "square":
                c.setLineCap(2)
            lj = style.get("stroke-linejoin", "").lower()
            if lj == "round":
                c.setLineJoin(1)
            elif lj == "bevel":
                c.setLineJoin(2)

        fill_mode = 0 if style.get("fill-rule", "").lower() == "evenodd" else 1
        c.drawPath(path_obj, stroke=1 if do_stroke else 0, fill=1 if do_fill else 0, fillMode=fill_mode)
    finally:
        c.restoreState()


def draw_svg_icon_on_canvas(
    c: Any,
    svg_source: bytes,
    x_pt: float,
    y_bottom_pt: float,
    w_pt: float,
    h_pt: float,
    *,
    invert: bool = False,
) -> bool:
    """Draw a pure-vector SVG icon directly onto a ReportLab Canvas.

    Returns True if drawn as native PDF vector paths; False if unsupported
    SVG features (gradients/masks/clipPaths) were encountered so caller should
    fall back to high-DPI rasterization.
    """
    if not svg_source or w_pt <= 0 or h_pt <= 0:
        return False

    try:
        text = svg_source.decode("utf-8-sig")
        root = ET.fromstring(text)
    except Exception:
        return False

    # Reject unsupported paint/compositing tags so we never produce wrong vector output
    for node in root.iter():
        tag = node.tag.split("}")[-1].lower()
        if tag in ("lineargradient", "radialgradient", "mask", "clippath", "filter", "pattern"):
            return False
        st = _parse_style_dict(node)
        if str(st.get("fill", "")).startswith("url(") or str(st.get("stroke", "")).startswith("url("):
            return False
        if node.attrib.get("clip-path") or node.attrib.get("mask"):
            return False

    # Determine viewBox
    vb = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if vb:
        nums = [float(n) for n in _NUM_RE.findall(vb)]
        if len(nums) >= 4 and nums[2] > 0 and nums[3] > 0:
            vb_x, vb_y, vb_w, vb_h = nums[0], nums[1], nums[2], nums[3]
        else:
            return False
    else:
        vb_x, vb_y = 0.0, 0.0
        vb_w = _parse_number(root.attrib.get("width"), 0.0)
        vb_h = _parse_number(root.attrib.get("height"), 0.0)
        if vb_w <= 0 or vb_h <= 0:
            return False

    # Build <defs> id lookup for <use href="#id">
    id_map: Dict[str, ET.Element] = {}
    for node in root.iter():
        nid = node.attrib.get("id")
        if nid:
            id_map[nid] = node

    # Uniform aspect-preserving scale centered inside (x_pt, y_bottom_pt, w_pt, h_pt)
    scale = min(w_pt / vb_w, h_pt / vb_h)
    rendered_w = vb_w * scale
    rendered_h = vb_h * scale
    offset_x = x_pt + (w_pt - rendered_w) / 2.0
    offset_y_top = y_bottom_pt + (h_pt + rendered_h) / 2.0

    c.saveState()
    try:
        # Map SVG top-left (vb_x, vb_y) -> PDF (offset_x, offset_y_top), flipping Y downwards
        c.translate(offset_x, offset_y_top)
        c.scale(scale, -scale)
        c.translate(-vb_x, -vb_y)

        def _render_node(node: ET.Element, inherited: Dict[str, str], depth: int = 0) -> None:
            if depth > 24:
                return
            tag = node.tag.split("}")[-1].lower()
            if tag in ("defs", "metadata", "title", "desc", "namedview", "style"):
                return

            local = _parse_style_dict(node)
            if local.get("display", "").lower() == "none" or local.get("visibility", "").lower() == "hidden":
                return

            style = dict(inherited)
            # Combine nested opacity multiplicatively
            parent_op = _parse_number(inherited.get("opacity"), 1.0)
            style.update(local)
            if "opacity" in local:
                style["opacity"] = str(parent_op * _parse_number(local["opacity"], 1.0))

            transform = node.attrib.get("transform")
            if transform:
                c.saveState()
                _apply_transform(c, transform)

            try:
                if tag in ("svg", "g"):
                    for child in node:
                        _render_node(child, style, depth + 1)
                elif tag == "use":
                    href = node.attrib.get("href") or node.attrib.get("{http://www.w3.org/1999/xlink}href") or ""
                    if href.startswith("#") and href[1:] in id_map:
                        ux = _parse_number(node.attrib.get("x"), 0.0)
                        uy = _parse_number(node.attrib.get("y"), 0.0)
                        c.saveState()
                        if ux or uy:
                            c.translate(ux, uy)
                        _render_node(id_map[href[1:]], style, depth + 1)
                        c.restoreState()
                elif tag == "path":
                    d = node.attrib.get("d", "")
                    if d.strip():
                        p = _build_pdf_path_from_d(c, d)
                        _draw_styled_path(c, p, style, invert)
                elif tag == "rect":
                    rx = _parse_number(node.attrib.get("x"), 0.0)
                    ry = _parse_number(node.attrib.get("y"), 0.0)
                    rw = _parse_number(node.attrib.get("width"), 0.0)
                    rh = _parse_number(node.attrib.get("height"), 0.0)
                    if rw > 0 and rh > 0:
                        p = c.beginPath()
                        p.rect(rx, ry, rw, rh)
                        _draw_styled_path(c, p, style, invert)
                elif tag == "circle":
                    cx = _parse_number(node.attrib.get("cx"), 0.0)
                    cy = _parse_number(node.attrib.get("cy"), 0.0)
                    r = _parse_number(node.attrib.get("r"), 0.0)
                    if r > 0:
                        p = c.beginPath()
                        p.circle(cx, cy, r)
                        _draw_styled_path(c, p, style, invert)
                elif tag == "ellipse":
                    cx = _parse_number(node.attrib.get("cx"), 0.0)
                    cy = _parse_number(node.attrib.get("cy"), 0.0)
                    rx = _parse_number(node.attrib.get("rx"), 0.0)
                    ry = _parse_number(node.attrib.get("ry"), 0.0)
                    if rx > 0 and ry > 0:
                        p = c.beginPath()
                        p.ellipse(cx - rx, cy - ry, rx * 2.0, ry * 2.0)
                        _draw_styled_path(c, p, style, invert)
                elif tag in ("polygon", "polyline"):
                    nums = [float(v) for v in _NUM_RE.findall(node.attrib.get("points", ""))]
                    if len(nums) >= 4:
                        p = c.beginPath()
                        p.moveTo(nums[0], nums[1])
                        for k in range(2, len(nums) - 1, 2):
                            p.lineTo(nums[k], nums[k + 1])
                        if tag == "polygon":
                            p.close()
                        _draw_styled_path(c, p, style, invert)
                elif tag == "line":
                    x1 = _parse_number(node.attrib.get("x1"), 0.0)
                    y1 = _parse_number(node.attrib.get("y1"), 0.0)
                    x2 = _parse_number(node.attrib.get("x2"), 0.0)
                    y2 = _parse_number(node.attrib.get("y2"), 0.0)
                    p = c.beginPath()
                    p.moveTo(x1, y1)
                    p.lineTo(x2, y2)
                    _draw_styled_path(c, p, style, invert)
            finally:
                if transform:
                    c.restoreState()

        _render_node(root, {"fill": "#000000", "stroke": "none", "opacity": "1.0"})
        return True
    except Exception:
        return False
    finally:
        c.restoreState()

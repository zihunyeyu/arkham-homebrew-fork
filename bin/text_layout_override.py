"""
Interactive visual text layout metadata extraction and non-destructive override engine (v2).

Supports:
- Semantic block clustering with true card-template region bounds (for one-click region centering/alignment).
- Context-aware inline flow reflow: enlarging/shrinking selected glyphs inside a line smoothly reflows
  neighboring glyphs with baseline alignment and automatic right-edge wrapping (zero overlap).
- Vertical smart push-down: enlarging a line (e.g. a centered standalone line) or wrapping new lines
  automatically pushes subsequent lines in the same text box downward while keeping lines above fixed.
- Consistent rendering across web previews, PNG/JPG exports, PNP vector PDFs, and layered PSDs.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from bin.psd_exporter import _classify_metadata_item, _normalize_color


def _item_bbox(item: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x = float(item.get("x", 0) or 0) + float(item.get("offset_x", 0) or 0)
    y = float(item.get("y", 0) or 0) + float(item.get("offset_y", 0) or 0)
    w = float(item.get("width", 0) or 0)
    h = float(item.get("height", 0) or 0)
    fs = float(item.get("font_size", 16) or 16)
    if w <= 0:
        w = max(8.0, fs * 0.6)
    if h <= 0:
        h = max(10.0, fs)
    return (x, y, x + w, y + h)


def _get_region_bounds(
    region: str,
    width: int,
    height: int,
    card_type: str,
    block_bbox: Tuple[float, float, float, float],
) -> Tuple[float, float]:
    """Return the horizontal [left, right] bounds of the card template slot for a region."""
    bx0, by0, bx1, by1 = block_bbox
    is_landscape = width > height

    if is_landscape:
        if card_type in ("调查员", "调查员卡"):
            if region == "卡名与副标题":
                return (108.0, 548.0)
            if region in ("特性", "正文与风味"):
                return (608.0, 1012.0)
            if region == "页脚与编号":
                return (575.0, 1008.0)
        elif card_type in ("调查员背面", "调查员卡背"):
            if region == "卡名与副标题":
                return (510.0, 995.0)
            if region == "正文与风味":
                # Top half sits to the right of the portrait; lower half spans full width
                if by0 < height * 0.52 and bx0 > width * 0.35:
                    return (420.0, 988.0)
                return (60.0, 988.0)
        else:
            if region in ("卡名与副标题", "特性", "正文与风味"):
                return (60.0, float(width) - 60.0)
    else:
        # Portrait cards (739 x 1049)
        if region == "卡名与副标题":
            if card_type in ("支援卡", "事件卡"):
                return (120.0, float(width) - 120.0)
            return (70.0, float(width) - 70.0)
        if region in ("特性", "正文与风味"):
            return (64.0, float(width) - 64.0)
        if region == "页脚与编号":
            return (45.0, float(width) - 45.0)

    # Default: fall back to the block's own span with small padding
    return (max(0.0, bx0), min(float(width), bx1))


def _cluster_region_items(
    region: str,
    entries: List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]],
) -> List[List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]]]:
    """Split items within a semantic region into clickable logical blocks."""
    if not entries:
        return []

    ordered = sorted(entries, key=lambda e: (round(e[2][1] / 6.0), e[2][0]))

    lines: List[List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]]] = []
    for entry in ordered:
        _, item, (x0, y0, x1, y1) = entry
        fs = float(item.get("font_size", 20) or 20)
        placed = False
        for line in lines:
            ly = sum(e[2][1] for e in line) / len(line)
            lfs = max(float(e[1].get("font_size", 20) or 20) for e in line)
            if abs(y0 - ly) <= max(8.0, min(fs, lfs) * 0.55):
                line.append(entry)
                placed = True
                break
        if not placed:
            lines.append([entry])

    split_lines: List[List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]]] = []
    for line in lines:
        line.sort(key=lambda e: e[2][0])
        seg = [line[0]]
        for cur in line[1:]:
            prev = seg[-1]
            prev_fs = float(prev[1].get("font_size", 20) or 20)
            cur_fs = float(cur[1].get("font_size", 20) or 20)
            gap = cur[2][0] - prev[2][2]
            gap_threshold = max(prev_fs, cur_fs) * (1.25 if region in ("数值与费用", "页脚与编号") else 3.2)
            if gap > gap_threshold:
                split_lines.append(seg)
                seg = [cur]
            else:
                seg.append(cur)
        split_lines.append(seg)

    if region in ("卡名与副标题", "数值与费用", "特性", "页脚与编号"):
        return split_lines

    blocks: List[List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]]] = []
    for seg in split_lines:
        sx0 = min(e[2][0] for e in seg)
        sy0 = min(e[2][1] for e in seg)
        sx1 = max(e[2][2] for e in seg)
        sfs = max(float(e[1].get("font_size", 24) or 24) for e in seg)
        merged = False
        for blk in blocks:
            bx0 = min(e[2][0] for e in blk)
            by1 = max(e[2][3] for e in blk)
            bx1 = max(e[2][2] for e in blk)
            bfs = max(float(e[1].get("font_size", 24) or 24) for e in blk)
            horiz_overlap = min(sx1, bx1) - max(sx0, bx0) > -max(sfs, bfs) * 2.0
            vert_close = (sy0 - by1) <= max(sfs, bfs) * 1.85
            if horiz_overlap and vert_close:
                blk.extend(seg)
                merged = True
                break
        if not merged:
            blocks.append(list(seg))
    return blocks


def extract_text_layout(card: Any, card_json: Dict[str, Any]) -> Dict[str, Any]:
    """Extract JSON-serializable glyph hitboxes and logical clickable blocks from a rendered Card."""
    if card is None or getattr(card, "image", None) is None:
        return {"width": 0, "height": 0, "items": [], "blocks": []}

    width, height = card.image.size
    card_type = str((card_json or {}).get("type") or "")
    metadata = card.get_text_layer_metadata() or []

    items: List[Dict[str, Any]] = []
    by_region: Dict[str, List[Tuple[int, Dict[str, Any], Tuple[float, float, float, float]]]] = {}

    for idx, meta in enumerate(metadata):
        if meta.get("type") == "image":
            continue
        text = str(meta.get("text") or "")
        if not text:
            continue
        x0, y0, x1, y1 = _item_bbox(meta)
        region = _classify_metadata_item(meta, width, height, card_type)
        items.append({
            "idx": idx,
            "text": text,
            "x": round(x0, 2),
            "y": round(y0, 2),
            "w": round(x1 - x0, 2),
            "h": round(y1 - y0, 2),
            "font": str(meta.get("font") or ""),
            "font_size": int(meta.get("font_size") or 16),
            "region": region,
        })
        by_region.setdefault(region, []).append((idx, meta, (x0, y0, x1, y1)))

    region_order = [
        "卡名与副标题",
        "特性",
        "数值与费用",
        "正文与风味",
        "页脚与编号",
        "装饰与图标",
    ]

    blocks: List[Dict[str, Any]] = []
    block_seq = 0
    for region in region_order:
        clusters = _cluster_region_items(region, by_region.get(region, []))
        for cluster in clusters:
            indices = [e[0] for e in cluster]
            bx0 = min(e[2][0] for e in cluster)
            by0 = min(e[2][1] for e in cluster)
            bx1 = max(e[2][2] for e in cluster)
            by1 = max(e[2][3] for e in cluster)
            r_left, r_right = _get_region_bounds(region, width, height, card_type, (bx0, by0, bx1, by1))
            snippet = "".join(str(e[1].get("text") or "") for e in cluster).strip()
            short_text = snippet[:14] + ("…" if len(snippet) > 14 else "")
            short_region = region.split("与")[0]
            blocks.append({
                "id": f"block_{block_seq}",
                "label": f"{short_region} · {short_text}" if short_text else short_region,
                "region": region,
                "text": snippet,
                "indices": indices,
                "bbox": [round(bx0, 1), round(by0, 1), round(bx1, 1), round(by1, 1)],
                "region_bounds": [round(r_left, 1), round(r_right, 1)],
            })
            block_seq += 1

    return {
        "width": width,
        "height": height,
        "items": items,
        "blocks": blocks,
    }


def _measure_advance(font_manager: Any, font_name: str, font_size: int, text: str, fallback: float) -> float:
    try:
        font = font_manager.get_font(font_name, max(6, int(font_size))) if font_manager else None
        if font is not None:
            adv = float(font.getlength(text))
            if adv > 0:
                return adv
    except Exception:
        pass
    return max(4.0, fallback)


def _split_indices_into_lines(
    indices: List[int],
    render_list: List[Any],
) -> List[List[int]]:
    """Group render_list indices into visual lines (top-to-bottom, left-to-right)."""
    from rich_text_render.VirtualTextBox import TextObject

    valid = [i for i in indices if 0 <= i < len(render_list) and isinstance(render_list[i].obj, TextObject)]
    if not valid:
        return []

    ordered = sorted(valid, key=lambda i: (round(float(render_list[i].y) / 6.0), float(render_list[i].x)))
    lines: List[List[int]] = []
    for idx in ordered:
        it = render_list[idx]
        y0 = float(it.y) + float(it.obj.offset_y)
        fs = float(it.obj.font_size or 20)
        placed = False
        for line in lines:
            ly = sum(float(render_list[j].y) + float(render_list[j].obj.offset_y) for j in line) / len(line)
            lfs = max(float(render_list[j].obj.font_size or 20) for j in line)
            if abs(y0 - ly) <= max(8.0, min(fs, lfs) * 0.55):
                line.append(idx)
                placed = True
                break
        if not placed:
            lines.append([idx])

    for line in lines:
        line.sort(key=lambda i: float(render_list[i].x) + float(render_list[i].obj.offset_x))
    lines.sort(key=lambda ln: min(float(render_list[i].y) + float(render_list[i].obj.offset_y) for i in ln))
    return lines


def _find_containing_block(
    selected_indices: List[int],
    blocks: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    sel = set(selected_indices)
    best = None
    best_overlap = 0
    for blk in blocks:
        overlap = len(sel.intersection(blk.get("indices") or []))
        if overlap > best_overlap:
            best_overlap = overlap
            best = blk
    return best


def _apply_single_override(
    override: Dict[str, Any],
    render_list: List[Any],
    font_manager: Any,
    blocks: List[Dict[str, Any]],
    canvas_width: int,
    canvas_height: int,
    card_type: str,
) -> None:
    """Mutate render_list items in-place according to one override rule with context-aware reflow."""
    raw_indices = override.get("indices")
    if not isinstance(raw_indices, list) or not raw_indices:
        return
    selected_indices = sorted({int(i) for i in raw_indices if isinstance(i, (int, float))})
    sel_lines = _split_indices_into_lines(selected_indices, render_list)
    if not sel_lines:
        return

    selected_set = {i for ln in sel_lines for i in ln}
    dx = float(override.get("dx", 0) or 0)
    dy = float(override.get("dy", 0) or 0)
    font_size_delta = int(override.get("font_size_delta", 0) or 0)
    letter_spacing = float(override.get("letter_spacing", 0) or 0)
    line_height_delta = float(override.get("line_height_delta", 0) or 0)
    fill_width = float(override.get("fill_width", 0) or 0)
    wrap_width = float(override.get("wrap_width", 0) or 0)
    align = str(override.get("align") or "").lower()  # '', 'left', 'center', 'right'
    merge_line = bool(override.get("merge_line", False))
    break_before = {int(i) for i in (override.get("break_before") or []) if isinstance(i, (int, float))}

    # Locate containing block for region bounds and smart flow reflow / vertical push-down
    containing_block = _find_containing_block(selected_indices, blocks)
    if containing_block is not None:
        block_indices = containing_block["indices"]
        box_left, box_right = containing_block["region_bounds"]
        block_region = containing_block["region"]
    else:
        block_indices = selected_indices
        bx0 = min(float(render_list[i].x) for i in selected_indices)
        bx1 = max(float(render_list[i].x) + float(render_list[i].obj.width or 16) for i in selected_indices)
        by0 = min(float(render_list[i].y) for i in selected_indices)
        by1 = max(float(render_list[i].y) + float(render_list[i].obj.height or 16) for i in selected_indices)
        box_left, box_right = _get_region_bounds("正文与风味", canvas_width, canvas_height, card_type, (bx0, by0, bx1, by1))
        block_region = "正文与风味"

    block_lines = _split_indices_into_lines(block_indices, render_list)
    if not block_lines:
        block_lines = sel_lines

    # Capture original font sizes & advance widths for the entire containing block
    orig_fs: Dict[int, int] = {}
    orig_adv: Dict[int, float] = {}
    for ln in block_lines:
        for k, idx in enumerate(ln):
            it = render_list[idx]
            orig_fs[idx] = max(6, int(it.obj.font_size or 16))
            if k + 1 < len(ln):
                adv = float(render_list[ln[k + 1]].x) - float(it.x)
                if adv <= 0:
                    adv = float(it.obj.width or orig_fs[idx])
            else:
                adv = float(it.obj.width or orig_fs[idx])
            orig_adv[idx] = max(4.0, adv)

    # Apply font_size_delta to selected glyphs & compute updated advances
    new_fs: Dict[int, int] = dict(orig_fs)
    new_adv: Dict[int, float] = dict(orig_adv)
    for idx in selected_set:
        if idx not in orig_fs:
            continue
        old_s = orig_fs[idx]
        nxt_s = max(6, old_s + font_size_delta)
        new_fs[idx] = nxt_s
        if nxt_s != old_s:
            it = render_list[idx]
            it.obj.font_size = nxt_s
            scale = nxt_s / float(old_s)
            it.obj.width = max(1, int(round((it.obj.width or old_s) * scale)))
            it.obj.height = max(1, int(round((it.obj.height or old_s) * scale)))
            new_adv[idx] = _measure_advance(
                font_manager, it.obj.font_name, nxt_s, it.obj.text, orig_adv[idx] * scale
            )

    # Check if this is purely a dx/dy translation with no reflow/alignment
    needs_reflow = bool(
        font_size_delta != 0
        or letter_spacing != 0
        or line_height_delta != 0
        or fill_width > 0
        or wrap_width > 0
        or align in ("left", "center", "right")
        or merge_line
        or break_before
    )

    if not needs_reflow:
        for idx in selected_set:
            render_list[idx].x = float(render_list[idx].x) + dx
            render_list[idx].y = float(render_list[idx].y) + dy
        return

    # Determine which block lines are touched by selected_set
    touched_line_ids = [li for li, ln in enumerate(block_lines) if any(idx in selected_set for idx in ln)]
    if not touched_line_ids:
        return

    # Measure base line pitch of the containing block
    block_line_ys = [min(float(render_list[i].y) for i in ln) for ln in block_lines]
    if len(block_line_ys) >= 2:
        pitches = [block_line_ys[i + 1] - block_line_ys[i] for i in range(len(block_line_ys) - 1) if block_line_ys[i + 1] > block_line_ys[i]]
        base_pitch = sum(pitches) / len(pitches) if pitches else 34.0
    else:
        max_s = max(new_fs[i] for i in selected_set)
        base_pitch = max(14.0, max_s * 1.15)

    # Helper to detect if a line was originally centered within [box_left, box_right]
    box_center = (box_left + box_right) / 2.0
    box_span = max(40.0, box_right - box_left)

    def _is_line_centered(ln: List[int]) -> bool:
        if not ln:
            return False
        lx0 = float(render_list[ln[0]].x)
        lx1 = float(render_list[ln[-1]].x) + orig_adv[ln[-1]]
        lw = lx1 - lx0
        # Full-width paragraph lines are left-aligned, not centered
        if block_region == "正文与风味" and lw > box_span * 0.84:
            return False
        if block_region in ("卡名与副标题", "特性"):
            return True
        return abs(((lx0 + lx1) / 2.0) - box_center) <= 26.0 and lx0 > box_left + 16.0

    # --- Case 1: Explicit multi-line restructuring (merge_line / break_before / wrap_width) ---
    if merge_line or break_before or wrap_width > 0:
        first_ti = touched_line_ids[0]
        last_ti = touched_line_ids[-1]
        orig_top = block_line_ys[first_ti]
        orig_left = min(float(render_list[i].x) for i in block_lines[first_ti])
        orig_span_h = (block_line_ys[last_ti] - orig_top) + max(orig_fs[i] for i in block_lines[last_ti])

        # Gather all items across the touched lines (or just selected if subset)
        is_whole_touched = all(idx in selected_set for ti in range(first_ti, last_ti + 1) for idx in block_lines[ti])
        working_lines: List[List[int]] = (
            [[idx for ti in range(first_ti, last_ti + 1) for idx in block_lines[ti]]]
            if (merge_line and is_whole_touched)
            else ([list(ln) for ln in sel_lines] if not is_whole_touched else [list(block_lines[ti]) for ti in range(first_ti, last_ti + 1)])
        )
        if merge_line and not is_whole_touched:
            working_lines = [[idx for ln in sel_lines for idx in ln]]

        if break_before:
            broken: List[List[int]] = []
            for ln in working_lines:
                cur: List[int] = []
                for idx in ln:
                    if idx in break_before and cur:
                        broken.append(cur)
                        cur = [idx]
                    else:
                        cur.append(idx)
                if cur:
                    broken.append(cur)
            working_lines = broken

        if wrap_width > 0:
            flat_all = [idx for ln in working_lines for idx in ln]
            wrapped: List[List[int]] = []
            cur_ln: List[int] = []
            cur_w = 0.0
            for idx in flat_all:
                adv = new_adv[idx]
                ls = letter_spacing if idx in selected_set else 0.0
                step = adv + (ls if cur_ln else 0.0)
                if cur_ln and (cur_w + step > wrap_width or idx in break_before):
                    wrapped.append(cur_ln)
                    cur_ln = [idx]
                    cur_w = adv
                else:
                    cur_ln.append(idx)
                    cur_w += step
            if cur_ln:
                wrapped.append(cur_ln)
            working_lines = wrapped

        line_pitch = max(10.0, base_pitch + line_height_delta + (font_size_delta * 1.1 if font_size_delta > 0 else 0.0))
        first_break_drop = line_pitch if (working_lines and working_lines[0] and working_lines[0][0] in break_before) else 0.0

        for wi, ln in enumerate(working_lines):
            y_base = orig_top + first_break_drop + wi * line_pitch + dy
            line_max_fs = max(new_fs[i] for i in ln)
            ls_total = sum(letter_spacing for i in ln[:-1] if i in selected_set)
            base_w = sum(new_adv[i] for i in ln) + ls_total
            extra_gap = 0.0
            if fill_width > 0 and len(ln) > 1:
                extra_gap = (fill_width - base_w) / float(len(ln) - 1)
                total_w = fill_width
            else:
                total_w = base_w

            if align == "center":
                x_cur = box_center - total_w / 2.0 + dx
            elif align == "right":
                x_cur = box_right - total_w + dx
            elif align == "left":
                x_cur = box_left + dx
            else:
                x_cur = orig_left + dx

            for idx in ln:
                render_list[idx].x = x_cur
                render_list[idx].y = y_base + (line_max_fs - new_fs[idx]) * 0.82
                x_cur += new_adv[idx] + (letter_spacing if idx in selected_set else 0.0) + extra_gap

        # Push down all lines strictly below last_ti if vertical span grew
        new_last_y = orig_top + first_break_drop + max(0, len(working_lines) - 1) * line_pitch
        new_span_h = (new_last_y - orig_top) + (max(new_fs[i] for i in working_lines[-1]) if working_lines else 0.0)
        push_down = max(0.0, new_span_h - orig_span_h)
        if push_down > 0.5:
            for li in range(last_ti + 1, len(block_lines)):
                for idx in block_lines[li]:
                    render_list[idx].y = float(render_list[idx].y) + push_down
        return

    # --- Case 2: Context-aware line-by-line reflow + baseline alignment + smart push-down ---
    # Upper lines (li < touched_line_ids[0]) remain 100% untouched.
    cumulative_push_y = 0.0
    first_ti = touched_line_ids[0]
    touched_index_order = {ti: pos for pos, ti in enumerate(touched_line_ids)}

    for li in range(first_ti, len(block_lines)):
        ln = block_lines[li]
        orig_y = block_line_ys[li]

        if li not in touched_index_order:
            # Untouched line BELOW a touched line: shift smoothly downward by cumulative_push_y
            if cumulative_push_y > 0.5:
                for idx in ln:
                    render_list[idx].y = float(render_list[idx].y) + cumulative_push_y
            continue

        t_pos = touched_index_order[li]
        orig_line_left = float(render_list[ln[0]].x)
        orig_max_fs = max(orig_fs[i] for i in ln)
        new_max_fs = max(new_fs[i] for i in ln)
        line_centered = (align == "center") or (align == "" and _is_line_centered(ln))

        # Auto-wrap this line if enlarging glyphs or letter_spacing causes it to overflow box_right
        # (Only wrap for multi-word body/flavor lines; never auto-split single-line titles unless wrap_width set)
        can_auto_wrap = (block_region == "正文与风味" and len(ln) > 1 and not fill_width)
        max_allowed_w = max(80.0, box_right - (box_left if line_centered else orig_line_left))

        sub_lines: List[List[int]] = []
        if can_auto_wrap:
            cur_sub: List[int] = []
            cur_w = 0.0
            for idx in ln:
                adv = new_adv[idx]
                ls = letter_spacing if idx in selected_set else 0.0
                step = adv + (ls if cur_sub else 0.0)
                if cur_sub and cur_w + step > max_allowed_w + 4.0:
                    sub_lines.append(cur_sub)
                    cur_sub = [idx]
                    cur_w = adv
                else:
                    cur_sub.append(idx)
                    cur_w += step
            if cur_sub:
                sub_lines.append(cur_sub)
        else:
            sub_lines = [ln]

        sub_pitch = max(12.0, max(base_pitch, new_max_fs * 1.15) + line_height_delta)
        y_line_start = orig_y + cumulative_push_y + t_pos * line_height_delta + dy

        for si, sln in enumerate(sub_lines):
            y_sub = y_line_start + si * sub_pitch
            sub_max_fs = max(new_fs[i] for i in sln)
            ls_total = sum(letter_spacing for i in sln[:-1] if i in selected_set)
            base_w = sum(new_adv[i] for i in sln) + ls_total
            extra_gap = 0.0
            if fill_width > 0 and len(sln) > 1:
                extra_gap = (fill_width - base_w) / float(len(sln) - 1)
                total_w = fill_width
            else:
                total_w = base_w

            if align == "center" or (align == "" and line_centered):
                x_cur = box_center - total_w / 2.0 + dx
            elif align == "right":
                x_cur = box_right - total_w + dx
            elif align == "left":
                x_cur = box_left + dx
            else:
                # Left-anchored reflow (keeps left edge stable; if partial inline selection, only dx shifts selected)
                x_cur = (box_left if si > 0 else orig_line_left) + dx

            for idx in sln:
                render_list[idx].x = x_cur
                # Baseline alignment so mixed big & small fonts sit cleanly on the same line
                render_list[idx].y = y_sub + (sub_max_fs - new_fs[idx]) * 0.82
                x_cur += new_adv[idx] + (letter_spacing if idx in selected_set else 0.0) + extra_gap

        # Compute vertical growth caused by this line's font enlargement or extra wrapped lines
        height_growth = max(0.0, (new_max_fs - orig_max_fs) * 1.15)
        extra_wrap_h = max(0, len(sub_lines) - 1) * sub_pitch
        cumulative_push_y += height_growth + extra_wrap_h


def _redraw_render_list_on_image(
    base_image: Image.Image,
    render_list: List[Any],
    font_manager: Any,
) -> Image.Image:
    """Re-render all TextObjects and inline ImageObjects from render_list onto base_image."""
    from rich_text_render.VirtualTextBox import ImageObject, TextObject
    from enhanced_draw import EnhancedDraw

    canvas = base_image.convert("RGBA")
    enhanced_items = []
    fast_items = []
    image_items = []

    for item in render_list:
        obj = item.obj
        if isinstance(obj, ImageObject):
            if obj.image is not None:
                x = int(round(float(item.x) + float(obj.offset_x)))
                y = int(round(float(item.y) + float(obj.offset_y)))
                w = max(1, int(obj.width or obj.image.size[0]))
                h = max(1, int(obj.height or obj.image.size[1]))
                resized = obj.image.resize((w, h), Image.Resampling.LANCZOS) if obj.image.size != (w, h) else obj.image
                image_items.append((x, y, resized))
            continue

        if not isinstance(obj, TextObject) or not obj.text:
            continue

        x = float(item.x) + float(obj.offset_x)
        y = float(item.y) + float(obj.offset_y)
        font_size = max(6, int(obj.font_size or 16))
        font = font_manager.get_font(obj.font_name, font_size) if font_manager else None
        if font is None:
            continue

        color = _normalize_color(obj.color)
        border_color = _normalize_color(obj.border_color)
        border_width = int(obj.border_width or 0)
        try:
            opacity = max(0, min(100, int(obj.opacity)))
        except (ValueError, TypeError):
            opacity = 100

        effects = []
        if isinstance(obj.effects, list):
            for eff in obj.effects:
                if isinstance(eff, dict):
                    cfg = eff.copy()
                    if "color" in cfg:
                        cfg["color"] = _normalize_color(cfg["color"])
                    effects.append(cfg)

        use_enhanced = (opacity != 100) or bool(effects)
        if use_enhanced and border_width > 0:
            effects = [{"type": "stroke", "size": max(1, border_width), "opacity": 100, "color": border_color}] + effects

        if use_enhanced:
            enhanced_items.append(((x, y), obj.text, font, color, opacity, effects))
        else:
            fast_items.append((x, y, obj.text, font, color, border_width, border_color))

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


def apply_layout_overrides(
    workspace_manager: Any,
    card: Any,
    json_data: Dict[str, Any],
    *,
    for_preview: bool = False,
) -> None:
    """Apply saved layout_overrides to a rendered Card in-place (image + last_render_list)."""
    overrides = (json_data or {}).get("layout_overrides")
    if not isinstance(overrides, list) or not overrides:
        return
    if card is None or not hasattr(card, "last_render_list") or not card.last_render_list:
        return

    layout_info = extract_text_layout(card, json_data)
    blocks = layout_info.get("blocks") or []
    width, height = card.image.size
    card_type = str((json_data or {}).get("type") or "")

    render_list = card.last_render_list
    for ov in overrides:
        if isinstance(ov, dict):
            _apply_single_override(
                ov,
                render_list,
                workspace_manager.font_manager,
                blocks,
                width,
                height,
                card_type,
            )

    clean_json = deepcopy(json_data)
    clean_json.pop("layout_overrides", None)
    base_card = workspace_manager.generate_card_image(clean_json, silence=True, for_preview=for_preview)
    if base_card is None or base_card.image is None:
        return

    language = json_data.get("language", "zh")
    with workspace_manager.card_lock:
        workspace_manager.font_manager.set_lang(language)
        rebuilt = _redraw_render_list_on_image(base_card.image, render_list, workspace_manager.font_manager)

    card.image = rebuilt
    if for_preview:
        # The raster redraw copies the base. Keep it untouched for this preview only.
        card._preview_base_image = getattr(base_card, "_preview_base_image", base_card.image)

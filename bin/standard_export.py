"""Standardized card serialization, image rendering, and generic HTTP push relay.

Produces standard ArkhamDB / arkham.build JSON data and rendered card images
(WebP or PNG) without mutating source .card files or hardcoding any downstream
target URL, port, auth header, or proprietary payload field.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from bin.card2arkhamdb import Card2ArkhamDBConverter
from bin.content_package_manager import ContentPackageManager
from bin.incremental_export import has_custom_back, inactive_custom_back

SCHEMA_VERSION = "arkham-homebrew-push/v1"
_RENDER_LOCK = threading.RLock()

_PER_INVESTIGATOR_RE = re.compile(
    r"(?:<调查员人数>|<调查员>|<per>|🕵️|\[per_investigator\])",
    re.IGNORECASE,
)
_DASH_TOKENS = {"-", "—", "–", "－", "无", "none", "null"}
_UNIQUE_RE = re.compile(r"(?:🏅|<独特>|<uni>)", re.IGNORECASE)
_CODE_UNSAFE_RE = re.compile(r"[:/\\?*\"<>|\s]+")

_TEXT_TOKEN_REPLACEMENTS: List[Tuple[str, str]] = [
    # Action / trigger icons
    (r"(?:➡️|<启动>|<行动触发>|<箭头>|<act>)", "[action]"),
    (r"(?:⭕|<反应>|<反应触发>|<rea>)", "[reaction]"),
    (r"(?:⚡|<免费>|<免费触发>|<fre>)", "[free]"),
    (r"(?:<快速>|<fast>)", "[fast]"),
    (r"(?:🕵️|<调查员人数>|<调查员>|<per>)", "[per_investigator]"),
    # Skill icons
    (r"(?:🧠|<脑>|<意志>|<wil>)", "[willpower]"),
    (r"(?:📚|<书>|<智慧>|<int>)", "[intellect]"),
    (r"(?:👊|<拳>|<战斗>|<com>)", "[combat]"),
    (r"(?:🦶|<脚>|<敏捷>|<agi>)", "[agility]"),
    (r"(?:❓|<\?>|<百搭>|<狂野>|<wild>)", "[wild]"),
    # Chaos tokens
    (r"(?:💀|<骷髅>|<sku>)", "[skull]"),
    (r"(?:👤|<异教徒>|<cul>)", "[cultist]"),
    (r"(?:📜|<石板>|<碑匾>|<tab>)", "[tablet]"),
    (r"(?:👹|<古神>|<古老者>|<mon>)", "[elder_thing]"),
    (r"(?:🐙|<触手>|<大失败>|<ten>)", "[auto_fail]"),
    (r"(?:⭐|<旧印>|<远古印记>|<大成功>|<eld>)", "[elder_sign]"),
    (r"(?:🌟|<祝福>|<ble>)", "[bless]"),
    (r"(?:🌑|<诅咒>|<cur>)", "[curse]"),
    (r"(?:❄️|<雪花>|<frost>)", "[frost]"),
    # Factions & codex
    (r"(?:🛡️|<守护者>|<守卫者>|<gua>)", "[guardian]"),
    (r"(?:🔍|<探求者>|<see>)", "[seeker]"),
    (r"(?:🚶|<流浪者>|<rog>)", "[rogue]"),
    (r"(?:🧘|<潜修者>|<mys>)", "[mystic]"),
    (r"(?:🏕️|<生存者>|<求生者>|<sur>)", "[survivor]"),
    (r"(?:📖|<抄本>|<codex>)", "[codex]"),
    # Structural helpers
    (r"<arrow>", "→"),
    (r"<nbsp>", " "),
    (r"<upg>|<升级>", "□"),
    (r"☐", "□"),
]

_COMPILED_TOKEN_REPLACEMENTS = [
    (re.compile(pattern, re.IGNORECASE), repl)
    for pattern, repl in _TEXT_TOKEN_REPLACEMENTS
]

_SKILL_KEY_MAP = {
    "意志": "skill_willpower",
    "智力": "skill_intellect",
    "战力": "skill_combat",
    "敏捷": "skill_agility",
    "狂野": "skill_wild",
}

_ALL_SKILL_KEYS = (
    "skill_willpower",
    "skill_intellect",
    "skill_combat",
    "skill_agility",
    "skill_wild",
)


def clean_card_name(name: Any) -> str:
    """Strip unique markers from a card name."""
    if not isinstance(name, str):
        return ""
    return _UNIQUE_RE.sub("", name).strip()


def safe_filename_stem(code: str) -> str:
    """Convert any card or pack code into a cross-platform safe filename stem."""
    raw = str(code or "").strip().lstrip(":")
    if not raw:
        return "card"
    cleaned = _CODE_UNSAFE_RE.sub("_", raw).strip("._")
    return cleaned or "card"


def safe_slug(raw: str, fallback: str = "custom-pack") -> str:
    """Convert arbitrary text into a safe pack code slug."""
    text = str(raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9_-]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-_")
    if text:
        return text
    if raw:
        digest = hashlib.sha1(str(raw).encode("utf-8")).hexdigest()[:8]
        return f"pack-{digest}"
    return fallback


def parse_arkham_number(value: Any, *, allow_dreaming: bool = False) -> Tuple[Optional[int], bool]:
    """Parse an Arkham Horror numeric value into (int | None, per_investigator).

    Conventions:
      - Dynamic X / -2 -> (-2, per_investigator)
      - Missing / '-' / '—' / -1 -> (None, False)
      - Exact 0 / '0' -> (0, per_investigator)
      - Integer / numeric string with optional <调查员> -> (int, per_investigator)
    """
    if value is None or isinstance(value, bool):
        return None, False

    if isinstance(value, (int, float)):
        num = int(value)
        if num == -1:
            return None, False
        if num == -2:
            return -2, False
        if allow_dreaming and num == -5:
            return -5, False
        if num < 0:
            return num, False
        return num, False

    text = str(value).strip()
    if not text:
        return None, False

    per_inv = bool(_PER_INVESTIGATOR_RE.search(text))
    stripped = _PER_INVESTIGATOR_RE.sub("", text).strip()
    if not stripped or stripped.lower() in _DASH_TOKENS:
        return None, False

    if stripped.upper() == "X" or stripped == "-2":
        return -2, per_inv
    if stripped == "-1":
        return None, False

    match = re.search(r"-?\d+", stripped)
    if not match:
        return None, False
    num = int(match.group(0))
    if num == -1:
        return None, False
    return num, per_inv


def normalize_arkham_text(text: Any, card_name: str = "") -> str:
    """Normalize emoji, HTML, and shorthand tags into ArkhamDB bracket tokens."""
    if not isinstance(text, str) or not text:
        return ""

    result = re.sub(r"<font[^>]*>\s*☐\s*</font>", "□", text)
    for compiled, repl in _COMPILED_TOKEN_REPLACEMENTS:
        result = compiled.sub(repl, result)

    if card_name:
        result = result.replace("<fullname>", card_name).replace("<名称>", card_name)

    result = re.sub(r"<t>(.*?)</t>", r"[[\1]]", result, flags=re.IGNORECASE | re.DOTALL)
    result = re.sub(r"<trait>(.*?)</trait>", r"[[\1]]", result, flags=re.IGNORECASE | re.DOTALL)
    result = re.sub(r"\{([^}]+)\}", r"[[\1]]", result)
    result = re.sub(r"【([^】]+)】", r"<b>\1</b>", result)
    result = re.sub(r"\n?<par>\n?", "\n", result, flags=re.IGNORECASE)
    return result


def extract_real_name(raw_card: Dict[str, Any], fallback_name: str, side: str = "front") -> str:
    """Extract canonical English name if available, otherwise fall back to clean name."""
    back = raw_card.get("back") if isinstance(raw_card.get("back"), dict) else {}
    if raw_card.get("language") == "en":
        original = back if side == "back" else raw_card
        return clean_card_name(original.get("name")) or fallback_name
    translations = raw_card.get("translations")
    if isinstance(translations, dict):
        en = translations.get("en")
        if isinstance(en, dict):
            fields = en.get(side)
            name = clean_card_name(fields.get("name")) if isinstance(fields, dict) else ""
            if not name and side == "back" and back.get("name") and back["name"] == raw_card.get("name"):
                front = en.get("front")
                if isinstance(front, dict):
                    name = clean_card_name(front.get("name"))
            return name or fallback_name
    return fallback_name


def resolve_stable_code(
    raw_card: Dict[str, Any],
    card_path: str = "",
    position: int = 1,
    pack_code: str = "",
) -> str:
    """Determine a stable, deterministic card code without generating random UUIDs."""
    build_code = str(raw_card.get("build_code") or "").strip()
    if build_code:
        return build_code

    tts_cfg = raw_card.get("tts_config")
    if isinstance(tts_cfg, dict):
        script_id = str(tts_cfg.get("script_id") or "").strip()
        if script_id:
            return script_id

    card_number = str(raw_card.get("card_number") or "").strip()
    if card_number:
        normalized_num = re.sub(r"\s+", "-", card_number)
        if re.search(r"[a-zA-Z]", normalized_num):
            return normalized_num
        if pack_code and normalized_num.isdigit():
            return f":{pack_code}:{int(normalized_num):03d}"
        return normalized_num

    if pack_code:
        return f":{pack_code}:{max(1, int(position or 1)):03d}"

    stem = Path(card_path).stem if card_path else clean_card_name(raw_card.get("name")) or "card"
    digest = hashlib.sha1((card_path or stem).encode("utf-8")).hexdigest()[:8].upper()
    return f"CARD-{digest}"


def _normalize_single_side_fields(
    out: Dict[str, Any],
    raw_side: Dict[str, Any],
    *,
    name_source: Dict[str, Any],
    side: str = "front",
) -> Dict[str, Any]:
    """Ensure core fields, numeric conventions, and text tokens conform to ArkhamDB spec."""
    clean_name = clean_card_name(out.get("name") or raw_side.get("name") or "")
    out["name"] = clean_name
    out["real_name"] = extract_real_name(name_source, clean_name, side)
    out.setdefault("subname", str(raw_side.get("subtitle") or ""))
    out.setdefault("illustrator", str(raw_side.get("illustrator") or ""))
    out.setdefault("is_unique", bool(_UNIQUE_RE.search(str(raw_side.get("name") or ""))))
    out.setdefault("quantity", int(raw_side.get("quantity") or 1))
    out.setdefault("position", int(out.get("position") or 1))
    out["traits"] = out.get("traits") or None

    for key in ("text", "flavor", "back_text", "back_flavor", "customization_text"):
        if key in out and isinstance(out[key], str):
            out[key] = normalize_arkham_text(out[key], clean_name)
    out.setdefault("text", "")
    out.setdefault("flavor", "")

    type_code = out.get("type_code", "")

    # Strip local file:// URLs that are unusable by downstream consumers
    for url_key in ("image_url", "thumbnail_url", "back_image_url", "back_thumbnail_url"):
        val = out.get(url_key)
        if isinstance(val, str) and val.startswith("file://"):
            out.pop(url_key, None)

    if type_code == "investigator":
        attrs = raw_side.get("attribute")
        if isinstance(attrs, list) and len(attrs) >= 4:
            out["skill_willpower"] = parse_arkham_number(attrs[0])[0]
            out["skill_intellect"] = parse_arkham_number(attrs[1])[0]
            out["skill_combat"] = parse_arkham_number(attrs[2])[0]
            out["skill_agility"] = parse_arkham_number(attrs[3])[0]
        raw_health = raw_side.get("health")
        raw_sanity = raw_side.get("sanity") if raw_side.get("sanity") is not None else raw_side.get("horror")
        out["health"] = parse_arkham_number(raw_health)[0]
        out["sanity"] = parse_arkham_number(raw_sanity)[0]
        out["double_sided"] = True
        back = raw_side.get("back")
        if isinstance(back, dict) and back.get("type") in ("调查员背面", "调查员卡背"):
            out.setdefault("back_name", clean_name)
            out.setdefault("back_subname", str(raw_side.get("subtitle") or ""))

    elif type_code == "asset":
        cost_val, _ = parse_arkham_number(raw_side.get("cost"), allow_dreaming=True)
        out["cost"] = cost_val
        out["health"] = parse_arkham_number(raw_side.get("health"))[0]
        raw_sanity = raw_side.get("sanity") if raw_side.get("sanity") is not None else raw_side.get("horror")
        out["sanity"] = parse_arkham_number(raw_sanity)[0]
        _apply_skill_icons(out, raw_side)

    elif type_code == "event":
        cost_val, _ = parse_arkham_number(raw_side.get("cost"), allow_dreaming=True)
        out["cost"] = cost_val
        _apply_skill_icons(out, raw_side)

    elif type_code == "skill":
        _apply_skill_icons(out, raw_side)

    elif type_code == "enemy":
        fight_val, fight_per = parse_arkham_number(raw_side.get("attack"))
        health_val, health_per = parse_arkham_number(raw_side.get("enemy_health"))
        evade_val, evade_per = parse_arkham_number(raw_side.get("evade"))
        dmg_val, _ = parse_arkham_number(raw_side.get("enemy_damage"))
        hor_val, _ = parse_arkham_number(raw_side.get("enemy_damage_horror"))

        out["enemy_fight"] = fight_val
        out["health"] = health_val
        out["health_per_investigator"] = bool(health_per)
        out["enemy_evade"] = evade_val
        out["enemy_damage"] = dmg_val
        out["enemy_horror"] = hor_val
        if fight_per:
            out["fight_per_investigator"] = True
        if evade_per:
            out["evade_per_investigator"] = True

    elif type_code == "location":
        shroud_val, _ = parse_arkham_number(raw_side.get("shroud"))
        clues_val, clues_per = parse_arkham_number(raw_side.get("clues"))
        out["shroud"] = shroud_val
        out["clues"] = clues_val
        out["clues_fixed"] = bool(clues_val is not None and not clues_per)
        if isinstance(raw_side.get("back"), dict) and raw_side["back"].get("type"):
            out["double_sided"] = True

    elif type_code == "act":
        clues_val, clues_per = parse_arkham_number(raw_side.get("threshold"))
        out["clues"] = clues_val
        out["clues_fixed"] = bool(clues_val is not None and not clues_per)
        out["double_sided"] = True

    elif type_code == "agenda":
        doom_val, _ = parse_arkham_number(raw_side.get("threshold"))
        out["doom"] = doom_val
        out["double_sided"] = True

    elif type_code == "scenario":
        if has_custom_back(raw_side):
            out["double_sided"] = True

    return out


def _apply_skill_icons(out: Dict[str, Any], raw_side: Dict[str, Any]) -> None:
    """Normalize skill commit icon counts; absent icons are explicit null."""
    icons = raw_side.get("submit_icon")
    counts: Dict[str, int] = {}
    if isinstance(icons, list):
        for icon in icons:
            key = _SKILL_KEY_MAP.get(str(icon))
            if key:
                counts[key] = counts.get(key, 0) + 1
    for key in _ALL_SKILL_KEYS:
        out[key] = counts.get(key) if counts.get(key, 0) > 0 else None


def normalize_standard_card_json(
    raw_card: Dict[str, Any],
    workspace_manager: Any,
    pack_code: str = "custom",
    card_path: str = "",
    position: int = 1,
    card_meta: Optional[Dict[str, Any]] = None,
    encounter_sets: Optional[List[Dict[str, Any]]] = None,
    signature_to_investigator: Optional[Dict[str, str]] = None,
    use_build_code: bool = True,
    script_id_to_build_code: Optional[Dict[str, str]] = None,
    name_source: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Convert a raw .card dict into normalized ArkhamDB / arkham.build JSON object(s).

    Does not mutate raw_card. Always returns 1 dict (standard/default double-sided)
    or 2 dicts ([front, back] for non-default double-sided cards).
    """
    if inactive_custom_back(raw_card):
        raw_card = dict(raw_card)
        raw_card.pop("back")
    working = deepcopy(raw_card)
    stable_code = resolve_stable_code(working, card_path=card_path, position=position, pack_code=pack_code)
    if use_build_code and not str(working.get("build_code") or "").strip():
        working["build_code"] = stable_code

    meta = dict(card_meta) if isinstance(card_meta, dict) else {}
    with _RENDER_LOCK:
        converter = Card2ArkhamDBConverter(
            card_data=working,
            card_meta=meta,
            pack_code=pack_code,
            workspace_manager=workspace_manager,
            encounter_sets=list(encounter_sets or []),
            signature_to_investigator=dict(signature_to_investigator or {}),
            use_build_code=use_build_code,
            script_id_to_build_code=dict(script_id_to_build_code or {}),
        )
        converted_list = converter.convert()

    name_source = name_source or raw_card
    normalized: List[Dict[str, Any]] = []
    for idx, entry in enumerate(converted_list):
        if idx == 0:
            entry["code"] = entry.get("code") or stable_code
            normalized.append(_normalize_single_side_fields(entry, raw_card, name_source=name_source))
        else:
            back_raw = raw_card.get("back") if isinstance(raw_card.get("back"), dict) else {}
            entry["code"] = f"{normalized[0]['code']}b"
            entry["hidden"] = True
            normalized[0]["double_sided"] = False
            normalized[0]["back_link"] = entry["code"]
            normalized.append(_normalize_single_side_fields(entry, back_raw, name_source=name_source, side="back"))

    return normalized


def _infer_pack_meta_from_paths(workspace_manager: Any, card_paths: Optional[List[str]] = None) -> Dict[str, Any]:
    paths = [p.replace("\\", "/").strip("/") for p in (card_paths or []) if p]
    parent_name = ""
    if paths:
        parts_list = [p.split("/")[:-1] for p in paths]
        common: List[str] = []
        for group in zip(*parts_list):
            if len(set(group)) == 1:
                common.append(group[0])
            else:
                break
        if common:
            parent_name = common[-1]
    if not parent_name:
        ws_path = getattr(workspace_manager, "workspace_path", "") or ""
        parent_name = Path(ws_path).name or "custom-pack"
    return {
        "code": safe_slug(parent_name, "custom-pack"),
        "name": parent_name,
        "description": "",
    }


def _read_workspace_card(workspace_manager: Any, card_path: str) -> Dict[str, Any]:
    if not workspace_manager._is_path_in_workspace(card_path):
        raise ValueError(f"卡牌路径不在工作空间内: {card_path}")
    abs_path = workspace_manager._get_absolute_path(card_path)
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"卡牌文件不存在: {card_path}")
    with open(abs_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"卡牌文件格式无效: {card_path}")
    return data


def _load_package_context(
    workspace_manager: Any,
    package_path: Optional[str] = None,
    card_paths: Optional[List[str]] = None,
) -> Dict[str, Any]:
    if package_path:
        if not workspace_manager._is_path_in_workspace(package_path):
            raise ValueError(f"内容包路径不在工作空间内: {package_path}")
        abs_pack_path = workspace_manager._get_absolute_path(package_path)
        with open(abs_pack_path, "r", encoding="utf-8") as fh:
            pack_data = json.load(fh)
        manager = ContentPackageManager(pack_data, workspace_manager, package_path=package_path)
        raw_meta = pack_data.get("meta") if isinstance(pack_data.get("meta"), dict) else {}
        slug = str(raw_meta.get("slug") or "").strip() or safe_slug(
            raw_meta.get("name") or raw_meta.get("code") or Path(package_path).stem
        )
        pack_meta = {
            "code": slug,
            "slug": slug,
            "name": str(raw_meta.get("name") or slug),
            "description": str(raw_meta.get("description") or ""),
            "author": str(raw_meta.get("author") or ""),
            "language": str(raw_meta.get("language") or "zh"),
            "version": str(raw_meta.get("version") or "1.0.0"),
        }
        entries = [
            e for e in (pack_data.get("cards") or [])
            if isinstance(e, dict) and e.get("filename")
        ]
        entries_by_path = {e["filename"].replace("\\", "/"): e for e in entries}
        ordered_paths = [e["filename"].replace("\\", "/") for e in entries]
        return {
            "manager": manager,
            "pack_data": pack_data,
            "pack": pack_meta,
            "encounter_sets": list(pack_data.get("encounter_sets") or []),
            "entries_by_path": entries_by_path,
            "ordered_paths": ordered_paths,
        }

    return {
        "manager": None,
        "pack_data": None,
        "pack": _infer_pack_meta_from_paths(workspace_manager, card_paths),
        "encounter_sets": [],
        "entries_by_path": {},
        "ordered_paths": list(card_paths or []),
    }


def _selection_context(workspace_manager, package_path, paths, draft):
    """编辑器可能仍选中另一个包，或正在编辑尚未保存的新卡。"""
    if not package_path:
        return _load_package_context(workspace_manager, card_paths=paths)
    try:
        ctx = _load_package_context(workspace_manager, package_path, paths)
    except FileNotFoundError:
        if draft is None:
            raise
        return _load_package_context(workspace_manager, card_paths=paths)
    if draft is not None and paths[0] not in ctx["entries_by_path"]:
        return _load_package_context(workspace_manager, card_paths=paths)
    return ctx


def _selection_card(workspace_manager, ctx, path, draft):
    entry = ctx["entries_by_path"].get(path)
    source = deepcopy(draft) if draft is not None else _read_workspace_card(workspace_manager, path)
    if not source:
        raise ValueError(f"无法读取卡牌数据: {path}")
    # 包语言解析会移除 translations，英文原名仍须取自同一份原稿或草稿。
    localized = ctx["manager"].resolve_card(entry["filename"], source) if entry else source
    resolved = workspace_manager.resolve_reference_card(localized, allow_reference=True)
    return resolved, resolved if source.get("type") == "引用卡牌" else source


def find_related_cards(
    workspace_manager: Any,
    card_path: str,
    card_data: Dict[str, Any],
    package_path: Optional[str] = None,
) -> List[Dict[str, str]]:
    """Detect signature/weakness or sibling cards related to the given card."""
    if not card_data:
        return []

    clean_name = clean_card_name(card_data.get("name") or "")
    target_norm = (card_path or "").replace("\\", "/")
    candidate_paths: List[str] = []

    if package_path:
        try:
            ctx = _load_package_context(workspace_manager, package_path=package_path)
            candidate_paths = list(ctx["ordered_paths"])
        except Exception:
            candidate_paths = []

    if not candidate_paths and target_norm:
        parent_rel = str(Path(target_norm).parent).replace("\\", "/")
        parent_abs = workspace_manager._get_absolute_path(parent_rel if parent_rel != "." else "")
        if os.path.isdir(parent_abs):
            ws_abs = Path(workspace_manager.workspace_path).resolve()
            for root, _dirs, files in os.walk(parent_abs):
                for fname in sorted(files):
                    if not fname.endswith(".card"):
                        continue
                    rel = str((Path(root) / fname).resolve().relative_to(ws_abs)).replace("\\", "/")
                    candidate_paths.append(rel)
                # Scan up to one level down under the same directory
                if Path(root).resolve() != Path(parent_abs).resolve():
                    continue

    # Collect signature script IDs from investigator
    sig_ids: set[str] = set()
    tts_cfg = card_data.get("tts_config")
    if isinstance(tts_cfg, dict):
        sigs = tts_cfg.get("signatures")
        if isinstance(sigs, list):
            for s in sigs:
                if isinstance(s, dict):
                    for k in s.keys():
                        if k:
                            sig_ids.add(str(k))
                elif isinstance(s, str) and s:
                    sig_ids.add(s)

    related: List[Dict[str, str]] = []
    seen: set[str] = {target_norm}

    for rel in candidate_paths:
        rel_norm = rel.replace("\\", "/")
        if rel_norm in seen:
            continue
        try:
            other = _read_workspace_card(workspace_manager, rel_norm)
        except Exception:
            continue

        reason = ""
        other_tts = other.get("tts_config") if isinstance(other.get("tts_config"), dict) else {}
        other_sid = str(other_tts.get("script_id") or "")
        if other_sid and other_sid in sig_ids:
            reason = "signature"
        elif target_norm and str(other.get("signature_base") or "").replace("\\", "/") == target_norm:
            reason = "signature_variant"
        elif clean_name and str(card_data.get("type") or "") in ("调查员", "调查员卡"):
            body_text = str(other.get("body") or "")
            if (
                f"{clean_name}牌库专用" in body_text
                or f"{clean_name}卡组专用" in body_text
                or f"{clean_name.lower()} deck only" in body_text.lower()
            ):
                reason = "deck_only"

        if reason:
            seen.add(rel_norm)
            related.append({
                "path": rel_norm,
                "name": clean_card_name(other.get("name") or Path(rel_norm).stem),
                "type": str(other.get("type") or ""),
                "reason": reason,
            })

    return related


def inspect_standard_selection(
    workspace_manager: Any,
    card_paths: Optional[List[str]] = None,
    package_path: Optional[str] = None,
    card_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Inspect a single card, multi-select batch, or content package before export/push."""
    paths = [str(p).replace("\\", "/") for p in (card_paths or []) if p]
    if card_data is not None and not paths:
        paths = [""]
    draft = card_data if len(paths) == 1 else None
    ctx = _selection_context(workspace_manager, package_path, paths, draft)
    pack_meta = ctx["pack"]
    if package_path and not paths:
        paths = list(ctx["ordered_paths"])
        if not paths:
            raise ValueError("内容包中没有可导出的卡牌")

    cards_summary: List[Dict[str, Any]] = []
    primary_raw = None
    for i, rel in enumerate(paths, 1):
        try:
            raw, _ = _selection_card(workspace_manager, ctx, rel, draft)
            if len(paths) == 1:
                primary_raw = raw
            code = resolve_stable_code(raw, card_path=rel, position=i, pack_code=pack_meta["code"])
            cards_summary.append({
                "path": rel,
                "name": clean_card_name(raw.get("name") or Path(rel).stem),
                "type": str(raw.get("type") or ""),
                "code": code,
                "double_sided": has_custom_back(raw),
                "position": i,
            })
        except Exception as exc:
            cards_summary.append({
                "path": rel,
                "name": Path(rel).stem,
                "type": "",
                "code": safe_slug(Path(rel).stem),
                "double_sided": False,
                "position": i,
                "error": str(exc),
            })

    related_cards: List[Dict[str, str]] = []
    if primary_raw:
        related_cards = find_related_cards(
            workspace_manager, paths[0], primary_raw, package_path=package_path if ctx["manager"] else None
        )

    return {
        "pack": pack_meta,
        "cards": cards_summary,
        "related_cards": related_cards,
    }


def _encode_pil_to_data_url(image: Any, image_format: str = "webp", quality: int = 92) -> Tuple[str, str]:
    rgb = image.convert("RGB") if image.mode != "RGB" else image
    fmt = (image_format or "webp").strip().lower()
    buf = io.BytesIO()
    if fmt == "png":
        rgb.save(buf, format="PNG")
        mime = "image/png"
        ext = "png"
    else:
        q = max(40, min(100, int(quality or 92)))
        rgb.save(buf, format="WEBP", quality=q, method=4)
        mime = "image/webp"
        ext = "webp"
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:{mime};base64,{b64}", ext


def render_standard_card(
    workspace_manager: Any,
    card_path: str = "",
    card_data: Optional[Dict[str, Any]] = None,
    package_path: Optional[str] = None,
    image_format: str = "webp",
    quality: int = 92,
    position: int = 1,
    pack_code_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Render card image(s) and serialize standard ArkhamDB/arkham.build JSON for one card."""
    card_path = card_path.replace("\\", "/")
    ctx = _selection_context(workspace_manager, package_path, [card_path], card_data)
    pack_meta = dict(ctx["pack"])
    if pack_code_override and str(pack_code_override).strip():
        pack_meta["code"] = safe_slug(str(pack_code_override).strip())

    card_meta = ctx["entries_by_path"].get(card_path) if card_path else None
    resolved, name_source = _selection_card(workspace_manager, ctx, card_path, card_data)
    is_ds = has_custom_back(resolved)

    with _RENDER_LOCK:
        cards_list = normalize_standard_card_json(
            raw_card=resolved,
            name_source=name_source,
            workspace_manager=workspace_manager,
            pack_code=pack_meta["code"],
            card_path=card_path,
            position=position,
            card_meta=card_meta,
            encounter_sets=ctx["encounter_sets"],
            use_build_code=True,
        )

        if is_ds:
            ds_result = workspace_manager.generate_double_sided_card_image(resolved)
            front_obj = (ds_result or {}).get("front")
            back_obj = (ds_result or {}).get("back")
        else:
            front_obj = workspace_manager.generate_card_image(resolved)
            back_obj = None

    front_img = getattr(front_obj, "image", None)
    if front_img is None:
        raise ValueError(f"卡图渲染失败: {card_path or resolved.get('name', 'unknown')}")
    back_img = getattr(back_obj, "image", None)
    if is_ds and back_img is None:
        raise ValueError(f"卡牌背面渲染失败: {card_path or resolved.get('name', 'unknown')}")

    front_url, ext = _encode_pil_to_data_url(front_img, image_format=image_format, quality=quality)
    images: Dict[str, str] = {"front": front_url}
    if back_img is not None:
        back_url, _ = _encode_pil_to_data_url(back_img, image_format=image_format, quality=quality)
        images["back"] = back_url

    primary_card = deepcopy(cards_list[0])
    if len(cards_list) >= 2:
        primary_card["linked_card"] = deepcopy(cards_list[1])

    stem = safe_filename_stem(cards_list[0]["code"])
    filenames = {
        "front": f"{stem}.{ext}",
        "back": f"{stem}b.{ext}" if "back" in images else None,
    }

    return {
        "code": cards_list[0]["code"],
        "pack": pack_meta,
        "card": primary_card,
        "cards": cards_list,
        "double_sided": "back" in images,
        "images": images,
        "filenames": filenames,
    }


def validate_http_url(url: str) -> str:
    """Validate that a target endpoint is an explicit http(s) URL."""
    cleaned = str(url or "").strip()
    if not cleaned:
        raise ValueError("目标 URL 不能为空")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"仅支持有效的 http/https 地址: {cleaned}")
    return cleaned


def _decode_data_url(data_url: str) -> Tuple[bytes, str]:
    if not isinstance(data_url, str) or not data_url.startswith("data:") or "," not in data_url:
        raise ValueError("无效的图片 DataURL")
    header, b64_part = data_url.split(",", 1)
    mime = header[5:].split(";", 1)[0].strip() or "application/octet-stream"
    return base64.b64decode(b64_part), mime


def relay_ping(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 10) -> Dict[str, Any]:
    """Send a generic GET health-check request to a user-configured URL."""
    target_url = validate_http_url(url)
    safe_headers = {str(k): str(v) for k, v in (headers or {}).items() if k and v is not None}
    resp = requests.get(target_url, headers=safe_headers, timeout=max(2, min(30, int(timeout))))
    return {
        "ok": 200 <= resp.status_code < 400,
        "status": resp.status_code,
        "summary": (resp.text or "")[:300],
    }


def relay_push(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    payload_mode: str = "json-envelope",
    envelope: Optional[Dict[str, Any]] = None,
    filenames: Optional[Dict[str, Optional[str]]] = None,
    timeout: int = 60,
) -> Dict[str, Any]:
    """Forward a standardized card envelope to any user-configured HTTP endpoint."""
    target_url = validate_http_url(url)
    if not isinstance(envelope, dict):
        raise ValueError("缺少有效的推送载荷 envelope")

    mode = (payload_mode or "json-envelope").strip().lower()
    req_headers = {str(k): str(v) for k, v in (headers or {}).items() if k and v is not None}
    req_timeout = max(5, min(180, int(timeout)))

    if mode == "multipart-form":
        # Let requests generate the multipart Content-Type boundary.
        req_headers = {k: v for k, v in req_headers.items() if k.lower() != "content-type"}
        names = filenames or {}
        images = envelope.get("images") if isinstance(envelope.get("images"), dict) else {}

        data_fields = {
            "schema": str(envelope.get("schema") or SCHEMA_VERSION),
            "pack": json.dumps(envelope.get("pack") or {}, ensure_ascii=False),
            "card": json.dumps(envelope.get("card") or {}, ensure_ascii=False),
            "meta": json.dumps(envelope.get("meta") or {}, ensure_ascii=False),
        }
        files_payload: Dict[str, Tuple[str, bytes, str]] = {}
        if images.get("front"):
            front_bytes, front_mime = _decode_data_url(images["front"])
            front_name = str(names.get("front") or "front.webp")
            files_payload["front"] = (front_name, front_bytes, front_mime)
        if images.get("back"):
            back_bytes, back_mime = _decode_data_url(images["back"])
            back_name = str(names.get("back") or "back.webp")
            files_payload["back"] = (back_name, back_bytes, back_mime)

        resp = requests.post(
            target_url,
            headers=req_headers,
            data=data_fields,
            files=files_payload,
            timeout=req_timeout,
        )
    else:
        req_headers.setdefault("Content-Type", "application/json")
        resp = requests.post(
            target_url,
            headers=req_headers,
            json=envelope,
            timeout=req_timeout,
        )

    return {
        "ok": 200 <= resp.status_code < 300,
        "status": resp.status_code,
        "summary": (resp.text or "")[:300],
    }


PUSH_PROFILES_FILENAME = "push_profiles.json"
_VALID_AUTH_TYPES = {"none", "bearer", "custom-header"}
_VALID_PAYLOAD_MODES = {"json-envelope", "multipart-form"}


def _sanitize_push_profile(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    profile_id = str(raw.get("id") or "").strip()
    if not profile_id:
        return None
    auth_type = str(raw.get("authType") or "none").strip()
    if auth_type not in _VALID_AUTH_TYPES:
        auth_type = "none"
    payload_mode = str(raw.get("payloadMode") or "json-envelope").strip()
    if payload_mode not in _VALID_PAYLOAD_MODES:
        payload_mode = "json-envelope"
    concurrency = 2 if raw.get("concurrency") == 2 else 1
    custom_meta = str(raw.get("customMetaJson") or "{}").strip() or "{}"
    return {
        "id": profile_id,
        "name": str(raw.get("name") or "").strip(),
        "endpointUrl": str(raw.get("endpointUrl") or "").strip(),
        "pingUrl": str(raw.get("pingUrl") or "").strip(),
        "authType": auth_type,
        "authToken": str(raw.get("authToken") or ""),
        "customHeaderName": str(raw.get("customHeaderName") or "").strip(),
        "customHeaderValue": str(raw.get("customHeaderValue") or ""),
        "payloadMode": payload_mode,
        "customMetaJson": custom_meta,
        "concurrency": concurrency,
        "useProxy": bool(raw.get("useProxy", False)),
    }


def load_push_profiles_store(config_dir: str) -> Dict[str, Any]:
    """Load generic push target profiles from <config_dir>/push_profiles.json."""
    empty: Dict[str, Any] = {"profiles": [], "active_profile_id": None}
    if not config_dir:
        return empty
    path = Path(config_dir) / PUSH_PROFILES_FILENAME
    if not path.is_file():
        return empty
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty
    if not isinstance(raw, dict):
        return empty
    profiles_raw = raw.get("profiles")
    profiles: List[Dict[str, Any]] = []
    if isinstance(profiles_raw, list):
        for item in profiles_raw:
            cleaned = _sanitize_push_profile(item)
            if cleaned is not None:
                profiles.append(cleaned)
    active_id = raw.get("active_profile_id")
    active_id_str = str(active_id).strip() if active_id else None
    if active_id_str and not any(p["id"] == active_id_str for p in profiles):
        active_id_str = profiles[0]["id"] if profiles else None
    return {"profiles": profiles, "active_profile_id": active_id_str}


def save_push_profiles_store(
    config_dir: str,
    profiles: List[Dict[str, Any]],
    active_profile_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Atomically save generic push target profiles to <config_dir>/push_profiles.json (0600)."""
    if not config_dir:
        raise ValueError("配置目录为空，无法保存推送目标配置")
    cleaned_profiles: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in profiles or []:
        cleaned = _sanitize_push_profile(item)
        if cleaned is None or cleaned["id"] in seen_ids:
            continue
        seen_ids.add(cleaned["id"])
        cleaned_profiles.append(cleaned)

    active_id_str = str(active_profile_id).strip() if active_profile_id else None
    if active_id_str and active_id_str not in seen_ids:
        active_id_str = cleaned_profiles[0]["id"] if cleaned_profiles else None

    store: Dict[str, Any] = {
        "profiles": cleaned_profiles,
        "active_profile_id": active_id_str,
    }
    target_dir = Path(config_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / PUSH_PROFILES_FILENAME
    tmp_path = target_dir / f".{PUSH_PROFILES_FILENAME}.{os.getpid()}.tmp"
    tmp_path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, target_path)
    try:
        os.chmod(target_path, 0o600)
    except OSError:
        pass
    return store

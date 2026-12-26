"""Global and workspace additions to the read-only card glossary."""
import hashlib
import json
import os
import re
import tempfile
import threading
from pathlib import Path

from bin.translation_terms import canonical, vocabulary


MAX_BYTES = 2 * 1024 * 1024
_write_lock = threading.Lock()
_entry_id = re.compile(r'(trait|class|type|keyword|action|icon):[a-z0-9][a-z0-9_-]{0,95}')
_language = re.compile(r'[a-zA-Z]{2,8}(?:[-_][a-zA-Z0-9]{1,8}){0,3}')


class GlossaryError(ValueError):
    pass


class GlossaryConflict(GlossaryError):
    pass


def _validate(entries, *, allow_empty=False):
    if not isinstance(entries, list) or len(entries) > 10000 or (not entries and not allow_empty):
        raise GlossaryError('请提供包含 1 至 10000 个词条的 JSON 数组')
    result = {}
    for i, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or set(entry) != {'id', 'category', 'texts'}:
            raise GlossaryError(f'第 {i} 个词条需要 id、category 和 texts 三个字段')
        code = entry['id']
        match = _entry_id.fullmatch(code) if isinstance(code, str) else None
        if not match or match[1] != entry['category']:
            raise GlossaryError(f'第 {i} 个词条的 ID 或分类有误')
        if code in result:
            raise GlossaryError(f'重复的词条 ID {code}')
        texts = entry['texts']
        if not isinstance(texts, dict) or not 1 <= len(texts) <= 64:
            raise GlossaryError(f'{code} 需要提供 1 至 64 种语言的译文')
        clean = {}
        for lang, text in texts.items():
            if not isinstance(lang, str) or not _language.fullmatch(lang):
                raise GlossaryError(f'{code} 的语言代码有误')
            if (not isinstance(text, str) or not 1 <= len(text.strip()) <= 120
                    or not text.strip().isprintable()):
                raise GlossaryError(f'{code} 的 {lang} 译文应为 1 至 120 个可显示字符')
            clean[lang] = text.strip()
        result[code] = dict(id=code, category=entry['category'], texts=clean)
    return result


def _file(directory, workspace_id=None):
    root = Path(directory)
    if workspace_id is not None:
        if not re.fullmatch(r'[a-f0-9]{64}', workspace_id):
            raise GlossaryError('工作区标识无效')
        root = root / '.workspace-ai' / workspace_id
    return root / 'glossary_overrides.json'


def _read(path):
    if not path.is_file():
        return []
    return list(_validate(json.loads(path.read_text(encoding='utf-8')), allow_empty=True).values())


def _merge(base, changes):
    merged = {entry['id']: entry for entry in base}
    for entry in changes:
        code = entry['id']
        texts = {**merged.get(code, {}).get('texts', {}), **entry['texts']}
        merged[code] = {**entry, 'texts': texts}
    return list(merged.values())


def read_overrides(directory, workspace_id=None):
    with _write_lock:
        saved = _read(_file(directory))
        if workspace_id is not None:
            return _merge(saved, _read(_file(directory, workspace_id)))
        return saved


def _snapshot(directory, workspace_id):
    layers = []
    if workspace_id is not None:
        layers.append(('global', _read(_file(directory))))
    base, sources = vocabulary(directory, layers)
    overrides = _read(_file(directory, workspace_id))
    scope = 'workspace' if workspace_id is not None else 'global'
    entries = _merge(base, overrides)
    for entry in overrides:
        sources.setdefault(entry['id'], {}).update(dict.fromkeys(entry['texts'], scope))
    raw = json.dumps([workspace_id, base, overrides, sources], sort_keys=True, ensure_ascii=False)
    revision = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    return dict(base=base, entries=entries, overrides=overrides, sources=sources, revision=revision)


def snapshot(directory, workspace_id=None):
    with _write_lock:
        return _snapshot(directory, workspace_id)


def _conflicts(entries):
    seen = {}
    for entry in entries:
        for lang, term in entry['texts'].items():
            key = (entry['category'], lang, canonical(term))
            seen.setdefault(key, set()).add(entry['id'])
    return {key: ids for key, ids in seen.items() if len(ids) > 1}


def _write(directory, workspace_id, current, data):
    # Preserve pre-existing ambiguities, but reject newly introduced collisions.
    entries = _merge(current['base'], data)
    existing = _conflicts(current['entries'])
    for key, ids in _conflicts(entries).items():
        if not ids.issubset(existing.get(key, set())):
            _, lang, term = key
            raise GlossaryError(f'{"、".join(sorted(ids))} 的 {lang} 词条重复：{term}')
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(blob) > MAX_BYTES or len(data) > 10000:
        raise GlossaryError('自定义词汇库最多支持 2 MiB 和 10000 个词条')
    path = _file(directory, workspace_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        temp_path.write_bytes(blob)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def replace_entries(directory, entries, revision, workspace_id=None):
    incoming = list(_validate(entries, allow_empty=True).values())
    with _write_lock:
        current = _snapshot(directory, workspace_id)
        if current['revision'] != revision:
            raise GlossaryConflict('词库已变更，请刷新后重新编辑')
        _write(directory, workspace_id, current, incoming)
        return _snapshot(directory, workspace_id)


def import_entries(directory, entries):
    """Validate the entire import before merging only the supplied languages."""
    incoming = list(_validate(entries).values())
    with _write_lock:
        current = _snapshot(directory, None)
        data = _merge(current['overrides'], incoming)
        _write(directory, None, current, data)
        return data

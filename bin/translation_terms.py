"""Card vocabulary shared by translation, autocomplete and the glossary editor."""
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata


_ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
_CONFIG = _ROOT / 'arkham-app' / 'src' / 'config'
_HEADINGS = {'prey', 'spawn', 'forced', 'haunted', 'objective', 'patrol', 'revelation'}
_TYPES = {'skill', 'location', 'event', 'asset', 'story', 'treachery', 'enemy', 'agenda', 'act'}
_CATEGORIES = ('keyword', 'action', 'trait', 'icon')

# Actions from the project's card terminology and Arkham.build common.actions.
# Missing translations deliberately remain open for editorial or model input.
_ACTIONS = {
    'Draw': ('抽牌', '抽牌', 'Взять карту', 'Dobranie'),
    'Engage': ('交战', '交戰', 'Начать сражаться', 'Wejście w zwarcie'),
    'Evade': ('躲避', '躲避', 'Уход', 'Unikanie'),
    'Fight': ('攻击', '攻擊', 'Бой', 'Walka'),
    'Investigate': ('调查', '調查', 'Исследование', 'Badanie'),
    'Move': ('移动', '移動', 'Движение', 'Ruch'),
    'Parley': ('谈判', '談判', 'Переговоры', 'Pertraktacja'),
    'Resign': ('撤退', '撤退', 'Побег', 'Rezygnacja'),
}
# Preserve the vocabulary previously used by the bilingual prefix translator.
_KEYWORDS = {
    'Reaction': ('反应', '反應'), 'Free': ('自由', '自由'), 'Victory': ('胜利', '勝利'),
    'Peril': ('险境', '險境'), 'Surge': ('涌动', '湧動'), 'Hunter': ('猎手', '獵手'),
    'Retaliate': ('反击', '反擊'), 'Aloof': ('冷酷', '冷酷'), 'Massive': ('庞大', '龐大'),
    'Alert': ('警戒', '警戒'), 'Hidden': ('隐藏', '隱藏'), 'Uses': ('使用', '使用'),
    'Bless': ('祝福', '祝福'), 'Curse': ('诅咒', '詛咒'),
}
_ALIASES = {
    'keyword:permanent': {'zh': '恒久', 'zh-CHT': '恆久'},
    'keyword:exceptional': {'zh': '非凡', 'zh-CHT': '非凡'},
}
# Additional Chinese icon names accepted by the card renderer. These are
# lookup aliases only. Actual icon tags are kept intact during translation.
_ICON_ALIASES = {
    'action': ('行动触发', '箭头'), 'reaction': ('反应触发',), 'free': ('免费触发',),
    'investigator': ('调查员人数',), 'brain': ('意志',), 'book': ('智慧',),
    'fist': ('战斗',), 'foot': ('敏捷',), 'wild': ('百搭', '狂野'),
    'tablet': ('碑匾',), 'elderthing': ('古老者',), 'tentacle': ('大失败',),
    'eldersign': ('远古印记', '大成功'), 'guardian': ('守卫者',), 'survivor': ('求生者',),
}


def canonical(text):
    return unicodedata.normalize('NFKC', text.strip()).casefold()


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def icon_tokens():
    return tuple(icon['token'] for icon in _read(_CONFIG / 'textIcons.json'))


def _bundled():
    entries = _read(_CONFIG / 'glossary.json')
    # Same card text as the Russian keyword button in BodyRichTextEditor.
    entries.append(dict(id='keyword:fast', category='keyword', texts={'ru': 'Быстро'}))
    for code, text in _read(_CONFIG / 'glossary-ja.json').items():
        entries.append(dict(id=code, category=code.split(':')[0], texts={'ja': text}))
    for category, rows in (('action', _ACTIONS), ('keyword', _KEYWORDS)):
        for name, values in rows.items():
            texts = dict(zip(('zh', 'zh-CHT', 'ru', 'pl'), values))
            entries.append(dict(id=category + ':' + name.lower(), category=category,
                                texts={'en': name, **texts}))
    for icon in _read(_CONFIG / 'textIcons.json'):
        entries.append(dict(id='icon:' + icon['key'].lower(), category='icon',
                            texts={'zh': icon['zh'], 'en': icon['en']}))
    return entries


def _configured(path):
    for config in _read(path):
        lang = config['code']
        for key, value in config.get('texts', {}).items():
            if key in _HEADINGS:
                category = 'keyword'
            elif key in _TYPES:
                category = 'type'
            else:
                continue
            if not isinstance(value, str):
                continue
            # The renderer stores an entire heading, including the separator.
            term = re.sub(r'<(?:/?b|nbsp)>', '', value, flags=re.I).strip(' \t\u00a0–—-:：')
            if term and term.isprintable() and '<' not in term and '>' not in term:
                yield dict(id=category + ':' + key, category=category, texts={lang: term})


def vocabulary(root=None, layers=()):
    """Return effective entries and per-language provenance without mutating inputs."""
    merged, sources = {}, {}

    def apply(entries, origin):
        for entry in entries:
            code = entry['id']
            item = merged.setdefault(code, dict(id=code, category=entry['category'], texts={}))
            item['texts'].update(entry['texts'])
            sources.setdefault(code, {}).update(dict.fromkeys(entry['texts'], origin))

    apply(_bundled(), 'builtin')
    apply(_configured(_ROOT / 'fonts' / 'language_config.json'), 'config')
    if root is not None:
        path = Path(root) / 'language_config.json'
        if path.is_file():
            apply(_configured(path), 'config')
    for origin, entries in layers:
        apply(entries, origin)
    return list(merged.values()), sources


def resolve_terms(src, dst, overrides=(), root=None, categories=_CATEGORIES):
    """Match only the requested source language. Omit ambiguous or untranslated terms."""
    entries, _ = vocabulary(root, [('custom', overrides)])
    matches = defaultdict(list)
    for entry in entries:
        if entry['category'] not in categories:
            continue
        texts = entry['texts']
        if src not in texts:
            continue
        names = [texts[src], _ALIASES.get(entry['id'], {}).get(src)]
        if src == 'zh' and entry['category'] == 'icon':
            names.extend(_ICON_ALIASES.get(entry['id'].split(':')[1], ()))
        for name in names:
            if name:
                matches[canonical(name)].append((name, texts.get(dst)))
    result = {}
    for names in matches.values():
        targets = {target for _, target in names}
        if len(targets) == 1 and None not in targets:
            result.update(names)
    return result

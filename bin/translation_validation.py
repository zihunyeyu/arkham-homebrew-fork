"""Card markup and numerical invariants shared by translation, cache and review."""
from bisect import bisect_right
from collections import Counter
import re
import unicodedata

from bin.translation_terms import icon_tokens

VERSION = 4
BRACKETS = {
    '[[': ']]', '[': ']', '{': '}', '【': '】', '「': '」', '『': '』',
    '《': '》', '〈': '〉', '“': '”', '‘': '’', '«': '»', '„': '“',
}
PAIRED = frozenset('b i u s strong em font trait flavor iblock blockquote cite p div span '
                   'center left right color quote header title col columns column img '
                   'sup sub small big a underline bold italic strike mark'.split())
STANDALONE = frozenset('br hr par flex nbsp size fullname fullnameb upg 名称 背面名称 升级'.split())
ICON_NAMES = ('elder_sign elder_thing action reaction free fast willpower intellect combat '
              'agility wild auto_fail skull tablet cultist per_investigator bless curse '
              'guardian seeker rogue mystic survivor unique neutral frost seal_a seal_b '
              'seal_c seal_d seal_e').split()
ICON = r'<[^<>\n]+>|\[(?:' + '|'.join(ICON_NAMES) + r')\]'
ICON += '|' + '|'.join(re.escape(token) for token in icon_tokens())
CHAIN = rf'(?:{ICON})(?:[ \t]*[/／][ \t]*(?:{ICON}))*'
NUMBER = r'(?:[+＋−－-][ \t]*)?(?:\d+(?:[.,．]\d+)?[%％]?|(?<![a-zA-Z])(?-i:X)(?![a-zA-Z]))'
TOKEN = re.compile(
    rf'{CHAIN}|~\d+~|{NUMBER}|\[\[|\]\]|[\[\]{{}}【】「」『』《》〈〉“”‘«»„"]'
    r'|(?<![a-zA-Z])’|’(?![a-zA-Z])|[□☐☑★|→⇒]|->|\*\*|__|(?<!\w)#[^\s]*', re.I)
TAG = re.compile(r'<(/?)([^\s/>]+)(?:\s[^<>]*)?(/?)>')
PAIRED_IN_CHAIN = re.compile(r'</|<(?:' + '|'.join(PAIRED) + r')(?=[\s/>])', re.I)
STANDALONE_IN_CHAIN = re.compile(r'<(?:' + '|'.join(STANDALONE) + r')(?=[\s/>])', re.I)
KEYWORD = re.compile(r'(【|<b>|<strong>)([^<>【】\n]+)(】|</b>|</strong>)', re.I)
COST_SEPARATOR = re.compile(r'[:：→⇒]|->')
ENGLISH_NUMBERS = 'zero|one|two|three|four|five|six|seven|eight|nine|ten'
ENGLISH_UNITS = (r'cards?|damage|horror|clues?|resources?|actions?|investigators?|enemies|enemy|'
                 r'locations?|tokens?|rounds?|turns?|times?|charges?|ammo|supplies|uses|secrets?')
NUMBER_WORDS = (
    (ENGLISH_NUMBERS, ENGLISH_UNITS),
    ('zero|jeden jedna jedno|dwa dwie dwóch|trzy trzech|cztery czterech|pięć|sześć|'
     'siedem|osiem|dziewięć|dziesięć',
     r'kart(?:a|ę|y)?|zasob(?:y|ów)?|wskazów(?:ka|kę|ki|ek)|obrażeni[ae]|'
     r'akcj(?:a|ę|e|i)|raz(?:y)?|badacz(?:a|y|e)?|żeton(?:y|ów)?'),
    ('ноль нуль|один одна одно одну|два две двух|три трёх трех|четыре четырёх четырех|'
     'пять|шесть|семь|восемь|девять|десять',
     r'карт(?:а|у|ы)?|ресурс(?:а|ов|ы)?|улик(?:а|у|и)?|ужас(?:а|ов)?|'
     r'ран(?:а|у|ы)?|действи(?:е|я|й)|раз(?:а)?|жетон(?:а|ов|ы)?'),
)
WORD_VALUES = {'a': 1, 'an': 1, 'once': 1, 'twice': 2, 'raz': 1,
               'dwukrotnie': 2, 'раз': 1, 'дважды': 2}
WORD_PATTERNS = [
    rf'\b(?:a|an)(?=\s+(?:{ENGLISH_UNITS})\b)',
    rf'(?:(?<=\bdraw )|(?<=\blimit )|(?<=\bchoose )|(?<=\bup to ))'
    rf'(?:{ENGLISH_NUMBERS})\b',
    r'\b(?:once|twice)\b(?=\s+(?:per|each|every)\b|[.,;:!?]|$)',
    r'\braz\b(?=\s+na\s+(?:rundę|turę|grę)\b)',
    r'\bраз\b(?=\s+(?:за|в)\s+(?:раунд|ход|игру)\b)',
    r'\b(?:dwukrotnie|дважды)\b',
]
for spellings, units in NUMBER_WORDS:
    forms = {word: value for value, group in enumerate(spellings.split('|'))
             for word in group.split()}
    WORD_VALUES.update(forms)
    WORD_PATTERNS.append(r'(?<![\w-])(?:' + '|'.join(forms) + r')(?=\s+(?:' + units + r')\b)')

CJK_DIGITS = '一二两兩三四五六七八九'
CJK_VALUES = dict(zip('零一二三四五六七八九', range(10)), 两=2, 兩=2, 〇=0)
CJK_WORD = (
    rf'(?<![第上下唯{CJK_DIGITS}零〇十百千万萬億\da-zA-Z])'
    rf'(?:[{CJK_DIGITS}]?十[{CJK_DIGITS}]?|[{CJK_DIGITS}零〇])'
    r'(?=[ \t]*(?:次|[个個张張点點回枚名人份つ体個]|資源|资源|線索|线索|傷害|伤害|恐懼|恐惧))'
)
STRUCTURE_TOKEN = re.compile(
    rf'{TOKEN.pattern}|(?P<word_number>{"|".join(WORD_PATTERNS)}|{CJK_WORD})', re.I)
NAME_ENDS = frozenset(']] 」 』 》 〉 ” ’ » “ "'.split())


class ValidationError(ValueError):
    def __init__(self, code, line, reason):
        super().__init__(reason)
        self.code, self.line = code, line


def normalize(text):
    return text.replace('\r\n', '\n').replace('\r', '\n')


def fold(text):
    return unicodedata.normalize('NFKC', text).casefold()


def keyword_value(match, keywords):
    """Resolve only a complete marked word. Preserve its original wrappers and spacing."""
    start, word, end = match.groups()
    if end.lower() != {'【': '】', '<b>': '</b>', '<strong>': '</strong>'}[start.lower()]:
        return match[0]
    value = keywords.get(fold(word.strip()))
    if not value:
        return match[0]
    return start + word.replace(word.strip(), value, 1) + end


def tag_name(token, paired=PAIRED):
    match = TAG.fullmatch(token)
    if match:
        closing, name, _ = match.groups()
        name = name.casefold()
        if closing:
            return '/' + name
        if name in paired or name in STANDALONE:
            return name
    return None


def _number_value(body, match, scope):
    raw = match[0]
    if match['word_number']:
        if any(opening in NAME_ENDS for opening, _, _ in scope):
            return None
        word = raw.casefold()
        value = WORD_VALUES.get(word)
        if value is not None:
            return str(value), word in {'a', 'an'}
        if '十' in raw:
            tens, units = raw.split('十')
            return str(CJK_VALUES.get(tens, 1) * 10 + CJK_VALUES.get(units, 0)), False
        # A spoken classifier can supply the article absent in Chinese or Japanese.
        implicit_article = body[match.end():].lstrip().startswith(('个', '個', '名', '人', 'つ'))
        return str(CJK_VALUES[raw]), raw == '一' and implicit_article
    neighbours = body[max(0, match.start() - 1):match.start()] + body[match.end():match.end() + 1]
    if any(unicodedata.name(char, '').startswith(('LATIN ', 'CYRILLIC ')) or char == '_'
           for char in neighbours):
        return None
    return fold(raw).replace('−', '-').replace(' ', '').replace('\t', ''), False


def _numbers_match(original, result):
    """Compare ordered quantities, permitting only implicit singulars to be skipped."""
    pending, visited = [(0, 0)], set()
    while pending:
        src, dst = pending.pop()
        if (src, dst) in visited:
            continue
        visited.add((src, dst))
        if src == len(original) and dst == len(result):
            return True
        if src < len(original) and dst < len(result) and original[src] == result[dst]:
            pending.append((src + 1, dst + 1))
            continue
        if src < len(original) and original[src][1]:
            pending.append((src + 1, dst))
        if dst < len(result) and result[dst][1]:
            pending.append((src, dst + 1))
        if src < len(original) and dst < len(result) and original[src][0] == result[dst][0]:
            pending.append((src + 1, dst + 1))
    return False


def _structure(text):
    """Track opening identity across lines and retain each icon's enclosing scope."""
    paired = PAIRED | frozenset(re.findall(r'</([^\s<>/]+)>', text.casefold()))
    stack = []
    markers, icons, numbers = [], [], []
    for line, body in enumerate(text.split('\n'), 1):
        events, symbols, quantities = [], Counter(), []
        separators = [match.start() for match in COST_SEPARATOR.finditer(body)]
        previous = 0
        for match in STRUCTURE_TOKEN.finditer(body):
            raw = match[0]
            token = raw.strip()
            tag = tag_name(token, paired)
            if tag and tag.startswith('/'):
                key = None
            elif tag and tag not in STANDALONE and not token.endswith('/>'):
                key = '/' + tag
            elif token == '"':
                key = token
            else:
                key = BRACKETS.get(token)
            if stack and stack[-1][0] == (tag or token):
                _, opened, offset, _ = stack.pop()
                if opened == line and not body[offset:match.start()].strip():
                    raise ValidationError('markup', line, '成对标记内缺少文字或图标。')
                events.append(token)
            elif (tag and tag.startswith('/')) or (token in BRACKETS.values() and not key):
                raise ValidationError('markup', line, '标记方向或嵌套错误，请检查成对标记。')
            elif key:
                stack.append((key, line, match.end(), len(events)))
                events.append(token)
            elif tag:
                events.append(token)
            elif match['word_number'] or re.fullmatch(NUMBER, raw):
                scope = tuple((opening, row, slot) for opening, row, _, slot in stack)
                quantity = _number_value(body, match, scope)
                if quantity is not None:
                    value, optional = quantity
                    separator = bisect_right(separators, match.start())
                    cost = separator if separator < len(separators) else None
                    quantities.append(((value, scope, cost), optional))
            elif re.fullmatch(CHAIN, token, re.I):
                if PAIRED_IN_CHAIN.search(token):
                    raise ValidationError('markup', line, '标签和图标链连接错误。')
                if STANDALONE_IN_CHAIN.search(token):
                    events.append(token)
                else:
                    symbols[tuple((opening, row, slot) for opening, row, _, slot in stack), token] += 1
            else:
                events.append(token)
            if re.search(r'</?[a-zA-Z][^<>]*$', body[previous:match.start()]):
                raise ValidationError('markup', line, '标签缺少右尖括号。')
            previous = match.end()
        if re.search(r'</?[a-zA-Z][^<>]*$', body[previous:]):
            raise ValidationError('markup', line, '标签缺少右尖括号。')
        markers.append(events)
        icons.append(symbols)
        numbers.append(quantities)
    if stack:
        raise ValidationError('markup', stack[-1][1], '成对标记缺少结束符。')
    return markers, icons, numbers


def _cost(text):
    """Keep icons on their original side of an explicit cost separator."""
    result = []
    for index, part in enumerate(COST_SEPARATOR.split(text)[:-1]):
        symbols = Counter(m[0] for m in TOKEN.finditer(part) if re.fullmatch(CHAIN, m[0], re.I))
        if symbols:
            result.append((index, symbols))
    return result


def validate(source, target=None, keywords=None):
    source = normalize(source)
    before = _structure(source)
    if target is None:
        return
    target = normalize(target)
    if not target.strip():
        raise ValidationError('empty', 1, '译文为空。')
    originals, results = source.split('\n'), target.split('\n')
    if len(originals) != len(results):
        raise ValidationError('line', min(len(originals), len(results)), '换行数量变化。')
    after = _structure(target)
    for index, (original, translated) in enumerate(zip(originals, results)):
        line = index + 1
        if (bool(original.strip()) != bool(translated.strip())
                or re.match(r'^[ \t]*', original)[0] != re.match(r'^[ \t]*', translated)[0]
                or re.search(r'[ \t]*$', original)[0] != re.search(r'[ \t]*$', translated)[0]):
            raise ValidationError('line', line, '空行、缩进或行尾空白变化。')
        if before[0][index] != after[0][index]:
            raise ValidationError('markup', line, '标签、特性、关键词或引用的方向、顺序或嵌套变化。')
        if before[1][index] != after[1][index]:
            raise ValidationError('icon', line, '图标、斜杠图标链或所在标记范围变化。')
        if not _numbers_match(before[2][index], after[2][index]):
            raise ValidationError('number', line, '数量、数值、顺序或所在标记与费用范围变化，请核对原文。')
        if _cost(original) != _cost(translated):
            raise ValidationError('number', line, '费用分隔符或费用对应的数值、图标变化。')
        if keywords:
            expected = [fold(keyword_value(m, keywords)) for m in KEYWORD.finditer(original)
                        if fold(m[2].strip()) in keywords]
            actual = Counter(fold(m[0]) for m in KEYWORD.finditer(translated))
            if Counter(expected) - actual:
                raise ValidationError('keyword', line, '加粗关键词与术语对照不一致。')

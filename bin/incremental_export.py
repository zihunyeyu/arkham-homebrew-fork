"""arkham.build 增量导出。索引只保存摘要和对应关系，不保存插画或第二份卡牌数据。"""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from threading import Lock

from bin.card_icons import IconStore

# 同一进程中不能让两次导出交错发布文件和索引。
export_lock = Lock()
# 改动转换规则、渲染规则时分别提升版本，避免复用旧格式。
JSON_VERSION = 3  # 单面卡忽略残留的自定义背面
IMAGE_VERSION = 4  # 两季事件卡正面统一至 739×1049


def needs_icon_order_refresh(side):
    """旧渲染器按属性排序。只淘汰按原顺序渲染后会改变的缓存。"""
    icons = side.get('submit_icon')
    if not isinstance(icons, list) or len(icons) < 2:
        return False
    order = {'意志': 1, '智力': 2, '战力': 3, '敏捷': 4, '狂野': 5}
    return any(order.get(a, 99) > order.get(b, 99) for a, b in zip(icons, icons[1:]))


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(262144), b''):
            h.update(chunk)
    return h.hexdigest()


def read_object(path):
    try:
        with path.open(encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def write_json(path, data):
    """先在同一文件系统写完，再替换，避免导入端读到半个数组。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        staged = Path(temp) / path.name
        with staged.open('w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(staged, path)


def path_component(value):
    if not value or value in ('.', '..') or re.search(r'[/\\:\x00-\x1f]', value):
        raise ValueError(f'无效的导出目录或卡牌编号: {value!r}')
    return value


class BuildExport:
    def __init__(self, output_path):
        self.path = Path(output_path)
        self.index_path = self.path.with_name('.' + self.path.name + '.index')
        self.previous = read_object(self.path)
        payload = self.previous.get('data')
        rows = payload.get('cards') if isinstance(payload, dict) else None
        self.rows = {c['code']: c for c in rows if isinstance(c, dict) and isinstance(c.get('code'), str)} if isinstance(rows, list) else {}
        self.index = read_object(self.index_path)
        self.next_index = {}
        self.sources = {}
        self.hashes = {}
        self.picture_paths = {}
        self.changed = []
        self.hits = 0

    def remember(self, name, card):
        # 关系扫描需要跨卡查询，但无需把整个包的高清插画保留在内存里。
        self.hashes[name] = digest(card)
        # 缩减关系扫描数据前判断内嵌插画是否覆盖了本地路径。
        self.picture_paths[name] = illustration_paths(card)
        slim = dict(card)
        slim.pop('picture_base64', None)
        if inactive_custom_back(card):
            slim.pop('back')
        elif isinstance(card.get('back'), dict):
            slim['back'] = dict(card['back'])
            slim['back'].pop('picture_base64', None)
        self.sources[name] = slim

    def reuse(self, name, key):
        entry = self.index.get(name)
        if not isinstance(entry, dict) or entry.get('key') != key:
            return None
        codes = entry.get('codes')
        if not isinstance(codes, list) or not codes or not all(isinstance(c, str) and c in self.rows for c in codes):
            return None
        records = [self.rows[c] for c in codes]
        if digest(records) != entry.get('hash'):
            return None
        self.next_index[name] = entry
        self.hits += 1
        return records

    def converted(self, name, key, rows):
        self.next_index[name] = {'key': key, 'codes': [r['code'] for r in rows], 'hash': digest(rows)}
        self.changed.extend(rows)

    @staticmethod
    def validate_rows(result):
        rows = result['data']['cards']
        if len({row['code'] for row in rows}) != len(rows):
            raise ValueError('导出结果存在重复卡牌编号，请检查 build_code 和独立背面编号')

    def save(self, result):
        self.validate_rows(result)
        # date_updated 只随实际内容改变。包重排、删除、封面等元信息也参与比较。
        meta = self.previous.get('meta')
        if isinstance(meta, dict) and meta.get('date_updated'):
            candidate = {**result, 'meta': {**result['meta'], 'date_updated': meta['date_updated']}}
            if candidate == self.previous:
                result['meta']['date_updated'] = meta['date_updated']
        written = result != self.previous
        if written:
            write_json(self.path, result)
        if self.next_index != self.index:
            write_json(self.index_path, self.next_index)
        return {
            'converted': len(self.next_index) - self.hits,
            'reused': self.hits,
            'removed': len(self.index.keys() - self.next_index.keys()),
            'written': written,
        }


DEFAULT_BACK_TYPES = {"玩家卡背", "遭遇卡背", "定制卡背", "敌库卡背"}


def _has_custom_back_type(card):
    back = card.get('back')
    if not isinstance(back, dict):
        return False
    back_type = str(back.get('type') or '').strip()
    return bool(back_type and back_type not in DEFAULT_BACK_TYPES)


def inactive_custom_back(card):
    # 标准 JSON 转换也接受省略版本号的卡面数据。
    return card.get('version', '2.0') != '2.0' and _has_custom_back_type(card)


def has_custom_back(card):
    return card.get('version', '2.0') == '2.0' and _has_custom_back_type(card)


def illustration_paths(card):
    """按实际绘制顺序收集外部插画，背面共享正面时忽略其旧路径。"""
    paths = []
    sides = [card]
    if has_custom_back(card) and card['back'].get('share_front_picture') not in (1, '1'):
        sides.append(card['back'])
    for side in sides:
        picture = side.get('picture_path')
        if not picture or side.get('type') in DEFAULT_BACK_TYPES:
            continue
        if side.get('use_external_image') == 1 and str(side.get('external_image') or '').strip():
            continue
        if not str(side.get('picture_base64') or '').strip():
            paths.append(picture)
    return paths


def illustration_state(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def illustration_digest(workspace, picture, cache):
    # PIL 直接打开绝对路径，遇到符号链接时先解析链接再处理 ..。
    if os.path.isabs(picture):
        try:
            path = Path(picture).resolve(strict=True)
        except OSError:
            return None
    else:
        path = Path(workspace._get_absolute_path(picture)).resolve()
    if Path(workspace.workspace_path).resolve() not in path.parents:
        # 保留旧版外部路径的绘制方式，但只对工作区内素材建立复用索引。
        return None
    if path not in cache:
        # 缺失的素材可能稍后补齐，需与已存在的素材区分。
        state = illustration_state(path)
        cache[path] = state, file_digest(path) if path.is_file() else 'missing'
    return cache[path][1]


def render_images(workspace, card, names, directory, quality):
    """先在临时目录生成整张卡，正面、背面和缩略图一同验证。"""
    if has_custom_back(card):
        sides = workspace.generate_double_sided_card_image(card) or {}
        faces = [(card, sides.get('front')), (card['back'], sides.get('back'))]
    else:
        faces = [(card, workspace.generate_card_image(card))]
    for index, (side, face) in enumerate(faces):
        image_name, thumb_name = names[index * 2:index * 2 + 2]
        if getattr(face, 'image', None) is None:
            raise ValueError(f'{image_name} 生成失败')
        thumb = workspace._generate_thumbnail(side, face.image)
        for name, picture in ((image_name, face), (thumb_name, thumb)):
            image = getattr(picture, 'image', None)
            if image is None:
                raise ValueError(f'{name} 生成失败')
            if image.mode != 'RGB':
                image = image.convert('RGB')
            image.save(directory / name, format='AVIF', quality=quality)


def intact(directory, name, expected):
    path = directory / name
    return (not path.is_symlink() and path.is_file() and path.stat().st_size > 0
            and file_digest(path) == expected)


def export_images(manager, output_dir='avif_cards', quality=90, state=None):
    workspace = manager.workspace_manager
    slug = path_component(manager._get_pack_code(True))
    meta = manager.content_package.get('meta', {})
    homebrew_root = (meta.get('arkhamhorror_homebrew_root') or '').strip()
    if homebrew_root:
        # 用户显式配置的 ArkhamHorror 图源遵循游戏的固定目录结构。
        root = Path(homebrew_root).resolve()
        target = root / slug / 'img' / 'cards'
    else:
        root = Path(workspace.workspace_path).resolve()
        target = Path(workspace._get_absolute_path(output_dir)) / slug
    if root not in target.resolve().parents:
        raise ValueError('卡图目录超出指定根目录')
    target.mkdir(parents=True, exist_ok=True)
    index_path = target / '.avif-index'
    index = read_object(index_path)
    updated = {}
    claimed = set()
    saved = []
    icons = IconStore(workspace)
    picture_digests = {}
    rendered = 0
    manager._add_log(f'卡图目录：{target}')

    with tempfile.TemporaryDirectory(dir=target) as temp:
        staging = Path(temp)
        for i, entry in enumerate(manager.content_package.get('cards', [])):
            name = entry.get('filename')
            if not name or name in updated:
                raise ValueError(f'卡牌路径为空或重复：{name}')
            card = state.sources.get(name) if state else manager._read_card_json(name)
            if not card:
                raise ValueError(f'无法读取卡牌：{name}')
            source_hash = state.hashes[name] if state else digest(card)
            parts = str(card.get('build_code') or '').strip().split(':')
            number = path_component(parts[-1] if len(parts) >= 3 else
                                    str(manager._extract_card_number_int(card) or i + 1).zfill(3))
            names = [f'{number}.avif', f'{number}_thumbnail.avif']
            sides = [card]
            if has_custom_back(card):
                names.extend([f'{number}b.avif', f'{number}b_thumbnail.avif'])
                sides.append(card['back'])
            if claimed.intersection(names):
                raise ValueError(f'卡图编号重复：{number} ({name})')
            claimed.update(names)
            inputs = [IMAGE_VERSION, source_hash, quality, names]
            if any(side.get('type') == '地点卡' and str(side.get('art_version')) == '2.0'
                   for side in sides):
                inputs.append('location-straight-links-v1')
            if any((side.get('picture_layout') or {}).get('mode') == 'custom' for side in sides):
                inputs.append('custom-illustration-v2')
            # 仅刷新使用旧版梦境标记的卡图。
            if any(side.get('cost') == -5 for side in sides):
                inputs.append('dreaming-cost-v3')
            if any(str(side.get('art_version')) == '2.0' and str(side.get('cost')) == '3' for side in sides):
                inputs.append('season-two-cost-three-v1')
            if any(needs_icon_order_refresh(side) for side in sides):
                inputs.append('submit-icon-order-v1')
            dependencies = [icons.dependencies(side) for side in sides]
            if any(dependencies):
                inputs.append(dependencies)
            pictures = state.picture_paths[name] if state else illustration_paths(card)
            checksums = [illustration_digest(workspace, path, picture_digests) for path in pictures]
            if checksums:
                inputs.append(['illustration-v1', checksums])
            key = digest(inputs)
            old = index.get(name) if None not in checksums else None
            if isinstance(old, dict) and old.get('key') == key and isinstance(old.get('files'), dict):
                files = old['files']
                if set(files) == set(names) and all(intact(target, n, files[n]) for n in names):
                    updated[name] = old
                    continue
            if state:
                card = manager._read_card_json(name)
                if not card or digest(card) != source_hash:
                    raise ValueError(f'{name} 在导出期间发生变化，请重新导出')
            try:
                render_images(workspace, card, names, staging, quality)
            except Exception as exc:
                raise ValueError(f'{name} 卡图导出失败：{exc}') from exc
            if any((staging / n).stat().st_size == 0 for n in names):
                raise ValueError(f'{name} 卡图导出失败：生成了空文件')
            updated[name] = {'key': key, 'files': {n: file_digest(staging / n) for n in names}}
            saved.extend(names)
            rendered += 1
            manager._add_log(f'生成卡图：{name} → {number}.avif')

        for path, (initial, _) in picture_digests.items():
            if illustration_state(path) != initial:
                raise ValueError(f'插画 {path.name} 在导出期间发生变化，请重新导出')
        for name in saved:
            os.replace(staging / name, target / name)

    # 仅移除本索引生成、且之后没有被用户修改的旧编号或旧背面。
    for entry in index.values():
        files = entry.get('files') if isinstance(entry, dict) else None
        if not isinstance(files, dict):
            continue
        for name, checksum in files.items():
            if (name not in claimed and re.fullmatch(r'[\w-]+\.avif', name)
                    and intact(target, name, checksum)):
                (target / name).unlink()
    if index != updated:
        write_json(index_path, updated)
    hits = len(updated) - rendered
    manager._add_log(f'卡图生成 {rendered} 张，复用 {hits} 张，写入 {len(saved)} 个 AVIF 文件')
    return {'success': True, 'output_dir': str(target), 'rendered': rendered, 'reused': hits,
            'saved_files': [str(target / n) for n in saved]}

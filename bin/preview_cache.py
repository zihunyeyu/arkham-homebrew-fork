"""完整预览的单面响应缓存。渲染、导出和缩略图不共用缓存对象。"""
import base64
import hashlib
import io
import json
import os
import re
import stat
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from weakref import WeakKeyDictionary

from PIL import Image

from bin.card_icons import IconStore

_CARD_BACK_FILES = {
    '玩家卡背': 'player-back.jpg',
    '遭遇卡背': 'encounter-back.jpg',
    '定制卡背': 'upgrade-back.png',
    '敌库卡背': 'enemy-back.png',
}

# 限制缓存验证额外解码的内存占用，超出时仍由原渲染器处理。
_MAX_VALIDATION_PIXELS = 16 * 1024 * 1024
_MAX_EMBEDDED_CHARS = 32 * 1024 * 1024


def _validate_image(stream):
    with Image.open(stream) as image:
        if image.width * image.height > _MAX_VALIDATION_PIXELS:
            raise ValueError('插画过大，跳过缓存')
        # JPEG 的 verify() 无法检测像素数据截断，绘制器的 copy() 需要实际解码。
        image.load()


def _file_state(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not info.st_ino or not info.st_size:
        raise ValueError('无法确定素材状态')
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@lru_cache(maxsize=256)
def _asset_digest(path, state, svg):
    """文件替换或原位修改后才重新读取素材，摘要缓存不持有图像内容。"""
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        if not svg:
            # 图片读取失败时绘制器可能保留空白插画，不能将这种结果视为成功。
            _validate_image(stream)
            stream.seek(0)
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    if _file_state(path) != state:
        raise ValueError('素材正在更新')
    return digest.hexdigest()


def _asset(path, *, svg=False):
    path = path.resolve(strict=True)
    return str(path), _asset_digest(path, _file_state(path), svg)


def _dependencies(workspace, face):
    from ResourceManager import get_resource_path

    kind = face.get('type')
    if kind in _CARD_BACK_FILES:
        return [_asset(Path(get_resource_path('cardback')) / _CARD_BACK_FILES[kind])]
    dependencies = []
    picture = face.get('picture_path')
    embedded = face.get('external_image' if face.get('use_external_image') == 1 else 'picture_base64')
    if picture and not (embedded and embedded.strip()):
        # 绝对路径原样交给 PIL，不能在解析符号链接前折叠 ..。
        path = Path(picture if os.path.isabs(picture) else workspace._get_absolute_path(picture))
        path = path.resolve(strict=True)
        if Path(workspace.workspace_path).resolve() not in path.parents:
            raise ValueError('工作区外插画')
        dependencies.append(_asset(path))
    if face.get('use_external_image') == 1 and not (embedded and embedded.strip()):
        raise ValueError('外部卡图数据缺失')

    icons = IconStore(workspace)
    for slot in ('encounter', 'footer'):
        path = icons.resolve(slot, face)
        if path:
            asset = _asset(path, svg=path.suffix.lower() == '.svg')
            dependencies.append((slot, asset, icons._layout(slot, path, face)))
    # 字体由 FontManager 在加载时建立映射，只检查已加载路径，避免扫描目录和读取字体。
    fonts = workspace.font_manager
    dependencies.append([(name, path, _file_state(Path(path))) for name, path in fonts.font_map.items()])
    return dependencies


def _face_key(workspace, face, context):
    # CardAdapter 读取对侧名称和季别。其余背面正文、插画等不参与正面绘制。
    projected = face.copy()
    back = face.get('back')
    if isinstance(back, dict):
        projected['back'] = {key: back[key] for key in ('name', 'type', 'art_version') if key in back}
    if str(face.get('type', '')).startswith('异画-'):
        return None
    encoded = json.dumps(projected, ensure_ascii=False, allow_nan=False).encode()
    if re.search(rb'<\s*img\b', encoded, re.I):
        return None
    digest = hashlib.sha256(encoded)
    extra = (workspace.workspace_path, workspace.config, context, _dependencies(workspace, face))
    digest.update(json.dumps(extra, ensure_ascii=False, allow_nan=False).encode())
    return digest.digest()


class PreviewCache:
    def __init__(self, max_bytes=32 * 1024 * 1024, max_entries=64):
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self._entries = OrderedDict()
        self._validated_pictures = OrderedDict()
        self._size = 0
        self._scopes = WeakKeyDictionary()
        self._lock = threading.Lock()

    def invalidate(self, workspace):
        with self._lock:
            self._scopes.pop(workspace, None)

    def _valid_embedded_picture(self, face):
        field = 'external_image' if face.get('use_external_image') == 1 else 'picture_base64'
        data = face.get(field)
        if not data:
            return True
        try:
            if len(data) > _MAX_EMBEDDED_CHARS:
                return False
            # 文本编辑会改变整面键，插画验证只按内容摘要复用。
            digest = hashlib.sha256(data.encode()).digest()
            with self._lock:
                if digest in self._validated_pictures:
                    self._validated_pictures.move_to_end(digest)
                    return True
            encoded = data.split(',', 1)[1] if data.startswith('data:image/') else data
            _validate_image(io.BytesIO(base64.b64decode(encoded)))
        except Exception:
            # 渲染器允许损坏的插画退回空白图，下一次请求仍应尝试重新加载。
            return False
        with self._lock:
            self._validated_pictures[digest] = None
            self._validated_pictures.move_to_end(digest)
            if len(self._validated_pictures) > self.max_entries:
                self._validated_pictures.popitem(last=False)
        return True

    def _key(self, workspace, face, context):
        try:
            with self._lock:
                scope = self._scopes.setdefault(workspace, object())
            digest = _face_key(workspace, face, context)
            return (scope, digest) if digest is not None else None
        except Exception:
            # 依赖无法确认时仍执行原有绘制逻辑。
            return None

    def render(self, workspace, face, context, draw):
        key = self._key(workspace, face, context)
        if key is not None:
            with self._lock:
                cached = self._entries.get(key)
                if cached is not None:
                    self._entries.move_to_end(key)
            if cached is not None:
                return json.loads(cached)

        result, cacheable = draw()
        if key is None or not cacheable or not result or not self._valid_embedded_picture(face):
            return result
        if self._key(workspace, face, context) != key:
            return result
        # 只保留独立序列化结果，避免持有 Card、PIL 图片及引用卡牌原始数据。
        payload = json.dumps(result, ensure_ascii=False).encode()
        if len(payload) > self.max_bytes:
            return result
        with self._lock:
            self._size -= len(self._entries.pop(key, b''))
            self._entries[key] = payload
            self._size += len(payload)
            while self._size > self.max_bytes or len(self._entries) > self.max_entries:
                _, discarded = self._entries.popitem(last=False)
                self._size -= len(discarded)
        return result


preview_cache = PreviewCache()

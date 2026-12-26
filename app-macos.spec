# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules



# 收集所有子模块
flask_submodules = collect_submodules('flask')
jinja2_submodules = collect_submodules('jinja2')
werkzeug_submodules = collect_submodules('werkzeug')
webview_submodules = collect_submodules('webview')
cv2_submodules = collect_submodules('cv2')

# 收集隐藏导入
hidden_imports = [
    'PIL.AvifImagePlugin', 'PIL._avif',
    # Flask 相关
    'flask',
    'flask.json',
    'flask.json.provider',
    'jinja2',
    'jinja2.ext',
    'werkzeug',
    'werkzeug.security',
    'werkzeug.routing',
    'click',
    'itsdangerous',
    'markupsafe',
    # PyWebView 相关
    'webview',
    'webview.window',
    'webview.menu',
    'webview.platforms.cocoa',
    # macOS 特定
    'objc',
    'Foundation',
    'AppKit',
    'WebKit',
    'Cocoa',
    # 其他依赖
    'requests',
    'httpx',
    'httpcore',
    'h11',
    'certifi',
    'urllib3',
    'PIL',
    'PIL._imaging',
    'PIL.Image',
    'PIL.ImageDraw',
    'PIL.ImageFont',
    'numpy',
    'psutil',
    'cloudinary',
    'pydantic',
    'pydantic_core',
] + flask_submodules + jinja2_submodules + werkzeug_submodules + webview_submodules + cv2_submodules

# 数据文件
datas = [
    ('fonts', 'fonts'),
    ('arkham-app/src/config/glossary.json', 'arkham-app/src/config'),
    ('arkham-app/src/config/glossary-ja.json', 'arkham-app/src/config'),
    ('arkham-app/src/config/textIcons.json', 'arkham-app/src/config'),
    ('images', 'images'),
    ('static', 'static'),
    ('prompt/player_card_picture.txt', 'prompt'),
    ('localizer/core_2026_profiles.json', 'localizer'),
    ('LICENSE', '.'),
    ('cardback', 'cardback'),
    ('templates', 'templates'),
]

# 收集包的数据文件
datas += collect_data_files('webview')
datas += collect_data_files('certifi')
datas += collect_data_files('cloudinary')
datas += collect_data_files('cv2')

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'scipy',
        'pandas',
        'pytest',
            'wheel',
        'pip',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    noarchive=False,
)

# Host-only libraries needed for module discovery must not ship in an ARM bundle.
if os.environ.get('CARD_MAKER_MAC_ARCH') == 'arm64' and os.environ.get('RUNNER_TEMP'):
    import json
    from pathlib import Path
    manifest = Path(os.environ['RUNNER_TEMP']) / 'wheel-libraries.json'
    if manifest.exists():
        libs = json.loads(manifest.read_text())
        drop = {dst for dst, src, kind in a.binaries if src in libs['omit']}
        a.binaries = [(dst, src, kind) for dst, src, kind in a.binaries
                      if dst not in drop and not (kind == 'SYMLINK' and src in drop)]
        present = {dst for dst, src, kind in a.binaries}
        for src in libs['include']:
            if Path(src).name not in present:
                a.binaries.append((Path(src).name, src, 'BINARY'))
                present.add(Path(src).name)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Arkham Card Maker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=os.environ.get('CARD_MAKER_MAC_ARCH'),
    codesign_identity=None,
    entitlements_file='entitlements.plist',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Arkham Card Maker',
)

app = BUNDLE(
    coll,
    name='Arkham Card Maker.app',
    icon='favicon.icns',
    bundle_identifier='cn.xziying.cardmaker',
    version='3.5.3',
    info_plist={
        'NSPrincipalClass': 'NSApplication',
        'NSHighResolutionCapable': 'True',
        'CFBundleShortVersionString': '3.5.3',
        'CFBundleVersion': '3.5.3',
        'NSHumanReadableCopyright': '© 2024 xziying',
        'LSMinimumSystemVersion': '10.13.0',
        'NSRequiresAquaSystemAppearance': 'False',
        'NSAppleEventsUsageDescription': 'This app needs to control other applications.',
    },
)

# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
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
    ],
    hiddenimports=[
        'PIL.AvifImagePlugin', 'PIL._avif',
        'qtpy', 'PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets',
        'PyQt6.QtWebEngineCore', 'PyQt6.QtWebEngineWidgets', 'webview.platforms.qt',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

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
    console=False,  # 隐藏控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Arkham Card Maker'
)

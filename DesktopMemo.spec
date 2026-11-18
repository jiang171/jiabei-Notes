# -*- mode: python ; coding: utf-8 -*-


import os
import sys

# Limit DLL discovery to Windows and this Python installation. Other tools on PATH
# can ship same-named, incompatible libraries (such as Poppler's icuuc.dll).
if os.name == "nt":
    _windows_dir = os.environ["SystemRoot"]
    os.environ["PATH"] = os.pathsep.join([
        os.path.join(_windows_dir, "System32"),
        _windows_dir,
        os.path.dirname(sys.executable),
        sys.base_prefix,
        os.path.join(sys.base_prefix, "DLLs"),
    ])


a = Analysis(
    ['src\\main.py'],
    pathex=['src'],
    binaries=[],
    datas=[
        ('pets/lu-siyu', 'pets/lu-siyu'),
        ('pets/lu-siyu-moe/pet_manifest.json', 'pets/lu-siyu-moe'),
        ('pets/lu-siyu-moe/assets', 'pets/lu-siyu-moe/assets'),
        ('icon.png', '.'),
    ],
    hiddenimports=['keyboard', 'PySide6.QtSvg', 'PySide6.QtNetwork'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='DesktopMemo',
    icon='icon.png',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

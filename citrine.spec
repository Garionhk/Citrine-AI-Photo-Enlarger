# PyInstaller one-file spec for Citrine Photo (spec §9).
# Build:  pyinstaller citrine.spec
# Note: torch is NEVER bundled — the Pro engine runs in a separate embedded
# Python installed on demand. This exe stays small (target <= 70MB).

# -*- mode: python ; coding: utf-8 -*-
block_cipher = None

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[
        # whole SeedVR2 engine package (engine.py + adapters + vendored inference)
        ('citrine/resources/seedvr2', 'citrine/resources/seedvr2'),
        ('citrine/resources/manifest.json', 'citrine/resources'),
        ('citrine/resources/icon.png', 'citrine/resources'),
        ('citrine/resources/icon.ico', 'citrine/resources'),
    ],
    hiddenimports=['pillow_heif', 'piexif'],
    hookspath=[],
    excludes=['torch', 'torchvision', 'tensorflow', 'matplotlib', 'scipy'],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='CitrinePhoto',
    debug=False,
    strip=False,
    upx=True,
    console=False,          # windowed
    icon='citrine/resources/icon.ico',
    # version='version_info.txt',
)

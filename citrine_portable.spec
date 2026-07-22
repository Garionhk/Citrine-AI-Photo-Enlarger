# PyInstaller ONE-DIR spec for the portable Citrine Photo build.
#
# One-dir (not one-file) on purpose: the portable package ships a ~10GB `data/`
# folder beside the exe. A one-file build would re-extract its payload to %TEMP%
# on every launch. torch is NEVER bundled here — the Pro engine runs in the
# separate embedded Python under data/engines/seedvr2/python/.
#
# Build via:  python build_portable.py
# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('citrine/resources/seedvr2', 'citrine/resources/seedvr2'),
        ('citrine/resources/manifest.json', 'citrine/resources'),
        ('citrine/resources/icon.png', 'citrine/resources'),
        ('citrine/resources/icon.ico', 'citrine/resources'),
    ],
    hiddenimports=['pillow_heif', 'piexif'],
    hookspath=[],
    excludes=['torch', 'torchvision', 'tensorflow', 'matplotlib', 'scipy',
              'diffusers', 'peft', 'cv2'],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,          # one-dir
    name='CitrinePhoto',
    debug=False,
    strip=False,
    upx=False,
    console=False,                  # windowed
    icon='citrine/resources/icon.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name='CitrinePhoto',
)

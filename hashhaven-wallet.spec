# -*- mode: python ; coding: utf-8 -*-

datas = []
binaries = []
hiddenimports = [
    "wallet_core",
    "wallet_rpc",
    "wallet_backup",
    "wallet_session",
    "qrcode",
    "PIL",
    "cryptography",
    "ecdsa",
]

a = Analysis(
    ["wallet_qt.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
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
    a.binaries,
    a.datas,
    [],
    name="HashHavenWallet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

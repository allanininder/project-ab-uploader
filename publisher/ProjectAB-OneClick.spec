# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from runpy import run_path
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

version = run_path(str(Path(SPECPATH) / "app_version.py"))["VERSION"]
number = tuple(map(int, version.split(".")))
name = "ProjectAB-PlatformPublisher"
resource = VSVersionInfo(FixedFileInfo(filevers=number, prodvers=number), [
    StringFileInfo([StringTable("040904B0", [
        StringStruct("ProductName", "Project.AB"),
        StringStruct("FileDescription", "Project.AB Publisher"),
        StringStruct("ProductVersion", version),
        StringStruct("FileVersion", version),
        StringStruct("OriginalFilename", name + ".exe"),
    ])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])]),
])


a = Analysis(
    ['platform_app.py'],
    pathex=[],
    binaries=[],
    datas=[('episodes.json', '.'), ('instagram-receipts.json', '.'), ('verified-publications.json', '.'), ('oneclick_assets', 'oneclick_assets')],
    hiddenimports=[],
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
    [],
    exclude_binaries=True,
    name=name,
    version=resource,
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
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name=name)

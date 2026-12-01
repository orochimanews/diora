# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Diora.

Build with ``deploy.bat`` (or ``uv run pyinstaller --noconfirm --clean build/diora.spec``).
Output goes to ``dist/Diora/`` (one folder, faster start than --onefile) and the
app resolves the shared ``data/`` folder two levels up, i.e. the project root.
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent  # build/ -> project root

DATAS = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "bin" / "mpv.exe"), "bin"),
]
# ffmpeg is required for downloads only: keep old checkouts buildable even if
# the binary has not been fetched yet.
for binary in ("ffmpeg.exe", "ffprobe.exe"):
    path = ROOT / "bin" / binary
    if path.is_file():
        DATAS.append((str(path), "bin"))

a = Analysis(
    [str(ROOT / "scripts" / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=DATAS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tkinter.test", "unittest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Diora",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Diora",
)

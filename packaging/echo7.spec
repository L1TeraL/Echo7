# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for ECHO-7.

Normally you do not call this file directly: use ``python packaging/build.py``,
which generates the icon and fills in the environment variables below.  The
recipe is shared by Windows, macOS and Linux builds.

Windows / Linux get a single self-contained file.  macOS gets a proper .app
bundle in onedir mode (Apple's policy rejects one-file .app bundles).

Environment:
    ECHO7_ICON     path to a 256x256 PNG (optional)
    ECHO7_CONSOLE  "1" to keep a console window next to the game (debugging)
"""
import os
import sys

ROOT = os.path.dirname(SPECPATH)
ICON = os.environ.get("ECHO7_ICON") or None
CONSOLE = os.environ.get("ECHO7_CONSOLE") == "1"

# Optional local audio overrides (music/ambience/voice/sfx).  The folder only
# holds README/.gitkeep in the repository, so a build without external
# recordings ships no third-party audio and still runs on procedural sound.
AUDIO_ASSETS = os.path.join(ROOT, "assets", "audio")
DATAS = [(AUDIO_ASSETS, os.path.join("assets", "audio"))] if os.path.isdir(AUDIO_ASSETS) else []

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=DATAS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "numpy", "tkinter", "unittest", "pydoc"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe_kwargs = dict(
    name="ECHO-7",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **exe_kwargs)
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="ECHO-7",
    )
    app = BUNDLE(
        coll,
        name="ECHO-7.app",
        icon=ICON,
        bundle_identifier="io.echo7.lastlight",
        version="1.0.0",
        info_plist={
            "CFBundleName": "ECHO-7",
            "CFBundleDisplayName": "ECHO-7: The Last Light",
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.arcade-games",
        },
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **exe_kwargs)

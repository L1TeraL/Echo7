"""Build a standalone ECHO-7 executable for the current OS.

Usage (run from the echo7 folder):

    python -m pip install -r packaging/requirements-build.txt
    python packaging/build.py            # windowed build
    python packaging/build.py --console  # keep a console for logs

Output:
    Windows  dist/ECHO-7.exe
    macOS    dist/ECHO-7.app
    Linux    dist/ECHO-7

PyInstaller cannot cross-compile: run this on Windows to get the .exe, on
macOS for the .app and on Linux for the Linux binary.  The GitHub Actions
workflow in .github/workflows/build.yml builds all three at once.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "packaging", "echo7.spec")
BUILD_DIR = os.path.join(ROOT, "build")
ICON = os.path.join(BUILD_DIR, "icon.png")
DIST = os.path.join(ROOT, "dist")


def make_icon() -> str:
    """Render the app icon from the game's own art, so no asset files ship."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    sys.path.insert(0, ROOT)

    import pygame

    from game import art
    from game import settings as S

    pygame.init()
    size = 256
    icon = pygame.Surface((size, size), 0, 32)
    icon.fill(S.VOID)
    for i in range(size // 2, 0, -1):
        t = i / (size // 2)
        shade = (
            int(S.DEEP[0] + (S.NEBULA_A[0] - S.DEEP[0]) * (1 - t)),
            int(S.DEEP[1] + (S.NEBULA_A[1] - S.DEEP[1]) * (1 - t)),
            int(S.DEEP[2] + (S.NEBULA_A[2] - S.DEEP[2]) * (1 - t)),
        )
        pygame.draw.circle(icon, shade, (size // 2, size // 2), i)
    icon.blit(art.glow(110, S.CYAN, 70), (size // 2 - 110, size // 2 - 110))

    ship = art.ship(0)
    ship = pygame.transform.scale(ship, (ship.get_width() * 11, ship.get_height() * 11))
    icon.blit(ship, ship.get_rect(center=(size // 2, size // 2 + 8)))
    pygame.draw.rect(icon, S.CYAN_DIM, icon.get_rect(), 3)

    os.makedirs(BUILD_DIR, exist_ok=True)
    pygame.image.save(icon, ICON)
    pygame.quit()
    return ICON


def build(console: bool) -> int:
    icon = make_icon()
    env = dict(os.environ)
    env["ECHO7_ICON"] = icon
    env["ECHO7_CONSOLE"] = "1" if console else "0"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        DIST,
        "--workpath",
        os.path.join(BUILD_DIR, "pyinstaller"),
        SPEC,
    ]
    print("[build]", " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT, env=env)
    if result.returncode != 0:
        return result.returncode

    artifact = {
        "win32": os.path.join(DIST, "ECHO-7.exe"),
        "darwin": os.path.join(DIST, "ECHO-7.app"),
    }.get(sys.platform, os.path.join(DIST, "ECHO-7"))
    print("\n[build] ready:", artifact)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Package ECHO-7 as a single executable")
    parser.add_argument("--console", action="store_true", help="keep stdout/stderr visible")
    args = parser.parse_args()
    return build(args.console)


if __name__ == "__main__":
    raise SystemExit(main())

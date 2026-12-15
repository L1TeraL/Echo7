"""Dev helper: render the bitmap font and palette to review pixel quality."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from game import font, settings as S  # noqa: E402


def main() -> None:
    pygame.init()
    screen = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
    screen.fill(S.VOID)

    y = 8
    font.draw(screen, "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ", 8, y, S.WHITE)
    y += 12
    font.draw(screen, "ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789", 8, y, S.STEEL)
    y += 12
    font.draw(screen, ".,:;!?-+/%()[]<>=*'\"#_·→←▲▼★•", 8, y, S.CYAN)
    y += 16
    font.draw(screen, "ЭХО-7: ПОСЛЕДНИЙ СВЕТ", 8, y, S.AMBER, scale=2)
    y += 20
    font.draw(screen, "СОЙКА, ПРИЁМ. МАЯК ДЕРЖИТСЯ.", 8, y, S.WHITE, scale=2, shadow=S.INK)
    y += 22
    font.draw(screen, "ВАХТА 3/12   СЧЁТ 12 480   x4", 8, y, S.CYAN, scale=1)
    y += 10
    font.draw(screen, "ПРОВЕРКА ТЕНИ И ВЫРАВНИВАНИЯ", 8, y, S.WHITE, scale=1, shadow=S.INK)
    y += 16

    # palette swatches
    colors = [
        ("VOID", S.VOID), ("DEEP", S.DEEP), ("DUSK", S.DUSK),
        ("NEB A", S.NEBULA_A), ("NEB B", S.NEBULA_B), ("NEB C", S.NEBULA_C),
        ("CYAN", S.CYAN), ("AMBER", S.AMBER), ("MAGENTA", S.MAGENTA),
        ("RED", S.RED), ("GREEN", S.GREEN), ("STEEL", S.STEEL),
    ]
    x = 8
    for name, col in colors:
        pygame.draw.rect(screen, col, (x, y, 22, 14))
        pygame.draw.rect(screen, S.INK, (x, y, 22, 14), 1)
        font.draw(screen, name, x, y + 16, S.STEEL_MID)
        x += 30

    out = os.path.join(ROOT, "screenshots")
    os.makedirs(out, exist_ok=True)
    big = pygame.transform.scale(screen, (S.WIDTH * 3, S.HEIGHT * 3))
    pygame.image.save(big, os.path.join(out, "font.png"))
    pygame.quit()
    print("saved", os.path.join(out, "font.png"))


if __name__ == "__main__":
    main()

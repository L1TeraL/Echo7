"""Dev helper: contact sheet of all generated sprites and background layers."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from game import art, font, settings as S  # noqa: E402


def main() -> None:
    pygame.init()
    screen = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
    screen.blit(art.build_sky(), (0, 0))
    screen.blit(art.planet_sprite(), (S.WIDTH - 110, 6))
    screen.blit(art.build_beam(), (S.WIDTH // 2 - 20, 0))
    screen.blit(art.build_colony(), (0, S.HEIGHT - 26))

    # ship bank frames
    for i, lean in enumerate((-1, 0, 1)):
        sx = 12 + i * 20
        screen.blit(art.ship(lean), (sx - 14, 40))
        art.draw_engine(screen, sx, 65, 1.0 + i * 0.1)
    font.draw(screen, "SHIP", 8, 62, S.STEEL)

    # meteors
    x = 8
    for frame in (0, 3, 6):
        m = art.meteor_sprite("small", frame, frame)
        screen.blit(m, (x, 80))
        x += 24
    for frame in (0, 4):
        m = art.meteor_sprite("medium", 1, frame)
        screen.blit(m, (x, 80))
        x += 30
    m = art.meteor_sprite("large", 2, 2)
    screen.blit(m, (x, 78))
    font.draw(screen, "METEORS", 8, 102, S.STEEL)

    # enemies
    art.draw_seeker(screen, 30, 126, 0.0)
    art.draw_herald(screen, 60, 126, 0.4)
    art.draw_ram(screen, 90, 126, 0.5)
    art.draw_shard(screen, 118, 126, 0.7)
    for i, kind in enumerate(("repair", "rapid", "triple", "shield")):
        screen.blit(art.pickup_sprite(kind), (138 + i * 18, 120))
    font.draw(screen, "ENEMIES / PICKUPS", 8, 138, S.STEEL)

    # bosses
    art.draw_harvester(screen, 90, 172, 1.0, 0.8)
    art.draw_shepherd(screen, 260, 168, 2.0, 2, 0.0)
    font.draw(screen, "BOSSES", 150, 152, S.STEEL)

    # portraits
    for i, kind in enumerate(("pilot", "sova", "shepherd", "static")):
        art.draw_portrait(screen, kind, 300 + (i % 2) * 40, 100 + (i // 2) * 40, 0.6)

    font.draw(screen, "ECHO-7 / CONTACT SHEET", 8, 8, S.WHITE, scale=1, shadow=S.INK)

    out = os.path.join(ROOT, "screenshots")
    os.makedirs(out, exist_ok=True)
    big = pygame.transform.scale(screen, (S.WIDTH * 3, S.HEIGHT * 3))
    pygame.image.save(big, os.path.join(out, "art.png"))
    pygame.quit()
    print("saved", os.path.join(out, "art.png"))


if __name__ == "__main__":
    main()

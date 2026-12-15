"""Generate a silhouette readability sheet for the visual acceptance audit.

Every key actor is rendered twice: in colour on a dark space backdrop and as
a pure black silhouette on white.  If an actor cannot be identified from the
black shape alone, its design is not doing its job.  Output:
``docs/visual_audit/silhouette_test.png``.

Usage:
    python tools/silhouette_test.py [outfile]
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from game import art, font, settings as S, station_art  # noqa: E402

CELL = 112
SCALE = 2


def render_actor(kind: str) -> pygame.Surface:
    surf = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    cx, cy = CELL // 2, CELL // 2
    t = 1.3
    if kind == "ship":
        spr = art.ship(0)
        surf.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2))
    elif kind == "seeker":
        art.draw_seeker(surf, cx, cy, t, 0.0, warn=False)
    elif kind == "herald":
        art.draw_herald(surf, cx, cy, t, 0.0, warn=True)
    elif kind == "ram":
        art.draw_ram(surf, cx, cy, t, windup=1.0)
    elif kind == "harvester":
        art.draw_harvester(surf, cx, cy, t, 0.4)
    elif kind == "shepherd":
        art.draw_shepherd(surf, cx, cy, t, 2)
    elif kind == "shard":
        art.draw_shard(surf, cx, cy, t)
    elif kind == "pickup_shield":
        spr = art.pickup_sprite("shield")
        surf.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2))
    elif kind == "soyka":
        station_art.draw_soyka(surf, cx, cy + 16, "down", 0.0, False, 0.0, 0.0, t)
    elif kind == "dustbug":
        station_art.draw_dustbug(surf, cx, cy, t)
    elif kind == "spark":
        station_art.draw_spark(surf, cx, cy, t, warn=True)
    elif kind == "solar_panel":
        station_art.draw_solar_panel(surf, cx, cy, 0.6, t, active=True)
    else:
        raise ValueError(kind)
    return surf


def silhouette(surf: pygame.Surface) -> pygame.Surface:
    out = pygame.Surface(surf.get_size())
    out.fill((255, 255, 255))
    w, h = surf.get_size()
    for y in range(h):
        for x in range(w):
            if surf.get_at((x, y)).a >= 40:
                out.set_at((x, y), (8, 10, 18))
    return out


def main() -> None:
    pygame.init()
    actors = [
        ("ship", "ИГРОК"), ("soyka", "СОЙКА"), ("seeker", "ИЩУЩИЙ"),
        ("herald", "ВЕСТНИК"), ("ram", "ТАРАН"), ("dustbug", "ПЫЛЕВИК"),
        ("spark", "ИСКРА"), ("shard", "ОСКОЛОК"), ("pickup_shield", "ЩИТ"),
        ("solar_panel", "ПАНЕЛЬ"), ("harvester", "СБОРЩИК"), ("shepherd", "ПАСТЫРЬ"),
    ]
    cols = 6
    rows = (len(actors) + cols - 1) // cols
    cell_w, cell_h = CELL * SCALE, CELL * SCALE + 18
    sheet = pygame.Surface((cols * cell_w, rows * cell_h * 2))
    sheet.fill((18, 22, 40))
    backdrop = pygame.Surface((CELL, CELL))
    # mid-tone space backdrop for the colour row
    for y in range(CELL):
        for x in range(CELL):
            t = y / CELL
            backdrop.set_at((x, y), (int(14 + 20 * t), int(16 + 22 * t), int(38 + 26 * t)))
    for idx, (kind, label) in enumerate(actors):
        col = idx % cols
        row = idx // cols
        actor = render_actor(kind)
        # colour on dark backdrop
        colour_cell = backdrop.copy()
        colour_cell.blit(actor, (0, 0))
        x0 = col * cell_w
        y0 = row * cell_h * 2
        sheet.blit(pygame.transform.scale(colour_cell, (cell_w, CELL * SCALE)), (x0, y0))
        font.draw(sheet, label, x0 + 6, y0 + CELL * SCALE + 3, S.STEEL)
        # black silhouette on white
        sil = silhouette(actor)
        y1 = y0 + cell_h
        sheet.blit(pygame.transform.scale(sil, (cell_w, CELL * SCALE)), (x0, y1))
        font.draw(sheet, label + " · СИЛУЭТ", x0 + 6, y1 + CELL * SCALE + 3, S.AMBER)
    out = os.path.join(ROOT, "docs", "visual_audit", "silhouette_test.png")
    if len(sys.argv) > 1:
        out = sys.argv[1]
    pygame.image.save(sheet, out)
    print("saved", out)
    pygame.quit()


if __name__ == "__main__":
    main()

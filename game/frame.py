"""Helpers for the full-bleed frame pipeline.

The gameplay canvas stays at the logical 640x360 grid.  When the window has a
different aspect ratio, scenes also render an extended backdrop onto a larger
logical ``frame`` surface with the canvas centred inside it, and the whole
frame is scaled to the window.  These helpers keep the extended artwork
continuous with the safe area (no seams, solid strips or edge-pixel copies).
"""
from __future__ import annotations

import math

import pygame

from . import settings as S


def ctx_of(app):
    """Return the active ``(fw, fh, ox, oy)`` frame context or ``None``."""
    return getattr(app, "_frame_ctx", None)


def origin_of(app) -> tuple[int, int]:
    ctx = ctx_of(app)
    return (ctx[2], ctx[3]) if ctx else (0, 0)


def size_of(app) -> tuple[int, int]:
    ctx = ctx_of(app)
    return (ctx[0], ctx[1]) if ctx else (S.WIDTH, S.HEIGHT)


def frame_geometry(app) -> tuple[int, int, int, int]:
    """Return ``(fw, fh, ox, oy)`` for the app, defaulting to the canvas."""
    ctx = ctx_of(app)
    if ctx:
        return int(ctx[0]), int(ctx[1]), int(ctx[2]), int(ctx[3])
    return S.WIDTH, S.HEIGHT, 0, 0


def cover_scale(src_size: tuple[int, int], dst_size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Return ``(scaled_w, scaled_h, off_x, off_y)`` for a centre cover-crop.

    The source is scaled uniformly so it completely covers ``dst_size`` while
    preserving its aspect ratio; the overflow is cropped symmetrically.
    """
    sw, sh = max(1, int(src_size[0])), max(1, int(src_size[1]))
    dw, dh = max(1, int(dst_size[0])), max(1, int(dst_size[1]))
    scale = max(dw / sw, dh / sh)
    w = max(dw, int(math.ceil(sw * scale)))
    h = max(dh, int(math.ceil(sh * scale)))
    return w, h, (w - dw) // 2, (h - dh) // 2


def cover_fill(target: pygame.Surface, src: pygame.Surface,
               cache: dict | None = None, key=None) -> None:
    """Draw ``src`` over the whole ``target`` preserving proportions.

    Only the uniform cover-scaled sprite (cached when ``cache`` is given) is
    stored; the target is filled edge-to-edge by blitting it at a negative
    crop offset.  Rendering the safe canvas from the same cached sprite keeps
    the centre and the margins part of exactly one continuous image.
    """
    tw, th = target.get_size()
    sw, sh = src.get_size()
    if (sw, sh) == (tw, th):
        target.blit(src, (0, 0))
        return
    ckey = key if key is not None else (id(src), tw, th)
    scaled = cache.get(ckey) if cache is not None else None
    if scaled is None:
        w, h, off_x, off_y = cover_scale((sw, sh), (tw, th))
        scaled = pygame.transform.scale(src, (w, h))
        if cache is not None:
            cache[ckey] = scaled
    else:
        w, h = scaled.get_size()
        off_x = (w - tw) // 2
        off_y = (h - th) // 2
    target.blit(scaled, (-off_x, -off_y))



def cover_draw(target: pygame.Surface, src: pygame.Surface,
               buffers: dict | None = None, key="cover") -> None:
    """Uniformly cover-fill ``target`` with a dynamic (per-frame) ``src``.

    Unlike :func:`cover_fill` the scaled sprite is refreshed every call; an
    optional ``buffers`` dict keeps the temporary surface allocation-free.
    """
    tw, th = target.get_size()
    sw, sh = src.get_size()
    if (sw, sh) == (tw, th):
        target.blit(src, (0, 0))
        return
    w, h, off_x, off_y = cover_scale((sw, sh), (tw, th))
    scaled = buffers.get(key) if buffers is not None else None
    if scaled is None or scaled.get_size() != (w, h):
        scaled = pygame.Surface((w, h), src.get_flags() & pygame.SRCALPHA, 32)
        if buffers is not None:
            buffers[key] = scaled
    try:
        pygame.transform.scale(src, (w, h), scaled)
    except TypeError:
        scaled = pygame.transform.scale(src, (w, h))
        if buffers is not None:
            buffers[key] = scaled
    target.blit(scaled, (-off_x, -off_y))

def cover_surface(src: pygame.Surface, dst_size: tuple[int, int],
                  cache: dict | None = None, key=None) -> pygame.Surface:
    """Return a new surface with ``src`` cover-scaled and centre-cropped."""
    out = pygame.Surface(dst_size, pygame.SRCALPHA if src.get_flags() & pygame.SRCALPHA else 0, 32)
    cover_fill(out, src, cache=cache, key=key)
    return out


def stretch_horizontal(surf: pygame.Surface, shade: pygame.Surface,
                       width: int, y: int) -> None:
    """Blit a row-uniform gradient/letterbox layer stretched to ``width``.

    Such layers consist of horizontal rows only, so widening them preserves
    the exact vertical gradient without distorting any pictorial content.
    """
    if shade.get_width() == width:
        surf.blit(shade, (0, y))
        return
    scaled = pygame.transform.scale(shade, (max(1, int(width)), shade.get_height()))
    surf.blit(scaled, (0, int(y)))



def vshade_top(frame: pygame.Surface, shade: pygame.Surface, origin_y: int,
               height: int) -> None:
    """Draw a top gradient shade from the frame's top edge to the safe band.

    At 16:9 (``origin_y == 0``) this is exactly the original 640-wide shade;
    with vertical frame margins the same gradient continues smoothly to the
    window's top edge instead of ending in a horizontal seam at the canvas.
    """
    fw = frame.get_width()
    span = max(1, int(origin_y) + int(height))
    if shade.get_width() == fw and shade.get_height() == span:
        frame.blit(shade, (0, 0))
        return
    scaled = pygame.transform.scale(shade, (fw, span))
    frame.blit(scaled, (0, 0))


def vshade_bottom(frame: pygame.Surface, shade: pygame.Surface, origin_y: int,
                  height: int) -> None:
    """Draw a bottom gradient shade from the safe band to the frame's edge."""
    fw = frame.get_width()
    fh = frame.get_height()
    top = max(0, int(origin_y) + S.HEIGHT - int(height))
    span = max(1, fh - top)
    if shade.get_width() == fw and shade.get_height() == span:
        frame.blit(shade, (0, top))
        return
    scaled = pygame.transform.scale(shade, (fw, span))
    frame.blit(scaled, (0, top))
def crop_safe_area(frame: pygame.Surface, canvas: pygame.Surface,
                   origin: tuple[int, int]) -> None:
    """Copy the frame's safe 640x360 region into the gameplay canvas."""
    canvas.blit(frame, (0, 0), (origin[0], origin[1], S.WIDTH, S.HEIGHT))


def frame_center(fw: int, fh: int) -> tuple[float, float]:
    return fw * 0.5, fh * 0.5

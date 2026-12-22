"""Isolated gameplay preview for the workshop panel.

The preview runs a tiny self-contained sandbox on its own surface.  It reuses
the real :class:`~game.entities.Player`, real projectiles (:class:`Bullet`),
real meteors (:class:`Meteor`), real enemy classes, the real plasma blast
(:meth:`PlayScene._explode_plasma`) and the real :class:`~game.fx.Fx` effects,
but owns all of its lists and never touches ``app.progress``, the player, the
level or the save file.  Global random state is snapshot/restored around every
update so the preview cannot change gameplay random rolls either.
"""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import font
from . import palette as P
from . import progression
from . import settings as S
from .entities import Bullet, Fragment, Meteor, Player, Seeker
from .fx import Fx, Ring

VIEW_W = 176
VIEW_H = 168

# Time scale only affects presentation speed inside the tiny preview window;
# all distances, speeds, damage and effects are the real game values.
TIME_SCALE = 0.72
CYCLE = 3.0


class _PreviewContext:
    """Sandbox context implementing the API used by Player/Bullet/Enemy/Meteor."""

    def __init__(self, preview):
        self.preview = preview
        self.fx = Fx()
        self.bullets: list[Bullet] = []
        self.meteors: list[Meteor] = []
        self.enemies: list = []
        self.player = preview.player
        self.boss = None
        self.bounds = pygame.Rect(0, 0, VIEW_W, VIEW_H)
        self.events: list[str] = []

    # -- callbacks used by shared entities -----------------------------
    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.events.append(name)

    def kill_meteor(self, m, *, shattered: bool = False) -> None:
        if shattered:
            self.fx.shatter_meteor(m.pos.x, m.pos.y, m.radius, m.size)
            self.events.append("shatter")
        else:
            from .fx import explosion_burst

            explosion_burst(self.fx, m.pos.x, m.pos.y, m.size)
            self.events.append("meteor")

    def kill_enemy(self, e) -> None:
        e.alive = False
        self.fx.explosion(e.pos.x, e.pos.y, S.MAGENTA, 0.9, 0.25)
        self.fx.debris(e.pos.x, e.pos.y, S.MAGENTA, 5, 80)
        self.events.append("enemy")

    def drop_shard(self, x, y) -> None:  # never create preview rewards
        pass

    def drop_pickup(self, x, y, kind) -> None:
        pass

    def on_player_hit(self) -> None:
        pass

    @property
    def arena_active(self) -> bool:
        return False


class _Target(Seeker):
    """Static preview target that uses the real Seeker sprite and damage path."""

    def __init__(self, x, y, hp=2, drift=0.0, radius: float | None = None):
        super().__init__(x, y)
        self.hp = self.max_hp = hp
        self.alive = True
        self.age = 1.0  # no spawn-warning ring in the preview
        if radius is not None:
            self.radius = float(radius)
        self.pos.update(x, y)
        self.home_x = float(x)
        self.home_y = float(y)
        self.drift = float(drift)

    def update(self, dt, ctx):  # custom gentle hover for readability
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        if self.drift:
            self.pos.x = self.home_x + math.sin(self.t * 1.3 + self.home_y * 0.1) * self.drift
        self.pos.y = self.home_y + math.sin(self.t * 1.7 + self.home_x * 0.2) * 1.2


class PreviewSandbox:
    """Miniature real-mechanics firing range for one weapon configuration."""

    def __init__(self, weapon: str, *, script: str | None = None):
        self.weapon = progression.weapon_spec(weapon).id
        self.spec = progression.weapon_spec(self.weapon)
        self.script = script or self.weapon
        self.player = Player(weapon=self.weapon)
        self.player.pos.update(VIEW_W / 2, VIEW_H - 20)
        self.player.aim = pygame.Vector2(0, -1)
        self.player.last_aim = self.player.aim.copy()
        self.ctx = _PreviewContext(self)
        self.t = 0.0
        self.next_fire = 0.35
        self.label = ""
        self.setup_targets()

    # -- layout --------------------------------------------------------
    def setup_targets(self) -> None:
        ctx = self.ctx
        ctx.enemies.clear()
        ctx.meteors.clear()
        cx = VIEW_W / 2
        w = self.weapon
        if w == "plasma":
            rock = Meteor(cx, "large", speed=0.0, drift=0.0, arena=False)
            rock.pos.update(cx, 48)
            rock.vel.update(0, 0)
            rock.arena = True
            ctx.meteors.append(rock)
            # A trailing medium rock behind it shows the blast hitting a
            # fragment-capable divider too.
            rock2 = Meteor(cx + 24, "medium", speed=0.0, drift=0.0, arena=False)
            rock2.pos.update(cx + 24, 48)
            rock2.vel.update(0, 0)
            rock2.arena = True
            ctx.meteors.append(rock2)
            return
        if w == "lancet":
            # Three targets lined up on the central ray for a clear pierce.
            for dy, hp in ((34, 2), (62, 2), (90, 2)):
                ctx.enemies.append(_Target(cx, dy, hp=hp))
            return
        if w == "fan":
            # Three parallel rays: one small target per lane, staggered in
            # height so all three beams visibly hit separate targets.
            spacing = float(self.spec.parallel_spacing or 8.0)
            for dx, y in ((-spacing, 46.0), (0.0, 72.0), (spacing, 98.0)):
                ctx.enemies.append(_Target(cx + dx, y, hp=1, drift=1.0, radius=5.0))
            return
        # Single-projectile weapons (impulse, lancet, plasma).
        ctx.enemies.append(_Target(cx, 48.0, hp=2, drift=10.0))
        ctx.enemies.append(_Target(cx, 82.0, hp=2, drift=6.0))

    # -- simulation ----------------------------------------------------
    def update(self, dt: float) -> None:
        dt = max(0.0, float(dt))
        state = random.getstate()
        try:
            self._update(dt * TIME_SCALE)
        finally:
            random.setstate(state)

    def _update(self, dt: float) -> None:
        self.t += dt
        ctx = self.ctx
        ctx.fx.update(dt)
        if self.t >= self.next_fire:
            self.next_fire = self.t + max(0.16, float(self.spec.cooldown) * 1.15)
            # Reset the preview player's cooldown so the real fire() runs.
            self.player.fire_t = 0.0
            self.player.fire(ctx)

        # Targets hover and keep their real damage methods.
        for e in list(ctx.enemies):
            if e.alive:
                if isinstance(e, _Target):
                    e.update(dt, ctx)
                # Real enemies would otherwise fall forever; freeze their
                # position except for the preview hover implemented above.
        for m in ctx.meteors:
            m.spin = (m.spin + dt * 1.4) % 16
            m.angle += dt * 2.4
            m.update_spin_only = True

        bounds = ctx.bounds
        for b in list(ctx.bullets):
            if not b.alive:
                continue
            # Bullets fly upward; Bullet.update would wrap at game bounds, so
            # advance manually against the preview bounds.
            b.pos += b.vel * dt
            b.life -= dt
            if not bounds.collidepoint(b.pos) or b.life <= 0:
                b.alive = False
                if b.kind == "plasma" and b.life <= 0 and bounds.collidepoint(b.pos):
                    from .scenes import PlayScene

                    PlayScene._explode_plasma(ctx, b.pos.x, b.pos.y, b.splash_radius, b.damage)
            if not b.alive:
                continue
            if b.kind == "plasma":
                targets = [(m) for m in ctx.meteors if m.alive] + [e for e in ctx.enemies if e.alive]
                for target in targets:
                    if (target.pos - b.pos).length_squared() <= (target.radius + b.radius) ** 2:
                        b.alive = False
                        from .scenes import PlayScene

                        PlayScene._explode_plasma(ctx, b.pos.x, b.pos.y, b.splash_radius, b.damage)
                        break
                continue
            targets = [(m) for m in ctx.meteors if m.alive] + [e for e in ctx.enemies if e.alive]
            for target in targets:
                if not b.alive:
                    break
                if id(target) in b.hit_ids or not getattr(target, "alive", True):
                    continue
                if (target.pos - b.pos).length_squared() > (target.radius + b.radius) ** 2:
                    continue
                b.hit_ids.add(id(target))
                target.damage(b.damage, ctx)
                ctx.fx.impact(b.pos.x, b.pos.y, S.AMBER if isinstance(target, Meteor) else S.MAGENTA,
                              0.6, 0.05)
                b.pierce -= 1
                if b.pierce < 0:
                    b.alive = False
        ctx.bullets = [b for b in ctx.bullets if b.alive]
        ctx.meteors = [m for m in ctx.meteors if m.alive]
        ctx.enemies = [e for e in ctx.enemies if e.alive]
        # Respawn a fresh wave when everything is cleared so the loop stays
        # alive and showcases the next volley too.
        if not ctx.meteors and not ctx.enemies and self.t > 0.7:
            if self.script in ("plasma",) and self.t > 1.6:
                self._respawn_keep_bullets()
            elif self.weapon != "plasma":
                self._respawn_keep_bullets()

    def _respawn_keep_bullets(self) -> None:
        bullets = self.ctx.bullets
        fx = self.ctx.fx
        self.ctx = _PreviewContext(self)
        self.ctx.bullets = bullets
        self.ctx.fx = fx
        self.player = Player(weapon=self.weapon)
        self.player.pos.update(VIEW_W / 2, VIEW_H - 20)
        self.player.aim = pygame.Vector2(0, -1)
        self.player.last_aim = self.player.aim.copy()
        self.ctx.player = self.player
        self.t = 0.0
        self.next_fire = 0.25
        self.setup_targets()

    def render(self, surf: pygame.Surface) -> None:
        surf.fill(P.VOID[1])
        # subtle backdrop for depth, kept dark so real sprites stay readable
        art.blit_glow(surf, VIEW_W / 2, VIEW_H - 10, 90, P.VIOLET[1], 70)
        for m in self.ctx.meteors:
            m.draw(surf)
        for e in self.ctx.enemies:
            e.draw(surf)
        for b in self.ctx.bullets:
            b.draw(surf)
        self.player.draw(surf)
        self.ctx.fx.draw(surf)
        self.ctx.fx.draw_flash(surf)


class WorkshopPreview:
    """Controller choosing and rendering the right isolated preview per item."""

    def __init__(self):
        self.tab_key = ""
        self.item_id = ""
        self.t = 0.0
        self.phase = 0
        self.sandbox: PreviewSandbox | None = None
        self._compare_seconds = 0.0
        self._surface = pygame.Surface((VIEW_W, VIEW_H), 0, 32)

    # -- selection -----------------------------------------------------
    def set_item(self, tab_key: str, item_id: str, progress: dict) -> None:
        if tab_key == self.tab_key and item_id == self.item_id:
            return
        state = random.getstate()
        try:
            self.tab_key = tab_key
            self.item_id = item_id
            self.t = 0.0
            self.phase = 0
            self._compare_seconds = 0.0
            self._build(progress)
        finally:
            random.setstate(state)

    def _active_weapon(self, progress: dict) -> str:
        return progression.active_weapon(progress)

    def _build(self, progress: dict) -> None:
        self.sandbox = None
        if self.tab_key == "weapons":
            spec = progression.WEAPONS.get(self.item_id)
            if spec is not None and not getattr(spec, "beam", False):
                self.sandbox = PreviewSandbox(self.item_id)
            return
        if self.tab_key == "ship" and self.item_id == "weapon":
            rate = progression.ship_stats(progress).get("fire_rate_mult", 1.0)
            weapon = self._active_weapon(progress)
            spec = progression.WEAPONS.get(weapon)
            if spec is None or getattr(spec, "beam", False):
                return
            self.sandbox = PreviewSandbox(weapon)
            self.sandbox.player.fire_rate_mult = float(rate)
            self._base_rate = float(rate)
            return
        # Other upgrades use the animated comparison card.

    def update(self, dt: float, progress: dict) -> None:
        state = random.getstate()
        try:
            self.t += dt
            self._compare_seconds += dt
            if self.tab_key == "weapons" and self.sandbox is not None:
                self.sandbox.update(dt)
            elif self.tab_key == "ship" and self.item_id == "weapon" and self.sandbox is not None:
                # Loop between the current cadence and the next module level.
                want = int(self.t / 1.5) % 2
                if want != self.phase:
                    self.phase = want
                    level = progression.upgrade_level(progress, "ship", "weapon")
                    if want == 1 and level < progression.UPGRADES["ship"]["weapon"].max_level:
                        self.sandbox.player.fire_rate_mult = float(self._base_rate * 1.05)
                    else:
                        self.sandbox.player.fire_rate_mult = float(self._base_rate)
                        self.phase = 0
                self.sandbox.update(dt)
        finally:
            random.setstate(state)

    # -- drawing -------------------------------------------------------
    def draw(self, surf: pygame.Surface, rect: pygame.Rect, progress: dict) -> None:
        # Clip all preview drawing to the preview viewport.
        view_x = rect.x + 6
        view_y = rect.y + 24
        prev_clip = surf.get_clip()
        surf.set_clip(pygame.Rect(view_x, view_y, VIEW_W, VIEW_H))
        state = random.getstate()
        try:
            if self.sandbox is not None:
                self.sandbox.render(self._surface)
                surf.blit(self._surface, (view_x, view_y))
            else:
                self._draw_upgrade_card(surf, pygame.Rect(view_x, view_y, VIEW_W, VIEW_H),
                                        progress)
        finally:
            random.setstate(state)
            surf.set_clip(prev_clip)

        # Caption strip under the viewport.
        cap_y = view_y + VIEW_H + 4
        if self.tab_key == "weapons":
            spec = progression.WEAPONS.get(self.item_id)
            text = spec.feature if spec is not None else ""
            self._caption(surf, rect, cap_y, text, S.STEEL)
        else:
            spec, level, cur_txt, next_txt = self._upgrade_texts(progress)
            if spec is not None:
                font.draw(surf, "СЕЙЧАС", rect.x + 10, cap_y, S.CYAN, 1, shadow=S.INK)
                self._wrap_caption(surf, cur_txt, rect.x + 10, cap_y + 10,
                                   rect.width - 20, S.WHITE)
                if level < spec.max_level:
                    font.draw(surf, "ПОСЛЕ", rect.x + 10, cap_y + 30, S.AMBER, 1, shadow=S.INK)
                    self._wrap_caption(surf, next_txt, rect.x + 50, cap_y + 30,
                                       rect.width - 60, S.HUD_GREEN)

    def _upgrade_texts(self, progress: dict):
        track = self.tab_key
        spec = progression.UPGRADES.get(track, {}).get(self.item_id)
        if spec is None:
            return None, 0, "", ""
        level = progression.upgrade_level(progress, track, self.item_id)
        cur = spec.effect_at(level)
        nxt = spec.effect_at(min(spec.max_level, level + 1))
        return spec, level, cur, nxt

    @staticmethod
    def _wrap_caption(surf, text, x, y, width, color):
        for line in font.wrap(str(text).replace("−", "-").replace("±", "+-").replace("°", " ГРАД."),
                              width, 1)[:2]:
            font.draw(surf, line, x, y, color, 1)
            y += 9

    def _caption(self, surf, rect, y, text, color):
        lines = font.wrap(str(text).replace("−", "-").replace("±", "+-").replace("°", " ГРАД."),
                          rect.width - 14, 1)[:3]
        for i, line in enumerate(lines):
            font.draw(surf, line, rect.centerx, y + i * 9, color, 1, "center")

    # -- generic upgrade visual card ------------------------------------
    def _draw_upgrade_card(self, surf: pygame.Surface, rect: pygame.Rect, progress: dict) -> None:
        surf.fill(P.VOID[1])
        cx = rect.centerx
        t = self.t
        art.blit_glow(surf, cx, 98, 74, P.VIOLET[2], 46)
        if self.tab_key == "ship" and self.item_id in ("armor", "engine", "shield"):
            level = progression.upgrade_level(progress, "ship", self.item_id)
            nxt = min(progression.UPGRADES["ship"][self.item_id].max_level, level + 1)
            self._draw_ship_demo(surf, rect, self.item_id, level, nxt, t)
        elif self.tab_key == "station":
            level = progression.upgrade_level(progress, "station", self.item_id)
            nxt = min(progression.UPGRADES["station"][self.item_id].max_level, level + 1)
            self._draw_station_demo(surf, rect, self.item_id, level, nxt, t)
        else:
            self._draw_ship_demo(surf, rect, "weapon", 0, 1, t)

    def _draw_ship_demo(self, surf, rect, kind, level, nxt, t) -> None:
        cx = rect.centerx
        pulse = 0.5 + 0.5 * math.sin(t * 4.0)
        if kind == "engine":
            # Two ships show dash cadence before/after: the dashed afterimage
            # trail reuses the real ship + engine art.
            for row, (lvl, col, label) in enumerate(((level, S.CYAN, "СЕЙЧАС"),
                                                     (nxt, S.AMBER, "ПОСЛЕ"))):
                y = 44 + row * 62
                phase = (t * (1.0 + 0.1 * (lvl - level)) + row * 0.4) % 1.0
                x = int(rect.x + 24 + phase * (rect.width - 48))
                if phase < 0.55:
                    for i in range(1, 4):
                        ghost = art.ship(0).copy()
                        ghost.set_alpha(60 - i * 14)
                        surf.blit(ghost, (x - 18 - i * 5, y - 17))
                art.draw_engine(surf, x, y + 14, t, 1.0)
                surf.blit(art.ship(0), (x - 18, y - 17))
                font.draw(surf, label, rect.x + 8, y - 14, col, 1)
        elif kind == "shield":
            charge = max(0, level) if level > 0 else 0
            next_charge = max(0, nxt)
            y = 62 + int(math.sin(t * 2) * 4)
            surf.blit(art.ship(0), (cx - 18, y - 18))
            if charge > 0:
                art.draw_shield(surf, (cx, y), t, charge)
            if level < nxt:
                # Faint preview ring shows the extra charge after purchase.
                pygame.draw.circle(surf, S.AMBER_DIM, (cx, y), 27, 1)
            for i in range(max(1, next_charge)):
                col = S.CYAN if i < charge else S.STEEL_DARK
                pts = [(rect.x + 20 + i * 12, 132), (rect.x + 26 + i * 12, 135),
                       (rect.x + 23 + i * 12, 141), (rect.x + 20 + i * 12, 138)]
                if i < charge and level >= nxt:
                    col = S.CYAN
                pygame.draw.polygon(surf, col, pts)
            font.draw(surf, f"ЗАРЯДЫ: {charge} -> {nxt}", cx, 144, S.WHITE, 1, "center")
        elif kind == "armor":
            # Hull bar comparison with a real ship silhouette.
            y = 64 + int(math.sin(t * 2) * 3)
            surf.blit(art.ship(0), (cx - 18, y - 18))
            base_hull = S.PLAYER_HULL
            cur_hull = base_hull + 15 * level
            next_hull = base_hull + 15 * nxt
            max_hull = base_hull + 45
            w = rect.width - 36
            x = rect.x + 18
            for row, (h, col, label) in enumerate(((cur_hull, S.GREEN, "СЕЙЧАС"),
                                                    (next_hull, S.AMBER, "ПОСЛЕ"))):
                by = 118 + row * 18
                font.draw(surf, label, rect.x + 10, by, col, 1)
                pygame.draw.rect(surf, S.CYAN_DARK, (x, by + 9, w, 5))
                fill = int(w * min(1.0, h / max_hull))
                pygame.draw.rect(surf, S.GREEN if row == 0 else S.AMBER, (x, by + 9, fill, 5))
                if row == 1 and next_hull > cur_hull:
                    old_w = int(w * cur_hull / max_hull)
                    pygame.draw.rect(surf, S.WHITE, (x + old_w, by + 9,
                                                      max(1, fill - old_w), 5))
        else:
            # Weapon module: cadence pulse rings around a ship.
            y = 70 + int(math.sin(t * 2) * 3)
            surf.blit(art.ship(0), (cx - 18, y - 18))
            for i in range(3):
                r = 18 + int(((t * (1.2 + 0.2 * nxt) + i / 3.0) % 1.0) * 34)
                pygame.draw.circle(surf, S.CYAN_DIM, (cx, y), r, 1)
            font.draw(surf, "ТЕМП ВЫСТРЕЛА", cx, 128, S.WHITE, 1, "center")
            bar_w = rect.width - 40
            fill = int(bar_w * (0.55 + 0.12 * level))
            pygame.draw.rect(surf, S.CYAN_DARK, (rect.x + 20, 140, bar_w, 5))
            pygame.draw.rect(surf, S.CYAN, (rect.x + 20, 140, fill, 5))

    def _draw_station_demo(self, surf, rect, kind, level, nxt, t) -> None:
        cx = rect.centerx
        pulse = 0.5 + 0.5 * math.sin(t * 3.5)
        # Real oxygen/heat ratio bars derived from progression.station_stats.
        base = 100.0
        if kind == "oxygen":
            cur = base * (1.0 + 0.15 * level)
            nxt_v = base * (1.0 + 0.15 * nxt)
            title = "КИСЛОРОД"
            col = S.CYAN
        elif kind == "manipulator":
            cur = 1.0 + 0.12 * level
            nxt_v = 1.0 + 0.12 * nxt
            title = "СКОРОСТЬ РЕМОНТА"
            col = S.AMBER
        else:
            cur = 0.0 if level == 0 else 1.0
            nxt_v = 1.0
            title = "АВАРИЙНЫЙ КОНТУР"
            col = S.GREEN
        # Animated gauge icon.
        r = 26 + int(3 * pulse)
        pygame.draw.circle(surf, S.STEEL_DARK, (cx, 70), r, 2)
        pygame.draw.arc(surf, col, (cx - r, 70 - r, r * 2, r * 2),
                        -math.pi / 2, -math.pi / 2 + math.tau * (0.25 + 0.2 * level + 0.1 * pulse), 3)
        art.blit_glow(surf, cx, 70, 24, col, 46 + int(20 * pulse))
        font.draw(surf, title, cx, 104, S.WHITE, 1, "center")
        w = rect.width - 36
        x = rect.x + 18
        max_v = max(cur, nxt_v, 1e-6)
        for row, (val, c, label) in enumerate(((cur, S.CYAN, "СЕЙЧАС"),
                                                (nxt_v, S.AMBER, "ПОСЛЕ"))):
            y = 120 + row * 17
            font.draw(surf, label, rect.x + 8, y, c, 1)
            pygame.draw.rect(surf, S.CYAN_DARK, (x, y + 8, w, 5))
            fill = int(w * min(1.0, val / max_v)) if max_v else 0
            if fill > 0:
                pygame.draw.rect(surf, c, (x, y + 8, fill, 5))

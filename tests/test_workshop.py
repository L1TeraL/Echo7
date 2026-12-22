"""FR-4 workshop tests: title entry, catalogue, purchases and station overlay."""
from __future__ import annotations

import copy
import os

import pygame
import pytest

from conftest import advance
from game import font, progression, save as save_mod, scenes, settings as S, station, workshop


def _save_path(app) -> str:
    return app.save_path or save_mod.DEFAULT_PATH


def _key(target, key: int) -> None:
    """Send a KEYDOWN to an app, scene or panel."""
    target.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def _open_station(app, day=1, next_watch=5, briefing=True):
    scene = station.DayShiftScene(app, day, next_watch, briefing=briefing)
    app.scene = scene
    return scene


# ---------------------------------------------------------------------------
# Title entry and scene navigation
# ---------------------------------------------------------------------------

def test_title_menu_has_workshop_in_spec_order_and_fits_panel(app) -> None:
    app.progress["unlocked"] = 1
    title = scenes.TitleScene(app)
    assert title.options == ["НОВАЯ ИГРА", "МАСТЕРСКАЯ", "УПРАВЛЕНИЕ", "НАСТРОЙКИ", "ВЫХОД"]

    app.progress["unlocked"] = 12
    title.rebuild_options()
    assert title.options == [
        "ПРОДОЛЖИТЬ ВАХТУ", "НОВАЯ ИГРА", "МАСТЕРСКАЯ",
        "УПРАВЛЕНИЕ", "НАСТРОЙКИ", "ВЫХОД",
    ]
    assert len(title.options) == 6

    # Every option is rendered inside the menu panel and above the bottom band.
    drawn = []
    orig = font.draw

    def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
        rect = orig(surface, text, x, y, color, scale, align, shadow, shadow_offset)
        drawn.append((text, rect))
        return rect

    font.draw = capture
    try:
        title.t = 2.0
        title.draw(app.canvas)
    finally:
        font.draw = orig
    band_top = S.HEIGHT - 46
    panel_bottom = 172 - 8 + len(title.options) * 19 + 14
    assert panel_bottom < band_top
    for opt in title.options:
        rects = [r for text, r in drawn if text == opt]
        assert rects, opt
        assert all(r.bottom < band_top for r in rects)
        assert all(r.left >= S.WIDTH // 2 - 112 and r.right <= S.WIDTH // 2 + 112 for r in rects)


def test_title_workshop_opens_and_escape_or_b_returns_to_title(app) -> None:
    app.progress["sparks"] = 77
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "fan"
    before = copy.deepcopy(app.progress)
    title = scenes.TitleScene(app)
    app.scene = title
    title.selected = title.options.index("МАСТЕРСКАЯ")
    title.activate()
    assert isinstance(app.scene, workshop.WorkshopScene)
    ws = app.scene
    assert ws.panel.current_id() == "fan"  # initial highlight = active weapon
    ws.panel.draw(app.canvas)
    _key(ws, pygame.K_ESCAPE)
    assert isinstance(app.scene, scenes.TitleScene)
    assert app.progress == before

    # B also closes the workshop scene.
    title = app.scene
    title.selected = title.options.index("МАСТЕРСКАЯ")
    title.activate()
    assert isinstance(app.scene, workshop.WorkshopScene)
    _key(app.scene, pygame.K_b)
    assert isinstance(app.scene, scenes.TitleScene)
    assert app.progress == before


def test_panel_navigation_tabs_rows_wrap_and_remember_rows(app) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan", "lancet"]
    app.progress["active_weapon"] = "lancet"
    panel = workshop.WorkshopPanel(app)
    assert panel.tab_key == "weapons"
    assert panel.current_id() == "lancet"

    _key(panel, pygame.K_DOWN)
    assert panel.current_id() == "plasma"
    _key(panel, pygame.K_s)
    assert panel.current_id() == "beam"
    _key(panel, pygame.K_s)
    assert panel.current_id() == "impulse"
    _key(panel, pygame.K_w)
    assert panel.current_id() == "beam"
    _key(panel, pygame.K_w)
    assert panel.current_id() == "plasma"
    _key(panel, pygame.K_UP)
    assert panel.current_id() == "lancet"

    _key(panel, pygame.K_RIGHT)
    assert panel.tab_key == "ship"
    assert panel.current_id() == "armor"
    _key(panel, pygame.K_s)
    assert panel.current_id() == "engine"
    _key(panel, pygame.K_d)
    assert panel.tab_key == "station"
    assert panel.current_id() == "oxygen"
    _key(panel, pygame.K_w)
    assert panel.current_id() == "circuit"  # wraps to the last row
    _key(panel, pygame.K_a)
    assert panel.tab_key == "ship"
    assert panel.current_id() == "engine"  # remembered per tab
    _key(panel, pygame.K_a)
    assert panel.tab_key == "weapons"
    assert panel.current_id() == "lancet"


# ---------------------------------------------------------------------------
# Purchases, selection, messages, saving, rendering
# ---------------------------------------------------------------------------

def test_buy_weapon_selects_and_saves_then_rejects_insufficient(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 100
    app.progress["owned_weapons"] = ["impulse"]
    app.progress["active_weapon"] = "impulse"
    panel = workshop.WorkshopPanel(app)

    # Active weapon: no change, no save.
    assert panel.activate() == "active"
    assert panel.message == "АКТИВНО"
    assert app.progress["sparks"] == 100
    assert not os.path.exists(_save_path(app))

    # Fan costs 90: bought, auto-selected, saved at once.
    _key(panel, pygame.K_s)
    assert panel.current_id() == "fan"
    assert panel.activate() == "bought"
    assert panel.message == "КУПЛЕНО"
    assert 1.5 <= panel.message_t <= 2.0
    assert app.progress["sparks"] == 20
    assert app.progress["owned_weapons"] == ["impulse", "fan"]
    assert app.progress["active_weapon"] == "fan"
    saved = save_mod.load(_save_path(app))
    assert saved["sparks"] == 20
    assert saved["owned_weapons"] == ["impulse", "fan"]
    assert saved["active_weapon"] == "fan"

    # Lancet costs 120 but only 10 sparks remain: rejected without mutations.
    _key(panel, pygame.K_s)
    assert panel.current_id() == "lancet"
    before = copy.deepcopy(app.progress)
    saved_before = open(_save_path(app), "rb").read()
    assert panel.activate() == "rejected"
    assert panel.message == "НЕ ХВАТАЕТ ИСКР"
    assert app.progress == before
    assert open(_save_path(app), "rb").read() == saved_before

    # Selecting an already-owned, non-active weapon persists the choice.
    _key(panel, pygame.K_w)
    _key(panel, pygame.K_w)
    assert panel.current_id() == "impulse"  # owned but not active after fan buy
    assert panel.activate() == "selected"
    assert panel.message == "ВЫБРАНО"
    assert app.progress["active_weapon"] == "impulse"
    assert save_mod.load(_save_path(app))["active_weapon"] == "impulse"

    # Unknown IDs are safe no-ops.
    snapshot = copy.deepcopy(app.progress)
    assert panel._activate_weapon("nope") == "none"
    assert panel._activate_upgrade("ship", "nope") == "none"
    assert panel._activate_upgrade("nope", "armor") == "none"
    assert app.progress == snapshot


def test_purchase_weapon_with_exact_funds_after_owning_other(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 110
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "fan"
    panel = workshop.WorkshopPanel(app)
    panel.row_index = progression.WEAPON_ORDER.index("lancet")
    assert panel.activate() == "bought"
    assert app.progress["sparks"] == 0
    assert app.progress["active_weapon"] == "lancet"
    assert save_mod.load(_save_path(app))["sparks"] == 0


def test_upgrade_purchase_levels_max_and_insufficient(app) -> None:
    app.progress["sparks"] = 160
    panel = workshop.WorkshopPanel(app)
    _key(panel, pygame.K_RIGHT)  # ship tab, row armor
    assert panel.current_id() == "armor"
    assert panel.activate() == "bought"
    assert app.progress["sparks"] == 90
    assert app.progress["ship_upgrades"]["armor"] == 1
    assert panel.message == "КУПЛЕНО"
    assert save_mod.load(_save_path(app))["ship_upgrades"]["armor"] == 1

    # Next armor level costs 100, only 90 sparks: no mutation.
    before = copy.deepcopy(app.progress)
    assert panel.activate() == "rejected"
    assert panel.message == "НЕ ХВАТАЕТ ИСКР"
    assert app.progress == before

    app.progress["sparks"] = 1000
    assert panel.activate() == "bought"
    assert app.progress["ship_upgrades"]["armor"] == 2
    assert panel.activate() == "bought"
    assert app.progress["ship_upgrades"]["armor"] == 3
    assert panel.activate() == "maxed"
    assert panel.message == "МАКС. УРОВЕНЬ"
    before = copy.deepcopy(app.progress)
    assert panel.activate() == "maxed"
    assert app.progress == before
    assert save_mod.load(_save_path(app))["ship_upgrades"]["armor"] == 3


def test_panel_messages_clear_after_timeout(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 200
    panel = workshop.WorkshopPanel(app)
    _key(panel, pygame.K_DOWN)
    panel.activate()
    assert panel.message == "КУПЛЕНО"
    panel.update(1.0)
    assert panel.message == "КУПЛЕНО"
    assert panel.message_t > 0
    panel.update(1.0)
    assert panel.message == ""
    assert panel.message_t == 0.0


def test_save_failure_does_not_crash_and_keeps_purchase(monkeypatch, app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 100

    def boom() -> None:
        raise OSError("disk full")

    monkeypatch.setattr(app, "_save", boom)
    panel = workshop.WorkshopPanel(app)
    _key(panel, pygame.K_DOWN)
    assert panel.activate() == "bought"
    assert panel.message == "КУПЛЕНО"
    assert app.progress["sparks"] == 20
    assert app.progress["owned_weapons"] == ["impulse", "fan"]


def test_panel_renders_all_tabs_without_text_leaving_panel_or_font(app) -> None:
    app.progress["sparks"] = 2040
    app.progress["ship_upgrades"] = {"armor": 2, "engine": 1, "shield": 0, "weapon": 3}
    app.progress["station_upgrades"] = {"oxygen": 2, "manipulator": 1, "circuit": 1}
    panel = workshop.WorkshopPanel(app)
    panel.message = "НЕ ХВАТАЕТ ИСКР"
    panel.message_t = 1.0
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    p = workshop.PANEL_RECT
    orig = font.draw
    for tab in range(3):
        panel.tab = tab
        for row in range(len(panel.row_ids())):
            panel.row_index = row
            drawn = []

            def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
                rect = orig(surface, text, x, y, color, scale, align, shadow, shadow_offset)
                drawn.append((text, rect))
                return rect

            font.draw = capture
            try:
                panel.draw(surf)
            finally:
                font.draw = orig
            assert drawn
            for text, rect in drawn:
                assert p.left <= rect.left and rect.right <= p.right, (tab, row, text, rect)
                assert p.top <= rect.top and rect.bottom <= p.bottom, (tab, row, text, rect)
                missing = {ch for ch in text if ch != " " and ch not in font.GLYPHS}
                assert not missing, (text, missing)


# ---------------------------------------------------------------------------
# Station overlay: availability, freezing and station upgrades
# ---------------------------------------------------------------------------

def test_station_b_opens_only_on_safe_states(app) -> None:
    for state in ("briefing", "choice", "failed"):
        scene = _open_station(app, briefing=True)
        if state == "choice":
            scene.state = "choice"
        elif state == "failed":
            scene.fail_day("КОРПУС")
        else:
            scene.state = "briefing"
        assert scene.can_open_workshop()
        _key(scene, pygame.K_b)
        assert isinstance(scene.workshop, workshop.WorkshopPanel)
        assert scene.state == state
        scene.draw(app.canvas)
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
        # Esc closes and returns to the same screen/state.
        _key(scene, pygame.K_ESCAPE)
        assert scene.workshop is None
        assert scene.state == state


def test_station_b_ignored_in_play_pause_repair_and_reading(app) -> None:
    scene = _open_station(app, briefing=False)
    assert scene.state == "play"

    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert scene.state == "play"

    scene.paused = True
    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert scene.paused is True
    scene.paused = False

    # During active repair.
    panel_task = next(t for t in scene.tasks if t.kind == "panel")
    scene.player.pos.update(panel_task.x, panel_task.y)
    _key(scene, pygame.K_e)
    assert scene.focus is not None
    focus = scene.focus
    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert scene.focus is focus
    _key(scene, pygame.K_ESCAPE)
    assert scene.focus is None

    # During log reading.
    log = scene.logs[0]
    scene.read_log(log)
    assert scene.reading is log
    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert scene.reading is log


def test_station_overlay_freezes_timers_oxygen_radio_and_fx(app) -> None:
    scene = _open_station(app, briefing=True)
    scene.radio_line = ("ТЕСТ", "sova")
    scene.radio_t = 3.2
    scene.radio_queue = [("ОЧЕРЕДЬ", "sova")]
    scene.room_banner = "КОРИДОР"
    scene.room_banner_t = 2.2
    scene.fx.spark(100, 100, S.WHITE, 3, 60.0, 1.0, 1)
    particle = scene.fx.particles[0]
    scene.fx.shake.add(0.4)
    before = {
        "oxygen": scene.oxygen,
        "oxygen_max": scene.oxygen_max,
        "elapsed": scene.elapsed,
        "state_t": scene.state_t,
        "briefing_reveal": scene.briefing_reveal,
        "briefing_hold": scene.briefing_hold,
        "briefing_index": scene.briefing_index,
        "radio_t": scene.radio_t,
        "radio_line": scene.radio_line,
        "radio_queue": list(scene.radio_queue),
        "room_banner_t": scene.room_banner_t,
        "atmo_t": scene.atmo.t,
        "particle_life": particle.life,
        "particle_pos": (particle.x, particle.y),
        "shake_t": scene.fx.shake._t,
        "flash": scene.fx.flash,
    }
    _key(scene, pygame.K_b)
    assert scene.workshop is not None
    panel = scene.workshop
    # Input belongs to the workshop: Space/E only act on the list, R is
    # ignored, and none of it advances the briefing underneath.
    _key(scene, pygame.K_SPACE)
    _key(scene, pygame.K_e)
    _key(scene, pygame.K_r)
    for _ in range(90):
        scene.update(1 / 60)
    after = {
        "oxygen": scene.oxygen,
        "oxygen_max": scene.oxygen_max,
        "elapsed": scene.elapsed,
        "state_t": scene.state_t,
        "briefing_reveal": scene.briefing_reveal,
        "briefing_hold": scene.briefing_hold,
        "briefing_index": scene.briefing_index,
        "radio_t": scene.radio_t,
        "radio_line": scene.radio_line,
        "radio_queue": list(scene.radio_queue),
        "room_banner_t": scene.room_banner_t,
        "atmo_t": scene.atmo.t,
        "particle_life": particle.life,
        "particle_pos": (particle.x, particle.y),
        "shake_t": scene.fx.shake._t,
        "flash": scene.fx.flash,
    }
    assert after == before
    # Only the workshop's own timers advance.
    assert panel.t >= 1.4
    # Closing returns to the exact same screen without recreating the scene.
    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert app.scene is scene
    assert scene.state == "briefing"
    scene.update(0.5)
    assert scene.state_t > before["state_t"]
    assert scene.briefing_reveal > before["briefing_reveal"]


def test_failed_screen_r_is_ignored_while_overlay_open(app) -> None:
    scene = _open_station(app, briefing=False)
    scene.fail_day("КОРПУС")
    _key(scene, pygame.K_b)
    assert scene.workshop is not None
    _key(scene, pygame.K_r)
    assert scene.state == "failed"
    assert app.scene is scene
    assert scene.workshop is not None
    closing_state_t = scene.state_t
    scene.update(0.25)
    assert scene.state_t == closing_state_t


def test_oxygen_bought_during_briefing_applies_to_current_shift(app) -> None:
    app.progress["sparks"] = 60
    scene = _open_station(app, day=1, next_watch=5, briefing=True)
    base_o2 = scene.plan.o2
    assert scene.oxygen_max == pytest.approx(base_o2)
    _key(scene, pygame.K_b)
    panel = scene.workshop
    _key(panel, pygame.K_RIGHT)  # ship
    _key(panel, pygame.K_RIGHT)  # station
    assert panel.current_id() == "oxygen"
    _key(panel, pygame.K_RETURN)
    assert panel.message == "КУПЛЕНО"
    assert app.progress["sparks"] == 0
    assert app.progress["station_upgrades"]["oxygen"] == 1
    assert scene.oxygen_max == pytest.approx(base_o2 * 1.15)
    assert scene.oxygen == pytest.approx(base_o2 * 1.15)
    assert scene.state == "briefing"
    assert save_mod.load(_save_path(app))["station_upgrades"]["oxygen"] == 1
    # Second level cannot be bought without sparks.
    _key(panel, pygame.K_RETURN)
    assert panel.message == "НЕ ХВАТАЕТ ИСКР"
    assert app.progress["station_upgrades"]["oxygen"] == 1


def test_oxygen_bought_on_failed_screen_applies_on_retry_not_current(app) -> None:
    app.progress["sparks"] = 60
    scene = _open_station(app, day=2, next_watch=9, briefing=False)
    scene.fail_day("КИСЛОРОД")
    base_o2 = scene.plan.o2
    _key(scene, pygame.K_b)
    panel = scene.workshop
    _key(panel, pygame.K_RIGHT)
    _key(panel, pygame.K_RIGHT)
    _key(panel, pygame.K_RETURN)
    assert app.progress["station_upgrades"]["oxygen"] == 1
    # Purchased on the failed screen: the failed scene keeps its old value.
    assert scene.oxygen_max == pytest.approx(base_o2)
    # A retry/new shift starts with the upgraded reserve.
    retry = station.DayShiftScene(app, 2, 9, briefing=False)
    assert retry.oxygen_max == pytest.approx(base_o2 * 1.15)
    assert retry.oxygen == pytest.approx(base_o2 * 1.15)


def test_station_safe_screens_show_workshop_hint(app) -> None:
    orig = font.draw
    for state in ("briefing", "choice", "failed"):
        scene = _open_station(app, briefing=True)
        if state == "choice":
            scene.state = "choice"
        elif state == "failed":
            scene.fail_day("КОРПУС")
        texts = []

        def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
            texts.append(text)
            return orig(surface, text, x, y, color, scale, align, shadow, shadow_offset)

        font.draw = capture
        try:
            scene.draw(app.canvas)
        finally:
            font.draw = orig
        assert any("B — МАСТЕРСКАЯ" in text for text in texts), state


def test_station_overlay_and_title_workshop_round_trip_via_app_events(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 120
    app.progress["active_weapon"] = "impulse"
    title = scenes.TitleScene(app)
    app.scene = title
    title.selected = title.options.index("МАСТЕРСКАЯ")
    _key(app, pygame.K_RETURN)
    assert isinstance(app.scene, workshop.WorkshopScene)
    # Advance the workshop scene itself (not the game) and draw it.
    for _ in range(5):
        app.scene.update(1 / 60)
    app.scene.draw(app.canvas)
    app.present()
    _key(app, pygame.K_ESCAPE)
    assert isinstance(app.scene, scenes.TitleScene)

    scene = _open_station(app, briefing=True)
    _key(app, pygame.K_b)
    assert scene.workshop is not None
    advance(app, 0.5)
    assert scene.workshop is not None
    assert scene.state == "briefing"
    _key(app, pygame.K_b)
    assert scene.workshop is None

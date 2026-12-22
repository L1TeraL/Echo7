from __future__ import annotations

import copy

from game import progression as prog
from game import save as save_mod


def _fresh(**overrides) -> dict:
    data = copy.deepcopy(save_mod.DEFAULTS)
    data.update(overrides)
    return prog.sanitize_profile(data)


def test_catalog_prices_limits_and_order_match_the_spec() -> None:
    assert prog.WEAPON_ORDER == ("impulse", "fan", "lancet", "plasma", "beam")
    assert [prog.WEAPONS[w].price for w in prog.WEAPON_ORDER] == [0, 80, 110, 150, 180]
    assert [prog.WEAPONS[w].unlock_watch for w in prog.WEAPON_ORDER] == [1, 3, 5, 7, 13]
    assert prog.UPGRADE_ORDER["ship"] == ("armor", "engine", "shield", "weapon")
    assert "triple_beam" not in prog.UPGRADES["ship"]
    assert "triple_beam" not in prog.UPGRADE_ORDER["ship"]
    assert prog.UPGRADE_ORDER["station"] == ("oxygen", "manipulator", "circuit")

    assert prog.UPGRADES["ship"]["armor"].prices == (70, 100, 140)
    assert prog.UPGRADES["ship"]["engine"].prices == (60, 90, 120)
    assert prog.UPGRADES["ship"]["shield"].prices == (80, 110, 150)
    assert prog.UPGRADES["ship"]["weapon"].prices == (80, 110, 150)
    assert prog.UPGRADES["station"]["oxygen"].prices == (60, 90)
    assert prog.UPGRADES["station"]["manipulator"].prices == (60, 90)
    assert prog.UPGRADES["station"]["circuit"].prices == (110,)
    assert [prog.UPGRADES[t][u].max_level for t in ("ship", "station") for u in prog.UPGRADE_ORDER[t]] == [3, 3, 3, 3, 2, 2, 1]

    assert prog.TOTAL_WEAPON_COST == 520
    assert prog.TOTAL_SHIP_COST == 1260
    assert prog.TOTAL_STATION_COST == 410
    assert prog.TOTAL_CATALOG_COST == 2190


def test_weapon_spec_falls_back_to_impulse() -> None:
    assert prog.weapon_spec("impulse").cooldown == 0.155
    assert prog.weapon_spec("fan").pellets == 3
    assert prog.weapon_spec("lancet").pierce == 2
    assert prog.weapon_spec("plasma").splash_radius == 64.8
    assert prog.weapon_spec("unknown") is prog.WEAPONS["impulse"]
    assert prog.weapon_spec(None) is prog.WEAPONS["impulse"]


def test_buy_weapon_spends_selects_and_rejects_bad_cases() -> None:
    p = _fresh(sparks=200, unlocked=7)
    assert prog.buy_weapon(p, "fan") is True
    assert p["sparks"] == 120
    assert p["owned_weapons"] == ["impulse", "fan"]
    assert p["active_weapon"] == "fan"

    before = copy.deepcopy(p)
    assert prog.buy_weapon(p, "fan") is False
    assert p == before
    assert prog.buy_weapon(p, "nope") is False
    assert p == before

    p["sparks"] = 10
    before = copy.deepcopy(p)
    assert prog.buy_weapon(p, "plasma") is False
    assert p == before
    # Locked weapons cannot be bought even with enough sparks.
    locked = _fresh(sparks=500, unlocked=1)
    assert prog.buy_weapon(locked, "fan") is False


def test_select_weapon_only_from_owned() -> None:
    p = _fresh(sparks=500, unlocked=7)
    assert prog.select_weapon(p, "fan") is False
    assert prog.buy_weapon(p, "fan") is True
    assert prog.buy_weapon(p, "lancet") is True
    assert p["active_weapon"] == "lancet"
    assert prog.select_weapon(p, "fan") is True
    assert p["active_weapon"] == "fan"
    assert prog.select_weapon(p, "plasma") is False


def test_buy_upgrade_multi_level_and_rejections() -> None:
    p = _fresh(sparks=1000)
    assert prog.upgrade_cost("ship", "armor", 0) == 70
    assert prog.buy_upgrade(p, "ship", "armor") is True
    assert p["ship_upgrades"]["armor"] == 1
    assert p["sparks"] == 930
    assert prog.buy_upgrade(p, "ship", "armor") is True
    assert p["ship_upgrades"]["armor"] == 2
    assert p["sparks"] == 830
    assert prog.buy_upgrade(p, "ship", "armor") is True
    assert p["sparks"] == 690
    assert prog.upgrade_cost("ship", "armor", 3) is None
    before = copy.deepcopy(p)
    assert prog.buy_upgrade(p, "ship", "armor") is False
    assert p == before

    assert prog.buy_upgrade(p, "station", "circuit") is True
    assert p["sparks"] == 580
    assert prog.upgrade_cost("station", "circuit", 1) is None
    before = copy.deepcopy(p)
    assert prog.buy_upgrade(p, "station", "circuit") is False
    assert p == before
    assert prog.buy_upgrade(p, "ship", "nope") is False
    assert prog.buy_upgrade(p, "nope", "armor") is False

    p["sparks"] = 59
    before = copy.deepcopy(p)
    assert prog.buy_upgrade(p, "station", "oxygen") is False
    assert p == before


def test_stats_zero_levels_and_max_levels() -> None:
    p = _fresh()
    assert prog.ship_stats(p) == {
        "armor_bonus": 0,
        "dash_cd_mult": 1.0,
        "start_shield": 0,
        "shield_cap": 2,
        "fire_rate_mult": 1.0,
        "bullet_speed_mult": 1.0,
    }
    assert prog.station_stats(p) == {
        "oxygen_mult": 1.0,
        "repair_speed_mult": 1.0,
        "heat_rate_mult": 1.0,
        "circuit": False,
    }

    p["ship_upgrades"] = {"armor": 3, "engine": 3, "shield": 3, "weapon": 3, "triple_beam": 1}
    p["station_upgrades"] = {"oxygen": 2, "manipulator": 2, "circuit": 1}
    ship = prog.ship_stats(p)
    assert ship["armor_bonus"] == 45
    assert ship["dash_cd_mult"] == 0.7
    assert ship["start_shield"] == 3
    assert ship["shield_cap"] == 5
    assert ship["fire_rate_mult"] == 1.15
    assert ship["bullet_speed_mult"] == 1.15
    assert "universal_triple" not in ship
    assert prog.buy_upgrade(p, "ship", "triple_beam") is False
    station = prog.station_stats(p)
    assert station["oxygen_mult"] == 1.3
    assert station["repair_speed_mult"] == 1.24
    assert station["heat_rate_mult"] == 0.8
    assert station["circuit"] is True


def test_has_workshop_progress_and_reset() -> None:
    p = _fresh()
    assert prog.has_workshop_progress(p) is False
    p["sparks"] = 1
    assert prog.has_workshop_progress(p) is True
    p["sparks"] = 0
    p["owned_weapons"] = ["impulse", "fan"]
    assert prog.has_workshop_progress(p) is True
    p["owned_weapons"] = ["impulse"]
    p["station_upgrades"]["oxygen"] = 1
    assert prog.has_workshop_progress(p) is True

    p.update({"unlocked": 7, "best_score": 1234, "endings": ["duty"], "sparks": 80})
    prog.reset_workshop(p)
    assert p["sparks"] == 0
    assert p["owned_weapons"] == ["impulse"]
    assert p["active_weapon"] == "impulse"
    assert p["ship_upgrades"] == {"armor": 0, "engine": 0, "shield": 0, "weapon": 0}
    assert p["station_upgrades"] == {"oxygen": 0, "manipulator": 0, "circuit": 0}
    assert p["unlocked"] == 7 and p["best_score"] == 1234 and p["endings"] == ["duty"]


def test_sanitize_profile_rejects_malformed_values() -> None:
    p = {
        "sparks": "120",
        "owned_weapons": ["fan", "fan", "bogus", 3],
        "active_weapon": "lancet",
        "ship_upgrades": {"armor": True, "engine": "2", "shield": 99, "weapon": -3, "x": 2},
        "station_upgrades": "garbage",
    }
    prog.sanitize_profile(p)
    assert p["sparks"] == 0
    assert p["owned_weapons"] == ["impulse", "fan"]
    assert p["active_weapon"] == "impulse"
    assert p["ship_upgrades"] == {"armor": 0, "engine": 0, "shield": 3, "weapon": 0}
    assert p["station_upgrades"] == {"oxygen": 0, "manipulator": 0, "circuit": 0}

    p = _fresh(owned_weapons=["fan"], active_weapon="fan", sparks=-5)
    assert p["owned_weapons"] == ["impulse", "fan"]
    assert p["active_weapon"] == "fan"
    assert p["sparks"] == 0

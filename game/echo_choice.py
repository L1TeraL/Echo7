"""Day-one choice and its local consequences in watch five.

This data has no Pygame dependency and is derived from the existing
``day_choices`` save field. Forecasts observe the spawn director without
mutating its timers or random-number generator.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class EchoChoiceEffect:
    choice: str = ""
    colony_bonus: int = 0
    sensor_lead: float = 0.0
    hud_label: str = ""
    description: str = ""


NO_EFFECT = EchoChoiceEffect()
DAY_ONE_EFFECTS = {
    "habitat": EchoChoiceEffect(
        choice="habitat", colony_bonus=14, hud_label="РЕЗЕРВ +14",
        description="ВАХТА 5: +14 К ПРОЧНОСТИ КОЛОНИИ",
    ),
    "sensors": EchoChoiceEffect(
        choice="sensors", sensor_lead=0.9, hud_label="СЕНСОРЫ",
        description="ВАХТА 5: СКАНЕР МЕТЕОРОВ И РОЯ ЗА 0,9 С",
    ),
}


def watch_effect(progress: Mapping, watch: int) -> EchoChoiceEffect:
    """The chosen bonus applies on watch 5 only, including retries/resumes."""
    if watch != 5 or not isinstance(progress, Mapping):
        return NO_EFFECT
    choices = progress.get("day_choices")
    if not isinstance(choices, Mapping):
        return NO_EFFECT
    choice = choices.get("1")
    return DAY_ONE_EFFECTS.get(choice, NO_EFFECT) if isinstance(choice, str) else NO_EFFECT


@dataclass(frozen=True)
class SensorAlert:
    kind: str
    label: str
    eta: float
    urgency: float


def sensor_alerts(effect: EchoChoiceEffect, spawner, enemy_count: int) -> tuple[SensorAlert, ...]:
    """Upcoming regular spawn pulses within the scanner lead time.

    This is deliberately a timing forecast, not an aiming assist. Regular
    meteor and enemy spawn timers come directly from the director. We suppress
    pulses after the end of the watch and enemy pulses currently blocked by
    the crowd cap; the usual fixed opening wave still takes priority.
    Occasional random beat events are not predicted because their composition
    is decided only on spawn. The function changes no gameplay or RNG state.
    """
    lead = effect.sensor_lead
    if lead <= 0 or spawner.stopped or spawner.boss_spawned:
        return ()
    level = spawner.level
    if level.index != 5:
        return ()
    remaining = max(0.0, level.duration - spawner.time)
    if remaining <= 0:
        return ()
    alerts: list[SensorAlert] = []

    def add(kind: str, label: str, eta: float) -> None:
        if 0.0 <= eta <= lead and eta < remaining:
            alerts.append(SensorAlert(kind, label, eta, 1.0 - eta / lead))

    add("meteor", "МЕТЕОРЫ", spawner.meteor_t)
    fixed_opening = spawner.opening_index < len(level.opening)
    if level.enemy_weights and (fixed_opening or enemy_count < level.max_enemies):
        add("enemy", "РОЙ", spawner.enemy_t)
    return tuple(sorted(alerts, key=lambda a: (a.eta, a.kind)))

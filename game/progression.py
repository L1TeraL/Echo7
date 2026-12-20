"""Pure progression data and rules for sparks, weapons and upgrades.

This module deliberately has no Pygame imports: it is the single source of
truth for the workshop catalogue, prices, purchase rules and the derived ship
and station stats.  Scenes and the save layer call into it, never the other
way around.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import settings as S


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WeaponSpec:
    id: str
    name: str
    price: int
    cooldown: float
    rapid_cd: float
    speed: float
    damage: int
    pellets: int = 1
    spread: float = 0.0
    pierce: int = 0
    splash_radius: float = 0.0
    life: float = 0.0
    role: str = ""
    feature: str = ""
    radius: float = 2.0
    # Chapter progression: the weapon becomes purchasable once the player has
    # reached this watch (``progress["unlocked"] >= unlock_watch``).
    unlock_watch: int = 1
    # Lateral offset (px) between parallel beams of the base triple-shot
    # weapon.  Zero means every pellet leaves from the same muzzle along its
    # own angle.
    parallel_spacing: float = 0.0


# Hotkey order 1-4 is fixed by the spec.
WEAPON_ORDER = ("impulse", "fan", "lancet", "plasma")

# Temporary "triple shot" pickup: every weapon gets two extra shots offset by
# this angle (degrees) from the central aim.  A base triple-shot weapon keeps
# its three parallel rays and adds one outer ray 11 degrees beyond each
# extreme ray, for exactly five rays total.
TRIPLE_BUFF_ANGLE_DEG = 11.0

WEAPONS: dict[str, WeaponSpec] = {
    # Imbalance between the four weapons stays deliberate: impulse is the
    # baseline, the triple shot trades cadence for three parallel lanes,
    # lancet trades a little cadence for piercing damage, and plasma trades
    # direct fire for a large area blast.
    "impulse": WeaponSpec(
        id="impulse", name="ИМПУЛЬС", price=0,
        cooldown=0.155, rapid_cd=0.099, speed=717, damage=1,
        role="База",
        feature="Один точный выстрел. Поведение не меняется.",
        unlock_watch=1,
    ),
    "fan": WeaponSpec(
        id="fan", name="ТРОЙНОЙ ВЫСТРЕЛ", price=80,
        cooldown=0.34, rapid_cd=0.22, speed=717, damage=1,
        pellets=3, spread=0.0, parallel_spacing=8.0,
        role="Три параллельных луча",
        feature="Три параллельных луча прямо по курсу. Без веера.",
        unlock_watch=3,
    ),
    "lancet": WeaponSpec(
        id="lancet", name="ЛАНЦЕТ", price=110,
        cooldown=0.19, rapid_cd=0.122, speed=740, damage=2,
        pierce=2, radius=2.4,
        role="Цепочки и плотные ряды",
        feature="Прямой луч, пробивает до 3 целей подряд; каждая цель — один раз.",
        unlock_watch=5,
    ),
    "plasma": WeaponSpec(
        id="plasma", name="ПЛАЗМА", price=150,
        cooldown=0.66, rapid_cd=0.42, speed=360, damage=2,
        splash_radius=64.8, life=1.5,
        role="Взрыв по площади",
        feature="Медленный сгусток: взрыв R64.8 при контакте или через 1.5 с. Рассыпает метеориты.",
        unlock_watch=7,
    ),
}


@dataclass(frozen=True)
class UpgradeSpec:
    id: str
    name: str
    track: str
    max_level: int
    prices: tuple[int, ...]
    effect: str

    def effect_at(self, level: int) -> str:
        """Short human-readable effect for the workshop description."""
        level = max(0, min(self.max_level, int(level)))
        if self.id == "armor":
            return f"+{15 * level} к корпусу"
        if self.id == "engine":
            return f"−{10 * level}% КД рывка"
        if self.id == "shield":
            return f"старт {level}, ёмкость {2 + level}"
        if self.id == "weapon":
            return f"+{5 * level}% темп и скорость"
        if self.id == "oxygen":
            return f"+{15 * level}% кислорода"
        if self.id == "manipulator":
            return f"+{12 * level}% скорость, −{10 * level}% нагрев"
        if self.id == "circuit":
            return "спасает 1 раз за смену" if level else "не установлен"
        return ""


SHIP_UPGRADE_ORDER = ("armor", "engine", "shield", "weapon")
STATION_UPGRADE_ORDER = ("oxygen", "manipulator", "circuit")

UPGRADES: dict[str, dict[str, UpgradeSpec]] = {
    "ship": {
        "armor": UpgradeSpec("armor", "БРОНЯ", "ship", 3, (70, 100, 140),
                             "+15 к максимальному корпусу за уровень."),
        "engine": UpgradeSpec("engine", "ДВИГАТЕЛЬ", "ship", 3, (60, 90, 120),
                              "−10% КД рывка за уровень."),
        "shield": UpgradeSpec("shield", "ЩИТ", "ship", 3, (80, 110, 150),
                              "+1 стартовый заряд и +1 к ёмкости щита за уровень."),
        "weapon": UpgradeSpec("weapon", "ОРУДИЕ", "ship", 3, (80, 110, 150),
                              "+5% скорострельности и скорости снарядов за уровень."),
    },
    "station": {
        "oxygen": UpgradeSpec("oxygen", "КИСЛОРОДНЫЙ РЕЗЕРВ", "station", 2, (60, 90),
                              "+15% к запасу кислорода смены за уровень."),
        "manipulator": UpgradeSpec("manipulator", "РЕМОНТНЫЙ МАНИПУЛЯТОР", "station", 2, (60, 90),
                                   "+12% к скорости сварки/чистки и −10% к нагреву за уровень."),
        "circuit": UpgradeSpec("circuit", "АВАРИЙНЫЙ КОНТУР", "station", 1, (110,),
                               "Один раз за смену спасает от смертельного урона."),
    },
}

UPGRADE_ORDER: dict[str, tuple[str, ...]] = {
    "ship": SHIP_UPGRADE_ORDER,
    "station": STATION_UPGRADE_ORDER,
}

TRACK_FIELD = {"ship": "ship_upgrades", "station": "station_upgrades"}

TOTAL_WEAPON_COST = sum(spec.price for spec in WEAPONS.values())
TOTAL_SHIP_COST = sum(sum(spec.prices) for spec in UPGRADES["ship"].values())
TOTAL_STATION_COST = sum(sum(spec.prices) for spec in UPGRADES["station"].values())
TOTAL_CATALOG_COST = TOTAL_WEAPON_COST + TOTAL_SHIP_COST + TOTAL_STATION_COST


# ---------------------------------------------------------------------------
# Safe accessors and sanitisation
# ---------------------------------------------------------------------------

def _as_int(value, default: int = 0) -> int:
    """int() that rejects bools, strings and non-finite values."""
    if isinstance(value, bool) or isinstance(value, str):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return default
        return int(value)
    return default


def _clamp_level(value, max_level: int) -> int:
    return max(0, min(max_level, _as_int(value, 0)))


def weapon_spec(weapon_id) -> WeaponSpec:
    """Spec for ``weapon_id``; unknown or malformed IDs fall back to impulse."""
    if isinstance(weapon_id, str):
        spec = WEAPONS.get(weapon_id)
        if spec is not None:
            return spec
    return WEAPONS["impulse"]


def weapon_name(weapon_id) -> str:
    return weapon_spec(weapon_id).name


def weapon_ids() -> tuple[str, ...]:
    return WEAPON_ORDER


def unlocked_watch(progress: dict) -> int:
    """Furthest watch reached in the campaign (clamped to 1..WATCH_COUNT)."""
    return max(1, min(S.WATCH_COUNT, _as_int(progress.get("unlocked"), 1)))


def weapon_unlocked(progress: dict, weapon_id) -> bool:
    """Whether a weapon is available for purchase at the current chapter stage."""
    spec = WEAPONS.get(weapon_id) if isinstance(weapon_id, str) else None
    if spec is None:
        return False
    return unlocked_watch(progress) >= int(spec.unlock_watch)


def owned_weapons(progress: dict) -> list[str]:
    """Known, de-duplicated weapon IDs, always including impulse."""
    raw = progress.get("owned_weapons")
    owned: list[str] = []
    if isinstance(raw, (list, tuple)):
        for value in raw:
            if isinstance(value, str) and value in WEAPONS and value not in owned:
                owned.append(value)
    if "impulse" not in owned:
        owned.insert(0, "impulse")
    return owned


def active_weapon(progress: dict) -> str:
    """Selected starter weapon, or impulse when the saved ID is unusable."""
    raw = progress.get("active_weapon")
    if isinstance(raw, str) and raw in WEAPONS and raw in owned_weapons(progress):
        return raw
    return "impulse"


def sparks(progress: dict) -> int:
    return max(0, _as_int(progress.get("sparks"), 0))


def upgrade_level(progress: dict, track: str, upgrade_id: str) -> int:
    field = TRACK_FIELD.get(track)
    spec = UPGRADES.get(track, {}).get(upgrade_id)
    if field is None or spec is None:
        return 0
    raw = progress.get(field)
    if not isinstance(raw, dict):
        return 0
    return _clamp_level(raw.get(upgrade_id), spec.max_level)


def upgrade_cost(track: str, upgrade_id: str, current_level: int) -> int | None:
    """Price of the next level, or ``None`` when maxed/unknown."""
    spec = UPGRADES.get(track, {}).get(upgrade_id)
    if spec is None:
        return None
    level = max(0, min(spec.max_level, _as_int(current_level, 0)))
    if level >= spec.max_level:
        return None
    return spec.prices[level]


def sanitize_profile(progress: dict) -> dict:
    """Clamp the workshop fields of ``progress`` in place and return it."""
    progress["sparks"] = sparks(progress)
    owned = owned_weapons(progress)
    progress["owned_weapons"] = owned
    progress["active_weapon"] = active_weapon({**progress, "owned_weapons": owned})
    for track, ids in UPGRADE_ORDER.items():
        field = TRACK_FIELD[track]
        raw = progress.get(field)
        levels: dict[str, int] = {}
        for upgrade_id in ids:
            spec = UPGRADES[track][upgrade_id]
            value = raw.get(upgrade_id) if isinstance(raw, dict) else 0
            levels[upgrade_id] = _clamp_level(value, spec.max_level)
        progress[field] = levels
    return progress


# ---------------------------------------------------------------------------
# Purchases
# ---------------------------------------------------------------------------

def buy_weapon(progress: dict, weapon_id: str) -> bool:
    """Buy and immediately select a weapon.  No-op with a reason to fail."""
    spec = WEAPONS.get(weapon_id)
    if spec is None or weapon_id in owned_weapons(progress):
        return False
    if not weapon_unlocked(progress, weapon_id):
        return False
    if sparks(progress) < spec.price:
        return False
    progress["sparks"] = sparks(progress) - spec.price
    owned = owned_weapons(progress)
    owned.append(weapon_id)
    progress["owned_weapons"] = owned
    progress["active_weapon"] = weapon_id
    return True


def select_weapon(progress: dict, weapon_id: str) -> bool:
    if weapon_id not in owned_weapons(progress):
        return False
    progress["active_weapon"] = weapon_id
    return True


def buy_upgrade(progress: dict, track: str, upgrade_id: str) -> bool:
    spec = UPGRADES.get(track, {}).get(upgrade_id)
    if spec is None:
        return False
    level = upgrade_level(progress, track, upgrade_id)
    cost = upgrade_cost(track, upgrade_id, level)
    if cost is None or sparks(progress) < cost:
        return False
    progress["sparks"] = sparks(progress) - cost
    field = TRACK_FIELD[track]
    levels = dict(progress.get(field) or {}) if isinstance(progress.get(field), dict) else {}
    levels[upgrade_id] = level + 1
    progress[field] = levels
    return True


# ---------------------------------------------------------------------------
# Derived stats
# ---------------------------------------------------------------------------

def ship_stats(progress: dict) -> dict:
    armor = upgrade_level(progress, "ship", "armor")
    engine = upgrade_level(progress, "ship", "engine")
    shield = upgrade_level(progress, "ship", "shield")
    weapon = upgrade_level(progress, "ship", "weapon")
    return {
        "armor_bonus": 15 * armor,
        "dash_cd_mult": 1.0 - 0.10 * engine,
        "start_shield": shield,
        "shield_cap": 2 + shield,
        "fire_rate_mult": 1.0 + 0.05 * weapon,
        "bullet_speed_mult": 1.0 + 0.05 * weapon,
    }


def station_stats(progress: dict) -> dict:
    oxygen = upgrade_level(progress, "station", "oxygen")
    manipulator = upgrade_level(progress, "station", "manipulator")
    circuit = upgrade_level(progress, "station", "circuit")
    return {
        "oxygen_mult": 1.0 + 0.15 * oxygen,
        "repair_speed_mult": 1.0 + 0.12 * manipulator,
        "heat_rate_mult": 1.0 - 0.10 * manipulator,
        "circuit": circuit >= 1,
    }


# ---------------------------------------------------------------------------
# Profile helpers
# ---------------------------------------------------------------------------

def has_workshop_progress(progress: dict) -> bool:
    if sparks(progress) > 0:
        return True
    if set(owned_weapons(progress)) != {"impulse"}:
        return True
    return any(
        upgrade_level(progress, track, upgrade_id) > 0
        for track, ids in UPGRADE_ORDER.items()
        for upgrade_id in ids
    )


def reset_workshop(progress: dict) -> dict:
    """Wipe sparks, purchases and levels, keeping campaign fields untouched."""
    progress["sparks"] = 0
    progress["owned_weapons"] = ["impulse"]
    progress["active_weapon"] = "impulse"
    for track, ids in UPGRADE_ORDER.items():
        progress[TRACK_FIELD[track]] = {upgrade_id: 0 for upgrade_id in ids}
    return progress

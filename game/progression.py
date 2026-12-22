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
    # Chapter 2 plasma beam.  A beam weapon does not spawn projectiles; the
    # battle scene drives it with the held fire button using these values.
    beam: bool = False
    beam_dps: float = 0.0
    beam_duration: float = 0.0
    beam_recharge: float = 0.0
    beam_range: float = 0.0
    beam_width: float = 0.0
    beam_armor_mult: float = 1.0


# Hotkey order 1-5 is fixed by the spec (1-4 first chapter, 5 added in ch. 2).
WEAPON_ORDER = ("impulse", "fan", "lancet", "plasma", "beam")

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
    "beam": WeaponSpec(
        id="beam", name="ПЛАЗМЕННЫЙ ЛУЧ", price=180,
        cooldown=0.0, rapid_cd=0.0, speed=0.0, damage=0,
        role="Луч сквозь цели",
        feature="Удержание: широкий плазменный луч бьёт всех на пути и особенно силён против брони. Перегревается и уходит на перезарядку.",
        unlock_watch=13,
        beam=True, beam_dps=22.0, beam_duration=3.2, beam_recharge=2.4,
        beam_range=760.0, beam_width=15.0, beam_armor_mult=1.75,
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


# ---------------------------------------------------------------------------
# Alien modifications (chapter 2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AlienModSpec:
    id: str
    name: str
    slot: str                 # "weapon" | "hull"
    positive: str
    negative: str
    effects: dict
    drop_watch: int = 0       # global watch that guarantees the drop


ALIEN_MOD_ORDER = (
    "gravity_plasma",
    "amplified_impulse",
    "warped_shot",
    "biomech_engine",
    "rebuilt_hull",
)

ALIEN_SLOTS = ("weapon", "hull")

ALIEN_MODS: dict[str, AlienModSpec] = {
    "gravity_plasma": AlienModSpec(
        id="gravity_plasma", name="ГРАВИТАЦИОННАЯ ПЛАЗМА", slot="weapon",
        positive="Взрыв плазмы стягивает врагов к центру.",
        negative="Радиус взрыва меньше на 15%.",
        effects={"gravity_pull": True, "splash_mult": 0.85},
        drop_watch=15,
    ),
    "amplified_impulse": AlienModSpec(
        id="amplified_impulse", name="УСИЛЕННЫЙ ИМПУЛЬС", slot="weapon",
        positive="Импульс наносит +1 урон.",
        negative="Перезарядка рывка +15%.",
        effects={"impulse_bonus": 1, "dash_cd_mult": 1.15},
        drop_watch=17,
    ),
    "warped_shot": AlienModSpec(
        id="warped_shot", name="ИСКАЖЁННЫЙ СНАРЯД", slot="weapon",
        positive="Снаряды летят по дуге и задевают новые цели.",
        negative="Темп стрельбы ниже на 10%.",
        effects={"warped_shot": True, "fire_rate_mult": 0.90},
        drop_watch=18,
    ),
    "biomech_engine": AlienModSpec(
        id="biomech_engine", name="БИОМЕХАНИЧЕСКИЙ ДВИГАТЕЛЬ", slot="hull",
        positive="Скорость корабля +20%.",
        negative="Броня корпуса -15.",
        effects={"speed_mult": 1.20, "armor_bonus": -15},
        drop_watch=16,
    ),
    "rebuilt_hull": AlienModSpec(
        id="rebuilt_hull", name="ПЕРЕСТРОЕННЫЙ КОРПУС", slot="hull",
        positive="Корпус +20, ёмкость щита +1.",
        negative="Перезарядка рывка +15%.",
        effects={"armor_bonus": 20, "shield_cap": 1, "dash_cd_mult": 1.15},
        drop_watch=20,
    ),
}

ALIEN_MODS_BY_WATCH: dict[int, str] = {}
for _mod in ALIEN_MODS.values():
    if _mod.drop_watch and _mod.drop_watch not in ALIEN_MODS_BY_WATCH:
        ALIEN_MODS_BY_WATCH[_mod.drop_watch] = _mod.id

# Gravity plasma tuning lives here so both battle scenes share it.
GRAVITY_PLASMA = {
    "radius": 96.0,
    "strength": 240.0,
    "duration": 1.25,
    "splash_mult": 0.85,
    "max_pulls": 8,
}

TOTAL_WEAPON_COST = sum(spec.price for spec in WEAPONS.values())
TOTAL_SHIP_COST = sum(sum(spec.prices) for spec in UPGRADES["ship"].values())
TOTAL_STATION_COST = sum(sum(spec.prices) for spec in UPGRADES["station"].values())
TOTAL_CATALOG_COST = TOTAL_WEAPON_COST + TOTAL_SHIP_COST + TOTAL_STATION_COST
TOTAL_ALIEN_MODS = len(ALIEN_MODS)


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
    """Furthest watch reached in the whole campaign (clamped to 1..total)."""
    from . import campaign
    return max(1, min(campaign.total_watches(), _as_int(progress.get("unlocked"), 1)))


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
    # Alien technology fields are optional: old saves simply have none.
    raw_owned = progress.get("alien_mods_owned")
    owned_mods: list[str] = []
    if isinstance(raw_owned, (list, tuple)):
        for value in raw_owned:
            if (isinstance(value, str) and value in ALIEN_MODS
                    and value not in owned_mods):
                owned_mods.append(value)
    progress["alien_mods_owned"] = owned_mods
    raw_slots = progress.get("alien_mods")
    if not isinstance(raw_slots, dict):
        raw_slots = {}
    slots: dict[str, str | None] = {}
    for slot in ALIEN_SLOTS:
        value = raw_slots.get(slot)
        if (isinstance(value, str) and value in ALIEN_MODS
                and ALIEN_MODS[value].slot == slot
                and value in owned_mods):
            slots[slot] = value
        else:
            slots[slot] = None
    progress["alien_mods"] = slots
    return progress


# ---------------------------------------------------------------------------
# Alien modifications API
# ---------------------------------------------------------------------------

def alien_mods_owned(progress: dict) -> list[str]:
    raw = progress.get("alien_mods_owned")
    owned: list[str] = []
    if isinstance(raw, (list, tuple)):
        for value in raw:
            if isinstance(value, str) and value in ALIEN_MODS and value not in owned:
                owned.append(value)
    return owned


def alien_slot(progress: dict, slot: str) -> str | None:
    """Installed modification id in ``slot`` ("weapon" / "hull") or None."""
    if slot not in ALIEN_SLOTS:
        return None
    raw = progress.get("alien_mods")
    if not isinstance(raw, dict):
        return None
    value = raw.get(slot)
    if (isinstance(value, str) and value in ALIEN_MODS
            and ALIEN_MODS[value].slot == slot
            and value in alien_mods_owned(progress)):
        return value
    return None


def grant_alien_mod(progress: dict, mod_id: str) -> bool:
    """Add a dropped modification to the inventory, once.  Auto-equips if empty."""
    spec = ALIEN_MODS.get(mod_id) if isinstance(mod_id, str) else None
    if spec is None:
        return False
    owned = alien_mods_owned(progress)
    if mod_id in owned:
        return False
    owned.append(mod_id)
    progress["alien_mods_owned"] = owned
    slots = progress.get("alien_mods")
    if not isinstance(slots, dict):
        slots = {slot: None for slot in ALIEN_SLOTS}
    if not slots.get(spec.slot):
        slots[spec.slot] = mod_id
    progress["alien_mods"] = {slot: slots.get(slot) for slot in ALIEN_SLOTS}
    return True


def install_alien_mod(progress: dict, mod_id: str) -> bool:
    spec = ALIEN_MODS.get(mod_id) if isinstance(mod_id, str) else None
    if spec is None or mod_id not in alien_mods_owned(progress):
        return False
    slots = progress.get("alien_mods")
    if not isinstance(slots, dict):
        slots = {slot: None for slot in ALIEN_SLOTS}
    slots[spec.slot] = mod_id
    progress["alien_mods"] = {slot: slots.get(slot) for slot in ALIEN_SLOTS}
    return True


def uninstall_alien_mod(progress: dict, slot: str) -> bool:
    if slot not in ALIEN_SLOTS:
        return False
    slots = progress.get("alien_mods")
    if not isinstance(slots, dict) or not slots.get(slot):
        return False
    slots[slot] = None
    progress["alien_mods"] = {slot: slots.get(slot) for slot in ALIEN_SLOTS}
    return True


def alien_stats(progress: dict) -> dict:
    """Combined effects of installed alien modifications (never mutates)."""
    out = {
        "speed_mult": 1.0,
        "armor_bonus": 0,
        "shield_cap": 0,
        "dash_cd_mult": 1.0,
        "fire_rate_mult": 1.0,
        "impulse_bonus": 0,
        "warped_shot": False,
        "gravity_pull": False,
        "splash_mult": 1.0,
    }
    for slot in ALIEN_SLOTS:
        mod_id = alien_slot(progress, slot)
        if mod_id is None:
            continue
        effects = ALIEN_MODS[mod_id].effects
        if "speed_mult" in effects:
            out["speed_mult"] *= float(effects["speed_mult"])
        if "armor_bonus" in effects:
            out["armor_bonus"] += int(effects["armor_bonus"])
        if "shield_cap" in effects:
            out["shield_cap"] += int(effects["shield_cap"])
        if "dash_cd_mult" in effects:
            out["dash_cd_mult"] *= float(effects["dash_cd_mult"])
        if "fire_rate_mult" in effects:
            out["fire_rate_mult"] *= float(effects["fire_rate_mult"])
        if "impulse_bonus" in effects:
            out["impulse_bonus"] += int(effects["impulse_bonus"])
        if effects.get("warped_shot"):
            out["warped_shot"] = True
        if effects.get("gravity_pull"):
            out["gravity_pull"] = True
        if "splash_mult" in effects:
            out["splash_mult"] *= float(effects["splash_mult"])
    return out


def gravity_plasma_enabled(progress: dict) -> bool:
    return bool(alien_stats(progress)["gravity_pull"])


def player_mod_kwargs(progress: dict) -> dict:
    """Keyword arguments for Player(...) derived from alien modifications."""
    alien = alien_stats(progress)
    return {
        "speed_mult": alien["speed_mult"],
        "impulse_bonus": alien["impulse_bonus"],
        "warped_shot": alien["warped_shot"],
        "gravity_plasma": alien["gravity_pull"],
        "plasma_splash_mult": alien["splash_mult"],
    }


def reset_alien_mods(progress: dict) -> dict:
    progress["alien_mods_owned"] = []
    progress["alien_mods"] = {slot: None for slot in ALIEN_SLOTS}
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
    alien = alien_stats(progress)
    return {
        "armor_bonus": 15 * armor + alien["armor_bonus"],
        "dash_cd_mult": (1.0 - 0.10 * engine) * alien["dash_cd_mult"],
        "start_shield": shield,
        "shield_cap": 2 + shield + alien["shield_cap"],
        "fire_rate_mult": (1.0 + 0.05 * weapon) * alien["fire_rate_mult"],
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
    if alien_mods_owned(progress):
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
    reset_alien_mods(progress)
    return progress

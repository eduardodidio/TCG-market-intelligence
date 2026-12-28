"""Permanent type classification from type_line and oracle_text.

Pure functions — no imports from game_state or duel_engine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class PermanentType(str, Enum):
    """Top-level permanent card types."""

    CREATURE = "creature"
    LAND = "land"
    ENCHANTMENT = "enchantment"
    ARTIFACT = "artifact"
    PLANESWALKER = "planeswalker"


class PermanentSubtype(str, Enum):
    """Relevant subtypes for gameplay mechanics."""

    AURA = "aura"
    EQUIPMENT = "equipment"
    VEHICLE = "vehicle"
    SAGA = "saga"
    GLOBAL_ENCHANTMENT = "global_enchantment"
    ARTIFACT_CREATURE = "artifact_creature"


@dataclass
class PermanentInfo:
    """Classification of a permanent from its type_line."""

    types: set[PermanentType] = field(default_factory=set)
    subtypes: set[PermanentSubtype] = field(default_factory=set)
    is_aura: bool = False
    is_equipment: bool = False
    is_artifact_creature: bool = False
    enchant_target_type: str | None = None
    equip_cost: str | None = None

    @property
    def is_permanent(self) -> bool:
        """Instants and sorceries are not permanents."""
        return bool(self.types)

    @property
    def enters_battlefield(self) -> bool:
        """All permanents enter the battlefield when cast."""
        return self.is_permanent


# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

_ENCHANT_RE = re.compile(
    r"[Ee]nchant\s+" r"(creature|land|permanent|player|artifact|enchantment)",
    re.IGNORECASE,
)

_EQUIP_RE = re.compile(
    r"[Ee]quip\s+(\{[^}]+\}(?:\{[^}]+\})*)",
)

_EQUIP_BONUS_RE = re.compile(
    r"[Ee]quipped creature gets?\s+\+(\d+)/\+(\d+)",
)

_EQUIP_KEYWORD_RE = re.compile(
    r"[Ee]quipped creature (?:gets? \+\d+/\+\d+ and )?has\s+(\w+)",
)

_PUMP_ALL_RE = re.compile(
    r"[Cc]reatures you control get \+(\d+)/\+(\d+)",
)

_NO_LIFEGAIN_RE = re.compile(
    r"[Yy]our opponents can't gain life",
)


# ---------------------------------------------------------------------------
# Helper extraction functions
# ---------------------------------------------------------------------------


def get_enchant_target(oracle_text: str | None) -> str | None:
    """Extract the enchant target from oracle text.

    >>> get_enchant_target("Enchant creature")
    'creature'
    >>> get_enchant_target("Enchant land")
    'land'
    >>> get_enchant_target(None) is None
    True
    """
    if not oracle_text:
        return None
    match = _ENCHANT_RE.search(oracle_text)
    return match.group(1).lower() if match else None


def get_equip_cost(oracle_text: str | None) -> str | None:
    """Extract equip cost from oracle text.

    >>> get_equip_cost("Equip {2}")
    '{2}'
    >>> get_equip_cost("Equip {1}{W}")
    '{1}{W}'
    >>> get_equip_cost(None) is None
    True
    """
    if not oracle_text:
        return None
    match = _EQUIP_RE.search(oracle_text)
    return match.group(1) if match else None


# ---------------------------------------------------------------------------
# Main classifier
# ---------------------------------------------------------------------------

_TYPE_MAP = {
    "creature": PermanentType.CREATURE,
    "land": PermanentType.LAND,
    "enchantment": PermanentType.ENCHANTMENT,
    "artifact": PermanentType.ARTIFACT,
    "planeswalker": PermanentType.PLANESWALKER,
}


def classify_permanent(
    type_line: str | None,
    oracle_text: str | None = None,
) -> PermanentInfo:
    """Parse type_line to determine permanent types and subtypes.

    Examples::

        'Creature - Elf Warrior'       -> types={CREATURE}
        'Enchantment - Aura'           -> types={ENCHANTMENT}, is_aura=True
        'Artifact - Equipment'         -> types={ARTIFACT}, is_equipment=True
        'Artifact Creature - Golem'    -> types={ARTIFACT, CREATURE}
        'Enchantment' (no Aura)        -> subtypes={GLOBAL_ENCHANTMENT}
        'Instant' / 'Sorcery'          -> types={} (not a permanent)
    """
    info = PermanentInfo()
    if not type_line:
        return info

    tl_lower = type_line.lower()

    # Split on " - " or " — " to separate types from subtypes
    parts = re.split(r"\s+[-\u2014]+\s+", type_line, maxsplit=1)
    type_part = parts[0].lower()
    subtype_part = parts[1].lower() if len(parts) > 1 else ""

    # Non-permanents
    if "instant" in type_part or "sorcery" in type_part:
        return info

    # Identify permanent types
    for keyword, ptype in _TYPE_MAP.items():
        if keyword in type_part:
            info.types.add(ptype)

    # --- Subtypes ---

    if "aura" in subtype_part or "aura" in tl_lower:
        info.subtypes.add(PermanentSubtype.AURA)
        info.is_aura = True
        info.enchant_target_type = get_enchant_target(oracle_text)

    if "equipment" in subtype_part or "equipment" in tl_lower:
        info.subtypes.add(PermanentSubtype.EQUIPMENT)
        info.is_equipment = True
        info.equip_cost = get_equip_cost(oracle_text)

    if "vehicle" in subtype_part:
        info.subtypes.add(PermanentSubtype.VEHICLE)

    if "saga" in subtype_part:
        info.subtypes.add(PermanentSubtype.SAGA)

    # Artifact Creature compound type
    if PermanentType.ARTIFACT in info.types and PermanentType.CREATURE in info.types:
        info.subtypes.add(PermanentSubtype.ARTIFACT_CREATURE)
        info.is_artifact_creature = True

    # Global enchantment: enchantment without Aura or Saga subtype
    if (
        PermanentType.ENCHANTMENT in info.types
        and PermanentSubtype.AURA not in info.subtypes
        and PermanentSubtype.SAGA not in info.subtypes
    ):
        info.subtypes.add(PermanentSubtype.GLOBAL_ENCHANTMENT)

    return info


# ---------------------------------------------------------------------------
# Attachment legality
# ---------------------------------------------------------------------------


def can_attach_to(
    source_info: PermanentInfo,
    target_type_line: str | None,
) -> bool:
    """Check if an aura/equipment can legally attach to a target.

    Equipment can attach to any creature.
    Aura checks its ``enchant_target_type`` against the target type_line.
    """
    if not target_type_line:
        return False

    target_lower = target_type_line.lower()

    if source_info.is_equipment:
        return "creature" in target_lower

    if source_info.is_aura:
        target_type = source_info.enchant_target_type
        if not target_type:
            return False
        if target_type == "permanent":
            return True
        return target_type in target_lower

    return False


# ---------------------------------------------------------------------------
# Continuous effects (global enchantments / static abilities)
# ---------------------------------------------------------------------------


def get_continuous_effect(oracle_text: str | None) -> dict | None:
    """Parse simple continuous effects from global enchantments.

    >>> get_continuous_effect("Creatures you control get +1/+1")
    {'type': 'pump_all', 'power': 1, 'toughness': 1}
    >>> get_continuous_effect("Your opponents can't gain life")
    {'type': 'prevention', 'effect': 'no_lifegain'}
    >>> get_continuous_effect(None) is None
    True
    """
    if not oracle_text:
        return None

    pump_match = _PUMP_ALL_RE.search(oracle_text)
    if pump_match:
        return {
            "type": "pump_all",
            "power": int(pump_match.group(1)),
            "toughness": int(pump_match.group(2)),
        }

    if _NO_LIFEGAIN_RE.search(oracle_text):
        return {"type": "prevention", "effect": "no_lifegain"}

    return None


# ---------------------------------------------------------------------------
# Equipment bonuses
# ---------------------------------------------------------------------------


def get_equipment_bonus(oracle_text: str | None) -> dict | None:
    """Parse equipment stat bonuses from oracle text.

    >>> get_equipment_bonus("Equipped creature gets +2/+1")
    {'power': 2, 'toughness': 1, 'keywords': []}
    >>> get_equipment_bonus(None) is None
    True
    """
    if not oracle_text:
        return None

    bonus_match = _EQUIP_BONUS_RE.search(oracle_text)
    if not bonus_match:
        return None

    result: dict = {
        "power": int(bonus_match.group(1)),
        "toughness": int(bonus_match.group(2)),
        "keywords": [],
    }

    kw_match = _EQUIP_KEYWORD_RE.search(oracle_text)
    if kw_match:
        result["keywords"].append(kw_match.group(1).lower())

    return result

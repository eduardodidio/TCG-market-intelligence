"""Static ability parser for MTG oracle text.

Extracts lord effects, anthems, and keyword grants from oracle text.
Provides a board-level buff calculator that returns a buff map without
mutating any CardInstance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class StaticAbilityType(str, Enum):
    ANTHEM = "anthem"
    LORD = "lord"
    SELF_PUMP = "self_pump"
    KEYWORD_GRANT = "keyword_grant"


@dataclass
class StaticAbilityDef:
    ability_type: StaticAbilityType
    power_mod: int = 0
    toughness_mod: int = 0
    creature_type_filter: str | None = None
    granted_keyword: str | None = None
    affects_self: bool = False


# ---------------------------------------------------------------------------
# Known keywords for grant detection
# ---------------------------------------------------------------------------

_KNOWN_KEYWORDS = {
    "flying",
    "trample",
    "deathtouch",
    "lifelink",
    "vigilance",
    "first strike",
    "double strike",
    "menace",
    "haste",
    "reach",
    "hexproof",
    "indestructible",
}

# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

# "Other [Type] creatures you control get +X/+Y"
_OTHER_LORD_RE = re.compile(
    r"[Oo]ther\s+(\w+)\s+creatures?\s+you\s+control\s+get\s+" r"\+(\d+)/\+(\d+)",
)

# "Other creatures you control get +X/+Y"
_OTHER_ANTHEM_RE = re.compile(
    r"[Oo]ther\s+creatures?\s+you\s+control\s+get\s+" r"\+(\d+)/\+(\d+)",
)

# "Creatures you control get +X/+Y" (includes self)
_SELF_ANTHEM_RE = re.compile(
    r"[Cc]reatures?\s+you\s+control\s+get\s+" r"\+(\d+)/\+(\d+)",
)

# "Other [Type] creatures you control have <keyword>"
_OTHER_KW_LORD_RE = re.compile(
    r"[Oo]ther\s+(\w+)\s+creatures?\s+you\s+control\s+have\s+" r"([\w\s]+?)(?:\.|,|$)",
)

# "Other creatures you control have <keyword>"
_OTHER_KW_ANTHEM_RE = re.compile(
    r"[Oo]ther\s+creatures?\s+you\s+control\s+have\s+" r"([\w\s]+?)(?:\.|,|$)",
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_static_abilities(oracle_text: str | None) -> list[StaticAbilityDef]:
    """Extract static abilities from oracle text."""
    if not oracle_text:
        return []

    results: list[StaticAbilityDef] = []

    # 1. "Other <Type> creatures you control get +X/+Y"
    for m in _OTHER_LORD_RE.finditer(oracle_text):
        creature_type = m.group(1)
        # Skip if the "type" is actually "creatures" (covered by anthem)
        if creature_type.lower() in ("creature", "creatures"):
            continue
        # Normalize: "Zombies" -> "Zombie"
        if creature_type.endswith("s") and creature_type.lower() != "eldrazi":
            creature_type = creature_type[:-1]
        results.append(
            StaticAbilityDef(
                ability_type=StaticAbilityType.LORD,
                power_mod=int(m.group(2)),
                toughness_mod=int(m.group(3)),
                creature_type_filter=creature_type,
                affects_self=False,
            )
        )

    # 2. "Other creatures you control get +X/+Y" (anthem, excludes self)
    for m in _OTHER_ANTHEM_RE.finditer(oracle_text):
        # Skip if already captured by lord pattern
        if _OTHER_LORD_RE.search(oracle_text[: m.end()]):
            full_match = oracle_text[max(0, m.start() - 30) : m.end()]
            if _OTHER_LORD_RE.search(full_match):
                continue
        results.append(
            StaticAbilityDef(
                ability_type=StaticAbilityType.ANTHEM,
                power_mod=int(m.group(1)),
                toughness_mod=int(m.group(2)),
                affects_self=False,
            )
        )

    # 3. "Creatures you control get +X/+Y" (includes self, no "Other")
    if not results:  # only if no "Other" pattern matched
        for m in _SELF_ANTHEM_RE.finditer(oracle_text):
            results.append(
                StaticAbilityDef(
                    ability_type=StaticAbilityType.ANTHEM,
                    power_mod=int(m.group(1)),
                    toughness_mod=int(m.group(2)),
                    affects_self=True,
                )
            )

    # 4. Keyword grants: "Other [Type] creatures you control have <keyword>"
    for m in _OTHER_KW_LORD_RE.finditer(oracle_text):
        creature_type = m.group(1)
        if creature_type.lower() in ("creature", "creatures"):
            continue
        if creature_type.endswith("s") and creature_type.lower() != "eldrazi":
            creature_type = creature_type[:-1]
        kw_text = m.group(2).strip().lower()
        for kw in _extract_keywords(kw_text):
            results.append(
                StaticAbilityDef(
                    ability_type=StaticAbilityType.KEYWORD_GRANT,
                    creature_type_filter=creature_type,
                    granted_keyword=kw,
                    affects_self=False,
                )
            )

    # 5. "Other creatures you control have <keyword>"
    for m in _OTHER_KW_ANTHEM_RE.finditer(oracle_text):
        # Skip if already matched by lord keyword pattern
        full_match = oracle_text[max(0, m.start() - 30) : m.end()]
        if _OTHER_KW_LORD_RE.search(full_match):
            continue
        kw_text = m.group(1).strip().lower()
        for kw in _extract_keywords(kw_text):
            results.append(
                StaticAbilityDef(
                    ability_type=StaticAbilityType.KEYWORD_GRANT,
                    granted_keyword=kw,
                    affects_self=False,
                )
            )

    return results


def _extract_keywords(text: str) -> list[str]:
    """Extract known keywords from a text fragment like 'flying and trample'."""
    found: list[str] = []
    # Normalize "first strike" / "double strike" before splitting
    normalized = text.replace("first strike", "first_strike").replace(
        "double strike", "double_strike"
    )
    for kw in _KNOWN_KEYWORDS:
        kw_norm = kw.replace(" ", "_")
        if kw_norm in normalized or kw in text:
            found.append(kw_norm if "_" in kw_norm else kw)
    return found


_CREATURE_RE = re.compile(r"\bCreature\b", re.IGNORECASE)


def calculate_static_buffs(
    battlefield: list,  # list[CardInstance]
    player_idx: int,
) -> dict[str, tuple[int, int, set[str]]]:
    """Calculate total static buffs for each creature on the battlefield.

    Returns: {instance_id: (power_bonus, toughness_bonus, granted_keywords)}

    Recalculated on demand — does NOT mutate any CardInstance.
    """
    buffs: dict[str, tuple[int, int, set[str]]] = {}

    # Collect all creatures
    creatures = [c for c in battlefield if c.type_line and _CREATURE_RE.search(c.type_line)]

    # Initialize buff accumulators
    for c in creatures:
        buffs[c.instance_id] = (0, 0, set())

    # Apply static abilities from each creature
    for source in creatures:
        statics: list = getattr(source, "static_abilities", [])
        if not statics:
            continue

        for sa in statics:
            for target in creatures:
                # "Other" means skip self
                if not sa.affects_self and target.instance_id == source.instance_id:
                    continue

                # Type filter
                if sa.creature_type_filter:
                    target_type = target.type_line or ""
                    if sa.creature_type_filter.lower() not in target_type.lower():
                        continue

                current = buffs.get(target.instance_id, (0, 0, set()))
                p_bonus, t_bonus, kw_set = current

                is_buff = sa.ability_type in (
                    StaticAbilityType.ANTHEM,
                    StaticAbilityType.LORD,
                    StaticAbilityType.SELF_PUMP,
                )
                if is_buff:
                    p_bonus += sa.power_mod
                    t_bonus += sa.toughness_mod

                if sa.ability_type == StaticAbilityType.KEYWORD_GRANT and sa.granted_keyword:
                    kw_set = kw_set | {sa.granted_keyword}

                buffs[target.instance_id] = (p_bonus, t_bonus, kw_set)

    return buffs

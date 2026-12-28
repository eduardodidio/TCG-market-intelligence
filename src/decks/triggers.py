"""Triggered ability parser for MTG oracle text.

Extracts triggered abilities (ETB, dies, attacks, deals damage, upkeep)
from card oracle text using regex heuristics. Returns pure data — no
game state mutation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class TriggerEvent(str, Enum):
    ETB = "etb"
    DIES = "dies"
    ATTACKS = "attacks"
    DEALS_DAMAGE = "deals_damage"
    UPKEEP = "upkeep"


MAX_TRIGGER_DEPTH: int = 100

# ---------------------------------------------------------------------------
# Event name aliases — maps caller strings to canonical enum values
# ---------------------------------------------------------------------------

_EVENT_ALIASES: dict[str, str] = {
    # ETB
    "enters_the_battlefield": "etb",
    "enter_the_battlefield": "etb",
    "enter": "etb",
    "etb": "etb",
    # Dies
    "dies": "dies",
    "death": "dies",
    "destroyed": "dies",
    # Attacks
    "attacks": "attacks",
    "attack": "attacks",
    "attacking": "attacks",
    # Deals damage
    "deals_damage": "deals_damage",
    "damage": "deals_damage",
    # Upkeep
    "upkeep": "upkeep",
    "begin_upkeep": "upkeep",
}


def normalize_event(event_name: str) -> TriggerEvent | None:
    """Convert an event name string to TriggerEvent, with alias support.

    Returns ``None`` for unrecognised strings instead of raising.
    """
    canonical = _EVENT_ALIASES.get(event_name.lower())
    if canonical is None:
        return None
    try:
        return TriggerEvent(canonical)
    except ValueError:
        return None


class TriggerEffect(str, Enum):
    DRAW = "draw"
    DEAL_DAMAGE = "deal_damage"
    CREATE_TOKEN = "create_token"
    GAIN_LIFE = "gain_life"
    DESTROY = "destroy"
    PUMP = "pump"
    MILL = "mill"
    WIN_GAME = "win_game"
    LOSE_GAME = "lose_game"


@dataclass
class TriggerDef:
    event: TriggerEvent
    effect: TriggerEffect
    value: int = 1
    secondary_value: int = 0  # toughness for tokens
    self_only: bool = True


# ---------------------------------------------------------------------------
# Word-to-number mapping
# ---------------------------------------------------------------------------

_WORD_NUMBERS: dict[str, int] = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
}


def _word_to_int(w: str) -> int:
    return _WORD_NUMBERS.get(w.lower(), 1)


# ---------------------------------------------------------------------------
# Event patterns
# ---------------------------------------------------------------------------

# ~ or card name placeholder: match ~ or any sequence of words
# before the key verb.  E.g. "When Mulldrifter enters …" or
# "When ~ enters …" or "When this creature enters …"
_NAME_OR_TILDE = r"(?:~|[A-Z][A-Za-z,' ]*?)"

_EVENT_PATTERNS: list[tuple[TriggerEvent, re.Pattern[str]]] = [
    (
        TriggerEvent.ETB,
        re.compile(
            rf"[Ww]hen\s+{_NAME_OR_TILDE}\s+" r"(?:this creature\s+)?enters\s+the\s+battlefield",
        ),
    ),
    (
        TriggerEvent.DIES,
        re.compile(
            rf"[Ww]hen\s+{_NAME_OR_TILDE}\s+" r"(?:this creature\s+)?dies",
        ),
    ),
    (
        TriggerEvent.ATTACKS,
        re.compile(
            rf"[Ww]henever\s+{_NAME_OR_TILDE}\s+" r"(?:this creature\s+)?attacks",
        ),
    ),
    (
        TriggerEvent.DEALS_DAMAGE,
        re.compile(
            rf"[Ww]henever\s+{_NAME_OR_TILDE}\s+" r"deals\s+(?:combat\s+)?damage",
        ),
    ),
    (
        TriggerEvent.UPKEEP,
        re.compile(
            r"[Aa]t\s+the\s+beginning\s+of\s+your\s+upkeep",
        ),
    ),
]

# ---------------------------------------------------------------------------
# Effect patterns
# ---------------------------------------------------------------------------

_DRAW_RE = re.compile(r"draw\s+(\w+)\s+cards?")
_DEAL_DAMAGE_RE = re.compile(r"deals?\s+(\d+)\s+damage")
_CREATE_TOKEN_RE = re.compile(r"create\s+.*?(\d+)/(\d+)")
_GAIN_LIFE_RE = re.compile(r"gain\s+(\d+)\s+life")
_LOSE_LIFE_RE = re.compile(r"(?:each opponent\s+)?loses?\s+(\d+)\s+life")
_DESTROY_RE = re.compile(r"destroy\s+target\s+creature")
_PUMP_RE = re.compile(r"gets?\s+\+(\d+)/\+(\d+)\s+until\s+end\s+of\s+turn")
_MILL_RE = re.compile(r"mill\s+(\d+)")
_WIN_GAME_RE = re.compile(r"you\s+win\s+the\s+game")
_LOSE_GAME_RE = re.compile(r"(?:that|target)\s+player\s+loses\s+the\s+game")
_LIFE_THRESHOLD_RE = re.compile(r"if\s+you\s+have\s+(\d+)\s+or\s+more\s+life")


def _parse_effect(clause: str) -> TriggerDef | None:
    """Parse the effect clause after the trigger event text."""
    clause_lower = clause.lower()

    m = _DRAW_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,  # placeholder, caller overwrites
            effect=TriggerEffect.DRAW,
            value=_word_to_int(m.group(1)),
        )

    m = _DEAL_DAMAGE_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DEAL_DAMAGE,
            value=int(m.group(1)),
            self_only=False,
        )

    m = _CREATE_TOKEN_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.CREATE_TOKEN,
            value=int(m.group(1)),
            secondary_value=int(m.group(2)),
        )

    m = _GAIN_LIFE_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.GAIN_LIFE,
            value=int(m.group(1)),
        )

    m = _LOSE_LIFE_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DEAL_DAMAGE,
            value=int(m.group(1)),
            self_only=False,
        )

    m = _DESTROY_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.DESTROY,
            self_only=False,
        )

    m = _PUMP_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.PUMP,
            value=int(m.group(1)),
            secondary_value=int(m.group(2)),
        )

    m = _MILL_RE.search(clause_lower)
    if m:
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.MILL,
            value=int(m.group(1)),
            self_only=False,
        )

    # Win/Lose the game effects
    if _WIN_GAME_RE.search(clause_lower):
        # Check for life threshold condition (e.g. "if you have 40 or more life")
        life_match = _LIFE_THRESHOLD_RE.search(clause_lower)
        threshold = int(life_match.group(1)) if life_match else 0
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.WIN_GAME,
            value=threshold,
        )

    if _LOSE_GAME_RE.search(clause_lower):
        return TriggerDef(
            event=TriggerEvent.ETB,
            effect=TriggerEffect.LOSE_GAME,
            value=0,
            self_only=False,
        )

    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_triggers(oracle_text: str | None) -> list[TriggerDef]:
    """Extract triggered abilities from oracle text.

    Heuristic parser — handles common MTG trigger patterns.
    Returns a list of TriggerDef with event + effect.
    """
    if not oracle_text:
        return []

    results: list[TriggerDef] = []

    # Split on sentence boundaries to handle multiple triggers
    sentences = re.split(r"(?<=[.!])\s+|\n", oracle_text)

    for sentence in sentences:
        for event, pattern in _EVENT_PATTERNS:
            m = pattern.search(sentence)
            if m:
                # Everything after the trigger condition is the effect clause
                effect_clause = sentence[m.end() :]
                trigger = _parse_effect(effect_clause)
                if trigger is not None:
                    trigger.event = event
                    results.append(trigger)
                break  # one event per sentence

    return results


def resolve_triggers(
    event: TriggerEvent,
    source_card: object,  # CardInstance (avoid circular import)
    game_state: object,  # GameState
    source_player_idx: int,
) -> list[dict]:
    """Resolve all triggers matching the event on source_card.

    Returns a list of effect descriptors that the caller applies:
      [{"effect": "draw", "value": 1}, ...]

    Does NOT mutate game state — the duel_engine applies effects.
    """
    triggers: list = getattr(source_card, "triggers", [])
    if not triggers:
        return []

    effects: list[dict] = []
    for t in triggers:
        if t.event != event:
            continue
        effects.append(
            {
                "effect": t.effect.value,
                "value": t.value,
                "secondary_value": t.secondary_value,
                "self_only": t.self_only,
            }
        )

    return effects

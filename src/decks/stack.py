"""Stack and priority system for the GoldFish simulator.

Implements the MTG stack (LIFO resolution), priority passing,
and helper functions for identifying instant-speed and counter effects.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from enum import Enum


class StackItemType(str, Enum):
    """Types of items that can exist on or interact with the stack."""

    SPELL = "spell"
    ABILITY = "ability"
    MANA_ABILITY = "mana"


@dataclass
class StackItem:
    """An item on the stack waiting to resolve."""

    item_id: str
    item_type: StackItemType
    card_instance_id: str | None
    card_name: str
    controller: int
    targets: list[str] = field(default_factory=list)
    is_counterable: bool = True
    is_instant: bool = False
    mana_cost_str: str | None = None
    details: str = ""

    def to_dict(self) -> dict:
        """Serialize to a plain dictionary."""
        return {
            "item_id": self.item_id,
            "item_type": self.item_type.value,
            "card_instance_id": self.card_instance_id,
            "card_name": self.card_name,
            "controller": self.controller,
            "targets": self.targets,
            "is_counterable": self.is_counterable,
            "is_instant": self.is_instant,
            "mana_cost_str": self.mana_cost_str,
            "details": self.details,
        }


@dataclass
class GameStack:
    """The game stack. Items resolve LIFO (last in, first out)."""

    items: list[StackItem] = field(default_factory=list)
    priority_player: int = 0
    all_passed: bool = False
    _pass_count: int = field(default=0, repr=False)

    def push(self, item: StackItem) -> None:
        """Push an item onto the stack. Resets pass tracking."""
        self.items.append(item)
        self._pass_count = 0
        self.all_passed = False

    def peek(self) -> StackItem | None:
        """Look at the top item without removing it."""
        return self.items[-1] if self.items else None

    def pop(self) -> StackItem | None:
        """Remove and return the top item (LIFO)."""
        if not self.items:
            return None
        item = self.items.pop()
        self._pass_count = 0
        self.all_passed = False
        return item

    def is_empty(self) -> bool:
        """Return True if the stack has no items."""
        return len(self.items) == 0

    def size(self) -> int:
        """Return the number of items on the stack."""
        return len(self.items)

    def pass_priority(self, player_idx: int, num_players: int = 2) -> bool:
        """Player passes priority.

        Returns True if all players have passed in sequence,
        meaning the top item should resolve.
        """
        self._pass_count += 1
        self.priority_player = (player_idx + 1) % num_players
        if self._pass_count >= num_players:
            self.all_passed = True
            return True
        return False

    def reset_priority(self, active_player: int) -> None:
        """Reset priority to the active player."""
        self.priority_player = active_player
        self._pass_count = 0
        self.all_passed = False

    def to_dict(self) -> dict:
        """Serialize to a plain dictionary."""
        return {
            "items": [item.to_dict() for item in self.items],
            "priority_player": self.priority_player,
            "all_passed": self.all_passed,
            "size": self.size(),
        }


# ---------------------------------------------------------------------------
# Helper patterns and functions
# ---------------------------------------------------------------------------

_FLASH_RE = re.compile(r"\bflash\b", re.IGNORECASE)
_COUNTER_RE = re.compile(r"counter target (?:spell|activated ability)", re.IGNORECASE)


def is_instant_speed(type_line: str | None, oracle_text: str | None) -> bool:
    """Check if a card can be cast at instant speed.

    Returns True for Instant cards and cards with the Flash keyword.
    """
    if not type_line:
        return False
    if "instant" in type_line.lower():
        return True
    if oracle_text and _FLASH_RE.search(oracle_text):
        return True
    return False


def is_counterspell(oracle_text: str | None) -> bool:
    """Check if a card has a counter-spell effect.

    Looks for 'counter target spell' or 'counter target activated ability'.
    """
    if not oracle_text:
        return False
    return bool(_COUNTER_RE.search(oracle_text))


def create_spell_item(card_instance: dict, controller: int) -> StackItem:
    """Create a StackItem from a card instance dict being cast.

    Expects a dict with keys: instance_id, name, type_line,
    oracle_text, mana_cost.
    """
    type_line = card_instance.get("type_line", "")
    oracle_text = card_instance.get("oracle_text", "")
    return StackItem(
        item_id=str(uuid.uuid4()),
        item_type=StackItemType.SPELL,
        card_instance_id=card_instance.get("instance_id"),
        card_name=card_instance.get("name", "Unknown"),
        controller=controller,
        is_instant=is_instant_speed(type_line, oracle_text),
        is_counterable=True,
        mana_cost_str=card_instance.get("mana_cost"),
    )


def create_ability_item(
    source_card_instance: dict,
    controller: int,
    ability_text: str,
    targets: list[str] | None = None,
) -> StackItem:
    """Create a StackItem for an activated or triggered ability."""
    return StackItem(
        item_id=str(uuid.uuid4()),
        item_type=StackItemType.ABILITY,
        card_instance_id=source_card_instance.get("instance_id"),
        card_name=source_card_instance.get("name", "Unknown"),
        controller=controller,
        targets=targets or [],
        is_counterable=True,
        is_instant=True,
        details=ability_text,
    )

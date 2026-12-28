"""Interactive goldfish game state management.

Pure Python — no DB, no FastAPI imports. State lives in-memory per session.
"""

from __future__ import annotations

import json
import uuid
import zlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Phase(str, Enum):
    UNTAP = "untap"
    UPKEEP = "upkeep"
    DRAW = "draw"
    MAIN1 = "main1"
    COMBAT_BEGIN = "combat_begin"
    COMBAT_ATTACKERS = "combat_attackers"
    COMBAT_BLOCKERS = "combat_blockers"
    COMBAT_DAMAGE = "combat_damage"
    COMBAT_END = "combat_end"
    MAIN2 = "main2"
    END = "end"
    CLEANUP = "cleanup"


class Zone(str, Enum):
    LIBRARY = "library"
    HAND = "hand"
    BATTLEFIELD = "battlefield"
    GRAVEYARD = "graveyard"
    EXILE = "exile"
    COMMAND_ZONE = "command_zone"


@dataclass
class CardInstance:
    """A unique instance of a card in the game."""

    instance_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ""
    mana_cost: str | None = None
    type_line: str | None = None
    power: str | None = None
    toughness: str | None = None
    image_uri: str | None = None
    cmc: int = 0
    is_land: bool = False
    is_commander: bool = False
    tapped: bool = False
    face_down: bool = False
    counters: dict[str, int] = field(default_factory=dict)
    attached_to: str | None = None  # instance_id of card this is attached to
    keywords: set[str] = field(default_factory=set)  # {"flying", "trample", ...}
    triggers: list = field(default_factory=list)  # list[TriggerDef]
    static_abilities: list = field(default_factory=list)  # list[StaticAbilityDef]
    # Card data for enrichment
    card_data: dict[str, Any] = field(default_factory=dict)
    # F217: Mana + permanent enrichment
    produces_colors: list[str] = field(default_factory=list)
    permanent_info: dict = field(default_factory=dict)
    is_instant_speed: bool = False
    attached_equipment: list[str] = field(default_factory=list)
    enchanted_by: list[str] = field(default_factory=list)
    equip_cost: str | None = None
    # F218: battlefield tracking
    entered_turn: int = 0  # turn number when this entered the battlefield
    is_token: bool = False  # True for token creatures created by trigger effects

    def to_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "name": self.name,
            "mana_cost": self.mana_cost,
            "type_line": self.type_line,
            "power": self.power,
            "toughness": self.toughness,
            "image_uri": self.image_uri,
            "cmc": self.cmc,
            "is_land": self.is_land,
            "is_commander": self.is_commander,
            "tapped": self.tapped,
            "face_down": self.face_down,
            "counters": self.counters,
            "attached_to": self.attached_to,
            "keywords": sorted(self.keywords),
            "triggers": [
                {
                    "event": t.event.value,
                    "effect": t.effect.value,
                    "value": t.value,
                    "secondary_value": t.secondary_value,
                }
                for t in self.triggers
            ],
            "static_abilities": [
                {
                    "type": s.ability_type.value,
                    "power_mod": s.power_mod,
                    "toughness_mod": s.toughness_mod,
                    "creature_type_filter": s.creature_type_filter,
                    "granted_keyword": s.granted_keyword,
                }
                for s in self.static_abilities
            ],
            "produces_colors": self.produces_colors,
            "permanent_info": self.permanent_info,
            "is_instant_speed": self.is_instant_speed,
            "attached_equipment": self.attached_equipment,
            "enchanted_by": self.enchanted_by,
            "equip_cost": self.equip_cost,
            "entered_turn": self.entered_turn,
            "is_token": self.is_token,
        }


@dataclass
class PlayerState:
    """State of a single player."""

    life: int = 40
    poison: int = 0
    mana_pool: dict[str, int] = field(
        default_factory=lambda: {
            "W": 0,
            "U": 0,
            "B": 0,
            "R": 0,
            "G": 0,
            "C": 0,
        },
    )
    commander_damage: dict[str, int] = field(default_factory=dict)
    energy: int = 0
    # Zones
    library: list[CardInstance] = field(default_factory=list)
    hand: list[CardInstance] = field(default_factory=list)
    battlefield: list[CardInstance] = field(default_factory=list)
    graveyard: list[CardInstance] = field(default_factory=list)
    exile: list[CardInstance] = field(default_factory=list)
    command_zone: list[CardInstance] = field(default_factory=list)

    def get_zone(self, zone: Zone) -> list[CardInstance]:
        return getattr(self, zone.value)

    def zone_count(self, zone: Zone) -> int:
        return len(self.get_zone(zone))

    def find_card(self, instance_id: str) -> tuple[Zone, int] | None:
        """Find a card across all zones. Returns (zone, index) or None."""
        for zone in Zone:
            cards = self.get_zone(zone)
            for i, card in enumerate(cards):
                if card.instance_id == instance_id:
                    return zone, i
        return None

    def untapped_lands(self) -> int:
        return sum(1 for c in self.battlefield if c.is_land and not c.tapped)

    def to_dict(self) -> dict:
        return {
            "life": self.life,
            "poison": self.poison,
            "mana_pool": self.mana_pool,
            "energy": self.energy,
            "library_count": len(self.library),
            "hand": [c.to_dict() for c in self.hand],
            "battlefield": [c.to_dict() for c in self.battlefield],
            "graveyard": [c.to_dict() for c in self.graveyard],
            "exile": [c.to_dict() for c in self.exile],
            "command_zone": [c.to_dict() for c in self.command_zone],
        }


@dataclass
class ActionRecord:
    """Record of a game action for the log."""

    action_type: str
    player: int = 0
    card_name: str | None = None
    card_id: str | None = None
    source_zone: str | None = None
    target_zone: str | None = None
    details: str = ""
    turn: int = 0
    phase: str = ""

    def to_dict(self) -> dict:
        return {
            "action_type": self.action_type,
            "player": self.player,
            "card_name": self.card_name,
            "card_id": self.card_id,
            "source_zone": self.source_zone,
            "target_zone": self.target_zone,
            "details": self.details,
            "turn": self.turn,
            "phase": self.phase,
        }


@dataclass
class GameState:
    """Complete game state for an interactive goldfish session."""

    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    players: list[PlayerState] = field(default_factory=lambda: [PlayerState()])
    turn: int = 0
    active_player: int = 0
    phase: Phase = Phase.MAIN1
    action_log: list[ActionRecord] = field(default_factory=list)
    _history: list[bytes] = field(default_factory=list, repr=False)
    _redo_stack: list[bytes] = field(default_factory=list, repr=False)
    _max_history: int = field(default=50, repr=False)
    game_over: bool = False
    winner: int | None = None
    deck_name: str = ""

    @property
    def current_player(self) -> PlayerState:
        return self.players[self.active_player]

    def snapshot(self) -> bytes:
        """Create a compressed snapshot of the game state for undo."""
        # Serialize just the game-relevant data, not history itself
        data = {
            "turn": self.turn,
            "active_player": self.active_player,
            "phase": self.phase.value,
            "game_over": self.game_over,
            "winner": self.winner,
            "players": [],
            "action_log_len": len(self.action_log),
        }
        for p in self.players:
            pd = {
                "life": p.life,
                "poison": p.poison,
                "energy": p.energy,
                "mana_pool": p.mana_pool,
                "library": [c.__dict__ for c in p.library],
                "hand": [c.__dict__ for c in p.hand],
                "battlefield": [c.__dict__ for c in p.battlefield],
                "graveyard": [c.__dict__ for c in p.graveyard],
                "exile": [c.__dict__ for c in p.exile],
                "command_zone": [c.__dict__ for c in p.command_zone],
            }
            data["players"].append(pd)
        return zlib.compress(json.dumps(data, default=str).encode())

    def save_checkpoint(self):
        """Save current state to history for undo."""
        snap = self.snapshot()
        self._history.append(snap)
        if len(self._history) > self._max_history:
            self._history.pop(0)
        self._redo_stack.clear()

    def restore_snapshot(self, snap: bytes):
        """Restore state from a compressed snapshot."""
        data = json.loads(zlib.decompress(snap))
        self.turn = data["turn"]
        self.active_player = data["active_player"]
        self.phase = Phase(data["phase"])
        self.game_over = data["game_over"]
        self.winner = data["winner"]
        # Trim action log
        self.action_log = self.action_log[: data["action_log_len"]]
        # Restore players
        for i, pd in enumerate(data["players"]):
            p = self.players[i]
            p.life = pd["life"]
            p.poison = pd["poison"]
            p.energy = pd["energy"]
            p.mana_pool = pd["mana_pool"]
            zones = ["library", "hand", "battlefield", "graveyard", "exile", "command_zone"]
            for zone_name in zones:
                cards = []
                for cd in pd[zone_name]:
                    ci = CardInstance()
                    for k, v in cd.items():
                        if k == "counters" and isinstance(v, str):
                            v = json.loads(v) if v else {}
                        if k == "card_data" and isinstance(v, str):
                            v = json.loads(v) if v else {}
                        if k == "keywords" and isinstance(v, list):
                            v = set(v)
                        if k == "triggers" and isinstance(v, list):
                            from src.decks.triggers import TriggerDef, TriggerEffect, TriggerEvent

                            v = [
                                TriggerDef(
                                    event=TriggerEvent(d["event"]),
                                    effect=TriggerEffect(d["effect"]),
                                    value=d.get("value", 1),
                                    secondary_value=d.get("secondary_value", 0),
                                )
                                for d in v
                                if isinstance(d, dict)
                            ]
                        if k == "static_abilities" and isinstance(v, list):
                            from src.decks.static_abilities import (
                                StaticAbilityDef,
                                StaticAbilityType,
                            )

                            v = [
                                StaticAbilityDef(
                                    ability_type=StaticAbilityType(d["type"]),
                                    power_mod=d.get("power_mod", 0),
                                    toughness_mod=d.get("toughness_mod", 0),
                                    creature_type_filter=d.get("creature_type_filter"),
                                    granted_keyword=d.get("granted_keyword"),
                                )
                                for d in v
                                if isinstance(d, dict)
                            ]
                        setattr(ci, k, v)
                    cards.append(ci)
                setattr(p, zone_name, cards)

    def can_undo(self) -> bool:
        return len(self._history) > 0

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def undo(self) -> bool:
        if not self._history:
            return False
        self._redo_stack.append(self.snapshot())
        snap = self._history.pop()
        self.restore_snapshot(snap)
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._history.append(self.snapshot())
        snap = self._redo_stack.pop()
        self.restore_snapshot(snap)
        return True

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "deck_name": self.deck_name,
            "turn": self.turn,
            "active_player": self.active_player,
            "phase": self.phase.value,
            "game_over": self.game_over,
            "winner": self.winner,
            "can_undo": self.can_undo(),
            "can_redo": self.can_redo(),
            "players": [p.to_dict() for p in self.players],
            "action_log": [a.to_dict() for a in self.action_log[-20:]],  # last 20 actions
        }

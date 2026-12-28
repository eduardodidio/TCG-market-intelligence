"""Game action handlers for the interactive goldfish.

Each action modifies a GameState in-place and records to the action log.
All functions are pure (no DB, no FastAPI).
"""

from __future__ import annotations

import random
import re

from src.decks.game_state import (
    ActionRecord,
    CardInstance,
    GameState,
    Phase,
    Zone,
)
from src.decks.keywords import parse_keywords
from src.decks.static_abilities import parse_static_abilities
from src.decks.triggers import parse_triggers

_MANA_SYMBOL_RE = re.compile(r"\{([^}]+)\}")
_COLOR_PIPS = {"W", "U", "B", "R", "G"}


def _parse_cmc(mana_cost: str | None) -> int:
    if not mana_cost:
        return 0
    if " // " in mana_cost:
        mana_cost = mana_cost.split(" // ")[0]
    symbols = _MANA_SYMBOL_RE.findall(mana_cost)
    total = 0
    for sym in symbols:
        s = sym.upper()
        if s == "X":
            continue
        if "/" in s:
            parts = s.split("/")
            nums = [int(p) for p in parts if p.isdigit()]
            total += max(nums) if nums else 1
            continue
        if s.isdigit():
            total += int(s)
            continue
        total += 1
    return total


def _is_land(type_line: str | None) -> bool:
    if not type_line:
        return False
    return bool(re.search(r"\bLand\b", type_line, re.IGNORECASE))


def _is_commander(card_data: dict) -> bool:
    """Check if card_data indicates this is the commander."""
    return card_data.get("is_commander", False)


def _log(state: GameState, action_type: str, **kwargs):
    state.action_log.append(
        ActionRecord(
            action_type=action_type,
            turn=state.turn,
            phase=state.phase.value,
            **kwargs,
        )
    )


def build_deck(cards: list[dict], commander_name: str | None = None) -> list[CardInstance]:
    """Convert card dicts to CardInstance list, expanding by quantity."""
    instances = []
    for card in cards:
        qty = card.get("quantity", 1)
        for _ in range(qty):
            ci = CardInstance(
                name=card.get("name_en", card.get("name", "Unknown")),
                mana_cost=card.get("mana_cost"),
                type_line=card.get("type_line"),
                power=card.get("power"),
                toughness=card.get("toughness"),
                image_uri=card.get("image_uri"),
                cmc=_parse_cmc(card.get("mana_cost")),
                is_land=_is_land(card.get("type_line")),
                is_commander=(
                    commander_name is not None
                    and card.get("name_en", card.get("name", "")).lower() == commander_name.lower()
                ),
                card_data=card,
            )
            ci.keywords = parse_keywords(card.get("oracle_text"), card.get("type_line"))
            ci.triggers = parse_triggers(card.get("oracle_text"))
            ci.static_abilities = parse_static_abilities(card.get("oracle_text"))
            instances.append(ci)
    return instances


def initialize_game(
    state: GameState,
    cards: list[dict],
    commander_name: str | None = None,
    life: int = 40,
    shuffle: bool = True,
    rng: random.Random | None = None,
):
    """Set up a new game: build deck, separate commander, shuffle, draw 7."""
    if rng is None:
        rng = random.Random()

    all_cards = build_deck(cards, commander_name)
    player = state.current_player
    player.life = life

    # Separate commander(s) into command zone
    deck = []
    for card in all_cards:
        if card.is_commander:
            player.command_zone.append(card)
        else:
            deck.append(card)

    if shuffle:
        rng.shuffle(deck)

    player.library = deck
    state.turn = 1
    state.phase = Phase.MAIN1

    # Draw opening hand (7 cards)
    for _ in range(min(7, len(player.library))):
        card = player.library.pop(0)
        player.hand.append(card)

    _log(state, "game_start", details=f"Drew 7 cards. Library: {len(player.library)}")


def draw_card(state: GameState, player_idx: int = 0, count: int = 1) -> list[CardInstance]:
    """Draw cards from library to hand."""
    state.save_checkpoint()
    player = state.players[player_idx]
    drawn = []
    for _ in range(count):
        if not player.library:
            break
        card = player.library.pop(0)
        player.hand.append(card)
        drawn.append(card)
        _log(
            state,
            "draw",
            player=player_idx,
            card_name=card.name,
            card_id=card.instance_id,
            source_zone="library",
            target_zone="hand",
        )
    return drawn


def mulligan(
    state: GameState,
    player_idx: int = 0,
    put_back_ids: list[str] | None = None,
    rng: random.Random | None = None,
):
    """London mulligan: shuffle hand back, draw 7, then put N back on bottom.

    If put_back_ids is None, just shuffles hand back and draws 7 (first step).
    If put_back_ids is provided, puts those cards on bottom of library (second step).
    """
    state.save_checkpoint()
    if rng is None:
        rng = random.Random()

    player = state.players[player_idx]

    if put_back_ids is None:
        # Step 1: shuffle hand into library, draw 7
        player.library.extend(player.hand)
        player.hand.clear()
        rng.shuffle(player.library)
        for _ in range(min(7, len(player.library))):
            card = player.library.pop(0)
            player.hand.append(card)
        _log(state, "mulligan", player=player_idx, details="Mulliganed: shuffled and drew 7")
    else:
        # Step 2: put selected cards on bottom
        for cid in put_back_ids:
            for i, card in enumerate(player.hand):
                if card.instance_id == cid:
                    player.hand.pop(i)
                    player.library.append(card)
                    _log(
                        state,
                        "mulligan_bottom",
                        player=player_idx,
                        card_name=card.name,
                        details="Put on bottom of library",
                    )
                    break


def play_land(state: GameState, card_id: str, player_idx: int = 0) -> bool:
    """Play a land from hand to battlefield."""
    state.save_checkpoint()
    player = state.players[player_idx]
    for i, card in enumerate(player.hand):
        if card.instance_id == card_id:
            if not card.is_land:
                return False
            player.hand.pop(i)
            player.battlefield.append(card)
            _log(
                state,
                "play_land",
                player=player_idx,
                card_name=card.name,
                card_id=card_id,
                source_zone="hand",
                target_zone="battlefield",
            )
            return True
    return False


def cast_spell(
    state: GameState,
    card_id: str,
    player_idx: int = 0,
    from_zone: str = "hand",
) -> bool:
    """Cast a non-land card (move from hand/command_zone to battlefield)."""
    state.save_checkpoint()
    player = state.players[player_idx]
    zone = getattr(player, from_zone, player.hand)
    for i, card in enumerate(zone):
        if card.instance_id == card_id:
            zone.pop(i)
            player.battlefield.append(card)
            _log(
                state,
                "cast",
                player=player_idx,
                card_name=card.name,
                card_id=card_id,
                source_zone=from_zone,
                target_zone="battlefield",
                details=f"CMC {card.cmc}",
            )
            return True
    return False


def tap_card(state: GameState, card_id: str, player_idx: int = 0) -> bool:
    """Tap a card on the battlefield."""
    state.save_checkpoint()
    player = state.players[player_idx]
    for card in player.battlefield:
        if card.instance_id == card_id:
            card.tapped = not card.tapped
            action = "tap" if card.tapped else "untap"
            _log(state, action, player=player_idx, card_name=card.name, card_id=card_id)
            return True
    return False


def move_card(state: GameState, card_id: str, target_zone: str, player_idx: int = 0) -> bool:
    """Move a card to a different zone."""
    state.save_checkpoint()
    player = state.players[player_idx]
    result = player.find_card(card_id)
    if not result:
        return False
    source_zone, idx = result
    card = player.get_zone(source_zone).pop(idx)
    card.tapped = False  # reset tap when changing zones
    card.counters = {}  # reset counters
    target = player.get_zone(Zone(target_zone))
    if target_zone == "library":
        target.insert(0, card)  # top of library
    else:
        target.append(card)
    _log(
        state,
        "move",
        player=player_idx,
        card_name=card.name,
        card_id=card_id,
        source_zone=source_zone.value,
        target_zone=target_zone,
    )
    return True


def next_turn(state: GameState, player_idx: int = 0):
    """Advance to next turn: untap all, draw a card."""
    state.save_checkpoint()
    player = state.players[player_idx]

    # Untap all
    for card in player.battlefield:
        card.tapped = False

    state.turn += 1
    state.phase = Phase.MAIN1

    # Draw (skip on turn 1 in multiplayer, but goldfish always draws)
    if player.library:
        card = player.library.pop(0)
        player.hand.append(card)
        _log(
            state,
            "next_turn",
            player=player_idx,
            details=f"Turn {state.turn}: Untap all, drew {card.name}",
        )
    else:
        _log(
            state,
            "next_turn",
            player=player_idx,
            details=f"Turn {state.turn}: Untap all, library empty!",
        )


def shuffle_library(state: GameState, player_idx: int = 0, rng: random.Random | None = None):
    """Shuffle player's library."""
    state.save_checkpoint()
    if rng is None:
        rng = random.Random()
    player = state.players[player_idx]
    rng.shuffle(player.library)
    msg = f"Shuffled library ({len(player.library)} cards)"
    _log(state, "shuffle", player=player_idx, details=msg)


def set_life(state: GameState, life: int, player_idx: int = 0):
    """Set player's life total."""
    state.save_checkpoint()
    player = state.players[player_idx]
    old = player.life
    player.life = life
    _log(state, "life_change", player=player_idx, details=f"Life: {old} → {life}")


def add_counter(
    state: GameState,
    card_id: str,
    counter_type: str,
    amount: int = 1,
    player_idx: int = 0,
) -> bool:
    """Add counters to a card on the battlefield."""
    state.save_checkpoint()
    player = state.players[player_idx]
    for card in player.battlefield:
        if card.instance_id == card_id:
            current = card.counters.get(counter_type, 0)
            new_val = max(0, current + amount)
            if new_val == 0:
                card.counters.pop(counter_type, None)
            else:
                card.counters[counter_type] = new_val
            _log(
                state,
                "counter",
                player=player_idx,
                card_name=card.name,
                card_id=card_id,
                details=f"{counter_type}: {current} → {new_val}",
            )
            return True
    return False


def scry(state: GameState, count: int = 1, player_idx: int = 0) -> list[CardInstance]:
    """Look at top N cards of library (doesn't save checkpoint — viewing only)."""
    player = state.players[player_idx]
    return player.library[:count]


def browse_library(state: GameState, player_idx: int = 0) -> list[dict]:
    """Return full library contents (for browsing/tutoring)."""
    player = state.players[player_idx]
    return [
        {
            "instance_id": c.instance_id,
            "name": c.name,
            "type_line": c.type_line,
            "mana_cost": c.mana_cost,
            "image_uri": c.image_uri,
        }
        for c in player.library
    ]


def search_library(
    state: GameState, card_id: str, player_idx: int = 0, rng: random.Random | None = None
) -> bool:
    """Search library for a card, put it in hand, then shuffle."""
    state.save_checkpoint()
    player = state.players[player_idx]
    for i, card in enumerate(player.library):
        if card.instance_id == card_id:
            player.library.pop(i)
            player.hand.append(card)
            if rng is None:
                rng = random.Random()
            rng.shuffle(player.library)
            _log(
                state,
                "tutor",
                player=player_idx,
                card_name=card.name,
                card_id=card_id,
                details="Searched library, shuffled",
            )
            return True
    return False


def new_game(
    state: GameState,
    cards: list[dict],
    commander_name: str | None = None,
    rng: random.Random | None = None,
):
    """Reset and start a new game with the same deck."""
    # Clear everything
    for p in state.players:
        p.library.clear()
        p.hand.clear()
        p.battlefield.clear()
        p.graveyard.clear()
        p.exile.clear()
        p.command_zone.clear()
        p.life = 40
        p.poison = 0
        p.energy = 0
        p.mana_pool = {"W": 0, "U": 0, "B": 0, "R": 0, "G": 0, "C": 0}
    state.action_log.clear()
    state._history.clear()
    state._redo_stack.clear()
    state.game_over = False
    state.winner = None
    initialize_game(state, cards, commander_name, rng=rng)

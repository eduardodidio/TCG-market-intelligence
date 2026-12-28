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
    PlayerState,
    Zone,
)
from src.decks.keywords import parse_keywords
from src.decks.mana_system import (
    ManaPool,
    auto_pay,
    auto_tap_lands,
    land_produces,
    parse_mana_cost,
)
from src.decks.permanent_types import classify_permanent, get_equip_cost
from src.decks.stack import is_instant_speed as check_instant_speed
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
            # F217: mana + permanent enrichment
            oracle = card.get("oracle_text")
            type_ln = card.get("type_line")
            ci.produces_colors = land_produces(type_ln, oracle) if ci.is_land else []
            pinfo = classify_permanent(type_ln, oracle)
            ci.permanent_info = {
                "types": sorted(t.value for t in pinfo.types),
                "subtypes": sorted(s.value for s in pinfo.subtypes),
                "is_aura": pinfo.is_aura,
                "is_equipment": pinfo.is_equipment,
                "is_artifact_creature": pinfo.is_artifact_creature,
            }
            ci.is_instant_speed = check_instant_speed(type_ln, oracle)
            ci.equip_cost = get_equip_cost(oracle) if pinfo.is_equipment else None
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
            card.entered_turn = state.turn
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


def _try_pay_mana(
    player: PlayerState,
    mana_cost_str: str | None,
    x_value: int = 0,
) -> bool:
    """Attempt to pay a mana cost from the player's mana pool.

    Returns True and deducts mana on success.
    Returns False on failure (pool unchanged).
    """
    cost = parse_mana_cost(mana_cost_str)
    pool = ManaPool(**{k: v for k, v in player.mana_pool.items()})
    if auto_pay(pool, cost, x_value):
        player.mana_pool = pool.to_dict()
        return True
    return False


def cast_spell(
    state: GameState,
    card_id: str,
    player_idx: int = 0,
    from_zone: str = "hand",
    validate_mana: bool = False,
    x_value: int = 0,
) -> bool:
    """Cast a non-land card (move from hand/command_zone to battlefield).

    If validate_mana=True, checks and deducts colored mana before casting.
    If validate_mana=False (default), behaves as before (backward compat).
    """
    state.save_checkpoint()
    player = state.players[player_idx]
    zone = getattr(player, from_zone, player.hand)
    for i, card in enumerate(zone):
        if card.instance_id == card_id:
            if validate_mana and not _try_pay_mana(player, card.mana_cost, x_value):
                return False
            zone.pop(i)
            card.entered_turn = state.turn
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


def auto_tap_and_cast(
    state: GameState,
    card_id: str,
    player_idx: int = 0,
    from_zone: str = "hand",
) -> bool:
    """Auto-tap lands to pay for a spell, then cast it.

    1. Find the card and its mana cost
    2. Use auto_tap_lands() to determine which lands to tap
    3. Tap those lands (adding mana to pool)
    4. Cast the spell with validate_mana=True
    Returns False if insufficient lands or cast fails.
    """
    player = state.players[player_idx]
    zone = getattr(player, from_zone, player.hand)

    # Find the card
    card = None
    for c in zone:
        if c.instance_id == card_id:
            card = c
            break
    if card is None:
        return False

    cost = parse_mana_cost(card.mana_cost)
    if cost.cmc == 0 and cost.x_count == 0:
        return cast_spell(state, card_id, player_idx, from_zone)

    # Build land list for auto_tap_lands
    lands = [
        {
            "instance_id": bf.instance_id,
            "type_line": bf.type_line,
            "oracle_text": bf.card_data.get("oracle_text"),
            "tapped": bf.tapped,
        }
        for bf in player.battlefield
        if bf.is_land
    ]

    tap_ids = auto_tap_lands(lands, cost)
    if not tap_ids:
        return False

    # Tap selected lands for mana
    state.save_checkpoint()
    for tid in tap_ids:
        tap_for_mana(state, tid, player_idx)

    # Cast with mana validation
    return cast_spell(state, card_id, player_idx, from_zone, validate_mana=True)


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
    if target_zone == "battlefield":
        card.entered_turn = state.turn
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


def tap_for_mana(
    state: GameState,
    card_id: str,
    player_idx: int = 0,
    color_choice: str | None = None,
) -> str | None:
    """Tap a land to add mana to the player's mana pool.

    This is a mana ability -- resolves immediately, never on the stack.

    Args:
        color_choice: For multi-color lands, which color to produce.
                      If None and single-color, auto-selects.
                      If None and multi-color, picks the first.

    Returns:
        The color added (e.g., "W") or None if the card can't produce mana.
    """
    player = state.players[player_idx]
    for card in player.battlefield:
        if card.instance_id != card_id:
            continue
        if not card.is_land:
            return None
        if card.tapped:
            return None
        colors = card.produces_colors
        if not colors:
            return None
        # Pick color
        if color_choice and color_choice in colors:
            color = color_choice
        else:
            color = colors[0]
        card.tapped = True
        player.mana_pool[color] = player.mana_pool.get(color, 0) + 1
        _log(
            state,
            "tap_for_mana",
            player=player_idx,
            card_name=card.name,
            card_id=card_id,
            details=f"Added {{{color}}} to mana pool",
        )
        return color
    return None


def empty_mana_pool(state: GameState, player_idx: int = 0):
    """Empty the mana pool. Called at phase transitions."""
    player = state.players[player_idx]
    for color in player.mana_pool:
        player.mana_pool[color] = 0


def next_turn(state: GameState, player_idx: int = 0):
    """Advance to next turn: untap all, empty mana pool, draw a card."""
    state.save_checkpoint()
    player = state.players[player_idx]

    # Untap all
    for card in player.battlefield:
        card.tapped = False

    # Empty mana pool at start of turn
    empty_mana_pool(state, player_idx)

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

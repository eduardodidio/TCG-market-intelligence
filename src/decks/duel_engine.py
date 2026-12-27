"""2-player duel engine for arena mode.

Orchestrates turn alternation, combat phases, and win condition checks.
Pure Python — no DB, no FastAPI imports. Reuses GameState and game_actions.
v1: no keywords (trample, first strike, deathtouch, flying), no stack/priority,
single blocker per attacker.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.decks.game_actions import (
    _log,
    build_deck,
)
from src.decks.game_state import (
    CardInstance,
    GameState,
    Phase,
    PlayerState,
)

_CREATURE_RE = re.compile(r"\bCreature\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class CombatState:
    """Tracks combat within a single combat phase."""

    attackers: list[str] = field(default_factory=list)  # instance_ids
    blockers: dict[str, list[str]] = field(default_factory=dict)  # attacker_id -> [blocker_ids]
    damage_dealt: bool = False


@dataclass
class DuelState:
    """Wraps GameState with duel-specific metadata."""

    game: GameState
    combat: CombatState | None = None
    turn_order: list[int] = field(default_factory=lambda: [0, 1])
    winner: int | None = None
    game_over: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_creature(card: CardInstance) -> bool:
    return bool(card.type_line and _CREATURE_RE.search(card.type_line))


def _get_power(card: CardInstance) -> int:
    try:
        return int(card.power) if card.power else 0
    except ValueError:
        return 0


def _get_toughness(card: CardInstance) -> int:
    try:
        return int(card.toughness) if card.toughness else 0
    except ValueError:
        return 0


def _defending_player_idx(state: DuelState) -> int:
    """Return index of the non-active player."""
    return 1 - state.game.active_player


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def initialize_duel(
    deck_a: list[dict],
    deck_b: list[dict],
    commander_a: str | None = None,
    commander_b: str | None = None,
    life: int = 40,
    rng=None,
) -> DuelState:
    """Set up a 2-player duel.

    Creates a GameState with two PlayerState entries, builds and shuffles
    both decks, draws 7 cards each, and sets active_player to 0.
    """
    import random as _random

    if rng is None:
        rng = _random.Random()

    game = GameState(
        players=[PlayerState(life=life), PlayerState(life=life)],
        turn=1,
        active_player=0,
        phase=Phase.MAIN1,
    )

    # Build + shuffle + draw for player 0
    cards_a = build_deck(deck_a, commander_a)
    deck_0: list[CardInstance] = []
    for card in cards_a:
        if card.is_commander:
            game.players[0].command_zone.append(card)
        else:
            deck_0.append(card)
    rng.shuffle(deck_0)
    game.players[0].library = deck_0

    # Build + shuffle + draw for player 1
    cards_b = build_deck(deck_b, commander_b)
    deck_1: list[CardInstance] = []
    for card in cards_b:
        if card.is_commander:
            game.players[1].command_zone.append(card)
        else:
            deck_1.append(card)
    rng.shuffle(deck_1)
    game.players[1].library = deck_1

    # Draw 7 for each player
    for player_idx in range(2):
        player = game.players[player_idx]
        for _ in range(min(7, len(player.library))):
            card = player.library.pop(0)
            player.hand.append(card)

    _log(game, "duel_start", details="2-player duel initialized, 7 cards drawn each")

    duel = DuelState(game=game)
    return duel


def advance_turn(state: DuelState) -> DuelState:
    """Toggle active player, untap their permanents, draw a card.

    Resets phase to MAIN1 and clears any leftover combat state.
    """
    game = state.game

    if state.game_over:
        return state

    # Toggle active player
    game.active_player = 1 - game.active_player
    game.turn += 1
    game.phase = Phase.MAIN1
    state.combat = None

    player = game.players[game.active_player]

    # Untap all permanents for the new active player
    for card in player.battlefield:
        card.tapped = False

    # Draw a card
    if player.library:
        card = player.library.pop(0)
        player.hand.append(card)
        _log(
            game,
            "next_turn",
            player=game.active_player,
            card_name=card.name,
            card_id=card.instance_id,
            details=f"Turn {game.turn}: Player {game.active_player} untaps, draws {card.name}",
        )
    else:
        _log(
            game,
            "next_turn",
            player=game.active_player,
            details=f"Turn {game.turn}: Player {game.active_player} untaps, library empty",
        )

    return state


def declare_attackers(state: DuelState, attacker_ids: list[str]) -> DuelState:
    """Declare attacking creatures.

    Validates that each card is an untapped creature on the active player's
    battlefield, then taps them and creates a CombatState.
    """
    game = state.game
    active = game.players[game.active_player]

    if not attacker_ids:
        state.combat = CombatState(attackers=[])
        game.phase = Phase.COMBAT_ATTACKERS
        return state

    # Validate each attacker
    valid_ids: list[str] = []
    for aid in attacker_ids:
        card = _find_on_battlefield(active, aid)
        if card is None:
            raise ValueError(f"Card {aid} not found on active player's battlefield")
        if not _is_creature(card):
            raise ValueError(f"Card {card.name} ({aid}) is not a creature")
        if card.tapped:
            raise ValueError(f"Card {card.name} ({aid}) is already tapped")
        valid_ids.append(aid)

    # Tap attackers
    for aid in valid_ids:
        card = _find_on_battlefield(active, aid)
        if card:
            card.tapped = True

    state.combat = CombatState(attackers=valid_ids)
    game.phase = Phase.COMBAT_ATTACKERS

    names = [c.name for c in active.battlefield if c.instance_id in valid_ids]
    _log(
        game,
        "declare_attackers",
        player=game.active_player,
        details=f"Attacking with: {', '.join(names)}",
    )

    return state


def declare_blockers(
    state: DuelState,
    blocker_assignments: dict[str, list[str]],
) -> DuelState:
    """Assign blockers from the defending player.

    blocker_assignments: {attacker_instance_id: [blocker_instance_id, ...]}
    v1 constraint: at most one blocker per attacker.
    """
    if state.combat is None:
        raise ValueError("No combat state — declare attackers first")

    game = state.game
    defending_idx = _defending_player_idx(state)
    defender = game.players[defending_idx]

    used_blockers: set[str] = set()

    for attacker_id, blocker_ids in blocker_assignments.items():
        if attacker_id not in state.combat.attackers:
            raise ValueError(f"Card {attacker_id} is not an attacker")

        # v1: single blocker per attacker
        if len(blocker_ids) > 1:
            raise ValueError(f"v1: only one blocker per attacker (got {len(blocker_ids)})")

        for bid in blocker_ids:
            if bid in used_blockers:
                raise ValueError(f"Blocker {bid} already assigned to another attacker")

            card = _find_on_battlefield(defender, bid)
            if card is None:
                raise ValueError(f"Blocker {bid} not on defending player's battlefield")
            if not _is_creature(card):
                raise ValueError(f"Card {card.name} ({bid}) is not a creature")
            if card.tapped:
                raise ValueError(f"Blocker {card.name} ({bid}) is tapped")

            used_blockers.add(bid)

    state.combat.blockers = blocker_assignments
    game.phase = Phase.COMBAT_BLOCKERS

    block_count = sum(len(v) for v in blocker_assignments.values())
    _log(
        game,
        "declare_blockers",
        player=defending_idx,
        details=f"Assigned {block_count} blocker(s)",
    )

    return state


def resolve_combat(state: DuelState) -> DuelState:
    """Resolve combat damage.

    For each attacker:
      - If blocked: attacker deals power damage to first blocker; blocker
        deals its power as damage back. Destroy either if damage >= toughness.
      - If unblocked: attacker deals power damage to defending player's life.
        If attacker is a commander, track commander damage.
    Destroyed creatures move to graveyard. Clears combat state, sets MAIN2.
    """
    if state.combat is None:
        raise ValueError("No combat to resolve")

    game = state.game
    active_idx = game.active_player
    defending_idx = _defending_player_idx(state)
    active = game.players[active_idx]
    defender = game.players[defending_idx]

    destroyed_active: list[str] = []
    destroyed_defending: list[str] = []

    for attacker_id in state.combat.attackers:
        attacker = _find_on_battlefield(active, attacker_id)
        if attacker is None:
            continue  # may have been removed

        attacker_power = _get_power(attacker)
        attacker_toughness = _get_toughness(attacker)

        blocker_ids = state.combat.blockers.get(attacker_id, [])

        if blocker_ids:
            # Blocked — mutual damage with first blocker (v1: single blocker)
            blocker_id = blocker_ids[0]
            blocker = _find_on_battlefield(defender, blocker_id)
            if blocker is None:
                # Blocker gone, attacker damage goes through
                _deal_player_damage(state, defending_idx, attacker_power, attacker)
                continue

            blocker_power = _get_power(blocker)
            blocker_toughness = _get_toughness(blocker)

            _log(
                game,
                "combat_damage",
                player=active_idx,
                details=(
                    f"{attacker.name} ({attacker_power}/{attacker_toughness}) "
                    f"blocked by {blocker.name} ({blocker_power}/{blocker_toughness})"
                ),
            )

            # Attacker damage to blocker
            if attacker_power >= blocker_toughness:
                destroyed_defending.append(blocker_id)

            # Blocker damage to attacker
            if blocker_power >= attacker_toughness:
                destroyed_active.append(attacker_id)
        else:
            # Unblocked — damage to defending player
            _deal_player_damage(state, defending_idx, attacker_power, attacker)

    # Move destroyed creatures to graveyard
    for cid in destroyed_active:
        _destroy_creature(active, cid, game, active_idx)
    for cid in destroyed_defending:
        _destroy_creature(defender, cid, game, defending_idx)

    state.combat.damage_dealt = True
    state.combat = None
    game.phase = Phase.MAIN2

    # Check win condition after combat
    check_win_condition(state)

    return state


def check_win_condition(state: DuelState) -> DuelState:
    """Check if any player has lost.

    Loss conditions:
      - Life <= 0
      - Commander damage from a single commander >= 21
    """
    game = state.game

    for player_idx in range(2):
        player = game.players[player_idx]
        opponent_idx = 1 - player_idx

        # Life check
        if player.life <= 0:
            state.winner = opponent_idx
            state.game_over = True
            game.game_over = True
            game.winner = opponent_idx
            _log(
                game,
                "game_over",
                player=player_idx,
                details=f"Player {player_idx} life is {player.life} — Player {opponent_idx} wins!",
            )
            return state

        # Commander damage check
        for cmd_key, dmg in player.commander_damage.items():
            if dmg >= 21:
                state.winner = opponent_idx
                state.game_over = True
                game.game_over = True
                game.winner = opponent_idx
                _log(
                    game,
                    "game_over",
                    player=player_idx,
                    details=(
                        f"Player {player_idx} took {dmg} commander damage from {cmd_key} "
                        f"— Player {opponent_idx} wins!"
                    ),
                )
                return state

    return state


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _find_on_battlefield(player: PlayerState, instance_id: str) -> CardInstance | None:
    for card in player.battlefield:
        if card.instance_id == instance_id:
            return card
    return None


def _deal_player_damage(
    state: DuelState,
    target_player_idx: int,
    damage: int,
    source: CardInstance,
) -> None:
    """Deal damage to a player, tracking commander damage if applicable."""
    if damage <= 0:
        return

    game = state.game
    player = game.players[target_player_idx]
    player.life -= damage

    _log(
        game,
        "combat_damage",
        player=target_player_idx,
        card_name=source.name,
        card_id=source.instance_id,
        details=(
            f"{source.name} deals {damage} damage to Player {target_player_idx} "
            f"(life: {player.life})"
        ),
    )

    # Track commander damage
    if source.is_commander:
        cmd_key = source.name
        current = player.commander_damage.get(cmd_key, 0)
        player.commander_damage[cmd_key] = current + damage


def _destroy_creature(
    player: PlayerState,
    instance_id: str,
    game: GameState,
    player_idx: int,
) -> None:
    """Move a creature from battlefield to graveyard."""
    for i, card in enumerate(player.battlefield):
        if card.instance_id == instance_id:
            player.battlefield.pop(i)
            card.tapped = False
            player.graveyard.append(card)
            _log(
                game,
                "destroy",
                player=player_idx,
                card_name=card.name,
                card_id=card.instance_id,
                source_zone="battlefield",
                target_zone="graveyard",
                details=f"{card.name} destroyed in combat",
            )
            return

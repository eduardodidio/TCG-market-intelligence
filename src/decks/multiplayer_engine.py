"""Multiplayer (3-4 player) free-for-all duel engine.

Orchestrates N-player turn rotation, targeted combat, elimination,
and win-condition checks. Reuses combat helpers from duel_engine.
Pure Python — no DB, no FastAPI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.decks.ai_player import AIPlayer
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

# Max supported players
_MAX_PLAYERS = 4
_MIN_PLAYERS = 3


# ------------------------------------------------------------------
# Data structures
# ------------------------------------------------------------------


@dataclass
class MultiplayerCombat:
    """Combat state for a single attacker→defender pair."""

    attacker_player: int
    defending_player: int
    attackers: list[str] = field(default_factory=list)
    blockers: dict[str, list[str]] = field(
        default_factory=dict,
    )
    damage_dealt: bool = False


@dataclass
class MultiplayerState:
    """Wraps GameState with multiplayer metadata."""

    game: GameState
    num_players: int = 3
    turn_order: list[int] = field(default_factory=list)
    eliminated: set[int] = field(default_factory=set)
    combat: MultiplayerCombat | None = None
    winner: int | None = None
    game_over: bool = False


@dataclass
class MultiplayerResult:
    """Result of a completed multiplayer game."""

    winner: int
    num_players: int
    total_turns: int
    elimination_order: list[int]
    final_life: list[int]
    kill_methods: list[str | None]
    turn_plans: list[dict] = field(default_factory=list)


# ------------------------------------------------------------------
# Helpers (local, avoid coupling to duel_engine internals)
# ------------------------------------------------------------------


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


def _has_keyword(card: CardInstance, keyword: str) -> bool:
    return keyword in card.keywords


def _find_on_battlefield(
    player: PlayerState,
    instance_id: str,
) -> CardInstance | None:
    for card in player.battlefield:
        if card.instance_id == instance_id:
            return card
    return None


def _available_mana(player: PlayerState) -> int:
    """Count untapped lands as available mana (simplified)."""
    return sum(1 for c in player.battlefield if c.is_land and not c.tapped)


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
                details=(f"{card.name} destroyed in combat"),
            )
            return


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------


def initialize_multiplayer(
    decks: list[list[dict]],
    commanders: list[str | None] | None = None,
    life: int = 40,
    rng=None,
) -> MultiplayerState:
    """Set up an N-player FFA game (3-4 players).

    Parameters
    ----------
    decks : list of card-dict lists (one per player)
    commanders : optional commander names per player
    life : starting life (default 40 for EDH)
    rng : optional Random instance for deterministic tests
    """
    import random as _random

    if rng is None:
        rng = _random.Random()

    num = len(decks)
    if num < _MIN_PLAYERS or num > _MAX_PLAYERS:
        raise ValueError(
            f"Multiplayer requires {_MIN_PLAYERS}-" f"{_MAX_PLAYERS} players, got {num}"
        )

    if commanders is None:
        commanders = [None] * num

    players = [PlayerState(life=life) for _ in range(num)]
    game = GameState(
        players=players,
        turn=1,
        active_player=0,
        phase=Phase.MAIN1,
    )

    for idx in range(num):
        cards = build_deck(decks[idx], commanders[idx])
        deck_cards: list[CardInstance] = []
        for card in cards:
            if card.is_commander:
                game.players[idx].command_zone.append(card)
            else:
                deck_cards.append(card)
        rng.shuffle(deck_cards)
        game.players[idx].library = deck_cards

        # Draw 7
        p = game.players[idx]
        for _ in range(min(7, len(p.library))):
            drawn = p.library.pop(0)
            p.hand.append(drawn)

    _log(
        game,
        "mp_start",
        details=(f"{num}-player FFA initialized, " f"7 cards drawn each"),
    )

    return MultiplayerState(
        game=game,
        num_players=num,
        turn_order=list(range(num)),
    )


def advance_turn_mp(
    state: MultiplayerState,
) -> MultiplayerState:
    """Advance to the next alive player's turn.

    Skips eliminated players. Untaps permanents, draws a card.
    """
    game = state.game
    if state.game_over:
        return state

    # Find next alive player
    current = game.active_player
    alive = [i for i in state.turn_order if i not in state.eliminated]
    if len(alive) <= 1:
        return state

    # Rotate to next
    try:
        pos = alive.index(current)
        next_idx = alive[(pos + 1) % len(alive)]
    except ValueError:
        next_idx = alive[0]

    game.active_player = next_idx
    # Increment turn when we wrap back to first player
    if next_idx <= current or current in state.eliminated:
        game.turn += 1
    game.phase = Phase.MAIN1
    state.combat = None

    player = game.players[next_idx]

    # Untap all permanents
    for card in player.battlefield:
        card.tapped = False

    # Draw a card
    if player.library:
        card = player.library.pop(0)
        player.hand.append(card)
        _log(
            game,
            "next_turn",
            player=next_idx,
            card_name=card.name,
            card_id=card.instance_id,
            details=(f"Turn {game.turn}: P{next_idx} " f"untaps, draws {card.name}"),
        )
    else:
        _log(
            game,
            "next_turn",
            player=next_idx,
            details=(f"Turn {game.turn}: P{next_idx} " f"untaps, library empty"),
        )

    return state


def choose_defender(
    state: MultiplayerState,
    attacker_idx: int,
) -> int:
    """AI heuristic: choose which opponent to attack.

    Priority:
    1. If total power >= opponent life, finish them off
    2. Otherwise target highest board threat
    3. Life-based fallback: target lowest life
    """
    game = state.game
    attacker = game.players[attacker_idx]
    alive = [i for i in state.turn_order if i not in state.eliminated and i != attacker_idx]
    if not alive:
        return attacker_idx  # No valid target

    creatures = [c for c in attacker.battlefield if _is_creature(c) and not c.tapped]
    total_power = sum(_get_power(c) for c in creatures)

    # 1. Can we finish someone off?
    for opp in alive:
        if total_power >= game.players[opp].life:
            return opp

    # 2. Target highest board threat
    def _board_threat(idx: int) -> int:
        return sum(_get_power(c) for c in game.players[idx].battlefield if _is_creature(c))

    best_threat = max(alive, key=_board_threat)
    if _board_threat(best_threat) > 0:
        return best_threat

    # 3. Lowest life fallback
    return min(alive, key=lambda i: game.players[i].life)


def declare_attackers_mp(
    state: MultiplayerState,
    attacker_ids: list[str],
    defending_player: int,
) -> MultiplayerState:
    """Declare attackers targeting a specific opponent."""
    game = state.game
    active_idx = game.active_player
    active = game.players[active_idx]

    if defending_player in state.eliminated:
        raise ValueError(f"P{defending_player} is eliminated")
    if defending_player == active_idx:
        raise ValueError("Cannot attack yourself")

    if not attacker_ids:
        state.combat = MultiplayerCombat(
            attacker_player=active_idx,
            defending_player=defending_player,
        )
        game.phase = Phase.COMBAT_ATTACKERS
        return state

    valid_ids: list[str] = []
    for aid in attacker_ids:
        card = _find_on_battlefield(active, aid)
        if card is None:
            raise ValueError(f"Card {aid} not on active battlefield")
        if not _is_creature(card):
            raise ValueError(f"{card.name} ({aid}) is not a creature")
        if card.tapped:
            raise ValueError(f"{card.name} ({aid}) is already tapped")
        valid_ids.append(aid)

    # Tap attackers (vigilance skip)
    for aid in valid_ids:
        card = _find_on_battlefield(active, aid)
        if card and not _has_keyword(card, "vigilance"):
            card.tapped = True

    state.combat = MultiplayerCombat(
        attacker_player=active_idx,
        defending_player=defending_player,
        attackers=valid_ids,
    )
    game.phase = Phase.COMBAT_ATTACKERS

    names = [c.name for c in active.battlefield if c.instance_id in valid_ids]
    _log(
        game,
        "declare_attackers",
        player=active_idx,
        details=(f"P{active_idx} attacks P{defending_player}" f" with: {', '.join(names)}"),
    )
    return state


def declare_blockers_mp(
    state: MultiplayerState,
    blocker_assignments: dict[str, list[str]],
) -> MultiplayerState:
    """Assign blockers from the defending player.

    blocker_assignments: {attacker_id: [blocker_id, ...]}
    """
    if state.combat is None:
        raise ValueError("No combat — declare attackers first")

    game = state.game
    def_idx = state.combat.defending_player
    defender = game.players[def_idx]
    atk_idx = state.combat.attacker_player
    active = game.players[atk_idx]

    used: set[str] = set()

    for attacker_id, blocker_ids in blocker_assignments.items():
        if attacker_id not in state.combat.attackers:
            raise ValueError(f"{attacker_id} is not an attacker")

        attacker = _find_on_battlefield(active, attacker_id)

        for bid in blocker_ids:
            if bid in used:
                raise ValueError(f"Blocker {bid} already assigned")
            card = _find_on_battlefield(defender, bid)
            if card is None:
                raise ValueError(f"Blocker {bid} not on defender's " f"battlefield")
            if not _is_creature(card):
                raise ValueError(f"{card.name} ({bid}) is not a " f"creature")
            if card.tapped:
                raise ValueError(f"Blocker {card.name} ({bid}) " f"is tapped")
            # Flying check
            if attacker and _has_keyword(attacker, "flying"):
                can_block = _has_keyword(card, "flying") or _has_keyword(card, "reach")
                if not can_block:
                    raise ValueError(f"{card.name} cannot block " f"flying {attacker.name}")
            used.add(bid)

        # Menace check
        if attacker and _has_keyword(attacker, "menace") and len(blocker_ids) == 1:
            raise ValueError(f"{attacker.name} has menace — " f"needs 2+ blockers or none")

    state.combat.blockers = blocker_assignments
    game.phase = Phase.COMBAT_BLOCKERS

    block_count = sum(len(v) for v in blocker_assignments.values())
    _log(
        game,
        "declare_blockers",
        player=def_idx,
        details=f"P{def_idx} assigns {block_count} blocker(s)",
    )
    return state


def resolve_combat_mp(
    state: MultiplayerState,
) -> MultiplayerState:
    """Resolve combat damage between attacker and defender.

    Simplified two-phase combat (first strike then regular).
    After damage, checks if defender is eliminated.
    """
    if state.combat is None:
        raise ValueError("No combat to resolve")

    game = state.game
    combat = state.combat
    atk_idx = combat.attacker_player
    def_idx = combat.defending_player
    active = game.players[atk_idx]
    defender = game.players[def_idx]

    destroyed_atk: list[str] = []
    destroyed_def: list[str] = []

    for attacker_id in combat.attackers:
        attacker = _find_on_battlefield(active, attacker_id)
        if attacker is None:
            continue

        blocker_ids = combat.blockers.get(attacker_id, [])

        if blocker_ids:
            # Blocked — resolve creature combat
            blockers_alive: list[tuple[str, CardInstance]] = []
            for bid in blocker_ids:
                b = _find_on_battlefield(defender, bid)
                if b is not None:
                    blockers_alive.append((bid, b))

            if not blockers_alive:
                # All blockers removed before damage
                atk_pow = _get_power(attacker)
                _deal_player_damage(
                    game,
                    def_idx,
                    atk_pow,
                    attacker,
                    atk_idx,
                )
                continue

            atk_pow = _get_power(attacker)
            has_trample = _has_keyword(attacker, "trample")
            has_deathtouch = _has_keyword(
                attacker,
                "deathtouch",
            )
            has_lifelink = _has_keyword(
                attacker,
                "lifelink",
            )
            remaining = atk_pow
            lifelink_total = 0

            for bid, blocker in blockers_alive:
                if remaining <= 0:
                    break
                b_tough = _get_toughness(blocker)
                lethal = 1 if has_deathtouch else b_tough
                dmg = min(remaining, lethal)
                remaining -= dmg
                lifelink_total += dmg

                is_lethal = has_deathtouch or dmg >= b_tough
                if is_lethal and not _has_keyword(
                    blocker,
                    "indestructible",
                ):
                    destroyed_def.append(bid)

            # Trample excess
            if has_trample and remaining > 0:
                lifelink_total += remaining
                _deal_player_damage(
                    game,
                    def_idx,
                    remaining,
                    attacker,
                    atk_idx,
                )

            # Lifelink
            if has_lifelink and lifelink_total > 0:
                game.players[atk_idx].life += lifelink_total

            # Blockers damage attacker
            for bid, blocker in blockers_alive:
                b_pow = _get_power(blocker)
                b_deathtouch = _has_keyword(
                    blocker,
                    "deathtouch",
                )
                is_lethal = (b_deathtouch and b_pow > 0) or b_pow >= _get_toughness(attacker)
                if is_lethal and not _has_keyword(
                    attacker,
                    "indestructible",
                ):
                    if attacker_id not in destroyed_atk:
                        destroyed_atk.append(attacker_id)

                # Blocker lifelink
                if _has_keyword(blocker, "lifelink") and b_pow > 0:
                    game.players[def_idx].life += b_pow
        else:
            # Unblocked — damage to defending player
            atk_pow = _get_power(attacker)
            _deal_player_damage(
                game,
                def_idx,
                atk_pow,
                attacker,
                atk_idx,
            )
            if _has_keyword(attacker, "lifelink"):
                game.players[atk_idx].life += atk_pow

    # Destroy dead creatures
    for cid in destroyed_def:
        _destroy_creature(defender, cid, game, def_idx)
    for cid in destroyed_atk:
        _destroy_creature(active, cid, game, atk_idx)

    state.combat.damage_dealt = True
    state.combat = None
    game.phase = Phase.MAIN2

    # Check elimination
    _check_elimination(state, def_idx)

    return state


def check_win_condition_mp(
    state: MultiplayerState,
) -> MultiplayerState:
    """Check if only one player remains alive."""
    alive = [i for i in state.turn_order if i not in state.eliminated]
    if len(alive) == 1:
        state.winner = alive[0]
        state.game_over = True
        state.game.game_over = True
        state.game.winner = alive[0]
        _log(
            state.game,
            "game_over",
            player=alive[0],
            details=(f"P{alive[0]} wins! " f"Last player standing."),
        )
    elif len(alive) == 0:
        # Draw / no winner
        state.game_over = True
        state.game.game_over = True
    return state


def run_ai_multiplayer(
    decks: list[list[dict]],
    commanders: list[str | None] | None = None,
    max_turns: int = 40,
    difficulty: str = "basic",
    rng=None,
) -> MultiplayerResult:
    """Run a complete AI FFA game.

    Parameters
    ----------
    decks : one card-dict list per player (3-4)
    commanders : optional commander names
    max_turns : game-turn limit (full rotations)
    difficulty : AI difficulty level
    rng : optional deterministic RNG

    Returns
    -------
    MultiplayerResult with winner, stats, and plans.
    """
    state = initialize_multiplayer(
        decks,
        commanders,
        life=40,
        rng=rng,
    )
    ai = AIPlayer(difficulty=difficulty)
    num = state.num_players

    turn_plans: list[dict] = []
    elimination_order: list[int] = []
    kill_methods: list[str | None] = [None] * num

    max_half_turns = max_turns * num
    for _step in range(max_half_turns):
        if state.game_over:
            break

        active_idx = state.game.active_player
        if active_idx in state.eliminated:
            advance_turn_mp(state)
            continue

        current_turn = state.game.turn

        # AI plans land + spells
        decisions = ai.execute_duel_turn(
            state.game,
            active_idx,
        )

        # Record decisions
        decision_dicts: list[dict] = []
        for d in decisions:
            decision_dicts.append(
                {
                    "action": d.action,
                    "card_id": d.card_id,
                    "card_name": d.card_name,
                    "reasoning": d.reasoning,
                }
            )

        turn_plans.append(
            {
                "turn": current_turn,
                "player": active_idx,
                "decisions": decision_dicts,
            }
        )

        # Combat phase
        attack_ids = [d.card_id for d in decisions if d.action == "attack" and d.card_id]

        if attack_ids and not state.game_over:
            defender_idx = choose_defender(
                state,
                active_idx,
            )
            try:
                declare_attackers_mp(
                    state,
                    attack_ids,
                    defender_idx,
                )

                # Defender AI plans blocks
                blocker_map = ai.plan_blocks(
                    state.game,
                    defender_idx,
                    attack_ids,
                )
                if blocker_map:
                    try:
                        declare_blockers_mp(
                            state,
                            blocker_map,
                        )
                    except ValueError:
                        pass  # Invalid blocks, skip

                resolve_combat_mp(state)
            except ValueError:
                state.combat = None  # Reset on error

        # Check win after combat
        check_win_condition_mp(state)
        if state.game_over:
            break

        # Track new eliminations
        for idx in state.eliminated:
            if idx not in elimination_order:
                elimination_order.append(idx)
                kill_methods[idx] = _infer_kill(
                    state.game.players[idx],
                )

        # Check for decking
        p = state.game.players[active_idx]
        if not p.library and not p.hand:
            state.eliminated.add(active_idx)
            if active_idx not in elimination_order:
                elimination_order.append(active_idx)
                kill_methods[active_idx] = "decked"
            check_win_condition_mp(state)
            if state.game_over:
                break

        # Advance to next player
        advance_turn_mp(state)

    # Finalize
    winner = state.winner if state.winner is not None else -1
    if winner == -1:
        # Timeout — pick highest life among alive
        alive = [i for i in state.turn_order if i not in state.eliminated]
        if alive:
            winner = max(
                alive,
                key=lambda i: state.game.players[i].life,
            )
            kill_methods_final = list(kill_methods)
            for i in state.turn_order:
                if i != winner and i not in elimination_order:
                    elimination_order.append(i)
                    kill_methods_final[i] = "timeout"
            kill_methods = kill_methods_final

    return MultiplayerResult(
        winner=winner,
        num_players=num,
        total_turns=state.game.turn,
        elimination_order=elimination_order,
        final_life=[state.game.players[i].life for i in range(num)],
        kill_methods=kill_methods,
        turn_plans=turn_plans,
    )


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------


def _deal_player_damage(
    game: GameState,
    target_idx: int,
    damage: int,
    source: CardInstance,
    source_player_idx: int,
) -> None:
    """Deal combat damage to a player, track commander."""
    if damage <= 0:
        return

    player = game.players[target_idx]
    player.life -= damage

    _log(
        game,
        "combat_damage",
        player=target_idx,
        card_name=source.name,
        card_id=source.instance_id,
        details=(f"{source.name} deals {damage} dmg to " f"P{target_idx} (life: {player.life})"),
    )

    # Track commander damage
    if source.is_commander:
        cmd_key = source.name
        current = player.commander_damage.get(cmd_key, 0)
        player.commander_damage[cmd_key] = current + damage


def _check_elimination(
    state: MultiplayerState,
    player_idx: int,
) -> None:
    """Check if a player should be eliminated."""
    player = state.game.players[player_idx]

    # Life <= 0
    if player.life <= 0:
        state.eliminated.add(player_idx)
        _log(
            state.game,
            "eliminated",
            player=player_idx,
            details=(f"P{player_idx} eliminated " f"(life: {player.life})"),
        )
        return

    # Commander damage >= 21
    for cmd_key, dmg in player.commander_damage.items():
        if dmg >= 21:
            state.eliminated.add(player_idx)
            _log(
                state.game,
                "eliminated",
                player=player_idx,
                details=(f"P{player_idx} eliminated " f"({dmg} commander dmg from " f"{cmd_key})"),
            )
            return


def _infer_kill(player: PlayerState) -> str:
    """Infer how a player was eliminated."""
    if player.life <= 0:
        return "combat_damage"
    for _cmd, dmg in player.commander_damage.items():
        if dmg >= 21:
            return "commander_damage"
    if not player.library and not player.hand:
        return "decked"
    return "unknown"

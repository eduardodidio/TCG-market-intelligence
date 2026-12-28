"""AI vs AI arena mode with play-by-play generation.

Runs a complete duel between two AI-controlled decks and produces
a human-readable play-by-play log. Pure Python — no DB, no FastAPI.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.decks.ai_player import AIDecision, AIPlayer
from src.decks.duel_engine import (
    DuelState,
    _is_creature,
    advance_turn,
    check_win_condition,
    declare_attackers,
    declare_blockers,
    initialize_duel,
    resolve_combat,
)

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class PlayByPlayEntry:
    """A single play-by-play entry for display."""

    turn: int
    player: int  # 0 or 1
    player_name: str
    phase: str
    description: str
    decisions: list[AIDecision] = field(default_factory=list)


@dataclass
class DuelResult:
    """Result of an AI vs AI duel."""

    winner: int  # 0 or 1
    turns: int
    final_life: list[int]
    kill_method: str  # combat_damage, commander_damage, decked, timeout
    action_log: list[dict] = field(default_factory=list)
    turn_plans: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Core duel runner
# ---------------------------------------------------------------------------


def run_ai_duel(
    deck_a: list[dict],
    deck_b: list[dict],
    commander_a: str | None = None,
    commander_b: str | None = None,
    max_turns: int = 30,
    difficulty: str = "basic",
    rng=None,
) -> DuelResult:
    """Run a complete AI vs AI duel. Returns result with full log."""
    duel = initialize_duel(deck_a, deck_b, commander_a, commander_b, rng=rng)
    ai = AIPlayer(difficulty=difficulty)

    turn_plans: list[dict] = []
    max_half_turns = max_turns * 2

    for _half_turn in range(max_half_turns):
        if duel.game_over:
            break

        active_idx = duel.game.active_player
        current_turn = duel.game.turn

        # AI plans and executes main phase (land + spells)
        decisions = ai.execute_duel_turn(duel.game, active_idx)

        decision_dicts: list[dict] = []
        for d in decisions:
            decision_dict: dict = {
                "action": d.action,
                "card_id": d.card_id,
                "card_name": d.card_name,
                "reasoning": d.reasoning,
            }
            # Include keywords for attack decisions so play-by-play can show them
            if d.action == "attack" and d.card_id:
                card = next(
                    (
                        c
                        for c in duel.game.players[active_idx].battlefield
                        if c.instance_id == d.card_id
                    ),
                    None,
                )
                if card and card.keywords:
                    decision_dict["keywords"] = sorted(card.keywords)
            decision_dicts.append(decision_dict)

        turn_plans.append(
            {
                "turn": current_turn,
                "player": active_idx,
                "decisions": decision_dicts,
            }
        )

        # Extract attack decisions
        attack_ids = [d.card_id for d in decisions if d.action == "attack" and d.card_id]

        if attack_ids and not duel.game_over:
            try:
                declare_attackers(duel, attack_ids)

                # Defending AI plans blocks
                defending_idx = 1 - active_idx
                blocker_assignments = ai.plan_blocks(duel.game, defending_idx, attack_ids)
                if blocker_assignments:
                    try:
                        declare_blockers(duel, blocker_assignments)
                    except ValueError:
                        pass  # Invalid blocks — skip

                resolve_combat(duel)
            except ValueError:
                pass  # Invalid attackers — skip combat

        # Check win condition
        check_win_condition(duel)
        if duel.game_over:
            break

        # Check for decking (empty library)
        active_player = duel.game.players[active_idx]
        if not active_player.library and not active_player.hand:
            duel.game_over = True
            duel.winner = 1 - active_idx
            break

        # Advance to next player's turn
        advance_turn(duel)

    # Determine result
    winner, kill_method = _determine_winner(duel, max_turns)

    action_log = [rec.to_dict() for rec in duel.game.action_log]

    return DuelResult(
        winner=winner,
        turns=duel.game.turn,
        final_life=[p.life for p in duel.game.players],
        kill_method=kill_method,
        action_log=action_log,
        turn_plans=turn_plans,
    )


def _determine_winner(duel: DuelState, max_turns: int) -> tuple[int, str]:
    """Determine the winner and kill method from duel state."""
    if duel.game_over and duel.winner is not None:
        # Check how the game ended
        loser = 1 - duel.winner
        loser_state = duel.game.players[loser]

        if loser_state.life <= 0:
            # Check if commander damage caused it
            for _cmd_key, dmg in loser_state.commander_damage.items():
                if dmg >= 21:
                    return duel.winner, "commander_damage"
            return duel.winner, "combat_damage"

        # Decked out
        if not loser_state.library and not loser_state.hand:
            return duel.winner, "decked"

        return duel.winner, "combat_damage"

    # Timeout — tiebreak by life, then creature count
    p0 = duel.game.players[0]
    p1 = duel.game.players[1]

    if p0.life != p1.life:
        winner = 0 if p0.life > p1.life else 1
    else:
        c0 = sum(1 for c in p0.battlefield if _is_creature(c))
        c1 = sum(1 for c in p1.battlefield if _is_creature(c))
        winner = 0 if c0 >= c1 else 1

    return winner, "timeout"


# ---------------------------------------------------------------------------
# Play-by-play generation
# ---------------------------------------------------------------------------


def generate_play_by_play(
    turn_plans: list[dict],
    deck_names: list[str],
) -> list[PlayByPlayEntry]:
    """Convert turn plans into human-readable play-by-play entries."""
    entries: list[PlayByPlayEntry] = []

    for plan in turn_plans:
        turn = plan["turn"]
        player = plan["player"]
        decisions = plan.get("decisions", [])
        player_name = deck_names[player] if player < len(deck_names) else f"Player {player}"

        if not decisions:
            entries.append(
                PlayByPlayEntry(
                    turn=turn,
                    player=player,
                    player_name=player_name,
                    phase="main",
                    description="No actions taken.",
                    decisions=[],
                )
            )
            continue

        # Group actions by type
        lands: list[str] = []
        casts: list[str] = []
        attacks: list[str] = []

        ai_decisions: list[AIDecision] = []

        for d in decisions:
            action = d.get("action", "") if isinstance(d, dict) else d.action
            card_name = d.get("card_name", "") if isinstance(d, dict) else d.card_name
            reasoning = d.get("reasoning", "") if isinstance(d, dict) else d.reasoning

            ai_dec = AIDecision(
                action=action,
                card_name=card_name,
                reasoning=reasoning,
            )
            ai_decisions.append(ai_dec)

            if action == "play_land" and card_name:
                lands.append(f"Played {card_name}")
            elif action == "cast" and card_name:
                casts.append(f"Cast {card_name}")
            elif action == "attack" and card_name:
                kws = d.get("keywords", []) if isinstance(d, dict) else []
                if kws:
                    attacks.append(f"{card_name} ({', '.join(kws)})")
                else:
                    attacks.append(card_name)

        parts: list[str] = []
        parts.extend(lands)
        parts.extend(casts)
        if attacks:
            parts.append(f"Attacked with {', '.join(attacks)}")

        description = ". ".join(parts) + "." if parts else "No actions taken."

        entries.append(
            PlayByPlayEntry(
                turn=turn,
                player=player,
                player_name=player_name,
                phase="main",
                description=description,
                decisions=ai_decisions,
            )
        )

    return entries


# ---------------------------------------------------------------------------
# Game summary report (T09)
# ---------------------------------------------------------------------------


@dataclass
class PlayerGameStats:
    """Per-player aggregate statistics for a completed game."""

    deck_name: str
    total_spells_cast: int = 0
    total_lands_played: int = 0
    total_damage_dealt: int = 0
    total_damage_taken: int = 0
    creatures_played: int = 0
    creatures_lost: int = 0
    removal_used: int = 0
    ramp_played: int = 0
    commander_casts: int = 0
    mana_efficiency: float = 0.0


@dataclass
class KeyTurn:
    """A notable moment during the game."""

    turn: int
    player: int
    description: str
    impact: str  # "high" | "medium" | "low"
    board_shift: float = 0.0  # positive = good for that player


@dataclass
class GameSummary:
    """Post-game summary with stats, key turns and tempo analysis."""

    winner: int
    winner_deck: str
    total_turns: int
    kill_method: str
    player_stats: list[PlayerGameStats] = field(default_factory=list)
    key_turns: list[KeyTurn] = field(default_factory=list)
    tempo_advantage: list[int] = field(default_factory=list)


def generate_summary(
    result: DuelResult,
    deck_names: list[str],
) -> GameSummary:
    """Analyze a completed DuelResult and produce a GameSummary."""

    num_players = 2
    stats = [
        PlayerGameStats(deck_name=deck_names[i] if i < len(deck_names) else f"Player {i}")
        for i in range(num_players)
    ]
    key_turns: list[KeyTurn] = []

    # Per-turn spell counts for tempo analysis
    turn_spell_counts: dict[int, list[int]] = {}  # turn -> [p0_spells, p1_spells]

    # --- Analyze turn_plans (AI decisions) ---
    for plan in result.turn_plans:
        turn = plan.get("turn", 0)
        player = plan.get("player", 0)
        if player < 0 or player >= num_players:
            continue
        decisions = plan.get("decisions", [])

        spell_count = 0
        for d in decisions:
            action = d.get("action", "") if isinstance(d, dict) else getattr(d, "action", "")
            card_name = (
                d.get("card_name", "") if isinstance(d, dict) else getattr(d, "card_name", "")
            )

            if action == "play_land":
                stats[player].total_lands_played += 1
            elif action == "cast":
                stats[player].total_spells_cast += 1
                spell_count += 1

                name_lower = (card_name or "").lower()

                # Detect creature casts
                # Heuristic: if the card name doesn't suggest non-creature, count it
                # We rely on action_log for more precise type detection below
                # but count all casts for now as a baseline

                # Detect commander cast
                if _is_commander_name(card_name, deck_names, player):
                    stats[player].commander_casts += 1
                    key_turns.append(
                        KeyTurn(
                            turn=turn,
                            player=player,
                            description=f"Cast commander {card_name}",
                            impact="high",
                            board_shift=3.0,
                        )
                    )

                # Detect ramp on early turns
                if turn <= 3 and _is_ramp_name(name_lower):
                    stats[player].ramp_played += 1
                    key_turns.append(
                        KeyTurn(
                            turn=turn,
                            player=player,
                            description=f"Early ramp: {card_name}",
                            impact="medium",
                            board_shift=1.5,
                        )
                    )
            elif action == "attack":
                pass  # Attacks are tracked via action_log combat_damage

        if turn not in turn_spell_counts:
            turn_spell_counts[turn] = [0, 0]
        turn_spell_counts[turn][player] += spell_count

    # --- Analyze action_log for damage, creatures, removal ---
    life_by_turn: dict[int, list[int]] = {}  # turn -> [p0_life_delta, p1_life_delta]

    for entry in result.action_log:
        action_type = entry.get("action_type", "")
        player = entry.get("player", 0)
        turn = entry.get("turn", 0)
        card_name = entry.get("card_name", "")
        details = entry.get("details", "")
        target_zone = entry.get("target_zone", "")
        source_zone = entry.get("source_zone", "")

        if player < 0 or player >= num_players:
            continue

        if action_type == "combat_damage":
            # Parse damage from details like "5 damage to Player 1"
            dmg = _parse_damage(details)
            if dmg > 0:
                target_player = 1 - player  # damage dealt TO opponent
                stats[player].total_damage_dealt += dmg
                stats[target_player].total_damage_taken += dmg

                if turn not in life_by_turn:
                    life_by_turn[turn] = [0, 0]
                life_by_turn[turn][target_player] -= dmg

                if dmg >= 5:
                    key_turns.append(
                        KeyTurn(
                            turn=turn,
                            player=player,
                            description=f"Big swing: {dmg} combat damage",
                            impact="high",
                            board_shift=float(dmg) / 5.0,
                        )
                    )

        elif action_type == "cast":
            type_line = entry.get("type_line", "")
            if type_line and "creature" in type_line.lower():
                stats[player].creatures_played += 1

        elif action_type == "move" or action_type == "destroy":
            # Creature moved to graveyard = creature lost
            if target_zone == "graveyard" and source_zone == "battlefield":
                stats[player].creatures_lost += 1

        elif action_type == "removal" or (action_type == "cast" and "destroy" in details.lower()):
            stats[player].removal_used += 1

    # Detect lethal turn
    key_turns.append(
        KeyTurn(
            turn=result.turns,
            player=result.winner,
            description=f"Lethal! {result.kill_method.replace('_', ' ')}",
            impact="high",
            board_shift=5.0,
        )
    )

    # --- Mana efficiency (approximation) ---
    for i in range(num_players):
        total_land_turns = max(stats[i].total_lands_played, 1)
        total_spells = stats[i].total_spells_cast
        # Rough proxy: spells cast / lands played
        stats[i].mana_efficiency = round(total_spells / total_land_turns, 2)

    # --- Tempo advantage per turn ---
    max_turn = result.turns
    tempo: list[int] = []
    for t in range(1, max_turn + 1):
        counts = turn_spell_counts.get(t, [0, 0])
        # Player with more spells cast that turn has tempo
        if counts[0] >= counts[1]:
            tempo.append(0)
        else:
            tempo.append(1)

    # Sort key turns by turn number
    key_turns.sort(key=lambda kt: (kt.turn, -_impact_rank(kt.impact)))

    winner_deck = deck_names[result.winner] if result.winner < len(deck_names) else "Unknown"

    return GameSummary(
        winner=result.winner,
        winner_deck=winner_deck,
        total_turns=result.turns,
        kill_method=result.kill_method,
        player_stats=stats,
        key_turns=key_turns,
        tempo_advantage=tempo,
    )


def _impact_rank(impact: str) -> int:
    """Rank impact levels for sorting (higher = more important)."""
    return {"high": 3, "medium": 2, "low": 1}.get(impact, 0)


def _parse_damage(details: str) -> int:
    """Extract numeric damage from a details string like '5 damage to Player 1'."""
    import re

    match = re.search(r"(\d+)\s+damage", details)
    return int(match.group(1)) if match else 0


def _is_commander_name(card_name: str | None, deck_names: list[str], player: int) -> bool:
    """Heuristic: check if card name appears in the deck name (commander decks)."""
    if not card_name:
        return False
    # Simple heuristic — the commander's name often appears in deck name
    if player < len(deck_names):
        deck = deck_names[player].lower()
        if card_name.lower() in deck:
            return True
    return False


def _is_ramp_name(name_lower: str) -> bool:
    """Heuristic: check if card name suggests a ramp spell."""
    ramp_keywords = [
        "sol ring",
        "mana crypt",
        "signet",
        "talisman",
        "cultivate",
        "kodama",
        "farseek",
        "rampant growth",
        "nature's lore",
        "three visits",
        "arcane signet",
        "mind stone",
        "fellwar stone",
        "mana vault",
        "jeweled lotus",
        "chrome mox",
        "mox diamond",
    ]
    return any(kw in name_lower for kw in ramp_keywords)


# ---------------------------------------------------------------------------
# Trigger enrichment for play-by-play (F216 T12)
# ---------------------------------------------------------------------------


def enrich_play_by_play_with_triggers(
    entries: list[PlayByPlayEntry],
    action_log: list[dict],
) -> list[PlayByPlayEntry]:
    """Append trigger event descriptions to play-by-play entries.

    Scans action_log for "trigger" action_type entries and adds
    them to the matching turn's play-by-play description.
    """
    # Build trigger map: turn -> list of trigger descriptions
    trigger_map: dict[int, list[str]] = {}
    for entry in action_log:
        if entry.get("action_type") != "trigger":
            continue
        turn = entry.get("turn", 0)
        card_name = entry.get("card_name", "")
        details = entry.get("details", "")
        desc = f"Trigger: {card_name} — {details}" if card_name else details
        trigger_map.setdefault(turn, []).append(desc)

    for pbp in entries:
        triggers = trigger_map.get(pbp.turn, [])
        if triggers:
            suffix = ". ".join(triggers)
            if pbp.description.endswith("."):
                pbp.description = f"{pbp.description} {suffix}."
            else:
                pbp.description = f"{pbp.description}. {suffix}."

    return entries


# ---------------------------------------------------------------------------
# Multiplayer play-by-play (F216 T12)
# ---------------------------------------------------------------------------


def generate_multiplayer_play_by_play(
    turn_plans: list[dict],
    deck_names: list[str],
    elimination_order: list[int] | None = None,
) -> list[PlayByPlayEntry]:
    """Generate play-by-play for multiplayer FFA games.

    Similar to 2-player version but includes multi-player context.
    """
    entries = generate_play_by_play(turn_plans, deck_names)

    # Append elimination events
    if elimination_order:
        for idx, player_idx in enumerate(elimination_order):
            name = (
                deck_names[player_idx] if player_idx < len(deck_names) else f"Player {player_idx}"
            )
            is_last = idx == len(elimination_order) - 1
            if not is_last:
                entries.append(
                    PlayByPlayEntry(
                        turn=0,
                        player=player_idx,
                        player_name=name,
                        phase="elimination",
                        description=f"{name} eliminated! (#{idx + 1})",
                    )
                )

    return entries


def generate_multiplayer_summary(
    winner: int,
    num_players: int,
    total_turns: int,
    final_life: list[int],
    kill_methods: list[str | None],
    elimination_order: list[int],
    turn_plans: list[dict],
    deck_names: list[str],
) -> GameSummary:
    """Generate post-game summary for multiplayer FFA."""
    stats: list[PlayerGameStats] = []
    for i in range(num_players):
        name = deck_names[i] if i < len(deck_names) else f"P{i}"
        ps = PlayerGameStats(deck_name=name)

        for plan in turn_plans:
            if plan.get("player") != i:
                continue
            for d in plan.get("decisions", []):
                action = d.get("action", "")
                if action == "play_land":
                    ps.total_lands_played += 1
                elif action == "cast":
                    ps.total_spells_cast += 1

        stats.append(ps)

    # Key turns: eliminations
    key_turns: list[KeyTurn] = []
    for idx, player_idx in enumerate(elimination_order):
        name = deck_names[player_idx] if player_idx < len(deck_names) else f"P{player_idx}"
        km = kill_methods[player_idx] if player_idx < len(kill_methods) else None
        key_turns.append(
            KeyTurn(
                turn=total_turns,
                player=player_idx,
                description=f"{name} eliminated ({km or 'unknown'})",
                impact="high",
                board_shift=-5.0,
            )
        )

    winner_deck = deck_names[winner] if winner < len(deck_names) else "Unknown"
    winner_km = "last_standing"

    return GameSummary(
        winner=winner,
        winner_deck=winner_deck,
        total_turns=total_turns,
        kill_method=winner_km,
        player_stats=stats,
        key_turns=key_turns,
        tempo_advantage=[],
    )

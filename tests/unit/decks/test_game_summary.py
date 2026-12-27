"""Tests for game summary generation (F214-T09)."""

from __future__ import annotations

from src.decks.arena import (
    DuelResult,
    GameSummary,
    PlayerGameStats,
    generate_summary,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(
    winner: int = 0,
    turns: int = 8,
    kill_method: str = "combat_damage",
    turn_plans: list[dict] | None = None,
    action_log: list[dict] | None = None,
) -> DuelResult:
    """Build a minimal DuelResult for testing."""
    return DuelResult(
        winner=winner,
        turns=turns,
        final_life=[20, 0] if winner == 0 else [0, 20],
        kill_method=kill_method,
        action_log=action_log or [],
        turn_plans=turn_plans or [],
    )


def _deck_names() -> list[str]:
    return ["Lathliss Dragon Deck", "Atraxa Counters"]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGenerateSummary:
    """generate_summary returns a valid GameSummary."""

    def test_basic_summary_structure(self):
        result = _make_result()
        summary = generate_summary(result, _deck_names())

        assert isinstance(summary, GameSummary)
        assert summary.winner == 0
        assert summary.winner_deck == "Lathliss Dragon Deck"
        assert summary.total_turns == 8
        assert summary.kill_method == "combat_damage"
        assert len(summary.player_stats) == 2
        assert isinstance(summary.player_stats[0], PlayerGameStats)
        assert isinstance(summary.player_stats[1], PlayerGameStats)

    def test_player_stats_spell_and_land_counts(self):
        """Spell and land counts are extracted from turn_plans."""
        plans = [
            {
                "turn": 1,
                "player": 0,
                "decisions": [
                    {"action": "play_land", "card_name": "Mountain", "reasoning": ""},
                    {"action": "cast", "card_name": "Lightning Bolt", "reasoning": ""},
                ],
            },
            {
                "turn": 1,
                "player": 1,
                "decisions": [
                    {"action": "play_land", "card_name": "Forest", "reasoning": ""},
                ],
            },
            {
                "turn": 2,
                "player": 0,
                "decisions": [
                    {"action": "play_land", "card_name": "Mountain", "reasoning": ""},
                    {"action": "cast", "card_name": "Dragon Egg", "reasoning": ""},
                    {"action": "cast", "card_name": "Shock", "reasoning": ""},
                ],
            },
        ]
        result = _make_result(turn_plans=plans)
        summary = generate_summary(result, _deck_names())

        p0 = summary.player_stats[0]
        p1 = summary.player_stats[1]

        assert p0.total_lands_played == 2
        assert p0.total_spells_cast == 3
        assert p1.total_lands_played == 1
        assert p1.total_spells_cast == 0

    def test_key_turn_commander_cast(self):
        """Commander cast is detected as a key turn."""
        plans = [
            {
                "turn": 5,
                "player": 0,
                "decisions": [
                    {"action": "cast", "card_name": "Lathliss", "reasoning": ""},
                ],
            },
        ]
        result = _make_result(turn_plans=plans)
        summary = generate_summary(result, _deck_names())

        commander_turns = [kt for kt in summary.key_turns if "commander" in kt.description.lower()]
        assert len(commander_turns) >= 1
        assert commander_turns[0].impact == "high"
        assert commander_turns[0].turn == 5

    def test_key_turn_big_damage(self):
        """Big combat damage (>= 5) is detected as a key turn."""
        action_log = [
            {
                "action_type": "combat_damage",
                "player": 0,
                "card_name": "Dragon",
                "card_id": "abc",
                "source_zone": None,
                "target_zone": None,
                "details": "7 damage to Player 1",
                "turn": 4,
                "phase": "combat_damage",
            },
        ]
        result = _make_result(action_log=action_log)
        summary = generate_summary(result, _deck_names())

        big_swings = [kt for kt in summary.key_turns if "Big swing" in kt.description]
        assert len(big_swings) >= 1
        assert big_swings[0].impact == "high"
        assert big_swings[0].turn == 4

    def test_key_turn_lethal_always_present(self):
        """Lethal turn is always included in key turns."""
        result = _make_result(turns=10, kill_method="combat_damage")
        summary = generate_summary(result, _deck_names())

        lethal = [kt for kt in summary.key_turns if "Lethal" in kt.description]
        assert len(lethal) == 1
        assert lethal[0].turn == 10
        assert lethal[0].impact == "high"

    def test_tempo_advantage_length_equals_turns(self):
        """Tempo array has one entry per turn."""
        plans = [
            {
                "turn": 1,
                "player": 0,
                "decisions": [
                    {"action": "cast", "card_name": "Bolt", "reasoning": ""},
                ],
            },
            {"turn": 1, "player": 1, "decisions": []},
            {"turn": 2, "player": 0, "decisions": []},
            {
                "turn": 2,
                "player": 1,
                "decisions": [
                    {"action": "cast", "card_name": "Ramp", "reasoning": ""},
                    {"action": "cast", "card_name": "Bear", "reasoning": ""},
                ],
            },
            {"turn": 3, "player": 0, "decisions": []},
            {"turn": 3, "player": 1, "decisions": []},
        ]
        result = _make_result(turns=3, turn_plans=plans)
        summary = generate_summary(result, _deck_names())

        assert len(summary.tempo_advantage) == 3
        # Turn 1: p0 has 1 spell, p1 has 0 -> p0 (0)
        assert summary.tempo_advantage[0] == 0
        # Turn 2: p0 has 0, p1 has 2 -> p1 (1)
        assert summary.tempo_advantage[1] == 1
        # Turn 3: both 0 -> p0 (tie goes to 0)
        assert summary.tempo_advantage[2] == 0

    def test_damage_stats_from_action_log(self):
        """Damage dealt / taken is correctly attributed from action_log."""
        action_log = [
            {
                "action_type": "combat_damage",
                "player": 0,
                "card_name": "Dragon",
                "card_id": "d1",
                "source_zone": None,
                "target_zone": None,
                "details": "3 damage to Player 1",
                "turn": 2,
                "phase": "combat_damage",
            },
            {
                "action_type": "combat_damage",
                "player": 1,
                "card_name": "Bear",
                "card_id": "b1",
                "source_zone": None,
                "target_zone": None,
                "details": "2 damage to Player 0",
                "turn": 3,
                "phase": "combat_damage",
            },
        ]
        result = _make_result(turns=5, action_log=action_log)
        summary = generate_summary(result, _deck_names())

        p0 = summary.player_stats[0]
        p1 = summary.player_stats[1]

        assert p0.total_damage_dealt == 3
        assert p0.total_damage_taken == 2
        assert p1.total_damage_dealt == 2
        assert p1.total_damage_taken == 3

    def test_early_ramp_detected(self):
        """Ramp spells on turns 1-3 produce key turns."""
        plans = [
            {
                "turn": 2,
                "player": 0,
                "decisions": [
                    {"action": "cast", "card_name": "Sol Ring", "reasoning": ""},
                ],
            },
        ]
        result = _make_result(turn_plans=plans)
        summary = generate_summary(result, _deck_names())

        ramp_turns = [kt for kt in summary.key_turns if "ramp" in kt.description.lower()]
        assert len(ramp_turns) >= 1
        assert ramp_turns[0].impact == "medium"

        # Also check player ramp stat
        assert summary.player_stats[0].ramp_played >= 1

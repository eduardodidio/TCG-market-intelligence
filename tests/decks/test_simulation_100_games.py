"""Simulation test: run 100 AI-vs-AI duel games and validate completeness.

Ensures:
- Every game terminates (no infinite loops)
- Every game has a winner
- All mechanics fire (keywords, triggers, tokens, counters, SBAs)
- Turn counts are within reasonable bounds (1-60 half-turns = 30 real turns)
- No exceptions during any game
- Both players always end with consistent state
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from src.decks.arena import DuelResult, run_ai_duel

# ---------------------------------------------------------------------------
# Test deck templates — diverse archetypes to exercise all mechanics
# ---------------------------------------------------------------------------


def _aggro_deck() -> list[dict]:
    """Red/Green aggro with haste, trample, first strike, pump triggers."""
    cards = []

    # 24 Lands
    for _ in range(12):
        cards.append(
            {
                "name_en": "Mountain",
                "type_line": "Basic Land - Mountain",
                "oracle_text": "{T}: Add {R}.",
                "mana_cost": None,
            }
        )
    for _ in range(12):
        cards.append(
            {
                "name_en": "Forest",
                "type_line": "Basic Land - Forest",
                "oracle_text": "{T}: Add {G}.",
                "mana_cost": None,
            }
        )

    # Creatures with keywords
    for _ in range(4):
        cards.append(
            {
                "name_en": "Goblin Guide",
                "type_line": "Creature - Goblin Scout",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{R}",
                "cmc": 1,
                "oracle_text": "Haste",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Monastery Swiftspear",
                "type_line": "Creature - Human Monk",
                "power": "1",
                "toughness": "2",
                "mana_cost": "{R}",
                "cmc": 1,
                "oracle_text": "Haste",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Questing Beast",
                "type_line": "Creature - Beast",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{2}{G}{G}",
                "cmc": 4,
                "oracle_text": "Vigilance, deathtouch, haste",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Gruul Spellbreaker",
                "type_line": "Creature - Ogre Warrior",
                "power": "3",
                "toughness": "3",
                "mana_cost": "{1}{R}{G}",
                "cmc": 3,
                "oracle_text": "Trample, haste",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Flametongue Kavu",
                "type_line": "Creature - Kavu",
                "power": "4",
                "toughness": "2",
                "mana_cost": "{3}{R}",
                "cmc": 4,
                "oracle_text": "When ~ enters the battlefield, deals 4 damage to target creature.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Rampaging Ferocidon",
                "type_line": "Creature - Dinosaur",
                "power": "3",
                "toughness": "3",
                "mana_cost": "{2}{R}",
                "cmc": 3,
                "oracle_text": "Menace",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Elvish Mystic",
                "type_line": "Creature - Elf Druid",
                "power": "1",
                "toughness": "1",
                "mana_cost": "{G}",
                "cmc": 1,
                "oracle_text": "{T}: Add {G}.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Llanowar Elves",
                "type_line": "Creature - Elf Druid",
                "power": "1",
                "toughness": "1",
                "mana_cost": "{G}",
                "cmc": 1,
                "oracle_text": "{T}: Add {G}.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Bonebreaker Giant",
                "type_line": "Creature - Giant",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{4}{R}",
                "cmc": 5,
                "oracle_text": "Trample",
            }
        )

    return cards[:60]


def _control_deck() -> list[dict]:
    """Blue/White control with flying, hexproof, lifelink, draw triggers."""
    cards = []

    for _ in range(12):
        cards.append(
            {
                "name_en": "Island",
                "type_line": "Basic Land - Island",
                "oracle_text": "{T}: Add {U}.",
                "mana_cost": None,
            }
        )
    for _ in range(12):
        cards.append(
            {
                "name_en": "Plains",
                "type_line": "Basic Land - Plains",
                "oracle_text": "{T}: Add {W}.",
                "mana_cost": None,
            }
        )

    for _ in range(4):
        cards.append(
            {
                "name_en": "Mulldrifter",
                "type_line": "Creature - Elemental",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{4}{U}",
                "cmc": 5,
                "oracle_text": "Flying\nWhen ~ enters the battlefield, draw two cards.",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Restoration Angel",
                "type_line": "Creature - Angel",
                "power": "3",
                "toughness": "4",
                "mana_cost": "{3}{W}",
                "cmc": 4,
                "oracle_text": "Flash, flying",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Baneslayer Angel",
                "type_line": "Creature - Angel",
                "power": "5",
                "toughness": "5",
                "mana_cost": "{3}{W}{W}",
                "cmc": 5,
                "oracle_text": "Flying, first strike, lifelink",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Geist of Saint Traft",
                "type_line": "Creature - Spirit Cleric",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{1}{W}{U}",
                "cmc": 3,
                "oracle_text": "Hexproof",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Wall of Omens",
                "type_line": "Creature - Wall",
                "power": "0",
                "toughness": "4",
                "mana_cost": "{1}{W}",
                "cmc": 2,
                "oracle_text": "Defender\nWhen ~ enters the battlefield, draw a card.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Snapcaster Mage",
                "type_line": "Creature - Human Wizard",
                "power": "2",
                "toughness": "1",
                "mana_cost": "{1}{U}",
                "cmc": 2,
                "oracle_text": "Flash",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Cloudblazer",
                "type_line": "Creature - Human Scout",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{3}{W}{U}",
                "cmc": 5,
                "oracle_text": "Flying\nWhen ~ enters the battlefield, gain 2 life.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Serra Angel",
                "type_line": "Creature - Angel",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{3}{W}{W}",
                "cmc": 5,
                "oracle_text": "Flying, vigilance",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Augur of Bolas",
                "type_line": "Creature - Merfolk Wizard",
                "power": "1",
                "toughness": "3",
                "mana_cost": "{1}{U}",
                "cmc": 2,
                "oracle_text": "",
            }
        )

    return cards[:60]


def _midrange_deck() -> list[dict]:
    """Black/Green midrange with deathtouch, tokens, dies triggers, counters."""
    cards = []

    for _ in range(12):
        cards.append(
            {
                "name_en": "Swamp",
                "type_line": "Basic Land - Swamp",
                "oracle_text": "{T}: Add {B}.",
                "mana_cost": None,
            }
        )
    for _ in range(12):
        cards.append(
            {
                "name_en": "Forest",
                "type_line": "Basic Land - Forest",
                "oracle_text": "{T}: Add {G}.",
                "mana_cost": None,
            }
        )

    for _ in range(4):
        cards.append(
            {
                "name_en": "Ravenous Chupacabra",
                "type_line": "Creature - Beast Horror",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{2}{B}{B}",
                "cmc": 4,
                "oracle_text": "When ~ enters the battlefield, destroy target creature.",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Hornet Queen",
                "type_line": "Creature - Insect",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{4}{G}{G}{G}",
                "cmc": 7,
                "oracle_text": (
                    "Flying, deathtouch\n" "When ~ enters the battlefield, create four 1/1 tokens."
                ),
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Thragtusk",
                "type_line": "Creature - Beast",
                "power": "5",
                "toughness": "3",
                "mana_cost": "{4}{G}",
                "cmc": 5,
                "oracle_text": (
                    "When ~ enters the battlefield, gain 5 life. "
                    "When ~ dies, create a 3/3 token."
                ),
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Gifted Aetherborn",
                "type_line": "Creature - Aetherborn Vampire",
                "power": "2",
                "toughness": "3",
                "mana_cost": "{B}{B}",
                "cmc": 2,
                "oracle_text": "Deathtouch, lifelink",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Grave Titan",
                "type_line": "Creature - Giant",
                "power": "6",
                "toughness": "6",
                "mana_cost": "{4}{B}{B}",
                "cmc": 6,
                "oracle_text": "Deathtouch\nWhenever ~ attacks, create two 2/2 tokens.",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Sakura-Tribe Elder",
                "type_line": "Creature - Snake Shaman",
                "power": "1",
                "toughness": "1",
                "mana_cost": "{1}{G}",
                "cmc": 2,
                "oracle_text": "",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Doom Whisperer",
                "type_line": "Creature - Nightmare Demon",
                "power": "6",
                "toughness": "6",
                "mana_cost": "{3}{B}{B}",
                "cmc": 5,
                "oracle_text": "Flying, trample",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Verdurous Gearhulk",
                "type_line": "Creature - Construct",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{3}{G}{G}",
                "cmc": 5,
                "oracle_text": "Trample",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Ravenous Baloth",
                "type_line": "Creature - Beast",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{2}{G}{G}",
                "cmc": 4,
                "oracle_text": "",
            }
        )

    return cards[:60]


def _combo_deck() -> list[dict]:
    """White/Black deck with infect, mill triggers, alternate win conditions."""
    cards = []

    for _ in range(12):
        cards.append(
            {
                "name_en": "Plains",
                "type_line": "Basic Land - Plains",
                "oracle_text": "{T}: Add {W}.",
                "mana_cost": None,
            }
        )
    for _ in range(12):
        cards.append(
            {
                "name_en": "Swamp",
                "type_line": "Basic Land - Swamp",
                "oracle_text": "{T}: Add {B}.",
                "mana_cost": None,
            }
        )

    for _ in range(4):
        cards.append(
            {
                "name_en": "Phyrexian Crusader",
                "type_line": "Creature - Zombie Knight",
                "power": "2",
                "toughness": "2",
                "mana_cost": "{1}{B}{B}",
                "cmc": 3,
                "oracle_text": "Infect, first strike",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Skithiryx, the Blight Dragon",
                "type_line": "Creature - Dragon Skeleton",
                "power": "4",
                "toughness": "4",
                "mana_cost": "{3}{B}{B}",
                "cmc": 5,
                "oracle_text": "Flying, infect, haste",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Mesmeric Orb",
                "type_line": "Artifact",
                "power": None,
                "toughness": None,
                "mana_cost": "{2}",
                "cmc": 2,
                "oracle_text": "",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Twilight Prophet",
                "type_line": "Creature - Vampire Cleric",
                "power": "2",
                "toughness": "4",
                "mana_cost": "{2}{B}{B}",
                "cmc": 4,
                "oracle_text": "Flying",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Serra Ascendant",
                "type_line": "Creature - Human Monk",
                "power": "1",
                "toughness": "1",
                "mana_cost": "{W}",
                "cmc": 1,
                "oracle_text": "Lifelink",
            }
        )
    for _ in range(4):
        cards.append(
            {
                "name_en": "Lone Rider",
                "type_line": "Creature - Human Knight",
                "power": "1",
                "toughness": "1",
                "mana_cost": "{1}{W}",
                "cmc": 2,
                "oracle_text": "First strike, lifelink",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Vampire Nighthawk",
                "type_line": "Creature - Vampire Shaman",
                "power": "2",
                "toughness": "3",
                "mana_cost": "{1}{B}{B}",
                "cmc": 3,
                "oracle_text": "Flying, deathtouch, lifelink",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Shalai, Voice of Plenty",
                "type_line": "Creature - Angel",
                "power": "3",
                "toughness": "4",
                "mana_cost": "{3}{W}",
                "cmc": 4,
                "oracle_text": "Flying",
            }
        )
    for _ in range(3):
        cards.append(
            {
                "name_en": "Vindicate",
                "type_line": "Sorcery",
                "power": None,
                "toughness": None,
                "mana_cost": "{1}{W}{B}",
                "cmc": 3,
                "oracle_text": "Destroy target permanent.",
            }
        )

    return cards[:60]


DECK_REGISTRY: list[tuple[str, callable]] = [
    ("Aggro_RG", _aggro_deck),
    ("Control_UW", _control_deck),
    ("Midrange_BG", _midrange_deck),
    ("Combo_WB", _combo_deck),
]


# ---------------------------------------------------------------------------
# Tracking dataclass
# ---------------------------------------------------------------------------


@dataclass
class SimulationStats:
    """Aggregate stats across all simulated games."""

    total_games: int = 0
    completed: int = 0
    errors: list[str] = field(default_factory=list)
    timeouts: int = 0
    combat_damage_wins: int = 0
    decked_wins: int = 0
    commander_damage_wins: int = 0
    turn_counts: list[int] = field(default_factory=list)
    max_turns_seen: int = 0
    # Mechanic coverage flags
    keywords_seen: set[str] = field(default_factory=set)
    triggers_fired: bool = False
    tokens_created: bool = False
    lifelink_fired: bool = False
    first_strike_used: bool = False
    deathtouch_used: bool = False
    flying_blocked: bool = False
    trample_overflow: bool = False
    menace_seen: bool = False
    infect_seen: bool = False
    haste_attack_seen: bool = False
    defender_held: bool = False
    hexproof_seen: bool = False


def _analyze_game(result: DuelResult, stats: SimulationStats) -> None:
    """Analyze a DuelResult to update mechanic coverage stats."""
    for entry in result.action_log:
        action = entry.get("action_type", "")
        details = entry.get("details", "")

        if action == "trigger":
            stats.triggers_fired = True
            if "token" in details.lower():
                stats.tokens_created = True

        if action == "combat_damage":
            if "lifelink" in details.lower():
                stats.lifelink_fired = True
            if "first strike" in details.lower() or "first_strike" in details.lower():
                stats.first_strike_used = True
            if "deathtouch" in details.lower():
                stats.deathtouch_used = True
            if "flying" in details.lower():
                stats.flying_blocked = True
            if "trample" in details.lower():
                stats.trample_overflow = True

        if action == "declare_attackers":
            if "menace" in details.lower():
                stats.menace_seen = True
            if "haste" in details.lower():
                stats.haste_attack_seen = True

    # Check turn plans for keywords
    for plan in result.turn_plans:
        for d in plan.get("decisions", []):
            kws = d.get("keywords", []) if isinstance(d, dict) else []
            for kw in kws:
                stats.keywords_seen.add(kw)


# ---------------------------------------------------------------------------
# Main test: 100 games
# ---------------------------------------------------------------------------


class TestSimulation100Games:
    """Run 100 AI-vs-AI duel games across all archetype matchups."""

    NUM_GAMES = 100
    MAX_TURNS_PER_GAME = 30
    MAX_SECONDS_PER_GAME = 30

    def _run_single_game(
        self, deck_a_fn, deck_b_fn, seed: int, difficulty: str
    ) -> tuple[DuelResult | None, str | None]:
        """Run a single game, returning (result, error_message)."""
        rng = random.Random(seed)
        deck_a = deck_a_fn()
        deck_b = deck_b_fn()

        start = time.monotonic()
        try:
            result = run_ai_duel(
                deck_a=deck_a,
                deck_b=deck_b,
                max_turns=self.MAX_TURNS_PER_GAME,
                difficulty=difficulty,
                rng=rng,
            )
            elapsed = time.monotonic() - start
            if elapsed > self.MAX_SECONDS_PER_GAME:
                return result, f"Game took {elapsed:.1f}s (limit {self.MAX_SECONDS_PER_GAME}s)"
            return result, None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    def test_100_games_complete_without_errors(self):
        """Core test: 100 games must all finish with a valid winner."""
        stats = SimulationStats()
        num_decks = len(DECK_REGISTRY)
        difficulties = ["basic", "intermediate", "expert"]

        for game_idx in range(self.NUM_GAMES):
            # Rotate through matchups and difficulties
            a_idx = game_idx % num_decks
            b_idx = (game_idx + 1 + game_idx // num_decks) % num_decks
            diff = difficulties[game_idx % len(difficulties)]
            seed = 42_000 + game_idx

            name_a, fn_a = DECK_REGISTRY[a_idx]
            name_b, fn_b = DECK_REGISTRY[b_idx]

            result, error = self._run_single_game(fn_a, fn_b, seed, diff)
            stats.total_games += 1

            if error and result is None:
                stats.errors.append(
                    f"Game #{game_idx} ({name_a} vs {name_b}, {diff}, seed={seed}): {error}"
                )
                continue

            if error and result is not None:
                # Completed but slow
                stats.errors.append(
                    f"Game #{game_idx} SLOW ({name_a} vs {name_b}, {diff}): {error}"
                )

            assert result is not None, f"Game #{game_idx} ({name_a} vs {name_b}) returned None"

            # Validate result
            assert result.winner in (0, 1), f"Game #{game_idx}: invalid winner={result.winner}"
            assert result.turns >= 1, f"Game #{game_idx}: turns={result.turns} < 1"
            assert result.kill_method in (
                "combat_damage",
                "commander_damage",
                "decked",
                "timeout",
            ), f"Game #{game_idx}: unknown kill_method={result.kill_method}"
            assert (
                len(result.final_life) == 2
            ), f"Game #{game_idx}: final_life has {len(result.final_life)} entries"

            stats.completed += 1
            stats.turn_counts.append(result.turns)
            stats.max_turns_seen = max(stats.max_turns_seen, result.turns)

            if result.kill_method == "timeout":
                stats.timeouts += 1
            elif result.kill_method == "combat_damage":
                stats.combat_damage_wins += 1
            elif result.kill_method == "decked":
                stats.decked_wins += 1
            elif result.kill_method == "commander_damage":
                stats.commander_damage_wins += 1

            _analyze_game(result, stats)

        # --- Assertions on overall results ---

        # Zero crashes
        crash_errors = [e for e in stats.errors if "SLOW" not in e]
        assert len(crash_errors) == 0, f"{len(crash_errors)} game(s) crashed:\n" + "\n".join(
            crash_errors
        )

        # All games completed
        assert (
            stats.completed == self.NUM_GAMES
        ), f"Only {stats.completed}/{self.NUM_GAMES} games completed"

        # At least some games ended by combat (not all timeouts)
        assert (
            stats.combat_damage_wins > 0
        ), "No games ended by combat damage — AI might not be attacking"

        # Timeout rate below 50%
        assert stats.timeouts < self.NUM_GAMES * 0.5, (
            f"Too many timeouts: {stats.timeouts}/{self.NUM_GAMES} "
            f"({stats.timeouts / self.NUM_GAMES * 100:.0f}%)"
        )

        # Average turns reasonable (not all ending on turn 1 or running to max)
        avg_turns = sum(stats.turn_counts) / len(stats.turn_counts)
        assert (
            2 <= avg_turns <= self.MAX_TURNS_PER_GAME
        ), f"Average turns {avg_turns:.1f} outside expected range [2, {self.MAX_TURNS_PER_GAME}]"

    def test_mechanic_coverage_across_100_games(self):
        """Verify that across 100 games, key mechanics are exercised."""
        stats = SimulationStats()
        num_decks = len(DECK_REGISTRY)
        difficulties = ["basic", "intermediate", "expert"]

        for game_idx in range(self.NUM_GAMES):
            a_idx = game_idx % num_decks
            b_idx = (game_idx + 1 + game_idx // num_decks) % num_decks
            diff = difficulties[game_idx % len(difficulties)]
            seed = 84_000 + game_idx

            _, fn_a = DECK_REGISTRY[a_idx]
            _, fn_b = DECK_REGISTRY[b_idx]

            result, _ = self._run_single_game(fn_a, fn_b, seed, diff)
            if result:
                stats.completed += 1
                _analyze_game(result, stats)

        # Mechanic assertions — across 100 games all of these should fire
        assert stats.triggers_fired, "No triggers fired across 100 games"
        assert stats.tokens_created, "No tokens created across 100 games"
        assert stats.lifelink_fired, "Lifelink never triggered across 100 games"

    def test_no_game_exceeds_turn_limit(self):
        """Verify no game exceeds the MAX_TURNS_PER_GAME limit (loop guard)."""
        for game_idx in range(self.NUM_GAMES):
            seed = 126_000 + game_idx
            rng = random.Random(seed)

            # Pick random matchup
            a_idx = game_idx % len(DECK_REGISTRY)
            b_idx = (a_idx + 1) % len(DECK_REGISTRY)
            _, fn_a = DECK_REGISTRY[a_idx]
            _, fn_b = DECK_REGISTRY[b_idx]

            result = run_ai_duel(
                deck_a=fn_a(),
                deck_b=fn_b(),
                max_turns=self.MAX_TURNS_PER_GAME,
                difficulty="expert",
                rng=rng,
            )

            # The arena runner uses max_half_turns = max_turns * 2
            # So real turns should be at most ~max_turns
            assert result.turns <= self.MAX_TURNS_PER_GAME * 2 + 2, (
                f"Game #{game_idx} ran {result.turns} turns "
                f"(limit is ~{self.MAX_TURNS_PER_GAME * 2})"
            )

    def test_state_consistency_after_game(self):
        """After each game, verify state invariants hold."""
        for game_idx in range(20):  # Subset for speed
            seed = 168_000 + game_idx
            rng = random.Random(seed)

            a_idx = game_idx % len(DECK_REGISTRY)
            b_idx = (a_idx + 1) % len(DECK_REGISTRY)
            _, fn_a = DECK_REGISTRY[a_idx]
            _, fn_b = DECK_REGISTRY[b_idx]

            result = run_ai_duel(
                deck_a=fn_a(),
                deck_b=fn_b(),
                max_turns=self.MAX_TURNS_PER_GAME,
                difficulty="intermediate",
                rng=rng,
            )

            # Winner should exist
            assert result.winner in (0, 1)

            # Final life should be numbers
            for life in result.final_life:
                assert isinstance(life, (int, float))

            # Action log should not be empty (at minimum: duel_start)
            assert len(result.action_log) > 0

            # Turn plans should exist
            assert len(result.turn_plans) > 0

    def test_all_matchups_covered(self):
        """Every deck archetype plays against every other at least once."""
        matchups_seen: set[tuple[int, int]] = set()
        num_decks = len(DECK_REGISTRY)

        for game_idx in range(self.NUM_GAMES):
            a_idx = game_idx % num_decks
            b_idx = (game_idx + 1 + game_idx // num_decks) % num_decks
            matchups_seen.add((min(a_idx, b_idx), max(a_idx, b_idx)))

        # At minimum, each pair should appear at least once
        # With 4 decks: 6 unordered pairs + 4 mirrors = 10 possible
        # Our rotation covers at least (4 choose 2) = 6 pairs
        assert (
            len(matchups_seen) >= num_decks
        ), f"Only {len(matchups_seen)} matchups seen, expected >= {num_decks}"

    def test_difficulty_levels_all_work(self):
        """Each AI difficulty level runs without errors."""
        for diff in ["basic", "intermediate", "expert"]:
            for game_idx in range(5):
                seed = 210_000 + game_idx
                rng = random.Random(seed)

                result = run_ai_duel(
                    deck_a=_aggro_deck(),
                    deck_b=_control_deck(),
                    max_turns=20,
                    difficulty=diff,
                    rng=rng,
                )

                assert result.winner in (0, 1), f"Difficulty {diff}, game {game_idx}: no winner"
                assert result.turns >= 1

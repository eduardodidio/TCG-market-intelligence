"""Advanced Goldfish simulator with Monte Carlo statistics.

Enhanced version with:
- London mulligan strategy (keep/mull based on hand quality)
- Color-aware mana (track color production per land)
- Per-card statistics (draw rate, cast rate, avg turn cast)
- Castability by color requirement
- Opening hand quality distribution
"""

from __future__ import annotations

import random
import re
from collections import defaultdict
from dataclasses import dataclass, field

_MANA_SYMBOL_RE = re.compile(r"\{([^}]+)\}")
_COLOR_PIPS = {"W", "U", "B", "R", "G"}


# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------


def _extract_color_pips(mana_cost: str | None) -> dict[str, int]:
    """Extract color pip requirements from a mana cost string.

    Returns dict like {"R": 2, "generic": 3} for {3}{R}{R}.
    """
    if not mana_cost:
        return {}
    if " // " in mana_cost:
        mana_cost = mana_cost.split(" // ")[0]

    pips: dict[str, int] = {}
    symbols = _MANA_SYMBOL_RE.findall(mana_cost)
    for sym in symbols:
        s = sym.upper()
        if s == "X":
            continue
        if s.isdigit():
            pips["generic"] = pips.get("generic", 0) + int(s)
        elif s in _COLOR_PIPS:
            pips[s] = pips.get(s, 0) + 1
        elif "/" in s:
            parts = s.split("/")
            colors = [p for p in parts if p in _COLOR_PIPS]
            nums = [int(p) for p in parts if p.isdigit()]
            if colors:
                pips[colors[0]] = pips.get(colors[0], 0) + 1
            elif nums:
                pips["generic"] = pips.get("generic", 0) + max(nums)
            else:
                pips["generic"] = pips.get("generic", 0) + 1
        elif s == "C":
            pips["C"] = pips.get("C", 0) + 1
        else:
            pips["generic"] = pips.get("generic", 0) + 1
    return pips


def _land_produces(card: dict) -> set[str]:
    """Infer which colors a land can produce from its type_line and name."""
    type_line = (card.get("type_line") or "").lower()
    name = (card.get("name_en") or card.get("name", "")).lower()

    colors: set[str] = set()

    # Basic lands
    basic_map = {
        "plains": "W",
        "island": "U",
        "swamp": "B",
        "mountain": "R",
        "forest": "G",
    }
    for land_type, color in basic_map.items():
        if land_type in type_line or land_type in name:
            colors.add(color)

    # Command Tower, Arcane Signet, etc. produce any color
    any_color_names = [
        "command tower",
        "mana confluence",
        "city of brass",
        "exotic orchard",
        "forbidden orchard",
        "cavern of souls",
        "reflecting pool",
    ]
    if any(n in name for n in any_color_names):
        colors = {"W", "U", "B", "R", "G"}

    # If we couldn't determine colors, assume colorless
    if not colors:
        colors.add("C")

    return colors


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


def _is_ramp(card: dict) -> bool:
    """Check if card is a mana rock / ramp piece."""
    name = (card.get("name_en") or card.get("name", "")).lower()
    ramp_names = [
        "sol ring",
        "mana crypt",
        "arcane signet",
        "commander's sphere",
        "mind stone",
        "fellwar stone",
        "thought vessel",
        "signets",
        "talisman",
        "cultivate",
        "kodama's reach",
        "rampant growth",
        "three visits",
        "nature's lore",
        "farseek",
        "sakura-tribe elder",
    ]
    if any(r in name for r in ramp_names):
        return True
    type_line = (card.get("type_line") or "").lower()
    if "artifact" in type_line and _parse_cmc(card.get("mana_cost")) <= 2:
        mana_cost = card.get("mana_cost") or ""
        if _parse_cmc(mana_cost) > 0:
            return True
    return False


def _can_cast_with_colors(
    color_pips: dict[str, int],
    available_colors: dict[str, int],
    total_mana: int,
) -> bool:
    """Check if a spell can be cast given available colored mana."""
    used = 0
    for color, needed in color_pips.items():
        if color == "generic":
            continue
        available = available_colors.get(color, 0)
        if color != "C" and available == 0:
            # Check if we have any-color sources
            any_avail = available_colors.get("any", 0)
            if any_avail < needed:
                return False
        if available < needed:
            return False
        used += needed

    return total_mana >= sum(color_pips.values())


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class CardStats:
    """Per-card statistics across simulations."""

    name: str
    times_drawn: int = 0
    times_cast: int = 0
    total_turn_cast: int = 0  # sum of turns when cast
    times_in_opening: int = 0
    times_mulled_away: int = 0

    @property
    def draw_rate(self) -> float:
        return 0.0  # calculated at aggregation

    @property
    def cast_rate(self) -> float:
        return self.times_cast / self.times_drawn if self.times_drawn > 0 else 0.0

    @property
    def avg_turn_cast(self) -> float:
        return self.total_turn_cast / self.times_cast if self.times_cast > 0 else 0.0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "times_drawn": self.times_drawn,
            "times_cast": self.times_cast,
            "cast_rate": round(self.cast_rate, 4),
            "avg_turn_cast": round(self.avg_turn_cast, 2),
            "times_in_opening": self.times_in_opening,
        }


@dataclass
class TurnSnapshot:
    """Per-turn state in a single game."""

    turn: int
    lands_in_play: int
    mana_available: int  # including rocks
    spells_cast: int
    spells_castable: int
    cards_in_hand: int
    colors_available: dict[str, int] = field(default_factory=dict)


@dataclass
class SingleGameAdvanced:
    """Result of a single advanced simulation game."""

    opening_hand_quality: float
    opening_hand_lands: int
    opening_hand_names: list[str]
    mulligans_taken: int
    turns: list[TurnSnapshot]
    cards_cast: list[tuple[str, int]]  # (card_name, turn_cast)
    cards_drawn: list[str] = field(default_factory=list)  # all cards seen
    ramp_on_curve: bool = False  # cast ramp by turn 2


@dataclass
class HandQualityBucket:
    """Distribution bucket for opening hand quality."""

    quality_min: float
    quality_max: float
    count: int
    percentage: float


@dataclass
class AdvancedGoldfishResult:
    """Full advanced simulation results."""

    # Basic stats
    total_simulations: int
    total_turns: int
    opening_hand_quality: float
    mana_screw_rate: float
    mana_flood_rate: float

    # Per-turn data
    avg_mana_by_turn: list[float]
    avg_spells_cast_by_turn: list[float]
    avg_castable_by_turn: list[float]
    avg_cards_in_hand_by_turn: list[float]
    land_drop_rate_by_turn: list[float]  # % of games hitting land drop

    # Color castability
    color_castability: dict[str, float]  # % of drawn colored spells castable

    # Mulligan stats
    avg_mulligans: float
    mulligan_rate: float  # % of games that mulliganed at least once

    # Per-card stats
    card_stats: list[dict]

    # Hand quality distribution
    hand_quality_distribution: list[dict]

    # Ramp stats
    ramp_on_curve_rate: float  # % with ramp by T2

    # Sample hands
    sample_hands: list[dict]


# ---------------------------------------------------------------------------
# Mulligan evaluation
# ---------------------------------------------------------------------------

_HAND_QUALITY_BY_LANDS = [0.0, 0.3, 0.85, 1.0, 0.8, 0.4, 0.15, 0.05]


def _evaluate_hand(hand: list[dict]) -> float:
    """Evaluate hand quality 0.0-1.0 with color and curve awareness."""
    land_count = sum(1 for c in hand if _is_land(c.get("type_line")))

    if land_count >= len(_HAND_QUALITY_BY_LANDS):
        base = _HAND_QUALITY_BY_LANDS[-1]
    else:
        base = _HAND_QUALITY_BY_LANDS[land_count]

    # Bonus for low-CMC spell
    has_1_2_drop = any(
        not _is_land(c.get("type_line")) and 1 <= _parse_cmc(c.get("mana_cost")) <= 2 for c in hand
    )
    if has_1_2_drop:
        base = min(base + 0.1, 1.0)

    # Bonus for ramp piece
    has_ramp = any(_is_ramp(c) for c in hand)
    if has_ramp and land_count >= 2:
        base = min(base + 0.05, 1.0)

    # Penalty for no castable spells in first 3 turns
    spells = [c for c in hand if not _is_land(c.get("type_line"))]
    if spells:
        min_cmc = min(_parse_cmc(c.get("mana_cost")) for c in spells)
        if min_cmc > land_count + 1:
            base *= 0.7

    return round(base, 4)


def _should_mulligan(hand: list[dict], mulligans_taken: int) -> bool:
    """London mulligan decision: keep or mull."""
    if mulligans_taken >= 3:
        return False  # Always keep at 4 cards

    quality = _evaluate_hand(hand)
    # Threshold decreases as we mulligan more
    thresholds = [0.5, 0.35, 0.2]
    threshold = thresholds[min(mulligans_taken, 2)]
    return quality < threshold


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


def _simulate_single_advanced(
    deck_list: list[dict],
    turns: int,
    rng: random.Random,
    max_mulligans: int = 3,
) -> SingleGameAdvanced:
    """Simulate one game with London mulligan and color awareness."""
    deck = list(deck_list)
    rng.shuffle(deck)

    # London mulligan
    mulligans_taken = 0
    hand: list[dict] = []
    library: list[dict] = []

    while True:
        trial_deck = list(deck_list)
        rng.shuffle(trial_deck)
        hand = trial_deck[:7]
        library = trial_deck[7:]

        if not _should_mulligan(hand, mulligans_taken):
            # Put back N cards (bottom of library)
            if mulligans_taken > 0:
                # Simple: put back highest CMC non-lands
                hand.sort(
                    key=lambda c: (
                        0 if _is_land(c.get("type_line")) else 1,
                        -_parse_cmc(c.get("mana_cost")),
                    )
                )
                put_back = hand[-mulligans_taken:]
                hand = hand[:-mulligans_taken]
                library.extend(put_back)
                rng.shuffle(library)
            break

        mulligans_taken += 1
        if mulligans_taken > max_mulligans:
            mulligans_taken = max_mulligans
            break

    opening_quality = _evaluate_hand(hand)
    opening_lands = sum(1 for c in hand if _is_land(c.get("type_line")))
    opening_names = [c.get("name_en", c.get("name", "Unknown")) for c in hand]

    # Track per-card data
    drawn_names: list[str] = []
    for c in hand:
        drawn_names.append(c.get("name_en", c.get("name", "Unknown")))

    cards_cast_log: list[tuple[str, int]] = []

    # Simulation state
    lands_in_play: list[dict] = []
    rocks_in_play: list[dict] = []
    turn_data: list[TurnSnapshot] = []
    ramp_on_curve = False

    for turn_num in range(1, turns + 1):
        # Draw (always, even turn 1 for goldfish simplicity)
        if library:
            drawn = library.pop(0)
            hand.append(drawn)
            drawn_names.append(drawn.get("name_en", drawn.get("name", "Unknown")))

        # Play a land
        land_idx = None
        for i, card in enumerate(hand):
            if _is_land(card.get("type_line")):
                land_idx = i
                break
        if land_idx is not None:
            land = hand.pop(land_idx)
            lands_in_play.append(land)

        # Calculate available mana (lands + rocks)
        color_pool: dict[str, int] = defaultdict(int)
        for land in lands_in_play:
            for color in _land_produces(land):
                color_pool[color] += 1
        # Rocks add generic mana (simplified)
        rock_mana = len(rocks_in_play) * 2 if rocks_in_play else 0
        # Sol Ring produces 2 colorless
        total_mana = len(lands_in_play) + rock_mana

        # Cast spells (greedy: ramp first, then by CMC)
        spells = [(i, c) for i, c in enumerate(hand) if not _is_land(c.get("type_line"))]
        # Sort: ramp first, then by CMC
        spells.sort(
            key=lambda x: (
                0 if _is_ramp(x[1]) else 1,
                _parse_cmc(x[1].get("mana_cost")),
            )
        )

        remaining_mana = total_mana
        cast_indices: list[int] = []
        castable_count = 0

        for idx, card in spells:
            cmc = _parse_cmc(card.get("mana_cost"))
            pips = _extract_color_pips(card.get("mana_cost"))
            if cmc <= remaining_mana and _can_cast_with_colors(
                pips, dict(color_pool), remaining_mana
            ):
                castable_count += 1
                remaining_mana -= cmc
                cast_indices.append(idx)
                name = card.get("name_en", card.get("name", "Unknown"))
                cards_cast_log.append((name, turn_num))
                if _is_ramp(card):
                    rocks_in_play.append(card)
                    if turn_num <= 2:
                        ramp_on_curve = True

        # Remove cast cards
        for idx in sorted(cast_indices, reverse=True):
            hand.pop(idx)

        turn_data.append(
            TurnSnapshot(
                turn=turn_num,
                lands_in_play=len(lands_in_play),
                mana_available=total_mana,
                spells_cast=len(cast_indices),
                spells_castable=castable_count,
                cards_in_hand=len(hand),
                colors_available=dict(color_pool),
            )
        )

    return SingleGameAdvanced(
        opening_hand_quality=opening_quality,
        opening_hand_lands=opening_lands,
        opening_hand_names=opening_names,
        mulligans_taken=mulligans_taken,
        turns=turn_data,
        cards_cast=cards_cast_log,
        ramp_on_curve=ramp_on_curve,
        cards_drawn=drawn_names,
    )


def simulate_advanced(
    cards: list[dict],
    num_simulations: int = 1000,
    turns: int = 10,
    rng: random.Random | None = None,
) -> AdvancedGoldfishResult:
    """Run N advanced goldfish simulations and aggregate results."""
    if rng is None:
        rng = random.Random()

    # Expand deck
    deck_list: list[dict] = []
    for card in cards:
        qty = card.get("quantity", 1)
        for _ in range(qty):
            deck_list.append(card)

    if not deck_list:
        return AdvancedGoldfishResult(
            total_simulations=0,
            total_turns=turns,
            opening_hand_quality=0.0,
            mana_screw_rate=1.0,
            mana_flood_rate=0.0,
            avg_mana_by_turn=[0.0] * turns,
            avg_spells_cast_by_turn=[0.0] * turns,
            avg_castable_by_turn=[0.0] * turns,
            avg_cards_in_hand_by_turn=[0.0] * turns,
            land_drop_rate_by_turn=[0.0] * turns,
            color_castability={},
            avg_mulligans=0.0,
            mulligan_rate=0.0,
            card_stats=[],
            hand_quality_distribution=[],
            ramp_on_curve_rate=0.0,
            sample_hands=[],
        )

    results: list[SingleGameAdvanced] = []
    card_tracker: dict[str, CardStats] = {}

    # Initialize card tracker
    unique_names = set()
    for card in cards:
        name = card.get("name_en", card.get("name", "Unknown"))
        if name not in unique_names:
            unique_names.add(name)
            card_tracker[name] = CardStats(name=name)

    for _ in range(num_simulations):
        game = _simulate_single_advanced(deck_list, turns, rng)
        results.append(game)

        # Track per-card stats
        for name in game.opening_hand_names:
            if name in card_tracker:
                card_tracker[name].times_in_opening += 1

        # Count ALL draws (including opening hand)
        for name in game.cards_drawn:
            if name in card_tracker:
                card_tracker[name].times_drawn += 1

        for card_name, turn_cast in game.cards_cast:
            if card_name in card_tracker:
                card_tracker[card_name].times_cast += 1
                card_tracker[card_name].total_turn_cast += turn_cast

    n = len(results)

    # Aggregate opening hand quality
    avg_quality = sum(r.opening_hand_quality for r in results) / n

    # Per-turn aggregation
    mana_by_turn = [0.0] * turns
    spells_by_turn = [0.0] * turns
    castable_by_turn = [0.0] * turns
    hand_by_turn = [0.0] * turns
    land_drops = [0] * turns  # count of games hitting land drop

    for result in results:
        prev_lands = 0
        for td in result.turns:
            idx = td.turn - 1
            if idx < turns:
                mana_by_turn[idx] += td.mana_available
                spells_by_turn[idx] += td.spells_cast
                castable_by_turn[idx] += td.spells_castable
                hand_by_turn[idx] += td.cards_in_hand
                if td.lands_in_play > prev_lands:
                    land_drops[idx] += 1
                prev_lands = td.lands_in_play

    for i in range(turns):
        mana_by_turn[i] = round(mana_by_turn[i] / n, 2)
        spells_by_turn[i] = round(spells_by_turn[i] / n, 2)
        castable_by_turn[i] = round(castable_by_turn[i] / n, 2)
        hand_by_turn[i] = round(hand_by_turn[i] / n, 2)

    land_drop_rate = [round(ld / n, 4) for ld in land_drops]

    # Screw/flood rates
    # Screw: <= 1 land in opener OR <= 2 lands by turn 4
    screw = sum(
        1
        for r in results
        if r.opening_hand_lands <= 1
        or any(td.turn == 4 and td.lands_in_play <= 2 for td in r.turns)
    )
    # Flood: >= 5 lands in opener OR by turn 5 hand is all lands
    flood = sum(
        1
        for r in results
        if r.opening_hand_lands >= 5
        or any(
            td.turn == 5
            and td.cards_in_hand > 0
            and td.spells_castable == 0
            and td.lands_in_play >= 5
            for td in r.turns
        )
    )

    # Mulligan stats
    total_mulls = sum(r.mulligans_taken for r in results)
    games_mulled = sum(1 for r in results if r.mulligans_taken > 0)

    # Color castability (what % of colored spells drawn were actually cast)
    color_drawn: dict[str, int] = defaultdict(int)
    color_cast: dict[str, int] = defaultdict(int)
    for card in cards:
        if _is_land(card.get("type_line")):
            continue
        pips = _extract_color_pips(card.get("mana_cost"))
        name = card.get("name_en", card.get("name", "Unknown"))
        for color in pips:
            if color in _COLOR_PIPS and name in card_tracker:
                ct = card_tracker[name]
                color_drawn[color] += ct.times_drawn
                color_cast[color] += ct.times_cast

    color_castability = {}
    for color in sorted(color_drawn):
        if color_drawn[color] > 0:
            color_castability[color] = round(color_cast[color] / color_drawn[color], 4)

    # Hand quality distribution (histogram)
    buckets = [
        (0.0, 0.2),
        (0.2, 0.4),
        (0.4, 0.6),
        (0.6, 0.8),
        (0.8, 1.01),
    ]
    dist: list[dict] = []
    for lo, hi in buckets:
        count = sum(1 for r in results if lo <= r.opening_hand_quality < hi)
        dist.append(
            {
                "quality_min": lo,
                "quality_max": min(hi, 1.0),
                "count": count,
                "percentage": round(count / n, 4),
            }
        )

    # Ramp on curve rate
    ramp_rate = sum(1 for r in results if r.ramp_on_curve) / n

    # Sample hands
    sorted_results = sorted(results, key=lambda r: r.opening_hand_quality)
    sample_hands = []
    if sorted_results:
        for r in [sorted_results[0], sorted_results[n // 2], sorted_results[-1]]:
            sample_hands.append(
                {
                    "cards": r.opening_hand_names,
                    "quality": r.opening_hand_quality,
                    "land_count": r.opening_hand_lands,
                    "mulligans": r.mulligans_taken,
                }
            )

    # Card stats sorted by cast rate descending
    card_stats_list = sorted(
        [
            cs.to_dict()
            for cs in card_tracker.values()
            if not _is_land(
                next(
                    (
                        c.get("type_line")
                        for c in cards
                        if (c.get("name_en") or c.get("name")) == cs.name
                    ),
                    "",
                )
            )
        ],
        key=lambda x: x["cast_rate"],
        reverse=True,
    )

    return AdvancedGoldfishResult(
        total_simulations=n,
        total_turns=turns,
        opening_hand_quality=round(avg_quality, 4),
        mana_screw_rate=round(screw / n, 4),
        mana_flood_rate=round(flood / n, 4),
        avg_mana_by_turn=mana_by_turn,
        avg_spells_cast_by_turn=spells_by_turn,
        avg_castable_by_turn=castable_by_turn,
        avg_cards_in_hand_by_turn=hand_by_turn,
        land_drop_rate_by_turn=land_drop_rate,
        color_castability=color_castability,
        avg_mulligans=round(total_mulls / n, 2),
        mulligan_rate=round(games_mulled / n, 4),
        card_stats=card_stats_list,
        hand_quality_distribution=dist,
        ramp_on_curve_rate=round(ramp_rate, 4),
        sample_hands=sample_hands,
    )

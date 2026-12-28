"""Mana system: parsing, pool management, and auto-tap for the GoldFish simulator.

Pure functions + dataclasses only. No imports from game_state, game_actions,
or any DB/API modules.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MANA_SYMBOL_RE = re.compile(r"\{([^}]+)\}")

_COLOR_MAP: dict[str, str] = {
    "W": "white",
    "U": "blue",
    "B": "black",
    "R": "red",
    "G": "green",
}

_COLOR_MAP_REV: dict[str, str] = {v: k for k, v in _COLOR_MAP.items()}

_BASIC_LAND_MAP: dict[str, str] = {
    "plains": "W",
    "island": "U",
    "swamp": "B",
    "mountain": "R",
    "forest": "G",
}

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class ManaCost:
    """Parsed representation of a mana cost string like ``{2}{W}{U}``."""

    colorless: int = 0
    white: int = 0
    blue: int = 0
    black: int = 0
    red: int = 0
    green: int = 0
    x_count: int = 0
    hybrid: list[tuple[str, str]] = field(default_factory=list)
    phyrexian: list[str] = field(default_factory=list)

    # -- derived properties ------------------------------------------------

    @property
    def cmc(self) -> int:
        """Converted mana cost (mana value). X counts as 0."""
        return (
            self.colorless
            + self.white
            + self.blue
            + self.black
            + self.red
            + self.green
            + len(self.hybrid)
            + len(self.phyrexian)
        )

    @property
    def colors(self) -> set[str]:
        """Set of color letters present in this cost."""
        result: set[str] = set()
        if self.white > 0:
            result.add("W")
        if self.blue > 0:
            result.add("U")
        if self.black > 0:
            result.add("B")
        if self.red > 0:
            result.add("R")
        if self.green > 0:
            result.add("G")
        for h in self.hybrid:
            result.add(h[0])
            result.add(h[1])
        for p in self.phyrexian:
            result.add(p)
        return result


@dataclass
class ManaPool:
    """Mutable mana pool for a player."""

    W: int = 0
    U: int = 0
    B: int = 0
    R: int = 0
    G: int = 0
    C: int = 0  # colorless

    # -- mutators ----------------------------------------------------------

    def add(self, color: str, amount: int = 1) -> None:
        """Add *amount* mana of *color* to the pool."""
        if hasattr(self, color):
            setattr(self, color, getattr(self, color) + amount)

    def empty(self) -> None:
        """Empty the pool (called at end of each phase)."""
        self.W = self.U = self.B = self.R = self.G = self.C = 0

    # -- queries -----------------------------------------------------------

    def total(self) -> int:
        """Total mana available."""
        return self.W + self.U + self.B + self.R + self.G + self.C

    def can_pay(self, cost: ManaCost) -> bool:
        """Check if this pool can pay *cost*."""
        return can_cast(self, cost)

    def pay(self, cost: ManaCost) -> bool:
        """Pay *cost* from this pool. Atomic -- unchanged on failure."""
        return auto_pay(self, cost)

    # -- serialisation -----------------------------------------------------

    def to_dict(self) -> dict[str, int]:
        return {
            "W": self.W,
            "U": self.U,
            "B": self.B,
            "R": self.R,
            "G": self.G,
            "C": self.C,
        }

    @classmethod
    def from_dict(cls, d: dict[str, int]) -> ManaPool:
        return cls(
            W=d.get("W", 0),
            U=d.get("U", 0),
            B=d.get("B", 0),
            R=d.get("R", 0),
            G=d.get("G", 0),
            C=d.get("C", 0),
        )


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def parse_mana_cost(mana_cost_str: str | None) -> ManaCost:
    """Parse a mana cost string such as ``{2}{W}{U}`` into a `ManaCost`.

    Handles hybrid ``{W/U}``, Phyrexian ``{W/P}``, X, snow ``{S}``,
    colorless-requirement ``{C}``, and numeric generic.
    """
    if not mana_cost_str:
        return ManaCost()

    cost = ManaCost()
    symbols = _MANA_SYMBOL_RE.findall(mana_cost_str)

    for sym in symbols:
        if sym == "X":
            cost.x_count += 1
        elif "/" in sym:
            parts = sym.split("/")
            if parts[1] == "P":
                cost.phyrexian.append(parts[0])
            else:
                cost.hybrid.append((parts[0], parts[1]))
        elif sym in _COLOR_MAP:
            attr = _COLOR_MAP[sym]
            setattr(cost, attr, getattr(cost, attr) + 1)
        elif sym.isdigit():
            cost.colorless += int(sym)
        elif sym in ("S", "C"):
            # Snow / colorless-requirement -- treat as generic
            cost.colorless += 1

    return cost


# ---------------------------------------------------------------------------
# Land colour production
# ---------------------------------------------------------------------------


def land_produces(
    type_line: str | None,
    oracle_text: str | None,
) -> list[str]:
    """Determine what colours a land can produce.

    * Basic land types in the type line are mapped automatically.
    * Falls back to ``Add {X}`` patterns in oracle text.
    * Unknown lands default to ``["C"]`` (colorless).
    * Non-lands return ``[]``.
    """
    if not type_line:
        return ["C"]

    if "land" not in type_line.lower():
        return []

    colors: list[str] = []
    tl_lower = type_line.lower()

    # Check basic land sub-types
    for land_type, color in _BASIC_LAND_MAP.items():
        if land_type in tl_lower and color not in colors:
            colors.append(color)

    # Fallback: parse oracle text for "Add {X}" when no basic types found
    if oracle_text and not colors:
        for m in re.findall(r"\{([WUBRGC])\}", oracle_text):
            if m not in colors:
                colors.append(m)

    return colors if colors else ["C"]


# ---------------------------------------------------------------------------
# Payment helpers (internal)
# ---------------------------------------------------------------------------

_POOL_ATTRS = ("C", "W", "U", "B", "R", "G")
_COLOR_ATTRS: list[tuple[str, str]] = [
    ("W", "white"),
    ("U", "blue"),
    ("B", "black"),
    ("R", "red"),
    ("G", "green"),
]


def _try_pay(pool: ManaPool, cost: ManaCost, x_value: int = 0) -> bool:
    """Try to pay *cost* from *pool* (mutates *pool*). Returns success."""
    # 1. Colored requirements
    for pool_attr, cost_attr in _COLOR_ATTRS:
        needed = getattr(cost, cost_attr)
        available = getattr(pool, pool_attr)
        if available < needed:
            return False
        setattr(pool, pool_attr, available - needed)

    # 2. Phyrexian mana (mana payment only -- no life payment in Phase 7)
    for color in cost.phyrexian:
        available = getattr(pool, color)
        if available < 1:
            return False
        setattr(pool, color, available - 1)

    # 3. Hybrid mana -- pick colour with more available
    for c1, c2 in cost.hybrid:
        a1 = getattr(pool, c1)
        a2 = getattr(pool, c2)
        if a1 >= 1 and (a1 >= a2 or a2 < 1):
            setattr(pool, c1, a1 - 1)
        elif a2 >= 1:
            setattr(pool, c2, a2 - 1)
        else:
            return False

    # 4. Generic + X from any available mana (most-abundant first)
    generic_needed = cost.colorless + (x_value * cost.x_count)
    while generic_needed > 0:
        best: str | None = None
        best_val = 0
        for attr in _POOL_ATTRS:
            val = getattr(pool, attr)
            if val > best_val:
                best_val = val
                best = attr
        if best is None or best_val == 0:
            return False
        pay = min(best_val, generic_needed)
        setattr(pool, best, best_val - pay)
        generic_needed -= pay

    return True


# ---------------------------------------------------------------------------
# Public payment API
# ---------------------------------------------------------------------------


def can_cast(
    pool: ManaPool,
    cost: ManaCost,
    x_value: int = 0,
) -> bool:
    """Check if *pool* has enough mana to pay *cost*."""
    temp = deepcopy(pool)
    return _try_pay(temp, cost, x_value)


def auto_pay(
    pool: ManaPool,
    cost: ManaCost,
    x_value: int = 0,
) -> bool:
    """Pay *cost* from *pool*. Atomic -- pool unchanged on failure.

    Spends coloured mana for coloured requirements first, then generic
    from the most-abundant colour.
    """
    temp = deepcopy(pool)
    if _try_pay(temp, cost, x_value):
        pool.W = temp.W
        pool.U = temp.U
        pool.B = temp.B
        pool.R = temp.R
        pool.G = temp.G
        pool.C = temp.C
        return True
    return False


# ---------------------------------------------------------------------------
# Auto-tap lands
# ---------------------------------------------------------------------------


def _minimize_tapped(
    tapped_ids: list[str],
    lands: list[dict],
    cost: ManaCost,
) -> list[str]:
    """Try removing excess tapped lands while still able to pay."""
    for i in range(len(tapped_ids) - 1, -1, -1):
        trial = tapped_ids[:i] + tapped_ids[i + 1 :]
        pool = ManaPool()
        for land in lands:
            if land["instance_id"] in trial:
                colors = land_produces(
                    land.get("type_line"),
                    land.get("oracle_text"),
                )
                pool.add(colors[0] if colors else "C")
        if can_cast(pool, cost):
            tapped_ids = trial
    return tapped_ids


def auto_tap_lands(
    lands: list[dict],
    cost: ManaCost,
) -> list[str]:
    """Determine which lands to tap to pay *cost*.

    *lands* is a list of dicts with keys ``instance_id``, ``type_line``,
    ``oracle_text``, ``tapped``.

    Returns a list of ``instance_id`` values to tap.  Uses a greedy
    algorithm:

    1. Tap single-colour lands matching coloured requirements first.
    2. Tap multi-colour lands next.
    3. Tap remaining for generic cost.

    Returns an empty list if the cost cannot be paid.
    """
    if cost.cmc == 0 and cost.x_count == 0:
        return []

    # Classify untapped lands
    untapped: list[dict] = []
    for land in lands:
        if land.get("tapped", False):
            continue
        colors = land_produces(
            land.get("type_line"),
            land.get("oracle_text"),
        )
        untapped.append(
            {
                "id": land["instance_id"],
                "colors": colors,
                "is_single": len(colors) == 1,
            }
        )

    # Sort: single-colour first, fewer colours before more
    untapped.sort(key=lambda x: (not x["is_single"], len(x["colors"])))

    # Determine needed colours
    needed_colors: set[str] = set()
    for attr in ("white", "blue", "black", "red", "green"):
        if getattr(cost, attr) > 0:
            needed_colors.add(_COLOR_MAP_REV[attr])
    for c in cost.phyrexian:
        needed_colors.add(c)
    for c1, c2 in cost.hybrid:
        needed_colors.add(c1)
        needed_colors.add(c2)

    tapped_ids: list[str] = []
    pool = ManaPool()

    # Pass 1: single-colour lands matching needed colours
    remaining: list[dict] = []
    for land in untapped:
        if land["is_single"] and land["colors"][0] in needed_colors:
            tapped_ids.append(land["id"])
            pool.add(land["colors"][0])
        else:
            remaining.append(land)

    if can_cast(pool, cost):
        return _minimize_tapped(tapped_ids, lands, cost)

    # Pass 2: multi-colour lands matching needed colours
    still_remaining: list[dict] = []
    for land in remaining:
        if any(c in needed_colors for c in land["colors"]):
            tapped_ids.append(land["id"])
            pool.add(land["colors"][0])
        else:
            still_remaining.append(land)
        if can_cast(pool, cost):
            return _minimize_tapped(tapped_ids, lands, cost)
    remaining = still_remaining

    # Pass 3: tap anything remaining for generic
    for land in remaining:
        tapped_ids.append(land["id"])
        pool.add(land["colors"][0] if land["colors"] else "C")
        if can_cast(pool, cost):
            return _minimize_tapped(tapped_ids, lands, cost)

    # Final check
    if can_cast(pool, cost):
        return tapped_ids
    return []

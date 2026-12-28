"""Keyword parser for MTG oracle text.

Extracts combat-relevant keyword abilities from card oracle text.
Only matches keywords that appear at the START of oracle text (before the
first period or newline), following MTG convention where keyword abilities
are listed first on the card.
"""

from __future__ import annotations

import re

COMBAT_KEYWORDS = {
    "flying",
    "reach",
    "trample",
    "first_strike",
    "double_strike",
    "deathtouch",
    "lifelink",
    "vigilance",
    "menace",
    "indestructible",
    "hexproof",
    "haste",
    "defender",
    "flash",
    "ward",
    "protection",
    "infect",
    "toxic",
}

# Display form -> normalised form
_KEYWORD_ALIASES: dict[str, str] = {
    "first strike": "first_strike",
    "double strike": "double_strike",
}

# Build a regex that matches any keyword (display form) as a whole word,
# case-insensitive.  Longer phrases first so "double strike" matches before
# "double".
_DISPLAY_KEYWORDS = sorted(
    list(_KEYWORD_ALIASES.keys()) + [k for k in COMBAT_KEYWORDS if "_" not in k],
    key=lambda s: -len(s),
)
_KW_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in _DISPLAY_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


def parse_keywords(oracle_text: str | None, type_line: str | None = None) -> set[str]:
    """Extract combat-relevant keywords from oracle_text.

    Only considers text BEFORE the first period or newline (the keyword
    preamble).  This avoids false positives from rules text such as
    "target creature gains flying".
    """
    if not oracle_text:
        return set()

    # Take only the first line/sentence (before first period or newline).
    # A period inside a keyword line is unusual; newlines separate keyword
    # blocks from rules text.
    first_segment = re.split(r"[.\n]", oracle_text, maxsplit=1)[0]

    # Guard: if the segment looks like rules text (contains common rules
    # words like "target", "gains", "gets", "whenever", "when", "if"),
    # skip it entirely — the card has no keyword preamble.
    rules_indicators = re.compile(
        r"\b(target|gains|gets|whenever|when |if |each|all|at the)\b",
        re.IGNORECASE,
    )
    if rules_indicators.search(first_segment):
        return set()

    matches = _KW_PATTERN.findall(first_segment)
    result: set[str] = set()
    for m in matches:
        normalised = _KEYWORD_ALIASES.get(m.lower(), m.lower())
        if normalised in COMBAT_KEYWORDS:
            result.add(normalised)

    return result

"""Tests for keyword parser and CardInstance keyword enrichment."""

from __future__ import annotations

from src.decks.keywords import COMBAT_KEYWORDS, parse_keywords

# ---------------------------------------------------------------------------
# parse_keywords — basic keyword extraction
# ---------------------------------------------------------------------------


class TestParseKeywordsBasic:
    def test_flying_trample(self):
        result = parse_keywords("Flying, trample", None)
        assert result == {"flying", "trample"}

    def test_first_strike(self):
        result = parse_keywords("First strike", None)
        assert result == {"first_strike"}

    def test_double_strike_lifelink(self):
        result = parse_keywords("Double strike, lifelink", None)
        assert result == {"double_strike", "lifelink"}

    def test_flying_reach_deathtouch(self):
        result = parse_keywords("Flying, reach, deathtouch", None)
        assert result == {"flying", "reach", "deathtouch"}

    def test_menace_indestructible(self):
        result = parse_keywords("Menace, indestructible", None)
        assert result == {"menace", "indestructible"}

    def test_hexproof_with_rules_text(self):
        result = parse_keywords("Hexproof\nThis creature can't be blocked.", None)
        assert result == {"hexproof"}

    def test_vigilance_with_rules_text(self):
        result = parse_keywords("Vigilance\nWhen ~ enters the battlefield, draw a card.", None)
        assert result == {"vigilance"}

    def test_single_flying(self):
        result = parse_keywords("Flying", None)
        assert result == {"flying"}

    def test_haste(self):
        result = parse_keywords("Haste", None)
        assert result == {"haste"}

    def test_defender(self):
        result = parse_keywords("Defender, reach", None)
        assert result == {"defender", "reach"}


# ---------------------------------------------------------------------------
# parse_keywords — should NOT match embedded keywords
# ---------------------------------------------------------------------------


class TestParseKeywordsIgnoreRulesText:
    def test_ignore_gains_flying(self):
        result = parse_keywords("Target creature gains flying until end of turn.", None)
        assert result == set()

    def test_ignore_gets_trample(self):
        result = parse_keywords("Target creature gets +2/+2 and gains trample.", None)
        assert result == set()

    def test_ignore_whenever_deals_damage(self):
        result = parse_keywords("Whenever this creature deals combat damage, draw a card.", None)
        assert result == set()

    def test_ignore_when_etb(self):
        result = parse_keywords(
            "When this creature enters the battlefield, destroy target creature.", None
        )
        assert result == set()

    def test_ignore_all_creatures_gain(self):
        result = parse_keywords("All creatures you control gain flying.", None)
        assert result == set()


# ---------------------------------------------------------------------------
# parse_keywords — edge cases
# ---------------------------------------------------------------------------


class TestParseKeywordsEdgeCases:
    def test_none_oracle_text(self):
        result = parse_keywords(None, None)
        assert result == set()

    def test_empty_oracle_text(self):
        result = parse_keywords("", None)
        assert result == set()

    def test_case_insensitive(self):
        result = parse_keywords("FLYING, TRAMPLE", None)
        assert result == {"flying", "trample"}

    def test_mixed_case(self):
        result = parse_keywords("Flying, Trample, Lifelink", None)
        assert result == {"flying", "trample", "lifelink"}

    def test_keyword_before_period(self):
        result = parse_keywords("Flying. This creature can block any creature.", None)
        assert result == {"flying"}

    def test_multiple_keywords_before_newline(self):
        result = parse_keywords("Flying, vigilance, lifelink\nDraw a card.", None)
        assert result == {"flying", "vigilance", "lifelink"}


# ---------------------------------------------------------------------------
# COMBAT_KEYWORDS constant
# ---------------------------------------------------------------------------


class TestCombatKeywords:
    def test_contains_core_keywords(self):
        core = {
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
        }
        assert core.issubset(COMBAT_KEYWORDS)

    def test_contains_utility_keywords(self):
        utility = {"haste", "defender", "flash", "ward", "protection"}
        assert utility.issubset(COMBAT_KEYWORDS)


# ---------------------------------------------------------------------------
# parse_keywords — additional edge cases (QA gap fill)
# ---------------------------------------------------------------------------


class TestParseKeywordsQAGapFill:
    def test_whitespace_only_oracle_text(self):
        result = parse_keywords("   ", None)
        assert result == set()

    def test_flash_keyword(self):
        result = parse_keywords("Flash", None)
        assert result == {"flash"}

    def test_ward_keyword(self):
        result = parse_keywords("Ward\nWhen this creature enters, draw a card.", None)
        assert result == {"ward"}

    def test_protection_keyword(self):
        result = parse_keywords("Protection, flying", None)
        assert result == {"protection", "flying"}

    def test_flash_flying_combo(self):
        result = parse_keywords("Flash, flying", None)
        assert result == {"flash", "flying"}

    def test_all_keywords_on_one_line(self):
        result = parse_keywords("Flying, trample, lifelink, vigilance, haste", None)
        assert result == {"flying", "trample", "lifelink", "vigilance", "haste"}

    def test_keyword_with_trailing_whitespace(self):
        result = parse_keywords("Flying  ", None)
        assert result == {"flying"}

    def test_keyword_with_leading_whitespace(self):
        result = parse_keywords("  Flying", None)
        assert result == {"flying"}

    def test_first_strike_before_rules_text(self):
        """First strike on keyword line, rules text after newline."""
        result = parse_keywords("First strike\nDeal 2 damage to any target.", None)
        assert result == {"first_strike"}

    def test_double_strike_before_period(self):
        result = parse_keywords("Double strike. This creature can't be blocked.", None)
        assert result == {"double_strike"}


# ---------------------------------------------------------------------------
# build_deck keyword enrichment
# ---------------------------------------------------------------------------


class TestBuildDeckKeywords:
    def test_build_deck_populates_keywords(self):
        from src.decks.game_actions import build_deck

        cards = [
            {
                "name_en": "Serra Angel",
                "oracle_text": "Flying, vigilance",
                "type_line": "Creature — Angel",
                "mana_cost": "{3}{W}{W}",
                "quantity": 1,
            },
        ]
        instances = build_deck(cards)
        assert len(instances) == 1
        assert instances[0].keywords == {"flying", "vigilance"}

    def test_build_deck_no_oracle_text(self):
        from src.decks.game_actions import build_deck

        cards = [
            {
                "name_en": "Forest",
                "type_line": "Basic Land — Forest",
                "quantity": 1,
            },
        ]
        instances = build_deck(cards)
        assert len(instances) == 1
        assert instances[0].keywords == set()

    def test_build_deck_rules_text_no_keywords(self):
        from src.decks.game_actions import build_deck

        cards = [
            {
                "name_en": "Ravenous Chupacabra",
                "oracle_text": (
                    "When Ravenous Chupacabra enters the battlefield, "
                    "destroy target creature an opponent controls."
                ),
                "type_line": "Creature — Beast Horror",
                "mana_cost": "{2}{B}{B}",
                "quantity": 1,
            },
        ]
        instances = build_deck(cards)
        assert len(instances) == 1
        assert instances[0].keywords == set()


# ---------------------------------------------------------------------------
# CardInstance.to_dict includes keywords
# ---------------------------------------------------------------------------


class TestCardInstanceToDict:
    def test_to_dict_includes_sorted_keywords(self):
        from src.decks.game_state import CardInstance

        ci = CardInstance(name="Test")
        ci.keywords = {"trample", "flying", "lifelink"}
        d = ci.to_dict()
        assert d["keywords"] == ["flying", "lifelink", "trample"]

    def test_to_dict_empty_keywords(self):
        from src.decks.game_state import CardInstance

        ci = CardInstance(name="Test")
        d = ci.to_dict()
        assert d["keywords"] == []

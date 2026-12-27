"""AI Player for goldfish and duel modes.

Heuristic-based decision engine that can:
- Evaluate opening hands and decide mulligan
- Play lands optimally (color-fixing priority)
- Cast spells in priority order (ramp > threats > utility)
- Make combat decisions (attack/block)
- Provide reasoning for every decision (audit trail)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.decks.game_state import CardInstance, GameState, PlayerState

_MANA_SYMBOL_RE = re.compile(r"\{([^}]+)\}")
_COLOR_PIPS = {"W", "U", "B", "R", "G"}


# ---------------------------------------------------------------------------
# AI Decision record
# ---------------------------------------------------------------------------


@dataclass
class AIDecision:
    """A single AI decision with reasoning."""

    action: str  # play_land, cast, tap, attack, block, pass, mulligan
    card_id: str | None = None
    card_name: str | None = None
    target_zone: str | None = None
    reasoning: str = ""
    priority: int = 0  # higher = do first


@dataclass
class AITurnPlan:
    """Full plan for an AI turn."""

    decisions: list[AIDecision] = field(default_factory=list)
    turn: int = 0
    phase: str = ""


# ---------------------------------------------------------------------------
# Card evaluation helpers
# ---------------------------------------------------------------------------


def _card_cmc(card: CardInstance) -> int:
    return card.cmc


def _is_creature(card: CardInstance) -> bool:
    return bool(card.type_line and re.search(r"\bCreature\b", card.type_line, re.IGNORECASE))


def _is_instant(card: CardInstance) -> bool:
    return bool(card.type_line and re.search(r"\bInstant\b", card.type_line, re.IGNORECASE))


def _is_sorcery(card: CardInstance) -> bool:
    return bool(card.type_line and re.search(r"\bSorcery\b", card.type_line, re.IGNORECASE))


def _is_artifact(card: CardInstance) -> bool:
    return bool(card.type_line and re.search(r"\bArtifact\b", card.type_line, re.IGNORECASE))


def _is_enchantment(card: CardInstance) -> bool:
    return bool(card.type_line and re.search(r"\bEnchantment\b", card.type_line, re.IGNORECASE))


def _is_ramp_card(card: CardInstance) -> bool:
    """Check if card is a mana rock / ramp piece."""
    name = card.name.lower()
    ramp_names = [
        "sol ring",
        "mana crypt",
        "arcane signet",
        "commander's sphere",
        "mind stone",
        "fellwar stone",
        "thought vessel",
        "cultivate",
        "kodama's reach",
        "rampant growth",
        "three visits",
        "nature's lore",
        "farseek",
        "sakura-tribe elder",
        "llanowar elves",
        "birds of paradise",
        "elvish mystic",
        "fyndhorn elves",
    ]
    if any(r in name for r in ramp_names):
        return True
    # Low-cost artifacts are probably rocks
    if _is_artifact(card) and card.cmc <= 2 and card.cmc > 0:
        return True
    return False


def _is_removal(card: CardInstance) -> bool:
    """Heuristic: check if card is likely removal."""
    name = card.name.lower()
    removal_words = [
        "bolt",
        "path",
        "swords to",
        "wrath",
        "damnation",
        "destroy",
        "exile",
        "murder",
        "terminate",
        "doom blade",
        "chaos warp",
        "beast within",
        "generous gift",
        "go for the throat",
        "fatal push",
    ]
    return any(r in name for r in removal_words)


def _creature_power(card: CardInstance) -> int:
    """Get creature power as int."""
    try:
        return int(card.power) if card.power else 0
    except ValueError:
        return 0


def _creature_toughness(card: CardInstance) -> int:
    try:
        return int(card.toughness) if card.toughness else 0
    except ValueError:
        return 0


def _available_mana(player: PlayerState) -> int:
    """Count available mana from untapped lands + rocks."""
    lands = sum(1 for c in player.battlefield if c.is_land and not c.tapped)
    # Simplified: each non-land, non-creature artifact gives ~2 mana
    rocks = sum(
        1 for c in player.battlefield if _is_ramp_card(c) and not c.tapped and not c.is_land
    )
    return lands + rocks * 2


def _land_produces_colors(card: CardInstance) -> set[str]:
    """Infer color production from land type."""
    type_line = (card.type_line or "").lower()
    name = card.name.lower()
    colors: set[str] = set()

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

    any_color_names = [
        "command tower",
        "mana confluence",
        "city of brass",
        "cavern of souls",
        "reflecting pool",
    ]
    if any(n in name for n in any_color_names):
        colors = {"W", "U", "B", "R", "G"}

    if not colors:
        colors.add("C")
    return colors


# ---------------------------------------------------------------------------
# AI Player class
# ---------------------------------------------------------------------------


class AIPlayer:
    """Heuristic AI for goldfish and duel play."""

    def __init__(self, difficulty: str = "basic"):
        self.difficulty = difficulty  # basic, intermediate, advanced

    # -------------------------------------------------------------------
    # Mulligan
    # -------------------------------------------------------------------

    def evaluate_hand(self, hand: list[CardInstance]) -> float:
        """Evaluate opening hand quality 0.0-1.0."""
        land_count = sum(1 for c in hand if c.is_land)

        # Base quality by land count
        quality_table = [0.0, 0.3, 0.85, 1.0, 0.8, 0.4, 0.15, 0.05]
        if land_count >= len(quality_table):
            base = quality_table[-1]
        else:
            base = quality_table[land_count]

        # Bonus for low-CMC spells
        low_cmc = [c for c in hand if not c.is_land and c.cmc <= 2]
        if low_cmc:
            base = min(base + 0.1, 1.0)

        # Bonus for ramp
        ramp = [c for c in hand if _is_ramp_card(c)]
        if ramp and land_count >= 2:
            base = min(base + 0.05, 1.0)

        return round(base, 4)

    def should_mulligan(self, hand: list[CardInstance], mulligans_taken: int) -> tuple[bool, str]:
        """Decide whether to mulligan. Returns (should_mull, reasoning)."""
        if mulligans_taken >= 3:
            return False, "Keeping at 4 cards — can't afford another mulligan"

        quality = self.evaluate_hand(hand)
        land_count = sum(1 for c in hand if c.is_land)

        thresholds = [0.5, 0.35, 0.2]
        threshold = thresholds[min(mulligans_taken, 2)]

        if quality < threshold:
            return True, (
                f"Hand quality {quality:.0%} below threshold {threshold:.0%}. "
                f"{land_count} lands in hand."
            )
        return False, (
            f"Keeping: quality {quality:.0%} >= {threshold:.0%}. "
            f"{land_count} lands, {len(hand) - land_count} spells."
        )

    def choose_cards_to_bottom(
        self,
        hand: list[CardInstance],
        count: int,
    ) -> list[str]:
        """Choose which cards to put on bottom after mulligan."""
        if count <= 0:
            return []

        # Sort: keep lands (up to 3) and low-CMC spells
        # Bottom: highest CMC non-essential cards
        scored = []
        for card in hand:
            if card.is_land:
                # Keep lands, but bottom extras above 3
                land_count = sum(1 for c in hand if c.is_land)
                score = 100 if land_count <= 3 else 50
            elif _is_ramp_card(card):
                score = 90  # Keep ramp
            elif card.cmc <= 2:
                score = 80  # Keep cheap spells
            elif _is_removal(card):
                score = 70  # Keep removal
            else:
                score = max(0, 50 - card.cmc * 5)  # Bottom expensive stuff
            scored.append((card, score))

        # Sort by score ascending (worst first = bottom first)
        scored.sort(key=lambda x: x[1])
        return [card.instance_id for card, _ in scored[:count]]

    # -------------------------------------------------------------------
    # Main phase planning
    # -------------------------------------------------------------------

    def plan_turn(
        self,
        state: GameState,
        player_idx: int = 0,
    ) -> AITurnPlan:
        """Plan all actions for a turn."""
        player = state.players[player_idx]
        plan = AITurnPlan(turn=state.turn, phase=state.phase.value)

        # 1. Play a land
        land_decision = self._choose_land(player)
        if land_decision:
            plan.decisions.append(land_decision)

        # 2. Cast spells (prioritized)
        mana = _available_mana(player) + (1 if land_decision else 0)
        cast_decisions = self._choose_spells(player, mana)
        plan.decisions.extend(cast_decisions)

        # 3. Combat (attack with all creatures for goldfish)
        attack_decisions = self._plan_attacks(player)
        plan.decisions.extend(attack_decisions)

        return plan

    def _choose_land(self, player: PlayerState) -> AIDecision | None:
        """Choose which land to play from hand."""
        lands_in_hand = [c for c in player.hand if c.is_land]
        if not lands_in_hand:
            return None

        # Priority: utility lands first, then basics
        # For now, just play the first non-basic, or first basic
        non_basics = [c for c in lands_in_hand if "basic" not in (c.type_line or "").lower()]
        if non_basics:
            choice = non_basics[0]
            reason = f"Playing utility land {choice.name} for maximum value"
        else:
            choice = lands_in_hand[0]
            reason = f"Playing {choice.name} — basic land drop"

        return AIDecision(
            action="play_land",
            card_id=choice.instance_id,
            card_name=choice.name,
            reasoning=reason,
            priority=100,
        )

    def _choose_spells(
        self,
        player: PlayerState,
        total_mana: int,
    ) -> list[AIDecision]:
        """Choose which spells to cast, in priority order."""
        spells = [c for c in player.hand if not c.is_land]
        if not spells:
            return []

        # Score each spell
        scored: list[tuple[CardInstance, int, str]] = []
        for card in spells:
            if card.cmc > total_mana:
                continue

            score = 0
            reason_parts = []

            # Commander from command zone gets high priority
            if card.is_commander:
                score += 50
                reason_parts.append("Commander")

            # Ramp is highest priority early game
            if _is_ramp_card(card):
                score += 80
                reason_parts.append("Mana acceleration")

            # Creatures by power
            elif _is_creature(card):
                power = _creature_power(card)
                score += 30 + power * 5
                reason_parts.append(f"Creature {power}P")

            # Removal
            elif _is_removal(card):
                score += 60
                reason_parts.append("Removal spell")

            # Enchantments/other
            elif _is_enchantment(card):
                score += 40
                reason_parts.append("Enchantment")

            # Other
            else:
                score += 20
                reason_parts.append(f"Utility (CMC {card.cmc})")

            # Mana efficiency bonus
            if card.cmc > 0:
                efficiency = card.cmc / total_mana if total_mana > 0 else 0
                if efficiency > 0.5:
                    score += 10
                    reason_parts.append("Good mana usage")

            scored.append((card, score, ", ".join(reason_parts)))

        # Sort by score descending
        scored.sort(key=lambda x: -x[1])

        decisions = []
        remaining_mana = total_mana

        for card, score, reason in scored:
            if card.cmc <= remaining_mana:
                from_zone = "hand"
                # Check if card is in command zone
                if card.is_commander and card in player.command_zone:
                    from_zone = "command_zone"

                decisions.append(
                    AIDecision(
                        action="cast",
                        card_id=card.instance_id,
                        card_name=card.name,
                        target_zone=from_zone,
                        reasoning=f"Cast {card.name} (CMC {card.cmc}): {reason}",
                        priority=score,
                    )
                )
                remaining_mana -= card.cmc

        return decisions

    def _plan_attacks(self, player: PlayerState) -> list[AIDecision]:
        """Plan combat attacks (goldfish: attack with everything)."""
        decisions = []
        creatures = [c for c in player.battlefield if _is_creature(c) and not c.tapped]

        for creature in creatures:
            power = _creature_power(creature)
            if power > 0:
                decisions.append(
                    AIDecision(
                        action="attack",
                        card_id=creature.instance_id,
                        card_name=creature.name,
                        reasoning=(
                            f"Attack with {creature.name} ({power}/{_creature_toughness(creature)})"
                        ),
                        priority=power,
                    )
                )

        return decisions

    # -------------------------------------------------------------------
    # Full AI goldfish turn execution
    # -------------------------------------------------------------------

    def execute_goldfish_turn(
        self,
        state: GameState,
        player_idx: int = 0,
    ) -> list[AIDecision]:
        """Execute a complete AI goldfish turn.

        Returns list of decisions made with reasoning.
        """
        from src.decks.game_actions import (
            cast_spell,
            next_turn,
            play_land,
        )

        # Advance to next turn (untap + draw)
        next_turn(state)

        player = state.players[player_idx]
        all_decisions: list[AIDecision] = []

        # Plan the turn
        plan = self.plan_turn(state, player_idx)

        # Execute land play
        for decision in plan.decisions:
            if decision.action == "play_land" and decision.card_id:
                result = play_land(state, decision.card_id, player_idx)
                if result:
                    all_decisions.append(decision)

        # Recalculate mana after land
        mana = _available_mana(player)

        # Also check command zone for commander cast
        cmd_castable = [c for c in player.command_zone if c.cmc <= mana]

        # Execute spell casts
        for decision in plan.decisions:
            if decision.action == "cast" and decision.card_id:
                from_zone = decision.target_zone or "hand"
                result = cast_spell(state, decision.card_id, player_idx, from_zone)
                if result:
                    all_decisions.append(decision)
                    mana -= _card_cmc(
                        next(
                            (c for c in player.battlefield if c.instance_id == decision.card_id),
                            CardInstance(cmc=0),
                        )
                    )

        # Try to cast commander if not already in plan
        if cmd_castable:
            for cmd in cmd_castable:
                already_planned = any(d.card_id == cmd.instance_id for d in plan.decisions)
                if not already_planned and cmd.cmc <= mana:
                    result = cast_spell(state, cmd.instance_id, player_idx, "command_zone")
                    if result:
                        all_decisions.append(
                            AIDecision(
                                action="cast",
                                card_id=cmd.instance_id,
                                card_name=cmd.name,
                                target_zone="command_zone",
                                reasoning=(
                                    f"Cast commander {cmd.name} (CMC {cmd.cmc}) from command zone"
                                ),
                                priority=90,
                            )
                        )
                        mana -= cmd.cmc

        # Record attacks (for goldfish, just note the damage)
        for decision in plan.decisions:
            if decision.action == "attack":
                all_decisions.append(decision)

        return all_decisions

    # -------------------------------------------------------------------
    # Opponent-aware methods (duel mode)
    # -------------------------------------------------------------------

    def evaluate_board_threat(self, opponent: PlayerState) -> int:
        """Sum of creature power on opponent's battlefield (potential damage)."""
        return sum(_creature_power(c) for c in opponent.battlefield if _is_creature(c))

    def plan_blocks(
        self,
        state: GameState,
        player_idx: int,
        attacker_ids: list[str],
    ) -> dict[str, list[str]]:
        """Decide how to block incoming attackers.

        Returns mapping of attacker_id -> [blocker_id].
        Each blocker is used at most once.
        """
        if not attacker_ids:
            return {}

        player = state.players[player_idx]
        opponent_idx = 1 - player_idx
        opponent = state.players[opponent_idx]

        # Resolve attacker CardInstances from opponent's battlefield
        attackers: list[CardInstance] = []
        for aid in attacker_ids:
            card = next((c for c in opponent.battlefield if c.instance_id == aid), None)
            if card:
                attackers.append(card)

        # Available blockers: untapped creatures on our battlefield
        available_blockers = [c for c in player.battlefield if _is_creature(c) and not c.tapped]

        blocks: dict[str, list[str]] = {}
        used_blockers: set[str] = set()

        # Sort attackers by power descending — block the biggest threats first
        attackers.sort(key=lambda c: _creature_power(c), reverse=True)

        # Calculate if lethal damage is incoming (unblocked)
        total_attack_power = sum(_creature_power(a) for a in attackers)
        lethal_incoming = total_attack_power >= player.life

        for attacker in attackers:
            a_power = _creature_power(attacker)
            a_toughness = _creature_toughness(attacker)

            best_blocker: CardInstance | None = None
            best_score = -1

            for blocker in available_blockers:
                if blocker.instance_id in used_blockers:
                    continue

                b_power = _creature_power(blocker)
                b_toughness = _creature_toughness(blocker)

                # Don't block with commander unless lethal damage incoming
                if blocker.is_commander and not lethal_incoming:
                    continue

                score = 0

                # Blocker survives: toughness > attacker power
                if b_toughness > a_power:
                    score += 10

                # Blocker can kill attacker: power >= attacker toughness
                if b_power >= a_toughness:
                    score += 8

                # Prevent significant damage (attacker power >= 4)
                if a_power >= 4:
                    score += 5

                # Only block if at least one heuristic fires
                if score == 0:
                    continue

                if score > best_score:
                    best_score = score
                    best_blocker = blocker

            if best_blocker is not None:
                blocks[attacker.instance_id] = [best_blocker.instance_id]
                used_blockers.add(best_blocker.instance_id)

        return blocks

    def plan_duel_turn(
        self,
        state: GameState,
        player_idx: int,
    ) -> AITurnPlan:
        """Plan a duel turn. For basic difficulty, delegates to plan_turn()."""
        return self.plan_turn(state, player_idx)

    def execute_duel_turn(
        self,
        state: GameState,
        player_idx: int,
    ) -> list[AIDecision]:
        """Execute a duel turn: land + spells + attack declarations.

        Unlike execute_goldfish_turn(), this does NOT call next_turn() —
        the duel engine handles turn advancement. Returns decisions
        including attack declarations (not executed — duel engine handles
        combat).
        """
        from src.decks.game_actions import cast_spell, play_land

        player = state.players[player_idx]
        all_decisions: list[AIDecision] = []

        # Plan the turn
        plan = self.plan_duel_turn(state, player_idx)

        # Execute land play
        for decision in plan.decisions:
            if decision.action == "play_land" and decision.card_id:
                result = play_land(state, decision.card_id, player_idx)
                if result:
                    all_decisions.append(decision)

        # Recalculate mana after land
        mana = _available_mana(player)

        # Execute spell casts
        for decision in plan.decisions:
            if decision.action == "cast" and decision.card_id:
                from_zone = decision.target_zone or "hand"
                result = cast_spell(state, decision.card_id, player_idx, from_zone)
                if result:
                    all_decisions.append(decision)
                    mana -= _card_cmc(
                        next(
                            (c for c in player.battlefield if c.instance_id == decision.card_id),
                            CardInstance(cmc=0),
                        )
                    )

        # Also try commander from command zone
        cmd_castable = [c for c in player.command_zone if c.cmc <= mana]
        for cmd in cmd_castable:
            already_planned = any(d.card_id == cmd.instance_id for d in plan.decisions)
            if not already_planned and cmd.cmc <= mana:
                result = cast_spell(state, cmd.instance_id, player_idx, "command_zone")
                if result:
                    all_decisions.append(
                        AIDecision(
                            action="cast",
                            card_id=cmd.instance_id,
                            card_name=cmd.name,
                            target_zone="command_zone",
                            reasoning=(
                                f"Cast commander {cmd.name} (CMC {cmd.cmc})" " from command zone"
                            ),
                            priority=90,
                        )
                    )
                    mana -= cmd.cmc

        # Declare attacks (decisions only — duel engine executes combat)
        for decision in plan.decisions:
            if decision.action == "attack":
                all_decisions.append(decision)

        return all_decisions

    def run_goldfish(
        self,
        state: GameState,
        max_turns: int = 10,
        player_idx: int = 0,
    ) -> list[AITurnPlan]:
        """Run a complete goldfish game for N turns.

        Returns turn-by-turn plans with all decisions and reasoning.
        """
        all_turns: list[AITurnPlan] = []

        for turn_num in range(1, max_turns + 1):
            decisions = self.execute_goldfish_turn(state, player_idx)

            # Calculate damage dealt this turn
            creatures = [
                c for c in state.players[player_idx].battlefield if _is_creature(c) and not c.tapped
            ]
            total_damage = sum(_creature_power(c) for c in creatures)

            turn_plan = AITurnPlan(
                turn=turn_num + 1,  # +1 because initialize starts at turn 1
                phase="main1",
                decisions=decisions,
            )

            if total_damage > 0:
                turn_plan.decisions.append(
                    AIDecision(
                        action="combat_damage",
                        reasoning=(f"Deal {total_damage} damage ({len(creatures)} attackers)"),
                    )
                )

            all_turns.append(turn_plan)

        return all_turns

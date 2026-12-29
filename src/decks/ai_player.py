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
    if card.type_line and re.search(r"\bCreature\b", card.type_line, re.IGNORECASE):
        return True
    # Fallback: if no type_line but has power/toughness, treat as creature
    if card.power is not None and card.toughness is not None:
        return True
    return False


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


def _effective_power(card: CardInstance) -> int:
    """Get creature power including +1/+1 and -1/-1 counters."""
    base = _creature_power(card)
    counters = getattr(card, "counters", None) or {}
    base += counters.get("+1/+1", 0)
    base -= counters.get("-1/-1", 0)
    return max(0, base)


def _effective_toughness(card: CardInstance) -> int:
    """Get creature toughness including +1/+1 and -1/-1 counters."""
    base = _creature_toughness(card)
    counters = getattr(card, "counters", None) or {}
    base += counters.get("+1/+1", 0)
    base -= counters.get("-1/-1", 0)
    return max(0, base)


def _available_mana(player: PlayerState) -> int:
    """Count available mana from untapped lands + rocks."""
    lands = sum(1 for c in player.battlefield if c.is_land and not c.tapped)
    # Simplified: each non-land, non-creature artifact gives ~1 mana
    rocks = sum(
        1 for c in player.battlefield if _is_ramp_card(c) and not c.tapped and not c.is_land
    )
    return lands + rocks


def _tap_lands_for_mana(player: PlayerState, amount: int) -> None:
    """Tap untapped lands/rocks to pay for a spell.

    Taps mana rocks first (preserve lands for flexibility), then lands.
    """
    remaining = amount
    # Tap rocks first
    for card in player.battlefield:
        if remaining <= 0:
            break
        if _is_ramp_card(card) and not card.tapped and not card.is_land:
            card.tapped = True
            remaining -= 1
    # Then tap lands
    for card in player.battlefield:
        if remaining <= 0:
            break
        if card.is_land and not card.tapped:
            card.tapped = True
            remaining -= 1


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
        self.difficulty = difficulty  # basic, intermediate, expert
        self.mana_enabled = False  # F217: set from DuelState.mana_enabled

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

        # 3. Combat (attack with all eligible creatures for goldfish)
        attack_decisions = self._plan_attacks(player, state.turn)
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
            # Mana-aware castability check (F217)
            if self.mana_enabled:
                if not self._can_cast_with_mana(card, player):
                    continue
            else:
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

    # -------------------------------------------------------------------
    # Attack eligibility
    # -------------------------------------------------------------------

    @staticmethod
    def _can_attack(card: CardInstance, current_turn: int = 0) -> bool:
        """Check if a creature can legally attack.

        A creature cannot attack if:
        - It is tapped
        - It has the defender keyword
        - It has summoning sickness (entered this turn, no haste)
        """
        if card.tapped:
            return False
        if "defender" in (card.keywords or set()):
            return False
        # Summoning sickness: entered_turn == current_turn and no haste
        if current_turn > 0 and getattr(card, "entered_turn", 0) >= current_turn:
            if "haste" not in (card.keywords or set()):
                return False
        return True

    def _plan_attacks(
        self,
        player: PlayerState,
        current_turn: int = 0,
    ) -> list[AIDecision]:
        """Plan combat attacks (goldfish: attack with everything eligible)."""
        decisions = []
        creatures = [c for c in player.battlefield if _is_creature(c)]

        for creature in creatures:
            if not self._can_attack(creature, current_turn):
                continue
            power = _effective_power(creature)
            if power > 0:
                decisions.append(
                    AIDecision(
                        action="attack",
                        card_id=creature.instance_id,
                        card_name=creature.name,
                        reasoning=(
                            f"Attack with {creature.name} "
                            f"({power}/{_effective_toughness(creature)})"
                        ),
                        priority=power,
                    )
                )

        return decisions

    # -------------------------------------------------------------------
    # Mana-aware helpers (F217)
    # -------------------------------------------------------------------

    def _can_cast_with_mana(self, card: CardInstance, player: PlayerState) -> bool:
        """Check if the AI can cast a card given current mana state."""
        if self.mana_enabled:
            from src.decks.mana_system import auto_tap_lands, parse_mana_cost

            cost = parse_mana_cost(card.mana_cost)
            lands = [
                {
                    "instance_id": c.instance_id,
                    "type_line": c.type_line,
                    "oracle_text": c.card_data.get("oracle_text"),
                    "tapped": c.tapped,
                }
                for c in player.battlefield
                if c.is_land
            ]
            return bool(auto_tap_lands(lands, cost))
        return card.cmc <= _available_mana(player)

    # -------------------------------------------------------------------
    # Equipment planning (intermediate+ only)
    # -------------------------------------------------------------------

    def _plan_equipment(self, player: PlayerState) -> list[AIDecision]:
        """Plan equipment attachments. Equip to best unequipped creature.

        Only called for intermediate and expert difficulty levels.
        """
        decisions: list[AIDecision] = []

        # Find unattached equipment on the battlefield
        equipment = [
            c
            for c in player.battlefield
            if c.permanent_info.get("is_equipment", False) and not c.attached_to
        ]
        if not equipment:
            return decisions

        # Find creatures that can be equipped (untapped, on battlefield)
        creatures = [c for c in player.battlefield if _is_creature(c) and not c.tapped]
        if not creatures:
            return decisions

        # Sort creatures by effective power descending — equip the strongest
        creatures.sort(key=lambda c: _effective_power(c), reverse=True)
        best = creatures[0]

        for equip in equipment:
            decisions.append(
                AIDecision(
                    action="equip",
                    card_id=equip.instance_id,
                    card_name=equip.name,
                    target_zone=best.instance_id,  # reuse field for target
                    reasoning=f"Equip {equip.name} to {best.name}",
                    priority=20,
                )
            )

        return decisions

    def _plan_instant_responses(
        self,
        game: GameState,
        player_idx: int,
        stack_items: list,
    ) -> list[AIDecision]:
        """Decide whether to respond to stack items with instants.

        Basic: never responds (always passes).
        Intermediate: responds with counterspells to expensive spells.
        Expert: evaluates stack context, holds instants for optimal timing.
        """
        if self.difficulty == "basic":
            return []

        player = game.players[player_idx]
        instants_in_hand = [c for c in player.hand if c.is_instant_speed]
        if not instants_in_hand:
            return []

        decisions: list[AIDecision] = []

        # Check top of stack for something worth countering
        if not stack_items:
            return []

        top_item = stack_items[-1]  # top of LIFO stack
        top_cmc = 0
        if hasattr(top_item, "mana_cost_str") and top_item.mana_cost_str:
            from src.decks.mana_system import parse_mana_cost

            top_cmc = parse_mana_cost(top_item.mana_cost_str).cmc

        # Intermediate: counter spells with CMC >= 4
        if self.difficulty == "intermediate":
            for card in instants_in_hand:
                oracle = card.card_data.get("oracle_text", "")
                if "counter target spell" in oracle.lower() and top_cmc >= 4:
                    # Check if we can pay for the counterspell
                    if not self._can_cast_with_mana(card, player):
                        continue

                    decisions.append(
                        AIDecision(
                            action="respond_instant",
                            card_id=card.instance_id,
                            card_name=card.name,
                            reasoning=(
                                f"Counter {top_item.card_name} (CMC {top_cmc}) " f"with {card.name}"
                            ),
                            priority=90,
                        )
                    )
                    break  # Only one response at a time

        # Expert: also respond with removal/instants based on threat
        elif self.difficulty == "expert":
            for card in instants_in_hand:
                oracle = card.card_data.get("oracle_text", "")
                # Counterspells
                if "counter target spell" in oracle.lower() and top_cmc >= 3:
                    if self._can_cast_with_mana(card, player):
                        decisions.append(
                            AIDecision(
                                action="respond_instant",
                                card_id=card.instance_id,
                                card_name=card.name,
                                reasoning=(
                                    f"Counter {top_item.card_name} (CMC {top_cmc}) "
                                    f"— high-value target"
                                ),
                                priority=95,
                            )
                        )
                        break
                # Instant-speed removal
                elif _is_removal(card) and card.is_instant_speed:
                    if self._can_cast_with_mana(card, player):
                        decisions.append(
                            AIDecision(
                                action="respond_instant",
                                card_id=card.instance_id,
                                card_name=card.name,
                                reasoning=f"Respond with removal {card.name}",
                                priority=80,
                            )
                        )
                        break

        return decisions

    def _should_hold_mana(
        self,
        game: GameState,
        player_idx: int,
    ) -> bool:
        """Expert AI: decide whether to leave mana untapped for instant responses."""
        if self.difficulty != "expert":
            return False

        player = game.players[player_idx]
        instants = [c for c in player.hand if c.is_instant_speed]
        if not instants:
            return False

        # Check if any instant is affordable
        cheapest_instant_cmc = min(c.cmc for c in instants)
        available = _available_mana(player)

        return cheapest_instant_cmc <= available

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
        if self.difficulty == "expert":
            return self._plan_blocks_expert(state, player_idx, attacker_ids)
        if self.difficulty == "intermediate":
            return self._plan_blocks_intermediate(state, player_idx, attacker_ids)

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

    # -------------------------------------------------------------------
    # Threat assessment (intermediate+)
    # -------------------------------------------------------------------

    def _evaluate_threat(self, card: CardInstance) -> int:
        """Score a creature by threat level for intermediate AI.

        Uses effective power/toughness (counter-aware).
        """
        score = _effective_power(card) * 2 + _effective_toughness(card)
        if card.is_commander:
            score += 20
        keyword_bonuses = {
            "flying": 5,
            "trample": 3,
            "lifelink": 4,
            "deathtouch": 6,
            "first_strike": 3,
            "double_strike": 8,
            "indestructible": 10,
        }
        for kw, bonus in keyword_bonuses.items():
            if kw in card.keywords:
                score += bonus
        return score

    # -------------------------------------------------------------------
    # Intermediate spell casting
    # -------------------------------------------------------------------

    def _choose_spells_intermediate(
        self,
        player: PlayerState,
        total_mana: int,
        opponent: PlayerState,
    ) -> list[AIDecision]:
        """Choose spells with intermediate heuristics.

        - Hold instant-speed removal if opponent has threatening creatures
        - Commander timing: wait if opponent has cards + mana (might have removal)
        """
        spells = [c for c in player.hand if not c.is_land]
        if not spells:
            return []

        # Assess opponent threats
        opp_creatures = [c for c in opponent.battlefield if _is_creature(c)]
        max_opp_threat = max(
            (self._evaluate_threat(c) for c in opp_creatures),
            default=0,
        )
        opponent_has_mana = _available_mana(opponent) >= 2
        opponent_has_cards = len(opponent.hand) > 0

        # Score each spell
        scored: list[tuple[CardInstance, int, str]] = []
        for card in spells:
            if card.cmc > total_mana:
                continue

            score = 0
            reason_parts: list[str] = []

            # Commander timing: don't cast into open mana + cards
            if card.is_commander and opponent_has_mana and opponent_has_cards:
                # Skip commander — opponent might have removal
                reason_parts.append("Holding commander (opponent has cards + mana)")
                continue

            if card.is_commander:
                score += 50
                reason_parts.append("Commander")

            # Hold instant-speed removal if opponent has big threats
            if _is_removal(card) and _is_instant(card) and max_opp_threat >= 8:
                # Hold removal for the right moment
                reason_parts.append("Holding instant removal for threatening creature")
                continue

            # Cast removal on big threats (sorcery-speed or when needed)
            if _is_removal(card) and max_opp_threat >= 8:
                score += 90
                reason_parts.append("Removal targeting high-threat creature")
            elif _is_removal(card):
                score += 60
                reason_parts.append("Removal spell")

            # Ramp is highest priority early game
            if _is_ramp_card(card):
                score += 80
                reason_parts.append("Mana acceleration")
            elif _is_creature(card):
                power = _creature_power(card)
                score += 30 + power * 5
                reason_parts.append(f"Creature {power}P")
            elif _is_enchantment(card):
                score += 40
                reason_parts.append("Enchantment")
            elif not _is_removal(card):
                score += 20
                reason_parts.append(f"Utility (CMC {card.cmc})")

            # Mana efficiency bonus
            if card.cmc > 0 and total_mana > 0:
                efficiency = card.cmc / total_mana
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

    # -------------------------------------------------------------------
    # Intermediate attacks
    # -------------------------------------------------------------------

    def _plan_attacks_intermediate(
        self,
        player: PlayerState,
        opponent: PlayerState,
        current_turn: int = 0,
    ) -> list[AIDecision]:
        """Plan attacks with intermediate heuristics.

        - Don't attack into unfavorable trades
        - Attack with evasion/trample/indestructible more aggressively
        - Alpha strike when total power >= opponent life
        - Respects summoning sickness, defender, and counters
        """
        decisions: list[AIDecision] = []
        creatures = [
            c for c in player.battlefield if _is_creature(c) and self._can_attack(c, current_turn)
        ]

        if not creatures:
            return decisions

        opp_blockers = [c for c in opponent.battlefield if _is_creature(c) and not c.tapped]

        # Alpha strike detection: if total attackable power >= opponent life
        total_power = sum(_creature_power(c) for c in creatures)
        if total_power >= opponent.life:
            for creature in creatures:
                power = _creature_power(creature)
                if power > 0:
                    decisions.append(
                        AIDecision(
                            action="attack",
                            card_id=creature.instance_id,
                            card_name=creature.name,
                            reasoning=(
                                f"Alpha strike with {creature.name} "
                                f"({power}/{_creature_toughness(creature)}) — lethal on board"
                            ),
                            priority=power + 100,
                        )
                    )
            return decisions

        # Evaluate each creature individually
        for creature in creatures:
            power = _creature_power(creature)
            toughness = _creature_toughness(creature)
            if power <= 0:
                continue

            has_flying = "flying" in creature.keywords
            has_trample = "trample" in creature.keywords
            has_first_strike = "first_strike" in creature.keywords
            has_double_strike = "double_strike" in creature.keywords
            has_deathtouch = "deathtouch" in creature.keywords
            has_indestructible = "indestructible" in creature.keywords

            # Check if opponent has a blocker that kills us
            can_be_killed = False
            has_favorable_keyword = (
                has_first_strike or has_double_strike or has_deathtouch or has_indestructible
            )

            # Flying: check if opponent has flyers or reach
            if has_flying:
                flying_or_reach_blockers = [
                    b for b in opp_blockers if "flying" in b.keywords or "reach" in b.keywords
                ]
                if not flying_or_reach_blockers:
                    # Unblockable by ground creatures
                    decisions.append(
                        AIDecision(
                            action="attack",
                            card_id=creature.instance_id,
                            card_name=creature.name,
                            reasoning=(
                                f"Attack with {creature.name} — flying over ground blockers"
                            ),
                            priority=power + 10,
                        )
                    )
                    continue
                # Can be blocked by flyer/reach — check trade
                relevant_blockers = flying_or_reach_blockers
            else:
                relevant_blockers = opp_blockers

            # Check if any relevant blocker can kill our attacker
            for blocker in relevant_blockers:
                b_power = _creature_power(blocker)
                # Blocker kills us if its power >= our toughness
                blocker_kills_us = b_power >= toughness
                # With deathtouch on blocker, any damage kills us
                if "deathtouch" in blocker.keywords and b_power > 0:
                    blocker_kills_us = True

                if blocker_kills_us:
                    can_be_killed = True
                    break

            if can_be_killed and not has_favorable_keyword:
                # Trample: still attack if power significantly exceeds blocker toughness
                if has_trample:
                    min_blocker_toughness = min(_creature_toughness(b) for b in relevant_blockers)
                    if power > min_blocker_toughness:
                        decisions.append(
                            AIDecision(
                                action="attack",
                                card_id=creature.instance_id,
                                card_name=creature.name,
                                reasoning=(
                                    f"Attack with {creature.name} — trample damage goes through"
                                ),
                                priority=power + 5,
                            )
                        )
                        continue
                # Don't attack into unfavorable trade
                continue

            # Safe to attack or has favorable keywords
            reason = f"Attack with {creature.name} ({power}/{toughness})"
            if has_indestructible:
                reason += " — indestructible"
            elif has_first_strike or has_double_strike:
                reason += " — first strike advantage"
            elif has_deathtouch:
                reason += " — deathtouch threat"

            decisions.append(
                AIDecision(
                    action="attack",
                    card_id=creature.instance_id,
                    card_name=creature.name,
                    reasoning=reason,
                    priority=power,
                )
            )

        return decisions

    # -------------------------------------------------------------------
    # Intermediate blocking
    # -------------------------------------------------------------------

    def _plan_blocks_intermediate(
        self,
        state: GameState,
        player_idx: int,
        attacker_ids: list[str],
    ) -> dict[str, list[str]]:
        """Decide how to block with intermediate heuristics.

        - Use deathtouch blocker preferentially against big creatures
        - Don't chump-block first_strike creature (blocker dies before dealing damage)
        - Indestructible creatures always block (they survive)
        - Double-block menace creatures (pick two cheapest blockers)
        """
        if not attacker_ids:
            return {}

        player = state.players[player_idx]
        opponent_idx = 1 - player_idx
        opponent = state.players[opponent_idx]

        attackers: list[CardInstance] = []
        for aid in attacker_ids:
            card = next((c for c in opponent.battlefield if c.instance_id == aid), None)
            if card:
                attackers.append(card)

        available_blockers = [c for c in player.battlefield if _is_creature(c) and not c.tapped]

        blocks: dict[str, list[str]] = {}
        used_blockers: set[str] = set()

        # Sort attackers by threat descending
        attackers.sort(key=lambda c: self._evaluate_threat(c), reverse=True)

        total_attack_power = sum(_creature_power(a) for a in attackers)
        lethal_incoming = total_attack_power >= player.life

        for attacker in attackers:
            a_power = _creature_power(attacker)
            a_toughness = _creature_toughness(attacker)
            attacker_has_first_strike = (
                "first_strike" in attacker.keywords or "double_strike" in attacker.keywords
            )
            attacker_has_menace = "menace" in attacker.keywords

            # Menace: need 2 blockers or none
            if attacker_has_menace:
                eligible = [
                    b
                    for b in available_blockers
                    if b.instance_id not in used_blockers
                    and not (b.is_commander and not lethal_incoming)
                ]
                # Flying check for menace attacker
                if "flying" in attacker.keywords:
                    eligible = [
                        b for b in eligible if "flying" in b.keywords or "reach" in b.keywords
                    ]
                if len(eligible) >= 2:
                    # Pick two cheapest by toughness
                    eligible.sort(key=lambda b: _creature_toughness(b))
                    chosen = eligible[:2]
                    blocks[attacker.instance_id] = [b.instance_id for b in chosen]
                    for b in chosen:
                        used_blockers.add(b.instance_id)
                continue

            best_blocker: CardInstance | None = None
            best_score = -1

            for blocker in available_blockers:
                if blocker.instance_id in used_blockers:
                    continue

                b_power = _creature_power(blocker)
                b_toughness = _creature_toughness(blocker)

                # Don't block with commander unless lethal
                if blocker.is_commander and not lethal_incoming:
                    continue

                # Flying check: only flying/reach can block flyers
                if "flying" in attacker.keywords:
                    if not ("flying" in blocker.keywords or "reach" in blocker.keywords):
                        continue

                score = 0

                # Defenders are meant to block — prioritize them
                if "defender" in (blocker.keywords or set()):
                    score += 12

                # Indestructible creatures always block — they survive everything
                if "indestructible" in blocker.keywords:
                    score += 20

                # Deathtouch blocker vs big creature — excellent trade
                if "deathtouch" in blocker.keywords and a_toughness >= 4:
                    score += 15

                # Don't chump-block first_strike creature
                # (blocker dies in first-strike step before dealing damage)
                if attacker_has_first_strike and a_power >= b_toughness and b_power < a_toughness:
                    # Blocker dies to first strike and can't even trade
                    if "indestructible" not in blocker.keywords:
                        continue

                # Blocker survives
                if b_toughness > a_power:
                    score += 10

                # Blocker can kill attacker
                if b_power >= a_toughness or "deathtouch" in blocker.keywords:
                    score += 8

                # Prevent significant damage
                if a_power >= 4:
                    score += 5

                if score == 0:
                    continue

                if score > best_score:
                    best_score = score
                    best_blocker = blocker

            if best_blocker is not None:
                blocks[attacker.instance_id] = [best_blocker.instance_id]
                used_blockers.add(best_blocker.instance_id)

        return blocks

    # -------------------------------------------------------------------
    # Expert spell casting
    # -------------------------------------------------------------------

    def _choose_spells_expert(
        self,
        player: PlayerState,
        total_mana: int,
        opponent: PlayerState,
    ) -> list[AIDecision]:
        """Choose spells with expert heuristics.

        Builds on intermediate logic, adding:
        - ETB trigger creatures get bonus score
        - Attack trigger creatures get bonus score
        - Lords played when matching creatures exist on board
        - Hold removal when opponent threat is low but they have cards
        - Immediate removal when opponent threat > 15
        """
        from src.decks.triggers import TriggerEffect, TriggerEvent

        spells = [c for c in player.hand if not c.is_land]
        if not spells:
            return []

        # Assess opponent threats
        opp_creatures = [c for c in opponent.battlefield if _is_creature(c)]
        max_opp_threat = max(
            (self._evaluate_threat(c) for c in opp_creatures),
            default=0,
        )
        opponent_has_mana = _available_mana(opponent) >= 2
        opponent_has_cards = len(opponent.hand) > 0

        # Identify creature types already on our board
        our_creatures = [c for c in player.battlefield if _is_creature(c)]
        our_type_lines = " ".join((c.type_line or "").lower() for c in our_creatures)

        scored: list[tuple[CardInstance, int, str]] = []
        for card in spells:
            if card.cmc > total_mana:
                continue

            score = 0
            reason_parts: list[str] = []

            # Commander timing: same as intermediate
            if card.is_commander and opponent_has_mana and opponent_has_cards:
                continue

            if card.is_commander:
                score += 50
                reason_parts.append("Commander")

            # Expert removal logic: threshold-based
            if _is_removal(card):
                if max_opp_threat > 15:
                    score += 95
                    reason_parts.append("Immediate removal — high threat")
                elif max_opp_threat < 15 and opponent_has_cards:
                    # Hold removal for later
                    reason_parts.append("Holding removal — low threat, opponent has cards")
                    continue
                else:
                    score += 60
                    reason_parts.append("Removal spell")

            # Ramp priority
            if _is_ramp_card(card):
                score += 80
                reason_parts.append("Mana acceleration")
            elif _is_creature(card):
                power = _creature_power(card)
                score += 30 + power * 5
                reason_parts.append(f"Creature {power}P")

                # ETB trigger bonuses
                triggers: list = getattr(card, "triggers", [])
                for t in triggers:
                    if t.event == TriggerEvent.ETB:
                        if t.effect == TriggerEffect.DRAW:
                            score += 15 * t.value
                            reason_parts.append(f"ETB draw {t.value}")
                        elif t.effect == TriggerEffect.CREATE_TOKEN:
                            score += 10
                            reason_parts.append("ETB token")
                        elif t.effect == TriggerEffect.DEAL_DAMAGE:
                            score += 8
                            reason_parts.append(f"ETB {t.value} damage")
                        elif t.effect == TriggerEffect.GAIN_LIFE:
                            score += 5
                            reason_parts.append(f"ETB gain {t.value} life")

                # Attack trigger bonus
                for t in triggers:
                    if t.event == TriggerEvent.ATTACKS:
                        score += 12
                        reason_parts.append("Attack trigger (recurring)")
                        break

                # Lord synergy: check if matching creatures exist on board
                statics: list = getattr(card, "static_abilities", [])
                if statics:
                    for sa in statics:
                        if sa.creature_type_filter:
                            if sa.creature_type_filter.lower() in our_type_lines:
                                score += 20
                                reason_parts.append(f"Lord — {sa.creature_type_filter} on board")
                            else:
                                score -= 10
                                reason_parts.append(f"Lord — no {sa.creature_type_filter} on board")
                            break
                        else:
                            # Anthem (no type filter) — always good with creatures
                            if our_creatures:
                                score += 15
                                reason_parts.append("Anthem — creatures on board")
                            break

            elif _is_enchantment(card):
                score += 40
                reason_parts.append("Enchantment")
            elif not _is_removal(card):
                score += 20
                reason_parts.append(f"Utility (CMC {card.cmc})")

            # Mana efficiency bonus
            if card.cmc > 0 and total_mana > 0:
                efficiency = card.cmc / total_mana
                if efficiency > 0.5:
                    score += 10
                    reason_parts.append("Good mana usage")

            scored.append((card, score, ", ".join(reason_parts)))

        scored.sort(key=lambda x: -x[1])

        decisions = []
        remaining_mana = total_mana

        for card, score, reason in scored:
            if card.cmc <= remaining_mana:
                from_zone = "hand"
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

    # -------------------------------------------------------------------
    # Expert attacks
    # -------------------------------------------------------------------

    def _plan_attacks_expert(
        self,
        player: PlayerState,
        opponent: PlayerState,
        current_turn: int = 0,
    ) -> list[AIDecision]:
        """Plan attacks with expert heuristics.

        Builds on intermediate logic, adding:
        - Static buff-aware P/T for trade evaluation
        - Lords (cards with static_abilities) held back unless lethal
        - Attack trigger creatures get +20 priority
        - Respects summoning sickness, defender, and counters
        """
        from src.decks.static_abilities import calculate_static_buffs
        from src.decks.triggers import TriggerEvent

        decisions: list[AIDecision] = []
        creatures = [
            c for c in player.battlefield if _is_creature(c) and self._can_attack(c, current_turn)
        ]

        if not creatures:
            return decisions

        opp_blockers = [c for c in opponent.battlefield if _is_creature(c) and not c.tapped]

        # Calculate buff-aware power/toughness
        buffs = calculate_static_buffs(player.battlefield, 0)
        opp_buffs = calculate_static_buffs(opponent.battlefield, 0)

        def _buffed_power(card: CardInstance, buff_map: dict) -> int:
            base = _creature_power(card)
            p_bonus, _, _ = buff_map.get(card.instance_id, (0, 0, set()))
            return base + p_bonus

        def _buffed_toughness(card: CardInstance, buff_map: dict) -> int:
            base = _creature_toughness(card)
            _, t_bonus, _ = buff_map.get(card.instance_id, (0, 0, set()))
            return base + t_bonus

        # Alpha strike: buffed total power >= opponent life
        total_power = sum(_buffed_power(c, buffs) for c in creatures)
        if total_power >= opponent.life:
            for creature in creatures:
                power = _buffed_power(creature, buffs)
                if power > 0:
                    decisions.append(
                        AIDecision(
                            action="attack",
                            card_id=creature.instance_id,
                            card_name=creature.name,
                            reasoning=(
                                f"Alpha strike with {creature.name} "
                                f"({power}/{_buffed_toughness(creature, buffs)}) "
                                f"— lethal on board"
                            ),
                            priority=power + 100,
                        )
                    )
            return decisions

        # Per-creature evaluation
        for creature in creatures:
            power = _buffed_power(creature, buffs)
            toughness = _buffed_toughness(creature, buffs)
            if power <= 0:
                continue

            # Lords stay back unless going for lethal (already handled above)
            statics: list = getattr(creature, "static_abilities", [])
            if statics:
                continue  # Hold lords back — their buff is more valuable

            has_flying = "flying" in creature.keywords
            has_trample = "trample" in creature.keywords
            has_first_strike = "first_strike" in creature.keywords
            has_double_strike = "double_strike" in creature.keywords
            has_deathtouch = "deathtouch" in creature.keywords
            has_indestructible = "indestructible" in creature.keywords
            has_favorable_keyword = (
                has_first_strike or has_double_strike or has_deathtouch or has_indestructible
            )

            # Attack trigger bonus
            triggers: list = getattr(creature, "triggers", [])
            attack_trigger_bonus = 0
            for t in triggers:
                if t.event == TriggerEvent.ATTACKS:
                    attack_trigger_bonus = 20
                    break

            # Flying evasion check
            if has_flying:
                flying_or_reach = [
                    b for b in opp_blockers if "flying" in b.keywords or "reach" in b.keywords
                ]
                if not flying_or_reach:
                    decisions.append(
                        AIDecision(
                            action="attack",
                            card_id=creature.instance_id,
                            card_name=creature.name,
                            reasoning=(
                                f"Attack with {creature.name} — flying over ground blockers"
                            ),
                            priority=power + 10 + attack_trigger_bonus,
                        )
                    )
                    continue
                relevant_blockers = flying_or_reach
            else:
                relevant_blockers = opp_blockers

            # Check if any blocker can kill us (buff-aware)
            can_be_killed = False
            for blocker in relevant_blockers:
                b_power = _buffed_power(blocker, opp_buffs)
                if "deathtouch" in blocker.keywords and b_power > 0:
                    can_be_killed = True
                    break
                if b_power >= toughness:
                    can_be_killed = True
                    break

            if can_be_killed and not has_favorable_keyword:
                if has_trample:
                    min_blocker_t = min(_buffed_toughness(b, opp_buffs) for b in relevant_blockers)
                    if power > min_blocker_t:
                        decisions.append(
                            AIDecision(
                                action="attack",
                                card_id=creature.instance_id,
                                card_name=creature.name,
                                reasoning=(
                                    f"Attack with {creature.name} — trample damage goes through"
                                ),
                                priority=power + 5 + attack_trigger_bonus,
                            )
                        )
                        continue
                # Attack trigger creatures still attack if trigger is valuable enough
                if attack_trigger_bonus >= 20:
                    decisions.append(
                        AIDecision(
                            action="attack",
                            card_id=creature.instance_id,
                            card_name=creature.name,
                            reasoning=(
                                f"Attack with {creature.name} — trigger value outweighs risk"
                            ),
                            priority=power + attack_trigger_bonus,
                        )
                    )
                    continue
                # Don't attack into unfavorable trade
                continue

            # Safe to attack or favorable keywords
            reason = f"Attack with {creature.name} ({power}/{toughness})"
            bonus = attack_trigger_bonus
            if has_indestructible:
                reason += " — indestructible"
            elif has_first_strike or has_double_strike:
                reason += " — first strike advantage"
            elif has_deathtouch:
                reason += " — deathtouch threat"

            decisions.append(
                AIDecision(
                    action="attack",
                    card_id=creature.instance_id,
                    card_name=creature.name,
                    reasoning=reason,
                    priority=power + bonus,
                )
            )

        return decisions

    # -------------------------------------------------------------------
    # Expert blocking
    # -------------------------------------------------------------------

    def _plan_blocks_expert(
        self,
        state: GameState,
        player_idx: int,
        attacker_ids: list[str],
    ) -> dict[str, list[str]]:
        """Decide how to block with expert heuristics.

        Builds on intermediate logic, adding:
        - Block creatures with attack triggers preferentially (deny trigger)
        - Buff-aware P/T for trade evaluation via calculate_static_buffs
        """
        from src.decks.static_abilities import calculate_static_buffs
        from src.decks.triggers import TriggerEvent

        if not attacker_ids:
            return {}

        player = state.players[player_idx]
        opponent_idx = 1 - player_idx
        opponent = state.players[opponent_idx]

        attackers: list[CardInstance] = []
        for aid in attacker_ids:
            card = next((c for c in opponent.battlefield if c.instance_id == aid), None)
            if card:
                attackers.append(card)

        available_blockers = [c for c in player.battlefield if _is_creature(c) and not c.tapped]

        # Buff maps for trade evaluation
        our_buffs = calculate_static_buffs(player.battlefield, 0)
        opp_buffs = calculate_static_buffs(opponent.battlefield, 0)

        def _opp_power(card: CardInstance) -> int:
            base = _creature_power(card)
            p_bonus, _, _ = opp_buffs.get(card.instance_id, (0, 0, set()))
            return base + p_bonus

        def _opp_toughness(card: CardInstance) -> int:
            base = _creature_toughness(card)
            _, t_bonus, _ = opp_buffs.get(card.instance_id, (0, 0, set()))
            return base + t_bonus

        def _our_power(card: CardInstance) -> int:
            base = _creature_power(card)
            p_bonus, _, _ = our_buffs.get(card.instance_id, (0, 0, set()))
            return base + p_bonus

        def _our_toughness(card: CardInstance) -> int:
            base = _creature_toughness(card)
            _, t_bonus, _ = our_buffs.get(card.instance_id, (0, 0, set()))
            return base + t_bonus

        blocks: dict[str, list[str]] = {}
        used_blockers: set[str] = set()

        # Sort attackers by threat descending, boosting attack-trigger creatures
        def _attacker_priority(c: CardInstance) -> int:
            threat = self._evaluate_threat(c)
            triggers: list = getattr(c, "triggers", [])
            for t in triggers:
                if t.event == TriggerEvent.ATTACKS:
                    threat += 10  # Prioritize blocking attack triggers
                    break
            return threat

        attackers.sort(key=_attacker_priority, reverse=True)

        total_attack_power = sum(_opp_power(a) for a in attackers)
        lethal_incoming = total_attack_power >= player.life

        for attacker in attackers:
            a_power = _opp_power(attacker)
            a_toughness = _opp_toughness(attacker)
            attacker_has_first_strike = (
                "first_strike" in attacker.keywords or "double_strike" in attacker.keywords
            )
            attacker_has_menace = "menace" in attacker.keywords

            # Check if attacker has attack trigger (extra priority to block)
            has_attack_trigger = False
            triggers: list = getattr(attacker, "triggers", [])
            for t in triggers:
                if t.event == TriggerEvent.ATTACKS:
                    has_attack_trigger = True
                    break

            # Menace: need 2 blockers
            if attacker_has_menace:
                eligible = [
                    b
                    for b in available_blockers
                    if b.instance_id not in used_blockers
                    and not (b.is_commander and not lethal_incoming)
                ]
                if "flying" in attacker.keywords:
                    eligible = [
                        b for b in eligible if "flying" in b.keywords or "reach" in b.keywords
                    ]
                if len(eligible) >= 2:
                    eligible.sort(key=lambda b: _our_toughness(b))
                    chosen = eligible[:2]
                    blocks[attacker.instance_id] = [b.instance_id for b in chosen]
                    for b in chosen:
                        used_blockers.add(b.instance_id)
                continue

            best_blocker: CardInstance | None = None
            best_score = -1

            for blocker in available_blockers:
                if blocker.instance_id in used_blockers:
                    continue

                b_power = _our_power(blocker)
                b_toughness = _our_toughness(blocker)

                # Don't block with commander unless lethal
                if blocker.is_commander and not lethal_incoming:
                    continue

                # Flying check
                if "flying" in attacker.keywords:
                    if not ("flying" in blocker.keywords or "reach" in blocker.keywords):
                        continue

                score = 0

                # Defenders are meant to block — prioritize them
                if "defender" in (blocker.keywords or set()):
                    score += 12

                # Indestructible always blocks
                if "indestructible" in blocker.keywords:
                    score += 20

                # Deathtouch blocker vs big creature
                if "deathtouch" in blocker.keywords and a_toughness >= 4:
                    score += 15

                # Don't chump-block first_strike creature
                if attacker_has_first_strike and a_power >= b_toughness and b_power < a_toughness:
                    if "indestructible" not in blocker.keywords:
                        continue

                # Blocker survives (buff-aware)
                if b_toughness > a_power:
                    score += 10

                # Blocker can kill attacker (buff-aware)
                if b_power >= a_toughness or "deathtouch" in blocker.keywords:
                    score += 8

                # Prevent significant damage
                if a_power >= 4:
                    score += 5

                # Extra priority: deny attack trigger value
                if has_attack_trigger:
                    score += 7

                if score == 0:
                    continue

                if score > best_score:
                    best_score = score
                    best_blocker = blocker

            if best_blocker is not None:
                blocks[attacker.instance_id] = [best_blocker.instance_id]
                used_blockers.add(best_blocker.instance_id)

        return blocks

    # -------------------------------------------------------------------
    # Expert full turn plan
    # -------------------------------------------------------------------

    def _plan_duel_turn_expert(
        self,
        state: GameState,
        player_idx: int,
    ) -> AITurnPlan:
        """Plan a duel turn with expert heuristics."""
        player = state.players[player_idx]
        opponent_idx = 1 - player_idx
        opponent = state.players[opponent_idx]
        plan = AITurnPlan(turn=state.turn, phase=state.phase.value)

        # 1. Play a land
        land_decision = self._choose_land(player)
        if land_decision:
            plan.decisions.append(land_decision)

        # 2. Cast spells (expert: trigger/static-aware)
        mana = _available_mana(player) + (1 if land_decision else 0)
        cast_decisions = self._choose_spells_expert(player, mana, opponent)
        plan.decisions.extend(cast_decisions)

        # 2.5. Equipment (intermediate+)
        equip_decisions = self._plan_equipment(player)
        plan.decisions.extend(equip_decisions)

        # 3. Combat (expert: buff-aware trades)
        attack_decisions = self._plan_attacks_expert(player, opponent, state.turn)
        plan.decisions.extend(attack_decisions)

        # Expert: consider holding mana for instant responses (F217)
        if self._should_hold_mana(state, player_idx):
            # Remove lowest-priority spell to keep mana open
            cast_decisions = [d for d in plan.decisions if d.action == "cast"]
            if len(cast_decisions) > 1:
                cast_decisions.sort(key=lambda d: d.priority)
                lowest = cast_decisions[0]
                plan.decisions.remove(lowest)
                plan.decisions.append(
                    AIDecision(
                        action="hold_mana",
                        reasoning=(
                            f"Holding mana for instant-speed responses "
                            f"(skipping {lowest.card_name})"
                        ),
                        priority=0,
                    )
                )

        return plan

    # -------------------------------------------------------------------
    # Intermediate full turn plan
    # -------------------------------------------------------------------

    def _plan_duel_turn_intermediate(
        self,
        state: GameState,
        player_idx: int,
    ) -> AITurnPlan:
        """Plan a duel turn with intermediate heuristics."""
        player = state.players[player_idx]
        opponent_idx = 1 - player_idx
        opponent = state.players[opponent_idx]
        plan = AITurnPlan(turn=state.turn, phase=state.phase.value)

        # 1. Play a land
        land_decision = self._choose_land(player)
        if land_decision:
            plan.decisions.append(land_decision)

        # 2. Cast spells (intermediate: opponent-aware)
        mana = _available_mana(player) + (1 if land_decision else 0)
        cast_decisions = self._choose_spells_intermediate(player, mana, opponent)
        plan.decisions.extend(cast_decisions)

        # 2.5. Equipment (intermediate+)
        equip_decisions = self._plan_equipment(player)
        plan.decisions.extend(equip_decisions)

        # 3. Combat (intermediate: evaluate trades)
        attack_decisions = self._plan_attacks_intermediate(player, opponent, state.turn)
        plan.decisions.extend(attack_decisions)

        return plan

    # -------------------------------------------------------------------
    # Duel-mode turn planning
    # -------------------------------------------------------------------

    def plan_duel_turn(
        self,
        state: GameState,
        player_idx: int,
    ) -> AITurnPlan:
        """Plan a duel turn. Branches on difficulty level."""
        if self.difficulty == "expert":
            return self._plan_duel_turn_expert(state, player_idx)
        if self.difficulty == "intermediate":
            return self._plan_duel_turn_intermediate(state, player_idx)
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

        # Execute spell casts — tap lands to simulate mana spending
        for decision in plan.decisions:
            if decision.action == "cast" and decision.card_id:
                cmc = decision.priority  # priority often carries CMC context
                # Find the card to get real CMC
                card_in_hand = next(
                    (c for c in player.hand if c.instance_id == decision.card_id),
                    None,
                )
                if card_in_hand:
                    cmc = card_in_hand.cmc
                else:
                    card_in_cmd = next(
                        (c for c in player.command_zone if c.instance_id == decision.card_id),
                        None,
                    )
                    if card_in_cmd:
                        cmc = card_in_cmd.cmc

                # Check mana availability before casting
                if cmc > mana:
                    continue  # Not enough mana — skip this spell

                from_zone = decision.target_zone or "hand"
                result = cast_spell(state, decision.card_id, player_idx, from_zone)
                if result:
                    all_decisions.append(decision)
                    # Tap lands to pay for the spell
                    _tap_lands_for_mana(player, cmc)
                    mana -= cmc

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
                                f"Cast commander {cmd.name} (CMC {cmd.cmc}) from command zone"
                            ),
                            priority=90,
                        )
                    )
                    _tap_lands_for_mana(player, cmd.cmc)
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

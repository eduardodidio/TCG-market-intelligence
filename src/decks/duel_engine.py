"""2-player duel engine for arena mode.

Orchestrates turn alternation, combat phases, and win condition checks.
Pure Python — no DB, no FastAPI imports. Reuses GameState and game_actions.
v2: keyword-aware combat (flying, trample, first strike, double strike,
deathtouch, lifelink, vigilance, menace, indestructible). Multiple blockers
supported (required for menace). No stack/priority.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.decks.game_actions import (
    _log,
    _try_pay_mana,
    build_deck,
    empty_mana_pool,
)
from src.decks.game_state import (
    CardInstance,
    GameState,
    Phase,
    PlayerState,
)
from src.decks.stack import (
    GameStack,
    StackItemType,
    create_spell_item,
    is_counterspell,
)

_CREATURE_RE = re.compile(r"\bCreature\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Trigger helpers (T05 — F216)
# ---------------------------------------------------------------------------


def _fire_triggers(
    state: "DuelState",
    event_name: str,
    card: CardInstance,
    player_idx: int,
) -> None:
    """Fire triggers of *event_name* on *card* and apply effects."""
    from src.decks.triggers import TriggerEvent, resolve_triggers

    try:
        event = TriggerEvent(event_name)
    except ValueError:
        return

    effects = resolve_triggers(event, card, state.game, player_idx)
    if not effects:
        return

    _apply_trigger_effects(state, effects, card, player_idx)


def _apply_trigger_effects(
    state: "DuelState",
    effects: list[dict],
    source: CardInstance,
    player_idx: int,
) -> None:
    """Apply trigger effect descriptors to game state."""
    game = state.game
    opponent_idx = 1 - player_idx
    player = game.players[player_idx]
    opponent = game.players[opponent_idx]

    for eff in effects:
        effect_type = eff.get("effect", "")
        value = eff.get("value", 1)
        secondary = eff.get("secondary_value", 0)

        if effect_type == "draw":
            for _ in range(value):
                if player.library:
                    drawn = player.library.pop(0)
                    player.hand.append(drawn)
            _log(
                game,
                "trigger",
                player=player_idx,
                card_name=source.name,
                details=f"Trigger: {source.name} — draw {value} card(s)",
            )

        elif effect_type == "deal_damage":
            opponent.life -= value
            msg = f"Trigger: {source.name} — {value} dmg to P{opponent_idx} (life:{opponent.life})"
            _log(game, "trigger", player=player_idx, card_name=source.name, details=msg)

        elif effect_type == "create_token":
            import uuid

            token = CardInstance(
                instance_id=str(uuid.uuid4())[:8],
                name=f"{value}/{secondary} Token",
                type_line="Creature Token",
                power=str(value),
                toughness=str(secondary),
                cmc=0,
            )
            player.battlefield.append(token)
            _log(
                game,
                "trigger",
                player=player_idx,
                card_name=source.name,
                details=f"Trigger: {source.name} — create {value}/{secondary} token",
            )

        elif effect_type == "gain_life":
            player.life += value
            _log(
                game,
                "trigger",
                player=player_idx,
                card_name=source.name,
                details=f"Trigger: {source.name} — gain {value} life (life: {player.life})",
            )

        elif effect_type == "destroy":
            # Destroy highest-power opponent creature
            opp_creatures = [
                c for c in opponent.battlefield if c.type_line and _CREATURE_RE.search(c.type_line)
            ]
            if opp_creatures:
                target = max(opp_creatures, key=lambda c: _get_power(c))
                _destroy_creature(opponent, target.instance_id, game, opponent_idx)
                _log(
                    game,
                    "trigger",
                    player=player_idx,
                    card_name=source.name,
                    details=f"Trigger: {source.name} — destroy {target.name}",
                )

        elif effect_type == "pump":
            # Temporary buff via counters (simplified)
            source.counters["pump_power"] = source.counters.get("pump_power", 0) + value
            source.counters["pump_toughness"] = source.counters.get("pump_toughness", 0) + secondary
            _log(
                game,
                "trigger",
                player=player_idx,
                card_name=source.name,
                details=f"Trigger: {source.name} — +{value}/+{secondary} until end of turn",
            )

        elif effect_type == "mill":
            for _ in range(value):
                if opponent.library:
                    milled = opponent.library.pop(0)
                    opponent.graveyard.append(milled)
            _log(
                game,
                "trigger",
                player=player_idx,
                card_name=source.name,
                details=f"Trigger: {source.name} — mill {value} card(s)",
            )


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class CombatState:
    """Tracks combat within a single combat phase."""

    attackers: list[str] = field(default_factory=list)  # instance_ids
    blockers: dict[str, list[str]] = field(default_factory=dict)  # attacker_id -> [blocker_ids]
    damage_dealt: bool = False


@dataclass
class DuelState:
    """Wraps GameState with duel-specific metadata."""

    game: GameState
    combat: CombatState | None = None
    turn_order: list[int] = field(default_factory=lambda: [0, 1])
    winner: int | None = None
    game_over: bool = False
    # F217: Stack + Mana
    stack: GameStack | None = None
    mana_enabled: bool = False
    pending_responses: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_creature(card: CardInstance) -> bool:
    return bool(card.type_line and _CREATURE_RE.search(card.type_line))


_BuffMap = dict[str, tuple[int, int, set[str]]]


def _get_power(card: CardInstance, buff_map: _BuffMap | None = None) -> int:
    try:
        base = int(card.power) if card.power else 0
    except ValueError:
        base = 0
    if buff_map and card.instance_id in buff_map:
        base += buff_map[card.instance_id][0]
    return base


def _get_toughness(card: CardInstance, buff_map: _BuffMap | None = None) -> int:
    try:
        base = int(card.toughness) if card.toughness else 0
    except ValueError:
        base = 0
    if buff_map and card.instance_id in buff_map:
        base += buff_map[card.instance_id][1]
    return base


def _has_keyword(card: CardInstance, keyword: str, buff_map: _BuffMap | None = None) -> bool:
    """Check if a card has a specific keyword ability, including granted keywords."""
    if keyword in card.keywords:
        return True
    if buff_map and card.instance_id in buff_map:
        return keyword in buff_map[card.instance_id][2]
    return False


def _defending_player_idx(state: DuelState) -> int:
    """Return index of the non-active player."""
    return 1 - state.game.active_player


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def initialize_duel(
    deck_a: list[dict],
    deck_b: list[dict],
    commander_a: str | None = None,
    commander_b: str | None = None,
    life: int = 40,
    rng=None,
    enable_stack: bool = False,
    enable_mana: bool = False,
) -> DuelState:
    """Set up a 2-player duel.

    Creates a GameState with two PlayerState entries, builds and shuffles
    both decks, draws 7 cards each, and sets active_player to 0.
    """
    import random as _random

    if rng is None:
        rng = _random.Random()

    game = GameState(
        players=[PlayerState(life=life), PlayerState(life=life)],
        turn=1,
        active_player=0,
        phase=Phase.MAIN1,
    )

    # Build + shuffle + draw for player 0
    cards_a = build_deck(deck_a, commander_a)
    deck_0: list[CardInstance] = []
    for card in cards_a:
        if card.is_commander:
            game.players[0].command_zone.append(card)
        else:
            deck_0.append(card)
    rng.shuffle(deck_0)
    game.players[0].library = deck_0

    # Build + shuffle + draw for player 1
    cards_b = build_deck(deck_b, commander_b)
    deck_1: list[CardInstance] = []
    for card in cards_b:
        if card.is_commander:
            game.players[1].command_zone.append(card)
        else:
            deck_1.append(card)
    rng.shuffle(deck_1)
    game.players[1].library = deck_1

    # Draw 7 for each player
    for player_idx in range(2):
        player = game.players[player_idx]
        for _ in range(min(7, len(player.library))):
            card = player.library.pop(0)
            player.hand.append(card)

    _log(game, "duel_start", details="2-player duel initialized, 7 cards drawn each")

    duel = DuelState(
        game=game,
        stack=GameStack() if enable_stack else None,
        mana_enabled=enable_mana,
    )
    return duel


def advance_turn(state: DuelState) -> DuelState:
    """Toggle active player, untap their permanents, draw a card.

    Resets phase to MAIN1 and clears any leftover combat state.
    """
    game = state.game

    if state.game_over:
        return state

    # Toggle active player
    game.active_player = 1 - game.active_player
    game.turn += 1
    game.phase = Phase.MAIN1
    state.combat = None

    # Empty mana pool at turn start (F217)
    if state.mana_enabled:
        empty_mana_pool(game, game.active_player)

    player = game.players[game.active_player]

    # Untap all permanents for the new active player
    for card in player.battlefield:
        card.tapped = False

    # Draw a card
    if player.library:
        card = player.library.pop(0)
        player.hand.append(card)
        _log(
            game,
            "next_turn",
            player=game.active_player,
            card_name=card.name,
            card_id=card.instance_id,
            details=f"Turn {game.turn}: Player {game.active_player} untaps, draws {card.name}",
        )
    else:
        _log(
            game,
            "next_turn",
            player=game.active_player,
            details=f"Turn {game.turn}: Player {game.active_player} untaps, library empty",
        )

    return state


# ---------------------------------------------------------------------------
# Stack + Priority (F217)
# ---------------------------------------------------------------------------


def cast_spell_on_stack(
    state: DuelState,
    card_id: str,
    player_idx: int,
    from_zone: str = "hand",
    targets: list[str] | None = None,
) -> DuelState:
    """Cast a spell, putting it on the stack instead of immediately resolving.

    If stack is disabled (None), falls through to immediate cast via game_actions.
    """
    game = state.game

    if state.stack is None:
        from src.decks.game_actions import cast_spell

        cast_spell(game, card_id, player_idx, from_zone)
        return state

    player = game.players[player_idx]
    zone = getattr(player, from_zone, player.hand)

    # Find the card
    card = None
    card_idx = None
    for i, c in enumerate(zone):
        if c.instance_id == card_id:
            card = c
            card_idx = i
            break
    if card is None:
        return state

    # Pay mana if enabled
    if state.mana_enabled and not _try_pay_mana(player, card.mana_cost):
        return state

    # Remove from zone (card is in "limbo" on the stack)
    zone.pop(card_idx)

    # Create stack item and push
    item = create_spell_item(
        {
            "instance_id": card.instance_id,
            "name": card.name,
            "type_line": card.type_line,
            "oracle_text": card.card_data.get("oracle_text", ""),
            "mana_cost": card.mana_cost,
        },
        player_idx,
    )
    if targets:
        item.targets = targets
    state.stack.push(item)

    # Store the actual card object for resolution
    if not hasattr(state, "_stack_cards"):
        state._stack_cards = {}
    state._stack_cards[card.instance_id] = card

    # Priority goes to opponent
    opponent = 1 - player_idx
    state.stack.reset_priority(opponent)

    _log(
        game,
        "cast_on_stack",
        player=player_idx,
        card_name=card.name,
        card_id=card_id,
        details=f"{card.name} put on the stack (priority to P{opponent})",
    )

    return state


def respond_with_instant(
    state: DuelState,
    card_id: str,
    player_idx: int,
    targets: list[str] | None = None,
) -> DuelState:
    """Cast an instant-speed spell in response to something on the stack."""
    if state.stack is None:
        return state

    game = state.game
    player = game.players[player_idx]

    # Find card in hand
    card = None
    card_idx = None
    for i, c in enumerate(player.hand):
        if c.instance_id == card_id:
            card = c
            card_idx = i
            break
    if card is None:
        return state

    # Must be instant speed
    if not card.is_instant_speed:
        return state

    # Must have priority
    if state.stack.priority_player != player_idx:
        return state

    # Pay mana if enabled
    if state.mana_enabled and not _try_pay_mana(player, card.mana_cost):
        return state

    # Remove from hand
    player.hand.pop(card_idx)

    item = create_spell_item(
        {
            "instance_id": card.instance_id,
            "name": card.name,
            "type_line": card.type_line,
            "oracle_text": card.card_data.get("oracle_text", ""),
            "mana_cost": card.mana_cost,
        },
        player_idx,
    )
    if targets:
        item.targets = targets
    state.stack.push(item)

    if not hasattr(state, "_stack_cards"):
        state._stack_cards = {}
    state._stack_cards[card.instance_id] = card

    opponent = 1 - player_idx
    state.stack.reset_priority(opponent)

    _log(
        game,
        "respond_instant",
        player=player_idx,
        card_name=card.name,
        card_id=card_id,
        details=f"{card.name} cast in response (priority to P{opponent})",
    )

    return state


def pass_priority_action(state: DuelState, player_idx: int) -> DuelState:
    """Player passes priority. Resolves top item if all passed."""
    if state.stack is None:
        return state

    if state.stack.is_empty():
        return state

    all_passed = state.stack.pass_priority(player_idx, num_players=2)
    if all_passed:
        resolve_top_of_stack(state)
        # Reset priority to active player for next item
        if not state.stack.is_empty():
            state.stack.reset_priority(state.game.active_player)

    return state


def resolve_top_of_stack(state: DuelState) -> dict:
    """Pop and resolve the top item on the stack."""
    if state.stack is None or state.stack.is_empty():
        return {"resolved": False}

    game = state.game
    item = state.stack.pop()
    stack_cards = getattr(state, "_stack_cards", {})
    card = stack_cards.pop(item.card_instance_id, None)

    result = {"resolved": True, "card_name": item.card_name, "type": item.item_type.value}

    # Check if this is a counterspell targeting a stack item
    oracle = ""
    if card:
        oracle = card.card_data.get("oracle_text", "")

    if is_counterspell(oracle) and item.targets:
        # Counter the targeted spell
        target_id = item.targets[0]
        countered = None
        for i, si in enumerate(state.stack.items):
            if si.item_id == target_id or si.card_instance_id == target_id:
                countered = state.stack.items.pop(i)
                break
        if countered:
            # Move countered card to graveyard
            countered_card = stack_cards.pop(countered.card_instance_id, None)
            if countered_card:
                game.players[countered.controller].graveyard.append(countered_card)
            _log(
                game,
                "counter",
                player=item.controller,
                card_name=item.card_name,
                details=f"{item.card_name} counters {countered.card_name}",
            )
            result["countered"] = countered.card_name

        # Counterspell itself goes to graveyard
        if card:
            game.players[item.controller].graveyard.append(card)
        return result

    if item.item_type == StackItemType.SPELL and card:
        type_line = card.type_line or ""
        tl_lower = type_line.lower()
        if "instant" in tl_lower or "sorcery" in tl_lower:
            # Instants/sorceries go to graveyard after resolution
            game.players[item.controller].graveyard.append(card)
            _log(
                game,
                "resolve",
                player=item.controller,
                card_name=card.name,
                details=f"{card.name} resolves (to graveyard)",
            )
        else:
            # Permanents enter the battlefield
            game.players[item.controller].battlefield.append(card)
            _log(
                game,
                "resolve",
                player=item.controller,
                card_name=card.name,
                details=f"{card.name} resolves (enters battlefield)",
            )
            # Fire ETB triggers
            _fire_triggers(state, "enters_the_battlefield", card, item.controller)
    elif item.item_type == StackItemType.ABILITY:
        _log(
            game,
            "resolve_ability",
            player=item.controller,
            card_name=item.card_name,
            details=f"Ability resolves: {item.details}",
        )

    return result


def declare_attackers(state: DuelState, attacker_ids: list[str]) -> DuelState:
    """Declare attacking creatures.

    Validates that each card is an untapped creature on the active player's
    battlefield, then taps them and creates a CombatState.
    """
    game = state.game
    active = game.players[game.active_player]

    if not attacker_ids:
        state.combat = CombatState(attackers=[])
        game.phase = Phase.COMBAT_ATTACKERS
        return state

    # Validate each attacker
    valid_ids: list[str] = []
    for aid in attacker_ids:
        card = _find_on_battlefield(active, aid)
        if card is None:
            raise ValueError(f"Card {aid} not found on active player's battlefield")
        if not _is_creature(card):
            raise ValueError(f"Card {card.name} ({aid}) is not a creature")
        if card.tapped:
            raise ValueError(f"Card {card.name} ({aid}) is already tapped")
        valid_ids.append(aid)

    # Tap attackers (vigilance creatures don't tap)
    for aid in valid_ids:
        card = _find_on_battlefield(active, aid)
        if card and not _has_keyword(card, "vigilance"):
            card.tapped = True

    state.combat = CombatState(attackers=valid_ids)
    game.phase = Phase.COMBAT_ATTACKERS

    names = [c.name for c in active.battlefield if c.instance_id in valid_ids]
    _log(
        game,
        "declare_attackers",
        player=game.active_player,
        details=f"Attacking with: {', '.join(names)}",
    )

    # Fire attack triggers (T05 — F216)
    for aid in valid_ids:
        card = _find_on_battlefield(active, aid)
        if card:
            _fire_triggers(state, "attacks", card, game.active_player)

    return state


def declare_blockers(
    state: DuelState,
    blocker_assignments: dict[str, list[str]],
) -> DuelState:
    """Assign blockers from the defending player.

    blocker_assignments: {attacker_instance_id: [blocker_instance_id, ...]}
    Multiple blockers per attacker allowed (required for menace).
    Flying: only creatures with flying or reach can block a flyer.
    Menace: must be blocked by 2+ creatures or not at all.
    """
    if state.combat is None:
        raise ValueError("No combat state — declare attackers first")

    game = state.game
    active_idx = game.active_player
    active = game.players[active_idx]
    defending_idx = _defending_player_idx(state)
    defender = game.players[defending_idx]

    used_blockers: set[str] = set()

    for attacker_id, blocker_ids in blocker_assignments.items():
        if attacker_id not in state.combat.attackers:
            raise ValueError(f"Card {attacker_id} is not an attacker")

        attacker = _find_on_battlefield(active, attacker_id)

        for bid in blocker_ids:
            if bid in used_blockers:
                raise ValueError(f"Blocker {bid} already assigned to another attacker")

            card = _find_on_battlefield(defender, bid)
            if card is None:
                raise ValueError(f"Blocker {bid} not on defending player's battlefield")
            if not _is_creature(card):
                raise ValueError(f"Card {card.name} ({bid}) is not a creature")
            if card.tapped:
                raise ValueError(f"Blocker {card.name} ({bid}) is tapped")

            # Flying validation: only flying/reach can block a flyer
            if attacker and _has_keyword(attacker, "flying"):
                if not (_has_keyword(card, "flying") or _has_keyword(card, "reach")):
                    raise ValueError(
                        f"Blocker {card.name} ({bid}) cannot block flying attacker "
                        f"{attacker.name} without flying or reach"
                    )

            used_blockers.add(bid)

        # Menace validation: must be blocked by 2+ or not at all
        if attacker and _has_keyword(attacker, "menace") and len(blocker_ids) == 1:
            raise ValueError(
                f"Attacker {attacker.name} ({attacker_id}) has menace — "
                f"must be blocked by 2+ creatures or not at all"
            )

    state.combat.blockers = blocker_assignments
    game.phase = Phase.COMBAT_BLOCKERS

    block_count = sum(len(v) for v in blocker_assignments.values())
    _log(
        game,
        "declare_blockers",
        player=defending_idx,
        details=f"Assigned {block_count} blocker(s)",
    )

    return state


def resolve_combat(state: DuelState) -> DuelState:
    """Resolve combat damage with full keyword support.

    Handles: first strike, double strike, trample, deathtouch, lifelink,
    indestructible, and their interactions. Multiple blockers supported.
    """
    if state.combat is None:
        raise ValueError("No combat to resolve")

    game = state.game
    active_idx = game.active_player
    defending_idx = _defending_player_idx(state)
    active = game.players[active_idx]
    defender = game.players[defending_idx]

    # Compute static buff maps for both players (T06 — F216)
    from src.decks.static_abilities import calculate_static_buffs

    buff_active = calculate_static_buffs(active.battlefield, active_idx)
    buff_defending = calculate_static_buffs(defender.battlefield, defending_idx)

    # F217: merge equipment + aura buffs
    _merge_buff_map(buff_active, apply_equipment_buffs(active.battlefield, active_idx))
    _merge_buff_map(buff_active, apply_aura_buffs(active.battlefield, active_idx))
    _merge_buff_map(buff_defending, apply_equipment_buffs(defender.battlefield, defending_idx))
    _merge_buff_map(buff_defending, apply_aura_buffs(defender.battlefield, defending_idx))

    if any(v != (0, 0, set()) for v in list(buff_active.values()) + list(buff_defending.values())):
        _log(game, "static_buff", details="Static abilities applied to combat")

    # Collect all attacker/blocker pairs for phased resolution
    combats: list[tuple[str, list[str]]] = []
    for attacker_id in state.combat.attackers:
        blocker_ids = state.combat.blockers.get(attacker_id, [])
        combats.append((attacker_id, list(blocker_ids)))

    # Phase 1: First-strike damage (creatures with first_strike or double_strike)
    destroyed_active_fs: list[str] = []
    destroyed_defending_fs: list[str] = []

    has_first_strike_phase = False
    for attacker_id, blocker_ids in combats:
        attacker = _find_on_battlefield(active, attacker_id)
        if attacker is None:
            continue
        blockers = [_find_on_battlefield(defender, bid) for bid in blocker_ids]
        blockers_alive = [b for b in blockers if b is not None]

        atk_has_fs = _has_keyword(attacker, "first_strike", buff_active) or _has_keyword(
            attacker, "double_strike", buff_active
        )
        any_blocker_fs = any(
            _has_keyword(b, "first_strike", buff_defending)
            or _has_keyword(b, "double_strike", buff_defending)
            for b in blockers_alive
        )
        if atk_has_fs or any_blocker_fs:
            has_first_strike_phase = True
            break

    if has_first_strike_phase:
        for attacker_id, blocker_ids in combats:
            attacker = _find_on_battlefield(active, attacker_id)
            if attacker is None:
                continue

            atk_has_fs = _has_keyword(attacker, "first_strike", buff_active) or _has_keyword(
                attacker, "double_strike", buff_active
            )

            if blocker_ids:
                blockers = [(bid, _find_on_battlefield(defender, bid)) for bid in blocker_ids]
                blockers_alive = [(bid, b) for bid, b in blockers if b is not None]

                if not blockers_alive:
                    if atk_has_fs:
                        atk_pow = _get_power(attacker, buff_active)
                        _deal_combat_damage_to_player(
                            state,
                            defending_idx,
                            atk_pow,
                            attacker,
                            active_idx,
                        )
                    continue

                # Attacker first-strike damage to blockers
                if atk_has_fs:
                    destroyed_b = _assign_attacker_damage_to_blockers(
                        attacker,
                        blockers_alive,
                        state,
                        defending_idx,
                        active_idx,
                        buff_atk=buff_active,
                        buff_def=buff_defending,
                    )
                    destroyed_defending_fs.extend(destroyed_b)

                # Blocker first-strike damage to attacker
                for bid, blocker in blockers_alive:
                    blk_fs = _has_keyword(blocker, "first_strike", buff_defending)
                    blk_ds = _has_keyword(blocker, "double_strike", buff_defending)
                    if blk_fs or blk_ds:
                        blk_pow = _get_power(blocker, buff_defending)
                        if _is_lethal(blocker, attacker, blk_pow, buff_active):
                            if not _has_keyword(attacker, "indestructible", buff_active):
                                destroyed_active_fs.append(attacker_id)
            else:
                # Unblocked — first-strike damage to player
                if atk_has_fs:
                    atk_pow = _get_power(attacker, buff_active)
                    _deal_combat_damage_to_player(
                        state,
                        defending_idx,
                        atk_pow,
                        attacker,
                        active_idx,
                    )

        # Remove creatures destroyed in first-strike phase
        for cid in destroyed_defending_fs:
            _destroy_creature(defender, cid, game, defending_idx, duel_state=state)
        for cid in destroyed_active_fs:
            _destroy_creature(active, cid, game, active_idx, duel_state=state)

    # Phase 2: Regular damage
    destroyed_active: list[str] = []
    destroyed_defending: list[str] = []

    for attacker_id, blocker_ids in combats:
        attacker = _find_on_battlefield(active, attacker_id)
        if attacker is None:
            continue  # Died in first-strike phase

        atk_has_fs_only = _has_keyword(attacker, "first_strike", buff_active) and not _has_keyword(
            attacker, "double_strike", buff_active
        )
        atk_has_ds = _has_keyword(attacker, "double_strike", buff_active)
        atk_dealt_in_fs = has_first_strike_phase and (atk_has_fs_only or atk_has_ds)

        if blocker_ids:
            blockers = [(bid, _find_on_battlefield(defender, bid)) for bid in blocker_ids]
            blockers_alive = [(bid, b) for bid, b in blockers if b is not None]

            if not blockers_alive:
                if not atk_dealt_in_fs or atk_has_ds:
                    atk_pow = _get_power(attacker, buff_active)
                    _deal_combat_damage_to_player(
                        state,
                        defending_idx,
                        atk_pow,
                        attacker,
                        active_idx,
                    )
                continue

            # Log the combat — include attacker keywords if any
            atk_kw = ""
            if attacker.keywords:
                atk_kw = ", " + ", ".join(sorted(attacker.keywords))
            blocker_names = ", ".join(
                f"{b.name} ({_get_power(b, buff_defending)}/"
                f"{_get_toughness(b, buff_defending)})"
                for _, b in blockers_alive
            )
            ap = _get_power(attacker, buff_active)
            at = _get_toughness(attacker, buff_active)
            _log(
                game,
                "combat_damage",
                player=active_idx,
                details=f"{attacker.name} ({ap}/{at}{atk_kw}) blocked by {blocker_names}",
            )

            # Attacker deals regular damage (skip if first_strike only, unless double_strike)
            if not atk_dealt_in_fs or atk_has_ds:
                destroyed_b = _assign_attacker_damage_to_blockers(
                    attacker,
                    blockers_alive,
                    state,
                    defending_idx,
                    active_idx,
                    buff_atk=buff_active,
                    buff_def=buff_defending,
                )
                destroyed_defending.extend(destroyed_b)

            # Blockers deal regular damage to attacker
            for bid, blocker in blockers_alive:
                blk_fs = _has_keyword(blocker, "first_strike", buff_defending)
                blk_ds = _has_keyword(blocker, "double_strike", buff_defending)
                blk_has_fs_only = blk_fs and not blk_ds
                blk_has_ds = blk_ds
                blk_dealt_in_fs = has_first_strike_phase and (blk_has_fs_only or blk_has_ds)

                if not blk_dealt_in_fs or blk_has_ds:
                    blocker_power = _get_power(blocker, buff_defending)
                    if _is_lethal(blocker, attacker, blocker_power, buff_active):
                        if not _has_keyword(attacker, "indestructible", buff_active):
                            if attacker_id not in destroyed_active:
                                destroyed_active.append(attacker_id)
                    # Lifelink on blocker
                    if _has_keyword(blocker, "lifelink", buff_defending) and blocker_power > 0:
                        game.players[defending_idx].life += blocker_power
                        _log(
                            game,
                            "combat_damage",
                            player=defending_idx,
                            card_name=blocker.name,
                            card_id=blocker.instance_id,
                            details=(
                                f"Player {defending_idx} gains {blocker_power} life "
                                f"(lifelink) (life: {game.players[defending_idx].life})"
                            ),
                        )
        else:
            # Unblocked — damage to defending player (skip if already dealt in FS-only)
            if not atk_dealt_in_fs or atk_has_ds:
                _deal_combat_damage_to_player(
                    state, defending_idx, _get_power(attacker, buff_active), attacker, active_idx
                )

    # Move destroyed creatures to graveyard
    for cid in destroyed_defending:
        _destroy_creature(defender, cid, game, defending_idx, duel_state=state)
    for cid in destroyed_active:
        _destroy_creature(active, cid, game, active_idx, duel_state=state)

    state.combat.damage_dealt = True
    state.combat = None
    game.phase = Phase.MAIN2

    # Check win condition after combat
    check_win_condition(state)

    return state


def check_win_condition(state: DuelState) -> DuelState:
    """Check if any player has lost.

    Loss conditions:
      - Life <= 0
      - Commander damage from a single commander >= 21
    """
    game = state.game

    for player_idx in range(2):
        player = game.players[player_idx]
        opponent_idx = 1 - player_idx

        # Life check
        if player.life <= 0:
            state.winner = opponent_idx
            state.game_over = True
            game.game_over = True
            game.winner = opponent_idx
            _log(
                game,
                "game_over",
                player=player_idx,
                details=f"Player {player_idx} life is {player.life} — Player {opponent_idx} wins!",
            )
            return state

        # Commander damage check
        for cmd_key, dmg in player.commander_damage.items():
            if dmg >= 21:
                state.winner = opponent_idx
                state.game_over = True
                game.game_over = True
                game.winner = opponent_idx
                _log(
                    game,
                    "game_over",
                    player=player_idx,
                    details=(
                        f"Player {player_idx} took {dmg} commander damage from {cmd_key} "
                        f"— Player {opponent_idx} wins!"
                    ),
                )
                return state

    return state


# ---------------------------------------------------------------------------
# Enchantment + Artifact helpers (F217 — T08)
# ---------------------------------------------------------------------------


def attach_aura(
    state: DuelState,
    aura_id: str,
    target_id: str,
    player_idx: int,
) -> bool:
    """Attach an aura on the battlefield to a target permanent."""
    from src.decks.permanent_types import can_attach_to, classify_permanent

    game = state.game
    player = game.players[player_idx]

    aura = _find_on_battlefield(player, aura_id)
    if aura is None:
        return False

    pinfo = aura.permanent_info
    if not pinfo.get("is_aura", False):
        return False

    # Find target (can be on any player's battlefield)
    target = None
    for p in game.players:
        target = _find_on_battlefield(p, target_id)
        if target:
            break
    if target is None:
        return False

    # Validate attachment
    source_info = classify_permanent(aura.type_line, aura.card_data.get("oracle_text"))
    if not can_attach_to(source_info, target.type_line):
        return False

    aura.attached_to = target_id
    if aura_id not in target.enchanted_by:
        target.enchanted_by.append(aura_id)

    _log(
        game,
        "attach_aura",
        player=player_idx,
        card_name=aura.name,
        details=f"{aura.name} enchants {target.name}",
    )
    return True


def attach_equipment(
    state: DuelState,
    equipment_id: str,
    target_id: str,
    player_idx: int,
    pay_equip_cost: bool = True,
) -> bool:
    """Attach an equipment to a creature. Re-attaches if already on another."""
    game = state.game
    player = game.players[player_idx]

    equip = _find_on_battlefield(player, equipment_id)
    if equip is None:
        return False

    pinfo = equip.permanent_info
    if not pinfo.get("is_equipment", False):
        return False

    target = _find_on_battlefield(player, target_id)
    if target is None or not _is_creature(target):
        return False

    # Pay equip cost if mana enabled
    if pay_equip_cost and state.mana_enabled and equip.equip_cost:
        if not _try_pay_mana(player, equip.equip_cost):
            return False

    # Detach from previous target
    if equip.attached_to:
        old_target = _find_on_battlefield(player, equip.attached_to)
        if old_target:
            old_target.attached_equipment = [
                eid for eid in old_target.attached_equipment if eid != equipment_id
            ]

    equip.attached_to = target_id
    if equipment_id not in target.attached_equipment:
        target.attached_equipment.append(equipment_id)

    _log(
        game,
        "attach_equipment",
        player=player_idx,
        card_name=equip.name,
        details=f"{equip.name} equipped to {target.name}",
    )
    return True


def detach_on_leave(
    state: DuelState,
    leaving_card_id: str,
    player_idx: int,
) -> None:
    """Called when a permanent leaves the battlefield.

    - Auras on this card go to graveyard.
    - Equipment on this card stays on battlefield (unattached).
    - If this card IS an aura, it's already leaving.
    """
    game = state.game
    player = game.players[player_idx]

    # Find the card info before it's removed
    leaving = None
    for c in player.battlefield:
        if c.instance_id == leaving_card_id:
            leaving = c
            break
    if leaving is None:
        # Already removed — check graveyard
        for c in player.graveyard:
            if c.instance_id == leaving_card_id:
                leaving = c
                break
    if leaving is None:
        return

    # Detach equipment from this creature (equipment stays on battlefield)
    for eid in list(leaving.attached_equipment):
        equip = _find_on_battlefield(player, eid)
        if equip:
            equip.attached_to = None
    leaving.attached_equipment = []

    # Move auras on this creature to graveyard
    for aid in list(leaving.enchanted_by):
        aura = _find_on_battlefield(player, aid)
        if aura is None:
            # Check other players
            for p in game.players:
                aura = _find_on_battlefield(p, aid)
                if aura:
                    break
        if aura:
            for p in game.players:
                for idx, c in enumerate(p.battlefield):
                    if c.instance_id == aid:
                        p.battlefield.pop(idx)
                        p.graveyard.append(c)
                        break
    leaving.enchanted_by = []


def apply_equipment_buffs(
    battlefield: list,
    player_idx: int,
) -> _BuffMap:
    """Calculate stat bonuses from equipment for each equipped creature."""
    from src.decks.permanent_types import get_equipment_bonus

    buffs: _BuffMap = {}
    for card in battlefield:
        pinfo = card.permanent_info
        if not pinfo.get("is_equipment", False):
            continue
        if not card.attached_to:
            continue
        oracle = card.card_data.get("oracle_text", "")
        bonus = get_equipment_bonus(oracle)
        if bonus:
            tid = card.attached_to
            existing = buffs.get(tid, (0, 0, set()))
            kws = set(bonus.get("keywords", []))
            buffs[tid] = (
                existing[0] + bonus["power"],
                existing[1] + bonus["toughness"],
                existing[2] | kws,
            )
    return buffs


def apply_aura_buffs(
    battlefield: list,
    player_idx: int,
) -> _BuffMap:
    """Calculate stat bonuses from auras for each enchanted creature."""
    import re as _re

    _AURA_BONUS_RE = _re.compile(r"[Ee]nchanted creature gets?\s+\+(\d+)/\+(\d+)")
    _AURA_KEYWORD_RE = _re.compile(r"[Ee]nchanted creature (?:gets? \+\d+/\+\d+ and )?has\s+(\w+)")

    buffs: _BuffMap = {}
    for card in battlefield:
        pinfo = card.permanent_info
        if not pinfo.get("is_aura", False):
            continue
        if not card.attached_to:
            continue
        oracle = card.card_data.get("oracle_text", "")
        tid = card.attached_to
        existing = buffs.get(tid, (0, 0, set()))

        bonus_match = _AURA_BONUS_RE.search(oracle)
        p_bonus = int(bonus_match.group(1)) if bonus_match else 0
        t_bonus = int(bonus_match.group(2)) if bonus_match else 0

        kws: set[str] = set()
        kw_match = _AURA_KEYWORD_RE.search(oracle)
        if kw_match:
            kws.add(kw_match.group(1).lower())

        if p_bonus or t_bonus or kws:
            buffs[tid] = (
                existing[0] + p_bonus,
                existing[1] + t_bonus,
                existing[2] | kws,
            )
    return buffs


def _merge_buff_map(target: _BuffMap, source: _BuffMap) -> None:
    """Merge source buff map into target."""
    for cid, (p, t, kws) in source.items():
        existing = target.get(cid, (0, 0, set()))
        target[cid] = (existing[0] + p, existing[1] + t, existing[2] | kws)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _is_lethal(
    source: CardInstance,
    target: CardInstance,
    damage: int,
    buff_map: _BuffMap | None = None,
) -> bool:
    """Check if damage from source is lethal to target.

    Deathtouch: any damage >= 1 is lethal (but not vs indestructible for destroy).
    Normal: damage >= toughness is lethal.
    """
    if damage <= 0:
        return False
    if _has_keyword(source, "deathtouch", buff_map):
        return True  # 1 damage is lethal with deathtouch
    return damage >= _get_toughness(target, buff_map)


def _assign_attacker_damage_to_blockers(
    attacker: CardInstance,
    blockers_alive: list[tuple[str, CardInstance]],
    state: DuelState,
    defending_idx: int,
    active_idx: int,
    buff_atk: _BuffMap | None = None,
    buff_def: _BuffMap | None = None,
) -> list[str]:
    """Assign attacker damage across blockers, with trample/deathtouch/lifelink.

    Returns list of blocker instance_ids that are destroyed.
    Damage order: assign lethal to first blocker, then next, etc.
    With deathtouch, only 1 damage needed per blocker.
    Trample excess goes to defending player.
    Lifelink: controller gains life for all damage dealt.
    """
    attacker_power = _get_power(attacker, buff_atk)
    has_trample = _has_keyword(attacker, "trample", buff_atk)
    has_deathtouch = _has_keyword(attacker, "deathtouch", buff_atk)
    has_lifelink = _has_keyword(attacker, "lifelink", buff_atk)
    game = state.game

    remaining_damage = attacker_power
    destroyed: list[str] = []
    total_lifelink_damage = 0

    for bid, blocker in blockers_alive:
        if remaining_damage <= 0:
            break

        blocker_toughness = _get_toughness(blocker, buff_def)

        # With deathtouch, 1 damage is enough to be "lethal"
        lethal_amount = 1 if has_deathtouch else blocker_toughness
        damage_to_blocker = min(remaining_damage, lethal_amount)
        remaining_damage -= damage_to_blocker
        total_lifelink_damage += damage_to_blocker

        # Check if blocker is destroyed
        is_lethal = has_deathtouch or (damage_to_blocker >= blocker_toughness)
        if is_lethal and not _has_keyword(blocker, "indestructible", buff_def):
            destroyed.append(bid)

    # Trample: excess damage goes to defending player
    if has_trample and remaining_damage > 0:
        total_lifelink_damage += remaining_damage
        # Use low-level damage (not _deal_combat_damage_to_player) to avoid
        # double-counting lifelink — we handle lifelink for ALL damage below.
        player = game.players[defending_idx]
        player.life -= remaining_damage
        _log(
            game,
            "combat_damage",
            player=defending_idx,
            card_name=attacker.name,
            card_id=attacker.instance_id,
            details=(
                f"{attacker.name} (trample) tramples {remaining_damage} damage to "
                f"Player {defending_idx} (life: {player.life})"
            ),
        )
        # Track commander damage for trample
        if attacker.is_commander:
            cmd_key = attacker.name
            current = player.commander_damage.get(cmd_key, 0)
            player.commander_damage[cmd_key] = current + remaining_damage

    # Lifelink: controller gains life for all damage dealt (blocker + trample)
    if has_lifelink and total_lifelink_damage > 0:
        game.players[active_idx].life += total_lifelink_damage
        _log(
            game,
            "combat_damage",
            player=active_idx,
            card_name=attacker.name,
            card_id=attacker.instance_id,
            details=(
                f"Player {active_idx} gains {total_lifelink_damage} life "
                f"(lifelink) (life: {game.players[active_idx].life})"
            ),
        )

    return destroyed


def _deal_combat_damage_to_player(
    state: DuelState,
    target_player_idx: int,
    damage: int,
    source: CardInstance,
    source_player_idx: int,
) -> None:
    """Deal combat damage to a player, handling lifelink and commander tracking."""
    if damage <= 0:
        return

    game = state.game
    player = game.players[target_player_idx]
    player.life -= damage

    _log(
        game,
        "combat_damage",
        player=target_player_idx,
        card_name=source.name,
        card_id=source.instance_id,
        details=(
            f"{source.name} deals {damage} damage to Player {target_player_idx} "
            f"(life: {player.life})"
        ),
    )

    # Lifelink: controller gains life for damage dealt to player
    if _has_keyword(source, "lifelink"):
        game.players[source_player_idx].life += damage
        _log(
            game,
            "combat_damage",
            player=source_player_idx,
            card_name=source.name,
            card_id=source.instance_id,
            details=(
                f"Player {source_player_idx} gains {damage} life "
                f"(lifelink) (life: {game.players[source_player_idx].life})"
            ),
        )

    # Track commander damage
    if source.is_commander:
        cmd_key = source.name
        current = player.commander_damage.get(cmd_key, 0)
        player.commander_damage[cmd_key] = current + damage

    # Fire damage triggers (T05 — F216)
    _fire_triggers(state, "deals_damage", source, source_player_idx)


def _find_on_battlefield(player: PlayerState, instance_id: str) -> CardInstance | None:
    for card in player.battlefield:
        if card.instance_id == instance_id:
            return card
    return None


def _deal_player_damage(
    state: DuelState,
    target_player_idx: int,
    damage: int,
    source: CardInstance,
) -> None:
    """Deal damage to a player, tracking commander damage if applicable."""
    if damage <= 0:
        return

    game = state.game
    player = game.players[target_player_idx]
    player.life -= damage

    _log(
        game,
        "combat_damage",
        player=target_player_idx,
        card_name=source.name,
        card_id=source.instance_id,
        details=(
            f"{source.name} deals {damage} damage to Player {target_player_idx} "
            f"(life: {player.life})"
        ),
    )

    # Track commander damage
    if source.is_commander:
        cmd_key = source.name
        current = player.commander_damage.get(cmd_key, 0)
        player.commander_damage[cmd_key] = current + damage


def _destroy_creature(
    player: PlayerState,
    instance_id: str,
    game: GameState,
    player_idx: int,
    duel_state: "DuelState | None" = None,
) -> None:
    """Move a creature from battlefield to graveyard."""
    for i, card in enumerate(player.battlefield):
        if card.instance_id == instance_id:
            # Fire dies triggers before removing (T05 — F216)
            if duel_state is not None:
                _fire_triggers(duel_state, "dies", card, player_idx)
                # F217: detach equipment/auras
                detach_on_leave(duel_state, instance_id, player_idx)
            player.battlefield.pop(i)
            card.tapped = False
            player.graveyard.append(card)
            kw_notes: list[str] = []
            if card.keywords:
                for kw in sorted(card.keywords):
                    kw_notes.append(kw)
            kw_suffix = f" [{', '.join(kw_notes)}]" if kw_notes else ""
            _log(
                game,
                "destroy",
                player=player_idx,
                card_name=card.name,
                card_id=card.instance_id,
                source_zone="battlefield",
                target_zone="graveyard",
                details=f"{card.name} destroyed in combat{kw_suffix}",
            )
            return

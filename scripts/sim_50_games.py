"""Run 50 AI vs AI duels with REAL decklists fetched from Scryfall."""

import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import urllib.parse
import urllib.request

from src.decks.arena import run_ai_duel

CACHE_FILE = os.path.join(os.path.dirname(__file__), "scryfall_cache.json")


# ---------------------------------------------------------------------------
# Scryfall fetcher with local cache
# ---------------------------------------------------------------------------
def load_cache() -> dict:
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(cache: dict):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


BASIC_LANDS = {
    "plains": ("Basic Land — Plains", "{T}: Add {W}."),
    "island": ("Basic Land — Island", "{T}: Add {U}."),
    "swamp": ("Basic Land — Swamp", "{T}: Add {B}."),
    "mountain": ("Basic Land — Mountain", "{T}: Add {R}."),
    "forest": ("Basic Land — Forest", "{T}: Add {G}."),
    "snow-covered plains": ("Basic Snow Land — Plains", "{T}: Add {W}."),
    "snow-covered island": ("Basic Snow Land — Island", "{T}: Add {U}."),
    "snow-covered swamp": ("Basic Snow Land — Swamp", "{T}: Add {B}."),
    "snow-covered mountain": ("Basic Snow Land — Mountain", "{T}: Add {R}."),
    "snow-covered forest": ("Basic Snow Land — Forest", "{T}: Add {G}."),
}


def _parse_card_data(data: dict, name: str) -> dict:
    card = {
        "name_en": data.get("name", name),
        "mana_cost": data.get("mana_cost"),
        "type_line": data.get("type_line"),
        "power": _safe_int(data.get("power")),
        "toughness": _safe_int(data.get("toughness")),
        "oracle_text": data.get("oracle_text", ""),
        "image_uri": (data.get("image_uris") or {}).get("normal"),
    }
    if "card_faces" in data and data["card_faces"]:
        front = data["card_faces"][0]
        card["mana_cost"] = front.get("mana_cost") or card["mana_cost"]
        card["type_line"] = front.get("type_line") or card["type_line"]
        card["power"] = _safe_int(front.get("power")) if front.get("power") else card["power"]
        card["toughness"] = (
            _safe_int(front.get("toughness")) if front.get("toughness") else card["toughness"]
        )
        card["oracle_text"] = front.get("oracle_text") or card["oracle_text"]
    return card


def fetch_cards_batch(names: list[str], cache: dict) -> None:
    """Fetch cards using Scryfall Collection endpoint (POST, up to 75/batch)."""
    # Resolve basic lands first
    for name in names:
        key = name.lower().strip()
        if key in BASIC_LANDS and key not in cache:
            tl, oracle = BASIC_LANDS[key]
            cache[key] = {
                "name_en": name,
                "mana_cost": None,
                "type_line": tl,
                "power": None,
                "toughness": None,
                "oracle_text": oracle,
            }

    # Collect names not yet cached
    to_fetch = []
    for name in names:
        key = name.lower().strip()
        if key not in cache:
            search_name = name.split(" // ")[0].strip()
            to_fetch.append((key, search_name))

    if not to_fetch:
        return

    # Scryfall /cards/collection accepts up to 75 identifiers per request
    BATCH_SIZE = 75
    for i in range(0, len(to_fetch), BATCH_SIZE):
        batch = to_fetch[i : i + BATCH_SIZE]
        identifiers = [{"name": sname} for _, sname in batch]
        payload = json.dumps({"identifiers": identifiers}).encode("utf-8")

        req = urllib.request.Request(
            "https://api.scryfall.com/cards/collection",
            data=payload,
            headers={
                "User-Agent": "TCG-Market-Sim/1.0",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            time.sleep(0.15)
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            # Index found cards by lowercase name
            found_by_name = {}
            for card_data in result.get("data", []):
                cname = card_data.get("name", "").lower()
                # Also index by front face name for DFCs
                if "card_faces" in card_data and card_data["card_faces"]:
                    front_name = card_data["card_faces"][0].get("name", "").lower()
                    found_by_name[front_name] = card_data
                found_by_name[cname] = card_data

            for key, search_name in batch:
                skey = search_name.lower()
                if skey in found_by_name:
                    cache[key] = _parse_card_data(found_by_name[skey], search_name)
                else:
                    print(f"  [MISS] '{search_name}' not found on Scryfall")

            not_found = result.get("not_found", [])
            if not_found:
                print(f"  [INFO] {len(not_found)} cards not found in batch {i // BATCH_SIZE + 1}")

        except Exception as e:
            print(f"  [ERROR] Batch fetch failed: {e}")
            # Fallback: skip this batch
            for key, search_name in batch:
                print(f"  [MISS] '{search_name}' (batch error)")


def fetch_card(name: str, cache: dict) -> dict | None:
    key = name.lower().strip()
    return cache.get(key)


def _safe_int(val) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        # Handle things like "*" or "1+*"
        nums = re.findall(r"\d+", str(val))
        return int(nums[0]) if nums else 0


# ---------------------------------------------------------------------------
# Decklists (from deckcheck.co)
# ---------------------------------------------------------------------------

GIADA_COMMANDER = "Giada, Font of Hope"
GIADA_LIST = [
    (1, "Giada, Font of Hope"),
    (1, "Ajani Resolute"),
    (1, "Ajani, Strength of the Pride"),
    (1, "Akroma's Will"),
    (1, "Angel of Destiny"),
    (1, "Angel of Serenity"),
    (1, "Arcane Signet"),
    (1, "Archaeomancer's Map"),
    (1, "Archangel of Thune"),
    (1, "Archangel of Tithes"),
    (1, "Authority of the Consuls"),
    (1, "Avacyn, Angel of Hope"),
    (1, "Bishop of Wings"),
    (1, "Boromir, Warden of the Tower"),
    (1, "Bruna, the Fading Light"),
    (1, "Cavern of Souls"),
    (1, "Clever Concealment"),
    (1, "Comeuppance"),
    (1, "Cosmos Elixir"),
    (1, "Court of Grace"),
    (1, "Elesh Norn, Mother of Machines"),
    (1, "Elspeth, Storm Slayer"),
    (1, "Emeria Shepherd"),
    (1, "Enlightened Tutor"),
    (1, "Esper Sentinel"),
    (1, "Exemplar of Light"),
    (1, "Expedition Map"),
    (1, "Fellwar Stone"),
    (1, "Flawless Maneuver"),
    (1, "Generous Gift"),
    (1, "Gisela, the Broken Blade"),
    (1, "Grand Abolisher"),
    (1, "Heliod's Intervention"),
    (1, "Heliod, Sun-Crowned"),
    (1, "Inspiring Overseer"),
    (1, "Kor Haven"),
    (1, "Land Tax"),
    (1, "Lightning Greaves"),
    (1, "Liliana the Faultless"),
    (1, "Linvala, Keeper of Silence"),
    (1, "Loyal Tutor"),
    (1, "Lyra Dawnbringer"),
    (1, "Lyra, Archangel of Dawn"),
    (1, "Minas Tirith"),
    (1, "Nykthos, Shrine to Nyx"),
    (1, "Oketra's Monument"),
    (1, "Orim's Chant"),
    (1, "Path of Ancestry"),
    (1, "Path to Exile"),
    (1, "Pearl Medallion"),
    (24, "Plains"),
    (1, "Ranger-Captain of Eos"),
    (1, "Resplendent Angel"),
    (1, "Righteous Valkyrie"),
    (1, "Sanctuary Warden"),
    (1, "Scavenger Grounds"),
    (1, "Sephara, Sky's Blade"),
    (1, "Seraph Sanctuary"),
    (1, "Serra Ascendant"),
    (1, "Serra Paragon"),
    (1, "Shadowspear"),
    (1, "Silence"),
    (1, "Sol Ring"),
    (1, "Soul Warden"),
    (1, "Starfield Shepherd"),
    (1, "Starnheim Aspirant"),
    (1, "Stoneforge Mystic"),
    (1, "Sunblast Angel"),
    (1, "Swords to Plowshares"),
    (1, "Teferi's Protection"),
    (1, "The Arkenstone"),
    (1, "The One Ring"),
    (1, "The Wanderer"),
    (1, "The Wandering Emperor"),
    (1, "Three Tree City"),
    (1, "Urza's Incubator"),
    (1, "War Room"),
]

LATHLISS_COMMANDER = "Lathliss, Dragon Queen"
LATHLISS_LIST = [
    (1, "Lathliss, Dragon Queen"),
    (1, "Abrade"),
    (1, "Ancient Copper Dragon"),
    (1, "Arcane Signet"),
    (1, "Atsushi, the Blazing Sky"),
    (1, "Balefire Dragon"),
    (1, "Big Score"),
    (1, "Bolt Bend"),
    (1, "Castle Embereth"),
    (1, "Cavern of Souls"),
    (1, "Chandra, Dressed to Kill"),
    (1, "Chandra, Torch of Defiance"),
    (1, "Chaos Warp"),
    (1, "Curse-Marred Demon"),
    (1, "Defense Grid"),
    (1, "Den of the Bugbear"),
    (1, "Dragon Tempest"),
    (1, "Dragon's Hoard"),
    (1, "Dragonhawk, Fate's Tempest"),
    (1, "Dragonlord's Servant"),
    (1, "Dragonspeaker Shaman"),
    (1, "Embercleave"),
    (1, "Fable of the Mirror-Breaker"),
    (1, "Faceless Haven"),
    (1, "Forgotten Cave"),
    (1, "Gamble"),
    (1, "Ganax, Astral Hunter"),
    (1, "Glorybringer"),
    (1, "Goldspan Dragon"),
    (1, "Haven of the Spirit Dragon"),
    (1, "Hellkite Courser"),
    (1, "Hellkite Tyrant"),
    (1, "Herald's Horn"),
    (1, "Impact Tremors"),
    (1, "Inferno of the Star Mounts"),
    (1, "Irencrag Feat"),
    (1, "Jeska's Will"),
    (1, "Kolaghan Warmonger"),
    (1, "Mines of Moria"),
    (1, "Molten Echoes"),
    (1, "Mox Amber"),
    (1, "Nesting Dragon"),
    (1, "Nova Hellkite"),
    (1, "Nykthos, Shrine to Nyx"),
    (1, "Nyx Lotus"),
    (1, "Orb of Dragonkind"),
    (1, "Panharmonicon"),
    (1, "Purphoros, God of the Forge"),
    (1, "Ramunap Ruins"),
    (1, "Ruby Medallion"),
    (1, "Sarkhan's Triumph"),
    (1, "Sarkhan, Dragon Ascendant"),
    (1, "Sarkhan, Fireblood"),
    (1, "Scourge of Valkas"),
    (1, "Scourge of the Throne"),
    (1, "Shinka, the Bloodsoaked Keep"),
    (1, "Shivan Devastator"),
    (1, "Skred"),
    (1, "Smaug the Magnificent"),
    (22, "Snow-Covered Mountain"),
    (1, "Sokenzan, Crucible of Defiance"),
    (1, "Sol Ring"),
    (1, "Soul of New Phyrexia"),
    (1, "Temple of the Dragon Queen"),
    (1, "Terror of the Peaks"),
    (1, "The Fire Crystal"),
    (1, "The Misty Mountains Cold"),
    (1, "The One Ring"),
    (1, "There and Back Again"),
    (1, "Three Tree City"),
    (1, "Tibalt's Trickery"),
    (1, "Torbran, Thane of Red Fell"),
    (1, "Twinflame Tyrant"),
    (1, "Urza's Incubator"),
    (1, "Utvara Hellkite"),
    (1, "Vandalblast"),
    (1, "War Room"),
    (1, "Warstorm Surge"),
]

DAIN_COMMANDER = "Dáin of the Ancient Halls"
DAIN_LIST = [
    (1, "Dáin of the Ancient Halls"),
    (1, "Akroma's Will"),
    (1, "An Unexpected Party"),
    (1, "Ancient Tomb"),
    (1, "Arcane Signet"),
    (1, "Balin, Loremaster"),
    (1, "Battlefield Forge"),
    (1, "Bifur, Melodic Rider"),
    (1, "Blackblade Reforged"),
    (1, "Bofur, Reliable Guardian"),
    (1, "Bruenor Battlehammer"),
    (1, "Castle Embereth"),
    (1, "Cavern of Souls"),
    (1, "Champion's Helm"),
    (1, "Chaos Warp"),
    (1, "Clever Concealment"),
    (1, "Clifftop Retreat"),
    (1, "Colossus Hammer"),
    (1, "Command Tower"),
    (1, "Commander's Plate"),
    (1, "Conqueror's Flail"),
    (1, "Depala, Pilot Exemplar"),
    (1, "Dori, Bearer of Friends"),
    (1, "Dwalin, Weaponmaster"),
    (1, "Dwarven Hammer"),
    (1, "Dwarven Reinforcements"),
    (1, "Dáin Ironfoot"),
    (1, "Dáin's Company"),
    (1, "Elspeth, Storm Slayer"),
    (1, "Embercleave"),
    (1, "Enlightened Tutor"),
    (1, "Exotic Orchard"),
    (1, "Fairgrounds Warden"),
    (1, "Fearless Liberator"),
    (1, "Flawless Maneuver"),
    (1, "Flowering of the White Tree"),
    (1, "Furycalm Snarl"),
    (1, "Fíli and Kíli, Joyous"),
    (1, "Fíli the Pathfinder"),
    (1, "Gamble"),
    (1, "Generous Gift"),
    (1, "Gimli, Counter of Kills"),
    (1, "Giott, King of the Dwarves"),
    (1, "Glóin the Mighty"),
    (1, "Glóin, Dwarf Emissary"),
    (1, "Hammers of Moradin"),
    (1, "Helm of the Host"),
    (1, "Herald's Horn"),
    (1, "Icon of Ancestry"),
    (1, "Iron Hills"),
    (1, "Iron Hills Blacksmith"),
    (1, "Jeska's Will"),
    (1, "Kíli the Resourceful"),
    (1, "Lightning Greaves"),
    (1, "Loyal Tutor"),
    (1, "Minas Tirith"),
    (1, "Mines of Moria"),
    (1, "Moogles' Valor"),
    (8, "Mountain"),
    (1, "Path of Ancestry"),
    (1, "Path to Exile"),
    (10, "Plains"),
    (1, "Puresteel Paladin"),
    (1, "Reyav, Master Smith"),
    (1, "Rogue's Passage"),
    (1, "Rugged Prairie"),
    (1, "Shadowspear"),
    (1, "Shared Animosity"),
    (1, "Sigarda's Aid"),
    (1, "Skullclamp"),
    (1, "Slayers' Stronghold"),
    (1, "Sol Ring"),
    (1, "Stoneforge Mystic"),
    (1, "Sunscorched Divide"),
    (1, "Swiftfoot Boots"),
    (1, "Sword of the Animist"),
    (1, "Swords to Plowshares"),
    (1, "Teferi's Protection"),
    (1, "The Lonely Mountain"),
    (1, "The One Ring"),
    (1, "Thorin Oakenshield"),
    (1, "Thorin, King of Durin's Folk"),
    (1, "Thorin, Mountain-king"),
    (1, "Torbran, Thane of Red Fell"),
]


# ---------------------------------------------------------------------------
# Build deck from list + scryfall data
# ---------------------------------------------------------------------------
def build_deck_data(card_list: list[tuple[int, str]], cache: dict) -> list[dict]:
    deck = []
    missing = 0
    for qty, name in card_list:
        card = fetch_card(name, cache)
        if card is None:
            # Fallback: basic land or unknown
            tl = (
                "Basic Land"
                if name.lower()
                in (
                    "plains",
                    "mountain",
                    "island",
                    "forest",
                    "swamp",
                    "snow-covered mountain",
                    "snow-covered plains",
                )
                else "Unknown"
            )
            card = {
                "name_en": name,
                "mana_cost": None,
                "type_line": tl,
                "power": None,
                "toughness": None,
                "oracle_text": "",
            }
            missing += 1
        for _ in range(qty):
            deck.append(dict(card, quantity=1))
    if missing:
        print(f"  [INFO] {missing} cards not found on Scryfall, using fallback data")
    return deck


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def run_matchup(
    deck_a_list, cmdr_a, deck_b_list, cmdr_b, label_a, label_b, num_games=50, difficulty="expert"
):
    cache = load_cache()
    all_names = list(set(n for _, n in deck_a_list + deck_b_list))
    print(f"\nFetching card data from Scryfall ({len(all_names)} unique cards)...")
    fetch_cards_batch(all_names, cache)
    save_cache(cache)

    deck_a = build_deck_data(deck_a_list, cache)
    deck_b = build_deck_data(deck_b_list, cache)

    print(f"  Deck A ({label_a}): {len(deck_a)} cards")
    print(f"  Deck B ({label_b}): {len(deck_b)} cards")

    print(f"\nRunning {num_games} AI vs AI duels ({difficulty} difficulty)...")
    print(f"  {label_a} vs {label_b}")
    print("=" * 74)

    results = []
    for i in range(num_games):
        r = run_ai_duel(
            deck_a=deck_a,
            deck_b=deck_b,
            commander_a=cmdr_a,
            commander_b=cmdr_b,
            max_turns=30,
            difficulty=difficulty,
        )
        results.append(r)
        wa = label_a[:10]
        wb = label_b[:10]
        winner_name = wa if r.winner == 0 else wb if r.winner == 1 else "Draw"
        print(
            f"  Game {i+1:2d}: {winner_name:10s} wins | "
            f"T{r.turns:2d} | "
            f"{wa}={r.final_life[0]:3d}  {wb}={r.final_life[1]:3d} | "
            f"{r.kill_method}"
        )

    # Summary
    print(f"\n{'=' * 74}")
    print(f"SUMMARY: {label_a} vs {label_b} ({difficulty})")
    print(f"{'=' * 74}")

    wins_a = sum(1 for r in results if r.winner == 0)
    wins_b = sum(1 for r in results if r.winner == 1)
    draws = NUM_GAMES - wins_a - wins_b
    avg_turns = sum(r.turns for r in results) / len(results)
    avg_life_a = sum(r.final_life[0] for r in results) / len(results)
    avg_life_b = sum(r.final_life[1] for r in results) / len(results)

    print(f"\n  {label_a} Wins: {wins_a:3d} ({wins_a/num_games*100:.0f}%)")
    print(f"  {label_b} Wins: {wins_b:3d} ({wins_b/num_games*100:.0f}%)")
    print(f"  Draws:        {draws:3d} ({draws/num_games*100:.0f}%)")
    print(f"\n  Avg Turns:  {avg_turns:.1f}")
    min_a = min(r.final_life[0] for r in results)
    max_a = max(r.final_life[0] for r in results)
    min_b = min(r.final_life[1] for r in results)
    max_b = max(r.final_life[1] for r in results)
    print(f"  Avg Life {label_a}: {avg_life_a:.1f}  " f"(min={min_a}, max={max_a})")
    print(f"  Avg Life {label_b}: {avg_life_b:.1f}  " f"(min={min_b}, max={max_b})")

    from collections import Counter

    methods = Counter(r.kill_method for r in results)
    print("\n  Kill Methods:")
    for method, count in methods.most_common():
        print(f"    {method}: {count}")

    life_changed = sum(1 for r in results if r.final_life[0] != 40 or r.final_life[1] != 40)
    print(f"\n  Games with life change: {life_changed}/{num_games}")
    print(f"  Avg dmg to {label_a}: {40 - avg_life_a:.1f}")
    print(f"  Avg dmg to {label_b}: {40 - avg_life_b:.1f}")
    return results


# ---------------------------------------------------------------------------
NUM_GAMES = 50

if __name__ == "__main__":
    print("=" * 74)
    print("  REAL DECK SIMULATION — Giada vs Lathliss vs Dain")
    print("=" * 74)

    # Matchup 1: Giada vs Lathliss
    run_matchup(
        GIADA_LIST,
        GIADA_COMMANDER,
        LATHLISS_LIST,
        LATHLISS_COMMANDER,
        "Giada",
        "Lathliss",
        NUM_GAMES,
        "expert",
    )

    print("\n\n" + "#" * 74 + "\n")

    # Matchup 2: Giada vs Dain
    run_matchup(
        GIADA_LIST, GIADA_COMMANDER, DAIN_LIST, DAIN_COMMANDER, "Giada", "Dain", NUM_GAMES, "expert"
    )

    print("\n\n" + "#" * 74 + "\n")

    # Matchup 3: Lathliss vs Dain
    run_matchup(
        LATHLISS_LIST,
        LATHLISS_COMMANDER,
        DAIN_LIST,
        DAIN_COMMANDER,
        "Lathliss",
        "Dain",
        NUM_GAMES,
        "expert",
    )

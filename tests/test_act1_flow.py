"""Tests for PR 6 full Act I non-combat flow, Shrine events, Boss relics, and combat relics."""

from spirepilot.combat import legal, search
from spirepilot.decision import evaluate
from spirepilot.model import parse_state
from spirepilot.planning import decide


def _base_choice(scene, options, *, hp=60, max_hp=80, gold=120, floor=5, relics=None):
    return {
        "run": "act1-flow",
        "scene": scene,
        "character": "IRONCLAD",
        "act": 1,
        "floor": floor,
        "ascension": 0,
        "player": {"hp": hp, "max_hp": max_hp, "gold": gold},
        "relics": [{"id": r, "counter": -1} for r in (relics or ["Burning Blood"])],
        "deck": [
            {"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True},
            {"id": "Defend_R", "type": "SKILL", "name": "防御", "upgrades": 0, "can_upgrade": True},
            {"id": "Bash", "type": "ATTACK", "name": "痛击", "upgrades": 0, "can_upgrade": True},
        ],
        "options": options,
    }


def _base_combat(*, hand, enemies, energy=3, hp=60, max_hp=80, block=0, powers=None, relics=None, cards_played=0):
    return {
        "run": "act1-relics",
        "character": "IRONCLAD",
        "act": 1,
        "floor": 6,
        "turn": 1,
        "ascension": 0,
        "cards_played": cards_played,
        "player": {
            "hp": hp,
            "max_hp": max_hp,
            "block": block,
            "energy": energy,
            "powers": powers or {},
        },
        "relics": relics or [{"id": "Burning Blood", "counter": -1}],
        "hand": hand,
        "enemies": enemies,
    }


def test_combat_reward_priority_and_full_potion_slot():
    raw = _base_choice(
        "combat_reward",
        [
            {"kind": "gold", "label": "25 金币", "enabled": True},
            {"kind": "relic", "label": "金刚杵", "id": "Vajra", "enabled": True},
            {"kind": "card", "label": "卡牌奖励", "enabled": True},
            {"kind": "potion", "label": "火焰药水", "id": "Fire Potion", "enabled": False},
            {"kind": "proceed", "label": "继续前进", "enabled": True},
        ],
    )
    advice = decide(raw)
    assert advice.pick == 1  # Relic highest priority
    assert advice.options[3].enabled is False  # Full potion slot respected

    # Once only proceed remains, proceed is chosen cleanly.
    done = _base_choice("combat_reward", [{"kind": "proceed", "label": "继续前进", "enabled": True}])
    assert decide(done).pick == 0


def test_boss_relic_pyramid_snecko_conflict_and_energy_pick():
    raw = _base_choice(
        "boss_relic",
        [
            {"kind": "relic", "label": "符文金字塔", "id": "Runic Pyramid", "enabled": True},
            {"kind": "relic", "label": "小房子", "id": "Tiny House", "enabled": True},
            {"kind": "skip", "label": "跳过首领遗物", "enabled": True},
        ],
        floor=16,
    )
    assert decide(raw).pick == 0

    # With Snecko Eye already held, Runic Pyramid is heavily penalized below Tiny House.
    with_snecko = _base_choice(
        "boss_relic",
        raw["options"],
        floor=16,
        relics=["Burning Blood", "Snecko Eye"],
    )
    assert decide(with_snecko).pick == 1


def test_chest_proceed_and_shrine_events():
    chest = _base_choice("chest", [{"kind": "open", "label": "打开宝箱", "enabled": True}], floor=9)
    assert decide(chest).pick == 0

    shop_enter = _base_choice(
        "proceed",
        [
            {"kind": "open_shop", "label": "打开商店", "enabled": True},
            {"kind": "proceed", "label": "继续前进", "enabled": True},
        ],
    )
    assert decide(shop_enter).pick == 0

    # Mushrooms healthy -> stomp; Omamori GoldShrine -> desecrate!
    mushrooms = _base_choice(
        "event",
        [
            {"kind": "stomp", "label": "踩扁", "enabled": True},
            {"kind": "eat", "label": "吃下", "enabled": True},
        ],
        hp=70,
    )
    mushrooms["event"] = "Mushrooms"
    assert decide(mushrooms).pick == 0

    gold_shrine = _base_choice(
        "event",
        [
            {"kind": "pray", "label": "祈祷", "enabled": True},
            {"kind": "desecrate", "label": "亵渎", "enabled": True},
            {"kind": "leave", "label": "离开", "enabled": True},
        ],
        relics=["Burning Blood", "Omamori"],
    )
    gold_shrine["event"] = "GoldShrine"
    assert decide(gold_shrine).pick == 1

    # Single-option continuation button in events works cleanly.
    cont = _base_choice("event", [{"kind": "continue", "label": "继续", "enabled": True}])
    cont["event"] = "GoldenWing"
    dec = evaluate(cont, decision_id="ev-1")
    assert dec.status == "ok"
    assert dec.best.executable is True


def test_combat_relics_torii_tungsten_buffer_strike_dummy_choker_and_medkit():
    # StrikeDummy + Vigor (Akabeko) increases Strike_R from 6 to 6+3+8 = 17!
    raw_atk = _base_combat(
        hand=[{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 17, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
        powers={"Vigor": 8},
        relics=[{"id": "StrikeDummy", "counter": -1}, {"id": "Akabeko", "counter": -1}],
    )
    assert search(parse_state(raw_atk)).best.outcome.won is True

    # Torii + TungstenRod reduces a 5-damage incoming hit to 1 (Torii) -> 0 (TungstenRod)!
    raw_def = _base_combat(
        hand=[{"id": "Void", "upgrades": 0, "cost": -2}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 40, "block": 0, "intent": "ATTACK", "damage": 5, "hits": 3, "powers": {}}],
        relics=[{"id": "Torii", "counter": -1}, {"id": "TungstenRod", "counter": -1}],
    )
    res_def = search(parse_state(raw_def))
    assert res_def.best.outcome.loss == 0

    # Buffer (FossilizedHelix) blocks 1 heavy hit cleanly.
    raw_buf = _base_combat(
        hand=[{"id": "Void", "upgrades": 0, "cost": -2}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 40, "block": 0, "intent": "ATTACK", "damage": 20, "hits": 1, "powers": {}}],
        powers={"Buffer": 1},
        relics=[{"id": "FossilizedHelix", "counter": -1}],
    )
    assert search(parse_state(raw_buf)).best.outcome.loss == 0

    # Velvet Choker blocks playing a 7th card when cards_played == 6.
    raw_choker = _base_combat(
        hand=[{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 10, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
        relics=[{"id": "Velvet Choker", "counter": 6}],
        cards_played=6,
    )
    assert list(legal(parse_state(raw_choker))) == []

    # Medical Kit lets Wound be played for 0 energy and exhaust!
    raw_med = _base_combat(
        hand=[{"id": "Wound", "upgrades": 0, "cost": -2}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 3, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
        relics=[{"id": "Medical Kit", "counter": -1}, {"id": "Charon's Ashes", "counter": -1}],
    )
    assert search(parse_state(raw_med)).best.outcome.won is True

    # Chemical X adds +2 hits to Whirlwind (0 energy -> 2 hits * 5 = 10 lethal!).
    raw_chemx = _base_combat(
        hand=[{"id": "Whirlwind", "upgrades": 0, "cost": -1}],
        enemies=[{"id": "Cultist", "name": "邪教徒", "hp": 10, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
        energy=0,
        relics=[{"id": "Chemical X", "counter": -1}],
    )
    assert search(parse_state(raw_chemx)).best.outcome.won is True

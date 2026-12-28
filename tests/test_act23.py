"""Tests for PR 7 Acts II-III expansion, declarative capabilities, and Act3 vs Heart goals."""

import json
from pathlib import Path

import pytest

from spirepilot.capabilities import SUPPORTED_ACTS, capability_manifest
from spirepilot.combat import Action, apply, legal, search
from spirepilot.decision import evaluate
from spirepilot.model import ENEMIES, Unsupported, parse_state
from spirepilot.planning import decide

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _combat(act, hand, enemies, *, energy=3, hp=60, max_hp=80, block=0, powers=None, relics=None):
    return {
        "run": f"act{act}-test",
        "character": "IRONCLAD",
        "act": act,
        "floor": 20 if act == 2 else 42,
        "turn": 1,
        "ascension": 7,
        "player": {
            "hp": hp,
            "max_hp": max_hp,
            "energy": energy,
            "block": block,
            "powers": powers or {},
        },
        "relics": relics or [{"id": "Burning Blood", "counter": -1}],
        "hand": hand,
        "enemies": enemies,
    }


def test_capabilities_manifest_and_act5_refusal():
    manifest = capability_manifest()
    assert manifest["acts"] == [1, 2, 3, 4]
    assert SUPPORTED_ACTS == frozenset({1, 2, 3, 4})
    assert len(ENEMIES) == 65

    act5 = _combat(
        5,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "Cultist", "name": "邪教徒", "hp": 20, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
    )
    with pytest.raises(Unsupported, match="第 1～4 章"):
        parse_state(act5)


def test_act2_byrd_flight_grounding_and_example():
    raw = json.loads((EXAMPLES / "act2_byrd.json").read_text(encoding="utf-8"))
    res = search(parse_state(raw))
    # Sword Boomerang hits 3 times -> knocks Byrd out of Flight(3), cancelling 6 damage!
    assert res.best.steps[0].action.slot == 1
    assert res.best.outcome.loss == 0


def test_act2_malleable_plated_armor_and_hex():
    # Snake Plant Malleable grants escalating block on unblocked attack hits.
    raw = _combat(
        2,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "SnakePlant", "name": "蛇花", "hp": 70, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Malleable": 3}}],
    )
    after = apply(parse_state(raw), Action(1, 1)).state
    assert after.enemies[0].block == 3
    assert after.enemies[0].malleable == 4

    # Shelled Parasite Plated Armor loses 1 stack on unblocked attack damage.
    raw_sp = _combat(
        2,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "Shelled Parasite", "name": "带壳寄生虫", "hp": 60, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Plated Armor": 14}}],
    )
    after_sp = apply(parse_state(raw_sp), Action(1, 1)).state
    assert after_sp.enemies[0].plated_armor == 13


def test_act3_time_eater_warp_slow_shifting_intangible_curiosity_spiker_exploder_and_writhing():
    # Time Eater at Time Warp 11: playing Heavy Blade+ (34 dmg) kills BEFORE turn ends,
    # whereas Strike_R triggers Time Warp 12 and ends turn immediately!
    raw_te = json.loads((EXAMPLES / "act3_time_eater.json").read_text(encoding="utf-8"))
    res_te = search(parse_state(raw_te))
    assert res_te.best.outcome.won is True
    assert res_te.best.steps[0].action.slot == 1

    # Playing Strike_R instead hits Time Warp 12 -> time_warp_ended stops further plays & +2 Str!
    after_warp = apply(parse_state(raw_te), Action(2, 1)).state
    assert after_warp.time_warp_ended is True
    assert list(legal(after_warp)) == []
    assert after_warp.enemies[0].incoming == 28

    # Giant Head Slow scales attack damage by +10% per stack.
    raw_gh = _combat(
        3,
        [
            {"id": "Defend_R", "upgrades": 0, "cost": 1},
            {"id": "Bludgeon", "upgrades": 0, "cost": 3},
        ],
        [{"id": "GiantHead", "name": "巨石头像", "hp": 500, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Slow": 2}}],
        energy=4,
    )
    s1 = apply(parse_state(raw_gh), Action(1)).state
    assert s1.enemies[0].slow == 3
    step_atk = apply(s1, Action(2, 1))
    assert step_atk.damage == 32 * 13 // 10  # 41

    # Nemesis Intangible clamps Bludgeon (32) down to 1 damage!
    raw_nem = _combat(
        3,
        [{"id": "Bludgeon", "upgrades": 0, "cost": 3}],
        [{"id": "Nemesis", "name": "天罚", "hp": 185, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Intangible": 1}}],
    )
    assert apply(parse_state(raw_nem), Action(1, 1)).damage == 1

    # Transient Shifting reduces incoming attack by HP lost!
    raw_tr = _combat(
        3,
        [{"id": "Bludgeon", "upgrades": 0, "cost": 3}],
        [{"id": "Transient", "name": "瞬息魔", "hp": 999, "block": 0, "intent": "ATTACK", "damage": 40, "hits": 1, "powers": {"Shifting": 1, "Fading": 4}}],
    )
    after_tr = apply(parse_state(raw_tr), Action(1, 1)).state
    assert after_tr.enemies[0].incoming == 8

    # Awakened One Curiosity adds Strength when a Power card is played.
    raw_ao = _combat(
        3,
        [{"id": "Inflame", "upgrades": 0, "cost": 1}],
        [{"id": "AwakenedOne", "name": "觉醒者", "hp": 300, "block": 0, "intent": "ATTACK", "damage": 20, "hits": 1, "powers": {"Curiosity": 2, "Unawakened": 1}}],
    )
    after_ao = apply(parse_state(raw_ao), Action(1)).state
    assert after_ao.enemies[0].incoming == 22

    # Spiker Thorns deals blockable retaliation damage when attacked.
    raw_spiker = _combat(
        3,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "Spiker", "name": "尖刺机", "hp": 50, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Thorns": 5}}],
    )
    assert apply(parse_state(raw_spiker), Action(1, 1)).state.hp == 55

    # Exploder at Explosive == 1 explodes for 30 at end of turn if not killed.
    raw_exp = _combat(
        3,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "Exploder", "name": "自爆机", "hp": 6, "block": 0, "intent": "UNKNOWN", "damage": 0, "hits": 0, "powers": {"Explosive": 1}}],
    )
    res_exp = search(parse_state(raw_exp))
    assert res_exp.baseline.loss == 30
    assert res_exp.best.outcome.won is True

    # Writhing Mass Compulsive flags opaque pending intent change on attack.
    raw_wm = _combat(
        3,
        [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        [{"id": "WrithingMass", "name": "扭曲团块", "hp": 160, "block": 0, "intent": "ATTACK", "damage": 15, "hits": 1, "powers": {"Compulsive": 1, "Malleable": 3}}],
    )
    after_wm = apply(parse_state(raw_wm), Action(1, 1)).state
    assert after_wm.opaque is True

    # Player Constricted deals end-of-turn damage & IntangiblePlayer caps incoming hits to 1.
    raw_con = _combat(
        3,
        [{"id": "Void", "upgrades": 0, "cost": -2}],
        [{"id": "Serpent", "name": "尖塔生长物", "hp": 150, "block": 0, "intent": "ATTACK", "damage": 20, "hits": 1, "powers": {}}],
        powers={"Constricted": 10, "IntangiblePlayer": 1},
    )
    res_con = search(parse_state(raw_con))
    assert res_con.best.outcome.loss == 2  # 1 from Constricted + 1 from Attack!


def test_act2_act3_events_and_heart_vs_act3_goal():
    # Act 2 event: TheLibrary when low HP prefers sleep; healthy prefers read.
    lib = {
        "run": "r2",
        "scene": "event",
        "event": "TheLibrary",
        "character": "IRONCLAD",
        "act": 2,
        "floor": 25,
        "ascension": 0,
        "player": {"hp": 30, "max_hp": 80, "gold": 100},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": [{"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True}],
        "options": [
            {"kind": "read", "label": "阅读", "enabled": True},
            {"kind": "sleep", "label": "睡觉", "enabled": True},
        ],
    }
    assert decide(lib).pick == 1

    # Act 3 event: MindBloom healthy -> fight Act 1 Boss for rare relic.
    mb = dict(lib, act=3, floor=40, event="MindBloom", player={"hp": 68, "max_hp": 80, "gold": 100})
    mb["options"] = [
        {"kind": "fight", "label": "我必凯旋", "enabled": True},
        {"kind": "upgrade", "label": "我已觉醒", "enabled": True},
        {"kind": "rich", "label": "我将富有", "enabled": True},
    ]
    assert decide(mb).pick == 0

    # Act 3 Campfire floor 48: act3 goal prefers smith, heart goal without ruby key forces recall!
    camp = {
        "run": "r3",
        "scene": "campfire",
        "character": "IRONCLAD",
        "act": 3,
        "floor": 48,
        "ascension": 0,
        "goal": "act3",
        "keys": [],
        "player": {"hp": 72, "max_hp": 80, "gold": 100},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": [{"id": "Bash", "type": "ATTACK", "name": "痛击", "upgrades": 0, "can_upgrade": True}],
        "options": [
            {"kind": "rest", "label": "休息", "enabled": True},
            {"kind": "smith", "label": "锻造", "enabled": True},
            {"kind": "recall", "label": "冥想", "enabled": True},
        ],
    }
    assert decide(camp).pick == 1
    camp_heart = dict(camp, goal="heart")
    assert decide(camp_heart).pick == 2
    assert evaluate(camp_heart, decision_id="c3-1").best.executable is True


def test_act23_event_colorless_cards_in_combat():
    raw = _combat(
        2,
        [
            {"id": "Bite", "upgrades": 0, "cost": 1},
            {"id": "Ghostly", "upgrades": 0, "cost": 1},
            {"id": "RitualDagger", "upgrades": 0, "cost": 1, "base_damage": 21},
            {"id": "J.A.X.", "upgrades": 0, "cost": 0},
            {"id": "Madness", "upgrades": 0, "cost": 1},
        ],
        [
            {
                "id": "Cultist",
                "name": "邪教徒",
                "hp": 40,
                "max_hp": 50,
                "block": 0,
                "intent": "ATTACK",
                "damage": 30,
                "hits": 1,
                "attack_base": 30,
                "powers": {},
            }
        ],
        energy=4,
        hp=40,
    )
    state = parse_state(raw)
    # Bite heals 2 HP and deals 7 damage.
    s1 = apply(state, Action(1, 1))
    assert s1.damage == 7 and s1.state.hp == 42
    # Ghostly (Apparition) grants IntangiblePlayer -> 30 incoming clamped to 1!
    s2 = apply(s1.state, Action(2))
    assert dict(s2.state.buffs).get("IntangiblePlayer") == 1
    # RitualDagger uses live base_damage=21!
    s3 = apply(s2.state, Action(3, 1))
    assert s3.damage == 21
    # J.A.X. pays 3 HP for +2 Strength.
    s4 = apply(s3.state, Action(4))
    assert s4.state.hp == 39 and s4.state.strength == 2
    # Madness reduces sole remaining card (if any) cleanly.
    s5 = apply(s4.state, Action(5))
    assert s5.played.events

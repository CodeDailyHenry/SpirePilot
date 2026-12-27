import json
from itertools import permutations
from pathlib import Path

import pytest

from spirepilot.builds import Strategy
from spirepilot.ironclad import RULES
from spirepilot.model import CARDS
from spirepilot.planning import decide

STRENGTH = ["Inflame", "Spot Weakness", "Pummel", "Twin Strike"]


def card(cid, level=0):
    name = RULES[cid].name
    return dict(id=cid, name=name, upgrades=level, type="SKILL", can_upgrade=not level)


def reward(deck, offers):
    raw = json.loads(
        (Path(__file__).parents[1] / "examples/card_reward_v69.json").read_text(
            encoding="utf8"
        )
    )
    raw["deck"].extend(card(cid) for cid in deck)
    raw["options"] = [
        dict(kind="card", id=cid, label=RULES[cid].name, enabled=True) for cid in offers
    ] + [raw["options"][-1]]
    return raw


def test_coverage_is_independent_of_battle_rules():
    assert len(RULES) == 75
    assert {
        k
        for k, v in CARDS.items()
        if not v.get("status")
        and not v.get("curse")
        and v.get("color", "red") == "red"
    } == set(RULES)
    assert CARDS["Combust"]["buff"] == [5, 7]
    assert CARDS["Flame Barrier"]["block"] == [12, 16]


@pytest.mark.parametrize("cid", sorted(RULES))
def test_normal_and_upgrade_explained(cid):
    raw = reward([], [cid])
    raw["options"].insert(1, dict(raw["options"][0], upgrades=1))
    result = decide(raw)
    base, plus = result.options[:2]
    assert not result.partial
    assert RULES[cid].effect(0) in base.reason
    assert RULES[cid].effect(1) in plus.reason
    assert RULES[cid].effect(0) != RULES[cid].effect(1)


def test_repeated_searing_blow():
    assert [RULES["Searing Blow"].effect(n) for n in range(3)] == [
        f"2 费单体 {d} 伤害，可反复升级。" for d in (12, 16, 21)
    ]


def test_mixed_cards_preserve_strength_without_inferring_barricade():
    for offers in permutations(["Body Slam", "Sword Boomerang", "Burning Pact"]):
        raw = reward(STRENGTH + ["Flame Barrier", "True Grit"], offers)
        result = decide(raw)
        assert result.best.label == "飞剑回旋镖"
        assert "力量" in result.best.reason and "燃烧" in result.best.reason
        assert "短板" in result.build and "盾战" not in result.build
        assert "格挡" in result.options[offers.index("Body Slam")].reason
        assert "过牌" in result.options[offers.index("Burning Pact")].reason


def test_preference_pivot_keeps_original_choice_and_lock_resists_it():
    raw = reward(STRENGTH, ["Limit Break", "Dark Embrace"])
    pref = Strategy("prefer", "exhaust")
    result = decide(raw, pref)
    assert result.strategy == pref and "转向" in result.build
    assert result.best.label == "突破极限"
    locked = decide(raw, Strategy("lock", "exhaust"))
    assert locked.best.label != "突破极限"
    assert "转向" not in locked.build
    assert (
        decide(
            reward([], ["Entrench", "Limit Break"]), Strategy("lock", "exhaust")
        ).best.label
        == "跳过"
    )


@pytest.mark.parametrize(
    "deck,offers,focus,best",
    [
        (
            ["Corruption", "True Grit"],
            ["Feel No Pain", "Twin Strike"],
            "烧牌",
            "无惧疼痛",
        ),
        (["Barricade", "Impervious"], ["Body Slam", "Twin Strike"], "盾战", "全身撞击"),
        (STRENGTH, ["Flame Barrier", "Clash"], "力量", "火焰屏障"),
        (STRENGTH, ["Burning Pact", "Clash"], "力量", "燃烧契约"),
    ],
)
def test_plan_uses_complementary_tools(deck, offers, focus, best):
    answer = decide(reward(deck, offers))
    assert focus in answer.build and answer.best.label == best


def test_mixed_engines_and_relic_evidence():
    raw = reward(["Corruption", "Dark Embrace", "Twin Strike"], ["Pummel"])
    raw["relics"].append({"id": "Vajra", "counter": -1})
    answer = decide(raw)
    assert all(x in answer.build for x in ("力量", "金刚杵", "烧牌"))
    assert "金刚杵" in answer.best.reason


def test_dilution_and_skip():
    raw = reward(STRENGTH + ["Shrug It Off"] * 2, ["Shrug It Off", "Clash"])
    result = decide(raw)
    assert "稀释" in result.options[0].reason and result.best.label == "跳过"


def test_keep_and_upgrade_core_in_grid_and_campfire():
    raw = reward(STRENGTH, [])
    raw["options"] = [
        dict(c, kind="target", enabled=True, label=c["name"]) for c in raw["deck"]
    ]
    raw["scene"] = "remove"
    answer = decide(raw)
    assert answer.best.label == "打击" and "保留" in answer.options[10].reason
    raw["scene"] = "upgrade"
    answer = decide(raw)
    assert answer.best.label in ("燃烧", "观察弱点", "连续拳", "双重打击")
    assert "力量" in answer.best.reason
    raw.update(
        scene="campfire", options=[dict(kind="smith", enabled=True, label="锻造")]
    )
    assert answer.best.label in decide(raw).best.reason


def test_tied_rewards_are_stable_and_do_not_silently_prefer_slot_zero():
    raw = reward([], ["Wild Strike", "Ghostly Armor"])
    raw["deck"].extend([card("Iron Wave"), card("Iron Wave")])
    raw["options"].pop()
    first = decide(raw)
    raw["options"].reverse()
    second = decide(raw)
    assert first.tied == (0, 1) and second.tied == (0, 1)
    assert first.best.label == second.best.label
    assert "并列" in first.note and "相同" in first.note


def test_low_health_and_repeated_multihit_cards_can_be_skipped():
    raw = reward(
        STRENGTH + ["Twin Strike", "Twin Strike"],
        ["Twin Strike", "Offering", "Combust"],
    )
    raw["player"]["hp"] = 6
    result = decide(raw, Strategy("lock", "strength"))
    assert result.best.label == "跳过"
    assert "稀释" in result.options[0].reason
    assert "生命偏低" in result.options[1].reason


def test_lock_allows_needed_defense_and_all_protected_grid_can_decline():
    raw = reward(STRENGTH, ["Flame Barrier", "Entrench"])
    lock = Strategy("lock", "strength")
    assert decide(raw, lock).best.label == "火焰屏障"
    raw.update(
        scene="remove",
        options=[dict(card("Inflame"), kind="target", label="燃烧", enabled=True)],
    )
    answer = decide(raw, lock)
    assert answer.pick is None and "保留" in answer.note
    assert "永久" in answer.options[0].reason


def test_upgraded_true_grit_controls_exhaust_and_preserves_other_skills():
    raw = reward(["True Grit", "Corruption", "Dark Embrace"], ["True Grit"])
    raw["options"].insert(1, dict(raw["options"][0], upgrades=1, label="坚毅+"))
    advice = decide(raw)
    assert advice.pick == 1
    assert "随机" in advice.options[0].reason and "指定" in advice.options[1].reason


def test_no_engine_without_triggers_and_no_unconditional_pivot():
    raw = reward(["Dark Embrace", "Feel No Pain"], ["Burning Pact"])
    assert "方向未定" in decide(raw).build
    raw = reward(["Inflame", "Pummel"], ["Barricade"])
    pref = Strategy("prefer", "block")
    assert "转向" not in decide(raw, pref).build
    raw["floor"] = 9
    assert "转向力量" in decide(raw, pref).build


def test_replay_handles_old_missing_or_malformed_advice():
    from spirepilot.planning import historical

    old = dict(options=[dict(label="打击", reason="旧建议")], pick=0)
    assert "旧版未记录策略" in historical(old) and "旧建议" in historical(old)
    assert "无首选" in historical(dict(old, pick=None))
    assert "未保存" in historical(None)
    assert "无法解读" in historical(dict(old, pick=-1))


@pytest.mark.parametrize(
    "mode,focus",
    [("auto", "strength"), ("lock", None), ("prefer", "unknown"), ("bogus", None)],
)
def test_bad_strategy(mode, focus):
    with pytest.raises(ValueError):
        Strategy(mode, focus)


@pytest.mark.parametrize(
    "deck,offer,expected",
    [
        (["Twin Strike"], "Inflame", "双重打击"),
        (["Impervious"], "Exhume", "岿然不动"),
        (["Wild Strike"], "Burning Pact", "状态牌"),
        (["True Grit"], "Sentinel", "消耗"),
        (["Flame Barrier", "Impervious"], "Body Slam", "同回合"),
        (["Power Through"], "Barricade", "硬撑"),
        (["Barricade"], "Impervious", "壁垒"),
        (["Immolate"], "Evolve", "状态牌"),
        (["Combust"], "Rupture", "自燃"),
    ],
)
def test_explanation_links_real_cards(deck, offer, expected):
    assert expected in decide(reward(deck, [offer])).options[0].reason


def test_curse_and_unknown_card_are_distinguished():
    raw = reward(["Perfected Strike", "Iron Wave", "True Grit"], [])
    raw["deck"] += [
        dict(card("Strike_R"), id="Mystery", name="未知牌"),
        dict(card("Strike_R"), type="CURSE", id="Regret", name="悔恨"),
        dict(card("Strike_R"), type="CURSE", id="AscendersBane", name="进阶之灾"),
    ]
    raw.update(
        scene="remove",
        options=[
            dict(c, kind="target", enabled=True, label=c["name"]) for c in raw["deck"]
        ],
    )
    answer = decide(raw)
    assert answer.best.label == "悔恨"
    assert not answer.options[-1].enabled
    assert "未知牌" in answer.build and "未评估" in answer.options[-3].reason
    assert "完美打击" in answer.options[0].reason
    raw.update(
        scene="shop", options=[dict(kind="purge", price=50, label="删牌", enabled=True)]
    )
    assert "悔恨" in decide(raw).best.reason


def test_repeat_upgrades_and_nonstandard_levels():
    raw = reward([], ["Combust"])
    raw["options"][0]["upgrades"] = 2
    assert decide(raw).partial
    raw.update(
        scene="upgrade",
        options=[
            dict(
                card("Searing Blow", 2),
                kind="target",
                label="灼热攻击+2",
                enabled=True,
                can_upgrade=True,
            )
        ],
    )
    assert "27" in decide(raw).best.reason


def test_draw_from_dark_embrace_requires_an_exhaust_outlet():
    alone = decide(reward(["Dark Embrace"], ["Burning Pact"]))
    assert "补足过牌" in alone.options[0].reason
    raw = reward(["Dark Embrace", "Corruption", "Feel No Pain"], ["Burning Pact"])
    answer = decide(raw)
    assert "烧牌" in answer.build and "保留" in answer.build
    assert "过牌" not in answer.build.split("短板")[-1]
    assert "补足过牌" not in answer.options[0].reason


def test_remove_duplicate_instead_of_lone_defense():
    raw = reward(STRENGTH + ["Cleave", "Cleave", "Flame Barrier"], [])
    raw.update(
        scene="remove",
        options=[
            dict(c, kind="target", label=c["name"], enabled=True)
            for c in raw["deck"][-3:]
        ],
    )
    result = decide(raw)
    assert result.best.label == "顺劈斩" and "重复" in result.best.reason
    assert "保留" in result.options[2].reason and "防守" in result.options[2].reason


@pytest.mark.parametrize(
    "cid,normal,upgraded",
    [
        ("Combust", "群伤 5", "群伤 7"),
        ("Flame Barrier", "12 格挡", "16 格挡"),
        ("Twin Strike", "各打 5", "各打 7"),
        ("Sword Boomerang", "3 段", "4 段"),
        ("Burning Pact", "抽 2", "抽 3"),
        ("Limit Break", "翻倍后消耗", "不再消耗"),
        ("Entrench", "2 费", "1 费"),
        ("Armaments", "一张手牌", "全部手牌"),
        ("Corruption", "3 费", "2 费"),
        ("Feel No Pain", "3 格挡", "4 格挡"),
    ],
)
def test_key_upgrade_effects(cid, normal, upgraded):
    assert normal in RULES[cid].effect(0)
    assert upgraded in RULES[cid].effect(1)

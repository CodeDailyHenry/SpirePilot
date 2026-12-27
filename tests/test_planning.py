import json
from pathlib import Path

import pytest

from spirepilot.model import Unsupported
from spirepilot.planning import decide


def scene(name):
    return json.loads(
        (Path(__file__).parents[1] / "examples" / (name + ".json")).read_text(
            encoding="utf8"
        )
    )


@pytest.mark.parametrize(
    "name,expected",
    [
        ("neow", "最大生命值 +8"),
        ("card_reward", "顺劈斩"),
        ("campfire", "休息"),
        ("shop", "顺劈斩"),
        ("event", "香蕉"),
    ],
)
def test_choices_preserve_position_and_recommend(name, expected):
    raw = scene(name)
    answer = decide(raw)
    assert expected in answer.best.label
    assert [o.label for o in answer.options] == [o["label"] for o in raw["options"]]
    assert answer.best.enabled and answer.best.reason


def test_neow_respects_cost_not_slot():
    raw = scene("neow")
    raw["options"].reverse()
    answer = decide(raw)
    assert answer.pick == 2 and "99" in answer.options[1].reason
    assert "随机" in answer.options[0].reason
    raw["options"][2]["enabled"] = False
    assert decide(raw).best.label.startswith("从牌组")
    raw["options"][3]["kind"] = "NEW_MOD"
    assert decide(raw).best is None


def test_short_neow_and_missing_drawback():
    raw = scene("neow")
    raw["options"] = raw["options"][:2]
    raw["options"][0].update(kind="THREE_ENEMY_KILL", label="前三战")
    assert len(decide(raw).options) == 2
    del raw["options"][1]["drawback"]
    with pytest.raises(Unsupported):
        decide(raw)


def test_map_follows_edges_and_avoids_elite_at_low_health():
    raw = scene("map")
    advice = decide(raw)
    assert advice.pick == 0
    assert len(advice.options) == 2
    assert "篝火" in advice.best.label and "商店" in advice.best.reason
    assert "宝箱" in advice.best.path[-1]
    raw["player"].update(hp=88)
    raw["starts"] = [4]
    assert len(decide(raw).options) == 1
    assert "精英" in decide(raw).best.label


@pytest.mark.parametrize(
    "bad",
    [
        lambda s: s.update(starts=[5]),
        lambda s: s["nodes"][0].update(next=[6]),
        lambda s: s["nodes"].append(s["nodes"][0]),
        lambda s: s["nodes"][0].update(kind="unknown"),
        lambda s: s["nodes"][0].update(next=[]),
        lambda s: s.update(nodes=[]),
    ],
)
def test_map_rejects_missing_edges_and_incomplete_graph(bad):
    raw = scene("map")
    bad(raw)
    with pytest.raises(Unsupported):
        decide(raw)


def test_card_duplicates_skip_and_unknown():
    raw = scene("card_reward")
    raw["options"] = [raw["options"][1], raw["options"][-1]]
    assert decide(raw).pick == 0
    raw["deck"] += [
        dict(id="Cleave", type="ATTACK", name="顺劈斩", upgrades=0, can_upgrade=True)
    ] * 2
    assert decide(raw).best.label == "跳过"
    raw["options"][0].update(id="Mystery")
    answer = decide(raw)
    assert answer.best.label == "跳过"
    assert "仅比较已知" in answer.note and "未评估" in answer.options[0].reason


def test_v69_reward_explains_every_option_and_keeps_combat_separate(sample):
    from spirepilot.model import parse_state

    raw = scene("card_reward_v69")
    advice = decide(raw)
    assert advice.pick in (0, 1, 2)
    assert [o.label for o in advice.options] == ["自燃", "火焰屏障", "双重打击", "跳过"]
    for option, term in zip(
        advice.options, ["生命", "格挡", "两段", "精简"], strict=True
    ):
        assert term in option.reason
    for index in (0, 1):
        assert "暂未纳入" not in advice.options[index].reason
        sample["hand"][0]["id"] = raw["options"][index]["id"]
        assert parse_state(sample).hand[0].name == advice.options[index].label
    assert "战斗模拟" not in advice.options[2].reason


def test_mixed_unknown_reward_never_moves_or_selects_unknown():
    raw = scene("card_reward_v69")
    raw["options"][1].update(id="NewModCard", label="陌生牌")
    raw["options"][0]["enabled"] = False
    answer = decide(raw)
    assert answer.pick == 2 and "仅比较已知" in answer.note
    assert answer.options[1].label == "陌生牌"
    assert answer.options[1].enabled and "未评估" in answer.options[1].reason
    raw["options"] = raw["options"][:2]
    assert decide(raw).pick is None


def test_shop_updates_and_honors_budget():
    raw = scene("shop")
    raw["player"]["gold"] = 40
    answer = decide(raw)
    assert answer.best.label == "离开"
    assert all(not c.enabled for c in answer.options[:-1])
    raw["player"]["gold"] = 199
    assert decide(raw).best.label == "金刚杵"
    raw["options"][1]["enabled"] = False
    assert decide(raw).best.label != "金刚杵"


def test_campfire_and_upgrade_eligibility():
    raw = scene("campfire")
    raw["player"]["hp"] = 79
    result = decide(raw)
    assert result.best.label == "锻造" and "痛击" in result.best.reason
    raw["deck"][-1]["can_upgrade"] = False
    assert "痛击" not in decide(raw).best.reason
    raw["options"][1]["enabled"] = False
    assert decide(raw).best.label != "锻造"


def test_relic_disables_rest_even_when_flag_is_stale():
    raw = scene("campfire")
    raw["relics"].append(dict(id="Coffee Dripper", counter=-1))
    assert decide(raw).best.label == "锻造"
    assert not decide(raw).options[0].enabled


def test_event_does_not_guess_unrecognized_or_modded_options():
    raw = scene("event")
    raw["player"]["hp"] = 79
    assert "甜甜圈" in decide(raw).best.label
    raw["event"] = "AnotherEvent"
    assert decide(raw).best is None


@pytest.mark.parametrize(
    "alter",
    [
        lambda s: s.update(character="UNKNOWN_MOD_CHAR"),
        lambda s: s.update(act=4),
        lambda s: s.update(options=[]),
        lambda s: s["options"][0].update(enabled="true"),
        lambda s: s.update(scene="unknown"),
        lambda s: s["player"].pop("gold"),
        lambda s: s.update(deck=None),
        lambda s: s["player"].update(hp=88),
    ],
)
def test_invalid_data_cannot_trigger_recommendation(alter):
    raw = scene("neow")
    alter(raw)
    with pytest.raises(Unsupported):
        decide(raw)


@pytest.mark.parametrize("name,slot", [("upgrade", 9), ("remove", 0), ("transform", 0)])
def test_grid_uses_the_visible_selection(name, slot):
    raw = scene("neow")
    raw.update(
        scene=name,
        options=[
            dict(c, kind="target", enabled=True, label=c["name"]) for c in raw["deck"]
        ],
    )
    assert decide(raw).pick == slot
    raw["options"][slot]["enabled"] = False
    assert decide(raw).pick != slot


def test_reward_upgrade_and_new_combat_coverage():
    raw = scene("card_reward")
    base = raw["options"][1]
    raw["options"] = [base, dict(base, upgrades=1, label="顺劈斩+")]
    assert decide(raw).pick == 1
    raw["options"][0].update(id="Immolate", label="燔祭")
    assert "暂未纳入" not in decide(raw).options[0].reason


def test_golden_wing_example_and_act1_events():
    wing = scene("golden_wing")
    # Healthy HP prefers pray (remove Strike for 7 HP).
    assert decide(wing).pick == 0
    # Low HP prefers destroy (free gold).
    wing["player"]["hp"] = 30
    assert decide(wing).pick == 1

    # GoldenIdolEvent stage 0 & stage 1.
    ev = scene("event")
    ev["event"] = "GoldenIdolEvent"
    ev["player"]["hp"] = 70
    ev["options"] = [
        dict(kind="take_idol", label="拿走", enabled=True),
        dict(kind="leave", label="离开", enabled=True),
    ]
    assert decide(ev).pick == 0
    ev["options"] = [
        dict(kind="injury", label="逃跑", enabled=True),
        dict(kind="damage", label="砸烂", enabled=True),
        dict(kind="max_hp_loss", label="躲藏", enabled=True),
    ]
    assert decide(ev).pick == 2
    ev["relics"].append(dict(id="Omamori", counter=2))
    assert decide(ev).pick == 0

    # LivingWall, ShiningLight, ScrapOoze, Sssserpent, GoopPuddle, Cleric.
    ev["relics"] = [dict(id="Burning Blood", counter=-1)]
    ev["event"] = "LivingWall"
    ev["options"] = [
        dict(kind="forget", label="遗忘", enabled=True),
        dict(kind="change", label="改变", enabled=True),
        dict(kind="grow", label="成长", enabled=True),
    ]
    assert decide(ev).pick == 2  # Bash upgrade scores 90 >= 80

    ev["event"] = "ShiningLight"
    ev["options"] = [
        dict(kind="enter", label="走进", enabled=True),
        dict(kind="leave", label="离开", enabled=True),
    ]
    assert decide(ev).pick == 0
    ev["player"]["hp"] = 20
    assert decide(ev).pick == 1

    ev["event"] = "ScrapOoze"
    ev["player"]["hp"] = 70
    ev["options"] = [
        dict(kind="reach", label="伸手", enabled=True, damage=3, chance=25),
        dict(kind="leave", label="离开", enabled=True),
    ]
    assert decide(ev).pick == 0
    ev["options"][0]["damage"] = 60
    assert decide(ev).pick == 1

    ev["event"] = "Sssserpent"
    ev["options"] = [
        dict(kind="agree", label="同意", enabled=True),
        dict(kind="disagree", label="反对", enabled=True),
    ]
    assert decide(ev).pick == 1
    ev["relics"].append(dict(id="Omamori", counter=1))
    assert decide(ev).pick == 0

    ev["relics"] = [dict(id="Burning Blood", counter=-1)]
    ev["event"] = "GoopPuddle"
    ev["player"]["hp"] = 70
    ev["options"] = [
        dict(kind="gather", label="收集金币", enabled=True),
        dict(kind="leave", label="放手吧", enabled=True),
    ]
    assert decide(ev).pick == 0
    ev["player"]["hp"] = 14
    assert decide(ev).pick == 1

    ev["event"] = "Cleric"
    ev["player"].update(hp=35, gold=100)
    ev["options"] = [
        dict(kind="heal", label="治疗", enabled=True),
        dict(kind="purify", label="净化", enabled=True),
        dict(kind="leave", label="离开", enabled=True),
    ]
    assert decide(ev).pick == 0
    ev["player"]["hp"] = 75
    assert decide(ev).pick == 1


def test_expanded_shop_relics_and_potions():
    raw = scene("shop")
    raw["player"].update(hp=70, gold=250)
    raw["options"] = [
        dict(kind="relic", id="Paper Frog", label="纸蛙", price=150, enabled=True),
        dict(kind="potion", id="Strength Potion", label="力量药水", price=50, enabled=True),
        dict(kind="leave", label="离开", enabled=True),
    ]
    answer = decide(raw)
    assert not answer.partial and answer.pick == 0

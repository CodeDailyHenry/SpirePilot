import pytest

from spirepilot.combat import Action, apply, finish, search
from spirepilot.model import Unsupported, parse_state


@pytest.mark.parametrize(
    "cid,normal,upgraded",
    [
        ("Strike_R", 6, 9),
        ("Bash", 8, 10),
        ("Iron Wave", 5, 7),
        ("Twin Strike", 10, 14),
        ("Pummel", 8, 10),
        ("Anger", 6, 8),
        ("Wild Strike", 12, 17),
        ("Reckless Charge", 7, 10),
        ("Carnage", 20, 28),
        ("Bludgeon", 32, 42),
        ("Body Slam", 11, 11),
    ],
)
def test_attack_levels(sample, cid, normal, upgraded):
    sample["player"].update(powers={}, block=11)
    for level, expected in enumerate([normal, upgraded]):
        sample["hand"] = [dict(id=cid, cost=0, upgrades=level)]
        step = apply(parse_state(sample), Action(1, 1))
        assert step.damage == expected


def test_displayed_intent_is_final_and_multi_hit(sample):
    sample["player"]["powers"] = {"Vulnerable": 1}
    sample["enemies"][0].update(damage=4, hits=3, powers={"Strength": 5, "Weakened": 2})
    assert finish(parse_state(sample)).loss == 12


def test_frail_and_weak_rounding(sample):
    sample["player"]["powers"] = {"Frail": 1, "Dexterity": 1, "Weakened": 1}
    sample["enemies"][0]["powers"] = {"Vulnerable": 1}
    sample["hand"] = [dict(id="Iron Wave", cost=1, upgrades=1)]
    step = apply(parse_state(sample), Action(1, 1))
    assert (step.damage, step.state.block) == (7, 6)


def test_cleave_and_strength(targets):
    targets["hand"] = [
        dict(id="Inflame", cost=1, upgrades=1),
        dict(id="Cleave", cost=1, upgrades=1),
    ]
    result = search(parse_state(targets))
    assert result.best.outcome.won
    assert result.best.steps[-1].target_name == "全体敌人"


def test_no_attack_passive_and_unplayable_cards(sample):
    sample["enemies"][0].update(intent="BUFF", hits=0, damage=0)
    sample["hand"] = [
        dict(id=cid, cost=-2, upgrades=0) for cid in ("Wound", "AscendersBane", "Dazed")
    ]
    result = search(parse_state(sample))
    assert not result.best.steps
    assert result.best.outcome.loss == 0


def test_real_card_attribute_drift_pauses(sample):
    sample["hand"][2].update(base_damage=13)
    with pytest.raises(Unsupported, match="基础属性"):
        parse_state(sample)


def test_duplicate_ids_distinct_costs(sample):
    sample["hand"] = [dict(id="Strike_R", cost=i, upgrades=0) for i in (2, 0)]
    sample["player"]["energy"] = 1
    assert search(parse_state(sample)).best.steps[0].action.slot == 2


def test_early_stop(sample):
    result = search(parse_state(sample), cancelled=lambda: True)
    assert not result.complete and result.nodes == 0


def test_jaw_worm_turn_two_with_pummel(sample):
    sample.update(floor=2, ascension=7, turn=2)
    sample["player"].update(hp=81, max_hp=88, powers={})
    sample["enemies"][0].update(hp=42, intent="ATTACK_DEFEND", damage=7)
    sample["hand"] = [
        dict(id=cid, upgrades=0, cost=cost, base_damage=damage)
        for cid, cost, damage in [
            ("Strike_R", 1, 6),
            ("Pummel", 1, 2),
            ("Strike_R", 1, 6),
            ("Strike_R", 1, 6),
            ("Bash", 2, 8),
        ]
    ]
    plan = search(parse_state(sample)).best
    assert [step.action for step in plan.steps] == [Action(5, 1), Action(2, 1)]
    assert [step.damage for step in plan.steps] == [8, 12]
    assert plan.steps[1].events == ("3 × 4 = 12 伤害", "消耗")
    assert (plan.outcome.remaining, plan.outcome.loss) == (22, 7)


def test_pummel_per_hit_modifiers_and_curl_up(targets):
    targets["hand"] = [dict(id="Pummel", upgrades=1, cost=1)]
    targets["player"]["powers"] = {"Strength": 1, "Weakened": 1}
    targets["enemies"][0].update(hp=20, block=4, powers={"Vulnerable": 1, "Curl Up": 4})
    step = apply(parse_state(targets), Action(1, 1))
    enemy = step.state.enemies[0]
    assert step.damage == 15
    assert (enemy.hp, enemy.block, enemy.curl) == (9, 4, 0)
    assert not step.state.hand


def test_pummel_stops_at_kill_without_switching_targets(targets):
    targets["hand"] = [dict(id="Pummel", upgrades=0, cost=1)]
    step = apply(parse_state(targets), Action(1, 2))
    assert step.damage == 6
    assert [e.hp for e in step.state.enemies] == [12, 0]
    assert "2 × 3 = 6 伤害" in step.played.events


def test_thunderclap_and_bash_against_artifact(targets):
    targets["player"].update(powers={})
    targets["relics"] += [dict(id=rid, counter=0) for rid in ("NeowsBlessing", "Sozu")]
    for enemy in targets["enemies"]:
        enemy.update(id="Sentry", hp=40, powers={})
    targets["enemies"][0]["powers"] = {"Artifact": 1}
    targets["hand"] = [
        dict(id="Thunderclap", cost=1, upgrades=0),
        dict(id="Bash", cost=2, upgrades=0),
    ]
    targets["player"]["energy"] = 3
    first = apply(parse_state(targets), Action(1))
    assert first.damage == 8
    assert [(e.artifact, e.vulnerable) for e in first.state.enemies] == [(0, 0), (0, 1)]
    assert apply(first.state, Action(2, 1)).state.enemies[0].vulnerable == 2
    assert apply(first.state, Action(2, 2)).damage == 12


def test_whirlwind_spends_current_energy_per_target(targets):
    for enemy in targets["enemies"]:
        enemy.update(hp=60, powers={})
    targets["player"].update(energy=3, powers={"Strength": 1})
    targets["hand"] = [
        dict(id="Defend_R", cost=1, upgrades=0),
        dict(id="Whirlwind", cost=-1, upgrades=1),
    ]
    state = apply(parse_state(targets), Action(1)).state
    step = apply(state, Action(2))
    assert step.played.cost == 2 and step.state.energy == 0
    assert step.damage == 36 and [e.hp for e in step.state.enemies] == [42, 42]
    targets["hand"][1]["cost"] = 0
    with pytest.raises(Unsupported):
        parse_state(targets)

import json
from pathlib import Path

import pytest

from spirepilot.combat import Action, apply, finish, legal, search
from spirepilot.ironclad import RULES
from spirepilot.model import CARDS, Unsupported, parse_state
from spirepilot.presentation import summary, outcome


def hand(raw, *ids, level=0, powers=None, energy=3):
    raw["player"].update(powers=powers or {}, energy=energy)
    raw["hand"] = [
        dict(id=cid, cost=-1 if cid == "Whirlwind" else 1, upgrades=level)
        for cid in ids
    ]
    return parse_state(raw)


def test_uppercut_screenshot():
    raw = json.loads(
        (Path(__file__).parents[1] / "examples/uppercut_v64.json").read_text(
            encoding="utf8"
        )
    )
    result = search(parse_state(raw))
    assert result.complete
    assert [s.action.slot for s in result.best.steps] == [5, 2]
    assert [s.damage for s in result.best.steps] == [13, 9]
    assert (result.best.outcome.loss, result.best.outcome.remaining) == (0, 29)


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("cid", sorted(RULES))
def test_every_red_card_has_a_combat_transition(sample, cid, level):
    sample.update(strike_count=2, draw_count=8, discard_count=2, exhume_count=1)
    state = hand(sample, cid, "Strike_R", level=level)
    action = next(a for a in legal(state) if a.slot == 1)
    step = apply(state, action)
    assert step.played.name.startswith(RULES[cid].name)
    assert step.played.events, cid
    assert step.state != state and 0 <= step.state.energy <= 99
    assert state.hand[0].id == cid
    assert search(state).best is not None


def test_uppercut_artifact_weak_then_vulnerable(sample):
    sample["enemies"][0].update(damage=7, hits=3, powers={"Artifact": 1})
    state = hand(sample, "Uppercut", level=1)
    e = apply(state, Action(1, 1)).state.enemies[0]
    assert (e.artifact, e.weak, e.vulnerable, e.incoming) == (0, 0, 2, 21)
    sample["enemies"][0]["powers"] = {}
    e = apply(parse_state(sample), Action(1, 1)).state.enemies[0]
    assert (e.weak, e.vulnerable, e.incoming) == (2, 2, 15)


def test_unknown_combat_still_stops(sample):
    assert set(RULES) == {
        k
        for k, v in CARDS.items()
        if not v.get("status")
        and not v.get("curse")
        and v.get("color", "red") == "red"
    }
    with pytest.raises(Unsupported, match="手牌"):
        hand(sample, "ModdedCard")


def test_hidden_draw_is_not_a_predicted_card(sample):
    state = hand(sample, "Shrug It Off", "Strike_R")
    step = apply(state, Action(1))
    assert step.state.block == 8 and step.state.pending
    assert not list(legal(step.state))
    result = search(state)
    assert "重算" in summary(result)
    assert "穷举" not in summary(result)
    assert "重算" in outcome(result.best)


def test_two_and_three_stage_debuffs(sample):
    sample["enemies"][0].update(damage=9, hits=2)
    state = hand(sample, "Shockwave", "Disarm", "Clothesline")
    a = apply(state, Action(1)).state
    assert (a.enemies[0].incoming, a.enemies[0].vulnerable) == (12, 3)
    b = apply(a, Action(2, 1)).state
    assert b.enemies[0].incoming == 10
    c = apply(b, Action(3, 1))
    assert c.damage == 18 and c.state.enemies[0].incoming == 10


def test_intent_rounding_uses_optional_base_never_double_applies(sample):
    sample["enemies"][0].update(damage=6, hits=2, powers={"Weakened": 1})
    state = hand(sample, "Disarm")
    assert apply(state, Action(1, 1)).state.pending
    sample["enemies"][0]["attack_base"] = 9
    step = apply(parse_state(sample), Action(1, 1))
    assert not step.state.pending and step.state.enemies[0].incoming == 10
    sample["enemies"][0]["attack_base"] = 7
    with pytest.raises(Unsupported):
        parse_state(sample)


def test_spot_clash_and_no_draw(sample):
    state = hand(sample, "Clash", "Spot Weakness", "Dropkick", powers={"No Draw": -1})
    assert Action(1, 1) not in legal(state)
    a = apply(state, Action(2, 1)).state
    assert a.strength == 3 and apply(a, Action(1, 1)).damage == 17
    sample["enemies"][0].update(
        damage=0, hits=0, intent="BUFF", powers={"Vulnerable": 1}
    )
    b = apply(parse_state(sample), Action(2, 1)).state
    assert b.strength == 0
    c = apply(b, Action(3, 1)).state
    assert c.energy == 2 and not c.pending


def test_one_target_and_random_boomerang(sample, targets):
    state = hand(sample, "Sword Boomerang", powers={"Strength": 2}, level=1)
    assert apply(state, Action(1)).damage == 20
    raw = hand(targets, "Sword Boomerang")
    step = apply(raw, Action(1))
    assert step.state.pending and step.state.enemies == raw.enemies
    assert not search(raw).complete


def test_double_tap_debuff_and_block(sample):
    state = hand(sample, "Double Tap", "Uppercut", "Iron Wave", level=1)
    a = apply(state, Action(1)).state
    b = apply(a, Action(2, 1))
    assert b.damage == 32 and b.state.enemies[0].vulnerable == 4
    c = apply(b.state, Action(3, 1))
    assert (c.state.block, c.damage) == (14, 20)


def test_armor_costs_and_hand_choices(sample):
    state = hand(sample, "Armaments", "Body Slam", "Defend_R", energy=1)
    assert {a.choice for a in legal(state) if a.slot == 1} == {2, 3}
    a = apply(state, Action(1, choice=2))
    assert a.state.block == 5
    b = apply(a.state, Action(2, 1))
    assert b.played.cost == 0 and b.damage == 5
    assert state.hand[1].cost == 1
    state = hand(sample, "Armaments", "Body Slam", "Entrench", energy=2)
    sample["hand"][0]["upgrades"] = 1
    sample["hand"][2]["cost"] = 2
    a = apply(parse_state(sample), Action(1)).state
    assert [c.cost for c in a.hand] == [0, 1]
    assert apply(a, Action(3)).state.block == 10


def test_exhaust_control_and_sentinel(sample):
    state = hand(
        sample, "True Grit", "Sentinel", "Wound", powers={"Feel No Pain": 3}, level=1
    )
    a = apply(state, Action(1, choice=2)).state
    assert (a.energy, a.block) == (5, 12)
    state = hand(sample, "True Grit", "Sentinel", "Wound")
    assert apply(state, Action(1)).state.pending
    state = hand(
        sample,
        "Second Wind",
        "Wound",
        "Defend_R",
        "Strike_R",
        powers={"Feel No Pain": 3},
    )
    step = apply(state, Action(1))
    assert step.state.block == 16 and [c.id for c in step.state.hand] == ["Strike_R"]


def test_corruption_and_dark_embrace(sample):
    state = hand(
        sample,
        "Corruption",
        "Sentinel",
        "Defend_R",
        energy=1,
        powers={"Feel No Pain": 4},
    )
    a = apply(state, Action(1)).state
    b = apply(a, Action(2))
    assert (b.played.cost, b.state.energy, b.state.block) == (0, 2, 9)
    sample["player"]["powers"].update({"Corruption": -1, "Dark Embrace": 1})
    sample["hand"][1]["cost"] = -9
    b = apply(parse_state(sample), Action(2))
    assert b.state.pending and b.state.energy == 3


def test_self_loss_strength_and_healing(sample):
    state = hand(
        sample, "Bloodletting", "Blood for Blood", "Reaper", powers={"Rupture": 2}
    )
    a = apply(state, Action(1)).state
    assert (a.energy, a.strength, a.hp) == (4, 2, 42)
    b = apply(a, Action(2, 1))
    assert (b.played.cost, b.damage) == (0, 20)
    c = apply(b.state, Action(3))
    assert c.state.hp == 48 and finish(c.state).loss == 25
    sample["player"]["hp"] = 2
    state = hand(sample, "Hemokinesis")
    assert not search(state).best.steps
    assert apply(state, Action(1, 1)).state.hp == 0


def test_reaper_and_feed_no_overheal_or_overkill(targets):
    state = hand(targets, "Reaper", powers={"Strength": 5})
    a = apply(state, Action(1)).state
    assert a.hp == 22
    targets["player"]["hp"] = 78
    assert apply(parse_state(targets), Action(1)).state.hp == 80
    state = hand(targets, "Feed")
    step = apply(state, Action(1, 2))
    assert step.state.hp == 81 and step.state.max_hp == 83


def test_rampage_searing_perfected(sample):
    state = hand(sample, "Rampage", "Searing Blow", "Perfected Strike")
    assert apply(state, Action(3, 1)).state.pending
    sample.update(strike_count=7)
    sample["hand"][0].update(base_damage=18)
    sample["hand"][1].update(upgrades=3, base_damage=27)
    state = parse_state(sample)
    assert [apply(state, Action(i, 1)).damage for i in range(1, 4)] == [18, 27, 20]
    sample["hand"][1]["base_damage"] = 12
    with pytest.raises(Unsupported):
        parse_state(sample)


def test_flame_barrier_reflects_before_further_hits(sample):
    sample["enemies"][0].update(hp=8, hits=3, damage=7)
    state = hand(sample, "Flame Barrier")
    end = finish(apply(state, Action(1)).state)
    assert end.incoming == 14 and end.loss == 2 and end.won and end.ended
    assert "结束回合" in outcome(search(state).best)


def test_combust_and_metallicize_are_end_only(sample):
    sample["enemies"][0].update(hp=5)
    state = hand(sample, "Combust", "Metallicize")
    a = apply(state, Action(1))
    assert a.state.hp == state.hp and a.state.enemies == state.enemies
    assert finish(a.state).loss == 1 and finish(a.state).won
    sample["enemies"][0]["hp"] = 50
    state = hand(sample, "Burn", powers={"Combust": 12, "Metallicize": 3})
    assert finish(state).loss == 29 and finish(state).remaining == 38
    sample["player"]["powers"]["Combust"] = 35
    with pytest.raises(Unsupported):
        parse_state(sample)
    sample["player"]["combust_cost"] = 5
    assert finish(parse_state(sample)).loss == 32


def test_burn_group_and_card_counts(sample):
    sample.update(strike_count=3, exhume_count=0)
    state = hand(
        sample,
        "Fiend Fire",
        "Strike_R",
        "True Grit",
        "Wound",
        powers={"Feel No Pain": 3},
    )
    step = apply(state, Action(1, 1))
    assert (step.damage, step.state.block, step.state.strike_count) == (21, 12, 2)
    assert step.state.exhume_count == 4
    state = hand(sample, "Sever Soul", "Pummel", "Defend_R", "Defend_R")
    after = apply(state, Action(1, 1)).state
    assert len(after.hand) == 1 and after.hand[0].id == "Pummel"


def test_rage_juggernaut_and_berserk(sample):
    state = hand(sample, "Berserk", "Strike_R", powers={"Rage": 3, "Juggernaut": 5})
    step = apply(state, Action(1))
    assert step.state.enemies[0].incoming == 42
    step = apply(step.state, Action(2, 1))
    assert step.state.block == 3 and step.state.enemies[0].hp == 69


def test_draw_and_card_generation_boundaries(sample):
    for cid in (
        "Havoc",
        "Warcry",
        "Infernal Blade",
        "Battle Trance",
        "Exhume",
        "Offering",
        "Burning Pact",
    ):
        state = hand(sample, cid, "Strike_R")
        after = apply(state, Action(1)).state
        assert after.pending and not list(legal(after)), cid
    sample.update(draw_count=0, discard_count=0, exhume_count=0)
    for cid in ("Havoc", "Battle Trance", "Exhume"):
        assert not apply(hand(sample, cid), Action(1)).state.pending


def test_valid_status_flags_and_end_exhaust(sample):
    state = hand(
        sample,
        "Dazed",
        "Ghostly Armor",
        powers={"Barricade": -1, "No Draw": -1, "Feel No Pain": 3},
    )
    assert finish(state).block == 6 and state.block == 0
    with pytest.raises(Unsupported):
        hand(sample, "True Grit", powers={"Unrecognized": 1})
    with pytest.raises(Unsupported):
        hand(sample, "True Grit", powers={"Feel No Pain": 0})


def test_combust_is_not_a_way_to_avoid_lethal_damage(sample):
    sample["player"]["hp"] = 1
    result = search(hand(sample, "Combust"))
    assert result.baseline.lethal and not result.best.steps


def test_copy_restrictions_overflow_and_queued_draw(sample):
    sample.update(discard_count=0, strike_count=1)
    state = hand(
        sample,
        "Dual Wield",
        "Defend_R",
        "Strike_R",
        "Barricade",
        *["Wound"] * 6,
        level=1,
    )
    assert {a.choice for a in legal(state) if a.slot == 1} == {3, 4}
    a = apply(state, Action(1, choice=3)).state
    # Both the overflow copy and Dual Wield itself enter the discard pile.
    assert len(a.hand) == 10 and a.discard_count == 2 and a.strike_count == 3
    assert not a.pending
    state = hand(sample, "Dual Wield", "Defend_R")
    assert not apply(state, Action(1)).state.pending
    state = hand(sample, "Headbutt", "Strike_R")
    assert not apply(state, Action(1, 1)).state.pending
    assert apply(apply(state, Action(2, 1)).state, Action(1, 1)).state.pending


def test_dual_wield_can_finish_with_a_copy(sample):
    sample["enemies"][0]["hp"] = 12
    result = search(hand(sample, "Dual Wield", "Strike_R"))
    assert result.best.outcome.won
    assert [s.name for s in result.best.steps] == ["双持", "打击", "打击"]
    assert result.best.steps[2].action.slot > 10


def test_upgrades_only_and_last_life_cost(sample):
    sample["player"]["hp"] = 3
    hand(sample, "Armaments", "Wound", "Bloodletting", "Strike_R")
    sample["hand"][-1]["upgrades"] = 1
    state = parse_state(sample)
    assert apply(state, Action(1)).state.hand[1].level == 1
    assert not apply(state, Action(3)).state.hp


def test_iron_wave_juggernaut_uses_remaining_target(targets):
    targets["enemies"][0]["hp"] = 4
    state = hand(targets, "Iron Wave", powers={"Juggernaut": 5})
    step = apply(state, Action(1, 1))
    assert step.damage == 5 and not step.state.pending
    assert step.state.enemies[1].hp == state.enemies[1].hp - 5


def test_multiple_enemy_juggernaut_is_not_deterministic(targets):
    state = hand(targets, "Defend_R", powers={"Juggernaut": 7})
    a = apply(state, Action(1)).state
    assert a.enemies == state.enemies and a.block == 5 and a.pending
    assert not search(state).complete


def test_double_tap_does_not_guess_next_target_or_hand(targets):
    state = hand(targets, "Bash", powers={"Double Tap": 1})
    assert apply(state, Action(1, 2)).state.pending
    state = hand(targets, "Pommel Strike", powers={"Double Tap": 1})
    assert apply(state, Action(1, 1)).state.pending


def test_sentry_pommel_strike_plays_first_without_faking_continuation(sample):
    sample.update(floor=6, turn=11, ascension=7, draw_count=5, discard_count=3)
    sample["player"].update(hp=70, max_hp=88, energy=3, block=0, powers={})
    sample["enemies"] = [
        dict(
            id="Sentry",
            name="哨卫",
            hp=29,
            block=0,
            intent="DEBUFF",
            damage=0,
            hits=0,
            powers={"Artifact": 1},
        )
    ]
    sample["hand"] = [
        dict(id="Dazed", cost=-2, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Pommel Strike", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    result = search(parse_state(sample))
    assert not result.complete
    assert [s.action for s in result.best.steps] == [Action(4, 1)]
    assert result.best.outcome.remaining == 20
    assert "重算" in outcome(result.best)
    assert "穷举" not in summary(result)


def test_clash_flex_and_deterministic_kill_beat_premature_draw(sample):
    sample["player"].update(hp=70, max_hp=80, energy=3, powers={})
    sample["enemies"][0].update(hp=50, intent="BUFF", damage=0, hits=0)
    sample["hand"] = [
        dict(id="Clash", cost=0, upgrades=0),
        dict(id="Pommel Strike", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert [s.action.slot for s in best.steps] == [1, 2]

    sample["hand"] = [
        dict(id="Flex", cost=0, upgrades=0),
        dict(id="Pommel Strike", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert [s.action.slot for s in best.steps] == [1, 2]

    sample["enemies"][0]["hp"] = 15
    sample["hand"] = [
        dict(id="Pommel Strike", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert best.outcome.won and not best.outcome.pending
    assert [s.action.slot for s in best.steps] == [2, 1]


def test_info_cards_play_early_and_draw_lifeline_beats_certain_death(sample):
    sample.update(draw_count=6, discard_count=2, exhume_count=1)
    sample["player"].update(hp=70, max_hp=80, energy=3, powers={})
    sample["enemies"][0].update(hp=50, intent="BUFF", damage=0, hits=0)
    for cid, fee in (
        ("Infernal Blade", 1),
        ("Havoc", 0),
        ("Battle Trance", 0),
        ("Exhume", 0),
    ):
        sample["hand"] = [
            dict(id="Strike_R", cost=1, upgrades=0),
            dict(id=cid, cost=fee, upgrades=1 if fee == 0 else 0),
            dict(id="Strike_R", cost=1, upgrades=0),
        ]
        best = search(parse_state(sample)).best
        assert best.steps[0].action.slot == 2, cid

    # Headbutt before Pommel Strike when discard is non-empty.
    sample["player"]["energy"] = 2
    sample["hand"] = [
        dict(id="Pommel Strike", cost=1, upgrades=0),
        dict(id="Headbutt", cost=1, upgrades=0),
    ]
    assert search(parse_state(sample)).best.steps[0].action.slot == 2

    # Guaranteed survival via continuation Defend still plays Shrug It Off first.
    sample["player"].update(hp=10, max_hp=80, energy=2)
    sample["enemies"][0].update(hp=50, intent="ATTACK", damage=20, hits=1)
    sample["hand"] = [
        dict(id="Defend_R", cost=1, upgrades=0),
        dict(id="Shrug It Off", cost=1, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert [s.action.slot for s in best.steps] == [2]

    # When all deterministic lines are lethal, drawing for a lifeline beats passing.
    sample["enemies"][0].update(damage=30)
    sample["hand"] = [dict(id="Shrug It Off", cost=1, upgrades=0)]
    best = search(parse_state(sample)).best
    assert [s.action.slot for s in best.steps] == [1]


def test_hemokinesis_and_burning_blood_hp_thresholds(sample):
    sample["enemies"][0].update(hp=50, intent="BUFF", damage=0, hits=0)
    sample["player"].update(energy=1, powers={})
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Hemokinesis", cost=1, upgrades=0),
    ]
    # Full HP with Burning Blood -> Hemokinesis wins.
    sample["player"].update(hp=88, max_hp=88)
    assert search(parse_state(sample)).best.steps[0].action.slot == 2
    # Healthy HP with Burning Blood -> Hemokinesis still wins.
    sample["player"].update(hp=60, max_hp=88)
    assert search(parse_state(sample)).best.steps[0].action.slot == 2
    # Critical HP (12/88) -> switches to survival mode, prefers Strike.
    sample["player"].update(hp=12, max_hp=88)
    assert search(parse_state(sample)).best.steps[0].action.slot == 1

    # Full HP with Burning Blood, enemy attacks for 5: Defend still beats Strike.
    sample["player"].update(hp=88, max_hp=88)
    sample["enemies"][0].update(intent="ATTACK", damage=5, hits=1)
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Defend_R", cost=1, upgrades=0),
    ]
    assert search(parse_state(sample)).best.steps[0].action.slot == 2


def test_long_term_setup_armaments_powers_and_retained_block(sample):
    sample["enemies"][0].update(hp=60, intent="BUFF", damage=0, hits=0)
    sample["player"].update(hp=70, max_hp=80, energy=1, powers={})

    # Armaments upgrades Bash over Strike when 1 energy remains.
    sample["hand"] = [
        dict(id="Armaments", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Bash", cost=2, upgrades=0),
    ]
    sample["hand"][1]["cost"] = 2
    best = search(parse_state(sample)).best
    assert best.steps[0].action == Action(1, choice=3)

    # Armaments upgrades cheaper Body Slam and plays it for 0 cost.
    sample["hand"] = [
        dict(id="Armaments", cost=1, upgrades=0),
        dict(id="Body Slam", cost=1, upgrades=0),
        dict(id="Bash", cost=2, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert [s.action for s in best.steps] == [Action(1, choice=2), Action(2, 1)]

    # Armaments does not waste energy when no hand card can be upgraded.
    sample["hand"] = [
        dict(id="Armaments", cost=1, upgrades=0),
        dict(id="Bash", cost=2, upgrades=1),
    ]
    assert not search(parse_state(sample)).best.steps

    # Disarm, Metallicize, Combust, Berserk, Brutality, Dual Wield do not pass.
    for cards, energy in (
        ([dict(id="Disarm", cost=1, upgrades=0)], 1),
        ([dict(id="Metallicize", cost=1, upgrades=0)], 1),
        ([dict(id="Combust", cost=1, upgrades=0)], 1),
        ([dict(id="Berserk", cost=0, upgrades=0)], 0),
        ([dict(id="Brutality", cost=0, upgrades=0)], 0),
        (
            [
                dict(id="Dual Wield", cost=1, upgrades=0),
                dict(id="Demon Form", cost=3, upgrades=0),
            ],
            1,
        ),
    ):
        sample["player"]["energy"] = energy
        sample["hand"] = cards
        assert search(parse_state(sample)).best.steps, cards[0]["id"]

    # Spot Weakness plays against attacking enemy even without attacks in hand.
    sample["player"].update(energy=1, powers={})
    sample["enemies"][0].update(intent="ATTACK", damage=6, hits=1)
    sample["hand"] = [dict(id="Spot Weakness", cost=1, upgrades=0)]
    assert search(parse_state(sample)).best.steps

    # Limit Break plays with existing Strength, and Flex+Limit Break gains permanent Strength.
    sample["enemies"][0].update(intent="BUFF", damage=0, hits=0)
    sample["player"].update(energy=1, powers={"Strength": 3})
    sample["hand"] = [dict(id="Limit Break", cost=1, upgrades=0)]
    assert search(parse_state(sample)).best.steps
    sample["player"].update(energy=1, powers={})
    sample["hand"] = [
        dict(id="Flex", cost=0, upgrades=0),
        dict(id="Limit Break", cost=1, upgrades=0),
    ]
    assert [s.action.slot for s in search(parse_state(sample)).best.steps] == [1, 2]

    # Barricade and Calipers value retained spare block.
    sample["player"].update(energy=1, powers={"Barricade": -1})
    sample["hand"] = [dict(id="Defend_R", cost=1, upgrades=0)]
    assert search(parse_state(sample)).best.steps

    sample["player"].update(energy=2, powers={})
    sample["relics"] = [dict(id="Calipers", counter=-1)]
    sample["hand"] = [dict(id="Impervious", cost=2, upgrades=0)]
    assert search(parse_state(sample)).best.steps


def test_feed_kill_and_exhaust_targeting_priority(sample):
    sample["player"].update(hp=70, max_hp=80, energy=2, powers={})
    sample["enemies"][0].update(hp=6, intent="BUFF", damage=0, hits=0)
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Feed", cost=1, upgrades=0),
    ]
    best = search(parse_state(sample)).best
    assert best.outcome.won and best.outcome.max_hp_gain == 3
    assert [s.action.slot for s in best.steps] == [2]

    # True Grit+ prefers exhausting Wound over Strike and Strike over Inflame.
    sample["enemies"][0].update(hp=50, intent="ATTACK", damage=9, hits=1)
    sample["player"]["energy"] = 1
    sample["hand"] = [
        dict(id="True Grit", cost=1, upgrades=1),
        dict(id="Inflame", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Wound", cost=-2, upgrades=0),
    ]
    assert search(parse_state(sample)).best.steps[0].action == Action(1, choice=4)

    sample["hand"] = [
        dict(id="True Grit", cost=1, upgrades=1),
        dict(id="Inflame", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    assert search(parse_state(sample)).best.steps[0].action == Action(1, choice=3)

    # Burning Pact prefers exhausting Wound over core card.
    sample.update(draw_count=5, discard_count=1)
    sample["enemies"][0].update(intent="BUFF", damage=0, hits=0)
    sample["player"]["energy"] = 2
    sample["hand"] = [
        dict(id="Burning Pact", cost=1, upgrades=0),
        dict(id="Inflame", cost=1, upgrades=0),
        dict(id="Wound", cost=-2, upgrades=0),
    ]
    assert search(parse_state(sample)).best.steps[0].action == Action(1, choice=3)


def test_fungi_beast_example_and_spore_cloud_vulnerable(sample):
    raw = json.loads(
        (Path(__file__).parents[1] / "examples/fungi_beast.json").read_text(
            encoding="utf8"
        )
    )
    result = search(parse_state(raw))
    assert result.best.steps

    # Killing one FungiBeast applies Vulnerable and bumps the other's attack 6 -> 9.
    raw["enemies"][0].pop("attack_base", None)
    raw["enemies"][0].update(hp=6, intent="BUFF", damage=0, hits=0)
    raw["enemies"][1].update(hp=26, intent="ATTACK", damage=6, hits=1, attack_base=6)
    raw["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    step = apply(parse_state(raw), Action(1, 1))
    assert step.state.vulnerable and step.state.enemies[1].incoming == 9

    # Player Artifact blocks Spore Cloud Vulnerable.
    raw["player"]["powers"] = {"Artifact": 1}
    step = apply(parse_state(raw), Action(1, 1))
    assert not step.state.vulnerable and step.state.enemies[1].incoming == 6


def test_slime_split_and_slimed_status(sample):
    sample["player"].update(hp=70, max_hp=80, energy=2, powers={})
    sample["enemies"] = [
        dict(
            id="AcidSlime_L",
            name="大型酸液史莱姆",
            hp=40,
            max_hp=68,
            block=0,
            intent="ATTACK",
            damage=16,
            hits=1,
            attack_base=16,
            powers={"Split": -1},
        )
    ]
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1, 1))
    assert step.state.enemies[0].hp == 34
    assert step.state.enemies[0].incoming == 0
    assert any("分裂" in ev for ev in step.played.events)

    # Already-splitting SlimeBoss with UNKNOWN intent is valid.
    sample["enemies"][0].pop("attack_base", None)
    sample["enemies"][0].update(
        id="SlimeBoss", name="史莱姆老大", hp=60, max_hp=140, intent="UNKNOWN", damage=0, hits=0
    )
    assert parse_state(sample).enemies[0].split

    # Slimed is playable (1 cost), exhausts, triggers Feel No Pain, ignored by Corruption/Nob.
    sample["enemies"] = [
        dict(
            id="GremlinNob",
            name="地精大块头",
            hp=80,
            max_hp=80,
            block=0,
            intent="ATTACK",
            damage=14,
            hits=1,
            attack_base=14,
            powers={"Anger": 2},
        )
    ]
    sample["player"].update(
        energy=1, powers={"Feel No Pain": 3, "Corruption": -1}
    )
    sample["hand"] = [dict(id="Slimed", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1))
    assert (step.played.cost, step.state.block, step.state.enemies[0].incoming) == (
        1,
        3,
        14,
    )


def test_gremlins_nob_lagavulin_guardian_hexaghost_and_burning_elite(sample):
    sample["player"].update(hp=70, max_hp=80, energy=3, powers={})
    # GremlinNob Anger triggers on Skill cards.
    sample["enemies"] = [
        dict(
            id="GremlinNob",
            name="地精大块头",
            hp=80,
            max_hp=80,
            block=0,
            intent="ATTACK",
            damage=14,
            hits=1,
            attack_base=14,
            powers={"Anger": 3},
        )
    ]
    sample["hand"] = [dict(id="Defend_R", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1))
    assert step.state.enemies[0].incoming == 17

    # GremlinWarrior Angry triggers on unblocked attack damage.
    sample["enemies"] = [
        dict(
            id="GremlinWarrior",
            name="狂怒地精",
            hp=20,
            max_hp=20,
            block=0,
            intent="ATTACK",
            damage=4,
            hits=1,
            attack_base=4,
            powers={"Angry": 2},
        ),
        dict(
            id="GremlinWizard",
            name="法师地精",
            hp=22,
            max_hp=22,
            block=0,
            intent="UNKNOWN",
            damage=0,
            hits=0,
            powers={},
        ),
    ]
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1, 1))
    assert step.state.enemies[0].incoming == 6

    # Lagavulin SLEEP + Metallicize wakes into STUN on HP damage.
    sample["enemies"] = [
        dict(
            id="Lagavulin",
            name="乐加维林",
            hp=112,
            max_hp=112,
            block=8,
            intent="SLEEP",
            damage=0,
            hits=0,
            powers={"Metallicize": 8},
        )
    ]
    sample["hand"] = [dict(id="Bash", cost=2, upgrades=0), dict(id="Strike_R", cost=1, upgrades=0)]
    s1 = apply(parse_state(sample), Action(1, 1)).state
    assert s1.enemies[0].intent == "SLEEP" and s1.enemies[0].block == 0
    s2 = apply(s1, Action(2, 1)).state
    assert s2.enemies[0].intent == "STUN" and s2.enemies[0].metallicize == 0

    # TheGuardian Mode Shift cancels attack and grants 20 block; Sharp Hide damages on Attack.
    sample["enemies"] = [
        dict(
            id="TheGuardian",
            name="守护者",
            hp=200,
            max_hp=240,
            block=0,
            intent="ATTACK",
            damage=32,
            hits=1,
            attack_base=32,
            powers={"Mode Shift": 12},
        )
    ]
    sample["hand"] = [dict(id="Bludgeon", cost=3, upgrades=0)]
    step = apply(parse_state(sample), Action(1, 1))
    assert (step.state.enemies[0].incoming, step.state.enemies[0].block) == (0, 20)

    sample["enemies"][0].pop("attack_base", None)
    sample["enemies"][0].update(
        intent="DEFEND_BUFF", damage=0, hits=0, powers={"Sharp Hide": 3}
    )
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Defend_R", cost=1, upgrades=0),
    ]
    # Block first absorbs Sharp Hide 3 damage cleanly.
    best = search(parse_state(sample)).best
    assert best.outcome.loss == 0
    assert [s.action.slot for s in best.steps] == [2, 1]

    # Hexaghost 6-hit attack & Burning Elite Regenerate.
    sample["enemies"] = [
        dict(
            id="Hexaghost",
            name="六火亡魂",
            hp=250,
            max_hp=250,
            block=0,
            intent="ATTACK",
            damage=6,
            hits=6,
            attack_base=6,
            powers={},
        )
    ]
    sample["hand"] = []
    assert finish(parse_state(sample)).incoming == 36

    sample["enemies"] = [
        dict(
            id="JawWorm",
            name="大颚虫",
            hp=30,
            max_hp=44,
            block=0,
            intent="BUFF",
            damage=0,
            hits=0,
            powers={"Regenerate": 5, "Metallicize": 4},
        )
    ]
    assert finish(parse_state(sample)).remaining == 35


def test_curses_normality_pain_regret_decay_and_clumsy(sample):
    sample["player"].update(hp=70, max_hp=80, energy=4, powers={})
    sample["enemies"][0].update(hp=60, intent="BUFF", damage=0, hits=0)

    # Normality pauses without cards_played; enforces 3-card limit when present.
    sample["hand"] = [
        dict(id="Normality", cost=-2, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    with pytest.raises(Unsupported, match="凡庸"):
        parse_state(sample)
    sample["cards_played"] = 3
    assert not list(legal(parse_state(sample)))
    sample["cards_played"] = 2
    s1 = apply(parse_state(sample), Action(2, 1)).state
    assert not list(legal(s1))

    # Pain deals 1 HP loss per card played and triggers Rupture.
    sample["cards_played"] = 0
    sample["player"]["powers"] = {"Rupture": 1}
    sample["hand"] = [
        dict(id="Pain", cost=-2, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    step = apply(parse_state(sample), Action(2, 1))
    assert (step.state.hp, step.state.strength) == (69, 1)

    # Regret loses HP equal to remaining hand size; Decay deals 2 blockable dmg; Clumsy exhausts.
    sample["player"]["powers"] = {"Feel No Pain": 3}
    sample["hand"] = [
        dict(id="Regret", cost=-2, upgrades=0),
        dict(id="Decay", cost=-2, upgrades=0),
        dict(id="Clumsy", cost=-2, upgrades=0),
        dict(id="Doubt", cost=-2, upgrades=0),
        dict(id="Shame", cost=-2, upgrades=0),
        dict(id="Injury", cost=-2, upgrades=0),
        dict(id="Parasite", cost=-2, upgrades=0),
        dict(id="Writhe", cost=-2, upgrades=0),
    ]
    end = finish(parse_state(sample))
    # Feel No Pain +3 block absorbs Decay 2; Regret causes 8 direct HP loss.
    assert (end.block, end.incoming, end.loss) == (3, 2, 8)


def test_act1_combat_relics_formulas_and_counters(sample):
    sample["player"].update(hp=70, max_hp=80, energy=3, powers={})
    sample["enemies"][0].update(
        hp=80, max_hp=80, block=0, intent="ATTACK", damage=10, hits=1, attack_base=10, powers={}
    )

    # Paper Frog (1.75x vuln) + Champion Belt (applies Weak alongside Vuln).
    sample["relics"] = [
        dict(id="Paper Frog", counter=-1),
        dict(id="Champion Belt", counter=-1),
    ]
    sample["hand"] = [
        dict(id="Bash", cost=2, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    s1 = apply(parse_state(sample), Action(1, 1)).state
    assert s1.enemies[0].vulnerable == 2 and s1.enemies[0].weak == 1
    assert s1.enemies[0].incoming == 7
    s2 = apply(s1, Action(2, 1))
    assert s2.damage == 10  # 6 * 7 // 4 = 10

    # Red Skull triggers +3 Strength when HP crosses <= 50%, not double-applied if already <= 50%.
    sample["relics"] = [dict(id="Red Skull", counter=-1)]
    sample["player"].update(hp=41, max_hp=80, powers={})
    sample["hand"] = [dict(id="Hemokinesis", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1, 1))
    assert step.state.hp == 39 and step.state.strength == 3 and step.state.red_skull_active
    sample["player"].update(hp=40, max_hp=80, powers={"Strength": 3})
    step = apply(parse_state(sample), Action(1, 1))
    assert step.state.strength == 3

    # Charon's Ashes deals 3 non-attack AoE damage on exhaust without triggering Curl Up.
    sample["relics"] = [dict(id="Charon's Ashes", counter=-1)]
    sample["player"].update(hp=70, max_hp=80, powers={})
    sample["enemies"][0].update(hp=20, powers={"Curl Up": 5})
    sample["hand"] = [dict(id="Slimed", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1))
    assert (step.state.enemies[0].hp, step.state.enemies[0].curl) == (17, 5)

    # Orichalcum (+6 block before Metallicize when 0 block) & Bronze Scales (Thorns).
    sample["relics"] = [
        dict(id="Orichalcum", counter=-1),
        dict(id="Bronze Scales", counter=-1),
    ]
    sample["player"]["powers"] = {"Metallicize": 3, "Thorns": 3}
    sample["enemies"][0].update(hp=5, hits=2, damage=6, attack_base=6, powers={})
    sample["hand"] = []
    end = finish(parse_state(sample))
    assert end.block == 9 and end.loss == 3 and end.won

    # Shuriken, Kunai, Ornamental Fan, Nunchaku, Pen Nib, InkBottle, Dead Branch.
    sample["relics"] = [
        dict(id="Shuriken", counter=2),
        dict(id="Kunai", counter=2),
        dict(id="Ornamental Fan", counter=2),
        dict(id="Nunchaku", counter=9),
        dict(id="Pen Nib", counter=8),
    ]
    sample["player"].update(hp=70, max_hp=80, energy=2, powers={})
    sample["enemies"][0].pop("attack_base", None)
    sample["enemies"][0].update(hp=80, intent="BUFF", damage=0, hits=0, powers={})
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Bludgeon", cost=2, upgrades=0),
    ]
    s1 = apply(parse_state(sample), Action(1, 1))
    assert (s1.damage, s1.state.strength, s1.state.dexterity, s1.state.block, s1.state.energy) == (
        6,
        1,
        1,
        4,
        2,
    )
    assert dict(s1.state.buffs).get("Pen Nib") == 1
    s2 = apply(s1.state, Action(2, 1))
    assert s2.damage == 66  # (32 + 1 str) * 2 Pen Nib
    assert "Pen Nib" not in dict(s2.state.buffs)

    # InkBottle (counter 9 -> draw 1 info pending) and Dead Branch (exhaust -> info pending).
    sample["relics"] = [dict(id="InkBottle", counter=9)]
    sample.update(draw_count=5, discard_count=0)
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1, 1))
    assert step.state.pending and not step.state.opaque

    sample["relics"] = [dict(id="Dead Branch", counter=-1)]
    sample["hand"] = [dict(id="Slimed", cost=1, upgrades=0)]
    step = apply(parse_state(sample), Action(1))
    assert step.state.pending and not step.state.opaque


def test_potions_rescue_lethal_and_keep_no_potion_comparison(sample):
    # Lethal 20 dmg at 12 HP -> Block Potion rescues and keeps no-potion baseline.
    sample["player"].update(hp=12, max_hp=80, energy=1, block=0, powers={})
    sample["enemies"][0].update(
        id="JawWorm", hp=40, max_hp=40, intent="ATTACK", damage=20, hits=1, attack_base=20, powers={}
    )
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    sample["potions"] = [
        dict(
            slot=0,
            id="Block Potion",
            name="格挡药水",
            potency=12,
            usable=True,
            target_required=False,
        )
    ]
    result = search(parse_state(sample))
    assert not result.best.outcome.lethal
    assert result.best.outcome.potion_cost > 0
    assert any(s.action.potion for s in result.best.steps)
    assert "消耗药水" in outcome(result.best)
    assert any(c.outcome.potion_cost == 0 for c in result.candidates[1:])

    # Fire Potion kills lethal 20 HP attacker; BloodPotion rescues when HP heals above incoming.
    sample["enemies"][0].update(hp=20, damage=20, attack_base=20)
    sample["potions"] = [
        dict(
            slot=0,
            id="Fire Potion",
            name="火焰药水",
            potency=20,
            usable=True,
            target_required=True,
        )
    ]
    res_fire = search(parse_state(sample))
    assert res_fire.best.outcome.won and res_fire.best.outcome.potion_cost > 0
    assert res_fire.best.steps[0].name == "药水 1 火焰药水"

    sample["enemies"][0].update(hp=50, max_hp=50, damage=20, attack_base=20)
    sample["potions"] = [
        dict(
            slot=0,
            id="BloodPotion",
            name="嗜血药水",
            potency=20,
            usable=True,
            target_required=False,
        )
    ]
    res_blood = search(parse_state(sample))
    assert not res_blood.best.outcome.lethal and res_blood.best.outcome.potion_cost > 0


def test_potions_avoid_waste_in_hallway_and_scale_in_elite_boss(sample):
    # Normal hallway low-damage fight: do NOT waste Fire Potion or Strength Potion.
    sample["player"].update(hp=75, max_hp=80, energy=3, block=0, powers={})
    sample["enemies"][0].update(
        id="JawWorm", hp=20, max_hp=42, intent="BUFF", damage=0, hits=0, powers={}
    )
    sample["enemies"][0].pop("attack_base", None)
    sample["hand"] = [
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
        dict(id="Strike_R", cost=1, upgrades=0),
    ]
    sample["potions"] = [
        dict(slot=0, id="Fire Potion", name="火焰药水", potency=20, usable=True, target_required=True),
        dict(slot=1, id="Strength Potion", name="力量药水", potency=2, usable=True, target_required=False),
    ]
    res = search(parse_state(sample))
    assert res.best.outcome.potion_cost == 0

    # High-HP Boss fight: Strength Potion is actively recommended with no-potion comparison.
    sample["enemies"] = [
        dict(
            id="TheGuardian",
            name="守护者",
            hp=220,
            max_hp=240,
            block=0,
            intent="BUFF",
            damage=0,
            hits=0,
            powers={"Mode Shift": 30},
        )
    ]
    sample["potions"] = [
        dict(slot=0, id="Strength Potion", name="力量药水", potency=2, usable=True, target_required=False),
    ]
    res_boss = search(parse_state(sample))
    assert res_boss.best.outcome.potion_cost > 0
    assert any(c.outcome.potion_cost == 0 for c in res_boss.candidates[1:])

    # SacredBark potency (40 dmg Fire Potion) and Ancient + Steroid permanent strength combo.
    sample["relics"] = [dict(id="SacredBark", counter=-1)]
    sample["potions"] = [
        dict(slot=0, id="Fire Potion", name="火焰药水", potency=40, usable=True, target_required=True),
        dict(slot=1, id="Ancient Potion", name="远古药水", potency=1, usable=True, target_required=False),
        dict(slot=2, id="SteroidPotion", name="活动肌肉药水", potency=5, usable=True, target_required=False),
    ]
    s_fire = apply(parse_state(sample), Action(1, 1, potion=True))
    assert s_fire.state.enemies[0].hp == 180
    s_anc = apply(parse_state(sample), Action(2, potion=True)).state
    s_str = apply(s_anc, Action(3, potion=True)).state
    assert s_str.strength == 5 and s_str.flex == 0


def test_unknown_and_passive_potions_degrade_safely_without_stopping_cards(sample):
    from spirepilot.presentation import reason

    sample["player"].update(hp=70, max_hp=80, energy=2, powers={})
    sample["enemies"][0].update(hp=40, intent="BUFF", damage=0, hits=0, powers={})
    sample["enemies"][0].pop("attack_base", None)
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    sample["potions"] = [
        dict(slot=0, id="FairyPotion", name="瓶中精灵", potency=30, usable=False, target_required=False),
        dict(slot=1, id="ModdedElixir", name="模组药水", potency=10, usable=True, target_required=False),
    ]
    result = search(parse_state(sample))
    assert result.best.steps and not result.best.steps[0].action.potion
    assert result.ignored_potions == ("瓶中精灵", "模组药水")
    assert "未参与评估药水" in reason(result)

    # Exploration potions (Swift / Attack / GamblersBrew / Snecko) trigger info pending, not opaque.
    sample.update(draw_count=6, discard_count=0)
    for pid, name, pot in (
        ("Swift Potion", "迅捷药水", 3),
        ("AttackPotion", "攻击药水", 1),
        ("GamblersBrew", "赌徒特酿", 0),
        ("SneckoOil", "异蛇之油", 5),
    ):
        sample["potions"] = [
            dict(slot=0, id=pid, name=name, potency=pot, usable=True, target_required=False)
        ]
        step = apply(parse_state(sample), Action(1, potion=True))
        assert step.state.pending and not step.state.opaque, pid

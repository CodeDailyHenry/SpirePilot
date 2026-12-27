"""End-to-end tests for DEFECT (故障机器人): orbs, focus, deckbuilding, planning, potions, and relics."""

import json
from pathlib import Path

import pytest

from spirepilot.builds import Plan, Strategy, focuses_for
from spirepilot.combat import Action, apply, finish, legal, search
from spirepilot.decision import evaluate
from spirepilot.defect import RULES as DEFECT_RULES
from spirepilot.model import CARDS, parse_state
from spirepilot.planning import decide


def defect_combat(
    *hand_ids,
    level=0,
    energy=3,
    hp=65,
    max_hp=75,
    powers=None,
    relics=None,
    orbs=None,
    orb_slots=3,
    frost_channeled=0,
    lightning_channeled=0,
    enemies=None,
    potions=None,
    draw_count=6,
    discard_count=3,
    cards_played=0,
):
    x_cards = {"Multi-Cast", "Reinforced Body", "Tempest"}
    hand = [
        dict(id=cid, cost=-1 if cid in x_cards else 1, upgrades=level)
        for cid in hand_ids
    ]
    return dict(
        run="test-defect",
        character="DEFECT",
        act=1,
        floor=8,
        turn=1,
        ascension=0,
        draw_count=draw_count,
        discard_count=discard_count,
        exhume_count=0,
        strike_count=sum(1 for c in hand_ids if CARDS[c].get("strike")),
        cards_played=cards_played,
        orb_slots=orb_slots,
        orbs=orbs if orbs is not None else [],
        frost_channeled=frost_channeled,
        lightning_channeled=lightning_channeled,
        player=dict(hp=hp, max_hp=max_hp, energy=energy, block=0, powers=powers or {}),
        relics=relics
        if relics is not None
        else [dict(id="Cracked Core", counter=-1)],
        potions=potions or [],
        hand=hand,
        enemies=enemies
        or [
            dict(
                id="Cultist",
                name="邪教徒",
                hp=50,
                max_hp=50,
                block=0,
                intent="ATTACK",
                damage=10,
                hits=1,
                attack_base=10,
                powers={},
            )
        ],
    )


def defect_reward(deck_ids, offer_ids, relics=None, floor=6):
    base_deck = (
        [dict(id="Strike_B", name="打击", upgrades=0, type="ATTACK", can_upgrade=True)]
        * 4
        + [dict(id="Defend_B", name="防御", upgrades=0, type="SKILL", can_upgrade=True)]
        * 4
        + [
            dict(id="Zap", name="电击", upgrades=0, type="SKILL", can_upgrade=True),
            dict(id="Dualcast", name="双重释放", upgrades=0, type="SKILL", can_upgrade=True),
        ]
    )
    for cid in deck_ids:
        base_deck.append(
            dict(
                id=cid,
                name=DEFECT_RULES[cid].name,
                upgrades=0,
                type="SKILL",
                can_upgrade=True,
            )
        )
    options = [
        dict(kind="card", id=cid, label=DEFECT_RULES[cid].name, upgrades=0, enabled=True)
        for cid in offer_ids
    ] + [dict(kind="skip", label="跳过", enabled=True)]
    return dict(
        run="test-defect-reward",
        scene="card_reward",
        character="DEFECT",
        act=1,
        floor=floor,
        ascension=0,
        player=dict(hp=65, max_hp=75, gold=120),
        relics=relics
        if relics is not None
        else [dict(id="Cracked Core", counter=-1)],
        deck=base_deck,
        options=options,
    )


def test_defect_card_coverage_75():
    assert len(DEFECT_RULES) == 75
    blue_cards = {k for k, v in CARDS.items() if v.get("color") == "blue"}
    assert blue_cards == set(DEFECT_RULES)
    assert set(focuses_for("DEFECT")) == {"frost", "lightning", "claw"}


@pytest.mark.parametrize("cid", sorted(DEFECT_RULES))
def test_defect_every_card_explained_base_and_upgraded(cid):
    raw = defect_reward([], [cid])
    raw["options"].insert(1, dict(raw["options"][0], upgrades=1))
    advice = decide(raw)
    base, plus = advice.options[:2]
    assert not advice.partial
    assert DEFECT_RULES[cid].effect(0) in base.reason
    assert DEFECT_RULES[cid].effect(1) in plus.reason
    assert DEFECT_RULES[cid].effect(0) != DEFECT_RULES[cid].effect(1)


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("cid", sorted(DEFECT_RULES))
def test_every_blue_card_has_a_combat_transition(cid, level):
    raw = defect_combat(
        cid,
        "Strike_B",
        level=level,
        energy=5,
        orbs=[dict(id="Lightning", evoke=8, passive=3)],
        frost_channeled=2,
        lightning_channeled=2,
    )
    state = parse_state(raw)
    action = next(a for a in legal(state) if a.slot == 1)
    step = apply(state, action)
    assert step.played.name.startswith(DEFECT_RULES[cid].name)
    assert step.played.events, cid
    assert step.state != state and 0 <= step.state.energy <= 99
    assert search(state).best is not None


def test_defect_dark_orb_dualcast_example_lethal():
    example = Path(__file__).parents[1] / "examples/defect_orbs.json"
    raw = json.loads(example.read_text(encoding="utf8"))
    result = search(parse_state(raw))
    # Dualcast evokes 18-charge Dark orb twice = 36 dmg -> kills 34 HP Cultist with 0 HP lost!
    assert result.best.outcome.won
    assert result.best.outcome.loss == 0
    assert result.best.steps[0].name == "双重释放"


def test_defect_focus_frost_cables_and_overflow_evoke():
    raw = defect_combat(
        "Defragment",
        "Glacier",
        "Cold Snap",
        level=1,
        energy=4,
        relics=[dict(id="Cables", counter=-1)],
        orbs=[dict(id="Frost", evoke=5, passive=2)],
        orb_slots=3,
    )
    raw["hand"][1]["cost"] = 2
    state = parse_state(raw)
    # Defragment+ (+2 Focus): Frost becomes evoke 7, passive 4.
    s1 = apply(state, Action(1)).state
    assert s1.focus == 2 and s1.orbs[0].passive == 4 and s1.orbs[0].evoke == 7
    # Glacier+ (+10 block, channels 2 Frost -> total 3 Frost orbs).
    s2 = apply(s1, Action(2)).state
    assert s2.block == 10 and len(s2.orbs) == 3
    # Cold Snap+ (9 dmg, channels 4th Frost -> overflows & evokes rightmost Frost for +7 block!).
    s3 = apply(s2, Action(3, 1)).state
    assert s3.block == 17 and len(s3.orbs) == 3
    # End of turn: Cables triggers rightmost Frost twice + 3 Frost orbs = 4 * 4 = 16 block -> 33 total!
    out = finish(s3)
    assert out.block == 33 and out.loss == 0


def test_defect_biased_cognition_artifact_and_electrodynamics():
    raw = defect_combat(
        "Core Surge",
        "Biased Cognition",
        "Electrodynamics",
        energy=4,
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒 A",
                hp=12,
                max_hp=48,
                block=0,
                intent="ATTACK",
                damage=8,
                hits=1,
                attack_base=8,
                powers={},
            ),
            dict(
                id="Cultist",
                name="邪教徒 B",
                hp=12,
                max_hp=48,
                block=0,
                intent="ATTACK",
                damage=8,
                hits=1,
                attack_base=8,
                powers={},
            ),
        ],
    )
    raw["hand"][2]["cost"] = 2
    state = parse_state(raw)
    # Core Surge gives Artifact, blocking Biased Cognition's Bias debuff!
    s1 = apply(state, Action(1, 1)).state
    assert dict(s1.buffs).get("Artifact") == 1
    s2 = apply(s1, Action(2)).state
    assert s2.focus == 4 and "Bias" not in dict(s2.buffs)
    # Electrodynamics makes Lightning AoE & channels 2 Lightning (7 passive each = 14 AoE -> kills both at end of turn!).
    s3 = apply(s2, Action(3)).state
    out = finish(s3)
    assert out.won and out.loss == 0


def test_defect_claw_scaling_sunder_and_potions():
    raw = defect_combat(
        "Gash",
        "Gash",
        "Sunder",
        energy=3,
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=30,
                max_hp=50,
                block=0,
                intent="BUFF",
                damage=0,
                hits=0,
                powers={},
            )
        ],
    )
    raw["hand"][0]["cost"] = 0
    raw["hand"][1]["cost"] = 0
    raw["hand"][2]["cost"] = 3
    state = parse_state(raw)
    # First Claw deals 3 (bumps second Claw to 5), second Claw deals 5 (enemy at 22), Sunder deals 24 -> kills and refunds 3 energy!
    s1 = apply(state, Action(1, 1))
    assert s1.damage == 3
    s2 = apply(s1.state, Action(2, 1))
    assert s2.damage == 5
    s3 = apply(s2.state, Action(3, 1))
    assert s3.state.enemies[0].hp == 0 and s3.state.energy == 3

    # Focus Potion increases orb damage & Frost block.
    raw2 = defect_combat(
        "Defend_B",
        energy=0,
        orbs=[dict(id="Lightning", evoke=8, passive=3)],
        potions=[
            dict(
                slot=0,
                id="FocusPotion",
                name="集中药水",
                potency=2,
                usable=True,
                target_required=False,
            )
        ],
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=5,
                max_hp=50,
                block=0,
                intent="ATTACK",
                damage=20,
                hits=1,
                attack_base=20,
                powers={},
            )
        ],
    )
    best = search(parse_state(raw2)).best
    assert best.outcome.won and best.outcome.loss == 0


def test_defect_deckbuilding_archetypes_and_decision_wire():
    # Frost/Focus archetype picks Defragment or Glacier cleanly.
    frost_raw = defect_reward(
        ["Glacier", "Coolheaded", "Cold Snap"],
        ["Defragment", "Reprogram", "Gash"],
        relics=[dict(id="DataDisk", counter=-1)],
    )
    advice = decide(frost_raw)
    assert "冰霜集中" in advice.build
    assert advice.best.label == "碎片整理"

    # Lightning/Power archetype picks Electrodynamics.
    light_raw = defect_reward(
        ["Ball Lightning", "Storm", "Heatsinks"],
        ["Electrodynamics", "Reprogram", "Stack"],
    )
    advice_l = decide(light_raw)
    assert "雷电能力" in advice_l.build
    assert advice_l.best.label == "电动力学"

    # Locked Claw archetype picks All For One.
    claw_raw = defect_reward(
        ["Gash", "Gash", "Beam Cell", "FTL"],
        ["All For One", "Blizzard", "Capacitor"],
    )
    locked = decide(claw_raw, Strategy("lock", "claw"))
    assert "零费爪击" in locked.build
    assert locked.best.label == "万物一心"

    dec = evaluate(frost_raw, decision_id="defect-reward-1")
    assert dec.status == "ok"
    assert dec.best is not None and dec.best.option_index == 0

    plan = Plan(
        frost_raw["deck"],
        {r["id"] for r in frost_raw["relics"]},
        65,
        65 / 75,
        6,
        Strategy("auto", None),
        character="DEFECT",
    )
    assert plan.character == "DEFECT"
    assert "冰霜集中" in plan.summary()

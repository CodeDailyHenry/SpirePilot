"""End-to-end tests for WATCHER (观者): stances, mantra, scry, tempCards, deckbuilding, potions, relics."""

import json
from pathlib import Path

import pytest

from spirepilot.builds import Plan, Strategy, focuses_for
from spirepilot.combat import Action, apply, legal, search
from spirepilot.decision import evaluate
from spirepilot.model import CARDS, parse_state
from spirepilot.planning import decide
from spirepilot.watcher import RULES as WATCHER_RULES


def watcher_combat(
    *hand_ids,
    level=0,
    energy=3,
    hp=66,
    max_hp=72,
    stance="Neutral",
    mantra_gained=0,
    last_card_type="",
    powers=None,
    relics=None,
    enemies=None,
    potions=None,
    draw_count=6,
    discard_count=2,
):
    x_cards = {"Collect", "ConjureBlade"}
    unplayable = {"DeusExMachina"}
    hand = [
        dict(
            id=cid,
            cost=-1 if cid in x_cards else (-2 if cid in unplayable else 1),
            upgrades=level,
        )
        for cid in hand_ids
    ]
    return dict(
        run="test-watcher",
        character="WATCHER",
        act=1,
        floor=8,
        turn=1,
        ascension=0,
        draw_count=draw_count,
        discard_count=discard_count,
        exhume_count=0,
        strike_count=sum(1 for c in hand_ids if CARDS[c].get("strike")),
        cards_played=0,
        stance=stance,
        mantra_gained=mantra_gained,
        last_card_type=last_card_type,
        player=dict(hp=hp, max_hp=max_hp, energy=energy, block=0, powers=powers or {}),
        relics=relics
        if relics is not None
        else [dict(id="PureWater", counter=-1)],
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
                damage=20 if stance == "Wrath" else 10,
                hits=1,
                attack_base=10,
                powers={},
            )
        ],
    )


def watcher_reward(deck_ids, offer_ids, relics=None, floor=6):
    base_deck = (
        [dict(id="Strike_P", name="打击", upgrades=0, type="ATTACK", can_upgrade=True)]
        * 4
        + [dict(id="Defend_P", name="防御", upgrades=0, type="SKILL", can_upgrade=True)]
        * 4
        + [
            dict(id="Eruption", name="暴怒", upgrades=0, type="ATTACK", can_upgrade=True),
            dict(id="Vigilance", name="警惕", upgrades=0, type="SKILL", can_upgrade=True),
        ]
    )
    for cid in deck_ids:
        base_deck.append(
            dict(
                id=cid,
                name=WATCHER_RULES[cid].name,
                upgrades=0,
                type="SKILL",
                can_upgrade=True,
            )
        )
    options = [
        dict(
            kind="card",
            id=cid,
            label=WATCHER_RULES[cid].name,
            upgrades=0,
            enabled=True,
        )
        for cid in offer_ids
    ] + [dict(kind="skip", label="跳过", enabled=True)]
    return dict(
        run="test-watcher-reward",
        scene="card_reward",
        character="WATCHER",
        act=1,
        floor=floor,
        ascension=0,
        player=dict(hp=66, max_hp=72, gold=120),
        relics=relics
        if relics is not None
        else [dict(id="PureWater", counter=-1)],
        deck=base_deck,
        options=options,
    )


def test_watcher_card_coverage_75_and_temp_cards():
    assert len(WATCHER_RULES) == 75
    purple_cards = {k for k, v in CARDS.items() if v.get("color") == "purple"}
    assert purple_cards == set(WATCHER_RULES)
    for temp in (
        "Miracle",
        "Smite",
        "Safety",
        "Insight",
        "ThroughViolence",
        "Beta",
        "Omega",
        "Expunger",
    ):
        assert temp in CARDS
    assert set(focuses_for("WATCHER")) == {"stance", "mantra", "retain"}


@pytest.mark.parametrize("cid", sorted(WATCHER_RULES))
def test_watcher_every_card_explained_base_and_upgraded(cid):
    raw = watcher_reward([], [cid])
    raw["options"].insert(1, dict(raw["options"][0], upgrades=1))
    advice = decide(raw)
    base, plus = advice.options[:2]
    assert not advice.partial
    assert WATCHER_RULES[cid].effect(0) in base.reason
    assert WATCHER_RULES[cid].effect(1) in plus.reason
    assert WATCHER_RULES[cid].effect(0) != WATCHER_RULES[cid].effect(1)


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("cid", sorted(WATCHER_RULES))
def test_every_purple_card_has_a_combat_transition(cid, level):
    if CARDS[cid].get("unplayable"):
        raw = watcher_combat(cid, "Strike_P", level=level)
        state = parse_state(raw)
        assert all(a.slot != 1 for a in legal(state))
        return
    # SignatureMove requires being the only attack in hand.
    partner = "Defend_P" if cid == "SignatureMove" else "Strike_P"
    raw = watcher_combat(
        cid,
        partner,
        level=level,
        energy=4,
        stance="Calm" if cid in {"EmptyBody", "EmptyFist", "EmptyMind"} else "Neutral",
    )
    state = parse_state(raw)
    action = next(a for a in legal(state) if a.slot == 1)
    step = apply(state, action)
    assert step.played.name.startswith(WATCHER_RULES[cid].name)
    assert step.played.events, cid
    assert step.state != state and 0 <= step.state.energy <= 99
    assert search(state).best is not None


def test_watcher_calm_wrath_exit_lethal_example():
    example = Path(__file__).parents[1] / "examples/watcher_stance.json"
    raw = json.loads(example.read_text(encoding="utf8"))
    result = search(parse_state(raw))
    # Start in Calm with 2 energy & MentalFortress(4):
    # Eruption+ (9 dmg, Calm->Wrath +2 energy = 3 energy left, +4 block)
    # -> Strike_P (6*2 = 12 dmg -> 21 total)
    # -> EmptyFist+ (14*2 = 28 dmg -> 49 total! Kills 48 HP Cultist, exits Wrath!)
    assert result.best.outcome.won
    assert result.best.outcome.loss == 0
    names = [s.name for s in result.best.steps]
    assert names[0] == "暴怒+" and "化拳为空+" in names


def test_watcher_wrath_doubles_incoming_and_halt_wallop_protect():
    # In Wrath, enemy's 10 base attack hits for 20! Exiting Wrath drops it back to 10.
    raw = watcher_combat(
        "Eruption",
        "Halt",
        "EmptyBody",
        energy=3,
        stance="Neutral",
    )
    raw["hand"][0]["cost"] = 1
    raw["hand"][1]["cost"] = 0
    s1 = apply(parse_state(raw), Action(1, 1)).state
    assert s1.stance == "Wrath" and s1.enemies[0].incoming == 20
    # Halt in Wrath grants 3 + 9 = 12 block!
    s2 = apply(s1, Action(2)).state
    assert s2.block == 12
    # EmptyBody (+7 block = 19) exits Wrath -> incoming drops back to 10!
    s3 = apply(s2, Action(3)).state
    assert s3.stance == "Neutral" and s3.enemies[0].incoming == 10 and s3.block == 19

    # Wallop in Wrath deals 9*2=18 unblocked damage and gains 18 block!
    raw_w = watcher_combat("Wallop", energy=2, stance="Wrath")
    raw_w["hand"][0]["cost"] = 2
    sw = apply(parse_state(raw_w), Action(1, 1))
    assert sw.damage == 18 and sw.state.block == 18


def test_watcher_blasphemy_only_plays_on_lethal_and_divinity_mantra():
    # Non-lethal turn: Blasphemy causes next-turn death -> search MUST NOT play it!
    raw = watcher_combat("Blasphemy", "Strike_P", energy=2)
    raw["enemies"][0]["hp"] = 50
    best = search(parse_state(raw)).best
    assert all(s.name != "渎神" for s in best.steps)
    assert not best.outcome.lethal

    # Lethal turn: 18 HP enemy -> Blasphemy (Divinity 3x +3 energy) + Strike (18 dmg) WINS safely!
    raw["enemies"][0]["hp"] = 18
    best_win = search(parse_state(raw)).best
    assert best_win.outcome.won and best_win.outcome.loss == 0
    assert best_win.steps[0].name == "渎神"

    # Mantra reaches 10 -> auto-enters Divinity (+3 energy, 3x damage) and buffs Brilliance!
    raw_m = watcher_combat(
        "Worship",
        "Brilliance",
        energy=2,
        mantra_gained=5,
        powers={"Mantra": 5},
    )
    raw_m["hand"][0]["cost"] = 2
    s1 = apply(parse_state(raw_m), Action(1)).state
    assert s1.stance == "Divinity" and s1.energy == 3 and s1.mantra_gained == 10
    # Brilliance (12 base + 10 mantra_gained = 22) * 3 Divinity = 66 damage!
    s2 = apply(s1, Action(2, 1))
    assert s2.damage == 66


def test_watcher_talk_to_the_hand_vault_judgement_and_potions():
    # Talk to the Hand + Tantrum (3 hits -> 3 * 2 = 6 block) + Violet Lotus Calm exit!
    raw = watcher_combat(
        "TalkToTheHand",
        "Tantrum",
        energy=2,
        stance="Calm",
        relics=[dict(id="VioletLotus", counter=-1)],
    )
    s1 = apply(parse_state(raw), Action(1, 1)).state
    assert s1.enemies[0].block_return == 2
    s2 = apply(s1, Action(2, 1)).state
    # Tantrum hits 3 times (6 block from TalkToTheHand), Calm -> Wrath gives +3 energy (VioletLotus)!
    assert s2.block == 6 and s2.stance == "Wrath" and s2.energy == 3

    # Vault skips enemy 40-damage attack completely!
    raw_v = watcher_combat(
        "Vault",
        energy=3,
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=80,
                max_hp=80,
                block=0,
                intent="ATTACK",
                damage=40,
                hits=1,
                attack_base=40,
                powers={},
            )
        ],
    )
    raw_v["hand"][0]["cost"] = 3
    best_v = search(parse_state(raw_v)).best
    assert best_v.steps[0].name == "腾跃" and best_v.outcome.loss == 0

    # Judgement kills 30 HP Intangible enemy immediately!
    raw_j = watcher_combat(
        "Judgement",
        energy=1,
        enemies=[
            dict(
                id="Nemesis",
                name="天罚",
                hp=30,
                max_hp=185,
                block=20,
                intent="ATTACK",
                damage=45,
                hits=1,
                attack_base=45,
                powers={"Intangible": 1},
            )
        ],
    )
    assert search(parse_state(raw_j)).best.outcome.won

    # Ambrosia potion grants Divinity to finish 36 HP enemy with two Strikes!
    raw_p = watcher_combat(
        "Strike_P",
        "Strike_P",
        energy=0,
        potions=[
            dict(
                slot=0,
                id="Ambrosia",
                name="仙馔密酒",
                potency=0,
                usable=True,
                target_required=False,
            )
        ],
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=36,
                max_hp=50,
                block=0,
                intent="ATTACK",
                damage=25,
                hits=1,
                attack_base=25,
                powers={},
            )
        ],
    )
    best_p = search(parse_state(raw_p)).best
    assert best_p.outcome.won and best_p.outcome.loss == 0


def test_watcher_deckbuilding_archetypes_and_decision_wire():
    # Stance archetype prefers MentalFortress / Rushdown.
    stance_raw = watcher_reward(
        ["Tantrum", "FearNoEvil", "Adaptation"],
        ["MentalFortress", "PathToVictory", "Alpha"],
        relics=[dict(id="VioletLotus", counter=-1)],
    )
    advice = decide(stance_raw)
    assert "姿态切换" in advice.build
    assert advice.best.label == "心灵堡垒"

    # Mantra archetype prefers Brilliance / Devotion.
    mantra_raw = watcher_reward(
        ["Devotion", "Pray", "Prostrate"],
        ["Brilliance", "Alpha", "PathToVictory"],
        relics=[dict(id="Damaru", counter=-1)],
    )
    advice_m = decide(mantra_raw)
    assert "神格真言" in advice_m.build
    assert advice_m.best.label == "光辉"

    # Locked retain/scry archetype prefers Establishment/Nirvana.
    retain_raw = watcher_reward(
        ["Meditate", "Protect", "SandsOfTime"],
        ["Establishment", "PathToVictory", "Alpha"],
    )
    locked = decide(retain_raw, Strategy("lock", "retain"))
    assert "保留预见" in locked.build
    assert locked.best.label == "确立基础"

    dec = evaluate(stance_raw, decision_id="watcher-reward-1")
    assert dec.status == "ok" and dec.best is not None and dec.best.option_index == 0

    plan = Plan(
        stance_raw["deck"],
        {r["id"] for r in stance_raw["relics"]},
        66,
        66 / 72,
        6,
        Strategy("auto", None),
        character="WATCHER",
    )
    assert plan.character == "WATCHER"
    assert "姿态切换" in plan.summary()

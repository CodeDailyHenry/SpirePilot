"""End-to-end tests for THE_SILENT (静默猎手): deckbuilding, planning, combat, potions, and relics."""

import json
from pathlib import Path

import pytest

from spirepilot.builds import Plan, Strategy, focuses_for
from spirepilot.combat import Action, apply, legal, search
from spirepilot.decision import evaluate
from spirepilot.model import CARDS, parse_state
from spirepilot.planning import decide
from spirepilot.silent import RULES as SILENT_RULES


def silent_combat(
    *hand_ids,
    level=0,
    energy=3,
    hp=60,
    max_hp=70,
    powers=None,
    relics=None,
    enemies=None,
    potions=None,
    draw_count=6,
    discard_count=2,
    attacks_played=0,
    discarded_this_turn=0,
):
    x_cards = {"Malaise", "Doppelganger", "Skewer"}
    unplayable = {"Reflex", "Tactician"}
    hand = [
        dict(
            id=cid,
            cost=-1 if cid in x_cards else (-2 if cid in unplayable else 1),
            upgrades=level,
        )
        for cid in hand_ids
    ]
    return dict(
        run="test-silent",
        character="THE_SILENT",
        act=1,
        floor=8,
        turn=1,
        ascension=0,
        draw_count=draw_count,
        discard_count=discard_count,
        exhume_count=0,
        strike_count=sum(1 for c in hand_ids if CARDS[c].get("strike")),
        cards_played=0,
        attacks_played=attacks_played,
        discarded_this_turn=discarded_this_turn,
        player=dict(hp=hp, max_hp=max_hp, energy=energy, block=0, powers=powers or {}),
        relics=relics
        if relics is not None
        else [dict(id="Ring of the Snake", counter=-1)],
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


def silent_reward(deck_ids, offer_ids, relics=None, floor=6):
    base_deck = (
        [dict(id="Strike_G", name="打击", upgrades=0, type="ATTACK", can_upgrade=True)]
        * 5
        + [dict(id="Defend_G", name="防御", upgrades=0, type="SKILL", can_upgrade=True)]
        * 5
        + [
            dict(id="Neutralize", name="中和", upgrades=0, type="ATTACK", can_upgrade=True),
            dict(id="Survivor", name="生存者", upgrades=0, type="SKILL", can_upgrade=True),
        ]
    )
    for cid in deck_ids:
        base_deck.append(
            dict(
                id=cid,
                name=SILENT_RULES[cid].name,
                upgrades=0,
                type="SKILL",
                can_upgrade=True,
            )
        )
    options = [
        dict(kind="card", id=cid, label=SILENT_RULES[cid].name, upgrades=0, enabled=True)
        for cid in offer_ids
    ] + [dict(kind="skip", label="跳过", enabled=True)]
    return dict(
        run="test-silent-reward",
        scene="card_reward",
        character="THE_SILENT",
        act=1,
        floor=floor,
        ascension=0,
        player=dict(hp=60, max_hp=70, gold=120),
        relics=relics
        if relics is not None
        else [dict(id="Ring of the Snake", counter=-1)],
        deck=base_deck,
        options=options,
    )


def test_silent_card_coverage_75_and_shiv():
    assert len(SILENT_RULES) == 75
    green_cards = {k for k, v in CARDS.items() if v.get("color") == "green"}
    assert green_cards == set(SILENT_RULES)
    assert "Shiv" in CARDS
    assert set(focuses_for("THE_SILENT")) == {"poison", "shiv", "discard"}


@pytest.mark.parametrize("cid", sorted(SILENT_RULES))
def test_silent_every_card_explained_base_and_upgraded(cid):
    raw = silent_reward([], [cid])
    raw["options"].insert(1, dict(raw["options"][0], upgrades=1))
    advice = decide(raw)
    base, plus = advice.options[:2]
    assert not advice.partial
    assert SILENT_RULES[cid].effect(0) in base.reason
    assert SILENT_RULES[cid].effect(1) in plus.reason
    assert SILENT_RULES[cid].effect(0) != SILENT_RULES[cid].effect(1)


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("cid", sorted(SILENT_RULES))
def test_every_green_card_has_a_combat_transition(cid, level):
    # Skip unplayable cards (Reflex, Tactician) for direct play; tested via discard below.
    if CARDS[cid].get("unplayable"):
        raw = silent_combat("Survivor", cid, level=level)
        state = parse_state(raw)
        action = next(a for a in legal(state) if a.slot == 1)
        step = apply(state, action)
        assert step.played.events
        assert step.state != state
        return
    draw_count = 0 if cid == "Grand Finale" else 6
    raw = silent_combat(cid, "Strike_G", level=level, draw_count=draw_count, energy=3)
    state = parse_state(raw)
    action = next(a for a in legal(state) if a.slot == 1)
    step = apply(state, action)
    assert step.played.name.startswith(SILENT_RULES[cid].name)
    assert step.played.events, cid
    assert step.state != state and 0 <= step.state.energy <= 99
    assert search(state).best is not None


def test_silent_poison_catalyst_kills_before_enemy_attacks():
    example = Path(__file__).parents[1] / "examples/silent_poison.json"
    raw = json.loads(example.read_text(encoding="utf8"))
    result = search(parse_state(raw))
    # Initial poison 1 + Deadly Poison (5 + 1 Snake Skull = 6) = 7 -> Catalyst+ triples to 21 (+1 Snake Skull = 22) -> kills 20 HP Cultist at start of enemy turn with 0 HP lost!
    assert result.best.outcome.won
    assert result.best.outcome.loss == 0
    names = [s.name for s in result.best.steps]
    assert "致命毒药" in names and "催化剂+" in names


def test_silent_corpse_explosion_chain_kills_second_enemy():
    raw = silent_combat(
        "Corpse Explosion",
        "Strike_G",
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒 A",
                hp=6,
                max_hp=48,
                block=0,
                intent="ATTACK",
                damage=10,
                hits=1,
                attack_base=10,
                powers={},
            ),
            dict(
                id="Cultist",
                name="邪教徒 B",
                hp=40,
                max_hp=48,
                block=0,
                intent="ATTACK",
                damage=12,
                hits=1,
                attack_base=12,
                powers={},
            ),
        ],
    )
    result = search(parse_state(raw))
    assert result.best.outcome.won
    assert result.best.outcome.loss == 0


def test_silent_shivs_accuracy_wristblade_and_finisher():
    raw = silent_combat(
        "Accuracy",
        "Blade Dance",
        "Finisher",
        energy=3,
        relics=[dict(id="WristBlade", counter=-1)],
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=55,
                max_hp=55,
                block=0,
                intent="BUFF",
                damage=0,
                hits=0,
                powers={},
            )
        ],
    )
    # Accuracy (+4) + WristBlade (+4) makes each Shiv deal 12! Blade Dance -> 3 Shivs (36 dmg) -> Finisher hits 3 times (18 dmg) = 54 dmg!
    state = parse_state(raw)
    s1 = apply(state, Action(1)).state
    s2 = apply(s1, Action(2)).state
    assert len([c for c in s2.hand if c.id == "Shiv"]) == 3
    # Play all 3 Shivs then Finisher.
    cur = s2
    for _ in range(3):
        shiv = next(c for c in cur.hand if c.id == "Shiv")
        step = apply(cur, Action(shiv.slot, 1))
        assert step.damage == 12
        cur = step.state
    fin = next(c for c in cur.hand if c.id == "Finisher")
    fin_step = apply(cur, Action(fin.slot, 1))
    assert fin_step.damage == 18


def test_silent_discard_synergy_reflex_tactician_eviscerate_and_relics():
    raw = silent_combat(
        "Survivor",
        "Tactician",
        "Eviscerate",
        "Underhanded Strike",
        energy=3,
        relics=[
            dict(id="HoveringKite", counter=-1),
            dict(id="Tough Bandages", counter=-1),
            dict(id="Tingsha", counter=-1),
        ],
    )
    raw["hand"][2]["cost"] = 3
    raw["hand"][3]["cost"] = 2
    state = parse_state(raw)
    # Survivor (1 energy, +8 block) discarding Tactician (+1 energy) + HoveringKite (+1 energy) + Tough Bandages (+3 block) + Tingsha (3 dmg) + Eviscerate cost 3->2!
    s1 = apply(state, Action(1, choice=2)).state
    assert s1.block == 11
    assert s1.energy == 4
    assert s1.enemies[0].hp == 47
    evis = next(c for c in s1.hand if c.id == "Eviscerate")
    assert evis.cost == 2
    # Sneaky Strike (2 energy) refunds +2 energy because a card was discarded this turn!
    sneaky = next(c for c in s1.hand if c.id == "Underhanded Strike")
    s2 = apply(s1, Action(sneaky.slot, 1)).state
    assert s2.energy == 4


def test_silent_wraith_form_paper_crane_and_potions():
    # Paper Crane reduces weak enemy attack by 40% (10 * 12 // 20 = 6).
    raw = silent_combat(
        "Neutralize",
        relics=[dict(id="Paper Crane", counter=-1)],
        enemies=[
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
    s1 = apply(parse_state(raw), Action(1, 1)).state
    assert s1.enemies[0].incoming == 6

    # Wraith Form reduces massive 40-damage attack to 1 HP loss!
    raw2 = silent_combat(
        "Wraith Form v2",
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
    raw2["hand"][0]["cost"] = 3
    best = search(parse_state(raw2)).best
    assert best.outcome.loss == 1
    assert best.steps[0].name == "幽魂形态"

    # Ghost in a Jar potion saves lethal hit.
    raw3 = silent_combat(
        "Strike_G",
        hp=10,
        energy=1,
        potions=[
            dict(
                slot=0,
                id="GhostInAJar",
                name="罐装幽灵",
                potency=1,
                usable=True,
                target_required=False,
            )
        ],
        enemies=[
            dict(
                id="Cultist",
                name="邪教徒",
                hp=80,
                max_hp=80,
                block=0,
                intent="ATTACK",
                damage=25,
                hits=1,
                attack_base=25,
                powers={},
            )
        ],
    )
    best3 = search(parse_state(raw3)).best
    assert not best3.outcome.lethal
    assert best3.outcome.loss == 1


def test_silent_deckbuilding_archetypes_and_decision_wire():
    # Poison archetype prefers Catalyst when deck has poison core.
    poison_raw = silent_reward(
        ["Noxious Fumes", "Deadly Poison", "Bouncing Flask"],
        ["Catalyst", "Blade Dance", "Acrobatics"],
        relics=[dict(id="Snake Skull", counter=-1)],
    )
    advice = decide(poison_raw)
    assert "中毒" in advice.build
    assert advice.best.label == "催化剂"

    # Shiv archetype prefers Accuracy when deck has Blade Dance & Cloak And Dagger.
    shiv_raw = silent_reward(
        ["Blade Dance", "Blade Dance", "Cloak And Dagger"],
        ["Accuracy", "Catalyst", "Concentrate"],
        relics=[dict(id="WristBlade", counter=-1)],
    )
    advice_shiv = decide(shiv_raw)
    assert "小刀" in advice_shiv.build
    assert advice_shiv.best.label == "精准"

    # Lock discard archetype prefers Tactician / Acrobatics over poison cards.
    discard_raw = silent_reward(
        ["Acrobatics", "Prepared", "Calculated Gamble"],
        ["Tactician", "Catalyst", "Blade Dance"],
    )
    locked = decide(discard_raw, Strategy("lock", "discard"))
    assert "弃牌" in locked.build
    assert locked.best.label == "战术大师"

    # Evaluate through unified headless decision entry point.
    dec = evaluate(poison_raw, decision_id="silent-reward-1")
    assert dec.status == "ok"
    assert dec.best is not None
    assert dec.best.option_index == 0

    # Verify Plan recognizes Silent starter cards.
    plan = Plan(
        poison_raw["deck"],
        {r["id"] for r in poison_raw["relics"]},
        60,
        60 / 70,
        6,
        Strategy("auto", None),
        character="THE_SILENT",
    )
    assert plan.character == "THE_SILENT"
    assert "中毒" in plan.summary()

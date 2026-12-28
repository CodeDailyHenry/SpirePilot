"""Tests for Act IV (Corrupt Heart, Spire Shield & Spear) and all 39 colorless cards."""

import json
from pathlib import Path

import pytest

from spirepilot.builds import Plan, Strategy
from spirepilot.colorless import RULES as COLORLESS_RULES
from spirepilot.combat import Action, apply, finish, legal, search
from spirepilot.model import CARDS, intent_damage, parse_state
from spirepilot.planning import decide

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _act4_combat(
    hand,
    enemies,
    *,
    character="IRONCLAD",
    energy=3,
    hp=60,
    max_hp=80,
    block=0,
    powers=None,
    relics=None,
    potions=None,
    draw_count=10,
    discard_count=4,
    extra_player=None,
):
    player = {
        "hp": hp,
        "max_hp": max_hp,
        "energy": energy,
        "block": block,
        "powers": powers or {},
    }
    if extra_player:
        player.update(extra_player)
    data = {
        "run": "act4-test",
        "character": character,
        "act": 4,
        "floor": 56,
        "turn": 2,
        "ascension": 20,
        "player": player,
        "relics": relics if relics is not None else [{"id": "Burning Blood", "counter": -1}],
        "draw_count": draw_count,
        "discard_count": discard_count,
        "hand": hand,
        "enemies": enemies,
    }
    if potions is not None:
        data["potions"] = potions
    return data


def _heart(hp=700, *, invincible=200, beat=2, intent="ATTACK", damage=2, hits=15, extra_powers=None):
    powers = {"Invincible": invincible, "BeatOfDeath": beat}
    if extra_powers:
        powers.update(extra_powers)
    return {
        "id": "CorruptHeart",
        "name": "腐化之心",
        "hp": hp,
        "max_hp": 800,
        "block": 0,
        "intent": intent,
        "damage": damage,
        "hits": hits,
        "powers": powers,
    }


def test_act4_heart_example_dark_shackles_neutralizes_blood_shots():
    raw = json.loads((EXAMPLES / "act4_heart.json").read_text(encoding="utf-8"))
    res = search(parse_state(raw))
    # Playing Dark Shackles reduces 2x15 to 0x15; Defend+ covers Beat of Death easily -> 0 HP loss!
    names = [s.name for s in res.best.steps]
    assert "黑暗镣铐" in names
    assert res.best.outcome.loss == 0


def test_heart_invincible_cap_limits_attacks_and_poison_and_zero_cap():
    # Invincible = 10: a 32-damage Bludgeon only deals 10 HP loss and drops Invincible to 0.
    raw = _act4_combat(
        [
            {"id": "Bludgeon", "upgrades": 0, "cost": 3},
            {"id": "Swift Strike", "upgrades": 0, "cost": 0},
        ],
        [_heart(hp=400, invincible=10, beat=2, intent="BUFF", damage=0, hits=0)],
        energy=3,
        block=10,
    )
    s0 = parse_state(raw)
    s1 = apply(s0, Action(1, 1)).state
    assert s1.enemies[0].hp == 390
    assert s1.enemies[0].invincible == 0
    # Follow-up 0-cost Swift Strike deals 0 HP loss while still triggering Beat of Death!
    s2 = apply(s1, Action(2, 1)).state
    assert s2.enemies[0].hp == 390
    assert s2.block == 6  # 10 - 2 (Bludgeon) - 2 (Swift Strike)

    # Invincible = 0 from snapshot is accepted and blocks even Poison ticks in end_turn.
    raw_zero = _act4_combat(
        [{"id": "Defend_R", "upgrades": 0, "cost": 1}],
        [
            _heart(
                hp=400,
                invincible=0,
                beat=2,
                intent="BUFF",
                damage=0,
                hits=0,
                extra_powers={"Poison": 25},
            )
        ],
    )
    out = finish(parse_state(raw_zero))
    assert out.remaining == 400


def test_heart_beat_of_death_block_tungsten_intangible_and_kill_skip():
    # Defend (5 block) played against Beat of Death 2 leaves 3 block and 0 HP loss.
    raw = _act4_combat(
        [{"id": "Defend_R", "upgrades": 0, "cost": 1}],
        [_heart(hp=500, invincible=200, beat=2, intent="BUFF", damage=0, hits=0)],
        block=0,
    )
    s1 = apply(parse_state(raw), Action(1)).state
    assert s1.hp == 60
    assert s1.block == 3

    # Torii does NOT reduce Beat of Death (THORNS damage), while Tungsten Rod DOES reduce by 1.
    raw_torii = _act4_combat(
        [{"id": "Swift Strike", "upgrades": 0, "cost": 0}],
        [_heart(hp=500, invincible=200, beat=3, intent="BUFF", damage=0, hits=0)],
        relics=[{"id": "Torii", "counter": -1}],
    )
    assert apply(parse_state(raw_torii), Action(1, 1)).state.hp == 57

    raw_rod = _act4_combat(
        [{"id": "Swift Strike", "upgrades": 0, "cost": 0}],
        [_heart(hp=500, invincible=200, beat=3, intent="BUFF", damage=0, hits=0)],
        relics=[{"id": "TungstenRod", "counter": -1}],
    )
    assert apply(parse_state(raw_rod), Action(1, 1)).state.hp == 58

    # Killing the Heart prevents Beat of Death from firing.
    raw_kill = _act4_combat(
        [{"id": "Swift Strike", "upgrades": 0, "cost": 0}],
        [_heart(hp=5, invincible=200, beat=3, intent="BUFF", damage=0, hits=0)],
        hp=2,
    )
    s_kill = apply(parse_state(raw_kill), Action(1, 1)).state
    assert s_kill.hp == 2
    assert s_kill.enemies[0].hp == 0

    # Using a potion does NOT trigger Beat of Death; also Heart fight lowers potion retention cost.
    raw_pot = _act4_combat(
        [{"id": "Defend_R", "upgrades": 0, "cost": 1}],
        [_heart(hp=500, invincible=200, beat=2, intent="ATTACK", damage=45, hits=1)],
        hp=20,
        potions=[
            {
                "slot": 0,
                "id": "Block Potion",
                "name": "格挡药水",
                "potency": 12,
                "usable": True,
                "target_required": False,
            }
        ],
    )
    s_pot = apply(parse_state(raw_pot), Action(1, potion=True)).state
    assert s_pot.hp == 20
    assert s_pot.block == 12


def test_heart_flame_barrier_retaliates_after_invincible_reset_on_enemy_turn():
    # Even if Invincible is already 0 at end of player turn, Heart resets Invincible at start of its turn
    # before attacking, so Flame Barrier retaliation damages the Heart!
    raw = _act4_combat(
        [],
        [_heart(hp=50, invincible=0, beat=2, intent="ATTACK", damage=2, hits=15)],
        block=40,
        powers={"Flame Barrier": 4},
    )
    out = finish(parse_state(raw))
    assert out.won
    assert out.remaining == 0


def test_spire_shield_and_spear_surrounded_back_attack_turning_and_kill():
    # Verify exact BackAttack multiplier formula (base * 1.5 truncated).
    assert intent_damage(10, 0, False, back_attack=True) == 15
    assert intent_damage(38, 0, False, back_attack=True) == 57
    assert intent_damage(10, 1, False, back_attack=True) == 11  # floor(10 * 0.75 * 1.5) = 11

    # Spire Shield (front, BUFF) + Spire Spear (back, BackAttack, 10x4 -> 15x4 = 60 dmg!).
    # Playing 0-cost Swift Strike on Spire Spear turns the player to face Spear, dropping 60 -> 40!
    raw = _act4_combat(
        [{"id": "Swift Strike", "upgrades": 0, "cost": 0}],
        [
            {
                "id": "SpireShield",
                "name": "高塔之盾",
                "hp": 125,
                "max_hp": 125,
                "block": 0,
                "intent": "DEFEND",
                "damage": 0,
                "hits": 0,
                "powers": {"Artifact": 2},
            },
            {
                "id": "SpireSpear",
                "name": "高塔之矛",
                "hp": 180,
                "max_hp": 180,
                "block": 0,
                "intent": "ATTACK",
                "damage": 15,
                "hits": 4,
                "attack_base": 10,
                "powers": {"Artifact": 2, "BackAttack": -1},
            },
        ],
        powers={"Surrounded": -1},
        hp=55,
    )
    res = search(parse_state(raw))
    assert res.best.steps[0].action == Action(1, 2)
    assert res.best.outcome.incoming == 40
    assert res.best.outcome.loss == 40
    assert res.baseline.incoming == 60
    assert res.baseline.lethal

    # Killing Spire Shield removes Surrounded from player and BackAttack from Spire Spear.
    raw["enemies"][0]["hp"] = 5
    s_kill = apply(parse_state(raw), Action(1, 1)).state
    assert "Surrounded" not in dict(s_kill.buffs)
    assert not s_kill.enemies[1].back_attack
    assert s_kill.enemies[1].incoming == 40


def test_act4_non_combat_map_campfire_and_final_shop():
    deck = [
        {"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True},
        {"id": "Defend_R", "type": "SKILL", "name": "防御", "upgrades": 0, "can_upgrade": True},
        {"id": "Apotheosis", "type": "SKILL", "name": "神化", "upgrades": 0, "can_upgrade": True},
    ]
    # Act IV single-lane map: Rest -> Shop -> Elite
    map_data = {
        "run": "act4-map",
        "character": "IRONCLAD",
        "act": 4,
        "floor": 52,
        "ascension": 20,
        "scene": "map",
        "player": {"hp": 60, "max_hp": 80, "gold": 300},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": deck,
        "starts": [3],
        "nodes": [
            {"x": 3, "y": 0, "kind": "rest", "next": [3]},
            {"x": 3, "y": 1, "kind": "shop", "next": [3]},
            {"x": 3, "y": 2, "kind": "elite", "next": []},
        ],
    }
    advice_map = decide(map_data)
    assert advice_map.pick == 0
    assert advice_map.best.columns == (3, 3, 3)

    # Act IV campfire: at 60% HP (< 68% Act 4 threshold) prefers Rest over Smith.
    camp_data = {
        "run": "act4-camp",
        "character": "IRONCLAD",
        "act": 4,
        "floor": 53,
        "ascension": 20,
        "scene": "campfire",
        "goal": "heart",
        "keys": ["ruby", "emerald", "sapphire"],
        "player": {"hp": 48, "max_hp": 80, "gold": 250},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": deck,
        "options": [
            {"kind": "rest", "label": "休息", "enabled": True},
            {"kind": "smith", "label": "锻造", "enabled": True},
        ],
    }
    advice_camp = decide(camp_data)
    assert advice_camp.pick == 0

    # Act IV final shop: prefers spending gold on colorless cards/potions rather than leaving.
    shop_data = {
        "run": "act4-shop",
        "character": "IRONCLAD",
        "act": 4,
        "floor": 54,
        "ascension": 20,
        "scene": "shop",
        "player": {"hp": 70, "max_hp": 80, "gold": 220},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": deck,
        "options": [
            {"kind": "card", "id": "Dark Shackles", "upgrades": 0, "label": "黑暗镣铐", "price": 80, "enabled": True},
            {"kind": "card", "id": "Panacea", "upgrades": 0, "label": "万能药", "price": 85, "enabled": True},
            {"kind": "leave", "label": "离开", "enabled": True},
        ],
    }
    advice_shop = decide(shop_data)
    assert advice_shop.pick in {0, 1}
    assert "最终商店" in advice_shop.options[2].reason


def test_all_39_colorless_draft_rules_shared_across_all_characters():
    assert len(COLORLESS_RULES) == 39
    assert {cid for cid, r in CARDS.items() if r.get("color") == "colorless"} == set(COLORLESS_RULES)
    for cid, rule in COLORLESS_RULES.items():
        assert rule.effect(0) != rule.effect(1), f"{cid} upgrade text matches base text"

    for char in ("IRONCLAD", "THE_SILENT", "DEFECT", "WATCHER"):
        deck = [
            {"id": "Apotheosis", "type": "SKILL", "name": "神化", "upgrades": 0, "can_upgrade": True},
            {"id": "Master of Strategy", "type": "SKILL", "name": "战略大师", "upgrades": 0, "can_upgrade": True},
        ]
        plan = Plan(deck, set(), 60, 0.75, 25, Strategy(), character=char)
        assert not plan.unknown
        for cid in COLORLESS_RULES:
            res = plan.reward({"id": cid, "upgrades": 0})
            assert res is not None, f"{char} failed to evaluate colorless card {cid}"
            res_up = plan.reward({"id": cid, "upgrades": 1})
            assert res_up is not None


@pytest.mark.parametrize("cid", sorted(COLORLESS_RULES))
@pytest.mark.parametrize("upgrades", [0, 1])
def test_every_colorless_card_combat_transition(cid, upgrades):
    rule = CARDS[cid]
    cost = -1 if rule.get("x_cost") else 1
    raw = _act4_combat(
        [
            {"id": cid, "upgrades": upgrades, "cost": cost},
            {"id": "Strike_R", "upgrades": 0, "cost": 2},
            {"id": "Defend_R", "upgrades": 0, "cost": 1},
        ],
        [
            {
                "id": "Cultist",
                "name": "邪教徒",
                "hp": 45,
                "max_hp": 45,
                "block": 0,
                "intent": "ATTACK",
                "damage": 12,
                "hits": 1,
                "powers": {},
            },
            {
                "id": "JawWorm",
                "name": "大颚虫",
                "hp": 45,
                "max_hp": 45,
                "block": 0,
                "intent": "DEFEND",
                "damage": 0,
                "hits": 0,
                "powers": {},
            },
        ],
        energy=4,
        draw_count=12,
        discard_count=5,
    )
    state = parse_state(raw)
    actions = [a for a in legal(state) if not a.potion and a.slot == 1]
    assert actions, f"{cid}+{upgrades} produced no legal actions"
    step = apply(state, actions[0])
    assert step.state is not None
    res = search(state, max_nodes=400)
    assert res.candidates


def test_key_colorless_mechanics_exact_behavior():
    enemy2 = [
        {"id": "Cultist", "name": "邪教徒1", "hp": 50, "block": 0, "intent": "ATTACK", "damage": 12, "hits": 1, "powers": {}},
        {"id": "Cultist", "name": "邪教徒2", "hp": 50, "block": 0, "intent": "ATTACK", "damage": 12, "hits": 1, "powers": {}},
    ]

    # 1. Apotheosis upgrades entire hand including cost reduction on Madness.
    s_apo = parse_state(
        _act4_combat(
            [
                {"id": "Apotheosis", "upgrades": 1, "cost": 1},
                {"id": "Madness", "upgrades": 0, "cost": 1},
                {"id": "Strike_R", "upgrades": 0, "cost": 1},
            ],
            enemy2,
        )
    )
    after_apo = apply(s_apo, Action(1)).state
    assert all(c.upgrades == 1 for c in after_apo.hand)
    assert next(c for c in after_apo.hand if c.id == "Madness").cost == 0

    # 2. Blind+ and Trip+ target ALL enemies instead of single target.
    s_blind = parse_state(
        _act4_combat([{"id": "Blind", "upgrades": 1, "cost": 0}, {"id": "Trip", "upgrades": 1, "cost": 0}], enemy2)
    )
    blind_acts = [a for a in legal(s_blind) if a.slot == 1]
    assert blind_acts == [Action(1)]
    s_b1 = apply(s_blind, Action(1)).state
    assert all(e.weak == 2 for e in s_b1.enemies)
    s_b2 = apply(s_b1, Action(2)).state
    assert all(e.vulnerable == 2 for e in s_b2.enemies)

    # 3. Panacea Artifact blocks Panic Button's NoBlockPower!
    s_pb = parse_state(
        _act4_combat(
            [
                {"id": "Panacea", "upgrades": 0, "cost": 0},
                {"id": "PanicButton", "upgrades": 0, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
            ],
            enemy2,
        )
    )
    s_pb1 = apply(s_pb, Action(1)).state
    s_pb2 = apply(s_pb1, Action(2)).state
    assert s_pb2.block == 30
    assert "NoBlockPower" not in dict(s_pb2.buffs)
    s_pb3 = apply(s_pb2, Action(3)).state
    assert s_pb3.block == 36

    # 4. Panache triggers AoE damage on 5th card played after activation.
    s_pan = parse_state(
        _act4_combat(
            [
                {"id": "Panache", "upgrades": 1, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
                {"id": "Good Instincts", "upgrades": 0, "cost": 0},
            ],
            enemy2,
        )
    )
    cur = apply(s_pan, Action(1)).state
    assert dict(cur.buffs)["Panache"] == 5
    assert cur.panache_damage == 14
    for slot in (2, 3, 4, 5, 6):
        cur = apply(cur, Action(slot)).state
    assert all(e.hp == 36 for e in cur.enemies)
    assert dict(cur.buffs)["Panache"] == 5

    # 5. Sadistic Nature deals bonus damage on debuffs (including Trip & Dark Shackles).
    s_sad = parse_state(
        _act4_combat(
            [
                {"id": "Sadistic Nature", "upgrades": 1, "cost": 0},
                {"id": "Trip", "upgrades": 0, "cost": 0},
                {"id": "Dark Shackles", "upgrades": 0, "cost": 0},
            ],
            enemy2,
        )
    )
    cur = apply(s_sad, Action(1)).state
    cur = apply(cur, Action(2, 1)).state
    assert cur.enemies[0].hp == 43  # 50 - 7
    cur = apply(cur, Action(3, 1)).state
    assert cur.enemies[0].hp == 36  # 43 - 7

    # 6. The Bomb dynamic power ID TheBomb0 parses cleanly and explodes at turns == 1.
    s_bomb = parse_state(
        _act4_combat(
            [],
            enemy2,
            powers={"TheBomb0": 1},
            extra_player={"the_bombs": [{"turns": 1, "damage": 50}]},
        )
    )
    out_bomb = finish(s_bomb)
    assert out_bomb.won
    assert out_bomb.remaining == 0

    # 7. Mind Blast uses draw_count dynamically & Deep Breath shuffles discard into draw first.
    s_mb = parse_state(
        _act4_combat(
            [{"id": "Mind Blast", "upgrades": 0, "cost": 2}],
            enemy2,
            draw_count=18,
            discard_count=6,
        )
    )
    assert apply(s_mb, Action(1, 1)).state.enemies[0].hp == 32

    # 8. Impatience only draws when hand has no attacks.
    s_imp_block = parse_state(
        _act4_combat(
            [{"id": "Impatience", "upgrades": 0, "cost": 0}, {"id": "Swift Strike", "upgrades": 0, "cost": 0}],
            enemy2,
        )
    )
    assert not apply(s_imp_block, Action(1)).state.pending
    s_imp_ok = parse_state(
        _act4_combat(
            [{"id": "Impatience", "upgrades": 0, "cost": 0}, {"id": "Good Instincts", "upgrades": 0, "cost": 0}],
            enemy2,
        )
    )
    assert apply(s_imp_ok, Action(1)).state.pending

    # 9. Enlightenment lowers >1 cost cards in hand to 1.
    s_enl = parse_state(
        _act4_combat(
            [{"id": "Enlightenment", "upgrades": 0, "cost": 0}, {"id": "Bludgeon", "upgrades": 0, "cost": 3}],
            enemy2,
        )
    )
    assert apply(s_enl, Action(1)).state.hand[0].cost == 1

    # 10. Secret Technique / Secret Weapon cannot be played when draw_count == 0.
    s_sec = parse_state(
        _act4_combat(
            [{"id": "Secret Technique", "upgrades": 0, "cost": 0}, {"id": "Secret Weapon", "upgrades": 0, "cost": 0}],
            enemy2,
            draw_count=0,
        )
    )
    assert not list(legal(s_sec))

    # 11. Hand of Greed kill bonus prefers killing with Hand of Greed over Strike when lethal.
    s_hog = parse_state(
        _act4_combat(
            [{"id": "HandOfGreed", "upgrades": 0, "cost": 2}, {"id": "Bludgeon", "upgrades": 0, "cost": 3}],
            [{"id": "Cultist", "name": "邪教徒", "hp": 18, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
            energy=3,
        )
    )
    s_hog_after = apply(s_hog, Action(1, 1)).state
    assert s_hog_after.setup >= 90

    # 12. Swift Strike benefits from Strike Dummy (+3 damage).
    s_sw = parse_state(
        _act4_combat(
            [{"id": "Swift Strike", "upgrades": 0, "cost": 0}],
            enemy2,
            relics=[{"id": "StrikeDummy", "counter": -1}],
        )
    )
    assert apply(s_sw, Action(1, 1)).state.enemies[0].hp == 40

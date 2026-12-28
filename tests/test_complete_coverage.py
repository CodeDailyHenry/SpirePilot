"""Tests for 100% relic/potion coverage, Neow/WingedBoots routing, and F6 strategy sync."""

import socket

from spirepilot.builds import Strategy
from spirepilot.combat import Action, apply, legal, search
from spirepilot.model import RELICS, parse_state
from spirepilot.planning import SHOP_POTIONS, SHOP_RELICS, decide
from spirepilot.potions import POTIONS
from spirepilot.server import DecisionTCPServer, decode_frame, encode_frame


def _combat_with_potion(potion_id, potency, enemies, *, hp=60, block=0, hand=None, powers=None):
    return {
        "run": "cov-test",
        "character": "IRONCLAD",
        "act": 2,
        "floor": 24,
        "turn": 1,
        "ascension": 15,
        "player": {
            "hp": hp,
            "max_hp": 80,
            "energy": 3,
            "block": block,
            "powers": powers or {},
        },
        "relics": [{"id": "Burning Blood", "counter": -1}, {"id": "PrismaticShard", "counter": -1}],
        "draw_count": 10,
        "discard_count": 5,
        "potions": [
            {
                "slot": 0,
                "id": potion_id,
                "name": POTIONS[potion_id].name,
                "potency": potency,
                "usable": True,
                "target_required": POTIONS[potion_id].target == "one",
            }
        ],
        "hand": hand if hand is not None else [{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        "enemies": enemies,
    }


def test_remaining_active_potions_and_smoke_bomb_rules():
    cultist = [
        {"id": "Cultist", "name": "邪教徒", "hp": 50, "block": 0, "intent": "ATTACK", "damage": 10, "hits": 1, "powers": {}}
    ]
    boss = [
        {"id": "Champ", "name": "第一勇士", "hp": 420, "block": 0, "intent": "ATTACK", "damage": 40, "hits": 1, "powers": {}}
    ]

    # 1. CultistPotion grants Ritual buff (accepted by parse_state as well).
    s_cult = apply(parse_state(_combat_with_potion("CultistPotion", 1, boss)), Action(1, potion=True)).state
    assert dict(s_cult.buffs)["Ritual"] == 1
    # Existing Ritual power on player parses cleanly.
    assert parse_state(_combat_with_potion("CultistPotion", 1, cultist, powers={"Ritual": 1})) is not None

    # 2. DuplicationPotion doubles the next card played.
    s_dup = parse_state(
        _combat_with_potion(
            "DuplicationPotion",
            1,
            cultist,
            hand=[{"id": "Strike_R", "upgrades": 0, "cost": 1}],
        )
    )
    s_dup1 = apply(s_dup, Action(1, potion=True)).state
    assert dict(s_dup1.buffs)["DuplicationPower"] == 1
    s_dup2 = apply(s_dup1, Action(1, 1)).state
    assert s_dup2.enemies[0].hp == 38  # 50 - 6*2

    # 3. DistilledChaos, ElixirPotion, EntropicBrew, LiquidMemories all transition cleanly to pending info.
    for pid, pot in (
        ("DistilledChaos", 3),
        ("ElixirPotion", 0),
        ("EntropicBrew", 0),
        ("LiquidMemories", 1),
    ):
        st = apply(parse_state(_combat_with_potion(pid, pot, cultist)), Action(1, potion=True)).state
        assert st.pending, f"{pid} should trigger pending recalc"

    # 4. SmokeBomb: blocked in Boss fights and while Surrounded, saves life in lethal non-Boss fights,
    #    and is NOT recommended in survivable fights.
    s_sb_boss = parse_state(_combat_with_potion("SmokeBomb", 0, boss, hp=5))
    assert not any(a.potion for a in legal(s_sb_boss))

    s_sb_surr = parse_state(_combat_with_potion("SmokeBomb", 0, cultist, hp=5, powers={"Surrounded": -1}))
    assert not any(a.potion for a in legal(s_sb_surr))

    lethal_elite = [
        {"id": "GremlinNob", "name": "地精大块头", "hp": 100, "block": 0, "intent": "ATTACK", "damage": 45, "hits": 1, "powers": {}}
    ]
    res_lethal = search(
        parse_state(
            _combat_with_potion(
                "SmokeBomb", 0, lethal_elite, hp=10, hand=[{"id": "Strike_R", "upgrades": 0, "cost": 1}]
            )
        )
    )
    assert res_lethal.best.steps[0].action.potion
    assert not res_lethal.best.outcome.lethal
    assert not res_lethal.best.outcome.won

    res_safe = search(
        parse_state(
            _combat_with_potion(
                "SmokeBomb", 0, cultist, hp=50, hand=[{"id": "Defend_R", "upgrades": 0, "cost": 1}]
            )
        )
    )
    assert not any(s.action.potion for s in res_safe.best.steps)


def test_all_shop_relics_and_potions_and_combat_relics_coverage():
    assert len(RELICS) == 180
    assert "PrismaticShard" in RELICS
    assert "Red Circlet" in RELICS
    assert len(SHOP_RELICS) == 127
    assert len(SHOP_POTIONS) == 42
    assert len(POTIONS) == 41

    deck = [{"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True}]
    shop_base = {
        "run": "shop-cov",
        "character": "IRONCLAD",
        "act": 2,
        "floor": 20,
        "ascension": 10,
        "scene": "shop",
        "player": {"hp": 60, "max_hp": 80, "gold": 9999},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": deck,
        "options": [
            {"kind": "relic", "id": rid, "label": rid, "price": 150, "enabled": True}
            for rid in sorted(SHOP_RELICS)
        ]
        + [{"kind": "leave", "label": "离开", "enabled": True}],
    }
    adv_relics = decide(shop_base)
    assert not adv_relics.partial
    assert adv_relics.pick is not None

    shop_pot = dict(shop_base)
    shop_pot["options"] = [
        {"kind": "potion", "id": pid, "label": pid, "price": 50, "enabled": True}
        for pid in sorted(SHOP_POTIONS)
    ] + [{"kind": "leave", "label": "离开", "enabled": True}]
    adv_pots = decide(shop_pot)
    assert not adv_pots.partial
    assert adv_pots.pick is not None


def test_neows_blessing_snipe_elite_routing():
    deck = [{"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True}]
    # Left lane (col 0): fight -> fight -> fight (3 fights, no elite).
    # Right lane (col 2): fight -> rest -> elite (2 fights/elites total -> Neow 3 charges snipes elite at 1 HP!).
    data = {
        "run": "neow-route",
        "character": "IRONCLAD",
        "act": 1,
        "floor": 1,
        "ascension": 15,
        "scene": "map",
        "player": {"hp": 30, "max_hp": 80, "gold": 99},
        "relics": [
            {"id": "Burning Blood", "counter": -1},
            {"id": "NeowsBlessing", "counter": 3},
        ],
        "deck": deck,
        "starts": [0, 2],
        "nodes": [
            {"x": 0, "y": 0, "kind": "fight", "next": [0]},
            {"x": 2, "y": 0, "kind": "fight", "next": [2]},
            {"x": 0, "y": 1, "kind": "fight", "next": [0]},
            {"x": 2, "y": 1, "kind": "rest", "next": [2]},
            {"x": 0, "y": 2, "kind": "fight", "next": []},
            {"x": 2, "y": 2, "kind": "elite", "next": []},
        ],
    }
    adv = decide(data)
    assert adv.pick == 1
    assert "涅奥的悲恸" in adv.best.reason
    assert "稳定狙击精英" in adv.best.reason

    # If path passes through an event before the elite, note warns about unknown event fights.
    data["nodes"][3]["kind"] = "event"
    adv_ev = decide(data)
    assert adv_ev.pick == 1
    assert "问号房可能触发战斗" in adv_ev.best.reason


def test_winged_greaves_flight_routing_and_flight_starts():
    deck = [
        {"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True},
        {"id": "Bash", "type": "ATTACK", "name": "痛击", "upgrades": 1, "can_upgrade": False},
        {"id": "Shrug It Off", "type": "SKILL", "name": "耸肩无视", "upgrades": 0, "can_upgrade": True},
        {"id": "Flame Barrier", "type": "SKILL", "name": "火焰屏障", "upgrades": 0, "can_upgrade": True},
    ]
    # Low HP (25/80): normal start col 0 leads into elite (-14 penalty), while flying to col 4 reaches rest (+15)!
    data = {
        "run": "wings-route",
        "character": "IRONCLAD",
        "act": 2,
        "floor": 20,
        "ascension": 15,
        "scene": "map",
        "player": {"hp": 25, "max_hp": 80, "gold": 50},
        "relics": [
            {"id": "Burning Blood", "counter": -1},
            {"id": "WingedGreaves", "counter": 2},
        ],
        "deck": deck,
        "starts": [0, 4],
        "flight_starts": [4],
        "nodes": [
            {"x": 0, "y": 3, "kind": "elite", "next": [0]},
            {"x": 4, "y": 3, "kind": "rest", "next": [4]},
            {"x": 0, "y": 4, "kind": "fight", "next": []},
            {"x": 4, "y": 4, "kind": "chest", "next": []},
        ],
    }
    adv = decide(data)
    assert adv.pick == 1
    assert "飞行" in adv.best.label
    assert "羽翼之靴剩余 2 次飞行跳线" in adv.note


def test_tcp_v2_strategy_event_broadcast_for_ingame_f6():
    events = []
    server = DecisionTCPServer(("127.0.0.1", 0), on_event=events.append).start_background()
    port = server.server_address[1]
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
            sock.sendall(
                encode_frame({"type": "hello", "protocol": 2, "session": "f6-test", "client": "test"})
            )
            ack = decode_frame(sock)
            assert ack["type"] == "hello_ack"
            assert ack["capabilities"]["execution_hotkeys"]["cycle_strategy"] == "F6"

            sock.sendall(encode_frame({"type": "set_strategy", "mode": "lock", "focus": "exhaust"}))
            sack = decode_frame(sock)
            assert sack["type"] == "strategy_ack"
            assert sack["mode"] == "lock"
            assert sack["focus"] == "exhaust"
            assert sack["strategy_rev"] == 1
    finally:
        server.stop_background()

    strat_events = [e for e in events if e.get("type") == "strategy"]
    assert len(strat_events) == 1
    assert Strategy(strat_events[0]["mode"], strat_events[0]["focus"]) == Strategy("lock", "exhaust")


def test_empty_orb_slot_null_id_and_empty_potion_slot_regression():
    """Reproduce Defect Turn-1 screenshot: EmptyOrbSlot() has ID=null in vanilla StS."""
    raw = {
        "run": "defect-null-orb",
        "character": "DEFECT",
        "act": 1,
        "floor": 1,
        "turn": 1,
        "ascension": 0,
        "player": {"hp": 75, "max_hp": 75, "energy": 3, "block": 0, "powers": {}},
        "relics": [
            {"id": "Cracked Core", "counter": -1},
            {"id": "NeowsBlessing", "counter": 2},
        ],
        "orb_slots": 3,
        "orbs": [
            {"id": "Lightning", "evoke": 8, "passive": 3},
            {"id": None, "evoke": 0, "passive": 0},
            {"id": "", "evoke": 0, "passive": 0},
            {"id": "Empty", "evoke": 0, "passive": 0},
        ],
        "potions": [
            {"slot": 0, "id": None, "name": "", "potency": 0, "usable": False, "target_required": False},
            {"slot": 1, "id": "Potion Slot", "name": "空槽", "potency": 0, "usable": False, "target_required": False},
        ],
        "hand": [
            {"id": "Strike_B", "upgrades": 0, "cost": 1},
            {"id": "Defend_B", "upgrades": 0, "cost": 1},
        ],
        "enemies": [
            {
                "id": "Cultist",
                "name": "邪教徒",
                "hp": 1,
                "block": 0,
                "intent": "BUFF",
                "damage": 0,
                "hits": 0,
                "powers": {},
            }
        ],
    }
    state = parse_state(raw)
    assert state.orb_slots == 3
    assert len(state.orbs) == 1
    assert state.orbs[0].kind == "Lightning"
    assert state.potions == ()
    res = search(state)
    assert res.best.outcome.won


def test_power_amount_edge_cases_and_long_event_label():
    """Verify Stasis(-1), Malleable(-1), Shackled(-5), X-cost(-1), and >128-char labels."""
    combat = {
        "run": "edge-cases",
        "character": "IRONCLAD",
        "act": 2,
        "floor": 33,
        "turn": 2,
        "ascension": 15,
        "player": {"hp": 60, "max_hp": 80, "energy": 3, "block": 0, "powers": {}},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "hand": [
            {"id": "Whirlwind", "upgrades": 0, "cost": -1},
            {"id": "Strike_R", "upgrades": 0, "cost": 1},
        ],
        "enemies": [
            {
                "id": "BronzeOrb",
                "name": "青铜圆球",
                "hp": 54,
                "block": 0,
                "intent": "ATTACK",
                "damage": 8,
                "hits": 1,
                "powers": {"Stasis": -1, "Malleable": -1, "Shackled": -5},
            }
        ],
    }
    state = parse_state(combat)
    assert state.hand[0].id == "Whirlwind"
    assert state.hand[0].cost == -1
    assert state.enemies[0].id == "BronzeOrb"

    long_label = "【选项】" + "这是一段非常长的中文事件描述文本用于验证超过一百二十八字符时不会误报文本异常" * 4
    assert len(long_label) > 128
    event = {
        "run": "edge-cases",
        "character": "IRONCLAD",
        "act": 1,
        "floor": 5,
        "ascension": 0,
        "scene": "event",
        "event": "BigFish",
        "player": {"hp": 40, "max_hp": 80, "gold": 99},
        "relics": [{"id": "Burning Blood", "counter": -1}],
        "deck": [{"id": "Strike_R", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True}],
        "options": [
            {"kind": "heal", "label": long_label, "enabled": True},
            {"kind": "max_hp", "label": "甜甜圈", "enabled": True},
            {"kind": "relic_curse", "label": "盒子", "enabled": True},
        ],
    }
    adv = decide(event)
    assert adv.pick == 0


def test_tcp_v2_run_change_resets_strategy_in_stale_notice():
    server = DecisionTCPServer(("127.0.0.1", 0)).start_background()
    port = server.server_address[1]
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
            sock.sendall(encode_frame({"type": "hello", "protocol": 2, "session": "run-reset", "client": "test"}))
            assert decode_frame(sock)["type"] == "hello_ack"
            sock.sendall(encode_frame({"type": "set_strategy", "mode": "lock", "focus": "frost"}))
            sack = decode_frame(sock)
            assert sack["strategy_rev"] == 1

            base_state = {
                "run": "run-A",
                "character": "DEFECT",
                "act": 1,
                "floor": 1,
                "turn": 1,
                "ascension": 0,
                "player": {"hp": 75, "max_hp": 75, "energy": 3, "block": 0, "powers": {}},
                "relics": [{"id": "Cracked Core", "counter": -1}],
                "hand": [{"id": "Strike_B", "upgrades": 0, "cost": 1}],
                "enemies": [{"id": "Cultist", "name": "邪教徒", "hp": 1, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {}}],
            }
            sock.sendall(encode_frame({"type": "decision_request", "run": "run-A", "version": 1, "decision_id": "c-1", "strategy_rev": 1, "state": base_state}))
            resp1 = decode_frame(sock)
            assert resp1["type"] == "decision_response"

            next_state = dict(base_state, run="run-B")
            sock.sendall(encode_frame({"type": "decision_request", "run": "run-B", "version": 2, "decision_id": "c-2", "strategy_rev": 1, "state": next_state}))
            stale = decode_frame(sock)
            assert stale["type"] == "decision_stale"
            assert stale["strategy_rev"] == 2
            assert stale["mode"] == "auto"
            assert stale["focus"] is None
    finally:
        server.stop_background()


def test_non_lethal_end_turn_with_pending_potion_is_executable():
    """Holding GamblersBrew/SkillPotion must NOT stall END_TURN when non-lethal."""
    from spirepilot.decision import evaluate

    raw = {
        "run": "end-turn-stall-regression",
        "character": "DEFECT",
        "act": 1,
        "floor": 4,
        "turn": 1,
        "ascension": 0,
        "player": {"hp": 75, "max_hp": 75, "energy": 0, "block": 0, "powers": {}},
        "relics": [{"id": "Cracked Core", "counter": -1}],
        "potions": [
            {
                "slot": 0,
                "id": "GamblersBrew",
                "name": "赌徒特酿",
                "potency": 0,
                "usable": True,
                "target_required": False,
            },
            {
                "slot": 1,
                "id": "SkillPotion",
                "name": "技能药水",
                "potency": 1,
                "usable": True,
                "target_required": False,
            },
        ],
        "hand": [{"id": "Defend_B", "cost": 1, "upgrades": 0}],
        "enemies": [
            {
                "id": "SpikeSlime_L",
                "name": "尖刺史莱姆（大）",
                "hp": 39,
                "block": 0,
                "intent": "ATTACK",
                "damage": 16,
                "hits": 1,
                "powers": {},
            }
        ],
    }
    dec = evaluate(raw, decision_id="combat-75")
    assert dec.status == "ok"
    assert dec.best is not None
    assert dec.best.kind == "END_TURN"
    assert dec.best.executable is True


def test_forced_grid_remove_and_spire_heart_event_never_stall():
    """Forced remove with all-keep cards and SpireHeart cutscene both produce executable picks."""
    from spirepilot.decision import evaluate

    keep_deck = [
        {"id": "Defragment", "type": "POWER", "name": "碎片整理", "upgrades": 1, "can_upgrade": False},
        {"id": "Glacier", "type": "SKILL", "name": "冰川", "upgrades": 1, "can_upgrade": False},
    ]
    forced_remove = {
        "run": "forced-rm",
        "character": "DEFECT",
        "act": 2,
        "floor": 20,
        "ascension": 0,
        "scene": "remove",
        "can_cancel": False,
        "player": {"hp": 60, "max_hp": 75, "gold": 100},
        "relics": [{"id": "Cracked Core", "counter": -1}],
        "deck": keep_deck,
        "options": [
            dict(c, kind="target", label=c["name"], enabled=True) for c in keep_deck
        ],
    }
    dec_rm = evaluate(forced_remove, decision_id="rm-1")
    assert dec_rm.status == "ok"
    assert dec_rm.best is not None and dec_rm.best.executable is True

    heart_ev = {
        "run": "heart-ev",
        "character": "DEFECT",
        "act": 3,
        "floor": 51,
        "ascension": 0,
        "scene": "event",
        "event": "SpireHeart",
        "player": {"hp": 60, "max_hp": 75, "gold": 100},
        "relics": [{"id": "Cracked Core", "counter": -1}],
        "deck": keep_deck,
        "options": [{"kind": "continue", "label": "继续", "enabled": True}],
    }
    dec_ev = evaluate(heart_ev, decision_id="ev-heart")
    assert dec_ev.status == "ok"
    assert dec_ev.best is not None and dec_ev.best.executable is True

    # Single-button "leave" event epilogue must also be executable instead of no_advice.
    single_leave = dict(
        heart_ev,
        event="PurificationShrine",
        options=[{"kind": "leave", "label": "离开", "enabled": True}],
    )
    dec_leave = evaluate(single_leave, decision_id="ev-leave")
    assert dec_leave.status == "ok"
    assert dec_leave.best is not None and dec_leave.best.executable is True


def test_draft_calibration_dynamic_skip_and_no_starter_false_synergy():
    """Verify balanced 4-character draft baseline, dynamic deck-bloat skip, and no false Zap/Eruption synergy."""
    from spirepilot.builds import CHARACTER_RULES, Plan

    # 1. All 4 characters stay calibrated near Ironclad's ~51 baseline.
    for ch, rules in CHARACTER_RULES.items():
        vals = [r.value for r in rules.values() if "starter" not in r.roles]
        avg = sum(vals) / len(vals)
        assert 48.0 <= avg <= 54.0, f"{ch} baseline avg drifted: {avg}"

    # 2. Defect starter deck (Zap only, 0 powers) must NOT grant power_payoff synergy to Amplify/Heatsinks.
    defect_starter = (
        [{"id": "Strike_B", "type": "ATTACK", "name": "打击", "upgrades": 0, "can_upgrade": True}] * 4
        + [{"id": "Defend_B", "type": "SKILL", "name": "防御", "upgrades": 0, "can_upgrade": True}] * 4
        + [
            {"id": "Zap", "type": "SKILL", "name": "电击", "upgrades": 0, "can_upgrade": True},
            {"id": "Dualcast", "type": "SKILL", "name": "双重释放", "upgrades": 0, "can_upgrade": True},
        ]
    )
    p0 = Plan(defect_starter, {"Cracked Core"}, 75, 1.0, 1, Strategy(), "DEFECT")
    amp_score, amp_reason = p0.reward({"id": "Amplify", "upgrades": 0})
    assert amp_score < p0.skip()[0]
    assert "尚无能力牌" in amp_reason

    # 3. Thick Defect deck (20 cards, gaps filled) skips mediocre filler but still takes top core (Defragment).
    thick_defect = defect_starter + [
        {"id": "Defragment", "type": "POWER", "name": "碎片整理", "upgrades": 0, "can_upgrade": True},
        {"id": "Glacier", "type": "SKILL", "name": "冰川", "upgrades": 0, "can_upgrade": True},
        {"id": "Doom and Gloom", "type": "ATTACK", "name": "愁云惨淡", "upgrades": 0, "can_upgrade": True},
        {"id": "Ball Lightning", "type": "ATTACK", "name": "球状闪电", "upgrades": 0, "can_upgrade": True},
        {"id": "Coolheaded", "type": "SKILL", "name": "冷静头脑", "upgrades": 0, "can_upgrade": True},
        {"id": "Hologram", "type": "SKILL", "name": "全息影像", "upgrades": 0, "can_upgrade": True},
        {"id": "Cold Snap", "type": "ATTACK", "name": "寒流", "upgrades": 0, "can_upgrade": True},
        {"id": "Auto Shields", "type": "SKILL", "name": "自动护盾", "upgrades": 0, "can_upgrade": True},
        {"id": "Sweeping Beam", "type": "ATTACK", "name": "扫荡射线", "upgrades": 0, "can_upgrade": True},
        {"id": "Leap", "type": "SKILL", "name": "飞跃", "upgrades": 0, "can_upgrade": True},
    ]
    reward_mediocre = {
        "run": "thick-skip",
        "character": "DEFECT",
        "act": 1,
        "floor": 10,
        "ascension": 0,
        "scene": "card_reward",
        "player": {"hp": 70, "max_hp": 75, "gold": 100},
        "relics": [{"id": "Cracked Core", "counter": -1}],
        "deck": thick_defect,
        "options": [
            {"kind": "card", "id": "Rebound", "label": "弹回", "upgrades": 0, "enabled": True},
            {"kind": "card", "id": "Melter", "label": "熔化", "upgrades": 0, "enabled": True},
            {"kind": "card", "id": "Aggregate", "label": "汇集", "upgrades": 0, "enabled": True},
            {"kind": "skip", "label": "跳过", "enabled": True},
        ],
    }
    adv_skip = decide(reward_mediocre)
    assert adv_skip.best.label == "跳过"
    assert "已有 20 张" in adv_skip.best.reason

    reward_core = dict(
        reward_mediocre,
        options=[
            {"kind": "card", "id": "Rebound", "label": "弹回", "upgrades": 0, "enabled": True},
            {"kind": "card", "id": "Biased Cognition", "label": "偏差认知", "upgrades": 0, "enabled": True},
            {"kind": "skip", "label": "跳过", "enabled": True},
        ],
    )
    assert decide(reward_core).best.label == "偏差认知"


def test_dualcast_lightning_multi_enemy_is_recommended_and_executable():
    """Reproduce floor-11 dual FungiBeast screenshot: Dualcast Lightning(9/4) must play & recalc instead of stalling."""
    from spirepilot.decision import evaluate

    raw = {
        "run": "dualcast-fungi",
        "character": "DEFECT",
        "act": 1,
        "floor": 11,
        "turn": 2,
        "ascension": 0,
        "player": {
            "hp": 45,
            "max_hp": 75,
            "energy": 2,
            "block": 5,
            "powers": {"Strength": 1, "Focus": 1},
        },
        "relics": [{"id": "Cracked Core", "counter": -1}, {"id": "Anchor", "counter": -1}],
        "orb_slots": 3,
        "orbs": [
            {"id": "Lightning", "evoke": 9, "passive": 4},
            {"id": "Dark", "evoke": 13, "passive": 7},
        ],
        "potions": [
            {"slot": 0, "id": "GamblersBrew", "name": "赌徒特酿", "potency": 0, "usable": True, "target_required": False},
            {"slot": 2, "id": "SkillPotion", "name": "技能药水", "potency": 1, "usable": True, "target_required": False},
        ],
        "hand": [
            {"id": "Defend_B", "upgrades": 0, "cost": 1},
            {"id": "Dualcast", "upgrades": 0, "cost": 1},
            {"id": "Defend_B", "upgrades": 0, "cost": 1},
        ],
        "enemies": [
            {"id": "FungiBeast", "name": "真菌兽", "hp": 8, "block": 0, "intent": "ATTACK", "damage": 4, "hits": 1, "powers": {"Weakened": 1, "Spore Cloud": 2}},
            {"id": "FungiBeast", "name": "真菌兽", "hp": 11, "block": 0, "intent": "BUFF", "damage": 0, "hits": 0, "powers": {"Spore Cloud": 2}},
        ],
    }
    dec = evaluate(raw, decision_id="combat-371")
    assert dec.status == "ok"
    assert dec.best is not None
    assert dec.best.kind == "PLAY_CARD"
    assert "双重释放" in dec.best.step_text
    assert dec.best.executable is True

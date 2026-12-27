"""PR 1 regression tests: headless decision entry, route readiness, and action log."""

import ast
import json
from pathlib import Path

import pytest

from spirepilot.builds import Strategy
from spirepilot.combat import search
from spirepilot.decision import LegalAction, evaluate
from spirepilot.model import parse_state
from spirepilot.planning import decide
from spirepilot.sync import History

EXAMPLES = Path(__file__).parents[1] / "examples"
ALL_EXAMPLES = sorted(EXAMPLES.glob("*.json"))


def test_decision_module_has_no_ui_socket_or_db_dependencies():
    source = (Path(__file__).parents[1] / "spirepilot/decision.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"PySide6", "socket", "sqlite3"})


@pytest.mark.parametrize("path", ALL_EXAMPLES, ids=lambda p: p.name)
def test_all_13_examples_match_direct_engines(path):
    assert len(ALL_EXAMPLES) >= 13
    raw = json.loads(path.read_text(encoding="utf-8"))
    dec = evaluate(raw, decision_id=f"ex-{path.stem}", strategy_rev=1)
    assert dec.status == "ok" and dec.best is not None
    assert dec.decision_id == f"ex-{path.stem}" and dec.strategy_rev == 1
    wire = dec.to_wire()
    assert wire["decision_id"] == f"ex-{path.stem}"
    assert wire["ranked"][0]["action_id"] == dec.best.action_id

    if raw.get("scene", "combat") == "combat":
        direct = search(parse_state(raw))
        assert dec.raw_combat.candidates == direct.candidates
        assert dec.raw_combat.baseline == direct.baseline
        assert (
            dec.raw_combat.nodes,
            dec.raw_combat.complete,
            dec.raw_combat.conditional,
            dec.raw_combat.truncated,
            dec.raw_combat.ignored_potions,
        ) == (
            direct.nodes,
            direct.complete,
            direct.conditional,
            direct.truncated,
            direct.ignored_potions,
        )
        if direct.best.steps:
            first = direct.best.steps[0]
            expected_kind = "USE_POTION" if first.action.potion else "PLAY_CARD"
            assert dec.best.kind == expected_kind
            assert dec.best.preview["enemy_hp_after_plan"] == direct.best.outcome.remaining
            assert dec.best.preview["loss"] == direct.best.outcome.loss
        else:
            assert dec.best.kind == "END_TURN"
    else:
        direct = decide(raw)
        assert dec.raw_advice == direct
        assert dec.best.option_index == direct.pick
        assert [o.label for o in dec.raw_advice.options] == [
            o["label"] for o in raw["options"]
        ] if raw["scene"] != "map" else True


def test_combat_empty_steps_is_end_turn_never_confused_with_no_advice(sample):
    sample["player"]["energy"] = 0
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    dec = evaluate(sample, decision_id="c-empty")
    assert dec.status == "ok"
    assert dec.best is not None and dec.best.kind == "END_TURN"
    assert dec.best.executable

    # Unsupported enemy/card must produce status="unsupported" with empty ranked, never END_TURN.
    sample["hand"] = [dict(id="ModdedUnknownCard", cost=1, upgrades=0)]
    bad = evaluate(sample, decision_id="c-bad")
    assert bad.status == "unsupported" and bad.ranked == () and bad.best is None

    # Unknown non-combat event must produce status="no_advice", never END_TURN.
    ev = json.loads((EXAMPLES / "event.json").read_text(encoding="utf-8"))
    ev["event"] = "UnknownModEvent"
    no_adv = evaluate(ev, decision_id="ev-unknown")
    assert no_adv.status == "no_advice" and no_adv.ranked == () and no_adv.best is None


def test_partial_unknown_option_recommends_known_but_blocks_auto_execution():
    raw = json.loads((EXAMPLES / "card_reward_v69.json").read_text(encoding="utf-8"))
    raw["options"][0].update(id="UnknownModCard", label="陌生牌")
    dec = evaluate(raw, decision_id="v69-partial")
    assert dec.status == "ok" and dec.coverage == "partial"
    assert dec.best is not None and dec.best.option_index == 1
    assert not dec.best.executable
    assert [o.label for o in dec.raw_advice.options][0] == "陌生牌"


def test_ties_and_strategy_rev_switching():
    raw = json.loads((EXAMPLES / "card_reward_v69.json").read_text(encoding="utf-8"))
    default = evaluate(raw, Strategy(), decision_id="v69", strategy_rev=1)
    locked = evaluate(
        raw, Strategy("lock", "strength"), decision_id="v69", strategy_rev=2
    )
    assert default.best.option_index == 1
    assert locked.best.option_index == 2
    assert locked.strategy_rev == 2 and default.strategy_rev == 1

    # Duplicate identical cards create a tie with both marked tied=True.
    raw["options"] = [raw["options"][1], dict(raw["options"][1]), raw["options"][-1]]
    tied = evaluate(raw, decision_id="v69-tie")
    assert len(tied.raw_advice.tied) == 2
    assert tied.ranked[0].tied and tied.ranked[1].tied


def test_pending_info_first_step_is_executable_while_opaque_is_not(targets):
    fungi = json.loads((EXAMPLES / "fungi_beast.json").read_text(encoding="utf-8"))
    dec = evaluate(fungi, decision_id="fungi-1")
    assert dec.status == "ok" and dec.best.kind == "PLAY_CARD"
    assert dec.best.executable and dec.best.coverage == "pending"

    targets["hand"] = [dict(id="Sword Boomerang", cost=1, upgrades=0)]
    opaque = evaluate(targets, decision_id="opaque-1")
    assert opaque.status == "ok"
    assert not opaque.best.executable


def test_legal_actions_catalog_binding(sample):
    raw = json.loads((EXAMPLES / "uppercut_v64.json").read_text(encoding="utf-8"))
    catalog = [
        LegalAction("a-uppercut", "PLAY_CARD", slot=5, target=1, source_ref="uuid-5"),
        LegalAction("a-strike", "PLAY_CARD", slot=2, target=1, source_ref="uuid-2"),
        LegalAction("a-end", "END_TURN"),
    ]
    dec = evaluate(raw, decision_id="v64-cat", legal_actions=catalog)
    assert dec.best.action_id == "a-uppercut" and dec.best.executable
    assert dec.best.preview["damage"] == 22
    assert dec.best.preview["first_damage"] == 13
    assert dec.best.preview["enemy_hp_after_plan"] == 29

    # Missing action in catalog must not claim executable=True.
    dec_missing = evaluate(raw, decision_id="v64-miss", legal_actions=[catalog[-1]])
    assert not dec_missing.best.executable


def test_map_routing_reacts_to_deck_readiness_and_potions():
    raw = json.loads((EXAMPLES / "map.json").read_text(encoding="utf-8"))
    mix = json.loads((EXAMPLES / "build_mix.json").read_text(encoding="utf-8"))

    # At 43/88 (<50%), both starter and strong decks choose campfire (col 2, option 0).
    raw["player"]["hp"] = 43
    assert evaluate(raw).best.option_index == 0
    strong_low = dict(raw, deck=mix["deck"])
    assert evaluate(strong_low).best.option_index == 0

    # At 44/88 (50%), starter deck lacks early attack/defense so prefers campfire over immediate elite,
    # whereas the strength-combo deck is ready to fight the elite (col 5, option 1).
    raw["player"]["hp"] = 44
    starter_mid = evaluate(raw)
    assert starter_mid.best.option_index == 0
    assert "精英" in starter_mid.raw_advice.options[1].reason

    strong_mid = evaluate(dict(raw, deck=mix["deck"]))
    assert strong_mid.best.option_index == 1


def test_history_actions_table_records_events(tmp_path):
    with History(tmp_path / "events.sqlite3") as history:
        history.log_action(
            recorded_ms=1700000000000,
            session="s1",
            run="r1",
            version=17,
            decision_id="combat-17",
            strategy_rev=2,
            engine="rules",
            action_id="a7",
            actor="f9",
            status="submitted",
            next_version=18,
            reason="上勾拳 → 1 号 邪教徒",
            payload={"slot": 5, "target": 1},
        )
        rows = history.recent_actions()
        assert len(rows) == 1
        assert rows[0][5] == "combat-17" and rows[0][8] == "a7" and rows[0][10] == "submitted"

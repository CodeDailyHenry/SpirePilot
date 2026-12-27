import json
import os
import socket
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel, QFrame

from spirepilot.sync import History
from spirepilot.window import Window


def content(window):
    return " ".join(
        label.text() for label in window.findChildren(QLabel) if label.isVisible()
    )


def wait_for(window, text):
    for _ in range(150):
        QApplication.processEvents()
        if text in content(window):
            return
        time.sleep(0.01)
    pytest.fail(f"{text} not in {content(window)}")


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    with History(tmp_path / "ui.sqlite3") as history:
        ui = Window(history, address=("127.0.0.1", 0))
        ui.show()
        yield ui
        ui.close()
        app.processEvents()


def test_sample_modes_and_topmost(window):
    window.modes[1].click()
    wait_for(window, "84 伤害")
    window.picker.setCurrentIndex(1)
    wait_for(window, "2 号 绿虱子")
    window.pin.click()
    assert window.pin.isChecked()
    window.modes[2].click()
    wait_for(window, "暂无回放")
    assert window.history.recent() == []


def send(window, seq, phase, data=None):
    msg = dict(
        schema=1,
        seq=seq,
        version=seq,
        session="local",
        sent_ms=int(time.time() * 1000),
        phase=phase,
        state=data,
    )
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.sendto(json.dumps(msg).encode(), window.sock.getsockname())


def test_uppercut_then_unresolved_random_action(window, targets):
    send(window, 1, "ready", choice("uppercut_v64"))
    wait_for(window, "13 伤害")
    text = content(window)
    assert "手牌 5" in text and "9 伤害" in text and "29 点生命" in text
    targets["hand"] = [dict(id="Sword Boomerang", upgrades=0, cost=1)]
    send(window, 2, "ready", targets)
    wait_for(window, "先核对待结算选项")
    assert "随机攻击" in content(window) and "上勾拳" not in content(window)


def test_live_invalidation_and_offline_replay(window, sample):
    send(window, 1, "ready", sample)
    wait_for(window, "84 伤害")
    send(window, 2, "busy")
    wait_for(window, "结算中")
    assert "84 伤害" not in content(window)
    window.modes[2].click()
    wait_for(window, "84 伤害")
    assert len(window.history.recent()) == 1
    window.modes[0].click()
    sample["hand"][0]["id"] = "Unknown"
    send(window, 3, "ready", sample)
    wait_for(window, "暂未支持手牌")
    assert "84 伤害" not in content(window)


def test_short_busy_keeps_board_and_scroll_without_prompt(window, sample, targets):
    window.resize(480, 430)
    send(window, 1, "ready", sample)
    wait_for(window, "84 伤害")
    pane = window.scroll.widget()
    hand = next(q for q in pane.findChildren(QLabel) if "当前手牌" in q.text())
    hand_y = hand.y()
    bar = window.scroll.verticalScrollBar()
    bar.setValue(65)
    previous_y = bar.value()
    assert previous_y > 0
    send(window, 2, "busy")
    window.tick()
    QApplication.processEvents()
    assert window.scroll.widget() is pane
    assert bar.value() == previous_y
    assert hand.y() == hand_y
    text = content(window)
    assert "大颚虫" in text and "上次局面" in text
    for old in (
        "84 伤害",
        "下一步",
        "备选方案",
        "结算中",
        "等待局面稳定",
        "本回合击杀",
    ):
        assert old not in text
    assert not any(tile.isEnabled() for tile in pane.findChildren(QFrame, "chosen"))
    send(window, 3, "ready", targets)
    wait_for(window, "2 号 绿虱子")
    assert "上次局面" not in content(window)
    assert "结算中" not in content(window)
    assert len(window.history.recent()) == 2


def test_long_busy_only_updates_header_then_clears_on_exit(window, sample):
    send(window, 1, "ready", sample)
    wait_for(window, "84 伤害")
    pane = window.scroll.widget()
    send(window, 2, "busy")
    wait_for(window, "结算中")
    assert "结算中" in window.status.text()
    assert "等待局面稳定" not in content(window)
    assert window.scroll.widget() is pane
    send(window, 3, "idle")
    wait_for(window, "等待进入战斗")
    assert "大颚虫" not in content(window)
    send(window, 4, "busy")
    window.tick()
    assert "大颚虫" not in content(window)
    assert "等待局面稳定" not in content(window)


def test_busy_does_not_keep_demo_or_outlive_timeout(window, sample):
    window.modes[1].click()
    wait_for(window, "84 伤害")
    send(window, 1, "busy")
    window.tick()
    window.modes[0].click()
    assert "大颚虫" not in content(window)
    send(window, 2, "ready", sample)
    wait_for(window, "84 伤害")
    send(window, 3, "busy")
    window.tick()
    assert "上次局面" in content(window)
    assert window.feed.expire(int(time.time() * 1000) + 2000)
    window.refresh()
    assert "心跳超时" in content(window)
    assert "大颚虫" not in content(window)


def test_late_search_cannot_replace_new_view(window, sample, targets, monkeypatch):
    from threading import Event

    from spirepilot.combat import search

    entered, release = Event(), Event()

    def delayed(state, **kwargs):
        if state.strength == 5:
            entered.set()
            release.wait(timeout=3)
        return search(state)

    monkeypatch.setattr("spirepilot.window.search", delayed)
    send(window, 1, "ready", sample)
    window.tick()
    assert entered.wait(timeout=1)
    send(window, 2, "ready", targets)
    window.tick()
    release.set()
    wait_for(window, "2 号 绿虱子")
    assert "84 伤害" not in content(window)
    assert window.history.read(1)[1] is None
    assert window.history.read(2)[1] is not None


def test_malformed_snapshot_clears_results(window, sample):
    send(window, 1, "ready", sample)
    wait_for(window, "84 伤害")
    send(window, 2, "ready", {})
    wait_for(window, "暂停推荐")
    assert "84 伤害" not in content(window)


def test_busy_cancels_slow_calculation_and_its_notice(window, sample, monkeypatch):
    from threading import Event

    from spirepilot.combat import search

    release = Event()

    def delayed(state, **kwargs):
        release.wait(timeout=3)
        return search(state)

    monkeypatch.setattr("spirepilot.window.search", delayed)
    send(window, 1, "ready", sample)
    wait_for(window, "正在计算")
    original_job = window.job
    send(window, 2, "busy")
    window.tick()
    release.set()
    original_job[1].result(timeout=1)
    window.tick()
    assert original_job[0].is_set()
    assert "正在计算" not in content(window)
    assert "84 伤害" not in content(window)
    assert window.history.read(1)[1] is None
    window.modes[1].click()
    wait_for(window, "84 伤害")
    assert not window.busy_notice.isActive()
    assert "离线示例" in window.status.text()


def choice(name):
    file = Path(__file__).parents[1] / "examples" / (name + ".json")
    return json.loads(file.read_text(encoding="utf8"))


def test_live_neow_map_combat_reward_and_history(window, sample):
    send(window, 1, "ready", choice("neow"))
    wait_for(window, "最大生命值 +8")
    assert "鲸鱼开局" in content(window)
    assert window.history.read(1)[1]["pick"] == 1
    send(window, 2, "busy")
    window.tick()
    assert "最大生命值 +8" not in content(window)
    send(window, 3, "ready", choice("map"))
    wait_for(window, "地图选路")
    assert "篝火" in content(window)
    from spirepilot.views import RoutePreview

    preview = window.findChild(RoutePreview)
    assert preview.columns == (1, 1, 2, 3)
    assert not preview.grab().isNull()
    send(window, 4, "ready", sample)
    wait_for(window, "84 伤害")
    send(window, 5, "ready", choice("card_reward"))
    wait_for(window, "卡牌奖励")
    assert "84 伤害" not in content(window)
    assert window.history.read(4)[1]["scene"] == "card_reward"
    window.modes[2].click()
    assert "卡牌奖励" in window.picker.itemText(0)
    assert "战斗" in window.picker.itemText(1)
    window.picker.setCurrentIndex(3)
    wait_for(window, "最大生命值 +8")
    assert len(window.history.recent()) == 4


def test_planning_examples_and_malformed_scene(window):
    window.modes[1].click()
    for name, title in (("campfire", "篝火"), ("shop", "商店"), ("event", "事件")):
        window.picker.setCurrentIndex(window.picker.findData(name + ".json"))
        wait_for(window, title)
    window.modes[0].click()
    send(window, 1, "ready", {"scene": "neow"})
    wait_for(window, "暂停推荐")
    assert "事件" not in content(window)


def test_live_strategy_is_scoped_to_run_and_replay_is_read_only(window):
    start = choice("neow")
    send(window, 1, "ready", start)
    wait_for(window, "最大生命值 +8")
    assert window.policy.isEnabled()
    window.policy.setCurrentText("锁定流派")
    window.focus.setCurrentText("烧牌")
    raw = choice("card_reward_v69")
    raw["run"] = start["run"]
    send(window, 2, "ready", raw)
    wait_for(window, "火焰屏障")
    assert "锁定流派 · 烧牌" in content(window)
    before = window.history.read(2)[1]
    assert before["strategy"] == {"mode": "lock", "focus": "exhaust"}
    window.modes[1].click()
    window.picker.setCurrentIndex(window.picker.findData("card_reward_v69.json"))
    window.policy.setCurrentText("偏好流派")
    window.focus.setCurrentText("盾战")
    wait_for(window, "偏好流派 · 盾战")
    window.modes[2].click()
    wait_for(window, "当时 · 锁定流派 · 烧牌")
    window.policy.setCurrentText("锁定流派")
    window.focus.setCurrentText("力量")
    wait_for(window, "锁定流派 · 力量")
    assert window.history.read(2)[1] == before
    window.modes[0].click()
    wait_for(window, "锁定流派 · 烧牌")
    window.focus.setCurrentText("力量")
    wait_for(window, "双重打击")
    assert window.history.read(2)[1]["pick"] == 2
    raw["run"] = "new-run"
    send(window, 3, "ready", raw)
    wait_for(window, "智能构筑")
    assert window.policy.currentData() == "auto" and not window.focus.isEnabled()


def test_unknown_is_qualified_in_recommendation_and_comparison(window):
    raw = choice("card_reward_v69")
    raw["options"][0]["id"] = "unknown"
    send(window, 1, "ready", raw)
    wait_for(window, "已知选项中首选")
    assert "未评估" in content(window)
    assert "首选" not in [widget.text() for widget in window.findChildren(QLabel)]


def test_combat_potion_recommendation_displays_and_keeps_no_potion_alternative(
    window, sample
):
    sample["player"].update(hp=12, max_hp=80, energy=1, block=0, powers={})
    sample["enemies"] = [
        dict(
            id="Lagavulin",
            name="乐加维林",
            hp=20,
            max_hp=112,
            block=0,
            intent="ATTACK",
            damage=20,
            hits=1,
            attack_base=20,
            powers={},
        )
    ]
    sample["hand"] = [dict(id="Strike_R", cost=1, upgrades=0)]
    sample["potions"] = [
        dict(
            slot=0,
            id="Fire Potion",
            name="火焰药水",
            potency=20,
            usable=True,
            target_required=True,
        ),
        dict(
            slot=1,
            id="FairyPotion",
            name="瓶中精灵",
            potency=30,
            usable=False,
            target_required=False,
        ),
    ]
    send(window, 1, "ready", sample)
    wait_for(window, "药水 1 火焰药水 → 1 号 乐加维林")
    text = content(window)
    assert "消耗药水" in text
    assert "不喝药水" in text
    assert "未参与评估药水" in text and "瓶中精灵" in text


def test_multicharacter_examples_and_dynamic_focus_dropdown(window):
    window.modes[1].click()
    for fname, expected_hero, expected_focuses in (
        ("silent_poison.json", "静默猎手", ["中毒", "小刀", "弃牌"]),
        ("defect_orbs.json", "故障机器人", ["冰霜集中", "雷电能力", "零费爪击"]),
        ("watcher_stance.json", "观者", ["姿态切换", "神格真言", "保留预见"]),
    ):
        window.picker.setCurrentIndex(window.picker.findData(fname))
        wait_for(window, expected_hero)
        items = [window.focus.itemText(i) for i in range(window.focus.count())]
        assert items == expected_focuses
    # Defect example renders Orbs strip cleanly.
    window.picker.setCurrentIndex(window.picker.findData("defect_orbs.json"))
    wait_for(window, "充能球")
    # Watcher example renders Stance badge cleanly.
    window.picker.setCurrentIndex(window.picker.findData("watcher_stance.json"))
    wait_for(window, "平静")

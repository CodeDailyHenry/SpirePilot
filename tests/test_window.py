import json
import os
import socket
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel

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

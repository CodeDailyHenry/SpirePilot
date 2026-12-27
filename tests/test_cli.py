import sys

import pytest

from spirepilot.__main__ import main
from spirepilot.sync import Frame, History


def test_replay_command(tmp_path, monkeypatch, sample, capsys):
    path = tmp_path / "history.sqlite3"
    with History(path) as db:
        db.save(Frame("cli", 1, 42, 1000000, "ready", sample))
    monkeypatch.setattr(sys, "argv", ["spirepilot", "--db", str(path), "--list"])
    assert main() == 0
    assert "v42" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["spirepilot", "--db", str(path), "--replay", "1"])
    assert main() == 0
    assert "本回合击杀" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["spirepilot", "--db", str(path), "--replay", "2"])
    with pytest.raises(SystemExit, match="2"):
        main()


def test_single_json(monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["spirepilot", "--analyze", "examples/targets.json"]
    )
    assert main() == 0
    assert "2 号 绿虱子" in capsys.readouterr().out


def test_neow_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["spirepilot", "--analyze", "examples/neow.json"])
    assert main() == 0
    text = capsys.readouterr().out
    assert "鲸鱼开局" in text and "最大生命值 +8" in text


def test_cli_replay_distinguishes_historical_and_current_strategy(
    tmp_path, monkeypatch, capsys
):
    import json
    from pathlib import Path
    from spirepilot.builds import Strategy
    from spirepilot.planning import decide

    path = tmp_path / "history.sqlite3"
    raw = json.loads(Path("examples/card_reward_v69.json").read_text(encoding="utf8"))
    with History(path) as history:
        frame = Frame("cli", 1, 69, 1000000, "ready", raw)
        history.save(frame)
        history.record(frame, decide(raw, Strategy("lock", "block")))
    monkeypatch.setattr(
        sys,
        "argv",
        ["spirepilot", "--db", str(path), "--replay", "1", "--prefer", "strength"],
    )
    assert main() == 0
    out = capsys.readouterr().out
    assert "当时 · 锁定流派 · 盾战" in out and "火焰屏障" in out
    assert "偏好流派 · 力量" in out and "首选  双重打击" in out
    with History(path) as history:
        assert history.read(1)[1]["strategy"]["focus"] == "block"

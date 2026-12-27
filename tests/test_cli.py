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

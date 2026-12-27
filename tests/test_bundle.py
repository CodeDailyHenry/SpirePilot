"""Headless end-to-end check for the locally packaged Windows application."""

import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

import pytest

from spirepilot import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_packaged_desktop_receives_java_snapshots(
    tmp_path, probe_command, probe_address
):
    exe = ROOT / f"dist/v{__version__}/SpirePilot/SpirePilot.exe"
    if not exe.is_file() or os.name != "nt":
        pytest.skip("Build the Windows desktop bundle first")
    db = tmp_path / "smoke.sqlite3"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    with subprocess.Popen(
        [exe, "--db", db, "--port", str(probe_address[1])],
        cwd=tmp_path,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as ui:
        try:
            for _ in range(150):
                if db.is_file() or ui.poll() is not None:
                    break
                time.sleep(0.1)
            assert db.is_file() and ui.poll() is None
            time.sleep(1.5)
            screens = [
                "neow",
                "map",
                "card_reward",
                "campfire",
                "shop",
                "event",
                "card_reward_v69",
                "build_mix",
            ]
            scenes = [ROOT / "examples" / (name + ".json") for name in screens]
            subprocess.run(
                [*probe_command, *scenes, ROOT / "examples/uppercut_v64.json"],
                check=True,
                timeout=15,
            )
            time.sleep(0.3)
            assert ui.poll() is None
            connection = sqlite3.connect(db)
            rows = connection.execute(
                "SELECT version,advice FROM frames ORDER BY id"
            ).fetchall()
            connection.close()
            assert [row[0] for row in rows] == [1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
            for _, advice in rows[:2]:
                assert json.loads(advice)["candidates"][0]["outcome"]["won"]
            v64 = json.loads(rows[-1][1])["candidates"][0]
            assert [s["damage"] for s in v64["steps"]] == [13, 9]
            assert v64["outcome"]["remaining"] == 29
            for name, (_, advice) in zip(screens, rows[2:-1], strict=True):
                result = json.loads(advice)
                assert result["strategy"] == {"mode": "auto", "focus": None}
                if name in {"card_reward_v69", "build_mix"}:
                    assert result["scene"] == "card_reward"
                    assert result["pick"] == 1 and not result["partial"]
                    assert "短板" in result["build"]
                    assert (
                        exe.parent / "_internal/examples" / (name + ".json")
                    ).is_file()
                else:
                    assert result["scene"] == name
                assert result["options"][result["pick"]]["enabled"]
        finally:
            if ui.poll() is None:
                ui.terminate()
                ui.wait(timeout=5)

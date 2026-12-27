"""Exercise the Windows installer in a private, disposable Steam library."""

import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/SpirePilot.jar"
pytestmark = pytest.mark.skipif(
    os.name != "nt" or not SOURCE.exists(), reason="Build the Mod on Windows first"
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()


def install(tmp_path, success=True):
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ROOT / "collector/install.ps1",
            "-SteamApps",
            tmp_path,
        ],
        capture_output=True,
        timeout=20,
    )
    if success:
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode != 0


@pytest.fixture
def mods(tmp_path):
    for name in (
        "common/SlayTheSpire/desktop-1.0.jar",
        "workshop/content/646570/1605060445/ModTheSpire.jar",
        "workshop/content/646570/1605833019/BaseMod.jar",
    ):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
    return tmp_path / "common/SlayTheSpire/mods"


def test_clean_install_and_repeat(tmp_path, mods):
    install(tmp_path)
    install(tmp_path)
    assert digest(mods / "SpirePilot.jar") == digest(SOURCE)
    assert not (mods.parent / "SpirePilot-backups").exists()


def test_upgrade_preserves_previous_jar_outside_mods(tmp_path, mods):
    mods.mkdir()
    target = mods / "SpirePilot.jar"
    with zipfile.ZipFile(target, "w") as jar:
        jar.writestr(
            "ModTheSpire.json",
            json.dumps(
                {"modid": "spirepilot", "name": "SpirePilot", "version": "0.1.0"}
            ),
        )
        for name in ("Collector", "Publisher"):
            jar.writestr(f"spirepilot/{name}.class", b"test")
    old = digest(target)
    install(tmp_path)
    assert digest(target) == digest(SOURCE)
    assert list(mods.iterdir()) == [target]
    backups = list((mods.parent / "SpirePilot-backups").glob("*.jar"))
    assert len(backups) == 1 and digest(backups[0]) == old


def test_refuse_unknown_file(tmp_path, mods):
    mods.mkdir()
    target = mods / "SpirePilot.jar"
    target.write_bytes(b"another file")
    install(tmp_path, success=False)
    assert target.read_bytes() == b"another file"

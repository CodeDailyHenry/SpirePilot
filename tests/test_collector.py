"""Optional integration test. Uses compile-time jars only on a configured Steam PC."""

import os
import re
import socket
import subprocess
import time
import zipfile
from pathlib import Path

import pytest

from spirepilot.colorless import RULES as COLORLESS_RULES
from spirepilot.combat import search
from spirepilot.defect import RULES as DEFECT_RULES
from spirepilot.ironclad import RULES
from spirepilot.model import CARDS, ENEMIES, RELICS, parse_state
from spirepilot.planning import BOSS_RELICS, NEOW, SHOP_POTIONS, SHOP_RELICS
from spirepilot.potions import POTIONS
from spirepilot.server import DecisionTCPServer
from spirepilot.silent import RULES as SILENT_RULES
from spirepilot.sync import Feed
from spirepilot.watcher import RULES as WATCHER_RULES


def test_java_publisher_to_python(probe_command, probe_address, sample):
    feed = Feed()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(probe_address)
        server.settimeout(6)
        with subprocess.Popen(probe_command) as probe:
            for changed, phase, version in [
                (True, "ready", 1),
                (False, "ready", 1),
                (True, "busy", 2),
                (True, "ready", 3),
            ]:
                packet, _ = server.recvfrom(65535)
                assert feed.receive(packet, int(time.time() * 1000)) is changed
                assert (feed.current.phase, feed.current.version) == (phase, version)
                assert feed.current.choices
            assert probe.wait(timeout=5) == 0
    assert feed.current.state == sample
    assert search(parse_state(feed.current.state)).best.outcome.won


def test_java_tcp_bridge_to_python(java_probe, tmp_path):
    import json

    examples = Path(__file__).resolve().parents[1] / "examples"
    server = DecisionTCPServer(
        ("127.0.0.1", 0), db_path=tmp_path / "probe_tcp.sqlite3"
    ).start_background()
    port = server.server_address[1]
    assert port != 47322
    try:
        cmd = [
            java_probe[0],
            f"-Dspirepilot.bridgePort={port}",
            "-Dspirepilot.noAutoSpawn=true",
            *java_probe[1:],
            "--tcp",
            str(examples / "uppercut_v64.json"),
        ]
        output = subprocess.check_output(cmd, timeout=15, encoding="utf-8")
        resp = json.loads(output.strip().splitlines()[-1])
        assert resp["type"] == "decision_response"
        assert resp["decision_id"] == "combat-1"
        assert resp["ranked"][0]["kind"] == "PLAY_CARD"
        assert resp["ranked"][0]["preview"]["enemy_hp_after_plan"] == 29
        assert resp["resolved_card_id"] == "Uppercut"
        assert resp["resolved_raw_monster_index"] == 1
    finally:
        server.stop_background()


def test_java_action_catalog_identity_and_dead_monster_offset(java_probe):
    examples = Path(__file__).resolve().parents[1] / "examples"
    output = subprocess.check_output(
        [*java_probe, "--catalog", str(examples / "uppercut_v64.json")],
        timeout=10,
        encoding="utf-8",
    )
    assert output.strip().startswith("CATALOG_OK ")
    assert "raw=1" in output


def test_java_action_executor_guards_and_dry_run_audit(java_probe, tmp_path):
    from spirepilot.sync import History

    examples = Path(__file__).resolve().parents[1] / "examples"
    db_path = tmp_path / "exec_audit.sqlite3"
    server = DecisionTCPServer(("127.0.0.1", 0), db_path=db_path).start_background()
    port = server.server_address[1]
    try:
        cmd = [
            java_probe[0],
            f"-Dspirepilot.bridgePort={port}",
            "-Dspirepilot.noAutoSpawn=true",
            *java_probe[1:],
            "--executor",
            str(examples / "uppercut_v64.json"),
        ]
        output = subprocess.check_output(cmd, timeout=15, encoding="utf-8")
        assert "EXECUTOR_OK" in output
    finally:
        server.stop_background()

    with History(db_path) as history:
        actions = history.recent_actions()
        statuses = [row[10] for row in actions]
        reasons = [row[12] for row in actions]
        assert "dry_run" in statuses
        assert "rejected" in statuses
        assert "duplicate_decision" in reasons
        assert "stale_strategy" in reasons
        assert "not_executable" in reasons


def test_java_auto_driver_single_step_and_handback(java_probe, tmp_path):
    examples = Path(__file__).resolve().parents[1] / "examples"
    server = DecisionTCPServer(
        ("127.0.0.1", 0), db_path=tmp_path / "auto_audit.sqlite3"
    ).start_background()
    port = server.server_address[1]
    try:
        cmd = [
            java_probe[0],
            f"-Dspirepilot.bridgePort={port}",
            "-Dspirepilot.noAutoSpawn=true",
            *java_probe[1:],
            "--auto",
            str(examples / "fungi_beast.json"),
        ]
        output = subprocess.check_output(cmd, timeout=15, encoding="utf-8")
        assert "AUTO_OK" in output
    finally:
        server.stop_background()


def test_installed_game_choice_fields_and_neow_types(java_probe):
    output = subprocess.check_output([*java_probe, "--api"], timeout=10, text=True)
    types = {}
    for row in output.splitlines():
        kind, name = row.split()
        types.setdefault(kind, set()).add(name)
    assert types["NeowRewardType"] == set(NEOW)
    assert types["NeowRewardDrawback"] == {
        "NONE",
        "TEN_PERCENT_HP_LOSS",
        "NO_GOLD",
        "CURSE",
        "PERCENT_DAMAGE",
    }


def test_route_choice_after_leaving_neow_and_combat(java_probe):
    output = subprocess.check_output([*java_probe, "--map"], timeout=10, text=True)
    assert output.splitlines() == ["COMPLETE"]


def test_selection_ids_match_installed_ironclad_cards():
    """Read public ID constants without initializing game classes or loading a save."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check card IDs")
    with zipfile.ZipFile(game) as jar:
        classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/red/")
            and name.endswith(".class")
            and "$" not in name
        ]
    output = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *classes], timeout=30
    )
    ids = re.findall(rb'String ID = "([^"]+)";', output)
    assert len(ids) == len(classes)
    assert {cid.decode("ascii") for cid in ids} == set(RULES)
    assert {cid.decode("ascii") for cid in ids} == {
        cid
        for cid, rule in CARDS.items()
        if not rule.get("status")
        and not rule.get("curse")
        and rule.get("color", "red") == "red"
    }


def test_selection_ids_match_installed_silent_cards():
    """Verify all 75 green Silent cards and Shiv against desktop-1.0.jar."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check card IDs")
    with zipfile.ZipFile(game) as jar:
        classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/green/")
            and name.endswith(".class")
            and "$" not in name
        ]
    output = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *classes], timeout=30
    )
    ids = {cid.decode("ascii") for cid in re.findall(rb'String ID = "([^"]+)";', output)}
    assert len(ids) == len(classes) == 75
    assert ids == set(SILENT_RULES)
    assert ids == {cid for cid, rule in CARDS.items() if rule.get("color") == "green"}
    assert "Shiv" in CARDS


def test_selection_ids_match_installed_defect_cards():
    """Verify all 75 blue Defect cards against desktop-1.0.jar (excluding deprecated Impulse)."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check card IDs")
    with zipfile.ZipFile(game) as jar:
        classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/blue/")
            and name.endswith(".class")
            and "$" not in name
        ]
    output = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *classes], timeout=30
    )
    ids = {
        cid.decode("ascii")
        for cid in re.findall(rb'String ID = "([^"]+)";', output)
    } - {"Impulse"}
    assert len(ids) == 75
    assert ids == set(DEFECT_RULES)
    assert ids == {cid for cid, rule in CARDS.items() if rule.get("color") == "blue"}


def test_selection_ids_match_installed_watcher_and_temp_cards():
    """Verify all 75 purple Watcher cards and all 9 tempCards against desktop-1.0.jar."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check card IDs")
    with zipfile.ZipFile(game) as jar:
        purple_classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/purple/")
            and name.endswith(".class")
            and "$" not in name
        ]
        temp_classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/tempCards/")
            and name.endswith(".class")
            and "$" not in name
        ]
    out_p = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *purple_classes], timeout=30
    )
    purple_ids = {
        cid.decode("ascii")
        for cid in re.findall(rb'String ID = "([^"]+)";', out_p)
    } - {"Discipline", "Unraveling"}
    assert len(purple_ids) == 75
    assert purple_ids == set(WATCHER_RULES)
    assert purple_ids == {
        cid for cid, rule in CARDS.items() if rule.get("color") == "purple"
    }

    out_t = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *temp_classes], timeout=30
    )
    temp_ids = {
        cid.decode("ascii")
        for cid in re.findall(rb'String ID = "([^"]+)";', out_t)
    }
    assert len(temp_ids) == 9
    assert temp_ids <= set(CARDS)


def test_selection_ids_match_installed_colorless_cards():
    """Verify all 39 colorless cards against desktop-1.0.jar."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check card IDs")
    with zipfile.ZipFile(game) as jar:
        colorless_classes = [
            name[:-6].replace("/", ".")
            for name in jar.namelist()
            if name.startswith("com/megacrit/cardcrawl/cards/colorless/")
            and name.endswith(".class")
            and "$" not in name
        ]
    out_c = subprocess.check_output(
        [javap, "-constants", "-classpath", game, *colorless_classes], timeout=30
    )
    colorless_ids = {
        cid.decode("ascii")
        for cid in re.findall(rb'String ID = "([^"]+)";', out_c)
    }
    assert len(colorless_ids) == len(colorless_classes) == 39
    assert colorless_ids == set(COLORLESS_RULES)
    assert colorless_ids == {
        cid for cid, rule in CARDS.items() if rule.get("color") == "colorless"
    }


def test_act1_to_act4_constants_match_installed_game_jar():
    """Verify all Acts I-IV monster/relic/potion/status/curse/event IDs against desktop-1.0.jar."""
    javap = Path(os.environ.get("JAVA_HOME", "")) / "bin/javap.exe"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    if not (javap.is_file() and game.is_file()):
        pytest.skip("Needs the Steam game and JDK javap to check game constants")

    def extract_ids(jar_names, prefix):
        classes = [
            name[:-6].replace("/", ".")
            for name in jar_names
            if name.startswith(prefix) and name.endswith(".class") and "$" not in name
        ]
        output = subprocess.check_output(
            [javap, "-constants", "-classpath", game, *classes], timeout=30
        )
        return {
            cid.decode("ascii")
            for cid in re.findall(
                rb'String (?:ID|POTION_ID|RELIC_ID) = "([^"]+)";', output
            )
        }

    with zipfile.ZipFile(game) as jar:
        names = jar.namelist()

    monsters = (
        extract_ids(names, "com/megacrit/cardcrawl/monsters/exordium/")
        | extract_ids(names, "com/megacrit/cardcrawl/monsters/city/")
        | extract_ids(names, "com/megacrit/cardcrawl/monsters/beyond/")
        | extract_ids(names, "com/megacrit/cardcrawl/monsters/ending/")
    )
    # Exclude non-encounter internal helper/error classes in exordium package.
    assert ENEMIES == monsters - {"Apology Slime", "HexaghostBody", "HexaghostOrb"}

    relics = extract_ids(names, "com/megacrit/cardcrawl/relics/")
    deprecated_relics = {
        "Test 1", "Test 3", "Test 4", "Test 5", "Test 6",
        "Dodecahedron", "Yin", "Dark Core", "Derp Rock",
    }
    assert RELICS == relics - deprecated_relics - {"Runic Dome"}
    assert set(SHOP_RELICS) <= relics
    assert len(SHOP_RELICS) == 127
    assert set(BOSS_RELICS) <= relics

    potions = extract_ids(names, "com/megacrit/cardcrawl/potions/") - {"Potion Slot"}
    assert set(SHOP_POTIONS) == potions
    assert set(POTIONS) == potions - {"FairyPotion"}

    statuses = extract_ids(names, "com/megacrit/cardcrawl/cards/status/")
    curses = extract_ids(names, "com/megacrit/cardcrawl/cards/curses/")
    assert {cid for cid, r in CARDS.items() if r.get("status")} <= statuses
    assert {cid for cid, r in CARDS.items() if r.get("curse")} <= curses

    def event_classes(pkg):
        return {
            name[:-6].split("/")[-1]
            for name in names
            if name.startswith(f"com/megacrit/cardcrawl/events/{pkg}/")
            and name.endswith(".class")
            and "$" not in name
        }

    assert {
        "BigFish", "Cleric", "DeadAdventurer", "GoldenIdolEvent", "GoldenWing",
        "GoopPuddle", "LivingWall", "Mushrooms", "ScrapOoze", "ShiningLight", "Sssserpent",
    } <= event_classes("exordium")
    assert {
        "Addict", "BackToBasics", "Beggar", "Colosseum", "CursedTome", "DrugDealer",
        "ForgottenAltar", "Ghosts", "KnowingSkull", "MaskedBandits", "Nest",
        "TheJoust", "TheLibrary", "TheMausoleum", "Vampires",
    } <= event_classes("city")
    assert {
        "Falling", "MindBloom", "MoaiHead", "MysteriousSphere",
        "SecretPortal", "SensoryStone", "TombRedMask", "WindingHalls",
    } <= event_classes("beyond")

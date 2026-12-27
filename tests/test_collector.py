"""Optional integration test. Uses compile-time jars only on a configured Steam PC."""

import socket
import subprocess
import time

from spirepilot.combat import search
from spirepilot.model import parse_state
from spirepilot.planning import NEOW
from spirepilot.sync import ADDRESS, Feed


def test_java_publisher_to_python(probe_command, sample):
    feed = Feed()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(ADDRESS)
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

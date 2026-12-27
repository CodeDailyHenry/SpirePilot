"""Optional integration test. Uses compile-time jars only on a configured Steam PC."""

import socket
import subprocess
import time

from spirepilot.combat import search
from spirepilot.model import parse_state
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
            assert probe.wait(timeout=5) == 0
    assert feed.current.state == sample
    assert search(parse_state(feed.current.state)).best.outcome.won

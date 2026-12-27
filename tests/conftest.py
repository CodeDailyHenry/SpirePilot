import json
import os
import socket
import subprocess
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def sample():
    return json.loads((EXAMPLES / "strength.json").read_text(encoding="utf-8"))


@pytest.fixture
def targets():
    return json.loads((EXAMPLES / "targets.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def java_probe(tmp_path_factory):
    ROOT = EXAMPLES.parent
    tmp_path = tmp_path_factory.mktemp("probe")
    jdk = Path(os.environ.get("JAVA_HOME", "")) / "bin"
    game = (
        Path(os.environ.get("STEAMAPPS", "D:/steam/steamapps"))
        / "common/SlayTheSpire/desktop-1.0.jar"
    )
    jar = ROOT / "build/SpirePilot.jar"
    if not all(f.exists() for f in (jdk / "javac.exe", game, jar)):
        pytest.skip("Build the Mod locally with JDK 8 and Steam first")
    cp = os.pathsep.join(map(str, (tmp_path, jar, game)))
    subprocess.run(
        [
            jdk / "javac.exe",
            "-proc:none",
            "-classpath",
            cp,
            "-d",
            tmp_path,
            ROOT / "collector/test/Probe.java",
        ],
        check=True,
        timeout=20,
    )

    return [
        jdk / "java.exe",
        "-Dspirepilot.noFileLog=true",
        "-classpath",
        cp,
        "spirepilot.Probe",
    ]


@pytest.fixture
def probe_address():
    from spirepilot.sync import ADDRESS

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((ADDRESS[0], 0))
        address = sock.getsockname()
        assert address != ADDRESS
        return address


@pytest.fixture
def probe_command(java_probe, probe_address):
    return [
        java_probe[0],
        f"-Dspirepilot.probePort={probe_address[1]}",
        *java_probe[1:],
        EXAMPLES / "strength.json",
    ]

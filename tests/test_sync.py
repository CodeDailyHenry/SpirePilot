import json
from dataclasses import asdict

import pytest

from spirepilot.combat import search
from spirepilot.model import parse_state
from spirepilot.sync import Feed, History, decode


def packet(data, seq=1, version=1, phase="ready", session="abc", sent_ms=1000):
    message = dict(
        schema=1,
        session=session,
        seq=seq,
        version=version,
        phase=phase,
        sent_ms=sent_ms,
    )
    if data is not None:
        message["state"] = data
    return json.dumps(message).encode()


def test_heartbeat_invalidation_and_resync(sample):
    feed = Feed()
    assert feed.receive(packet(sample), 1000)
    first = feed.current
    assert not feed.receive(packet(sample, 2), 1100)
    assert feed.current is first
    assert feed.receive(packet(None, 4, 3, "busy"), 1200)
    assert feed.current.state is None and not feed.accepts(first)
    assert not feed.receive(packet(sample, 3, 2), 1300)
    assert feed.receive(packet(sample, 5, 4), 1400)
    assert feed.current.state == sample and not feed.accepts(first)
    assert feed.expire(3500)
    assert feed.current is None
    assert not feed.receive(packet(sample, 6, 4), 3600)
    assert feed.receive(packet(sample, 7, 4, sent_ms=3600), 3600)


def test_changed_version_rejects_delayed_results_and_reused_ids(sample, targets):
    feed = Feed()
    feed.receive(packet(sample), 1000)
    old = feed.current
    feed.receive(packet(targets, 2, 2), 1010)
    assert not feed.accepts(old)
    assert not feed.receive(packet(sample, 3, 1), 1015)
    assert feed.receive(packet(sample, 4, 2), 1020)
    assert feed.current is None


def test_new_game_session_after_timeout(sample):
    feed = Feed()
    feed.receive(packet(sample), 1000)
    assert not feed.receive(packet(sample, session="other"), 1050)
    assert feed.receive(packet(sample, session="other", sent_ms=3100), 3100)
    assert feed.current.session == "other"


def test_old_collector_prompts_upgrade_only_while_idle():
    feed = Feed()
    raw = packet(None, phase="idle")
    assert feed.receive(raw, 1000)
    assert "install-mod.cmd" in feed.message
    newer = dict(json.loads(raw), choices=True, version=2, seq=2)
    assert feed.receive(json.dumps(newer).encode(), 1000)
    assert "install-mod.cmd" not in feed.message


@pytest.mark.parametrize(
    "raw",
    [
        b"bad",
        b"[]",
        b"{}",
        b"\xff",
        packet(None),
        packet(None, phase="other"),
        packet({}, version=True),
    ],
)
def test_bad_packets_never_produce_advice(raw, sample):
    with pytest.raises(ValueError):
        decode(raw)
    feed = Feed()
    feed.receive(packet(sample), 1000)
    assert feed.receive(raw, 1100)
    assert feed.current is None


def test_persistent_replay_and_duplicate_heartbeat(tmp_path, sample):
    db = tmp_path / "test.sqlite3"
    frame = decode(packet(sample))
    result = search(parse_state(sample))
    with History(db) as history:
        history.save(frame)
        history.record(frame, result)
        history.save(decode(packet(sample, 2)))
    with History(db) as history:
        rows = history.recent()
        assert len(rows) == 1
        raw, advice = history.read(rows[0][0])
        assert raw == sample
        assert advice == json.loads(json.dumps(asdict(result)))
        assert search(parse_state(raw)).best == result.best

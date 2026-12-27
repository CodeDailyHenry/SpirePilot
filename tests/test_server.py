import json
import socket
import struct
import time
from pathlib import Path

import pytest

from spirepilot.server import (
    PROTOCOL_VERSION,
    DecisionTCPServer,
    decode_frame,
    encode_frame,
)
from spirepilot.sync import History

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _send_recv(sock: socket.socket, payload: dict) -> dict:
    sock.sendall(encode_frame(payload))
    return decode_frame(sock)


def test_frame_codec_handles_partial_reads_and_invalid_lengths():
    payload = {"type": "ping", "note": "中文校验"}
    wire = encode_frame(payload)
    a, b = socket.socketpair()
    try:
        # Send header and body byte-by-byte to verify partial reads.
        for i in range(0, len(wire), 3):
            a.sendall(wire[i : i + 3])
        assert decode_frame(b) == payload

        # Zero length frame must fail cleanly.
        a.sendall(struct.pack(">I", 0))
        with pytest.raises(ValueError, match="无效帧长度"):
            decode_frame(b)
    finally:
        a.close()
        b.close()


def test_tcp_server_handshake_combat_planning_strategy_and_actions(tmp_path):
    db_path = tmp_path / "bridge.sqlite3"
    server = DecisionTCPServer(("127.0.0.1", 0), db_path=db_path).start_background()
    port = server.server_address[1]
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
            sock.settimeout(5)
            # Protocol mismatch returns error, connection stays usable.
            err = _send_recv(sock, {"type": "hello", "protocol": 99})
            assert err["type"] == "error"

            ack = _send_recv(
                sock,
                {"type": "hello", "protocol": PROTOCOL_VERSION, "session": "s-test"},
            )
            assert ack["type"] == "hello_ack"
            assert ack["protocol"] == PROTOCOL_VERSION
            assert ack["engine"] == "rules"
            assert ack["capabilities"]["read_only_default"] is True

            pong = _send_recv(sock, {"type": "ping"})
            assert pong["type"] == "pong"

            # Combat decision request (uppercut_v64).
            v64 = json.loads((EXAMPLES / "uppercut_v64.json").read_text(encoding="utf-8"))
            resp = _send_recv(
                sock,
                {
                    "type": "decision_request",
                    "session": "s-test",
                    "run": "run-1",
                    "version": 1,
                    "decision_id": "combat-1",
                    "strategy_rev": 0,
                    "state": v64,
                },
            )
            assert resp["type"] == "decision_response"
            assert resp["decision_id"] == "combat-1"
            assert resp["strategy_rev"] == 0
            assert resp["ranked"][0]["kind"] == "PLAY_CARD"
            assert resp["ranked"][0]["preview"]["enemy_hp_after_plan"] == 29

            # Non-combat card reward default vs locked strength + stale rev check.
            v69 = json.loads(
                (EXAMPLES / "card_reward_v69.json").read_text(encoding="utf-8")
            )
            default_resp = _send_recv(
                sock,
                {
                    "type": "decision_request",
                    "session": "s-test",
                    "run": "run-1",
                    "version": 2,
                    "decision_id": "card_reward-2",
                    "strategy_rev": 0,
                    "state": v69,
                },
            )
            assert default_resp["ranked"][0]["step_text"].startswith("火焰屏障")
            assert default_resp["ranked"][0]["preview"]["label"].startswith("火焰屏障")

            strat_ack = _send_recv(
                sock, {"type": "set_strategy", "mode": "lock", "focus": "strength"}
            )
            assert strat_ack["type"] == "strategy_ack"
            assert strat_ack["strategy_rev"] == 1

            # Request with old strategy_rev must be rejected as decision_stale.
            stale = _send_recv(
                sock,
                {
                    "type": "decision_request",
                    "session": "s-test",
                    "run": "run-1",
                    "version": 3,
                    "decision_id": "card_reward-3",
                    "strategy_rev": 0,
                    "state": v69,
                },
            )
            assert stale["type"] == "decision_stale"
            assert stale["strategy_rev"] == 1

            locked_resp = _send_recv(
                sock,
                {
                    "type": "decision_request",
                    "session": "s-test",
                    "run": "run-1",
                    "version": 3,
                    "decision_id": "card_reward-3",
                    "strategy_rev": 1,
                    "state": v69,
                },
            )
            assert locked_resp["ranked"][0]["step_text"].startswith("双重打击")
            assert locked_resp["ranked"][0]["preview"]["label"].startswith("双重打击")

            # Action event persists to SQLite actions table.
            act_ack = _send_recv(
                sock,
                {
                    "type": "action_event",
                    "session": "s-test",
                    "run": "run-1",
                    "version": 1,
                    "decision_id": "combat-1",
                    "strategy_rev": 0,
                    "action_id": resp["ranked"][0]["action_id"],
                    "actor": "human",
                    "status": "observed",
                    "next_version": 2,
                    "reason": "玩家打出上勾拳",
                },
            )
            assert act_ack["type"] == "action_ack"
            assert act_ack["status"] == "recorded"

            # Invalidate does not error or break subsequent requests.
            sock.sendall(
                encode_frame({"type": "invalidate", "version": 4, "phase": "busy"})
            )
            pong2 = _send_recv(sock, {"type": "ping"})
            assert pong2["type"] == "pong"
    finally:
        server.stop_background()

    with History(db_path) as history:
        actions = history.recent_actions()
        assert len(actions) == 1
        assert actions[0][5] == "combat-1"
        assert actions[0][9] == "human"
        assert len(history.recent()) >= 2


def test_window_enforces_single_live_source_v2_over_v1(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from spirepilot.window import Window

    app = QApplication.instance() or QApplication([])
    with History(tmp_path / "ui_v2.sqlite3") as history:
        ui = Window(
            history,
            ("127.0.0.1", 0),
            tcp_address=("127.0.0.1", 0),
            source_mode="auto",
        )
        try:
            assert ui.tcp_server is not None
            udp_port = ui.sock.getsockname()[1]
            tcp_port = ui.tcp_server.server_address[1]
            v64 = json.loads(
                (EXAMPLES / "uppercut_v64.json").read_text(encoding="utf-8")
            )
            v69 = json.loads(
                (EXAMPLES / "card_reward_v69.json").read_text(encoding="utf-8")
            )

            with socket.create_connection(("127.0.0.1", tcp_port), timeout=5) as sock:
                sock.settimeout(5)
                ack = _send_recv(
                    sock,
                    {
                        "type": "hello",
                        "protocol": PROTOCOL_VERSION,
                        "session": "v2-sess",
                    },
                )
                assert ack["type"] == "hello_ack"
                for _ in range(20):
                    ui.tick()
                    app.processEvents()
                    if ui.active_source == "v2":
                        break
                    time.sleep(0.02)
                assert ui.active_source == "v2"

                # Send a UDP v1 packet while TCP v2 is active — must be ignored!
                udp_pkt = json.dumps(
                    {
                        "schema": 1,
                        "choices": True,
                        "session": "v1-ignored",
                        "seq": 1,
                        "version": 99,
                        "sent_ms": int(time.time() * 1000),
                        "phase": "ready",
                        "state": v69,
                    }
                ).encode("utf-8")
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
                    tx.sendto(udp_pkt, ("127.0.0.1", udp_port))
                time.sleep(0.05)
                ui.tick()
                assert ui.feed.current is None or ui.feed.current.session != "v1-ignored"

                # Now send a TCP v2 decision request; Window receives v2 state.
                resp = _send_recv(
                    sock,
                    {
                        "type": "decision_request",
                        "session": "v2-sess",
                        "run": "r-v2",
                        "version": 1,
                        "decision_id": "combat-1",
                        "strategy_rev": 0,
                        "state": v64,
                    },
                )
                assert resp["type"] == "decision_response"
                for _ in range(20):
                    ui.tick()
                    app.processEvents()
                    if ui.feed.current and ui.feed.current.session == "v2-sess":
                        break
                    time.sleep(0.02)
                assert ui.feed.current is not None
                assert ui.feed.current.session == "v2-sess"

                # Action event sent over TCP v2 must persist into Window's SQLite actions table!
                act_ack = _send_recv(
                    sock,
                    {
                        "type": "action_event",
                        "session": "v2-sess",
                        "run": "r-v2",
                        "version": 1,
                        "decision_id": "combat-1",
                        "strategy_rev": 0,
                        "action_id": "a1",
                        "actor": "f9",
                        "status": "submitted",
                        "reason": "上勾拳",
                    },
                )
                assert act_ack["type"] == "action_ack"
                for _ in range(20):
                    ui.tick()
                    app.processEvents()
                    if history.recent_actions():
                        break
                    time.sleep(0.02)
                assert len(history.recent_actions()) == 1
                assert history.recent_actions()[0][9] == "f9"

            # After TCP v2 disconnects, auto mode falls back cleanly to v1.
            for _ in range(40):
                ui.tick()
                app.processEvents()
                if ui.active_source == "v1":
                    break
                time.sleep(0.02)
            assert ui.active_source == "v1"
        finally:
            ui.close()

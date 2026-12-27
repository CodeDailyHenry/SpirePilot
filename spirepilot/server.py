"""Loopback TCP v2 bidirectional length-prefixed JSON decision server.

Keeps UDP v1 (port 47321) untouched for read-only desktop compatibility while
providing low-latency request/response decisions and action logging on port 47322.
"""

import json
import socket
import socketserver
import sqlite3
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import __version__
from .builds import Strategy
from .decision import evaluate
from .sync import Frame, History

TCP_ADDRESS = ("127.0.0.1", 47322)
PROTOCOL_VERSION = 2
MAX_FRAME_BYTES = 512_000


def encode_frame(payload: dict) -> bytes:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_FRAME_BYTES:
        raise ValueError("消息超出协议上限")
    return struct.pack(">I", len(body)) + body


def read_exact(sock: socket.socket, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        part = sock.recv(size - len(chunks))
        if not part:
            raise EOFError("连接已关闭")
        chunks.extend(part)
    return bytes(chunks)


def decode_frame(sock: socket.socket) -> dict:
    header = read_exact(sock, 4)
    (length,) = struct.unpack(">I", header)
    if not 1 <= length <= MAX_FRAME_BYTES:
        raise ValueError(f"无效帧长度 · {length}")
    raw = read_exact(sock, length)
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("消息体必须为 JSON 对象")
    return obj


class _ConnectionState:
    def __init__(self):
        self.lock = threading.Lock()
        self.session = ""
        self.run = ""
        self.strategy = Strategy()
        self.strategy_rev = 0
        self.latest_decision_id = ""
        self.latest_version = 0
        self.active_cancel: threading.Event | None = None

    def cancel_active(self):
        if self.active_cancel is not None:
            self.active_cancel.set()
            self.active_cancel = None


class DecisionTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        address=TCP_ADDRESS,
        *,
        db_path=None,
        capabilities: dict | None = None,
        on_event=None,
    ):
        self.db_path = db_path
        self.db_lock = threading.Lock()
        self.history = (
            History(db_path, check_same_thread=False) if db_path is not None else None
        )
        self.on_event = on_event
        self.clients_lock = threading.Lock()
        self.active_clients = 0
        self.handlers: set[_BridgeHandler] = set()
        self.capabilities = capabilities or {
            "scenes": [
                "combat",
                "neow",
                "map",
                "combat_reward",
                "card_reward",
                "boss_relic",
                "chest",
                "proceed",
                "campfire",
                "shop",
                "event",
                "upgrade",
                "remove",
                "transform",
            ],
            "acts": [1],
            "characters": ["IRONCLAD"],
            "read_only_default": True,
        }
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tcp-decision")
        self._thread: threading.Thread | None = None
        super().__init__(address, _BridgeHandler)

    def emit(self, event: dict):
        if self.on_event is not None:
            try:
                self.on_event(event)
            except Exception:
                return

    def set_all_strategies(self, strategy: Strategy):
        with self.clients_lock:
            current = list(self.handlers)
        for handler in current:
            handler.apply_strategy(strategy)

    def start_background(self):
        self._thread = threading.Thread(
            target=self.serve_forever,
            kwargs={"poll_interval": 0.15},
            name="spirepilot-tcp-server",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop_background(self):
        self.shutdown()
        self.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def server_close(self):
        try:
            self.pool.shutdown(wait=False, cancel_futures=True)
        finally:
            if self.history is not None:
                with self.db_lock:
                    self.history.db.close()
                    self.history = None
            super().server_close()


class _BridgeHandler(socketserver.BaseRequestHandler):
    def setup(self):
        self.request.settimeout(30.0)
        self.send_lock = threading.Lock()
        self.conn = _ConnectionState()
        self._registered = False

    def _send(self, payload: dict):
        frame = encode_frame(payload)
        with self.send_lock:
            self.request.sendall(frame)

    def apply_strategy(self, strategy: Strategy):
        with self.conn.lock:
            self.conn.cancel_active()
            self.conn.strategy = strategy
            self.conn.strategy_rev += 1
            rev = self.conn.strategy_rev
        try:
            self._send(
                {
                    "type": "strategy_ack",
                    "strategy_rev": rev,
                    "mode": strategy.mode,
                    "focus": strategy.focus,
                }
            )
        except OSError:
            return

    def handle(self):
        try:
            while True:
                try:
                    msg = decode_frame(self.request)
                except socket.timeout:
                    continue
                except (EOFError, OSError):
                    break
                except ValueError as err:
                    try:
                        self._send({"type": "error", "reason": str(err)})
                    except OSError:
                        pass
                    break
                self._dispatch(msg)
        finally:
            with self.conn.lock:
                self.conn.cancel_active()
            if self._registered:
                with self.server.clients_lock:
                    self.server.active_clients = max(0, self.server.active_clients - 1)
                    self.server.handlers.discard(self)
                    remaining = self.server.active_clients
                self.server.emit({"type": "disconnected", "active_clients": remaining})

    def _dispatch(self, msg: dict):
        mtype = msg.get("type")
        if mtype == "hello":
            proto = msg.get("protocol")
            if proto != PROTOCOL_VERSION:
                self._send(
                    {
                        "type": "error",
                        "reason": f"协议版本不匹配 · 期望 {PROTOCOL_VERSION}",
                    }
                )
                return
            with self.conn.lock:
                self.conn.session = str(msg.get("session") or "")
            if not self._registered:
                self._registered = True
                with self.server.clients_lock:
                    self.server.active_clients += 1
                    self.server.handlers.add(self)
                    count = self.server.active_clients
                self.server.emit(
                    {
                        "type": "connected",
                        "session": self.conn.session,
                        "active_clients": count,
                    }
                )
            self._send(
                {
                    "type": "hello_ack",
                    "protocol": PROTOCOL_VERSION,
                    "session": self.conn.session,
                    "engine": "rules",
                    "engine_version": __version__,
                    "capabilities": self.server.capabilities,
                }
            )
            return

        if mtype == "ping":
            self._send({"type": "pong", "ts_ms": time.time_ns() // 1_000_000})
            return

        if mtype == "invalidate":
            with self.conn.lock:
                self.conn.cancel_active()
                ver = msg.get("version")
                if isinstance(ver, int) and ver >= self.conn.latest_version:
                    self.conn.latest_version = ver
                self.conn.latest_decision_id = ""
                session = self.conn.session
            self.server.emit(
                {
                    "type": "invalidate",
                    "session": session,
                    "version": msg.get("version", 0),
                    "phase": str(msg.get("phase") or "busy"),
                }
            )
            return

        if mtype == "set_strategy":
            mode = msg.get("mode", "auto")
            focus = msg.get("focus")
            try:
                strategy = Strategy(mode, focus)
            except ValueError as err:
                self._send({"type": "error", "reason": str(err)})
                return
            self.apply_strategy(strategy)
            return

        if mtype == "action_event":
            if self.server.history is not None:
                with self.server.db_lock:
                    try:
                        self.server.history.log_action(
                            recorded_ms=int(
                                msg.get("recorded_ms") or time.time_ns() // 1_000_000
                            ),
                            session=str(msg.get("session") or self.conn.session),
                            run=str(msg.get("run") or self.conn.run),
                            version=int(msg.get("version") or 0),
                            decision_id=str(msg.get("decision_id") or ""),
                            strategy_rev=int(msg.get("strategy_rev") or 0),
                            engine=str(msg.get("engine") or "rules"),
                            action_id=str(msg.get("action_id") or ""),
                            actor=str(msg.get("actor") or "unknown"),
                            status=str(msg.get("status") or "observed"),
                            next_version=msg.get("next_version"),
                            reason=str(msg.get("reason") or ""),
                            payload=(
                                msg.get("payload")
                                if isinstance(msg.get("payload"), dict)
                                else None
                            ),
                        )
                    except sqlite3.Error:
                        pass
            self._send(
                {
                    "type": "action_ack",
                    "decision_id": str(msg.get("decision_id") or ""),
                    "action_id": str(msg.get("action_id") or ""),
                    "status": "recorded",
                }
            )
            return

        if mtype == "decision_request":
            self._handle_decision(msg)
            return

        self._send({"type": "error", "reason": f"未知消息类型 · {mtype}"})

    def _handle_decision(self, msg: dict):
        decision_id = str(msg.get("decision_id") or "")
        version = int(msg.get("version") or 0)
        state = msg.get("state")
        legal_actions = msg.get("legal_actions")
        run = str(
            msg.get("run")
            or (state.get("run") if isinstance(state, dict) else "")
            or ""
        )
        session = str(msg.get("session") or self.conn.session)
        req_rev = msg.get("strategy_rev")

        with self.conn.lock:
            if run and self.conn.run and run != self.conn.run:
                self.conn.strategy = Strategy()
                self.conn.strategy_rev += 1
            if run:
                self.conn.run = run
            if isinstance(req_rev, int) and req_rev < self.conn.strategy_rev:
                self._send(
                    {
                        "type": "decision_stale",
                        "decision_id": decision_id,
                        "strategy_rev": self.conn.strategy_rev,
                    }
                )
                return
            self.conn.cancel_active()
            stop = threading.Event()
            self.conn.active_cancel = stop
            self.conn.latest_decision_id = decision_id
            self.conn.latest_version = max(self.conn.latest_version, version)
            strategy = self.conn.strategy
            rev = self.conn.strategy_rev

        def compute():
            decision = evaluate(
                state,
                strategy,
                decision_id=decision_id,
                strategy_rev=rev,
                legal_actions=legal_actions,
                cancelled=stop.is_set,
            )
            if stop.is_set():
                return
            with self.conn.lock:
                if (
                    self.conn.latest_decision_id != decision_id
                    or self.conn.strategy_rev != rev
                ):
                    return
            if (
                self.server.history is not None
                and isinstance(state, dict)
                and version >= 1
            ):
                now_ms = time.time_ns() // 1_000_000
                frame = Frame(
                    session or "tcp", version, version, now_ms, "ready", state, True
                )
                with self.server.db_lock:
                    try:
                        self.server.history.save(frame)
                        raw_result = (
                            decision.raw_combat
                            if decision.raw_combat is not None
                            else decision.raw_advice
                        )
                        if raw_result is not None:
                            self.server.history.record(frame, raw_result)
                    except sqlite3.Error:
                        pass
            self.server.emit(
                {
                    "type": "decision",
                    "session": session or "tcp",
                    "version": version,
                    "state": state,
                    "decision": decision,
                }
            )
            response = {
                "type": "decision_response",
                "session": session,
                "version": version,
            }
            response.update(decision.to_wire())
            try:
                self._send(response)
            except OSError:
                return

        self.server.pool.submit(compute)


def serve_forever(address=TCP_ADDRESS, *, db_path=None):
    with DecisionTCPServer(address, db_path=db_path) as server:
        server.serve_forever(poll_interval=0.2)

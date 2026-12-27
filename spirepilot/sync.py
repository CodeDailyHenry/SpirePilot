"""One-way localhost feed with self-contained heartbeats and local replay storage."""

import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from . import __version__
from .combat import Result
from .planning import TITLES, Advice

ADDRESS = ("127.0.0.1", 47321)
TIMEOUT_MS = 1600
PHASES = {
    "idle": "等待进入战斗或选择奖励",
    "busy": "出牌或结算中，等待局面稳定",
    "screen": "正在选择或查看其他界面",
    "hidden": "意图不可见，已暂停推荐",
    "mode": "暂未支持特殊模式",
    "error": "采集异常，等待下一次同步",
    "ready": "局面已同步",
}


@dataclass(frozen=True)
class Frame:
    session: str
    seq: int
    version: int
    sent_ms: int
    phase: str
    state: dict | None
    choices: bool = False


def decode(raw: bytes) -> Frame:
    if len(raw) > 60000:
        raise ValueError("局面过大")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except RecursionError as exc:
        raise ValueError("局面嵌套过深") from exc
    if (
        not isinstance(obj, dict)
        or type(obj.get("schema")) is not int
        or obj["schema"] != 1
    ):
        raise ValueError("不支持的协议版本")
    for key in ("seq", "version", "sent_ms"):
        n = obj.get(key)
        if type(n) is not int or not 1 <= n < 2**63:
            raise ValueError(f"无效编号 · {key}")
    session, phase, state = obj.get("session"), obj.get("phase"), obj.get("state")
    if not isinstance(session, str) or not 1 <= len(session) <= 64:
        raise ValueError("无效会话")
    if not isinstance(phase, str) or phase not in PHASES:
        raise ValueError("无效采集阶段")
    if (phase == "ready" and not isinstance(state, dict)) or (
        phase != "ready" and state is not None
    ):
        raise ValueError("局面与阶段不匹配")
    return Frame(
        session,
        obj["seq"],
        obj["version"],
        obj["sent_ms"],
        phase,
        state,
        obj.get("choices") is True,
    )


class Feed:
    """Keep object identity only for matching heartbeats. Old jobs hold the old object."""

    def __init__(self):
        self.current: Frame | None = None
        self._last: Frame | None = None
        self.message = "等待本机采集器"

    def _clear(self, message):
        changed = self.current is not None or self.message != message
        self.current = None
        self.message = message
        return changed

    def accepts(self, source):
        return source is not None and self.current is source and source.phase == "ready"

    def expire(self, now_ms):
        if self.current and abs(now_ms - self._last.sent_ms) > TIMEOUT_MS:
            return self._clear("心跳超时，等待重新同步")
        return False

    def receive(self, raw, now_ms):
        changed = self.expire(now_ms)
        try:
            frame = decode(raw)
        except ValueError:
            return self._clear("数据格式异常，等待重新同步") or changed
        if abs(frame.sent_ms - now_ms) > TIMEOUT_MS:
            return changed
        last = self._last
        if last and last.session != frame.session and self.current:
            return changed
        if last and last.session == frame.session:
            if frame.seq <= last.seq or frame.version < last.version:
                return changed
            if frame.version == last.version:
                if frame.phase != last.phase or frame.state != last.state:
                    return self._clear("同一版本数据冲突，等待重新同步")
                self._last = frame
                if self.current:
                    return changed
        self._last = self.current = frame
        self.message = PHASES[frame.phase]
        if frame.phase == "idle" and not frame.choices:
            self.message = "等待进入战斗。采集器仅支持战斗。\n如需鲸鱼和地图建议，请退出游戏并运行 install-mod.cmd。"
        return True


class History:
    """The GUI thread owns the connection. Record only stable snapshots."""

    def __init__(self, path, *, check_same_thread: bool = True):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(
            path,
            timeout=0.1 if check_same_thread else 1.0,
            check_same_thread=check_same_thread,
        )
        self.db.execute("""CREATE TABLE IF NOT EXISTS frames(
            id INTEGER PRIMARY KEY, session TEXT, version INTEGER, sent_ms INTEGER,
            snapshot TEXT NOT NULL, advice TEXT, engine TEXT, UNIQUE(session, version))""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS actions(
            id INTEGER PRIMARY KEY, recorded_ms INTEGER, session TEXT, run TEXT,
            version INTEGER, decision_id TEXT, strategy_rev INTEGER, engine TEXT,
            action_id TEXT, actor TEXT, status TEXT, next_version INTEGER,
            reason TEXT, payload TEXT)""")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def log_action(
        self,
        *,
        recorded_ms: int,
        session: str,
        run: str = "",
        version: int = 0,
        decision_id: str = "",
        strategy_rev: int = 0,
        engine: str = "rules",
        action_id: str = "",
        actor: str = "unknown",
        status: str = "observed",
        next_version: int | None = None,
        reason: str = "",
        payload: dict | None = None,
    ):
        with self.db:
            self.db.execute(
                """INSERT INTO actions
                (recorded_ms, session, run, version, decision_id, strategy_rev, engine,
                 action_id, actor, status, next_version, reason, payload)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    recorded_ms,
                    session,
                    run,
                    version,
                    decision_id,
                    strategy_rev,
                    engine,
                    action_id,
                    actor,
                    status,
                    next_version,
                    reason,
                    json.dumps(payload, ensure_ascii=False) if payload else None,
                ),
            )

    def recent_actions(self, limit=200):
        rows = self.db.execute(
            """SELECT id, recorded_ms, session, run, version, decision_id, strategy_rev,
                      engine, action_id, actor, status, next_version, reason
               FROM actions ORDER BY id DESC LIMIT ?""",
            (limit,),
        )
        return list(rows)

    def save(self, frame: Frame):
        if frame.phase != "ready":
            return
        with self.db:
            self.db.execute(
                """INSERT OR IGNORE INTO frames
                (session, version, sent_ms, snapshot, engine) VALUES (?,?,?,?,?)""",
                (
                    frame.session,
                    frame.version,
                    frame.sent_ms,
                    json.dumps(frame.state, ensure_ascii=False),
                    __version__,
                ),
            )

    def record(self, frame: Frame, result: Result | Advice):
        with self.db:
            self.db.execute(
                "UPDATE frames SET advice=? WHERE session=? AND version=?",
                (
                    json.dumps(asdict(result), ensure_ascii=False),
                    frame.session,
                    frame.version,
                ),
            )

    def recent(self, limit=200):
        rows = self.db.execute(
            "SELECT id, sent_ms, version, snapshot FROM frames ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        entries = []
        for key, sent, version, raw in rows:
            try:
                scene = json.loads(raw).get("scene", "combat")
                title = "战斗" if scene == "combat" else TITLES.get(scene, "未知")
            except (ValueError, TypeError, AttributeError, RecursionError):
                title = "未知"
            entries.append((key, sent, version, title))
        return entries

    def read(self, row_id):
        row = self.db.execute(
            "SELECT snapshot, advice FROM frames WHERE id=?", (row_id,)
        ).fetchone()
        if not row:
            raise ValueError("找不到回放记录")
        snapshot, advice = row
        return json.loads(snapshot), json.loads(advice) if advice else None

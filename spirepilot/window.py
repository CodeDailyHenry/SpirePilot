"""Poll a loopback socket and publish only the current view's background result."""

import json
import queue
import socket
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import __version__, views
from .builds import MODES, Strategy, focuses_for
from .combat import search
from .decision import evaluate
from .model import Unsupported, parse_state
from .planning import historical
from .presentation import summary
from .server import DecisionTCPServer
from .sync import ADDRESS, PHASES, Feed, Frame
from .views import box, label, row

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SCENES = [
    ("力量翻倍  ·  单体斩杀", "strength.json"),
    ("双目标  ·  残血防守", "targets.json"),
    ("上勾拳  ·  第 2 层 v64", "uppercut_v64.json"),
    ("鲸鱼开局  ·  四选一", "neow.json"),
    ("地图选路  ·  低血量分岔", "map.json"),
    ("卡牌奖励  ·  补充群攻", "card_reward.json"),
    ("卡牌奖励  ·  第 1 层 v69", "card_reward_v69.json"),
    ("构筑对比  ·  力量与烧牌", "build_mix.json"),
    ("篝火  ·  休息与锻造", "campfire.json"),
    ("商店  ·  购买与离开", "shop.json"),
    ("事件  ·  大鱼", "event.json"),
    ("静默猎手  ·  毒系催化剂斩杀", "silent_poison.json"),
    ("故障机器人  ·  黑暗球双重释放", "defect_orbs.json"),
    ("观者  ·  平静转愤怒连招", "watcher_stance.json"),
    ("第四章心脏  ·  黑暗镣铐压制连击", "act4_heart.json"),
]


class Window(QWidget):
    def __init__(self, history, address=ADDRESS, *, tcp_address=None, source_mode="auto"):
        super().__init__()
        self.history = history
        self.feed = Feed()
        self.source_mode = source_mode
        self.active_source = "v1" if source_mode != "v2" else "v2"
        self.tcp_connected = False
        self._v2_events: queue.Queue = queue.Queue()
        self.tcp_server: DecisionTCPServer | None = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="decision")
        self.job = None
        self.busy_notice = QTimer(self)
        self.busy_notice.setSingleShot(True)
        self.busy_notice.timeout.connect(self.show_busy_status)
        self.calculating = QTimer(self)
        self.calculating.setSingleShot(True)
        self.calculating.timeout.connect(self.show_pending_board)
        self.error = ""
        self.mode = 0
        self.live_run = None
        self.strategy_rev = 0
        # Separate controls for live play, sandbox examples and replay experiments.
        self.strategies = [Strategy(), Strategy(), Strategy()]
        self.mode_chars = ["IRONCLAD", "IRONCLAD", "IRONCLAD"]
        self._focus_char = "IRONCLAD"
        self.sock = None
        if source_mode != "v2":
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                self.sock.bind(address)
                self.sock.setblocking(False)
            except OSError:
                self.sock.close()
                self.sock = None
                self.feed.message = f"无法监听端口 {address[1]}，请检查助手是否已运行"
        if tcp_address is not None and source_mode in ("auto", "v2"):
            try:
                self.tcp_server = DecisionTCPServer(
                    tcp_address, db_path=None, on_event=self._v2_events.put
                ).start_background()
            except OSError:
                self.tcp_server = None
                if source_mode == "v2":
                    self.feed.message = (
                        f"无法监听 TCP 端口 {tcp_address[1]}，请检查后台服务是否已运行"
                    )

        self.setObjectName("window")
        self.setWindowTitle(f"SpirePilot  ·  决策助手  {__version__}")
        self.setWindowIcon(QIcon(views.emblem(48)))
        self.setStyleSheet(
            Path(__file__).with_name("style.qss").read_text(encoding="utf-8")
        )
        self.setMinimumSize(420, 430)
        self.resize(480, min(825, self.screen().availableGeometry().height() - 42))
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(11)
        head = row(root)
        logo = label("")
        logo.setPixmap(views.emblem(30))
        head.addWidget(logo)
        head.addWidget(label("SpirePilot", "brand"))
        head.addStretch()
        self.status = label("", "status")
        head.addWidget(self.status)
        self.pin = QPushButton("置顶")
        self.pin.setCheckable(True)
        self.pin.toggled.connect(self.toggle_pin)
        head.addWidget(self.pin)

        tabs = box(root, "tabs", 4, 4, True)
        self.group = QButtonGroup(self)
        self.modes = []
        for i, title in enumerate(("实时辅助", "示例局面", "历史回放")):
            button = QPushButton(title)
            button.setCheckable(True)
            button.setObjectName("tab")
            self.group.addButton(button, i)
            tabs.addWidget(button, 1)
            self.modes.append(button)
        self.group.idClicked.connect(self.select)
        self.modes[0].setChecked(True)
        self.picker = QComboBox()
        self.picker.currentIndexChanged.connect(self.refresh)
        root.addWidget(self.picker)
        controls = row(root)
        self.scope = label("", "section")
        controls.addWidget(self.scope)
        self.policy = QComboBox()
        self.focus = QComboBox()
        for widget, options, title in (
            (self.policy, MODES, "构筑模式"),
            (self.focus, focuses_for("IRONCLAD"), "目标流派"),
        ):
            widget.setAccessibleName(title)
            for key, title in options.items():
                widget.addItem(title, key)
            widget.currentIndexChanged.connect(self.change_strategy)
            controls.addWidget(widget, 1)
        self.policy.setToolTip(
            "智能构筑跟随牌组。偏好流派可建议转向。锁定流派保持目标。"
        )
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)
        views.divider(root)
        footer = row(root)
        footer.addWidget(label("本机只读", "muted"))
        self.info = label("", "small", True)
        footer.addWidget(self.info, 1)
        opacity = QSlider(Qt.Horizontal)
        opacity.setRange(55, 100)
        opacity.setValue(100)
        opacity.setToolTip("窗口透明度")
        opacity.setFixedWidth(66)
        opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100))
        footer.addWidget(opacity)
        self.select(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(30)

    def toggle_pin(self, value):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, value)
        self.show()

    def select(self, index):
        if self.mode != index and index == 0:
            self.scroll.setWidget(QWidget())
            self.scroll.verticalScrollBar().setValue(0)
        self.mode = index
        self.show_strategy()
        self.picker.blockSignals(True)
        self.picker.clear()
        if index == 1:
            for title, path in SCENES:
                self.picker.addItem(title, path)
        elif index == 2:
            for key, sent, version, title in self.history.recent():
                stamp = datetime.fromtimestamp(sent / 1000).strftime("%m-%d  %H:%M:%S")
                self.picker.addItem(
                    f"#{key}    {stamp}    ·    {title} v{version}", key
                )
        self.picker.setVisible(self.picker.count() > 0)
        self.picker.blockSignals(False)
        self.refresh()

    def _populate_focuses(self, character: str):
        if character == self._focus_char:
            return
        self._focus_char = character
        self.focus.blockSignals(True)
        self.focus.clear()
        for key, title in focuses_for(character).items():
            self.focus.addItem(title, key)
        self.focus.blockSignals(False)

    def sync_character(self, character: str):
        if not isinstance(character, str) or not character:
            return
        allowed = focuses_for(character)
        if self.mode_chars[self.mode] != character:
            self.mode_chars[self.mode] = character
            cur = self.strategies[self.mode]
            if cur.focus and cur.focus not in allowed:
                self.strategies[self.mode] = Strategy()
        self.show_strategy()

    def show_strategy(self):
        char = self.mode_chars[self.mode]
        self._populate_focuses(char)
        strategy = self.strategies[self.mode]
        self.scope.setText(("本局策略", "示例策略", "重算策略")[self.mode])
        active = self.mode != 0 or self.live_run is not None
        self.policy.setEnabled(active)
        self.focus.setEnabled(active and strategy.focus is not None)
        self.focus.setPlaceholderText("跟随牌组")
        for widget, value in (
            (self.policy, strategy.mode),
            (self.focus, strategy.focus),
        ):
            widget.blockSignals(True)
            widget.setCurrentIndex(widget.findData(value) if value else -1)
            widget.blockSignals(False)

    def change_strategy(self):
        mode = self.policy.currentData()
        allowed = focuses_for(self.mode_chars[self.mode])
        default_focus = next(iter(allowed))
        picked = self.focus.currentData()
        focus = None if mode == "auto" else (picked if picked in allowed else default_focus)
        self.strategies[self.mode] = Strategy(mode, focus)
        self.strategy_rev += 1
        if self.mode == 0 and self.tcp_server is not None and self.tcp_connected:
            self.tcp_server.set_all_strategies(self.strategies[0])
        self.show_strategy()
        self.refresh()

    def cancel(self):
        self.busy_notice.stop()
        self.calculating.stop()
        if self.job:
            stop, future, _, _, _ = self.job
            stop.set()
            future.cancel()
            self.job = None

    def show_busy_status(self):
        frame = self.feed.current
        if self.mode == 0 and frame and frame.phase == "busy":
            self.status.setText(f"●  结算中   v{frame.version}")

    def show_pending_board(self):
        if self.job and not self.job[1].done():
            self.render(self.job[3])

    def pause_board(self):
        pane = self.scroll.widget()
        if isinstance(pane, views.BattlePane):
            pane.pause()
            self.info.setText(self.error or "上次局面 · 推荐已暂停")
            return True
        return False

    def refresh(self):
        self.cancel()
        recorded = None
        frame = self.feed.current if self.mode == 0 else None
        try:
            if self.mode == 0:
                self.status.setText(
                    "●  等待连接" if not frame else f"●  已连接   v{frame.version}"
                )
                if frame and frame.phase == "busy":
                    # Invalidate immediately. Only the visual notice is delayed.
                    if not self.pause_board():
                        self.scroll.setWidget(label("正在同步局面", "muted"))
                        self.info.setText(self.error or "仅提供建议，由你操作")
                    self.busy_notice.start(450)
                    return
                if not self.feed.accepts(frame):
                    self.render(message=self.feed.message)
                    return
                raw = frame.state
            elif self.mode == 1:
                self.status.setText("●  离线示例")
                path = EXAMPLES / self.picker.currentData()
                raw = json.loads(path.read_text(encoding="utf-8"))
            else:
                self.status.setText("●  回放重算")
                if not self.picker.count():
                    self.render(message="暂无回放，连接后自动保存稳定局面")
                    return
                raw, saved = self.history.read(self.picker.currentData())
                recorded = historical(saved)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.render(message=f"无法读取局面 · {error}")
            return
        if isinstance(raw, dict) and isinstance(raw.get("character"), str):
            self.sync_character(raw["character"])
        if isinstance(raw, dict) and raw.get("scene", "combat") != "combat":
            decision = evaluate(
                raw,
                self.strategies[self.mode],
                decision_id=f"ui-{frame.version}" if frame else "ui-offline",
                strategy_rev=self.strategy_rev,
            )
            if decision.status == "unsupported" or decision.raw_advice is None:
                self.render(message=f"暂停推荐 · {decision.error or decision.reason}")
                return
            advice = decision.raw_advice
            if frame:
                self.record(frame, advice)
            self.scroll.setWidget(views.ChoicePane(raw, advice, recorded))
            self.scroll.verticalScrollBar().setValue(0)
            self.info.setText(self.error or "按当前资源比较 · 仅供参考")
            return
        try:
            parse_state(raw)
        except Unsupported as error:
            self.render(raw, message=f"暂停推荐 · {error}")
            return
        if frame:
            if not self.pause_board():
                self.render(raw)
        else:
            self.render(raw)
        stop = Event()
        rev = self.strategy_rev
        future = self.pool.submit(
            evaluate,
            raw,
            self.strategies[self.mode],
            decision_id=f"ui-{frame.version}" if frame else "ui-offline",
            strategy_rev=rev,
            cancelled=stop.is_set,
            combat_search=search,
        )
        self.job = stop, future, frame, raw, rev
        # Quick searches should paint just the final view, not a flash of loading UI.
        if frame:
            self.calculating.start(85)

    def tick(self):
        now = time.time_ns() // 1_000_000
        changed = False
        while True:
            try:
                event = self._v2_events.get_nowait()
            except queue.Empty:
                break
            etype = event.get("type")
            if etype == "connected":
                self.tcp_connected = True
                self.active_source = "v2"
            elif etype == "disconnected":
                self.tcp_connected = event.get("active_clients", 0) > 0
                if not self.tcp_connected and self.source_mode == "auto":
                    self.active_source = "v1"
            elif etype == "invalidate" and self.active_source == "v2":
                phase = event.get("phase", "busy")
                if phase not in PHASES:
                    phase = "busy"
                frame = Frame(
                    event.get("session") or "tcp",
                    int(event.get("version") or 1),
                    int(event.get("version") or 1),
                    now,
                    phase,
                    None,
                    True,
                )
                self.feed.current = self.feed._last = frame
                self.feed.message = PHASES[phase]
                changed = True
            elif etype == "action_event":
                rec = event.get("record")
                if isinstance(rec, dict):
                    try:
                        self.history.log_action(**rec)
                    except (sqlite3.Error, UnicodeError, TypeError):
                        self.error = "操作记录写入失败"
            elif etype == "strategy" and self.active_source == "v2":
                try:
                    synced = Strategy(event.get("mode", "auto"), event.get("focus"))
                except ValueError:
                    synced = None
                if synced is not None and synced != self.strategies[0]:
                    self.strategies[0] = synced
                    self.strategy_rev += 1
                    if self.mode == 0:
                        self.show_strategy()
                        changed = True
            elif etype == "decision" and self.active_source == "v2":
                state = event.get("state")
                decision = event.get("decision")
                if isinstance(state, dict):
                    frame = Frame(
                        event.get("session") or "tcp",
                        int(event.get("version") or 1),
                        int(event.get("version") or 1),
                        now,
                        "ready",
                        state,
                        True,
                    )
                    self.feed.current = self.feed._last = frame
                    self.feed.message = PHASES["ready"]
                    run = state.get("run")
                    if (
                        isinstance(run, str)
                        and run
                        and self.live_run != (frame.session, run)
                    ):
                        self.live_run = (frame.session, run)
                        self.strategies[0] = Strategy()
                        if self.mode == 0:
                            self.show_strategy()
                    try:
                        self.history.save(frame)
                        if decision is not None:
                            raw_res = (
                                decision.raw_combat
                                if decision.raw_combat is not None
                                else decision.raw_advice
                            )
                            if raw_res is not None:
                                self.history.record(frame, raw_res)
                    except (sqlite3.Error, UnicodeError):
                        self.error = "回放写入失败"
                    changed = True

        if self.active_source != "v2":
            changed = self.feed.expire(now) or changed
        if self.sock:
            for _ in range(64):
                try:
                    packet, _ = self.sock.recvfrom(65535)
                except BlockingIOError:
                    break
                except OSError:
                    self.sock.close()
                    self.sock = None
                    if self.active_source != "v2":
                        self.feed = Feed()
                        self.feed.message = "监听中断，请重新启动助手"
                        changed = True
                    break
                if self.active_source == "v2":
                    # Enforce single live data source: ignore UDP v1 while TCP v2 is active.
                    continue
                if self.feed.receive(packet, now):
                    changed = True
                    if self.feed.accepts(self.feed.current):
                        frame = self.feed.current
                        run = frame.state.get("run")
                        if (
                            isinstance(run, str)
                            and run
                            and self.live_run != (frame.session, run)
                        ):
                            self.live_run = (frame.session, run)
                            self.strategies[0] = Strategy()
                            if self.mode == 0:
                                self.show_strategy()
                        try:
                            self.history.save(self.feed.current)
                        except (sqlite3.Error, UnicodeError):
                            self.error = "回放写入失败"
        if changed and self.mode == 0:
            self.refresh()
        if not self.job or not self.job[1].done():
            return
        _, future, source, raw, rev = self.job
        self.job = None
        self.calculating.stop()
        if rev != self.strategy_rev:
            return
        if source and not self.feed.accepts(source):
            return
        try:
            decision = future.result()
        except Exception as error:
            self.render(raw, message=f"计算已暂停 · {error}")
            return
        if decision.status == "unsupported" or decision.raw_combat is None:
            self.render(raw, message=f"暂停推荐 · {decision.error or decision.reason}")
            return
        result = decision.raw_combat
        if source:
            self.record(source, result)
        self.render(raw, result=result)

    def record(self, frame, answer):
        try:
            self.history.record(frame, answer)
        except (sqlite3.Error, UnicodeError):
            self.error = "回放写入失败"

    def render(self, raw=None, result=None, message=""):
        self.info.setText(
            self.error or (summary(result) if result else "仅提供建议，由你操作")
        )
        if raw is None:
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 4, 0)
            views.waiting(
                layout,
                message,
                self.modes[1].click,
                self.mode != 0 or self.feed.current is not None,
            )
            layout.addStretch()
        else:
            try:
                content = views.BattlePane(raw, result, message)
            except (KeyError, AttributeError, TypeError, ValueError):
                # Bad frames may not even contain enough fields for read-only display.
                self.render(message=message or "局面数据异常")
                return
        bar = self.scroll.verticalScrollBar()
        position = bar.value() if self.mode == 0 and raw is not None else 0
        self.scroll.setWidget(content)
        bar.setValue(position)

    def closeEvent(self, event):
        self.timer.stop()
        self.cancel()
        self.pool.shutdown(wait=False, cancel_futures=True)
        if self.tcp_server is not None:
            self.tcp_server.stop_background()
            self.tcp_server = None
        if self.sock:
            self.sock.close()
        super().closeEvent(event)

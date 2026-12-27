import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from .builds import FOCUSES, Strategy
from .capabilities import GOALS
from .decision import evaluate
from .model import Unsupported
from .planning import TITLES, historical
from .presentation import line, outcome, reason, summary
from .server import TCP_ADDRESS, serve_forever
from .sync import ADDRESS, History

DEFAULT_DB = (
    Path(os.getenv("LOCALAPPDATA", Path.home())) / "SpirePilot" / "history.sqlite3"
)


def _register_packaged_server():
    if not getattr(sys, "frozen", False):
        return
    try:
        marker = (
            Path(os.getenv("LOCALAPPDATA", Path.home())) / "SpirePilot" / "server.path"
        )
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(Path(sys.executable).resolve()), encoding="utf-8")
    except OSError:
        return


def analyze(raw, strategy=Strategy()):
    decision = evaluate(raw, strategy)
    if decision.status == "unsupported":
        raise Unsupported(decision.error or decision.reason)
    if decision.raw_advice is not None:
        advice = decision.raw_advice
        print(TITLES[advice.scene], advice.note)
        print(strategy.label, advice.build)
        for i, item in enumerate(advice.options):
            flag = (
                advice.recommendation
                if i == advice.pick or i in advice.tied
                else ("可选" if item.enabled else "不可选")
            )
            print(f"{i + 1}. {flag}  {item.label}  ·  {item.reason}")
            if item.path:
                print(" → ".join(item.path))
        return
    result = decision.raw_combat
    for i, candidate in enumerate(result.candidates, 1):
        title = (
            "直接结束的基准"
            if not candidate.steps and result.conditional
            else line(candidate)
        )
        print(f"{i}. {title}  ·  {outcome(candidate)}")
    for event in result.best.steps:
        slot = event.action.slot
        source = (
            f"药水 {slot}"
            if event.action.potion
            else (f"手牌 {slot}" if slot <= 10 else "新生成的牌")
        )
        print(f"{source}  {event.name}  ·  " + "，".join(event.events))
    print(reason(result))
    print(summary(result))


def main():
    parser = argparse.ArgumentParser(description="SpirePilot 只读决策助手")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="本地回放数据库")
    parser.add_argument(
        "--port", type=int, default=ADDRESS[1], help="本机 UDP 监听端口，默认 47321"
    )
    parser.add_argument(
        "--serve-port",
        type=int,
        default=TCP_ADDRESS[1],
        help="本机 TCP v2 决策服务端口，默认 47322",
    )
    parser.add_argument(
        "--source",
        choices=("auto", "v1", "v2"),
        default="auto",
        help="桌面实时数据源选择，默认 auto（v2 优先，单数据源）",
    )
    parser.add_argument(
        "--goal",
        choices=tuple(GOALS),
        default="act3",
        help="整局目标：act3（默认，通关第三章）或 heart（集齐钥匙击杀心脏）",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="打开示例窗口")
    mode.add_argument("--serve", action="store_true", help="启动无界面 TCP v2 决策服务")
    mode.add_argument("--analyze", type=Path, help="在终端分析 JSON 局面")
    mode.add_argument("--list", action="store_true", help="列出最近的回放")
    mode.add_argument("--replay", type=int, help="在终端重新分析指定记录")
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument("--prefer", choices=FOCUSES, help="分析时偏好流派")
    policy.add_argument("--lock", choices=FOCUSES, help="分析时锁定流派")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.serve_port <= 65535:
        parser.error("无效的本机端口")
    strategy = Strategy()
    if args.prefer or args.lock:
        if args.analyze is None and args.replay is None:
            parser.error("命令行策略仅用于 --analyze 或 --replay")
        strategy = Strategy(
            "prefer" if args.prefer else "lock", args.prefer or args.lock
        )
    try:
        _register_packaged_server()
        if args.serve:
            serve_forever((TCP_ADDRESS[0], args.serve_port), db_path=args.db)
            return 0
        if args.analyze:
            raw = json.loads(args.analyze.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict) and "goal" not in raw:
                raw["goal"] = args.goal
            analyze(raw, strategy)
            return 0
        with History(args.db) as history:
            if args.list:
                for key, sent, version, title in history.recent():
                    print(
                        key, datetime.fromtimestamp(sent / 1000), title, f"v{version}"
                    )
                return 0
            if args.replay is not None:
                raw, saved = history.read(args.replay)
                if isinstance(raw, dict) and raw.get("scene", "combat") != "combat":
                    print(historical(saved))
                    print("当前重算")
                analyze(raw, strategy)
                return 0
            from PySide6.QtWidgets import QApplication
            from .window import Window

            app = QApplication([])
            app.setStyle("Fusion")
            ui = Window(
                history,
                (ADDRESS[0], args.port),
                tcp_address=(TCP_ADDRESS[0], args.serve_port),
                source_mode=args.source,
            )
            if args.demo:
                ui.modes[1].click()
            ui.show()
            return app.exec()
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"无法处理 · {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())

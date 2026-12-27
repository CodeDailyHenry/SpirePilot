import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from .combat import search
from .model import parse_state
from .planning import TITLES, decide
from .presentation import line, outcome, reason, summary
from .sync import History

DEFAULT_DB = (
    Path(os.getenv("LOCALAPPDATA", Path.home())) / "SpirePilot" / "history.sqlite3"
)


def analyze(raw):
    if isinstance(raw, dict) and raw.get("scene", "combat") != "combat":
        advice = decide(raw)
        print(TITLES[advice.scene], advice.note)
        for i, item in enumerate(advice.options):
            flag = (
                "首选" if i == advice.pick else ("可选" if item.enabled else "不可选")
            )
            print(f"{i + 1}. {flag}  {item.label}  ·  {item.reason}")
            if item.path:
                print(" → ".join(item.path))
        return
    result = search(parse_state(raw))
    for i, candidate in enumerate(result.candidates, 1):
        print(f"{i}. {line(candidate)}  ·  {outcome(candidate)}")
    print(reason(result))
    print(summary(result))


def main():
    parser = argparse.ArgumentParser(description="SpirePilot 只读决策助手")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="本地回放数据库")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="打开示例窗口")
    mode.add_argument("--analyze", type=Path, help="在终端分析 JSON 局面")
    mode.add_argument("--list", action="store_true", help="列出最近的回放")
    mode.add_argument("--replay", type=int, help="在终端重新分析指定记录")
    args = parser.parse_args()
    try:
        if args.analyze:
            analyze(json.loads(args.analyze.read_text(encoding="utf-8-sig")))
            return 0
        with History(args.db) as history:
            if args.list:
                for key, sent, version, title in history.recent():
                    print(
                        key, datetime.fromtimestamp(sent / 1000), title, f"v{version}"
                    )
                return 0
            if args.replay is not None:
                analyze(history.read(args.replay)[0])
                return 0
            from PySide6.QtWidgets import QApplication
            from .window import Window

            app = QApplication([])
            app.setStyle("Fusion")
            ui = Window(history)
            if args.demo:
                ui.modes[1].click()
            ui.show()
            return app.exec()
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"无法处理 · {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())

"""Qt widgets for a single, immutable decision view."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .model import ATTACKS
from .presentation import card_name, intent, line, outcome, play_text, reason


def emblem(size):
    svg = b"""<svg viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg">
        <path fill="#69dfbb" d="M24 2 42 42 25 33 31 31 23 14 14 34 20 31 24 38 5 46Z"/>
        <path fill="#d2fff2" d="M24 20 28 29 24 32 20 29Z"/>
        <path stroke="#7b9eae" stroke-width="2" fill="none" d="M32 9A17 17 0 0 1 41 28M7 28A17 17 0 0 1 16 9"/>
    </svg>"""
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return pix


def label(text, kind="", wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setText(str(text))
    item.setObjectName(kind)
    item.setWordWrap(wrap)
    return item


def box(parent, kind, margin=12, gap=8, horizontal=False):
    panel = QFrame()
    panel.setObjectName(kind)
    parent.addWidget(panel)
    layout = QHBoxLayout(panel) if horizontal else QVBoxLayout(panel)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return layout


def row(parent, gap=8):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    parent.addLayout(layout)
    return layout


def divider(parent):
    rule = QFrame()
    rule.setObjectName("line")
    rule.setFixedHeight(1)
    parent.addWidget(rule)


def waiting(layout, message, demo, connected):
    panel = box(layout, "panel", 24, 14)
    panel.addSpacing(12)
    logo = label("")
    logo.setPixmap(emblem(62))
    panel.addWidget(logo, 0, Qt.AlignCenter)
    title = label(message, "title", True)
    title.setAlignment(Qt.AlignCenter)
    panel.addWidget(title)
    if not connected:
        tip = label(
            "在 ModTheSpire 启用 BaseMod 和 SpirePilot。\n进入战斗后，助手会自动读取局面。",
            "muted",
            True,
        )
        tip.setAlignment(Qt.AlignCenter)
        panel.addWidget(tip)
        show = QPushButton("查看示例局面")
        show.setObjectName("primary")
        show.clicked.connect(demo)
        panel.addWidget(show, 0, Qt.AlignCenter)
    panel.addSpacing(16)


class BattlePane(QWidget):
    """Keep the board in place during settlement, without actionable advice."""

    def __init__(self, raw, result, message):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(9)
        stats(layout, raw)

        self.decision = QFrame()
        layout.addWidget(self.decision)
        advice = QVBoxLayout(self.decision)
        advice.setContentsMargins(0, 0, 0, 0)
        if result:
            recommendation(advice, result)
        elif message:
            box(advice, "warning").addWidget(label(message, "amber", True))
        else:
            advice.addWidget(label("正在计算…", "muted"))
        board(layout, raw, result)
        self.options = None
        if result and len(result.candidates) > 1:
            self.options = QWidget()
            options = QVBoxLayout(self.options)
            options.setContentsMargins(0, 0, 0, 0)
            options.setSpacing(9)
            alternatives(options, result)
            policy = self.options.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            self.options.setSizePolicy(policy)
            layout.addWidget(self.options)
        layout.addStretch()

    def pause(self):
        if not self.isEnabled():
            return
        # Keep the exact rendered height, including wrapped text at high DPI.
        # Replace only the plan, without flashing a new message over the board.
        self.decision.setFixedHeight(self.decision.height())
        slot = self.decision.layout()
        slot.itemAt(0).widget().hide()
        placeholder = box(slot, "panel", 0, 0)
        dots = label("●   ●   ●", "small")
        dots.setAlignment(Qt.AlignCenter)
        placeholder.addWidget(dots)
        if self.options:
            self.options.hide()
        self.setEnabled(False)


def stats(layout, raw):
    p = raw["player"]
    title = row(layout)
    hero = "铁甲战士" if raw["character"] == "IRONCLAD" else str(raw["character"])
    header = label(f"{hero}   ·   进阶 {raw['ascension']}", "white")
    header.setToolTip(
        "\n".join(
            f"{r['id']}  {r['counter'] if r['counter'] >= 0 else ''}"
            for r in raw["relics"]
        )
    )
    title.addWidget(header)
    title.addStretch()
    title.addWidget(
        label(
            f"第 {raw['act']} 章   /   第 {raw['floor']} 层   /   回合 {raw['turn']}",
            "muted",
        )
    )
    strip = box(layout, "panel", 10, 8, True)
    for key, value, color in (
        ("生命", f"{p['hp']}/{p['max_hp']}", "coral"),
        ("能量", p["energy"], "amber"),
        ("格挡", p["block"], "blue"),
        ("力量", p["powers"].get("Strength", 0), "mint"),
    ):
        strip.addStretch()
        strip.addWidget(label(key, color))
        strip.addWidget(label(value, "number"))
        strip.addStretch()
    names = {
        "Weakened": "虚弱",
        "Frail": "脆弱",
        "Vulnerable": "易伤",
        "Dexterity": "敏捷",
        "Flex": "回合结束失去力量",
    }
    effects = [
        f"{name} {p['powers'][key]}"
        for key, name in names.items()
        if key in p["powers"]
    ]
    if effects:
        layout.addWidget(label("   ·   ".join(effects), "amber", True))


def recommendation(layout, result):
    best = result.best
    first = best.steps[0] if best.steps else None
    panel = box(layout, "warning" if best.outcome.lethal else "reco", 14, 8)
    title = row(panel)
    title.addWidget(label("下一步" if result.complete else "当前最佳", "mint"))
    title.addStretch()
    title.addWidget(label(outcome(best), "coral" if best.outcome.lethal else "tag"))
    action = row(panel)
    action.addWidget(
        label(play_text(first) if first else "结束回合", "action", True), 1
    )
    if first:
        action.addWidget(
            label(f"手牌 {first.action.slot}   ·   {first.cost} 费", "muted")
        )
    for i, step in enumerate(best.steps, 1):
        detail = row(panel)
        index = label(i, "step")
        index.setFixedSize(20, 20)
        index.setAlignment(Qt.AlignCenter)
        detail.addWidget(index)
        detail.addWidget(label(play_text(step), "white", True), 1)
        detail.addWidget(label("  ·  ".join(step.events), "muted", True), 1)
    panel.addWidget(label(reason(result), "", True))


def board(layout, raw, result):
    layout.addWidget(label("敌方意图", "section"))
    enemies = box(layout, "panel", 10)
    for i, enemy in enumerate(raw["enemies"], 1):
        if i > 1:
            divider(enemies)
        info = row(enemies)
        info.addWidget(label(f"{i}   {enemy['name']}", "white", True), 1)
        info.addWidget(label(f"生命 {enemy['hp']}   格挡 {enemy['block']}", "muted"))
        info.addWidget(
            label(intent(enemy), "coral" if enemy["intent"] in ATTACKS else "amber")
        )
        powers = enemy.get("powers", {})
        effects = [
            f"{name} {powers[key]}"
            for key, name in (
                ("Vulnerable", "易伤"),
                ("Curl Up", "蜷身"),
                ("Ritual", "仪式"),
            )
            if key in powers
        ]
        if effects:
            enemies.addWidget(label("   ·   ".join(effects), "muted", True))
    hand = raw["hand"]
    layout.addWidget(label(f"当前手牌   /   {len(hand)}", "section"))
    grid = QGridLayout()
    grid.setSpacing(6)
    layout.addLayout(grid)
    steps = result.best.steps if result else ()
    for i, card in enumerate(hand):
        tile = QFrame()
        chosen = steps and steps[0].action.slot == i + 1
        tile.setObjectName("chosen" if chosen else "card")
        grid.addWidget(tile, i // 5, i % 5)
        inner = QVBoxLayout(tile)
        inner.setContentsMargins(8, 6, 8, 8)
        inner.setSpacing(4)
        header = row(inner, 2)
        header.addWidget(label(f"{i + 1:02d}", "small"))
        header.addStretch()
        cost = card["cost"]
        header.addWidget(label(f"{cost} 费" if cost >= 0 else "—", "amber"))
        name = label(card_name(card), "mint" if chosen else "white", True)
        name.setAlignment(Qt.AlignCenter)
        inner.addWidget(name)
    for i in range(5):
        grid.setColumnStretch(i, 1)


def alternatives(layout, result):
    if len(result.candidates) < 2:
        return
    layout.addWidget(label("备选方案", "section"))
    choices = box(layout, "panel", 10, 9)
    for i, candidate in enumerate(result.candidates[1:]):
        if i:
            divider(choices)
        item = row(choices)
        item.addWidget(label(line(candidate), "", True), 1)
        item.addWidget(
            label(outcome(candidate), "coral" if candidate.outcome.loss else "mint")
        )

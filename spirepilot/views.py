"""Qt widgets for a single, immutable decision view."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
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

from .capabilities import CHARACTER_NAMES
from .model import ATTACKS
from .planning import TITLES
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
            "在 ModTheSpire 启用 BaseMod 和 SpirePilot。\n进入鲸鱼开局或战斗后自动同步。",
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


class RoutePreview(QWidget):
    """Show the next few reachable rows at their in-game column positions."""

    names = {
        "fight": "战斗",
        "elite": "精英",
        "burning": "强精英",
        "event": "？",
        "shop": "商店",
        "rest": "篝火",
        "chest": "宝箱",
    }

    def __init__(self, raw, best):
        super().__init__()
        self.columns = best.columns[:5]
        self.rows = []
        first = min(node["y"] for node in raw["nodes"])
        reachable = set(raw["starts"])
        for y in range(first, first + len(self.columns)):
            nodes = [n for n in raw["nodes"] if n["y"] == y and n["x"] in reachable]
            self.rows.append(nodes)
            reachable = {x for n in nodes for x in n["next"]}
        self.setFixedHeight(36 * len(self.rows) + 20)
        self.setAccessibleName("从下往上，推荐路线" + "，".join(best.path))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        font = painter.font()
        font.setPixelSize(12)
        painter.setFont(font)
        mint = QColor("#70dfbc")

        def center(x, i):
            return QPoint(
                round((x + 0.5) * self.width() / 7), self.height() - 38 - i * 36
            )

        for i, nodes in enumerate(self.rows[:-1]):
            for n in nodes:
                for x in n["next"]:
                    active = n["x"] == self.columns[i] and x == self.columns[i + 1]
                    painter.setPen(
                        QPen(mint, 3) if active else QPen(QColor("#52617a"), 1)
                    )
                    painter.drawLine(center(n["x"], i), center(x, i + 1))
        for i, nodes in enumerate(self.rows):
            for n in nodes:
                pos = center(n["x"], i)
                rect = QRect(pos.x() - 22, pos.y() - 11, 44, 22)
                active = n["x"] == self.columns[i]
                painter.setPen(Qt.NoPen)
                painter.setBrush(mint if active else QColor("#2b384a"))
                painter.drawRoundedRect(rect, 6, 6)
                painter.setPen(QColor("#0f2722" if active else "#c4cfde"))
                painter.drawText(rect, Qt.AlignCenter, self.names[n["kind"]])
        painter.setPen(QColor("#9cacc0"))
        for x in range(7):
            rect = QRect(center(x, 0).x() - 20, self.height() - 19, 40, 18)
            painter.drawText(rect, Qt.AlignCenter, str(x + 1))
        painter.end()


class ChoicePane(QWidget):
    """The labels follow the game's order even when a later option is preferred."""

    def __init__(self, raw, advice, recorded=None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)
        heading = row(layout)
        heading.addWidget(label(TITLES[advice.scene], "title"))
        heading.addStretch()
        where = "开局" if not raw["floor"] else f"第 {raw['floor']} 层"
        hero = CHARACTER_NAMES.get(raw.get("character", "IRONCLAD"), str(raw.get("character", "")))
        heading.addWidget(
            label(f"{hero}   /   进阶 {raw['ascension']}   /   {where}", "muted")
        )
        p = raw["player"]
        strip = box(layout, "panel", 7, 7, True)
        for title, value, style in (
            ("生命", f"{p['hp']}/{p['max_hp']}", "coral"),
            ("金币", p["gold"], "amber"),
            ("牌组", len(raw["deck"]), "blue"),
        ):
            strip.addStretch()
            strip.addWidget(label(title, style))
            strip.addWidget(label(value, "number"))
            strip.addStretch()
        if recorded:
            layout.addWidget(label(recorded, "muted", True))
        profile = box(layout, "panel", 9, 4)
        profile.addWidget(
            label(
                ("当前重算 · " if recorded else "") + advice.strategy.label,
                "blue",
                True,
            )
        )
        profile.addWidget(label(advice.build, "", True))
        best = advice.best
        hero = box(layout, "reco" if best else "warning", 12, 6)
        if best:
            hero.addWidget(
                label(
                    "建议下一步"
                    if best.path
                    else f"{advice.recommendation}   {advice.pick + 1:02d}",
                    "mint",
                )
            )
            hero.addWidget(label(best.label, "action", True))
            hero.addWidget(label(best.reason, "", True))
            if best.path:
                hero.addWidget(label("  →  ".join(best.path), "muted", True))
        else:
            hero.addWidget(label("暂无可靠推荐", "amber"))
        if advice.scene != "card_reward" or advice.partial or advice.tied or not best:
            hero.addWidget(
                label(advice.note, "amber" if advice.partial else "muted", True)
            )
        if best and best.columns:
            panel = box(layout, "panel", 10, 5)
            panel.addWidget(
                label("路线预览   ·   从下往上，绿色为推荐路线", "section", True)
            )
            panel.addWidget(RoutePreview(raw, best))
        layout.addWidget(
            label("可达路线" if advice.scene == "map" else "选项比较", "section")
        )
        rows = box(layout, "panel", 10, 6)
        for i, option in enumerate(advice.options):
            if i:
                divider(rows)
            header = row(rows)
            chosen = i == advice.pick or i in advice.tied
            header.addWidget(label(f"{i + 1:02d}", "mint" if chosen else "muted"))
            style = "mint" if chosen else ("white" if option.enabled else "muted")
            header.addWidget(label(option.label, style, True), 1)
            if chosen:
                header.addWidget(label(advice.recommendation, "tag"))
            elif not option.enabled:
                header.addWidget(label("不可选", "small"))
            if i != advice.pick:
                rows.addWidget(label(option.reason, "muted", True))
                if option.path:
                    rows.addWidget(label("  →  ".join(option.path), "muted", True))
        layout.addStretch()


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
    hero = CHARACTER_NAMES.get(raw.get("character", "IRONCLAD"), str(raw.get("character", "")))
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
    fourth_key, fourth_val = ("力量", p["powers"].get("Strength", 0))
    if raw.get("character") == "DEFECT" and "Focus" in p["powers"]:
        fourth_key, fourth_val = ("集中", p["powers"]["Focus"])
    elif raw.get("character") == "THE_SILENT" and "Dexterity" in p["powers"]:
        fourth_key, fourth_val = ("敏捷", p["powers"]["Dexterity"])
    elif raw.get("stance") and raw["stance"] != "Neutral":
        stance_zh = {"Calm": "平静", "Wrath": "愤怒", "Divinity": "神格"}.get(
            raw["stance"], raw["stance"]
        )
        fourth_key, fourth_val = ("姿态", stance_zh)
    for key, value, color in (
        ("生命", f"{p['hp']}/{p['max_hp']}", "coral"),
        ("能量", p["energy"], "amber"),
        ("格挡", p["block"], "blue"),
        (fourth_key, fourth_val, "mint"),
    ):
        strip.addStretch()
        strip.addWidget(label(key, color))
        strip.addWidget(label(value, "number"))
        strip.addStretch()
    names = {
        "Weakened": "虚弱",
        "Frail": "脆弱",
        "Vulnerable": "易伤",
        "Strength": "力量",
        "Dexterity": "敏捷",
        "Focus": "集中",
        "Flex": "回合结束失去力量",
        "Thorns": "荆棘",
        "Pen Nib": "钢笔尖双倍",
        "Artifact": "人工制品",
        "Entangled": "缠绕",
        "Next Turn Block": "下回合格挡",
        "Regeneration": "再生",
        "Plated Armor": "多层护甲",
        "IntangiblePlayer": "无实体",
        "Buffer": "缓冲",
        "Blur": "残影",
        "Accuracy": "精准",
        "After Image": "余像",
        "Noxious Fumes": "毒雾",
        "Thousand Cuts": "凌迟",
        "Envenom": "涂毒",
        "Echo Form": "回响形态",
        "Electro": "电动力学",
        "Loop": "循环",
        "Controlled": "心灵堡垒",
        "Adaptation": "猛虎下山",
        "Mantra": "真言",
        "Vigor": "活力",
        "LikeWaterPower": "如水",
        "OmegaPower": "欧米伽",
    }
    effects = [
        f"{name} {p['powers'][key]}"
        for key, name in names.items()
        if key in p["powers"] and not (key == "Strength" and fourth_key == "力量")
    ]
    if effects:
        layout.addWidget(label("   ·   ".join(effects), "amber", True))
    if raw.get("orbs") or raw.get("orb_slots", 0) > 0:
        orb_zh = {"Lightning": "闪电", "Frost": "冰霜", "Dark": "黑暗", "Plasma": "等离子"}
        orb_items = [
            f"{orb_zh.get(o['id'], o['id'])}({o['evoke']}/{o['passive']})"
            for o in raw.get("orbs", [])
            if isinstance(o, dict) and o.get("id") not in (None, "", "Empty")
        ]
        slots = raw.get("orb_slots", len(orb_items))
        orb_text = "  ·  ".join(orb_items) if orb_items else "空"
        layout.addWidget(label(f"充能球 ({len(orb_items)}/{slots})   {orb_text}", "blue", True))
    potions = [
        item
        for item in raw.get("potions", [])
        if isinstance(item, dict) and item.get("id") not in (None, "", "Potion Slot")
    ]
    if potions:
        items = [
            f"{item['slot'] + 1} {item.get('name') or item['id']}"
            for item in potions
        ]
        layout.addWidget(label("药水   " + "  ·  ".join(items), "blue", True))


def recommendation(layout, result):
    best = result.best
    first = best.steps[0] if best.steps else None
    lethal_now = best.outcome.lethal and not best.outcome.pending
    panel = box(layout, "warning" if lethal_now else "reco", 14, 8)
    title = row(panel)
    title.addWidget(
        label(
            "按已知效果比较"
            if result.conditional
            else "下一步"
            if result.complete
            else "当前最佳",
            "mint",
        )
    )
    title.addStretch()
    prefix = "直接结束 · " if result.conditional and not first else ""
    title.addWidget(label(prefix + outcome(best), "coral" if lethal_now else "tag"))
    action = row(panel)
    action.addWidget(
        label(
            play_text(first)
            if first
            else "先核对待结算选项"
            if result.conditional and not best.outcome.won
            else "结束回合将致死"
            if best.outcome.lethal
            else "结束回合",
            "action",
            True,
        ),
        1,
    )
    if first:
        badge = (
            "消耗药水"
            if first.action.potion
            else f"手牌 {first.action.slot}   ·   {first.cost} 费"
        )
        action.addWidget(label(badge, "amber" if first.action.potion else "muted"))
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
                ("Weakened", "虚弱"),
                ("Curl Up", "蜷身"),
                ("Artifact", "人工制品"),
                ("Ritual", "仪式"),
                ("Spore Cloud", "孢子云"),
                ("Split", "分裂"),
                ("Angry", "狂怒"),
                ("Anger", "激怒"),
                ("Metallicize", "金属化"),
                ("Regenerate", "再生"),
                ("Mode Shift", "模式转换"),
                ("Sharp Hide", "尖刺外壳"),
                ("Poison", "中毒"),
                ("CorpseExplosionPower", "尸爆"),
                ("Choked", "勒脖"),
                ("Lockon", "锁定"),
                ("BlockReturnPower", "以手拒之"),
                ("PathToVictoryPower", "印记"),
                ("Flight", "飞行"),
                ("Malleable", "柔韧"),
                ("Plated Armor", "多层护甲"),
                ("Intangible", "无实体"),
                ("Slow", "迟缓"),
                ("Time Warp", "时间扭曲"),
                ("Curiosity", "好奇"),
                ("Thorns", "荆棘"),
                ("Stasis", "滞留"),
                ("Invincible", "无敌上限"),
                ("BeatOfDeath", "死亡律动"),
                ("BackAttack", "背击"),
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
        chosen = bool(steps) and not steps[0].action.potion and steps[0].action.slot == i + 1
        tile.setObjectName("chosen" if chosen else "card")
        grid.addWidget(tile, i // 5, i % 5)
        inner = QVBoxLayout(tile)
        inner.setContentsMargins(8, 6, 8, 8)
        inner.setSpacing(4)
        header = row(inner, 2)
        header.addWidget(label(f"{i + 1:02d}", "small"))
        header.addStretch()
        cost = card["cost"]
        if cost == -9 and "Corruption" in raw["player"]["powers"]:
            cost = 0
        fee = f"{cost} 费" if cost >= 0 else ("X 费" if cost == -1 else "—")
        header.addWidget(label(fee, "amber"))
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
    best_uses_potion = result.best.outcome.potion_cost > 0
    for i, candidate in enumerate(result.candidates[1:]):
        if i:
            divider(choices)
        item = row(choices)
        prefix = (
            "不喝药水 · "
            if best_uses_potion and not candidate.outcome.potion_cost
            else ""
        )
        item.addWidget(label(prefix + line(candidate), "", True), 1)
        item.addWidget(
            label(
                outcome(candidate),
                "coral"
                if candidate.outcome.loss and not candidate.outcome.pending
                else "mint",
            )
        )

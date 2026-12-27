"""Conservative, deterministic comparisons for visible Act I choices."""

from dataclasses import dataclass

from .builds import UNREMOVABLE, Plan, Strategy
from .model import Unsupported, _items, _number, _text
from .routes import routes

TITLES = {
    "neow": "鲸鱼开局",
    "map": "地图选路",
    "card_reward": "卡牌奖励",
    "campfire": "篝火",
    "shop": "商店",
    "event": "事件",
    "upgrade": "选择升级",
    "remove": "选择移除",
    "transform": "选择变化",
}
GRID_SCENES = {"upgrade", "remove", "transform"}
PARTIAL_SCENES = GRID_SCENES | {"card_reward", "shop"}


@dataclass(frozen=True)
class Option:
    label: str
    reason: str
    enabled: bool
    path: tuple[str, ...] = ()
    columns: tuple[int, ...] = ()


@dataclass(frozen=True)
class Advice:
    scene: str
    options: tuple[Option, ...]
    pick: int | None
    note: str
    strategy: Strategy
    build: str
    partial: bool
    tied: tuple[int, ...]

    @property
    def recommendation(self):
        prefix = "已知选项中" if self.partial else ""
        return prefix + ("并列首选" if self.tied else "首选")

    @property
    def best(self):
        return self.options[self.pick] if self.pick is not None else None


def historical(saved):
    """Describe the recorded answer without inferring missing strategy or player actions."""
    if not isinstance(saved, dict):
        return "当时 · 未保存实时建议"
    try:
        mode = saved.get("strategy")
        title = Strategy(**mode).label if mode else "旧版未记录策略"
        pick = saved.get("pick")
        if pick is None:
            return f"当时 · {title} · 无首选  {saved.get('note', '')}"
        if type(pick) is not int or pick < 0:
            raise ValueError
        option = saved["options"][pick]
        prefix = "仅比较已知项 · " if saved.get("partial") else ""
        tied = (
            ("并列第 " + "、".join(str(i + 1) for i in saved["tied"]) + " 项 · ")
            if saved.get("tied")
            else ""
        )
        return f"当时 · {title} · {prefix}{tied}第 {pick + 1} 项 {option['label']}\n{option['reason']}"
    except (KeyError, TypeError, ValueError, IndexError):
        return "当时 · 保存的建议无法解读"


NEOW = {
    "REMOVE_CARD": (72, "精简初始牌组，保留初始遗物。"),
    "REMOVE_TWO": (93, "一次精简两张牌，后续更容易抽到关键牌。"),
    "TRANSFORM_CARD": (63, "变化基础牌有提升空间，结果随机。"),
    "TRANSFORM_TWO_CARDS": (89, "可替换两张基础牌，结果随机。"),
    "UPGRADE_CARD": (70, "提前强化常用牌，可优先考虑痛击。"),
    "THREE_CARDS": (66, "从候选牌中挑选，优先补第一章的输出。"),
    "ONE_RANDOM_RARE_CARD": (57, "随机稀有牌可能暂时缺少配合。"),
    "THREE_RARE_CARDS": (94, "可以挑选稀有牌，未知具体牌面。"),
    "RANDOM_COLORLESS": (55, "无色牌可能补充功能，候选牌面未知。"),
    "RANDOM_COLORLESS_2": (73, "稀有无色牌的效果取决于实际候选。"),
    "THREE_SMALL_POTIONS": (59, "药水能缓解前期战斗压力，具体种类随机。"),
    "RANDOM_COMMON_RELIC": (78, "尽早获得持续收益，随机遗物的价值有差异。"),
    "ONE_RARE_RELIC": (90, "稀有遗物有成长潜力，具体效果随机。"),
    "TEN_PERCENT_HP_BONUS": (69, "提高生存余量，保留金币和初始牌组。"),
    "TWENTY_PERCENT_HP_BONUS": (85, "增加生命上限，提高生存余量。"),
    "HUNDRED_GOLD": (68, "提高首次进店时的购买力，需经过商店兑现。"),
    "TWO_FIFTY_GOLD": (95, "可以规划较早进店，购买力提升明显。"),
    "THREE_ENEMY_KILL": (71, "降低前三场战斗压力，能否利用到精英取决于路线。"),
    "BOSS_RELIC": (49, "放弃初始遗物的战后回复，随机首领遗物存在风险。"),
}


def _neow(kind, obj, hp_ratio, gold):
    cost = _text(obj, "drawback")
    costs = {
        "NONE": (0, ""),
        "NO_GOLD": (min(50, gold // 4), f"将失去 {gold} 金币。"),
        "CURSE": (28, "诅咒会影响抽牌。"),
        "TEN_PERCENT_HP_LOSS": (16, "生命上限降低。"),
        "PERCENT_DAMAGE": (24 if hp_ratio < 0.85 else 17, "开局先承受伤害。"),
    }
    if kind not in NEOW or cost not in costs:
        return None
    base, text = NEOW[kind]
    penalty, warning = costs[cost]
    if hp_ratio < 1 and kind in {"TEN_PERCENT_HP_BONUS", "TWENTY_PERCENT_HP_BONUS"}:
        base += 8
    return base - penalty, text + warning


def _evaluate(scene, kind, obj, data, ratio, gold, plan):
    if scene == "neow":
        return _neow(kind, obj, ratio, gold)
    if scene in {"card_reward", "shop"} and kind == "card":
        return plan.reward(obj)
    if scene == "card_reward":
        return {
            "skip": plan.skip(),
            "bowl": (56, "放弃选牌，增加生命上限。"),
        }.get(kind)
    if scene == "campfire":
        if kind == "smith":
            choice = plan.best_target("upgrade")
            if choice:
                return 73, f"可优先升级「{choice.name}」。{choice.reason}"
        return {
            "rest": (
                96 if ratio < 0.55 else 40,
                "当前生命偏低，优先恢复。" if ratio < 0.55 else "当前生命尚可。",
            ),
            "recall": (22, "第一章仍有后续篝火机会，取钥匙需放弃本次收益。"),
            "lift": (76, "增加永久力量。"),
            "dig": (67, "遗物效果随机。"),
            "toke": (65, "精简牌组。"),
        }.get(kind)
    if scene == "shop":
        if kind == "leave":
            return 43, "保留金币，等待后续商店。"
        if kind == "purge":
            choice = plan.best_target("remove")
            if choice:
                return (
                    105 if choice.value == 100 else 58
                ), f"优先考虑移除「{choice.name}」。{choice.reason}"
        if kind == "relic":
            return {
                "Vajra": (100, "开战获得力量，多段攻击受益。"),
                "Anchor": (88, "降低第一回合的防守压力。"),
                "Bag of Marbles": (92, "首回合更容易打出爆发。"),
                "Oddly Smooth Stone": (91, "提高格挡效率。"),
                "Lantern": (87, "增加首回合可用能量。"),
                "Bag of Preparation": (96, "增加首回合手牌选择。"),
            }.get(_text(obj, "id"))
        if kind == "potion":
            return {
                "Fire Potion": (68, "提供可控的单体伤害。"),
                "Block Potion": (65, "应对突发高伤害。"),
                "Explosive Potion": (67, "缓解多目标战斗压力。"),
            }.get(_text(obj, "id"))
    if scene == "event" and data.get("event") == "BigFish":
        return {
            "heal": (
                91 if ratio < 0.7 else 35,
                "生命偏低，优先补血。" if ratio < 0.7 else "当前恢复需求较低。",
            ),
            "max_hp": (70, "提高生命上限，收益稳定。"),
            "relic_curse": (42, "遗物随机，诅咒会影响抽牌。"),
        }.get(kind)
    if scene in GRID_SCENES and kind == "target":
        return plan.target(scene, obj)
    return None


def _read_card(card):
    for key in ("id", "type", "name"):
        _text(card, key)
    _number(card, "upgrades")
    if type(card["can_upgrade"]) is not bool:
        raise Unsupported("缺少升级条件")
    return card


NOTES = {
    "neow": "按稳健开局比较收益与代价，随机结果需重新评估。",
    "card_reward": "结合本局短板和已有配合选牌。",
    "campfire": "按当前生命与升级机会比较，暂按普通通关目标评估。",
    "event": "只比较当前可见选项，未揭示的结果保持未知。",
    "shop": "按当前价格比较单次购买与离开，购买后重新评估。",
    "upgrade": "仅列出当前可选的升级目标。",
    "remove": "永久移除会改变主牌组，与战斗中的消耗不同。",
    "transform": "变化结果未知，选定后等待新局面。",
}


def _decide(data, strategy):
    scene = _text(data, "scene")
    if (
        scene not in TITLES
        or _text(data, "character") != "IRONCLAD"
        or _number(data, "act", 1) != 1
    ):
        raise Unsupported("仅支持铁甲战士第一章的已知决策场景")
    _text(data, "run")
    _number(data, "floor")
    _number(data, "ascension", 0, 20)
    p = data["player"]
    maximum = _number(p, "max_hp", 1)
    ratio = _number(p, "hp", 1, maximum) / maximum
    gold = _number(p, "gold", 0, 999999)
    deck = [_read_card(c) for c in _items(data, "deck", 150)]
    relics = {_text(r, "id") for r in _items(data, "relics", 128)}
    plan = Plan(deck, relics, p["hp"], ratio, data["floor"], strategy)
    options = []
    ranked = []
    partial = False
    if scene == "map":
        for value, label, reason, path, columns in routes(data, ratio, gold, relics):
            ranked.append((value, len(options)))
            options.append(Option(label, reason, True, path, columns))
        if ratio < 0.5:
            note = "生命不足一半，优先避开精英。"
            if "Coffee Dripper" in relics:
                note += "咖啡滤杯会阻止休息。"
        else:
            note = "生命尚可，适当争取精英战和锻造机会。"
        if gold >= 100:
            note += "金币充足，途经商店更有利。"
        note += "问号内容未知。"
        if "WingedGreaves" in relics:
            note += "仅比较常规连线，未计算飞行跳线。"
    else:
        note = NOTES[scene]
        for i, obj in enumerate(_items(data, "options", 150)):
            kind = _text(obj, "kind")
            label = _text(obj, "label")
            enabled = obj["enabled"]
            if type(enabled) is not bool:
                raise Unsupported("缺少选项可用状态")
            if scene == "campfire":
                if kind == "rest" and "Coffee Dripper" in relics:
                    enabled = False
                if kind == "smith" and "Fusion Hammer" in relics:
                    enabled = False
            if scene == "shop" and kind == "potion" and "Sozu" in relics:
                enabled = False
            if scene in GRID_SCENES and kind == "target" and enabled:
                card = _read_card(obj)
                enabled = (
                    card["can_upgrade"]
                    if scene == "upgrade"
                    else card["id"] not in UNREMOVABLE
                )
            price = 0
            if scene == "shop" and kind != "leave":
                price = _number(obj, "price", 0, 999999)
            if not enabled or price > gold:
                reason = "金币不足" if price > gold else "当前不可选"
                enabled = False
            else:
                result = _evaluate(scene, kind, obj, data, ratio, gold, plan)
                if result is None:
                    partial = True
                    reason = "未评估，规则尚未覆盖，请自行判断。"
                else:
                    value, reason = result
                    if value is not None:
                        ranked.append((value - price // 8, i))
            if price:
                reason = f"{price} 金币 · " + reason
            options.append(Option(label, reason, enabled))
    if not options:
        raise Unsupported("没有可显示的选项")
    pick, tied = None, ()
    if partial and scene not in PARTIAL_SCENES:
        note = "存在未覆盖的选项，暂停排序。" + note
    elif ranked:
        top = max(score for score, _ in ranked)
        leaders = [i for score, i in ranked if score == top]
        pick = leaders[0]
        if scene in PARTIAL_SCENES and len(leaders) > 1:
            # Stable identity for the representative. Never reorder the visible list.
            def key(i):
                obj = data["options"][i]
                return (
                    obj["kind"],
                    str(obj.get("id", "")),
                    obj.get("upgrades", 0) if obj["kind"] in {"card", "target"} else 0,
                    obj["label"],
                )

            pick = min(leaders, key=key)
            tied = tuple(leaders)
            note = (
                "第 "
                + "、".join(str(i + 1) for i in leaders)
                + " 项并列，当前短板、协同和代价的综合评价相同。"
                + note
            )
        if partial:
            note = "部分选项未评估，仅比较已知可选项。" + note
    elif partial:
        note = "缺少可评估的选项。" + note
    elif scene in {"remove", "transform"} and any(o.enabled for o in options):
        note = "可选牌均建议保留，若允许可取消。" + note
    return Advice(
        scene, tuple(options), pick, note, strategy, plan.summary(), partial, tied
    )


def decide(data, strategy=Strategy()) -> Advice:
    try:
        return _decide(data, strategy)
    except (KeyError, IndexError, TypeError) as exc:
        raise Unsupported(f"决策数据不完整 · {exc}") from exc

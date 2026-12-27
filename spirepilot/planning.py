"""Conservative, deterministic comparisons for visible Act I choices."""

from collections import Counter
from dataclasses import dataclass

from .model import CARDS, Unsupported, _items, _number, _text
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

    @property
    def best(self):
        return self.options[self.pick] if self.pick is not None else None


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


# Flexible selection heuristics are independent of exact combat simulation coverage.
CARD_ROLES = {
    "Cleave": "area",
    "Whirlwind": "area",
    "Immolate": "area",
    "Thunderclap": "area",
    "Iron Wave": "hybrid",
    "Uppercut": "hybrid",
    "Clothesline": "hybrid",
    "Twin Strike": "attack",
    "Wild Strike": "attack",
    "Reckless Charge": "attack",
    "Pummel": "attack",
    "Anger": "attack",
    "Carnage": "attack",
    "Hemokinesis": "attack",
    "Bludgeon": "attack",
    "Pommel Strike": "attack",
    "Perfected Strike": "attack",
    "Sword Boomerang": "attack",
    "Feed": "attack",
    "Heavy Blade": "strength",
    "Limit Break": "strength",
    "Flex": "strength",
    "Inflame": "scale",
    "Demon Form": "scale",
    "Spot Weakness": "scale",
    "Shrug It Off": "defense",
    "Power Through": "defense",
    "Flame Barrier": "defense",
    "Impervious": "defense",
    "True Grit": "defense",
    "Body Slam": "block",
    "Battle Trance": "draw",
    "Offering": "draw",
    "Burning Pact": "draw",
    "Strike_R": "starter",
    "Defend_R": "starter",
    "Bash": "starter",
}


def _card(obj, deck):
    cid = _text(obj, "id")
    roles = Counter(CARD_ROLES.get(card["id"]) for card in deck)
    copies = sum(card["id"] == cid for card in deck)
    role = CARD_ROLES.get(cid)
    need_attack = roles["attack"] + roles["area"] + roles["hybrid"] < 2
    ratings = {
        "area": (85 if not roles["area"] else 48, "补群体输出，方便处理多目标战斗。"),
        "hybrid": (71, "兼顾输出与减伤。"),
        "attack": (
            76 if need_attack else 52,
            "前期补输出。" if need_attack else "已有多张输出牌。",
        ),
        "strength": (70 if roles["scale"] else 36, "依赖力量来源。"),
        "scale": (68, "为长战斗提供力量成长。"),
        "defense": (70 if roles["defense"] < 2 else 48, "补充防守手段。"),
        "block": (64 if roles["defense"] >= 2 else 34, "依赖稳定的格挡来源。"),
        "draw": (62, "增加过牌选择。"),
        "starter": (15, "同类基础牌边际收益较低。"),
    }
    if role not in ratings:
        return None
    value, text = ratings[role]
    if copies:
        text += f"已有 {copies} 张同名牌。"
    if "upgrades" in obj and _number(obj, "upgrades"):
        value += 6
        text += "已升级。"
    if cid not in CARDS:
        text += "暂未纳入战斗模拟。"
    return value - 16 * copies, text


def _target(kind, cards):
    candidates = []
    for c in cards:
        cid = c["id"]
        if kind == "upgrade":
            if not c["can_upgrade"]:
                continue
            value = {
                "Bash": 90,
                "Uppercut": 96,
                "Inflame": 80,
                "True Grit": 87,
                "Strike_R": 25,
                "Defend_R": 30,
            }.get(cid, 60)
        else:
            if cid in {"AscendersBane", "CurseOfTheBell", "Necronomicurse"}:
                continue
            value = (
                100
                if c["type"] == "CURSE" and kind == "remove"
                else (85 if cid == "Strike_R" else 72 if cid == "Defend_R" else 10)
            )
            value -= min(20, c["upgrades"] * 5)
        candidates.append((value, c["name"]))
    return max(candidates, key=lambda item: item[0], default=None)


def _evaluate(scene, kind, obj, data, ratio, gold, deck):
    if scene == "neow":
        return _neow(kind, obj, ratio, gold)
    if scene in {"card_reward", "shop"} and kind == "card":
        return _card(obj, deck)
    if scene == "card_reward":
        return {
            "skip": (50, "保持牌组精简。"),
            "bowl": (56, "放弃选牌，增加生命上限。"),
        }.get(kind)
    if scene == "campfire":
        if kind == "smith":
            choice = _target("upgrade", deck)
            if choice:
                return 73, f"可优先升级「{choice[1]}」，提升后续战斗效率。"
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
            choice = _target("remove", deck)
            if choice:
                return (
                    105 if choice[0] == 100 else 58
                ), f"优先考虑移除「{choice[1]}」。"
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
    if scene in {"upgrade", "remove", "transform"} and kind == "target":
        card = _read_card(obj)
        target = _target(scene, [card])
        if target:
            return target[0], {
                "upgrade": "优先强化常用核心牌。",
                "remove": "优先移除可删诅咒与基础打击。",
                "transform": "优先替换基础牌，变化结果随机。",
            }[scene]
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
    "card_reward": "按已有牌组的输出、防守和重复牌比较，选牌范围与战斗模拟覆盖不同。",
    "campfire": "按当前生命与升级机会比较，暂按普通通关目标评估。",
    "event": "只比较当前可见选项，未揭示的结果保持未知。",
    "shop": "按当前价格比较单次购买与离开，购买后重新评估。",
    "upgrade": "仅列出当前可选的升级目标。",
    "remove": "仅列出当前可移除的牌。",
    "transform": "变化结果未知，选定后等待新局面。",
}


def _decide(data):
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
            price = 0
            if scene == "shop" and kind != "leave":
                price = _number(obj, "price", 0, 999999)
            if not enabled or price > gold:
                reason = "金币不足" if price > gold else "当前不可选"
                enabled = False
            else:
                result = _evaluate(scene, kind, obj, data, ratio, gold, deck)
                if result is None:
                    partial = True
                    reason = "规则尚未覆盖，请自行判断。"
                else:
                    value, reason = result
                    ranked.append((value - price // 8, i))
            if price:
                reason = f"{price} 金币 · " + reason
            options.append(Option(label, reason, enabled))
    if not options:
        raise Unsupported("没有可显示的选项")
    pick = max(ranked, key=lambda entry: entry[0])[1] if ranked else None
    if partial:
        if scene == "shop":
            note = "部分商品未覆盖，仅比较已知选项。" + note
        else:
            pick = None
            note = "存在未覆盖的选项，暂停排序。" + note
    return Advice(scene, tuple(options), pick, note)


def decide(data) -> Advice:
    try:
        return _decide(data)
    except (KeyError, IndexError, TypeError) as exc:
        raise Unsupported(f"决策数据不完整 · {exc}") from exc

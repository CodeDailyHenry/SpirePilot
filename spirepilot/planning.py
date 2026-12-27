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


SHOP_RELICS = {
    "Vajra": (100, "开战获得力量，多段攻击受益。"),
    "Anchor": (88, "降低第一回合的防守压力。"),
    "Bag of Marbles": (92, "首回合更容易打出爆发。"),
    "Oddly Smooth Stone": (91, "提高格挡效率。"),
    "Lantern": (87, "增加首回合可用能量。"),
    "Bag of Preparation": (96, "增加首回合手牌选择。"),
    "Paper Frog": (104, "易伤增伤从 50% 提到 75%，极度契合痛击与铁甲输出。"),
    "Champion Belt": (96, "施加易伤同时附加虚弱，攻防一体。"),
    "Red Skull": (88, "半血以下常驻 3 点力量，大幅提高斩杀速度。"),
    "Charon's Ashes": (94, "每次消耗对全体打 3，烧牌流强力输出组件。"),
    "Calipers": (84, "每回合最多损失 15 格挡，适合高额格挡牌组。"),
    "Orichalcum": (90, "未打防御牌时回合末自动 6 格挡，第一章极稳。"),
    "Bronze Scales": (85, "受攻击反伤 3 点，克制多段攻击敌人。"),
    "Mercury Hourglass": (83, "每回合稳定全体 3 伤害，加快清场。"),
    "Self Forming Clay": (86, "掉血后下回合加 3 格挡，契合卖血与换血战。"),
    "HornCleat": (89, "第二回合自动 14 格挡，显著缓解前期战损。"),
    "Shuriken": (97, "每打 3 张攻击永久加 1 力量，长战成长极快。"),
    "Kunai": (95, "每打 3 张攻击永久加 1 敏捷，提升持续防守。"),
    "Ornamental Fan": (84, "每打 3 张攻击获 4 格挡，攻守兼顾。"),
    "Pen Nib": (94, "每第 10 张攻击伤害翻倍，爆发能力显著提升。"),
    "Nunchaku": (88, "每打 10 张攻击返还 1 能量，平滑费用曲线。"),
    "InkBottle": (82, "每打 10 张牌抽 1 张，提供稳定过牌。"),
    "Dead Branch": (106, "每次消耗生成随机牌，搭配烧牌或腐化收益极高。"),
    "Akabeko": (85, "首张攻击附加 8 点伤害，配合多段或群攻爆发强。"),
    "ClockworkSouvenir": (91, "开战 1 层人工制品，可挡负面状态或保住活动肌肉力量。"),
    "FossilizedHelix": (95, "开战 1 层缓冲，免除首击高额掉血。"),
    "Gremlin Horn": (93, "击杀敌人回 1 能量并抽 1 牌，多怪战表现突出。"),
    "Happy Flower": (90, "每 3 回合额外获 1 能量，长战平滑出牌。"),
    "Lee's Waffle": (86, "提升 7 点生命上限并回满生命，残血进店极强。"),
    "Letter Opener": (78, "每回合打 3 张技能全体打 5，依赖技能密度。"),
    "Meat on the Bone": (94, "半血以下战后额外回 12 生命，大幅增强续航。"),
    "Membership Card": (102, "商店永久半价，第一章购入后续收益极大。"),
    "Mummified Hand": (93, "打出能力牌随机将一张手牌变零费，契合能力体系。"),
    "OrangePellets": (90, "同回合打齐三类牌可清自身负面，适用面广。"),
    "Potion Belt": (76, "增加 2 个药水栏位，提升精英与首领战容错。"),
    "Sling": (91, "精英战开局加 2 力量，直击第一章精英痛点。"),
    "Smiling Mask": (84, "商店删牌固定 50 金币，越早买越省钱。"),
    "StrikeDummy": (82, "打击类牌伤害 +3，配合完美打击或双重打击收益更高。"),
    "Thread and Needle": (92, "开战 4 层多层护甲，持续减伤效果稳定。"),
    "Torii": (94, "将 2～5 点未格挡攻击伤害压至 1 点，极克多段攻击。"),
    "TungstenRod": (98, "每次掉血减 1，全面克制多段攻击与自损牌。"),
    "Medical Kit": (85, "可主动打出并消耗状态牌，克制哨卫与史莱姆。"),
    "Chemical X": (79, "X 费牌效果 +2，有旋风斩时收益极高。"),
    "Orrery": (87, "连续提供 5 次选牌机会，快速成型。"),
    "Toolbox": (83, "每场开局三选一零费无色牌，提升首回合下限。"),
}

SHOP_POTIONS = {
    "Fire Potion": (68, "提供可控的 20 点单体伤害，斩杀或救命都很实用。"),
    "Block Potion": (65, "即时获得 12 格挡，应对突发高伤害。"),
    "Explosive Potion": (67, "全体 10 伤害，显著缓解多目标与哨卫压力。"),
    "Strength Potion": (70, "本场永久加 2 力量，精英与首领战收益极高。"),
    "Dexterity Potion": (66, "本场永久加 2 敏捷，大幅降低长战掉血。"),
    "SteroidPotion": (61, "单回合 +5 力量，适合爆发斩杀或配合人工制品。"),
    "SpeedPotion": (58, "单回合 +5 敏捷，应急挡高伤或配合人工制品。"),
    "Weak Potion": (62, "施加 3 层虚弱，稳定降低高伤敌人输出。"),
    "FearPotion": (64, "施加 3 层易伤，帮助快速压血线。"),
    "Ancient Potion": (63, "获得 1 层人工制品，可挡关键削弱或留住临时增益。"),
    "Energy Potion": (66, "即时获得 2 能量，展开高费核心或抢爆发。"),
    "BloodPotion": (69, "恢复 20% 最大生命，血线紧张时性价比极高。"),
    "Regen Potion": (71, "持续回血总计 15 点，长战续航极强。"),
    "Fruit Juice": (68, "永久增加 5 点最大生命，无风险长期收益。"),
    "Swift Potion": (60, "立即抽 3 张牌，缓解卡手回合。"),
    "AttackPotion": (62, "三选一生成本回合零费攻击牌，补输出下限。"),
    "SkillPotion": (61, "三选一生成本回合零费技能牌，灵活补防守或过牌。"),
    "PowerPotion": (65, "三选一生成本回合零费能力牌，精英与首领战收益高。"),
    "ColorlessPotion": (57, "三选一无色牌，功能灵活但结果随机。"),
    "EssenceOfSteel": (67, "本场获得 4 层多层护甲，长战防线稳固。"),
    "LiquidBronze": (66, "获得 3 层荆棘，反伤克制多段攻击与六火亡魂。"),
    "GamblersBrew": (64, "重置不理想的手牌，关键回合防卡手利器。"),
    "FairyPotion": (72, "免死一次并回血，显著提升容错。"),
    "DuplicationPotion": (66, "本回合下张牌打两次，爆发或能力翻倍都很强。"),
    "BlessingOfTheForge": (64, "本场临时升级当前全部手牌，单回合提质明显。"),
    "HeartOfIron": (68, "每回合末获 6 格挡，金属化长战表现极稳。"),
    "ElixirPotion": (56, "可主动消耗任意张手牌，适合清理状态或触发烧牌。"),
}


def _event(event_name, kind, obj, ratio, gold, plan, relics):
    hp = plan.hp
    if event_name == "BigFish":
        return {
            "heal": (
                91 if ratio < 0.7 else 35,
                "生命偏低，优先补血。" if ratio < 0.7 else "当前恢复需求较低。",
            ),
            "max_hp": (70, "提高生命上限，收益稳定。"),
            "relic_curse": (42, "遗物随机，诅咒会影响抽牌。"),
        }.get(kind)
    if event_name == "GoldenWing":
        rm = plan.best_target("remove")
        if kind == "pray":
            if hp <= 10:
                return 15, "当前生命过低，承受 7 点伤害风险过高。"
            if rm and ratio >= 0.45 and hp > 15:
                score = 88 if rm.value == 100 else 80
                return score, f"以 7 点生命换取删牌，优先移除「{rm.name}」。{rm.reason}"
            return 48, "生命偏低，失血删牌需谨慎。"
        if kind == "destroy":
            return (
                (84 if ratio < 0.45 else 72),
                "无伤获得金币，适合血线紧张或规划进店。",
            )
        if kind == "leave":
            return 30, "直接离开，不承担风险但也放弃收益。"
    if event_name == "GoldenIdolEvent":
        if kind == "take_idol":
            if ratio < 0.35:
                return 35, "生命过低，拿走神像后应对陷阱风险较大。"
            return 84 if ratio >= 0.5 else 60, "金神像永久增加 25% 金币，后续陷阱可优先选降上限。"
        if kind == "leave":
            return 45, "跳过神像可避开陷阱，但放弃长期经济增益。"
        if kind == "max_hp_loss":
            return 78, "小幅降低最大生命，避免诅咒与大量即时掉血。"
        if kind == "damage":
            if ratio >= 0.75:
                return 68, "血量充裕，承受一次伤害可保住生命上限且不吃诅咒。"
            return (45 if ratio >= 0.5 else 15), "直接承伤代价偏高，注意后续战损。"
        if kind == "injury":
            if "Omamori" in relics:
                return 90, "御守可抵消诅咒，几乎无代价拿走神像。"
            return 40, "受伤诅咒会污染抽牌，后续还需花金币删牌。"
    if event_name == "LivingWall":
        if kind == "forget":
            rm = plan.best_target("remove")
            if rm:
                return (
                    (96 if rm.value == 100 else 79),
                    f"永久移除一张牌，优先「{rm.name}」。{rm.reason}",
                )
            return 55, "精简牌组，当前可移除目标收益一般。"
        if kind == "grow":
            up = plan.best_target("upgrade")
            if up:
                return (
                    (84 if up.value >= 80 else 73),
                    f"免费升级一张牌，优先「{up.name}」。{up.reason}",
                )
            return 50, "免费升级一张牌。"
        if kind == "change":
            return 64, "变化基础牌有上限但结果随机，不如确定移除或强化稳定。"
    if event_name == "ShiningLight":
        if kind == "enter":
            if ratio >= 0.65:
                return 86, "血量充足，承伤换取随机强化 2 张牌性价比很高。"
            if ratio >= 0.45:
                return 64, "血量尚可，强化 2 张牌收益可观但需留意后续战斗。"
            return 26, "当前生命偏低，贸然承伤风险过高。"
        if kind == "leave":
            return 50, "保留血量直接离开。"
    if event_name == "ScrapOoze":
        dmg = obj.get("damage", 3)
        chance = obj.get("chance", 25)
        if kind == "reach":
            if hp - dmg <= 12 or ratio < 0.4:
                return 25, f"失 {dmg} 生命后血线偏危，不建议继续赌遗物。"
            if dmg <= 6 and ratio >= 0.55:
                return 76, f"失 {dmg} 生命换 {chance}% 遗物概率，健康血线下值得尝试。"
            return 52, f"失 {dmg} 生命换 {chance}% 遗物概率，收益与战损接近。"
        if kind == "leave":
            return 60, "止损离开，保留当前生命。"
    if event_name == "Sssserpent":
        if kind == "agree":
            if "Omamori" in relics:
                return 92, "御守可抵消疑虑诅咒，无代价拿走高额金币。"
            return (52 if gold < 100 else 40), "获得高额金币但塞入疑虑诅咒，第一章虚弱惩罚较高。"
        if kind == "disagree":
            return 66, "拒绝诅咒，保持牌组纯净。"
    if event_name == "GoopPuddle":
        if kind == "gather":
            if ratio >= 0.55 and hp > 20:
                return 78, "血量健康时以 11 生命换 75 金币，同时避免倒扣金币。"
            if ratio >= 0.4 and hp > 15:
                return 52, "血量偏紧张，承受 11 点伤害需谨慎权衡。"
            return 22, "生命过低，承受 11 点伤害风险太大。"
        if kind == "leave":
            return (68 if gold < 30 else 56), "损失少量金币保全生命。"
    if event_name == "Cleric":
        if kind == "heal":
            if ratio < 0.6:
                return 90, "35 金币回复 25% 生命，残血时性价比极高。"
            if ratio < 0.8:
                return 58, "可小幅补血，按后续精英规划取舍。"
            return 25, "生命已较充足，无需花钱回血。"
        if kind == "purify":
            rm = plan.best_target("remove")
            if rm:
                score = 94 if rm.value == 100 else (82 if ratio >= 0.6 else 66)
                return score, f"低价删牌机会，优先移除「{rm.name}」。{rm.reason}"
            return 55, "低价删牌，当前牌组移除收益一般。"
        if kind == "leave":
            return 42, "保留金币直接离开。"
    return None


def _evaluate(scene, kind, obj, data, ratio, gold, plan, relics):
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
            rid = _text(obj, "id")
            if rid == "Lee's Waffle" and ratio < 0.6:
                return 102, "当前生命偏低，华夫饼回满血并加 7 上限性价比极高。"
            return SHOP_RELICS.get(rid)
        if kind == "potion":
            rid = _text(obj, "id")
            if rid in {"BloodPotion", "Regen Potion"} and ratio < 0.55:
                base, text = SHOP_POTIONS[rid]
                return base + 12, text
            return SHOP_POTIONS.get(rid)
    if scene == "event":
        return _event(data.get("event"), kind, obj, ratio, gold, plan, relics)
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
        for value, label, reason, path, columns in routes(
            data, ratio, gold, relics, plan
        ):
            ranked.append((value, len(options)))
            options.append(Option(label, reason, True, path, columns))
        if ratio < 0.5:
            note = "生命不足一半，优先避开精英。"
            if "Coffee Dripper" in relics:
                note += "咖啡滤杯会阻止休息。"
        elif "attack" in plan.gaps or "defense" in plan.gaps:
            note = "当前牌组仍有攻防短板，直面精英前宜先补强或留药水。"
        else:
            note = "生命与牌组基础尚可，适当争取精英战和锻造机会。"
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
                result = _evaluate(scene, kind, obj, data, ratio, gold, plan, relics)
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

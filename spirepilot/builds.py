"""Evaluate one visible deck across supported characters. No run state or predictions."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from .colorless import RULES as COLORLESS_RULES
from .defect import RULES as DEFECT_RULES
from .ironclad import RULES as IRONCLAD_RULES
from .model import CARDS, _number, _text
from .silent import RULES as SILENT_RULES
from .watcher import RULES as WATCHER_RULES

MODES = {"auto": "智能构筑", "prefer": "偏好流派", "lock": "锁定流派"}
FOCUSES = {
    "strength": "力量",
    "exhaust": "烧牌",
    "block": "盾战",
    "poison": "中毒",
    "shiv": "小刀",
    "discard": "弃牌",
    "frost": "冰霜集中",
    "lightning": "雷电能力",
    "claw": "零费爪击",
    "stance": "姿态切换",
    "mantra": "神格真言",
    "retain": "保留预见",
}
CHARACTER_FOCUSES = {
    "IRONCLAD": ("strength", "exhaust", "block"),
    "THE_SILENT": ("poison", "shiv", "discard"),
    "DEFECT": ("frost", "lightning", "claw"),
    "WATCHER": ("stance", "mantra", "retain"),
}
CHARACTER_RULES = {
    "IRONCLAD": IRONCLAD_RULES,
    "THE_SILENT": SILENT_RULES,
    "DEFECT": DEFECT_RULES,
    "WATCHER": WATCHER_RULES,
}
RULES = IRONCLAD_RULES

THEMES = {
    # Ironclad
    "strength": {"source", "multi", "scale", "amplify", "temp", "heal"},
    "exhaust": {"burn", "payoff", "recover", "fuel"},
    "block": {"store", "double", "convert", "guard"},
    # Silent
    "poison": {"poison_src", "poison_payoff"},
    "shiv": {"shiv_gen", "shiv_payoff"},
    "discard": {"disc_out", "disc_payoff"},
    # Defect
    "frost": {"frost_src", "focus_src", "frost_payoff"},
    "lightning": {"light_src", "light_payoff", "power_payoff"},
    "claw": {"zero_atk", "claw_payoff"},
    # Watcher
    "stance": {"wrath_src", "calm_src", "stance_payoff"},
    "mantra": {"mantra_src", "mantra_payoff"},
    "retain": {"retain_card", "scry_src", "retain_payoff"},
}
RELIC_ROLES_BY_CHAR = {
    "IRONCLAD": {
        "Vajra": ("source", "金刚杵"),
        "Shuriken": ("source", "手里剑"),
        "Dead Branch": ("payoff", "枯木树枝"),
        "Charon's Ashes": ("payoff", "卡戎之灰"),
        "Calipers": ("store", "外卡钳"),
    },
    "THE_SILENT": {
        "Snake Skull": ("poison_src", "异蛇头骨"),
        "TwistedFunnel": ("poison_src", "扭曲漏斗"),
        "The Specimen": ("poison_payoff", "生物样本"),
        "WristBlade": ("shiv_payoff", "袖剑"),
        "Shuriken": ("shiv_payoff", "手里剑"),
        "Kunai": ("shiv_payoff", "苦无"),
        "Ornamental Fan": ("shiv_payoff", "折扇"),
        "Ninja Scroll": ("shiv_gen", "忍者卷轴"),
        "Tough Bandages": ("disc_payoff", "坚韧绷带"),
        "Tingsha": ("disc_payoff", "铜钹"),
        "HoveringKite": ("disc_payoff", "悬浮风筝"),
    },
    "DEFECT": {
        "DataDisk": ("focus_src", "数据磁盘"),
        "Cables": ("frost_payoff", "镀金缆线"),
        "Runic Capacitor": ("focus_src", "符文电容"),
        "Inserter": ("focus_src", "插入器"),
        "FrozenCore": ("frost_src", "冰冻核心"),
        "Mummified Hand": ("power_payoff", "木乃伊之手"),
        "Shuriken": ("claw_payoff", "手里剑"),
        "Kunai": ("claw_payoff", "苦无"),
        "Ornamental Fan": ("claw_payoff", "折扇"),
    },
    "WATCHER": {
        "VioletLotus": ("stance_payoff", "紫莲花"),
        "TeardropLocket": ("calm_src", "泪滴吊坠盒"),
        "Damaru": ("mantra_src", "鼗鼓"),
        "GoldenEye": ("scry_src", "黄金眼"),
        "Melange": ("scry_src", "混合香料"),
        "CloakClasp": ("retain_payoff", "斗篷扣"),
        "Yang": ("stance_payoff", "二元性"),
    },
}
RELIC_ROLES = RELIC_ROLES_BY_CHAR["IRONCLAD"]
UNREMOVABLE = {"AscendersBane", "CurseOfTheBell", "Necronomicurse"}


@dataclass(frozen=True)
class Strategy:
    mode: str = "auto"
    focus: str | None = None

    def __post_init__(self):
        valid_focus = (
            self.focus is None if self.mode == "auto" else self.focus in FOCUSES
        )
        if self.mode not in MODES or not valid_focus:
            raise ValueError("无效的构筑模式或流派")

    @property
    def label(self):
        return MODES[self.mode] + (" · " + FOCUSES[self.focus] if self.focus else "")


def focuses_for(character: str) -> dict[str, str]:
    keys = CHARACTER_FOCUSES.get(character, CHARACTER_FOCUSES["IRONCLAD"])
    return {k: FOCUSES[k] for k in keys}


def rules_for(character: str) -> dict:
    return {**COLORLESS_RULES, **CHARACTER_RULES.get(character, IRONCLAD_RULES)}


def roles_of(cid, level, character="IRONCLAD"):
    rules = rules_for(character)
    roles = set(rules[cid].roles.split())
    if level and cid in {"Blind", "Trip"}:
        roles.add("area")
    if level and cid in {
        "Discovery",
        "Secret Technique",
        "Secret Weapon",
        "Thinking Ahead",
    }:
        roles.discard("once")
    if character == "IRONCLAD":
        if level and cid == "Limit Break":
            roles.discard("once")
        if level and cid == "Warcry":
            roles.add("draw")
    elif character == "THE_SILENT":
        if level and cid == "Calculated Gamble":
            roles.discard("once")
    elif character == "DEFECT":
        if level and cid in {"Hologram", "Rainbow"}:
            roles.discard("once")
    return roles


def evidence(anchors, partners):
    """Standalone signals score at most two. Three requires a complementary role."""
    if not anchors or not partners:
        return min(2, anchors * 2)
    return 2 * min(2, anchors) + min(2, partners)


@dataclass(frozen=True)
class Target:
    value: int
    name: str
    reason: str


class Plan:
    def __init__(self, deck, relics, hp, ratio, floor, strategy, character="IRONCLAD"):
        self.character = character
        self.rules = rules_for(character)
        self.allowed_focuses = CHARACTER_FOCUSES.get(
            character, CHARACTER_FOCUSES["IRONCLAD"]
        )
        self.deck = deck
        self.relics = relics
        self.hp = hp
        self.ratio = ratio
        self.power_cards = sum(1 for c in deck if c.get("type") == "POWER")
        # If an external strategy focus belongs to another character, fall back to auto safely.
        if strategy.focus and strategy.focus not in self.allowed_focuses:
            self.strategy = Strategy("auto", None)
        else:
            self.strategy = strategy
        self.copies = Counter(c["id"] for c in deck)
        self.names = defaultdict(list)
        self.unknown = []
        for c in deck:
            cid = c["id"]
            if cid not in self.rules:
                if c["type"] != "CURSE":
                    self.unknown.append(c["name"])
                continue
            for role in roles_of(cid, c["upgrades"], character):
                self.names[role].append(self.rules[cid].name)
        for rid, (role, name) in RELIC_ROLES_BY_CHAR.get(character, {}).items():
            if rid in relics:
                self.names[role].append(name)
        if character == "IRONCLAD" and self.names["risk"]:
            self.names["source"].extend(self.names["rupture"])
        self.count = Counter({role: len(items) for role, items in self.names.items()})
        n = self.count
        if character == "IRONCLAD":
            if n["burn"]:
                n["draw"] += self.copies["Dark Embrace"]
                n["defense"] += self.copies["Feel No Pain"]
            triggers = n["burn"] - n["engine"] + n["once"] // 2
            if n["payoff"]:
                triggers += n["engine"]
            self.support = {
                "strength": evidence(n["source"], n["multi"] + n["scale"] + n["amplify"]),
                "exhaust": evidence(n["payoff"] + n["engine"], triggers),
                "block": evidence(n["store"] + n["double"] + n["convert"], n["guard"]),
            }
        elif character == "THE_SILENT":
            # Two independent poison sources already provide baseline poison evidence.
            self.support = {
                "poison": evidence(
                    n["poison_src"],
                    n["poison_payoff"] + max(0, n["poison_src"] - 1),
                ),
                "shiv": evidence(n["shiv_gen"], n["shiv_payoff"]),
                "discard": evidence(n["disc_out"], n["disc_payoff"]),
            }
        elif character == "DEFECT":
            self.support = {
                "frost": evidence(
                    n["frost_src"] + n["focus_src"],
                    n["focus_src"] + n["frost_payoff"],
                ),
                "lightning": evidence(
                    n["light_src"],
                    n["light_payoff"] + n["power_payoff"],
                ),
                "claw": evidence(n["zero_atk"], n["claw_payoff"]),
            }
        elif character == "WATCHER":
            # Exclude starter Eruption (1 wrath) + Vigilance (1 calm) from auto-triggering stance until a real payoff or extra stance card is drafted.
            extra_stance = max(0, n["wrath_src"] - 1) + max(0, n["calm_src"] - 1)
            self.support = {
                "stance": evidence(n["stance_payoff"], extra_stance + n["stance_payoff"]),
                "mantra": evidence(n["mantra_src"], n["mantra_payoff"] + max(0, n["mantra_src"] - 1)),
                "retain": evidence(n["retain_card"] + n["scry_src"], n["retain_payoff"]),
            }
        else:
            self.support = {k: 0 for k in self.allowed_focuses}

        self.gaps = {}
        for role, label, target in (
            ("attack", "前期输出", 2),
            ("defense", "防守", 2),
            ("draw", "过牌", 1),
            ("area", "群攻", 1),
        ):
            if n[role] < target:
                self.gaps[role] = label
        self.focus, self.pivot = self._direction(floor)

    def _direction(self, floor):
        preferred = self.strategy.focus
        found = tuple(k for k, v in self.support.items() if v >= 3)
        if self.strategy.mode == "auto":
            return found, ""
        if self.strategy.mode == "prefer" and found:
            best = max(found, key=self.support.get)
            gap = self.support[best] - self.support[preferred]
            if gap >= 4 or (floor >= 7 and gap >= 2 and preferred not in found):
                return (
                    (best,),
                    f"{FOCUSES[preferred]}组件不足，现有配合更适合转向{FOCUSES[best]}，保留原偏好。",
                )
        return (preferred,), ""

    def components(self, *roles):
        return "、".join(
            dict.fromkeys(name for role in roles for name in self.names[role])
        )

    def summary(self):
        role_map = {
            "strength": ("source", "multi", "scale", "amplify"),
            "exhaust": ("payoff", "burn", "fuel"),
            "block": ("store", "double", "convert", "guard"),
            "poison": ("poison_src", "poison_payoff"),
            "shiv": ("shiv_gen", "shiv_payoff"),
            "discard": ("disc_out", "disc_payoff"),
            "frost": ("frost_src", "focus_src", "frost_payoff"),
            "lightning": ("light_src", "light_payoff", "power_payoff"),
            "claw": ("zero_atk", "claw_payoff"),
            "stance": ("wrath_src", "calm_src", "stance_payoff"),
            "mantra": ("mantra_src", "mantra_payoff"),
            "retain": ("retain_card", "scry_src", "retain_payoff"),
        }
        groups = []
        keep = False
        for focus in self.focus:
            names = self.components(*role_map[focus])
            keep |= bool(names)
            groups.append(f"{FOCUSES[focus]} · {names or '等待核心组件'}")
        if not groups:
            if self.character == "THE_SILENT":
                seeds = self.components("poison_src", "shiv_gen", "disc_payoff", "shiv_payoff")
            elif self.character == "DEFECT":
                seeds = self.components("focus_src", "frost_src", "light_src", "claw_payoff")
            elif self.character == "WATCHER":
                seeds = self.components("stance_payoff", "mantra_src", "retain_payoff", "scry_src")
            else:
                seeds = self.components("source", "payoff", "store", "multi", "burn")
            groups.append("方向未定 · " + (seeds or "先补基础能力"))
        missing = list(self.gaps.values())
        if self.character == "IRONCLAD":
            if "strength" in self.focus and not self.count["source"]:
                missing.append("力量来源")
            if (self.count["payoff"] or "exhaust" in self.focus) and not self.count["burn"]:
                missing.append("主动消耗")
            if "block" in self.focus and not self.count["guard"]:
                missing.append("大额格挡")
        elif self.character == "THE_SILENT":
            if "poison" in self.focus and not self.count["poison_src"]:
                missing.append("上毒来源")
            if "shiv" in self.focus and not self.count["shiv_gen"]:
                missing.append("小刀来源")
            if "discard" in self.focus and not self.count["disc_payoff"]:
                missing.append("弃牌收益")
        elif self.character == "DEFECT":
            if "frost" in self.focus and not self.count["focus_src"]:
                missing.append("集中/栏位")
            if "lightning" in self.focus and not self.count["light_payoff"] and not self.count["power_payoff"]:
                missing.append("雷电/能力收益")
            if "claw" in self.focus and not self.count["claw_payoff"]:
                missing.append("零费回收核心")
        elif self.character == "WATCHER":
            if "stance" in self.focus and not self.count["stance_payoff"]:
                missing.append("姿态切换收益")
            if "mantra" in self.focus and self.count["mantra_src"] < 2:
                missing.append("稳定真言源")
            if "retain" in self.focus and not self.count["retain_payoff"]:
                missing.append("保留/预见收益")
        gaps = "、".join(missing) or "基础能力齐备，注意精简"
        message = (
            (self.pivot + "\n" if self.pivot else "")
            + ("建议保留核心  " if keep else "核心  ")
            + " / ".join(groups)
            + "\n短板  "
            + gaps
        )
        if self.unknown:
            message += "。未评估牌组中的" + "、".join(dict.fromkeys(self.unknown))
        return message

    def _matches(self, roles):
        return [f for f in self.focus if roles & THEMES[f]]

    def _synergy(self, roles):
        n = self.count
        if self.character == "THE_SILENT":
            if "poison_payoff" in roles:
                if n["poison_src"]:
                    return 30, f"配合{self.components('poison_src')}放大中毒输出。"
                return -14, "缺少稳定上毒来源，单拿难以发挥。"
            if "poison_src" in roles and (n["poison_payoff"] or n["poison_src"] >= 2):
                return 18, f"与{self.components('poison_src', 'poison_payoff')}形成叠毒联动。"
            if "shiv_payoff" in roles:
                if n["shiv_gen"]:
                    return 30, f"配合{self.components('shiv_gen')}的小刀高频触发收益。"
                return -10, "缺少稳定小刀来源，暂时难放大收益。"
            if "shiv_gen" in roles and n["shiv_payoff"]:
                return 22, f"大量小刀可直接触发{self.components('shiv_payoff')}。"
            if "disc_payoff" in roles:
                if n["disc_out"] >= 2:
                    return 28, f"配合{self.components('disc_out')}稳定触发弃牌收益。"
                return -12, "主动弃牌手段不足，容易卡手。"
            if "disc_out" in roles and n["disc_payoff"]:
                return 20, f"弃牌可触发{self.components('disc_payoff')}。"
            return 0, ""
        if self.character == "DEFECT":
            if "focus_src" in roles and (n["frost_src"] >= 1 or n["light_src"] >= 2):
                return 24, f"集中与栏位直接放大{self.components('frost_src', 'light_src')}收益。"
            if "frost_payoff" in roles:
                if n["frost_src"] or n["focus_src"]:
                    return 24, f"配合{self.components('frost_src', 'focus_src')}扩大冰霜/黑暗收益。"
                return -12, "缺少足够冰霜球或集中支撑，单拿偏慢。"
            if "frost_src" in roles and n["focus_src"]:
                return 22, f"配合{self.components('focus_src')}构筑极稳防线。"
            if "power_payoff" in roles:
                if self.power_cards >= 2 or "Mummified Hand" in self.relics:
                    return 22, f"牌组已有 {self.power_cards} 张能力牌，可稳定触发能力联动。"
                if self.power_cards == 0:
                    return -10, "牌组尚无能力牌支撑，单拿难以发挥。"
                return 0, ""
            if "light_payoff" in roles:
                if n["light_src"] >= 3:
                    return 24, f"配合{self.components('light_src')}放大雷球输出。"
                return -12, "闪电球来源不足，暂时难发挥。"
            if "claw_payoff" in roles:
                if n["zero_atk"] >= 2:
                    return 26, f"配合{self.components('zero_atk')}高频打零费循环。"
                return -12, "零费牌密度不足，单拿收益有限。"
            if "zero_atk" in roles and n["claw_payoff"]:
                return 22, f"零费牌可直接被{self.components('claw_payoff')}回收或强化。"
            return 0, ""
        if self.character == "WATCHER":
            extra_stance = max(0, n["wrath_src"] - 1) + max(0, n["calm_src"] - 1)
            if "stance_payoff" in roles:
                if extra_stance >= 1 or ({"VioletLotus", "TeardropLocket"} & self.relics):
                    return 22, f"配合{self.components('wrath_src', 'calm_src')}频繁切换姿态获益。"
                return 0, ""
            if roles & {"wrath_src", "calm_src"} and n["stance_payoff"]:
                return 20, f"低费切姿态直接触发{self.components('stance_payoff')}。"
            if "mantra_payoff" in roles:
                if n["mantra_src"]:
                    return 24, f"配合{self.components('mantra_src')}放大真言与神格收益。"
                return -10, "缺少持续真言源，爆发依赖单卡。"
            if "mantra_src" in roles and (n["mantra_src"] or n["mantra_payoff"]):
                return 20, f"与{self.components('mantra_src', 'mantra_payoff')}加速进入神格。"
            if "retain_payoff" in roles:
                if n["retain_card"] or n["scry_src"]:
                    return 22, f"配合{self.components('retain_card', 'scry_src')}发挥保留与预见联动。"
                return -12, "保留或预见组件不足，单拿收益有限。"
            if roles & {"retain_card", "scry_src"} and n["retain_payoff"]:
                return 18, f"可直接触发{self.components('retain_payoff')}。"
            return 0, ""

        # Ironclad synergy rules
        if roles & {"multi", "scale", "amplify", "heal"}:
            if n["source"]:
                gain = "多段攻击逐段受益" if "multi" in roles else "提高力量收益"
                return 28, f"配合{self.components('source')}的力量，{gain}。"
            if roles & {"scale", "amplify"}:
                return -18, "缺少稳定力量来源，暂时难发挥。"
        if roles & {"source", "temp"} and n["multi"] + n["scale"] + n["amplify"]:
            return (
                19,
                f"力量可放大{self.components('multi', 'scale', 'amplify')}的收益。",
            )
        if "payoff" in roles:
            if n["burn"] or n["once"] >= 2:
                return 33, f"{self.components('burn', 'once')}能触发消耗收益。"
            return -12, "主动消耗不足，单拿难以运转。"
        if "recover" in roles and n["once"]:
            return 18, f"可回收{self.components('once')}。"
        if "burn" in roles or "once" in roles:
            if n["payoff"]:
                return (
                    22 if "burn" in roles else 7
                ), f"消耗能触发{self.components('payoff')}。"
            if "burn" in roles and "engine" not in roles and n["debris"]:
                return 9, "可处理状态牌，注意消耗目标。"
        if "fuel" in roles and n["burn"]:
            return 20, "可供烧牌组件消耗，返还能量。"
        if roles & {"convert", "double"}:
            if n["guard"] and (n["store"] or n["double"]):
                return (
                    37,
                    f"配合{self.components('store', 'double', 'guard')}累积格挡。",
                )
            if n["guard"] >= 2:
                return 13, "有大额格挡，但仍依赖同回合抽到。"
            return -9, "缺少稳定的大额格挡，容易卡手。"
        if "store" in roles and n["guard"]:
            return 15, f"可保留{self.components('guard')}的剩余格挡。"
        if "guard" in roles and n["store"] + n["convert"] + n["double"]:
            return 12, f"为{self.components('store', 'convert', 'double')}提供格挡。"
        if "status" in roles and n["debris"]:
            return 15, "能利用牌组产生的状态牌。"
        if "rupture" in roles and n["risk"]:
            return 25, f"可由{self.components('risk')}的生命代价触发。"
        return 0, ""

    def reward(self, obj):
        cid = _text(obj, "id")
        level = _number(obj, "upgrades") if "upgrades" in obj else 0
        rule = self.rules.get(cid)
        if not rule or (level > 1 and cid != "Searing Blow"):
            return None
        roles = roles_of(cid, level, self.character)
        synergy, link = self._synergy(roles)
        score = rule.value + synergy
        reason = ("已升级。" if level else "") + rule.effect(level) + link
        if level:
            score += max(3, rule.smith // 10) + min(20, (level - 1) * 5)
        matches = self._matches(roles)
        if matches:
            bonus = {"auto": 10, "prefer": 16, "lock": 22}
            score += bonus[self.strategy.mode]
            reason += "契合" + "、".join(FOCUSES[f] for f in matches) + "方向。"
        needed = [role for role in self.gaps if role in roles]
        if needed:
            score += max(
                {"area": 21, "attack": 12, "draw": 15, "defense": 14}[r] for r in needed
            )
            reason += "补足" + "、".join(self.gaps[r] for r in needed) + "。"
        elif not matches and not link:
            if roles & {"attack", "defense", "draw", "area"}:
                score -= 16
                reason += "同类功能已足，继续拿可能稀释核心。"
            elif self.focus and len(self.deck) >= 16:
                score -= 10
                reason += "与当前核心缺少配合，继续拿会稀释抽牌。"
        if self.strategy.mode == "lock" and not matches:
            char_themes = [THEMES[f] for f in self.allowed_focuses]
            foreign = any(roles & theme for theme in char_themes)
            if foreign and not ({"draw", "defense", "area"} & set(needed)):
                score = min(score, 40)
                reason += "偏离锁定方向，优先保留牌位。"
        if "risk" in roles and (self.ratio < 0.45 or self.hp <= 6):
            score = min(score - 26, 43)
            reason += "当前生命偏低，代价过高。"
        copies = self.copies[cid]
        if copies:
            score -= 18 * copies + 10 * max(0, copies - 1)
            reason += f"已有 {copies} 张，重复拿会稀释其他组件。"
        if cid not in CARDS:
            reason += "暂未纳入战斗模拟。"
        return score, reason

    def skip(self):
        deck_size = len(self.deck)
        soft_cap = 14 if self.character == "WATCHER" else 16
        over = max(0, deck_size - soft_cap)
        if self.character == "WATCHER":
            bloat = min(22, over * 2)
        else:
            bloat = min(18, (over * 3) // 2)
        if self.gaps:
            bloat //= 2
        if self.focus:
            base = 53 + bloat
            prefix = f"牌组已有 {deck_size} 张，" if bloat >= 4 else ""
            return base, prefix + "保持牌组精简，避免稀释" + "、".join(
                FOCUSES[f] for f in self.focus
            ) + "方向的关键牌。"
        base = 50 + bloat
        prefix = f"牌组已有 {deck_size} 张，" if bloat >= 4 else ""
        return base, prefix + "保持牌组精简，但会放弃本次补强机会。"

    def target(self, kind, card):
        cid, level = card["id"], card["upgrades"]
        if kind != "upgrade" and card["type"] == "CURSE":
            return 100, "优先清理诅咒，减少无效抽牌。"
        if cid not in self.rules:
            return None
        rule = self.rules[cid]
        roles = roles_of(cid, level, self.character)
        matches = self._matches(roles)
        focus = "、".join(FOCUSES[f] for f in matches)
        needed = [label for role, label in self.gaps.items() if role in roles]
        if kind == "upgrade":
            score = rule.smith
            reason = "升级后" + rule.effect(level + 1)
            if matches:
                score += 24
                reason += f"强化{focus}核心。"
            elif needed:
                score += 8
                reason += "补足" + "、".join(needed) + "。"
            elif "starter" in roles and cid not in {
                "Bash",
                "Neutralize",
                "Zap",
                "Dualcast",
                "Eruption",
            }:
                reason += "基础牌提升有限。"
            return score, reason
        if matches:
            return None, f"保留{focus}核心，永久移出会削弱现有配合。"
        if cid in {"Strike_R", "Strike_G", "Strike_B", "Strike_P"}:
            if cid == "Strike_R" and self.copies["Perfected Strike"]:
                return 45, "删打击会降低完美打击的伤害，谨慎精简。"
            return 85 - 10 * level, "精简基础打击，提高关键牌上手率。"
        if cid in {"Defend_R", "Defend_G", "Defend_B", "Defend_P"}:
            if "defense" in self.gaps:
                return 54, "仍缺防守，移除后要补格挡。"
            return 72 - 10 * level, "已有其他防守，可精简基础牌。"
        if needed:
            return None, "优先保留，仍缺" + "、".join(needed) + "。"
        if self.copies[cid] > 1:
            return 46 - 5 * level, "已有同名牌，可减少重复功能。"
        return 12 - 5 * level, "移除会损失现有功能，有基础牌时先考虑基础牌。"

    def best_target(self, kind) -> Target | None:
        choices = []
        for card in self.deck:
            if kind == "upgrade" and not card["can_upgrade"]:
                continue
            if kind != "upgrade" and card["id"] in UNREMOVABLE:
                continue
            result = self.target(kind, card)
            if result and result[0] is not None:
                order = (-result[0], card["id"], card["upgrades"], card["name"])
                choices.append((order, Target(result[0], card["name"], result[1])))
        return min(choices, key=lambda item: item[0])[1] if choices else None

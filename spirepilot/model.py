"""Validate the decision boundary. Never infer absent combat facts."""

import json
from dataclasses import dataclass
from pathlib import Path

CARDS = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))
# Passive modifiers already reflected in the snapshot, or outside the current turn.
RELICS = {
    "Burning Blood",
    "Vajra",
    "Anchor",
    "Bag of Marbles",
    "Oddly Smooth Stone",
    "Lantern",
    "Strawberry",
    "Pear",
    "Mango",
    "Bag of Preparation",
    "Happy Flower",
    "Art of War",
    "Golden Idol",
    "CeramicFish",
    "Question Card",
    "Omamori",
    "Old Coin",
    "PreservedInsect",
    "Potion Belt",
    "Dream Catcher",
    "MealTicket",
    "Matryoshka",
    "Regal Pillow",
    "War Paint",
    "Whetstone",
    "Empty Cage",
    "NeowsBlessing",
    "Black Blood",
    "Singing Bowl",
    "Sozu",
    "WingedGreaves",
    "Fusion Hammer",
    "Coffee Dripper",
    "Pantograph",
    "Membership Card",
    "Smiling Mask",
    "Cursed Key",
    "Philosopher's Stone",
    "Ectoplasm",
    "SlaversCollar",
    "Tiny House",
    "Molten Egg 2",
    "Toxic Egg 2",
    "Frozen Egg 2",
}
ENEMIES = {
    "Cultist",
    "JawWorm",
    "FuzzyLouseNormal",
    "FuzzyLouseDefensive",
    "AcidSlime_S",
    "AcidSlime_M",
    "SpikeSlime_S",
    "SpikeSlime_M",
    "SlaverRed",
    "SlaverBlue",
    "Looter",
    "Sentry",
    "GremlinFat",
    "GremlinThief",
    "GremlinTsundere",
}
ATTACKS = {"ATTACK", "ATTACK_BUFF", "ATTACK_DEBUFF", "ATTACK_DEFEND"}
PASSIVE = {
    "BUFF",
    "DEBUFF",
    "STRONG_DEBUFF",
    "DEFEND",
    "DEFEND_BUFF",
    "DEFEND_DEBUFF",
    "ESCAPE",
    "STUN",
}


class Unsupported(ValueError):
    """No advice until a valid snapshot arrives."""


@dataclass(frozen=True, slots=True)
class Card:
    slot: int
    id: str
    cost: int
    upgrades: int

    @property
    def rule(self):
        return CARDS[self.id]

    @property
    def name(self):
        return self.rule["name"] + "+" * self.upgrades


@dataclass(frozen=True, slots=True)
class Enemy:
    name: str
    hp: int
    block: int
    incoming: int
    vulnerable: int
    curl: int
    artifact: int = 0


@dataclass(frozen=True, slots=True)
class State:
    hp: int
    energy: int
    block: int
    strength: int
    dexterity: int
    weak: bool
    frail: bool
    hand: tuple[Card, ...]
    enemies: tuple[Enemy, ...]


def _number(obj, key, low=0, high=9999):
    value = obj[key]
    if type(value) is not int or not low <= value <= high:
        raise Unsupported(f"数值异常 · {key}")
    return value


def _text(obj, key):
    value = obj[key]
    if not isinstance(value, str) or not 0 < len(value) <= 128:
        raise Unsupported(f"文本异常 · {key}")
    return value


def _items(obj, key, limit):
    values = obj[key]
    if not isinstance(values, list) or len(values) > limit:
        raise Unsupported(f"列表异常 · {key}")
    if not all(isinstance(v, dict) for v in values):
        raise Unsupported(f"条目异常 · {key}")
    return values


def _powers(obj, allowed):
    values = obj["powers"]
    if not isinstance(values, dict):
        raise Unsupported("状态列表异常")
    for key in values:
        if key not in allowed:
            raise Unsupported(f"暂未支持状态 · {key}")
        _number(values, key, -999 if key in {"Strength", "Dexterity"} else 0)
    return values


def _enemy(obj):
    kind = _text(obj, "id")
    if kind not in ENEMIES:
        raise Unsupported(f"暂未支持敌人 · {kind}")
    powers = _powers(
        obj,
        {
            "Strength",
            "Vulnerable",
            "Curl Up",
            "Ritual",
            "Weakened",
            "Thievery",
            "Artifact",
        },
    )
    intent = _text(obj, "intent")
    damage = _number(obj, "damage")
    hits = _number(obj, "hits", 0, 100)
    if intent in ATTACKS:
        if not hits:
            raise Unsupported("缺少攻击次数")
    elif intent not in PASSIVE or hits or damage:
        raise Unsupported(f"无法确定意图 · {intent}")
    # Effective displayed damage already includes Weak, Strength and player Vulnerable.
    return Enemy(
        _text(obj, "name"),
        _number(obj, "hp", 1),
        _number(obj, "block"),
        damage * hits,
        powers.get("Vulnerable", 0),
        powers.get("Curl Up", 0),
        powers.get("Artifact", 0),
    )


def _parse(obj):
    _text(obj, "run")
    if _text(obj, "character") != "IRONCLAD" or _number(obj, "act", 1) != 1:
        raise Unsupported("当前仅支持铁甲战士第一章")
    _number(obj, "floor", 1)
    _number(obj, "turn", 1)
    _number(obj, "ascension", 0, 20)
    player = obj["player"]
    hp = _number(player, "hp", 1, _number(player, "max_hp", 1))
    powers = _powers(
        player, {"Strength", "Dexterity", "Frail", "Weakened", "Vulnerable", "Flex"}
    )
    for relic in _items(obj, "relics", 128):
        rid = _text(relic, "id")
        if rid not in RELICS:
            raise Unsupported(f"暂未支持遗物 · {rid}")
        _number(relic, "counter", -9999, 999999)
    hand = []
    for slot, item in enumerate(_items(obj, "hand", 10), 1):
        cid = _text(item, "id")
        if cid not in CARDS:
            raise Unsupported(f"暂未支持手牌 · {item.get('name') or cid}")
        if CARDS[cid].get("x_cost"):
            cost = _number(item, "cost", -1, -1)
        else:
            cost = _number(item, "cost", -2 if CARDS[cid].get("unplayable") else 0, 999)
        level = _number(item, "upgrades", 0, 1)
        for stat in ("damage", "block"):
            field = "base_" + stat
            if field in item and stat in CARDS[cid]:
                if _number(item, field, -999) != CARDS[cid][stat][level]:
                    raise Unsupported(f"基础属性不符 · {CARDS[cid]['name']} · {field}")
        hand.append(Card(slot, cid, cost, level))
    enemies = tuple(_enemy(e) for e in _items(obj, "enemies", 5))
    if not enemies:
        raise Unsupported("没有存活敌人")
    return State(
        hp,
        _number(player, "energy", 0, 99),
        _number(player, "block", 0, 999),
        powers.get("Strength", 0),
        powers.get("Dexterity", 0),
        bool(powers.get("Weakened")),
        bool(powers.get("Frail")),
        tuple(hand),
        enemies,
    )


def parse_state(data) -> State:
    try:
        return _parse(data)
    except (KeyError, TypeError, IndexError) as exc:
        raise Unsupported(f"局面字段缺失或格式错误 · {exc}") from exc

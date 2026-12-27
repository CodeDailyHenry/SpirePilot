"""Evaluate visible routes without assuming future combat or event outcomes."""

from functools import lru_cache

from .model import Unsupported, _items, _number, _text

ROOMS = {
    "fight": "普通战",
    "elite": "精英",
    "burning": "强化精英",
    "event": "问号",
    "shop": "商店",
    "rest": "篝火",
    "chest": "宝箱",
}


def _columns(items, allow_empty=False):
    if (
        not isinstance(items, list)
        or (not items and not allow_empty)
        or any(type(x) is not int or not 0 <= x <= 6 for x in items)
        or len(set(items)) != len(items)
    ):
        raise Unsupported("地图列或连线异常")
    return sorted(items)


def routes(data, hp_ratio, gold, relics):
    """One best continuation per playable next node, cached per resource state."""
    nodes = {}
    for node in _items(data, "nodes", 105):
        key = (_number(node, "y", 0, 14), _number(node, "x", 0, 6))
        kind = _text(node, "kind")
        if kind not in ROOMS or key in nodes:
            raise Unsupported("地图房间类型或坐标异常")
        nodes[key] = kind, _columns(node["next"], allow_empty=True)
    if not nodes:
        raise Unsupported("未读取到路线")
    first, last = min(nodes)[0], max(nodes)[0]
    starts = _columns(data["starts"])
    if any((first, x) not in nodes for x in starts):
        raise Unsupported("当前可选节点缺失")
    for (y, _), (_, links) in nodes.items():
        if (y < last and not links) or any((y + 1, x) not in nodes for x in links):
            raise Unsupported("地图连线不完整")

    @lru_cache(None)
    def best(y, x, rested, shopped, elites):
        room, links = nodes[y, x]
        # These are preference points, not predicted HP or probabilities.
        low = hp_ratio < 0.5 and not rested
        if room == "rest":
            heal = low and "Coffee Dripper" not in relics
            value = 15 if heal else (1 if "Fusion Hammer" in relics else 6)
            rested = rested or heal
        elif room == "shop":
            value = 1 if shopped else (8 if gold >= 100 else 4 if gold >= 75 else 0)
            shopped = True
        elif room in {"elite", "burning"}:
            value = -14 if low else (9 if elites == 0 else 2)
            if room == "burning":
                value -= 4
            elites = 1
        else:
            value = {"fight": 1 if low else 4, "event": 3, "chest": 6}[room]
        suffix, path = max(
            (best(y + 1, dest, rested, shopped, elites) for dest in links),
            key=lambda item: item[0],
            default=(0, ()),
        )
        return value + suffix, ((x, room),) + path

    for x in starts:
        score, path = best(first, x, False, False, 0)
        kind = path[0][1]
        summary = []
        for k in ("rest", "elite", "burning", "shop", "fight", "event", "chest"):
            count = sum(room == k for _, room in path)
            if count:
                summary.append(f"{ROOMS[k]} {count}")
        yield (
            score,
            f"第 {x + 1} 列 · {ROOMS[kind]}",
            "  /  ".join(summary),
            tuple(f"{col + 1}列{ROOMS[room]}" for col, room in path),
            tuple(col for col, _ in path),
        )

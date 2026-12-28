"""Evaluate visible routes without assuming future combat or event outcomes."""

from functools import lru_cache

from .model import Unsupported, _items, _number, _text
from .potions import POTIONS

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


def _combat_potions(data) -> int:
    potions = data.get("potions")
    if not isinstance(potions, list):
        return 0
    return sum(
        1
        for p in potions
        if isinstance(p, dict)
        and p.get("id") in POTIONS
        and p.get("usable", True) is not False
    )


def _relic_counter(data, rid: str) -> int:
    relics = data.get("relics")
    if not isinstance(relics, list):
        return 0
    for item in relics:
        if isinstance(item, dict) and item.get("id") == rid:
            cnt = item.get("counter", 0)
            return cnt if type(cnt) is int and cnt > 0 else 0
    return 0


def routes(data, hp_ratio, gold, relics, plan=None):
    """One best continuation per playable next node, cached per resource & deck state."""
    nodes = {}
    row_cols: dict[int, list[int]] = {}
    for node in _items(data, "nodes", 105):
        key = (_number(node, "y", 0, 14), _number(node, "x", 0, 6))
        kind = _text(node, "kind")
        if kind not in ROOMS or key in nodes:
            raise Unsupported("地图房间类型或坐标异常")
        nodes[key] = kind, _columns(node["next"], allow_empty=True)
        row_cols.setdefault(key[0], []).append(key[1])
    if not nodes:
        raise Unsupported("未读取到路线")
    for cols in row_cols.values():
        cols.sort()
    first, last = min(nodes)[0], max(nodes)[0]
    starts = _columns(data["starts"])
    flight_starts = (
        set(_columns(data["flight_starts"], allow_empty=True))
        if "flight_starts" in data
        else set()
    )
    if any((first, x) not in nodes for x in starts):
        raise Unsupported("当前可选节点缺失")
    for (y, _), (_, links) in nodes.items():
        if (y < last and not links) or any((y + 1, x) not in nodes for x in links):
            raise Unsupported("地图连线不完整")

    gaps = set(plan.gaps) if plan is not None else set()
    has_focus = bool(plan and plan.focus)
    potion_count = _combat_potions(data)
    boss = str(data.get("boss") or "")
    goal = str(data.get("goal") or "act3")
    keys = set(data.get("keys") or ()) if isinstance(data.get("keys"), list) else set()
    act = int(data.get("act") or 1)
    need_emerald = goal == "heart" and "emerald" not in keys
    need_attack = "attack" in gaps
    need_defense = "defense" in gaps
    need_area = "area" in gaps
    neow_init = min(3, _relic_counter(data, "NeowsBlessing")) if act == 1 else 0
    flights_init = min(3, _relic_counter(data, "WingedGreaves"))

    @lru_cache(None)
    def best(y, x, rested, shopped, elites, prepped, neow, flights):
        room, links = nodes[y, x]
        # Heuristic preference points, not predicted HP or probabilities.
        low = hp_ratio < 0.5 and not rested
        next_rested, next_shopped, next_elites, next_prepped = (
            rested,
            shopped,
            elites,
            prepped,
        )
        next_neow = neow
        if room == "rest":
            heal = low and "Coffee Dripper" not in relics
            value = 15 if heal else (1 if "Fusion Hammer" in relics else 6)
            if not heal and "Fusion Hammer" not in relics and (need_attack or need_defense):
                value += 2
            next_rested = rested or heal
            next_prepped = min(2, prepped + 1)
        elif room == "shop":
            value = 1 if shopped else (8 if gold >= 100 else 4 if gold >= 75 else 0)
            if not shopped and gold >= 75 and (need_attack or need_defense or need_area):
                value += 2
            next_shopped = True
            next_prepped = min(2, prepped + (1 if gold >= 75 else 0))
        elif room in {"elite", "burning"}:
            if neow > 0:
                # Neow's Lament makes this elite 1 HP: safe free relic & rare-card chance.
                value = 24 if elites == 0 else 18
                next_neow = neow - 1
            elif low:
                value = -14
            else:
                value = 9 if elites == 0 else 2
                # Deck readiness before an elite: missing early damage/defense without
                # prior strengthening makes immediate elites riskier; established builds gain.
                if prepped == 0:
                    if need_attack:
                        value -= 4
                    if need_defense:
                        value -= 2
                    if need_area:
                        value -= 1
                    if not need_attack and not need_defense and has_focus:
                        value += 3
                    elif not need_attack and not need_defense:
                        value += 1
                    if potion_count and (need_attack or need_defense):
                        value += min(3, potion_count * 2)
                elif not need_attack and has_focus:
                    value += 2
            if room == "burning":
                if need_emerald:
                    value += 14 if act >= 3 else 4
                else:
                    value -= 4
            next_elites = 1
        else:
            if room == "fight" and neow > 0:
                value = 6
                next_neow = neow - 1
            else:
                value = {"fight": 1 if low else 4, "event": 3, "chest": 6}[room]
                if room == "fight" and not low and (need_attack or need_area):
                    value += 1
            if room == "fight":
                next_prepped = min(2, prepped + 1)
        candidates = []
        link_set = set(links)
        for dest in links:
            s_val, s_path = best(
                y + 1,
                dest,
                next_rested,
                next_shopped,
                next_elites,
                next_prepped,
                next_neow,
                flights,
            )
            candidates.append((s_val, s_path))
        if flights > 0 and y < last:
            for dest in row_cols.get(y + 1, ()):
                if dest in link_set:
                    continue
                s_val, s_path = best(
                    y + 1,
                    dest,
                    next_rested,
                    next_shopped,
                    next_elites,
                    next_prepped,
                    next_neow,
                    flights - 1,
                )
                # Slight opportunity cost (-1) prevents spending a flight charge for zero gain.
                marked = (
                    ((s_path[0][0], s_path[0][1], True),) + s_path[1:]
                    if s_path
                    else s_path
                )
                candidates.append((s_val - 1, marked))
        suffix, path = max(candidates, key=lambda item: item[0], default=(0, ()))
        return value + suffix, ((x, room, False),) + path

    for x in starts:
        is_flight_start = x in flight_starts
        start_flights = max(0, flights_init - 1) if is_flight_start else flights_init
        score, raw_path = best(first, x, False, False, 0, 0, neow_init, start_flights)
        if is_flight_start:
            score -= 1
            path = ((raw_path[0][0], raw_path[0][1], True),) + raw_path[1:]
        else:
            path = raw_path
        kind = path[0][1]
        summary = []
        for k in ("rest", "elite", "burning", "shop", "fight", "event", "chest"):
            count = sum(room == k for _, room, _ in path)
            if count:
                summary.append(f"{ROOMS[k]} {count}")
        notes = []
        rest_dist = next((i for i, (_, r, _) in enumerate(path) if r == "rest"), None)
        elite_dist = next(
            (i for i, (_, r, _) in enumerate(path) if r in {"elite", "burning"}), None
        )
        # Check whether Neow's Lament can reach an elite within remaining 1-HP charges.
        if neow_init > 0 and elite_dist is not None:
            fights_before = sum(
                1 for _, r, _ in path[:elite_dist] if r == "fight"
            )
            events_before = sum(
                1 for _, r, _ in path[:elite_dist] if r == "event"
            )
            if fights_before < neow_init:
                if events_before == 0:
                    notes.append(
                        f"涅奥的悲恸（剩 {neow_init} 战 1 血）可稳定狙击精英"
                    )
                else:
                    notes.append(
                        f"涅奥的悲恸（剩 {neow_init} 战 1 血）有望狙击精英（注意途中 {events_before} 个问号房可能触发战斗）"
                    )
        flight_hops = sum(1 for _, _, fl in path if fl)
        if flight_hops:
            notes.append(f"含羽翼之靴飞行 {flight_hops} 次")
        if rest_dist is not None:
            notes.append("本步即篝火" if rest_dist == 0 else f"距下个篝火 {rest_dist} 步")
        if elite_dist == 0 and neow_init == 0 and (need_attack or need_defense):
            missing = "、".join(
                label for role, label in (("attack", "前期输出"), ("defense", "防守")) if role in gaps
            )
            tip = f"直面精英且缺{missing}"
            if potion_count:
                tip += f"（当前有 {potion_count} 瓶战斗药水可缓冲）"
            notes.append(tip)
        elif elite_dist is not None and elite_dist > 0 and neow_init == 0 and (need_attack or need_defense):
            notes.append("进精英前有补强或休整机会")
        elif elite_dist is not None and not need_attack and not need_defense and has_focus:
            notes.append("牌组攻防较齐，适合争取精英")
        if boss:
            notes.append(f"本层首领 {boss}")
        if need_emerald and any(r == "burning" for _, r, _ in path):
            notes.append("心脏路线可经由强化精英取绿钥匙")
        reason = "  /  ".join(summary) + (" · " + "；".join(notes) if notes else "")
        head_label = f"第 {x + 1} 列 · {ROOMS[kind]}" + ("（飞行）" if is_flight_start else "")
        yield (
            score,
            head_label,
            reason,
            tuple(
                f"{col + 1}列{ROOMS[room]}" + ("(飞)" if fl else "")
                for col, room, fl in path
            ),
            tuple(col for col, _, _ in path),
        )

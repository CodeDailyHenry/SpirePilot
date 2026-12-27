"""Text shared by the desktop view and the offline command."""

from .combat import Candidate, Played, Result
from .model import CARDS

INTENTS = {
    "ATTACK": "攻击",
    "ATTACK_BUFF": "攻击＋强化",
    "ATTACK_DEBUFF": "攻击＋削弱",
    "ATTACK_DEFEND": "攻击＋防御",
    "BUFF": "强化",
    "DEBUFF": "削弱",
    "STRONG_DEBUFF": "强力削弱",
    "DEFEND": "防御",
    "DEFEND_BUFF": "防御＋强化",
    "DEFEND_DEBUFF": "防御＋削弱",
    "ESCAPE": "逃跑",
    "STUN": "眩晕",
}


def card_name(item):
    rule = CARDS.get(item["id"])
    if rule:
        return rule["name"] + ("+" if item.get("upgrades") else "")
    return str(item.get("name") or item["id"])


def intent(enemy):
    kind = enemy["intent"]
    label = INTENTS.get(kind, "意图不明")
    if kind.startswith("ATTACK"):
        label += f" {enemy['damage']}"
        if enemy["hits"] != 1:
            label += f" × {enemy['hits']}"
    return label


def play_text(step: Played):
    return step.name + (f" → {step.target_name}" if step.target_name else "")


def line(candidate: Candidate):
    return "  ›  ".join(play_text(s) for s in candidate.steps) or "结束回合"


def outcome(candidate: Candidate):
    o = candidate.outcome
    if o.won:
        return "本回合击杀"
    if o.lethal:
        return f"致命伤害 {o.loss}"
    return f"预计掉血 {o.loss}" if o.loss else "预计无伤"


def reason(result: Result):
    best = result.best
    o = best.outcome
    if o.won:
        return f"清除全部威胁，避免 {result.baseline.loss} 点战损。无需结束回合。"
    if o.lethal:
        return "当前方案仍会受到致命伤害，请检查可用药水。"
    if not best.steps:
        return "继续出牌未改善本回合的战损或击杀结果。"
    saved = result.baseline.loss - o.loss
    benefit = (
        f"比直接结束回合少掉 {saved} 点生命。"
        if saved
        else f"敌方剩余 {o.remaining} 点生命。"
    )
    return f"剩余攻击 {o.incoming}，格挡 {o.block}。{benefit}"


def summary(result: Result):
    return "  ·  ".join(
        [
            "已穷举" if result.complete else "当前最佳，搜索受限",
            f"{result.nodes} 个节点",
            f"{result.elapsed_ms:g} ms",
        ]
    )

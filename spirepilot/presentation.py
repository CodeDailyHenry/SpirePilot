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
    "SLEEP": "沉睡",
    "STUN": "眩晕",
    "UNKNOWN": "蓄力/分裂",
}


def card_name(item):
    rule = CARDS.get(item["id"])
    if rule:
        if item["id"] == "Searing Blow" and item.get("upgrades"):
            return f"灼热攻击+{item['upgrades']}"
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
    suffix = "（消耗药水）" if o.potion_cost else ""
    if o.pending:
        return "结算后重算" + suffix
    if o.ended:
        return "结束回合后击杀" + suffix
    if o.won:
        return "本回合击杀" + suffix
    if o.lethal:
        return f"致命伤害 {o.loss}" + suffix
    if o.healed:
        return f"预计净回复 {o.healed}" + suffix
    base = f"预计净掉血 {o.loss}" if o.loss else "预计生命不变"
    return base + suffix


def reason(result: Result):
    best = result.best
    o = best.outcome
    ignored = (
        "未参与评估药水：" + "、".join(result.ignored_potions) + "，请自行判断。"
        if result.ignored_potions
        else ""
    )
    if o.pending:
        return (
            "、".join(o.pending)
            + "。仅列出当前可判断的步骤，请等新局面后重算。"
            + ignored
        )
    change = f"净回复 {o.healed}" if o.healed else f"净掉血 {o.loss}"
    max_hp = f"，最大生命 +{o.max_hp_gain}" if o.max_hp_gain else ""
    if o.ended:
        return f"结束回合后由持续伤害或反伤击杀，预计{change}{max_hp}。" + ignored
    if o.won:
        return f"清除全部威胁，预计{change}{max_hp}。无需结束回合。" + ignored
    if result.conditional and not best.steps:
        warning = "直接结束有致命风险。" if o.lethal else ""
        return (
            warning
            + "以下效果需结算后重算。"
            + " / ".join(result.conditional)
            + ignored
        )
    if o.lethal:
        return "当前方案仍会受到致命伤害，请检查可用药水。" + ignored
    if not best.steps:
        return "继续出牌未改善本回合的战损或击杀结果。" + ignored
    saved = result.baseline.loss - o.loss
    if saved > 0:
        benefit = f"比直接结束回合少掉 {saved} 点生命。"
    elif o.remaining < result.baseline.remaining:
        extra = f"以 {o.loss - result.baseline.loss} 点生命换取" if saved < 0 else ""
        benefit = f"{extra}敌方剩余 {o.remaining} 点生命。"
    elif o.setup > 0:
        benefit = "已建立后续回合收益。"
    else:
        benefit = f"敌方剩余 {o.remaining} 点生命。"
    if max_hp:
        benefit += f"最大生命 +{o.max_hp_gain}。"
    note = next((s for s in result.conditional if "需采集器" in s), "")
    return f"剩余攻击 {o.incoming}，格挡 {o.block}。{benefit}" + note + ignored


def summary(result: Result):
    label = "已穷举" if result.complete else "当前最佳，搜索受限"
    if result.conditional:
        label = (
            "搜索受限，操作后重算" if result.truncated else "含待结算分支，操作后重算"
        )
    return "  ·  ".join(
        [
            label,
            f"{result.nodes} 个节点",
            f"{result.elapsed_ms:g} ms",
        ]
    )

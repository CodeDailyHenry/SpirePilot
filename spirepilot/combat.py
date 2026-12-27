"""Single-turn deterministic rules and bounded search, shared by live and replay."""

from collections import deque
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Callable, Iterator

from .model import State


@dataclass(frozen=True, slots=True)
class Action:
    slot: int
    target: int | None = None


@dataclass(frozen=True, slots=True)
class Played:
    action: Action
    name: str
    target_name: str
    cost: int
    damage: int
    events: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Step:
    state: State
    played: Played

    @property
    def damage(self):
        return self.played.damage


@dataclass(frozen=True, slots=True)
class Outcome:
    won: bool
    lethal: bool
    kills: int
    remaining: int
    incoming: int
    block: int
    loss: int
    energy: int


@dataclass(frozen=True, slots=True)
class Candidate:
    steps: tuple[Played, ...]
    outcome: Outcome

    @property
    def rank(self):
        o = self.outcome
        return (
            o.won,
            not o.lethal,
            -o.loss,
            o.kills,
            -o.remaining,
            o.energy,
            -len(self.steps),
        )


@dataclass(frozen=True, slots=True)
class Result:
    candidates: tuple[Candidate, ...]
    baseline: Outcome
    nodes: int
    complete: bool
    elapsed_ms: float

    @property
    def best(self):
        return self.candidates[0]


def legal(state: State) -> Iterator[Action]:
    targets = [i for i, e in enumerate(state.enemies, 1) if e.hp]
    if not targets:
        return
    for card in state.hand:
        if card.cost > state.energy or card.rule.get("unplayable"):
            continue
        if card.rule.get("target") == "one":
            for target in targets:
                yield Action(card.slot, target)
        else:
            yield Action(card.slot)


def apply(state: State, action: Action) -> Step:
    if action not in legal(state):
        raise ValueError("无效手牌、目标或费用")
    card = next(c for c in state.hand if c.slot == action.slot)
    rule, level = card.rule, card.upgrades
    enemies = list(state.enemies)
    paid = state.energy if rule.get("x_cost") else card.cost
    energy = state.energy - paid
    block, strength = state.block, state.strength
    trace = []
    damage = 0
    hits_done = [0] * len(enemies)
    # Card effects are enqueued before reactions. Targets keep their original indices.
    queue = deque()
    if "strength" in rule or rule.get("double"):
        queue.append(("strength", None))
    if "block" in rule:
        queue.append(("block", None))
    if "target" in rule:
        for i, enemy in enumerate(enemies):
            if enemy.hp and (action.target == i + 1 or rule["target"] == "all"):
                hits = paid if rule.get("x_cost") else rule.get("hits", (1, 1))[level]
                for _ in range(hits):
                    queue.append(("hit", i))
                if "vulnerable" in rule:
                    queue.append(("vulnerable", i))

    while queue:
        effect, i = queue.popleft()
        if effect == "strength":
            bonus = strength if rule.get("double") else rule["strength"][level]
            old = strength
            strength = max(-999, min(999, strength + bonus))
            trace.append(f"力量 {old} → {strength}")
            continue
        if effect == "block":
            amount = max(0, rule["block"][level] + state.dexterity)
            block = min(999, block + (amount * 3 // 4 if state.frail else amount))
            trace.append(f"格挡 {block}")
            continue

        enemy = enemies[i]
        if not enemy.hp:
            continue
        if effect == "hit":
            base = block if rule.get("use_block") else rule["damage"][level]
            raw = max(0, base + strength * rule.get("scaling", (1, 1))[level])
            hit = raw * (3 if state.weak else 4) * (3 if enemy.vulnerable else 2) // 8
            damage += hit
            lost = max(0, hit - enemy.block)
            hp = max(0, enemy.hp - lost)
            enemies[i] = replace(enemy, hp=hp, block=max(0, enemy.block - hit))
            # Hits for one target are consecutive. Count only those resolved
            # before death and keep the UI trace to one line per target.
            hits_done[i] += 1
            count = hits_done[i]
            if count == 1:
                trace.append(f"{hit} 伤害")
            else:
                trace[-1] = f"{hit} × {count} = {hit * count} 伤害"
            if not hp:
                trace.append(f"{enemy.name} 已击杀")
            elif lost and enemy.curl:
                queue.append(("curl", i))
        elif effect == "curl" and enemy.curl:
            enemies[i] = replace(
                enemy, block=min(999, enemy.block + enemy.curl), curl=0
            )
            trace.append(f"蜷身 +{enemy.curl} 格挡")
        elif effect == "vulnerable":
            if enemy.artifact:
                enemies[i] = replace(enemy, artifact=enemy.artifact - 1)
                trace.append(f"{enemy.name} 的人工制品抵消易伤")
                continue
            amount = rule[effect][level]
            enemies[i] = replace(enemy, vulnerable=enemy.vulnerable + amount)
            trace.append(f"易伤 +{amount}")

    if rule.get("exhaust"):
        trace.append("消耗")
    if "shuffle" in rule:
        trace.append(f"将{rule['shuffle']}洗入抽牌堆")
    next_state = replace(
        state,
        energy=energy,
        strength=strength,
        block=block,
        enemies=tuple(enemies),
        hand=tuple(c for c in state.hand if c != card),
    )
    target = ""
    if action.target:
        target = f"{action.target} 号 {enemies[action.target - 1].name}"
    elif rule.get("target") == "all":
        target = "全体敌人"
    return Step(
        next_state, Played(action, card.name, target, paid, damage, tuple(trace))
    )


def finish(state: State) -> Outcome:
    """End turn now. Report incoming HP damage before post-combat healing."""
    surviving = [enemy for enemy in state.enemies if enemy.hp]
    incoming = sum(e.incoming for e in surviving)
    loss = max(0, incoming - state.block)
    return Outcome(
        not surviving,
        loss >= state.hp,
        len(state.enemies) - len(surviving),
        sum(e.hp for e in surviving),
        incoming,
        state.block,
        loss,
        state.energy,
    )


def search(
    state: State,
    *,
    max_nodes=20000,
    budget_ms=300,
    cancelled: Callable[[], bool] = lambda: False,
) -> Result:
    """Keep one best continuation per distinct first play and always compare stopping."""
    start = perf_counter()
    deadline = start + budget_ms / 1000
    baseline = finish(state)
    choices = {None: Candidate((), baseline)}
    seen = set()
    nodes = 0
    complete = True

    def visit(current, path):
        nonlocal nodes, complete
        if nodes >= max_nodes or perf_counter() >= deadline or cancelled():
            complete = False
            return
        nodes += 1
        first = path[0].action if path else None
        key = (first, current)
        if key in seen:
            return
        seen.add(key)
        candidate = Candidate(path, finish(current))
        if first not in choices or candidate.rank > choices[first].rank:
            choices[first] = candidate
        equivalent = set()
        cards = {card.slot: card for card in current.hand}
        for action in legal(current):
            card = cards[action.slot]
            signature = (card.id, card.cost, card.upgrades, action.target)
            if signature in equivalent:
                continue
            equivalent.add(signature)
            step = apply(current, action)
            visit(step.state, path + (step.played,))
            if not complete:
                return

    visit(state, ())
    ordered = sorted(choices.values(), key=lambda c: c.rank, reverse=True)
    return Result(
        tuple(ordered[:3]),
        baseline,
        nodes,
        complete,
        round((perf_counter() - start) * 1000, 2),
    )

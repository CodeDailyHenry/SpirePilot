"""Single-turn deterministic rules and bounded search, shared by live and replay."""

from dataclasses import dataclass
from time import perf_counter
from typing import Callable, Iterator

from .effects import Resolution, choices
from .model import State


@dataclass(frozen=True, slots=True)
class Action:
    slot: int
    target: int | None = None
    choice: int | None = None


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
    self_lethal: bool
    kills: int
    remaining: int
    incoming: int
    block: int
    loss: int
    energy: int
    pending: tuple[str, ...]
    ended: bool
    setup: int
    healed: int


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
            o.healed,
            o.setup if not o.won else 0,
            not o.pending,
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
    conditional: tuple[str, ...] = ()
    truncated: bool = False

    @property
    def best(self):
        return self.candidates[0]


def cost(state, card):
    if card.rule.get("x_cost"):
        return state.energy
    if card.kind == "skill" and "Corruption" in dict(state.buffs):
        return 0
    return card.cost


def legal(state: State) -> Iterator[Action]:
    targets = [i for i, e in enumerate(state.enemies, 1) if e.hp]
    if not targets or state.pending or state.hp <= 0:
        return
    for card in state.hand:
        if card.rule.get("unplayable") or cost(state, card) > state.energy:
            continue
        if card.id == "Clash" and any(c.kind != "attack" for c in state.hand):
            continue
        if card.rule.get("target") == "one":
            for target in targets:
                yield Action(card.slot, target)
        else:
            slots = choices(card, state.hand)
            if len(slots) > 1:
                for slot in slots:
                    yield Action(card.slot, choice=slot)
            else:
                yield Action(card.slot)


def apply(state: State, action: Action) -> Step:
    if action not in legal(state):
        raise ValueError("无效手牌、目标或费用")
    card = next(c for c in state.hand if c.slot == action.slot)
    paid = cost(state, card)
    index = action.target - 1 if action.target else None
    target = ""
    if index is not None:
        target = f"{action.target} 号 {state.enemies[index].name}"
    elif card.rule.get("target") == "all":
        target = "全体敌人"
    slots = choices(card, state.hand)
    choice = action.choice or (slots[0] if slots else None)
    if choice:
        c = next(c for c in state.hand if c.slot == choice)
        target = f"手牌 {choice} {c.name}" if choice <= 10 else f"新生成的{c.name}"
    turn = Resolution(state)
    after = turn.play(card, index, choice, paid)
    return Step(
        after, Played(action, card.name, target, paid, turn.damage, tuple(turn.trace))
    )


def finish(state: State) -> Outcome:
    """Project ending now, including self-costs, recovery and visible end effects."""
    turn = Resolution(state)
    immediate = not turn.living()
    incoming = turn.end_turn()
    surviving = [e for e in turn.enemies if e.hp]
    damage = max(0, incoming - turn.block)
    lethal = damage >= turn.hp
    delta = state.initial_hp - turn.hp + damage
    won = not surviving and not lethal and not turn.pending
    return Outcome(
        won,
        lethal,
        turn.hp <= 0,
        len(state.enemies) - len(surviving),
        sum(e.hp for e in surviving),
        incoming,
        turn.block,
        max(0, delta),
        state.energy,
        tuple(turn.pending),
        won and not immediate,
        state.setup,
        max(0, -delta),
    )


def search(
    state: State,
    *,
    max_nodes=20000,
    budget_ms=300,
    cancelled: Callable[[], bool] = lambda: False,
) -> Result:
    """Search visible branches. Stop before any card, target or outcome is guessed."""
    start = perf_counter()
    deadline = start + budget_ms / 1000
    baseline = finish(state)
    choices = {None: Candidate((), baseline)}
    seen = set()
    nodes = 0
    complete = True
    conditional = dict.fromkeys(baseline.pending)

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
        for message in candidate.outcome.pending:
            source = (
                path[-1].name + " · " if path and message in current.pending else ""
            )
            conditional.setdefault(source + message, None)
        # A fatal end-of-turn HP cost can still be avoided by killing or
        # healing now. Keep searching, but don't propose stopping here.
        if not candidate.outcome.self_lethal and (
            first not in choices or candidate.rank > choices[first].rank
        ):
            choices[first] = candidate
        equivalent = set()
        cards = {card.slot: card for card in current.hand}
        for action in legal(current):
            card = cards[action.slot]
            signature = (
                card.id,
                card.cost,
                card.upgrades,
                card.rampage,
                action.target,
                action.choice,
            )
            if signature in equivalent:
                continue
            equivalent.add(signature)
            step = apply(current, action)
            if step.state.hp <= 0:
                # Paying the last HP is never an escape from lethal incoming damage.
                continue
            visit(step.state, path + (step.played,))
            if not complete:
                return

    visit(state, ())
    ordered = sorted(choices.values(), key=lambda c: c.rank, reverse=True)
    return Result(
        tuple(ordered[:3]),
        baseline,
        nodes,
        complete and not conditional,
        round((perf_counter() - start) * 1000, 2),
        tuple(conditional),
        not complete,
    )

"""Single-turn deterministic rules and bounded search, shared by live and replay."""

from dataclasses import dataclass, replace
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
    max_hp_gain: int = 0
    opaque: bool = False


@dataclass(frozen=True, slots=True)
class Candidate:
    steps: tuple[Played, ...]
    outcome: Outcome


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


def legal(state: State, *, forbid_clash: bool = False) -> Iterator[Action]:
    targets = [i for i, e in enumerate(state.enemies, 1) if e.hp]
    if not targets or state.pending or state.hp <= 0:
        return
    if any(c.id == "Normality" for c in state.hand) and (state.cards_played or 0) >= 3:
        return
    buffs = dict(state.buffs)
    entangled = "Entangled" in buffs
    for card in state.hand:
        if card.rule.get("unplayable") or cost(state, card) > state.energy:
            continue
        if entangled and card.kind == "attack":
            continue
        if card.id == "Clash" and (
            forbid_clash or any(c.kind != "attack" for c in state.hand)
        ):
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


def _apply_floor(state: State, action: Action) -> State:
    card = next(c for c in state.hand if c.slot == action.slot)
    paid = cost(state, card)
    index = action.target - 1 if action.target else None
    slots = choices(card, state.hand)
    choice = action.choice or (slots[0] if slots else None)
    turn = Resolution(state, suppress_info=True)
    return turn.play(card, index, choice, paid)


def _long_term_setup(state: State, turn: Resolution, incoming: int, damage: int) -> int:
    setup = turn.setup
    # Permanent strength and dexterity gained (excluding temporary Flex/DexLoss).
    perm_str = (turn.strength - turn.flex) - state.initial_perm_strength
    setup += perm_str * 35
    dex_loss = turn.buffs.get("DexLoss", 0) - dict(state.initial_buffs).get("DexLoss", 0)
    perm_dex = (turn.dexterity - dex_loss) - state.initial_dexterity
    setup += perm_dex * 30

    # Surviving enemies: permanent disarm, stripped artifact, split HP reduction, carry debuffs.
    for i, e in enumerate(turn.enemies):
        if not e.hp:
            continue
        setup += e.disarmed * 30 + e.stripped * 22
        if e.split and e.max_hp > 0 and e.hp * 2 <= e.max_hp:
            # Lowering a splitting slime's HP shrinks both spawned slimes.
            setup += (e.max_hp // 2 - e.hp) * 6
        init_v, init_w = state.initial_debuffs[i]
        carry_v = max(0, min(e.vulnerable - 1, 3) - max(0, min(init_v - 1, 3)))
        carry_w = max(0, min(e.weak - 1, 3) - max(0, min(init_w - 1, 3)))
        setup += carry_v * 24 + carry_w * 22

    # End-of-turn debuff curses remaining in hand (Doubt / Shame).
    for c in turn.hand:
        if c.rule.get("end_debuff"):
            setup -= 14

    # Self Forming Clay triggers grant +3 block next turn.
    if turn.clay_triggers > state.clay_triggers:
        setup += min(turn.clay_triggers - state.clay_triggers, 2) * 18

    # Newly activated powers this turn.
    init_buffs = dict(state.initial_buffs)
    end_hp = max(0, turn.hp - damage)
    low_hp = end_hp <= 12 or end_hp / turn.maximum < 0.25
    for key, amount in turn.buffs.items():
        delta = amount - init_buffs.get(key, 0)
        if delta <= 0:
            continue
        if key == "Demon Form":
            setup += delta * 85
        elif key == "Corruption":
            setup += 140
        elif key == "Barricade":
            setup += 115
        elif key == "Dark Embrace":
            setup += delta * 115
        elif key == "Feel No Pain":
            setup += delta * 35
        elif key == "Metallicize":
            setup += delta * 32
        elif key == "Combust":
            setup += delta * 14
        elif key == "Berserk":
            setup += delta * 110
        elif key == "Brutality":
            setup += (-20 if low_hp else 95) * delta
        elif key == "Juggernaut":
            setup += delta * 16
        elif key == "Evolve":
            setup += delta * 50
        elif key == "Fire Breathing":
            setup += delta * 10
        elif key == "Rupture":
            setup += delta * 50

    # Retained block into next turn.
    spare_block = max(0, turn.block - incoming)
    if "Barricade" in turn.buffs:
        setup += min(spare_block, 50) * 12
    elif state.has_relic("Calipers"):
        kept = max(0, spare_block - 15)
        setup += min(kept, 50) * 12
    return setup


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
    setup = 0 if won else _long_term_setup(state, turn, incoming, damage)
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
        setup,
        max(0, -delta),
        turn.max_hp_gain,
        turn.opaque,
    )


def _post_combat_heal(state: State) -> int:
    if state.has_relic("Black Blood"):
        return 12
    if state.has_relic("Burning Blood"):
        return 6
    return 0


def tactical_score(state: State, o: Outcome, explore: int = 0) -> int:
    post_heal = _post_combat_heal(state)
    free_buffer = max(0, state.initial_hp + post_heal - state.max_hp)
    free_loss = min(o.loss, free_buffer)
    real_loss = o.loss - free_loss
    end_hp = max(0, min(state.max_hp, state.initial_hp - o.loss + o.healed))
    end_ratio = end_hp / state.max_hp
    if end_ratio < 0.25 or end_hp <= 12:
        real_rate = 65
    elif end_ratio < 0.45:
        real_rate = 42
    else:
        real_rate = 26 if post_heal else 30
    loss_penalty = free_loss * 18 + real_loss * real_rate
    effective_max = max(state.initial_hp, state.max_hp - post_heal)
    real_heal = min(o.healed, max(0, effective_max - state.initial_hp))
    overflow_heal = o.healed - real_heal
    heal_value = real_heal * real_rate + overflow_heal * 16
    dealt = state.initial_enemy_hp - o.remaining
    return (
        dealt * 10
        + o.kills * 80
        + o.max_hp_gain * 120
        + heal_value
        - loss_penalty
        + (0 if o.won else o.setup)
        + explore
    )


def _explore_score(state: State, floor_o: Outcome) -> int:
    if state.opaque or not state.pending:
        return 0
    score = state.info_bonus
    draws = state.info_draws
    if draws > 0:
        per_draw = (8, 22, 34, 42, 46)[min(state.energy, 4)]
        weights = (100, 70, 55, 40, 35)
        for i in range(min(draws, 5)):
            score += per_draw * weights[i] // 100
        # Unspent energy left after playing current hand directly funds drawn cards.
        score += min(draws, floor_o.energy) * 50
    if "在消耗堆选择取回的牌" in state.pending and floor_o.energy >= 1:
        score += 25
    return score


def _rank_key(
    state: State,
    steps: tuple[Played, ...],
    o: Outcome,
    floor_o: Outcome | None = None,
) -> tuple:
    use_floor = floor_o is not None
    eval_o = floor_o if use_floor else o
    explore = _explore_score(state, floor_o) if use_floor else 0
    if o.won:
        return (2, 0, o.max_hp_gain, -o.loss, o.healed, o.energy, -len(steps))
    if not eval_o.lethal:
        score = tactical_score(state, eval_o, explore)
        if use_floor and eval_o.won:
            score += 100
        return (
            1,
            score,
            -eval_o.loss,
            eval_o.kills,
            -eval_o.remaining,
            not o.opaque,
            not o.pending,
            -o.remaining,
            eval_o.energy,
            -len(steps),
        )
    lifeline = (
        use_floor
        and not o.self_lethal
        and (state.info_draws > 0 or state.info_bonus > 0)
    )
    score = tactical_score(state, eval_o, explore)
    return (
        0,
        lifeline,
        score,
        -eval_o.loss,
        eval_o.kills,
        -eval_o.remaining,
        not o.opaque,
        not o.pending,
        -o.remaining,
        eval_o.energy,
        -len(steps),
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
    base_candidate = Candidate((), baseline)
    choices: dict[Action | None, tuple[tuple, Candidate]] = {
        None: (_rank_key(state, (), baseline), base_candidate)
    }
    seen = set()
    floor_cache: dict[tuple, Outcome] = {}
    nodes = 0
    complete = True
    conditional = dict.fromkeys(baseline.pending)

    def floor_eval(pending_state: State) -> Outcome:
        forbid_clash = (
            pending_state.info_draws > 0
            or "打出并消耗未知顶牌" in pending_state.pending
            or "在消耗堆选择取回的牌" in pending_state.pending
        )
        base_state = replace(
            pending_state,
            pending=(),
            opaque=False,
            info_draws=0,
            info_bonus=0,
        )
        cache_key = (base_state, forbid_clash)
        cached = floor_cache.get(cache_key)
        if cached is not None:
            return cached
        best_o = finish(base_state)
        best_key = (
            not best_o.lethal,
            best_o.won,
            tactical_score(base_state, best_o),
            -best_o.loss,
            best_o.kills,
            -best_o.remaining,
            best_o.energy,
        )
        sub_seen = set()
        sub_nodes = 0

        def walk(cur: State):
            nonlocal best_o, best_key, sub_nodes
            if sub_nodes >= 64 or perf_counter() >= deadline or cancelled():
                return
            sub_nodes += 1
            if cur in sub_seen:
                return
            sub_seen.add(cur)
            out = finish(cur)
            if not out.self_lethal and not out.opaque:
                key = (
                    not out.lethal,
                    out.won,
                    tactical_score(cur, out),
                    -out.loss,
                    out.kills,
                    -out.remaining,
                    out.energy,
                )
                if key > best_key:
                    best_key = key
                    best_o = out
            equivalent = set()
            cards = {c.slot: c for c in cur.hand}
            for action in legal(cur, forbid_clash=forbid_clash):
                c = cards[action.slot]
                sig = (
                    c.id,
                    c.cost,
                    c.upgrades,
                    c.rampage,
                    action.target,
                    action.choice,
                )
                if sig in equivalent:
                    continue
                equivalent.add(sig)
                nxt = _apply_floor(cur, action)
                if nxt.hp <= 0 or nxt.opaque or nxt.pending:
                    continue
                walk(nxt)
                if sub_nodes >= 64:
                    return

        walk(base_state)
        floor_cache[cache_key] = best_o
        return best_o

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
        out = finish(current)
        candidate = Candidate(path, out)
        for message in out.pending:
            source = (
                path[-1].name + " · " if path and message in current.pending else ""
            )
            conditional.setdefault(source + message, None)
        # A fatal end-of-turn HP cost can still be avoided by killing or
        # healing now. Keep searching, but don't propose stopping here.
        if not out.self_lethal:
            floor_o = (
                floor_eval(current)
                if (
                    current.pending
                    and not current.opaque
                    and (current.info_draws > 0 or current.info_bonus > 0)
                )
                else None
            )
            rank = _rank_key(current, path, out, floor_o)
            if first not in choices or rank > choices[first][0]:
                choices[first] = (rank, candidate)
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
    ordered = [
        c for _, c in sorted(choices.values(), key=lambda item: item[0], reverse=True)
    ]
    return Result(
        tuple(ordered[:3]),
        baseline,
        nodes,
        complete and not conditional,
        round((perf_counter() - start) * 1000, 2),
        tuple(conditional),
        not complete,
    )

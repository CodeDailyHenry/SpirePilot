"""Headless, pure decision entry point shared by CLI, desktop UI, and live TCP server.

Zero dependencies on Qt, sockets, or SQLite.
"""

from dataclasses import dataclass, field
from typing import Callable

from .builds import Strategy
from .combat import Action, Candidate, Result, search as default_combat_search
from .model import Unsupported, parse_state
from .planning import Advice, decide
from .presentation import line, outcome, play_text, reason as combat_reason


@dataclass(frozen=True, slots=True)
class LegalAction:
    action_id: str
    kind: str
    slot: int | None = None
    target: int | None = None
    choice: int | None = None
    option_index: int | None = None
    column: int | None = None
    label: str = ""
    source_ref: str = ""
    target_ref: str = ""


@dataclass(frozen=True, slots=True)
class RankedAction:
    action_id: str
    kind: str
    rank: int
    executable: bool
    coverage: str
    reason: str
    preview: dict = field(default_factory=dict)
    pending: tuple[str, ...] = ()
    tied: bool = False
    option_index: int | None = None
    step_text: str = ""

    def to_wire(self) -> dict:
        item = {
            "action_id": self.action_id,
            "kind": self.kind,
            "rank": self.rank,
            "executable": self.executable,
            "coverage": self.coverage,
            "reason": self.reason,
            "preview": self.preview,
            "tied": self.tied,
        }
        if self.pending:
            item["pending"] = list(self.pending)
        if self.option_index is not None:
            item["option_index"] = self.option_index
        if self.step_text:
            item["step_text"] = self.step_text
        return item


@dataclass(frozen=True, slots=True)
class Decision:
    scene: str
    decision_id: str
    strategy_rev: int
    engine: str
    status: str  # "ok", "no_advice", "unsupported"
    coverage: str  # "known", "partial", "pending", "none"
    ranked: tuple[RankedAction, ...]
    reason: str
    note: str = ""
    raw_combat: Result | None = None
    raw_advice: Advice | None = None
    error: str = ""

    @property
    def best(self) -> RankedAction | None:
        return self.ranked[0] if self.ranked else None

    def to_wire(self) -> dict:
        payload = {
            "scene": self.scene,
            "decision_id": self.decision_id,
            "strategy_rev": self.strategy_rev,
            "engine": self.engine,
            "status": self.status,
            "coverage": self.coverage,
            "reason": self.reason,
            "ranked": [item.to_wire() for item in self.ranked],
        }
        if self.note:
            payload["note"] = self.note
        if self.error:
            payload["error"] = self.error
        if self.raw_combat is not None:
            payload["complete"] = self.raw_combat.complete
            payload["truncated"] = self.raw_combat.truncated
            payload["nodes"] = self.raw_combat.nodes
            payload["elapsed_ms"] = self.raw_combat.elapsed_ms
            if self.raw_combat.conditional:
                payload["conditional"] = list(self.raw_combat.conditional)
            if self.raw_combat.ignored_potions:
                payload["ignored_potions"] = list(self.raw_combat.ignored_potions)
        elif self.raw_advice is not None:
            payload["partial"] = self.raw_advice.partial
            payload["tied"] = list(self.raw_advice.tied)
            payload["pick"] = self.raw_advice.pick
            payload["build"] = self.raw_advice.build
            payload["strategy"] = {
                "mode": self.raw_advice.strategy.mode,
                "focus": self.raw_advice.strategy.focus,
            }
        return payload


def _parse_legal(raw_actions) -> tuple[LegalAction, ...]:
    if not raw_actions:
        return ()
    parsed = []
    for item in raw_actions:
        if isinstance(item, LegalAction):
            parsed.append(item)
        elif isinstance(item, dict) and isinstance(item.get("action_id"), str):
            parsed.append(
                LegalAction(
                    action_id=item["action_id"],
                    kind=str(item.get("kind", "")),
                    slot=item.get("slot"),
                    target=item.get("target"),
                    choice=item.get("choice"),
                    option_index=item.get("option_index"),
                    column=item.get("column"),
                    label=str(item.get("label", "")),
                    source_ref=str(item.get("source_ref", "")),
                    target_ref=str(item.get("target_ref", "")),
                )
            )
    return tuple(parsed)


def _match_combat_action(
    action: Action | None, legal_actions: tuple[LegalAction, ...]
) -> tuple[str, str, bool]:
    """Return (action_id, kind, matched_catalog)."""
    if action is None:
        for item in legal_actions:
            if item.kind == "END_TURN":
                return item.action_id, "END_TURN", True
        return "end-turn", "END_TURN", not legal_actions
    kind = "USE_POTION" if action.potion else "PLAY_CARD"
    # Match exact slot + target + choice first, then slot + target (hand choice happens after play).
    for item in legal_actions:
        if (
            item.kind == kind
            and item.slot == action.slot
            and item.target == action.target
            and (item.choice is None or item.choice == action.choice)
        ):
            return item.action_id, kind, True
    if legal_actions:
        # Fallback synthetic id marked unmatched when catalog did not advertise it.
        suffix = f"-t{action.target}" if action.target else ""
        choice = f"-c{action.choice}" if action.choice else ""
        prefix = "potion" if action.potion else "card"
        return f"{prefix}-{action.slot}{suffix}{choice}", kind, False
    suffix = f"-t{action.target}" if action.target else ""
    choice = f"-c{action.choice}" if action.choice else ""
    prefix = "potion" if action.potion else "card"
    return f"{prefix}-{action.slot}{suffix}{choice}", kind, True


def _combat_preview(candidate: Candidate, result: Result) -> dict:
    o = candidate.outcome
    first = candidate.steps[0] if candidate.steps else None
    return {
        "damage": sum(s.damage for s in candidate.steps),
        "first_damage": first.damage if first else 0,
        "enemy_hp_after_plan": o.remaining,
        "loss": o.loss,
        "healed": o.healed,
        "block": o.block,
        "incoming": o.incoming,
        "won": o.won,
        "ended": o.ended,
        "lethal": o.lethal,
        "potion_cost": o.potion_cost,
        "max_hp_gain": o.max_hp_gain,
        "complete": result.complete,
        "truncated": result.truncated,
        "outcome_label": outcome(candidate),
        "plan_line": line(candidate),
        "plan_steps": [play_text(s) for s in candidate.steps],
        "choice_slot": first.action.choice if first and first.action.choice else None,
        "alternative_no_potion": (
            result.best.outcome.potion_cost > 0 and o.potion_cost == 0
        ),
    }


def _combat_decision(
    raw,
    decision_id: str,
    strategy_rev: int,
    legal_actions: tuple[LegalAction, ...],
    cancelled: Callable[[], bool],
    combat_search: Callable,
) -> Decision:
    try:
        state = parse_state(raw)
    except Unsupported as err:
        return Decision(
            scene="combat",
            decision_id=decision_id,
            strategy_rev=strategy_rev,
            engine="rules",
            status="unsupported",
            coverage="none",
            ranked=(),
            reason=str(err),
            error=str(err),
        )
    result = combat_search(state, cancelled=cancelled)
    top_reason = combat_reason(result)
    ranked = []
    for idx, cand in enumerate(result.candidates, 1):
        first = cand.steps[0] if cand.steps else None
        action_id, kind, matched = _match_combat_action(
            first.action if first else None, legal_actions
        )
        o = cand.outcome
        if o.opaque:
            cov = "pending"
            executable = False
        elif o.pending:
            cov = "pending"
            # Known deterministic first step before draw/info wait is executable;
            # empty END_TURN while opaque/conditional options remain is not auto-executable.
            executable = matched and first is not None
        elif first is None and result.conditional and o.lethal and not o.won:
            cov = "partial"
            executable = False
        else:
            cov = "known"
            executable = matched
        step_reason = (
            top_reason
            if idx == 1
            else f"{line(cand)} · {outcome(cand)}"
        )
        ranked.append(
            RankedAction(
                action_id=action_id,
                kind=kind,
                rank=idx,
                executable=executable,
                coverage=cov,
                reason=step_reason,
                preview=_combat_preview(cand, result),
                pending=o.pending,
                step_text=play_text(first) if first else "结束回合",
            )
        )
    overall_cov = (
        "pending"
        if (result.conditional or (result.best.outcome.pending))
        else ("partial" if result.truncated else "known")
    )
    return Decision(
        scene="combat",
        decision_id=decision_id,
        strategy_rev=strategy_rev,
        engine="rules",
        status="ok",
        coverage=overall_cov,
        ranked=tuple(ranked),
        reason=top_reason,
        raw_combat=result,
    )


def _match_choice_action(
    scene: str,
    index: int,
    column: int | None,
    legal_actions: tuple[LegalAction, ...],
) -> tuple[str, str, bool]:
    kind = "CHOOSE_ROUTE" if scene == "map" else "CHOOSE_OPTION"
    for item in legal_actions:
        if item.kind != kind:
            continue
        if scene == "map" and column is not None and item.column == column:
            return item.action_id, kind, True
        if item.option_index == index:
            return item.action_id, kind, True
    if legal_actions:
        aid = f"route-col-{column}" if scene == "map" and column is not None else f"opt-{index}"
        return aid, kind, False
    aid = f"route-col-{column}" if scene == "map" and column is not None else f"opt-{index}"
    return aid, kind, True


def _planning_decision(
    raw,
    strategy: Strategy,
    decision_id: str,
    strategy_rev: int,
    legal_actions: tuple[LegalAction, ...],
) -> Decision:
    scene = raw.get("scene", "unknown") if isinstance(raw, dict) else "unknown"
    try:
        advice = decide(raw, strategy)
    except Unsupported as err:
        return Decision(
            scene=str(scene),
            decision_id=decision_id,
            strategy_rev=strategy_rev,
            engine="rules",
            status="unsupported",
            coverage="none",
            ranked=(),
            reason=str(err),
            error=str(err),
        )
    if advice.pick is None:
        return Decision(
            scene=advice.scene,
            decision_id=decision_id,
            strategy_rev=strategy_rev,
            engine="rules",
            status="no_advice",
            coverage="partial" if advice.partial else "none",
            ranked=(),
            reason=advice.note,
            note=advice.note,
            raw_advice=advice,
        )
    # Build ordered indices starting from pick + tied leaders, preserving visible options in raw_advice.
    ordered_indices = [advice.pick] + [i for i in advice.tied if i != advice.pick]
    for i, opt in enumerate(advice.options):
        if opt.enabled and i not in ordered_indices:
            ordered_indices.append(i)
    ranked = []
    for rank, idx in enumerate(ordered_indices, 1):
        opt = advice.options[idx]
        col = opt.columns[0] if opt.columns else None
        action_id, kind, matched = _match_choice_action(
            advice.scene, idx, col, legal_actions
        )
        # Never auto-execute when unknown options exist (partial=True).
        executable = matched and opt.enabled and not advice.partial
        preview = {
            "label": opt.label,
            "option_index": idx,
            "enabled": opt.enabled,
            "recommendation": advice.recommendation if idx == advice.pick else "",
        }
        if opt.path:
            preview["path"] = list(opt.path)
            preview["columns"] = list(opt.columns)
        ranked.append(
            RankedAction(
                action_id=action_id,
                kind=kind,
                rank=rank,
                executable=executable,
                coverage="partial" if advice.partial else "known",
                reason=opt.reason,
                preview=preview,
                tied=idx in advice.tied,
                option_index=idx,
                step_text=opt.label,
            )
        )
    return Decision(
        scene=advice.scene,
        decision_id=decision_id,
        strategy_rev=strategy_rev,
        engine="rules",
        status="ok",
        coverage="partial" if advice.partial else "known",
        ranked=tuple(ranked),
        reason=advice.best.reason if advice.best else advice.note,
        note=advice.note,
        raw_advice=advice,
    )


def evaluate(
    raw,
    strategy: Strategy = Strategy(),
    *,
    decision_id: str = "",
    strategy_rev: int = 0,
    legal_actions=None,
    cancelled: Callable[[], bool] = lambda: False,
    combat_search: Callable = default_combat_search,
) -> Decision:
    """Evaluate any combat or non-combat snapshot through one unified entry point."""
    catalog = _parse_legal(legal_actions)
    if not isinstance(raw, dict):
        return Decision(
            scene="unknown",
            decision_id=decision_id,
            strategy_rev=strategy_rev,
            engine="rules",
            status="unsupported",
            coverage="none",
            ranked=(),
            reason="局面格式异常",
            error="局面格式异常",
        )
    scene = raw.get("scene", "combat")
    if scene != "combat":
        return _planning_decision(raw, strategy, decision_id, strategy_rev, catalog)
    return _combat_decision(
        raw, decision_id, strategy_rev, catalog, cancelled, combat_search
    )

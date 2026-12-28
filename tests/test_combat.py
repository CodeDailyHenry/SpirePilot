import pytest

from spirepilot.combat import Action, apply, finish, legal, search
from spirepilot.model import Unsupported, parse_state


@pytest.mark.parametrize(
    "order,damage,loss",
    [
        ([1, 2, 3], 84, 0),
        ([2, 1, 3], 74, 28),
        ([1, 3, 4], 49, 23),
    ],
)
def test_strength_examples(sample, order, damage, loss):
    state = parse_state(sample)
    for slot in order:
        step = apply(state, Action(slot, 1 if slot == 3 else None))
        state = step.state
        if slot == 3:
            assert step.damage == damage
    assert finish(state).loss == loss
    assert state.enemies[0].hp == max(0, 80 - damage)


def test_search_kill_and_distinct_alternatives(sample):
    state = parse_state(sample)
    result = search(state)
    assert result.complete
    assert result.best.outcome.won
    assert [s.action.slot for s in result.best.steps] == [1, 2, 3]
    assert len({c.steps[0].action for c in result.candidates if c.steps}) >= 2
    assert finish(state).loss == 28
    assert state.energy == 3


def test_kill_priority_and_block(targets):
    best = search(parse_state(targets)).best
    assert best.outcome.loss == 0
    assert {s.action for s in best.steps} == {Action(1, 2), Action(2)}
    assert best.outcome.kills == 1


def test_bash_applies_after_damage_and_respects_block(sample):
    sample["player"]["powers"] = {}
    sample["enemies"][0]["block"] = 3
    sample["hand"] = [
        {"id": "Bash", "cost": 2, "upgrades": 0},
        {"id": "Strike_R", "cost": 1, "upgrades": 0},
    ]
    state = parse_state(sample)
    step = apply(state, Action(1, 1))
    assert step.damage == 8
    assert step.state.enemies[0].hp == 75
    assert apply(step.state, Action(2, 1)).damage == 9


def test_curl_up_after_whole_attack(targets):
    targets["hand"][0]["id"] = "Twin Strike"
    state = apply(parse_state(targets), Action(1, 1)).state
    enemy = state.enemies[0]
    assert (enemy.hp, enemy.block, enemy.curl) == (2, 4, 0)


def test_target_and_cost_validation(targets):
    state = parse_state(targets)
    for action in [Action(3), Action(1, 0), Action(2, 1), Action(99)]:
        with pytest.raises(ValueError):
            apply(state, action)
    after = apply(state, Action(1, 2)).state
    assert list(legal(after)) == [Action(2)]
    with pytest.raises(ValueError):
        apply(after, Action(3, 1))


def test_stop_when_unplayable_and_mark_limited(sample):
    sample["player"]["energy"] = 0
    sample["hand"] = sample["hand"][1:]
    assert not search(parse_state(sample)).best.steps
    sample["player"]["energy"] = 3
    assert not search(parse_state(sample), max_nodes=1).complete


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.update(act=5),
        lambda s: s.update(character="UNKNOWN_MOD_CHAR"),
        lambda s: s["hand"][0].update(id="UnknownModCard"),
        lambda s: s["relics"][0].update(id="Runic Dome"),
        lambda s: s["enemies"][0].update(powers={"UnknownEnemyPower": 3}),
        lambda s: s["enemies"][0].update(intent="UNKNOWN"),
        lambda s: s["enemies"][0].update(id="UnknownModBoss"),
        lambda s: s["player"].update(powers={"No Block": 1}),
        lambda s: s["player"].pop("energy"),
        lambda s: s["player"].update(energy=True),
        lambda s: s["enemies"][0].update(hits=0),
    ],
)
def test_unsupported_pauses_advice(sample, change):
    change(sample)
    with pytest.raises(Unsupported):
        parse_state(sample)

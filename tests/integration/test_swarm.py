import asyncio
from pathlib import Path

import pytest

pytest.importorskip("agent_swarm")


def test_adapter(tmp_path):
    from agent_swarm.config import Config, Submit
    from agent_swarm.problem import checked_baseline, improves, resolve
    from agent_swarm.publish import publish
    from agent_swarm.store import Store
    from agent_swarm.tools import Turn

    config = Config.load(Path(__file__).parents[2] / "configs" / "pilot.yaml")
    problem = resolve(config.problem)
    _, score = checked_baseline(problem)
    assert not improves(problem, score, score)
    assert not improves(problem, score | dict(worst_spill=0, feasible=False), score)
    assert improves(problem, score | dict(worst_spill=1), score)
    path = tmp_path / "state.sqlite"
    store = Store(path, config, problem, False)
    publish(store)
    actor = store.claim()
    turn = Turn(store, actor, False)
    result = asyncio.run(
        turn.call(
            "tool_call",
            dict(
                name="problem_steer",
                arguments=dict(rings=[[70, -45], [70, 45]], gradients=[0.09] * 3),
            ),
        )
    )
    assert result["result"]["score"]["feasible"]
    candidate = result["result"]["candidate"]
    candidate["currents"][0] = [0, 0]
    asyncio.run(
        store.submit(
            actor["id"],
            actor["lease"],
            Submit(
                kind="submit", hypothesis="Reject a failed case", candidate=candidate
            ),
        )
    )
    publish(store)
    assert store.snapshot()["score"] == score
    assert Store(path, config, problem, False).snapshot()["score"] == score


def test_contract_and_batch():
    from agent_swarm.problem import registered_tools, resolve

    from magnetic_arena.benchmark import evaluate, reference
    from magnetic_arena.rules import contract

    tools = registered_tools(resolve("magnetic-arena"))
    rules = tools["rules"]
    assert rules.run(rules.arguments()) == dict(rules=contract(), reference=reference())
    batch = tools["scan"]
    result = batch.run(batch.arguments(candidates=[{}, reference()]))
    assert "error" in result[0]
    assert result[1] == evaluate(reference(), "dev")
    with pytest.raises(ValueError):
        batch.arguments(candidates=[{}] * 33)


def test_league_research_assignments(tmp_path):
    from agent_swarm.config import Config
    from agent_swarm.problem import resolve
    from agent_swarm.providers import prompt
    from agent_swarm.store import Store
    from agent_swarm.tools import Turn

    configs = Path(__file__).parents[2] / "configs"
    assert Config.load(configs / "pilot.yaml").research is None
    cfg = Config.load(configs / "league.yaml")
    problem = resolve(cfg.problem)
    store = Store(tmp_path / "league.sqlite", cfg, problem, False)
    assigned = []
    while actor := store.claim():
        if "report_literature" in Turn(store, actor, False).tools:
            text = prompt(cfg, actor, problem.describe(), store.context(actor["id"]))
            assert actor["literature"] in text
            assigned.append(actor["literature"])
    assert assigned == cfg.research.directions
    assert len(assigned) == 6

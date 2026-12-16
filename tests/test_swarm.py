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

    config = Config.load(Path(__file__).parents[1] / "swarm.yaml")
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

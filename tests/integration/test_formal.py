import asyncio
from pathlib import Path

import pytest

pytest.importorskip("agent_swarm")


def test_gated_mode_and_failed_submission(tmp_path, monkeypatch):
    from agent_swarm.config import Config, Submit
    from agent_swarm.problem import registered_tools, resolve
    from agent_swarm.store import Store

    from magnetic_arena import lean

    cfg = Config.load(Path(__file__).parents[2] / "configs" / "formal.yaml")
    problem = resolve(cfg.problem)
    assert problem.version != resolve("magnetic-arena").version
    assert {"lean_goal", "lean_check"} <= registered_tools(problem).keys()
    assert all(any(m.role == "Formalizer" for m in t.members) for t in cfg.teams)
    db = Store(tmp_path / "state.sqlite", cfg, problem, False)
    agent = db.claim()
    with pytest.raises(ValueError):
        problem.validate(resolve("magnetic-arena").baseline().candidate)
    candidate = problem.baseline().candidate | dict(proof="by sorry", lower_ppm=1)

    async def rejected(entry):
        assert entry == candidate
        raise ValueError("unverified")

    monkeypatch.setattr(lean, "verify", rejected)
    with pytest.raises(ValueError, match="unverified"):
        asyncio.run(
            db.submit(
                agent["id"],
                agent["lease"],
                Submit(kind="submit", hypothesis="Invalid proof", candidate=candidate),
            )
        )
    assert not db.snapshot()["trials"]
    assert db.snapshot()["score"] == problem.baseline().score


def test_monotonic_bounds():
    from agent_swarm.problem import resolve

    p = resolve("magnetic-arena-lean")
    base = p.baseline().score
    lower = base | dict(verified=True, lower_ppm=1)
    both = lower | dict(upper_ppm=2)
    assert p.compare(lower, base) and p.compare(both, lower)
    assert p.compare(both | dict(lower_ppm=2), both)
    assert not p.compare(lower, both)
    assert not p.compare(both | dict(verified=False, upper_ppm=1), both)
    assert not p.compare(both | dict(lower_ppm=0, upper_ppm=1), both)
    assert not p.compare(both, both)

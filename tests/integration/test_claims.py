import asyncio
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

pytest.importorskip("agent_swarm")

from magnetic_arena import lean
from magnetic_arena.claims import (
    Proposition,
    Publications,
    Registry,
    Submission,
    Ticket,
)

GOOD = Submission(lemma="∀ d u, Meets d u → 0 ≤ u", proof="by intro d u h; exact h.1")


@given(
    st.sampled_from(
        ["\n", "/-", "--", ":=", "\r", "#", ";", "by sorry", "\u202e", "\u0000"]
    ),
    st.integers(0, 12),
)
def test_no_command_in_lemma(marker, index):
    text = "0 ≤ (1 : ℝ)"
    with pytest.raises(ValueError):
        Proposition(lemma=text[:index] + " " + marker + " " + text[index:]).goal()


@pytest.mark.parametrize(
    "data",
    [
        dict(lemma="True", lower_ppm=0),
        dict(lemma="True", upper_ppm=1),
        dict(lemma=") ("),
        dict(lemma="(False"),
        dict(lemma=""),
        dict(lower_ppm=-3),
        dict(lower_ppm=1, verified=True),
        dict(lower_ppm=2, certificate={}),
        dict(lower_ppm=True),
        dict(upper_ppm=4),
        dict(),
    ],
)
def test_bad_propositions(data):
    with pytest.raises(ValueError):
        Proposition(**data).goal()


def test_concurrent_dedup_and_restart(tmp_path):
    store = Registry(tmp_path / "claims.sqlite")
    with ThreadPoolExecutor(5) as pool:
        tickets = list(pool.map(store.submit, [GOOD] * 10))
    assert tickets == [dict(id=1, state="queued")] * 10
    assert Registry(store.path).publications(Publications()) == []
    assert store.submit(Submission(lemma=GOOD.lemma, proof="by sorry"))["id"] == 2
    assert store.submit(Submission(lemma="False", proof=GOOD.proof))["id"] == 3


def test_publication_requires_exact_verified_goal(tmp_path, monkeypatch):
    store = Registry(tmp_path / "claims.sqlite")

    async def compiler(*args):
        return dict(elaborated=True, verified=False)

    async def check(statement, proof):
        if statement != GOOD.goal() or proof != GOOD.proof:
            raise ValueError("unapproved axiom")

    monkeypatch.setattr(lean, "preview_source", compiler)
    monkeypatch.setattr(lean, "certify", check)
    forged = Submission(lemma="False", proof="by sorry")
    assert not asyncio.run(store.preview(forged))["verified"]
    store.submit(forged)
    store.submit(GOOD)
    assert asyncio.run(store.process())
    assert store.status(Ticket(id=1))["state"] == "rejected"
    assert not store.publications(Publications())
    assert asyncio.run(store.process())
    (pub,) = Registry(store.path).publications(Publications())
    assert pub["statement"] == dict(lemma=GOOD.lemma)
    assert pub["verified"] and pub["id"] == 2
    assert store.status(Ticket(id=2, proof_offset=0))["proof"] == GOOD.proof
    assert store.publications(Publications(before=2)) == []
    assert not asyncio.run(store.process())
    with sqlite3.connect(store.path) as db:
        db.execute("update claims set entry=? where id=2", (forged.model_dump_json(),))
    with pytest.raises(ValueError):
        store.publications(Publications())


@pytest.mark.parametrize(
    "receipt", [{}, {"verified": False}, {"verified": True, "theorem_sha256": "wrong"}]
)
def test_fail_closed_bound(tmp_path, monkeypatch, receipt):
    async def fail(entry):
        return receipt

    monkeypatch.setattr(lean, "verify", fail)
    store = Registry(tmp_path / "claims.sqlite")
    store.submit(Submission(lower_ppm=1, proof="by sorry"))
    asyncio.run(store.process())
    assert not store.publications(Publications())
    assert store.status(Ticket(id=1))["state"] == "rejected"


def test_reopen_numerical_run_and_call_tools(tmp_path, monkeypatch):
    from agent_swarm.config import Config
    from agent_swarm.problem import resolve
    from agent_swarm.store import Store
    from agent_swarm.tools import Turn

    monkeypatch.delenv("MAGNETIC_CLAIMS", raising=False)
    cfg = Config.load(Path(__file__).parents[2] / "configs" / "pilot.yaml")
    path = tmp_path / "state.sqlite"
    initial = Store(path, cfg, resolve(cfg.problem), False)
    before = initial.snapshot()
    assert "lean_goal" not in initial.extensions
    monkeypatch.setenv("MAGNETIC_CLAIMS", str(tmp_path / "claims.sqlite"))
    problem = resolve(cfg.problem)
    updated = Store(path, cfg, problem, False)
    assert "problem_lean_submit" in problem.describe()
    agent = updated.claim()
    turn = Turn(updated, agent, False)

    def call(name, **arguments):
        return asyncio.run(
            turn.call(
                "tool_call", dict(name="problem_lean_" + name, arguments=arguments)
            )
        )["result"]

    assert call("goal", lemma=GOOD.lemma)["theorem"] == GOOD.goal()
    entry = call("submit", lemma=GOOD.lemma, proof=GOOD.proof)
    assert call("status", id=entry["id"])["state"] == "queued"
    assert call("publications") == []
    assert updated.snapshot()["score"] == before["score"]
    assert updated.snapshot()["trials"] == before["trials"]
    with pytest.raises(ValueError):
        problem.validate(GOOD.model_dump())


@pytest.mark.skipif(
    os.getenv("MAGNETIC_LEAN_TEST") != "1", reason="Requires the pinned Docker image"
)
def test_real_lemma_and_rejected_bound(tmp_path):
    store = Registry(tmp_path / "claims.sqlite")
    valid = Submission(
        lemma="∀ (d : Design) (t : Fin 3) (r z : ℝ), 0 ≤ weight d t r z ∧ weight d t r z ≤ 1",
        proof="by\n  intro d t r z\n  unfold weight\n  exact ⟨le_max_left _ _, max_le zero_le_one (min_le_left _ _)⟩",
    )
    store.submit(valid)
    store.submit(Submission(lower_ppm=1, proof="by sorry"))
    asyncio.run(store.process())
    asyncio.run(store.process())
    assert store.status(Ticket(id=2))["state"] == "rejected"
    (pub,) = store.publications(Publications())
    assert pub["statement"] == dict(lemma=valid.lemma)


@given(st.integers(0, 100000000))
def test_lemma_never_counts_as_a_global_bound(value):
    claim = Proposition(lemma=f"False → Lower ({value} / 1000000)")
    assert claim.category() == "lemma"
    assert claim.lemma in claim.goal()
    assert Proposition(lower_ppm=value).category() == "lower"


def test_only_equal_certified_bounds_can_establish_optimality():
    from magnetic_arena.benchmark import reference

    data = dict(design=reference(), upper_ppm=4317000)
    assert Proposition(**data).category() == "upper"
    assert Proposition(**data, lower_ppm=1).category() == "interval"
    assert Proposition(**data, lower_ppm=4317000).category() == "optimum"


def test_certificate_is_resolved_by_the_problem(tmp_path, monkeypatch):
    from agent_swarm.config import Config
    from agent_swarm.store import Store
    from agent_swarm.tools import Turn

    from magnetic_arena.swarm import MagneticArena

    monkeypatch.setenv("MAGNETIC_CLAIMS", str(tmp_path / "claims.sqlite"))
    problem = MagneticArena()
    store = Store(
        tmp_path / "state.sqlite",
        Config.load(Path("configs/league.yaml")),
        problem,
        False,
    )
    worker = Turn(store, store.claim(), False)
    ticket = problem.claims.submit(GOOD)
    note = dict(
        title="Known bounds",
        kind="mathematics",
        summary="Check the exact statement",
        markdown="Derivation",
        certificate=ticket["id"],
    )
    with pytest.raises(ValueError, match="Unverified"):
        asyncio.run(worker.call("notes_write", note))

    async def accept(statement, proof):
        assert statement == GOOD.goal() and proof == GOOD.proof

    monkeypatch.setattr(lean, "certify", accept)
    asyncio.run(problem.claims.process())
    asyncio.run(worker.call("notes_write", note))
    result = store.snapshot()["research"]["notes"][0]["evidence"]
    assert result["statement"] == dict(lemma=GOOD.lemma)
    assert result["category"] == "lemma"
    assert result["id"] == ticket["id"]
    assert "proof" not in result

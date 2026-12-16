import asyncio
import json
import os
import sys
from copy import deepcopy
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from magnetic_arena import lean
from magnetic_arena.benchmark import reference
from magnetic_arena.rules import RULES

ZERO = dict(
    lower_ppm=0,
    upper_ppm=None,
    design=None,
    proof="by\n  intro d u h\n  simpa using h.1",
)


@given(st.floats(-1800, 1800, allow_nan=False, allow_infinity=False))
def test_exact_input(value):
    ratio = Fraction(value)
    assert lean.literal(value) == f"(({ratio.numerator} : ℝ) / {ratio.denominator})"


def test_binding_and_manual_export(tmp_path, monkeypatch, capsys):
    candidate = reference()
    goal = lean.goal(0, candidate, 4317000)
    for section in ("rings", "currents"):
        for i, row in enumerate(candidate[section]):
            for j in range(len(row)):
                other = deepcopy(candidate)
                other[section][i][j] += 0.125
                assert lean.goal(0, other, 4317000) != goal
    assert lean.goal(1, candidate, 4317000) != goal
    assert lean.goal(0, candidate, 4317001) != goal
    path = tmp_path / "solution.json"
    path.write_text(
        json.dumps(
            dict(version=RULES.version, candidate=candidate, score={"worst_spill": 0})
        )
    )
    monkeypatch.setattr(
        sys, "argv", ["magnetic-lean", str(path), "--upper-ppm", "4317000"]
    )
    lean.main()
    assert capsys.readouterr().out.startswith(goal)
    path.write_text("null")
    monkeypatch.setattr(sys, "argv", ["magnetic-lean", str(path)])
    with pytest.raises(SystemExit) as exc:
        lean.main()
    assert exc.value.code != 0


@pytest.mark.parametrize(
    "patch",
    [
        dict(lower_ppm=True),
        dict(lower_ppm=-1),
        dict(upper_ppm=1),
        dict(design=reference()),
        dict(verified=True),
        dict(proof=" "),
        dict(design=reference(), upper_ppm=1, lower_ppm=2),
    ],
)
def test_bad_entry(patch):
    with pytest.raises(ValueError):
        lean.statement(ZERO | patch)


def test_overstated_upper_fails_before_lean(monkeypatch):
    async def unexpected(*args, **kwargs):
        pytest.fail("unnecessary verifier call")

    monkeypatch.setattr(lean, "run_box", unexpected)
    with pytest.raises(ValueError, match="League replay"):
        asyncio.run(lean.verify(ZERO | dict(design=reference(), upper_ppm=1000000)))


@pytest.mark.parametrize("failed", ["kernel", "axioms", "statement", "overall", None])
def test_checker_is_separate_and_fails_closed(monkeypatch, failed):
    seen = []

    def verdict(key):
        return dict(judgement="failure" if failed == key else "success")

    async def fake(command, source, directory=None, export=None):
        if export:
            assert directory is None
            seen.append(source)
            export.write(b"export")
            return ""
        assert not source and (directory / "Challenge").read_bytes() == b"export"
        assert json.loads((directory / "comparator.json").read_text())[
            "permitted_axioms"
        ] == ["propext", "Classical.choice", "Quot.sound"]
        return json.dumps(
            dict(
                judgement="failure" if failed == "overall" else "accepted",
                report=dict(
                    kernel_reports={"Lean default": verdict("kernel")},
                    check_axioms=verdict("axioms"),
                    compare_statements=verdict("statement"),
                ),
            )
        )

    monkeypatch.setattr(lean, "run_box", fake)
    if failed:
        with pytest.raises(ValueError):
            asyncio.run(lean.verify(ZERO))
    else:
        assert asyncio.run(lean.verify(ZERO))["verified"]
    assert seen == [lean.goal(0) + ZERO["proof"], lean.goal(0) + "by sorry"]


@pytest.mark.skipif(
    os.getenv("MAGNETIC_LEAN_TEST") != "1", reason="Requires the pinned Docker image"
)
def test_real_lean():
    assert asyncio.run(lean.verify(ZERO))["verified"]
    with pytest.raises(ValueError, match="sorryAx|axiom"):
        asyncio.run(lean.verify(ZERO | {"proof": "by sorry"}))
    assert not asyncio.run(lean.preview(ZERO | dict(lower_ppm=1)))["elaborated"]

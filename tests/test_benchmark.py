import numpy as np
import pytest

from magnetic_arena.benchmark import (
    assess,
    design,
    evaluate,
    reference,
    target,
    validate,
)
from magnetic_arena.physics import grid, loop, loss_weights


@pytest.mark.parametrize("r,z", [(0, 0), (0, 37), (15, -33), (49.9, 17), (41, 79)])
def test_against_independent_biot_savart_quadrature(r, z):
    angle = np.arange(4096) * (2 * np.pi / 4096)
    sin, cos = np.sin(angle), np.cos(angle)
    zeros = np.zeros_like(angle)
    path = np.column_stack((0.06 * cos, 0.06 * sin, zeros + 0.017))
    tangent = np.column_stack((-0.06 * sin, 0.06 * cos, zeros))
    displacement = np.array([r, 0, z]) * 1e-3 - path
    integrand = (
        np.cross(tangent, displacement)
        / np.linalg.norm(displacement, axis=1)[:, None] ** 3
    )
    expected = 1e-4 * 2 * np.pi * integrand.mean(axis=0)
    np.testing.assert_allclose(
        loop(60, 17, r, z), expected[[0, 2]], rtol=1e-11, atol=1e-14
    )


def test_center_and_symmetry():
    radius = 72
    np.testing.assert_allclose(loop(radius, 0, 0, 0), [0, 0.2 * np.pi / radius])
    left = loop(radius, -36, 0, 0)
    right = loop(radius, 36, 0, 0)
    np.testing.assert_allclose(left + right, [0, 0.4 * np.pi / radius * (4 / 5) ** 1.5])
    np.testing.assert_allclose(left - right, 0, atol=1e-15)


def test_copper_and_steering():
    candidate = reference()
    a, b = candidate["rings"]
    np.testing.assert_allclose(
        loss_weights(candidate["rings"]), 1.72e-8 * (2 * np.pi * 0.07) ** 2 / 2.5e-5
    )
    for z, (i, j) in zip([-25, 0, 25], candidate["currents"], strict=True):
        assert np.linalg.norm(i * loop(*a, 0, z) + j * loop(*b, 0, z)) < 1e-7
    with pytest.raises(ValueError):
        design([[60, 0], [90, 0]], [0.05] * 3)


def test_quadrature_and_background():
    for step in (1, 0.5, 0.25, 0.125):
        r, z, area = grid(step)
        _, _, vol = target(step, 25)
        assert np.isclose(vol * step, 4 * 10**3 / 3, rtol=0.002)
        assert np.isclose(area.sum() * len(z) * step, 50**2 * 160)
        coverage, spill = assess(np.ones_like(r + z), step, 25, (-1, 0, 1))
        assert np.isclose(coverage, 0.5)
        assert np.isclose(spill, 0.5 * (area.sum() * len(z) / vol - 1))


@pytest.mark.parametrize(
    "bad", [True, "60", None, 10**500, float("inf"), float("nan"), 59.99, 111]
)
def test_bad_radii(bad):
    candidate = reference()
    candidate["rings"][0][0] = bad
    with pytest.raises(ValueError):
        validate(candidate)


@pytest.mark.parametrize(
    "update",
    [
        dict(score=1),
        dict(currents=[]),
        dict(currents=[[1801, 0]] * 3),
        dict(currents=[[False, 0]] * 3),
        dict(rings=[[70, 0], [75, 0]]),
        dict(rings=[[70, 0]] * 9),
        dict(rings=[[70, 0], [70, 101]]),
    ],
)
def test_schema(update):
    with pytest.raises(ValueError):
        validate(reference() | update)


def test_all_off_and_one_bad_position():
    off = evaluate(reference() | dict(currents=[[0, 0]] * 3))
    assert not off["feasible"] and len(off["violations"]) == 3
    candidate = reference()
    candidate["currents"][2] = [1800, 1800]
    score = evaluate(candidate)
    assert not score["feasible"]
    assert "25 mm: power" in score["violations"]
    assert "25 mm: coverage" in score["violations"]


def test_replay_and_refinement():
    x = reference()
    league = evaluate(x)
    audit = evaluate(x, "audit")
    assert league["feasible"] and audit["feasible"]
    assert abs(league["worst_spill"] - audit["worst_spill"]) < 0.005
    assert league["worst_spill"] == round(max(c["spill"] for c in league["cases"]), 3)
    assert league == evaluate(x)
    reversed_polarity = x | dict(currents=(-np.array(x["currents"])).tolist())
    assert evaluate(reversed_polarity) == league

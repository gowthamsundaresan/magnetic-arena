import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from magnetic_arena.benchmark import assess, evaluate, reference, validate
from magnetic_arena.physics import grid, loop, loss_weights, steer
from magnetic_arena.rules import RULES

radius = st.integers(*RULES.radius_mm)
axial = st.integers(*RULES.axial_mm)
inside = st.floats(0.125, RULES.cylinder_radius_mm)
current = st.integers(-RULES.max_abs_ampere_turns, RULES.max_abs_ampere_turns)


@given(radius, axial, inside, st.integers(-80, 80))
def test_mirror_symmetry(a, c, r, z):
    original = loop(a, c, r, z)
    reflected = loop(a, -c, r, -z)
    np.testing.assert_allclose(original, reflected * [-1, 1], atol=1e-14)


@given(radius, axial, inside, st.integers(-80, 80))
def test_arbitrary_ring_against_path_integral(a, c, r, z):
    t = np.arange(1024) * 2 * np.pi / 1024
    x, y = a * np.cos(t), a * np.sin(t)
    h = np.full_like(t, z - c)
    direction = np.stack((-y, x, np.zeros_like(t)), axis=1)
    delta = np.stack((r - x, -y, h), axis=1)
    contributions = (
        np.cross(direction, delta) / np.linalg.norm(delta, axis=1)[:, None] ** 3
    )
    expected = 0.2 * np.pi * contributions.mean(axis=0)
    np.testing.assert_allclose(
        loop(a, c, r, z), expected[[0, 2]], rtol=1e-9, atol=1e-13
    )


@given(
    radius,
    st.integers(30, 90),
    st.sampled_from(RULES.positions_mm),
    st.integers(-100, 100),
)
def test_steering_cancels_center_and_sets_slope(a, s, p, g):
    rings = [[a, -s], [a, s]]
    currents = steer(rings, p, g / 1000)

    def field(z):
        return sum(
            i * loop(*ring, 0, z)[1] for ring, i in zip(rings, currents, strict=True)
        )

    assert abs(field(p)) < 2e-8
    assert (field(p + 0.001) - field(p - 0.001)) / 0.002 == pytest.approx(
        g / 1000, abs=1e-8
    )


@given(st.lists(current, min_size=6, max_size=6))
@settings(max_examples=40, deadline=None)
def test_reordering_and_reversing_windings(values):
    original = reference()
    original["currents"] = np.array(values).reshape(3, 2).tolist()
    other = dict(
        rings=original["rings"][::-1],
        currents=[[-y, -x] for x, y in original["currents"]],
    )
    assert evaluate(original, "dev") == evaluate(other, "dev")


@given(radius, radius, current, current, st.integers(1, 10))
def test_loss_is_quadratic(a, b, i, j, k):
    weights = loss_weights([[a, -60], [b, 60]])
    row = np.array([i, j], float)
    assert np.sum(weights * (k * row) ** 2) == pytest.approx(
        k * k * np.sum(weights * row**2)
    )


@given(st.integers(0, 2000), st.integers(0, 2000))
def test_uniform_field_weight_and_monotonicity(a, b):
    r, z, area = grid(1)
    low, high = sorted((a / 1000, b / 1000))

    def measure(v):
        return assess(np.full_like(r + z, v), 1, 0, (-1, 0, 1))

    coverage, spill = measure(low)
    other, external = measure(high)
    assert coverage + 1e-12 >= other and spill + 1e-12 >= external
    assert coverage == pytest.approx(min(1, max(0, (1.2 - low) / 0.4)))
    assert 0 <= coverage <= 1 and 0 <= spill <= area.sum() * len(z)


@given(
    st.one_of(
        st.booleans(),
        st.none(),
        st.text(),
        st.integers(min_value=1801),
        st.integers(max_value=-1801),
    )
)
def test_malformed_ampere_turns_rejected(value):
    candidate = reference()
    candidate["currents"][0][0] = value
    with pytest.raises(ValueError):
        validate(candidate)

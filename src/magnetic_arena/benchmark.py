from functools import lru_cache
from itertools import combinations
from math import dist, isfinite

import numpy as np

from .physics import basis, grid, loss_weights, steer

POSITIONS = (-25, 0, 25)
POWER = 120
LEVELS = {"dev": 1.0, "league": 0.5, "audit": 0.125}
VERSION = "steer-1"


def number(value, lower, upper):
    return type(value) in (float, int) and lower <= value <= upper and isfinite(value)


def validate_rings(rings):
    if not isinstance(rings, list) or not 2 <= len(rings) <= 8:
        raise ValueError("Supply 2 to 8 rings")
    for ring in rings:
        if not (
            isinstance(ring, list)
            and len(ring) == 2
            and number(ring[0], 60, 110)
            and number(ring[1], -100, 100)
        ):
            raise ValueError(
                "Each ring is [radius 60..110, axial position -100..100] mm"
            )
    if any(dist(a, b) < 12 for a, b in combinations(rings, 2)):
        raise ValueError(
            "Ring centers in the radial/axial plane must be at least 12 mm apart"
        )


def validate(candidate):
    if not isinstance(candidate, dict) or set(candidate) != {"rings", "currents"}:
        raise ValueError("Expected exactly rings and currents")
    rings = candidate["rings"]
    validate_rings(rings)
    rows = candidate["currents"]
    if not isinstance(rows, list) or len(rows) != len(POSITIONS):
        raise ValueError("Supply one current vector for each of -25, 0, 25 mm")
    for row in rows:
        if not (
            isinstance(row, list)
            and len(row) == len(rings)
            and all(number(i, -1800, 1800) for i in row)
        ):
            raise ValueError("One finite current per ring, within ±1800 ampere-turns")


def design(rings, gradients):
    validate_rings(rings)
    rows = [steer(rings, p, g) for p, g in zip(POSITIONS, gradients, strict=True)]
    return dict(rings=rings, currents=rows)


def reference():
    return design([[70, -45], [70, 45]], [0.09] * 3)


@lru_cache(maxsize=40)
def target(step, center):
    r, z, area = grid(step)
    slab = np.abs(z[:, 0] - center) < 10
    section = 100 - (z[slab] - center) ** 2
    weights = np.clip(section - (r - step / 2) ** 2, 0, area)
    return slab, weights, weights.sum()


def assess(magnitude, step, position, shifts):
    _, _, area = grid(step)
    selected = np.clip((1.2 - magnitude) / 0.4, 0, 1)
    total = np.sum(selected * area)
    coverage, spill = 1.0, 0.0
    for shift in shifts:
        slab, weights, volume = target(step, position + shift)
        inside = np.sum(selected[slab] * weights)
        coverage = min(coverage, float(inside / volume))
        spill = max(spill, float((total - inside) / volume))
    return coverage, spill


def sample(candidate, step, shifts):
    rings = candidate["rings"]
    losses = loss_weights(rings)
    fields = [basis(*ring, step) for ring in rings]
    cases = []
    for p, row in zip(POSITIONS, candidate["currents"], strict=True):
        field = sum(i * f for i, f in zip(row, fields, strict=True))
        magnitude = np.hypot(*field)
        coverage, spill = assess(magnitude, step, p, shifts)
        power = float(np.sum(losses * np.square(np.asarray(row, float))))
        cases.append(
            dict(
                position_mm=p,
                coverage=round(coverage, 9),
                spill=round(spill, 9),
                power_w=round(power, 7),
                peak_mt=round(float(magnitude.max()), 7),
            )
        )
    return cases


def evaluate(candidate, level="league"):
    validate(candidate)
    step = LEVELS[level]
    shifts = (-1, 0, 1) if level != "audit" else np.linspace(-1, 1, 9)
    cases = sample(candidate, step, shifts)
    if level == "league":
        refined = sample(candidate, step / 2, (-1, -0.5, 0, 0.5, 1))
        for case, other in zip(cases, refined, strict=True):
            for key, op in (("coverage", min), ("spill", max), ("peak_mt", max)):
                case[key] = op(case[key], other[key])
    violations = []
    for case in cases:
        for fail, reason in [
            (case["coverage"] < 0.95, "coverage"),
            (case["power_w"] > POWER, "power"),
            (case["spill"] > 100, "background"),
        ]:
            if fail:
                violations.append(f"{case['position_mm']} mm: {reason}")
    return dict(
        feasible=not violations,
        violations=violations,
        worst_spill=round(max(c["spill"] for c in cases), 3),
        cases=cases,
    )

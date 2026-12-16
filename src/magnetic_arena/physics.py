from functools import lru_cache

import numpy as np
from scipy.special import ellipe, ellipk

from .rules import RULES


def loop(radius, center, r, z):
    r, x = np.broadcast_arrays(np.asarray(r, float), np.asarray(z, float) - center)
    rr = radius**2
    d2 = (radius + r) ** 2 + x**2
    q = (radius - r) ** 2 + x**2
    if np.any(q == 0):
        raise ValueError("Field undefined on the filament")
    m = 4 * radius * r / d2
    k, e = ellipk(m), ellipe(m)
    c = 0.2 / np.sqrt(d2)
    br = c * x / np.where(r == 0, 1, r) * (-k + (rr + r * r + x * x) / q * e)
    bz = c * (k + (rr - r * r - x * x) / q * e)
    return np.stack((np.where(r == 0, 0, br), bz))


@lru_cache(maxsize=3)
def grid(step):
    r = np.arange(step / 2, RULES.cylinder_radius_mm, step)[None, :]
    z = np.arange(
        -RULES.cylinder_half_length_mm + step / 2, RULES.cylinder_half_length_mm, step
    )[:, None]
    area = 2 * r * step
    return r, z, area


@lru_cache(maxsize=32)
def basis(radius, center, step):
    r, z, _ = grid(step)
    return loop(radius, center, r, z)


def loss_weights(rings):
    length = 2 * np.pi * np.array([a for a, _ in rings]) / 1000
    return RULES.resistivity_ohm_m * length**2 * len(rings) / RULES.copper_m3


def steer(rings, position, gradient):
    a, z = np.asarray(rings, float).T
    x = position - z
    f = 0.2 * np.pi * a * a / (x * x + a * a) ** 1.5
    scale = np.sqrt(loss_weights(rings))
    matrix = np.array([f, -3 * x * f / (x * x + a * a)]) / scale
    y, _, rank, _ = np.linalg.lstsq(matrix, [0, gradient], rcond=1e-10)
    if rank != 2:
        raise ValueError("Geometry cannot independently steer field and gradient")
    return (y / scale).round(6).tolist()

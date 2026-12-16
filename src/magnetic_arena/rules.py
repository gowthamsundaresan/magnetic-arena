from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Grid:
    step_mm: float
    shifts_mm: tuple[float, ...]


COARSE = (-1, 0, 1)
FINE = (-1, -0.5, 0, 0.5, 1)
LEVELS = {
    "dev": (Grid(1.0, COARSE),),
    "league": (Grid(0.5, COARSE), Grid(0.25, FINE)),
    "audit": (Grid(0.125, tuple(i / 4 for i in range(-4, 5))),),
}


@dataclass(frozen=True)
class Rules:
    version: str = "steer-1"
    ring_count: tuple[int, int] = (2, 8)
    radius_mm: tuple[int, int] = (60, 110)
    axial_mm: tuple[int, int] = (-100, 100)
    separation_mm: int = 12
    max_abs_ampere_turns: int = 1800
    positions_mm: tuple[int, ...] = (-25, 0, 25)
    target_radius_mm: int = 10
    cylinder_radius_mm: int = 50
    cylinder_half_length_mm: int = 80
    copper_m3: float = 5e-5
    resistivity_ohm_m: float = 1.72e-8
    max_power_w: int = 120
    full_weight_mt: float = 0.8
    zero_weight_mt: float = 1.2
    min_coverage: float = 0.95
    max_spill: int = 100
    score_decimals: int = 3
    objective: str = "minimize worst_spill across positions, grids and shifts"
    tie: str = "keep incumbent"


RULES = Rules()


def contract():
    return asdict(RULES) | {
        "levels": {k: [asdict(g) for g in grids] for k, grids in LEVELS.items()}
    }

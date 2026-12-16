import asyncio

from agent_swarm.problem import Baseline, Problem, ProblemTool
from agent_swarm.reporting import Presentation
from pydantic import BaseModel, ConfigDict, Field

from .benchmark import VERSION, design, evaluate, reference, validate


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    candidate: dict


class Steering(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rings: list[list[float]] = Field(min_length=2, max_length=8)
    gradients: list[float] = Field(min_length=3, max_length=3)


def replay(args):
    try:
        return evaluate(args.candidate, "dev")
    except ValueError as exc:
        return {"error": str(exc)}


def steer_trial(args):
    try:
        candidate = design(args.rings, args.gradients)
        return dict(candidate=candidate, score=evaluate(candidate, "dev"))
    except ValueError as exc:
        return {"error": str(exc)}


class MagneticArena(Problem):
    version = VERSION

    def describe(self):
        return (
            "Minimize worst low-field spill in target volumes across z=-25,0,25 mm. "
            "One fixed array, three current vectors. Submit JSON with rings (2–8 [radius,z] "
            "mm pairs, radius 60..110, z -100..100, pairwise separation >=12 mm) and "
            "currents (3 rows in target order, signed ampere-turns per ring, abs <=1800). "
            "Each row gets 120 W using equal shares of 50 cm³ copper, loss=sum(1.72e-8 * "
            "(2*pi*radius_m*current)^2 / (5e-5 / ring_count)). Score the full cylinder "
            "r<=50, |z|<=80 mm. Selection weight clip((1.2-|B_mT|)/0.4,0,1). "
            "Each 10 mm radius sphere needs mean weight >=0.95 at axial offsets from -1 to "
            "+1 mm, with spill <=100. Lower worst external weighted volume / sphere volume "
            "wins. Official grids 0.5 and 0.25 mm. Use problem_steer for least-loss currents "
            "given rings and three gradients (try 0.09 mT/mm), problem_replay for arbitrary "
            "currents. Both preview on 1 mm only. Allow margin. Share ideas and submit "
            "complete candidates."
        )

    def presentation(self):
        return Presentation(
            title="Steerable field minimum",
            description=self.describe(),
            metric="Worst spill",
            unit="×",
            precision=3,
            higher_is_better=False,
            value=lambda s: s["worst_spill"],
        )

    def baseline(self):
        candidate = reference()
        score = evaluate(candidate)
        if not score["feasible"]:
            raise ValueError("Infeasible reference")
        return Baseline(candidate, score)

    def validate(self, candidate):
        validate(candidate)

    async def evaluate(self, candidate):
        return await asyncio.to_thread(evaluate, candidate)

    def compare(self, challenger, incumbent):
        return challenger["feasible"] and (
            not incumbent["feasible"]
            or challenger["worst_spill"] < incumbent["worst_spill"]
        )

    def tools(self):
        yield ProblemTool(
            "steer",
            "Preview minimum-loss steering. Pass rings and three signed axial gradients in mT/mm.",
            Steering,
            steer_trial,
        )
        yield ProblemTool(
            "replay", "Preview any candidate on the development grid.", Trial, replay
        )

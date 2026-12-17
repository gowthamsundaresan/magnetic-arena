import asyncio
import os

from agent_swarm.problem import Baseline, Problem, ProblemTool
from agent_swarm.reporting import Presentation
from pydantic import BaseModel, ConfigDict, Field

from .benchmark import design, evaluate, reference, validate
from .rules import RULES, contract


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Batch(Request):
    candidates: list[dict] = Field(min_length=1, max_length=32)


def scan(args):
    return [replay(Trial(candidate=c)) for c in args.candidates]


class Trial(Request):
    candidate: dict


class Steering(Request):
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
    version = RULES.version

    claims = None

    def __init__(self):
        if path := os.getenv("MAGNETIC_CLAIMS"):
            from .claims import Registry

            self.claims = Registry(path)

    def describe(self):
        return (
            "Minimize worst spill using one fixed array and three current vectors. "
            "Call problem_rules for bounds, grids and the reference candidate. "
            "rings are [radius,z] pairs in mm. currents are signed ampere-turns in ring order, one row per target. "
            "Selection weight drops linearly from full_weight_mt to zero_weight_mt. "
            "Coverage is mean weight inside the target. Spill is weighted external volume divided by target volume. "
            "Use problem_steer for least-loss currents, problem_replay or problem_scan for development scores. "
            "Submit a complete candidate. Share transferable findings."
            + (self.claims.instructions if self.claims else "")
        )

    def certificate(self, reference):
        from .claims import Ticket

        if not self.claims:
            raise ValueError("No proof registry configured")
        result = self.claims.status(Ticket(id=reference))
        if not result["verified"]:
            raise ValueError("Unverified proof")
        return {
            key: result[key] for key in ("id", "category", "statement", "source_sha256")
        }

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
        if self.claims:
            yield from self.claims.tools()
        yield ProblemTool(
            "rules",
            "Read scoring rules, grids and control design.",
            Request,
            lambda _: dict(rules=contract(), reference=reference()),
            allow_supervisor=True,
        )
        yield ProblemTool(
            "scan", "Score up to 32 development candidates in order.", Batch, scan
        )
        yield ProblemTool(
            "steer",
            "Preview minimum-loss steering. Pass rings and three signed axial gradients in mT/mm.",
            Steering,
            steer_trial,
        )
        yield ProblemTool(
            "replay", "Preview any candidate on the development grid.", Trial, replay
        )

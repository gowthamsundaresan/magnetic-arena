import asyncio

from agent_swarm.problem import Baseline, ProblemTool
from agent_swarm.reporting import Presentation
from pydantic import Field

from . import lean
from .swarm import MagneticArena, Request


class Claim(Request):
    lower_ppm: int = Field(ge=0, le=100_000_000)
    upper_ppm: int | None = None
    design: dict | None = None


class Evidence(Claim):
    proof: str = Field(min_length=1, max_length=65536)


def challenge(args):
    return {"theorem": lean.goal(**args.model_dump()), "version": lean.VERSION}


class FormalArena(MagneticArena):
    version = lean.VERSION

    def __init__(self):
        self.slot = asyncio.Lock()

    def describe(self):
        return (
            "Tighten certified bounds on exact discrete spill. Each candidate contains "
            "lower_ppm, upper_ppm, design, proof. Use integer millionths of a target volume. "
            "For a universal lower bound alone set upper_ppm and design to null. "
            "For an upper bound supply the exact rings and currents in design. "
            "Call problem_lean_goal for the full statement. Give a Lean proof term after :=. "
            "problem_lean_check gives compiler feedback only. Final evaluation independently "
            "compares the statement, checks axioms and replays the kernel. Preserve both "
            "incumbent bounds and improve at least one. Numerical tools are exploratory."
        )

    def presentation(self):
        return Presentation(
            title="Certified spill bounds",
            description=self.describe(),
            metric="Bounds in millionths",
        )

    def baseline(self):
        return Baseline(
            dict(
                lower_ppm=0,
                upper_ppm=None,
                design=None,
                proof="by\n  intro d u h\n  simpa using h.1",
            ),
            dict(verified=False, lower_ppm=0, upper_ppm=None),
        )

    def validate(self, candidate):
        lean.statement(candidate)

    async def evaluate(self, candidate):
        async with self.slot:
            return await lean.verify(candidate)

    def compare(self, challenger, incumbent):
        if not challenger["verified"]:
            return False
        lo, hi = challenger["lower_ppm"], challenger["upper_ppm"]
        prev_lo, prev_hi = incumbent["lower_ppm"], incumbent["upper_ppm"]
        return (
            lo >= prev_lo
            and (prev_hi is None or hi is not None and hi <= prev_hi)
            and (lo, hi) != (prev_lo, prev_hi)
        )

    def solved(self, score):
        return score["verified"] and score["lower_ppm"] == score["upper_ppm"]

    async def feedback(self, args):
        if self.slot.locked():
            return {"verified": False, "error": "Lean checker busy"}
        async with self.slot:
            return await lean.preview(args.model_dump())

    def tools(self):
        yield from super().tools()
        yield ProblemTool(
            "lean_goal",
            "Get the formal definitions and exact required theorem for this claim.",
            Claim,
            challenge,
            allow_supervisor=True,
        )
        yield ProblemTool(
            "lean_check",
            "Elaborate one proof term. Output is untrusted. Only submission checks the certificate.",
            Evidence,
            self.feedback,
        )

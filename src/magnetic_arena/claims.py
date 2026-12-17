import asyncio
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from agent_swarm.problem import ProblemTool
from pydantic import Field

from . import lean
from .swarm import Request


class Proposition(Request):
    lemma: str | None = Field(default=None, min_length=1, max_length=2048)
    lower_ppm: int | None = None
    upper_ppm: int | None = None
    design: dict | None = None

    def category(self):
        if self.lemma is not None:
            return "lemma"
        if self.upper_ppm is None:
            return "lower"
        if self.lower_ppm == self.upper_ppm:
            return "optimum"
        return "interval" if self.lower_ppm else "upper"

    def goal(self):
        if self.lemma is None:
            if self.lower_ppm is None and self.upper_ppm is None:
                raise ValueError("Supply a lemma or a spill bound in millionths")
            return lean.goal(self.lower_ppm or 0, self.design, self.upper_ppm)
        if any(v is not None for v in (self.lower_ppm, self.upper_ppm, self.design)):
            raise ValueError("Use a separate submission for a bound")
        if (
            not re.fullmatch(
                r"[a-zA-Z0-9_ .',:()+*/=<>^|ℝℕℤℚπ∀∃∈∉∧∨¬≠≤≥→↔∑∏∣√⁻¹²³₀-₉-]+", self.lemma
            )
            or re.search(
                r":=|--|/-|-/|\b(by|sorry|admit|axiom|theorem|macro|do|run_tac|unsafe)\b",
                self.lemma,
            )
            or not self.lemma.strip()
        ):
            raise ValueError(
                "Expected one Lean proposition, with explicit binders and no commands"
            )
        depth = 0
        for char in self.lemma:
            depth += (char == "(") - (char == ")")
            if depth < 0:
                break
        if depth:
            raise ValueError("Unbalanced parentheses")
        return f"{lean.SPEC}\nopen Steer\nset_option autoImplicit false\ntheorem certified : ({self.lemma}) := "


class Submission(Proposition):
    proof: str = Field(min_length=1, max_length=65536)

    def source(self):
        if not self.proof.strip() or len(self.proof.encode()) > 65536:
            raise ValueError("Supply a proof of at most 65536 bytes")
        return self.goal() + self.proof


class Ticket(Request):
    id: int = Field(gt=0)
    proof_offset: int | None = Field(default=None, ge=0)


class Publications(Request):
    before: int | None = Field(default=None, gt=0)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def goal(args):
    return dict(theorem=args.goal(), version=lean.VERSION)


class Registry:
    instructions = (
        " Mathematical results require Lean verification. All board messages, agent summaries and trial hypotheses are unverified discussion. "
        "Only problem_lean_publications is authoritative. Mark unfinished work CONJECTURE or NUMERICAL. "
        "Use problem_lean_goal with lemma (one explicit Lean proposition over Steer) or lower_ppm / upper_ppm and design. "
        "Try problem_lean_check for compiler feedback, then problem_lean_submit with the same fields and proof. "
        "Check problem_lean_status by id on a later turn. Cite the published id and exact statement including hypotheses. "
        "Never infer a global bound from a conditional lemma. For notes_write use kind=mathematics and certificate=<verified id>. Only the exact returned statement is certified, never the surrounding text. Use kind=conjecture for open assumptions. Numerical submissions are unchanged."
    )

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.preview_lock = asyncio.Lock()
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS claims(
                id INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL, entry TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('queued','checking','rejected','verified')),
                created REAL NOT NULL, finished REAL, error TEXT, certificate TEXT,
                CHECK ((state='verified')=(certificate IS NOT NULL)))""")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    async def preview(self, args):
        if self.preview_lock.locked():
            return dict(verified=False, error="Lean compiler busy. Retry later.")
        async with self.preview_lock:
            return await lean.preview_source(args.source())

    def submit(self, args):
        key = digest(args.source())
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT id,state FROM claims WHERE digest=?", (key,)
            ).fetchone()
            if row:
                return dict(row)
            if (
                db.execute(
                    "SELECT count(*) FROM claims WHERE state='queued'"
                ).fetchone()[0]
                >= 32
            ):
                raise ValueError("Proof queue full. Retry later.")
            cursor = db.execute(
                "INSERT INTO claims(digest,entry,state,created) VALUES(?,?,'queued',?)",
                (key, args.model_dump_json(), time.time()),
            )
            return dict(id=cursor.lastrowid, state="queued")

    def status(self, args):
        with self.db() as db:
            row = db.execute("SELECT * FROM claims WHERE id=?", (args.id,)).fetchone()
        if not row:
            raise ValueError("Unknown claim")
        result = dict(id=row["id"], state=row["state"], verified=False)
        if row["error"]:
            result["error"] = row["error"]
        if row["state"] == "verified":
            entry = Submission.model_validate_json(row["entry"])
            certificate = json.loads(row["certificate"])
            if (
                certificate.get("verified") is not True
                or digest(entry.goal()) != certificate["theorem_sha256"]
                or digest(entry.source()) != row["digest"]
            ):
                raise ValueError("Invalid publication")
            result.update(
                verified=True,
                category=entry.category(),
                statement=entry.model_dump(exclude={"proof"}, exclude_none=True),
                source_sha256=row["digest"],
                certificate=certificate,
            )
            if args.proof_offset is not None:
                result["proof"] = entry.proof[
                    args.proof_offset : args.proof_offset + 4096
                ]
                result["proof_length"] = len(entry.proof)
        return result

    def publications(self, args):
        with self.db() as db:
            ids = [
                row[0]
                for row in db.execute(
                    "SELECT id FROM claims WHERE state='verified' AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT 5",
                    (args.before, args.before),
                )
            ]
        return [self.status(Ticket(id=i)) for i in ids]

    async def process(self):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM claims WHERE state='queued' ORDER BY id LIMIT 1"
            ).fetchone()
            if not row:
                return False
            db.execute("UPDATE claims SET state='checking' WHERE id=?", (row["id"],))
        try:
            entry = Submission.model_validate_json(row["entry"])
            if digest(entry.source()) != row["digest"]:
                raise ValueError("Source changed since submission")
            if entry.lemma is None:
                receipt = await lean.verify(
                    dict(
                        lower_ppm=entry.lower_ppm or 0,
                        upper_ppm=entry.upper_ppm,
                        design=entry.design,
                        proof=entry.proof,
                    )
                )
            else:
                await lean.certify(entry.goal(), entry.proof)
                receipt = dict(verified=True, theorem_sha256=digest(entry.goal()))
            if receipt.get("verified") is not True or receipt[
                "theorem_sha256"
            ] != digest(entry.goal()):
                raise ValueError("Mismatched Lean receipt")
        except Exception as exc:
            values = ("rejected", str(exc)[:3000] or type(exc).__name__, None)
        else:
            values = ("verified", None, json.dumps(receipt))
        with self.db() as db:
            db.execute(
                "UPDATE claims SET state=?,error=?,certificate=?,finished=? WHERE id=? AND state='checking' AND digest=? AND entry=?",
                (*values, time.time(), row["id"], row["digest"], row["entry"]),
            )
        return True

    async def work(self):
        with self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.db() as db:
                db.execute("UPDATE claims SET state='queued' WHERE state='checking'")
            while True:
                if not await self.process():
                    await asyncio.sleep(2)

    def tools(self):
        for name, description, model, handler in [
            (
                "lean_goal",
                "Generate a fixed spill bound or a single Lean lemma using explicit binders. Never mix them.",
                Proposition,
                goal,
            ),
            (
                "lean_check",
                "Preview a proof term after :=. Compilation alone cannot certify it.",
                Submission,
                self.preview,
            ),
            (
                "lean_submit",
                "Queue a fixed proposition and proof for independent replay. Only verified entries publish.",
                Submission,
                self.submit,
            ),
            (
                "lean_status",
                "Look up a job by id. Set proof_offset for a chunk of a published proof.",
                Ticket,
                self.status,
            ),
            (
                "lean_publications",
                "List only verified statements, newest first. Use before for older ids.",
                Publications,
                self.publications,
            ),
        ]:
            yield ProblemTool(name, description, model, handler, allow_supervisor=True)


if __name__ == "__main__":
    asyncio.run(Registry(os.environ["MAGNETIC_CLAIMS"]).work())

import argparse
import asyncio
import hashlib
import json
import tempfile
import uuid
from pathlib import Path

from .benchmark import evaluate, validate
from .rules import RULES

SPEC = Path(__file__).with_name("Steer.lean").read_text()
IMAGE = "magnetic-lean:4.37.0"
VERSION = "steer-lean-1"
AXIOMS = ["propext", "Classical.choice", "Quot.sound"]
COMPARATOR = dict(
    challenge_module="Challenge",
    solution_module="Solution",
    theorem_names=["certified"],
    permitted_axioms=AXIOMS,
)
EXPORT = """Quot Quot.mk Quot.lift Quot.ind certified propext Classical.choice Quot.sound
Nat.add Nat.sub Nat.mul Nat.pow Nat.gcd Nat.div Nat.mod Nat.beq Nat.ble Nat.land Nat.lor
Nat.xor Nat.shiftLeft Nat.shiftRight String.ofList Char.ofNat List eagerReduce Nat String
String.mk Char optParam autoParam semiOutParam outParam""".split()


def literal(number):
    num, den = number.as_integer_ratio()
    return f"(({num} : ℝ) / {den})"


def goal(lower_ppm, design=None, upper_ppm=None):
    if type(lower_ppm) is not int or not 0 <= lower_ppm <= 100_000_000:
        raise ValueError("Invalid lower bound")
    claim = f"Lower ({lower_ppm} / 1000000)"
    if design is not None:
        validate(design)
        if type(upper_ppm) is not int or not lower_ppm <= upper_ppm <= 100_000_000:
            raise ValueError("Supply a consistent upper bound")
        rings = []
        for i, (radius, z) in enumerate(design["rings"]):
            currents = ", ".join(literal(row[i]) for row in design["currents"])
            rings.append(f"⟨{literal(radius)}, {literal(z)}, ![{currents}]⟩")
        claim += f" ∧ Meets [{', '.join(rings)}] ({upper_ppm} / 1000000)"
    elif upper_ppm is not None:
        raise ValueError("An upper bound requires a design")
    return f"{SPEC}\nopen Steer\ntheorem certified : {claim} := "


def statement(entry):
    if not isinstance(entry, dict) or set(entry) != {
        "lower_ppm",
        "upper_ppm",
        "design",
        "proof",
    }:
        raise ValueError("Expected lower_ppm, upper_ppm, design and proof")
    proof = entry["proof"]
    if not isinstance(proof, str) or not proof.strip() or len(proof.encode()) > 65536:
        raise ValueError("Supply a Lean proof term of at most 65536 bytes")
    return goal(entry["lower_ppm"], entry["design"], entry["upper_ppm"])


async def run_box(command, source, directory=None, export=None):
    name = "magnetic-proof-" + uuid.uuid4().hex
    flags = [
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=64",
        "--cpus=2",
        "--memory=8g",
        "--memory-swap=8g",
        "--log-driver=none",
        "--tmpfs=/work:rw,size=256m,mode=1777",
        "--tmpfs=/tmp:rw,size=64m,mode=1777",
    ]
    if directory:
        flags.extend(["--mount", f"type=bind,src={directory},dst=/inputs,readonly"])
    proc = await asyncio.create_subprocess_exec(
        "docker",
        "run",
        *flags,
        "-i",
        IMAGE,
        "sh",
        "-ec",
        command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    async def consume(stream, target=None):
        output = bytearray()
        remaining = 512 * 1024**2 if target else 65536
        while chunk := await stream.read(65536):
            remaining -= len(chunk)
            if remaining < 0:
                raise ValueError("Lean output exceeds limit")
            if target:
                target.write(chunk)
            else:
                output.extend(chunk)
        return output.decode(errors="replace")

    try:
        async with asyncio.timeout(300):
            proc.stdin.write(source.encode())
            proc.stdin.close()
            async with asyncio.TaskGroup() as group:
                out = group.create_task(consume(proc.stdout, export))
                err = group.create_task(consume(proc.stderr))
            if await proc.wait():
                raise ValueError((err.result() or out.result() or "Lean failed")[:4000])
            return out.result()
    finally:
        if proc.returncode is None:
            cleanup = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await cleanup.wait()
            if proc.returncode is None:
                proc.kill()
            await proc.wait()


def compile_command(module, export=False):
    command = f'export LEAN_PATH=".:$(cat /opt/lean-path)"; cat > {module}.lean; lean -o {module}.olean {module}.lean >&2'
    if export:
        command += f"; leanexport {module} -- " + " ".join(EXPORT)
    return command


async def preview(entry):
    return await preview_source(statement(entry) + entry["proof"])


async def preview_source(source):
    try:
        async with asyncio.timeout(20):
            await run_box(compile_command("Solution"), source)
    except (OSError, ValueError, TimeoutError, ExceptionGroup) as exc:
        return dict(
            elaborated=False, verified=False, error=str(exc) or "Lean timed out"
        )
    return dict(elaborated=True, verified=False)


async def verify(entry):
    theorem = statement(entry)
    score = None
    if entry["design"] is not None:
        score = await asyncio.to_thread(evaluate, entry["design"])
        if (
            not score["feasible"]
            or max(c["spill"] for c in score["cases"]) > entry["upper_ppm"] / 1e6
        ):
            raise ValueError(
                "League replay fails feasibility or the claimed upper bound"
            )
    await certify(theorem, entry["proof"])
    return dict(
        verified=True,
        lower_ppm=entry["lower_ppm"],
        upper_ppm=entry["upper_ppm"],
        league_spill=score["worst_spill"] if score else None,
        theorem_sha256=hashlib.sha256(theorem.encode()).hexdigest(),
    )


async def certify(theorem, proof):
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        for module, term in [("Solution", proof), ("Challenge", "by sorry")]:
            with (path / module).open("wb") as target:
                await run_box(
                    compile_command(module, True), theorem + term, export=target
                )
        (path / "comparator.json").write_text(json.dumps(COMPARATOR))
        for file in path.iterdir():
            file.chmod(0o444)
        path.chmod(0o711)
        try:
            output = await run_box(
                "lake comparator --config=/inputs/comparator.json --json --inadvisably-no-sandbox "
                "--challenge-from-export=/inputs/Challenge --solution-from-export=/inputs/Solution",
                "",
                directory=path,
            )
        finally:
            path.chmod(0o700)
    result = json.loads(output)
    report = result["report"]
    checks = [
        report["check_axioms"],
        report["compare_statements"],
        report["kernel_reports"]["Lean default"],
    ]
    if result["judgement"] != "accepted" or any(
        c["judgement"] != "success" for c in checks
    ):
        raise ValueError("Lean rejected the certificate")


def main():
    parser = argparse.ArgumentParser(
        description="Generate a Lean goal or check a proof term"
    )
    parser.add_argument("candidate", nargs="?", type=Path)
    parser.add_argument("--upper-ppm", type=int)
    parser.add_argument("--lower-ppm", type=int, default=0)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    try:
        design = json.loads(args.candidate.read_text()) if args.candidate else None
        if isinstance(design, dict) and "candidate" in design:
            if design.get("version") != RULES.version:
                raise ValueError("Expected a steer-1 export")
            design = design["candidate"]
        if args.candidate is not None:
            validate(design)
        entry = dict(design=design, lower_ppm=args.lower_ppm, upper_ppm=args.upper_ppm)
        if args.proof is None:
            print(goal(**entry) + "by\n  exact ?_")
            return
        print(
            json.dumps(
                asyncio.run(verify(entry | {"proof": args.proof.read_text()})), indent=2
            )
        )
    except (OSError, ValueError, KeyError, TimeoutError, ExceptionGroup) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

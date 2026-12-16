import argparse
import json
from pathlib import Path

from .benchmark import evaluate, reference
from .rules import LEVELS, RULES, contract


def main():
    parser = argparse.ArgumentParser(description="Evaluate one steerable array")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "candidate",
        nargs="?",
        type=Path,
        help="Candidate JSON or a Swarm solution.json",
    )
    inputs.add_argument(
        "--reference", action="store_true", help="Export the opposed pair"
    )
    inputs.add_argument(
        "--rules", action="store_true", help="Export the scoring contract"
    )
    parser.add_argument("--level", choices=LEVELS, default="league")
    args = parser.parse_args()
    try:
        if args.rules or args.reference:
            print(json.dumps(contract() if args.rules else reference(), indent=2))
            return
        candidate = (
            json.loads(args.candidate.read_text()) if args.candidate else reference()
        )
        if isinstance(candidate, dict) and set(candidate) == {
            "version",
            "trial",
            "actor",
            "score",
            "candidate",
        }:
            if candidate["version"] != RULES.version:
                parser.error("Incompatible benchmark version")
            candidate = candidate["candidate"]
        score = evaluate(candidate, args.level)
        print(json.dumps(score, indent=2))
        if not score["feasible"]:
            raise SystemExit(1)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

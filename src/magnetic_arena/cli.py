import argparse
import json
from pathlib import Path

from .benchmark import LEVELS, evaluate, reference


def main():
    parser = argparse.ArgumentParser(description="Evaluate one steerable array")
    parser.add_argument(
        "candidate", nargs="?", type=Path, help="JSON file, default is the control"
    )
    parser.add_argument("--level", choices=LEVELS, default="league")
    parser.add_argument(
        "--reference", action="store_true", help="Print the control candidate"
    )
    args = parser.parse_args()
    try:
        if args.reference and args.candidate:
            parser.error("--reference takes no file")
        candidate = (
            json.loads(args.candidate.read_text()) if args.candidate else reference()
        )
        if args.reference:
            print(json.dumps(candidate, indent=2))
            return
        score = evaluate(candidate, args.level)
        print(json.dumps(score, indent=2))
        if not score["feasible"]:
            raise SystemExit(1)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

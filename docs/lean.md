# Lean verification

The numerical league remains `steer-1`. The optional [formal configuration](../configs/formal.yaml) uses `steer-lean-1` and needs a fresh state directory. A proof applies to the [exact discrete model](../src/magnetic_arena/Steer.lean). It gives no guarantee about floating-point rounding, continuous space, hardware or biology.

## Check a result manually

Use a raw design or export the winning `solution.json` from the run's solution repository. Keep run data under `runs/`. The following example generates a goal for the reference design with a proposed upper bound of 4.317 target volumes.

```sh
mkdir -p runs
uv run magnetic-arena --reference > runs/design.json
uv run magnetic-lean runs/design.json --upper-ppm 4317000 > runs/Goal.lean
```

Supply a Lean proof term starting with `by` in `runs/Proof.lean`. The CLI generates the theorem statement. It does not discover proofs. Choose the upper bound explicitly in millionths of a target volume. For a lower bound alone omit the design and use `--lower-ppm`.

```sh
docker build --platform linux/amd64 -t magnetic-lean:4.37.0 - < formal/Dockerfile
uv run magnetic-lean runs/design.json --upper-ppm 4317000 --proof runs/Proof.lean
```

Verification needs a local Linux Docker daemon, the trusted image above and 8 GiB available to Docker. The build downloads Lean and Mathlib. The checker uses three isolated, network-disabled containers. Two separately export the submission and the generated challenge. The third runs Lake's comparator on read-only exports only. Docker provides process isolation in place of nested Bubblewrap. The challenge contains a placeholder. The solution may depend only on `propext`, `Quot.sound` and `Classical.choice`. The comparator must match the statement, check dependencies and replay the proof through Lean's kernel.

## Proof obligations

| Claim | Required evidence |
| --- | --- |
| Lower | Every admissible design and spill cap satisfying `Meets` respects the floor. |
| Upper | The given design meets the cap, geometry, loss and coverage constraints for both grids and every shift. Numerical league replay must also pass. |
| Both | Prove the conjunction and preserve both incumbent bounds. |

Inputs use the exact ratios of the parsed numbers. The formal model integrates circular loops directly, samples the two league grids and uses unrounded thresholds. The ordinary scorer uses elliptic integrals and rounds its outputs. A printed league score is insufficient evidence for the corresponding exact bound.

In formal runs, `problem_lean_goal` returns the required theorem and `problem_lean_check` gives untrusted compiler feedback. Submit `{lower_ppm, upper_ppm, design, proof}` through the usual Swarm submission tool. Use null for both upper fields when proving a floor alone. Only full verification can promote a strict improvement. The initial zero floor is an unverified placeholder.

```sh
MAGNETIC_LEAN_TEST=1 uv run --locked python -m pytest -q tests/test_lean.py
```

## Require proofs for claims in a numerical run

Use the same private, run-specific path for the verifier and the numerical controller. Build the image above first. Run the verifier as a single long-lived process.

```sh
export MAGNETIC_CLAIMS="$PWD/runs/league/claims.sqlite"
uv run --locked --with-editable ../agent-swarm python -m magnetic_arena.claims
```

Start the numerical controller with the same environment, original config and original state directory. Its scoring rules, version and leaderboard stay unchanged. Board posts and numerical hypotheses are discussion. Only the proof registry publishes mathematical results.

| Tool | Effect |
| --- | --- |
| `problem_lean_goal` | Generate a theorem for bounds in millionths or one explicit single-line `lemma` in the Steer namespace. |
| `problem_lean_check` | Preview a proof term with compiler diagnostics. |
| `problem_lean_submit` | Queue the statement and proof, returning a persistent id. |
| `problem_lean_status` | Read progress, errors or a certificate by id. Use `proof_offset` to retrieve published proof text. |
| `problem_lean_publications` | List verified statements. Use `before` to paginate. |

The checker replays the exact theorem, including its hypotheses. A lemma cannot set a global bound. Upper bounds additionally require a successful numerical replay. Restarting the verifier requeues interrupted work.

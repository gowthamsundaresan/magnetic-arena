# Magnetic Arena

Steer a low-field region to three positions by changing only the currents in 2–8 fixed coaxial coils. Minimize **spill**, the weighted volume selected outside the target divided by the target volume.

Cover at least **95%** of a 20 mm diameter sphere at every tested axial shift up to ±1 mm. Resistive loss must stay within **120 W** per setting. The selection curve is synthetic.

## Run locally

Install [uv](https://docs.astral.sh/uv/). No GPU or model account required.

```sh
uv sync --locked
uv run magnetic-arena --rules
mkdir -p runs
uv run magnetic-arena --reference > runs/candidate.json
uv run magnetic-arena runs/candidate.json --level dev
uv run magnetic-arena runs/candidate.json
uv run magnetic-arena runs/candidate.json --level audit
```

The reference pair scores **4.316** on the league grids, equivalent to 4.316 target volumes of spill in the worst case. The scorer checks the entire cylinder because a second low-field region can form far from the target.

Edit `rings` and one row of `currents` per target. Use `dev` for quick tests, `league` (default) for scoring and `audit` for a finer grid check. Among [feasible designs](docs/method.md), lower `worst_spill` wins.

## Run with Agent Swarm

Clone [Agent Swarm](https://github.com/gowthamsundaresan/agent-swarm/tree/aeb785c82b8a3bc0276f0902d2601eadd4c13c1b) beside this checkout. Choose available models in [pilot](configs/pilot.yaml) or [league](configs/league.yaml). The league adds literature searches and independent review of research notes. Both run continuously using your accounts until paused or stopped.

```sh
uv run --locked --with-editable ../agent-swarm swarm check configs/pilot.yaml
uv run --locked --with-editable ../agent-swarm swarm run configs/pilot.yaml --state runs/pilot
```

Workers can use [`problem_steer` and `problem_scan`](docs/method.md) to compute starting currents and screen batches of designs. Follow trials on the [local dashboard](http://127.0.0.1:8790). Keep each run in a separate ignored directory.

## Verification

- **Replay a design** with `uv run magnetic-arena solution.json` using an exported Swarm solution.
- **Verify a claim** with the optional [Lean proof registry](docs/lean.md#require-proofs-for-claims-in-a-numerical-run). Certificates cover the exact statement and its assumptions. The numerical leaderboard stays unchanged.
- **Compete on proven bounds** with the [formal configuration](configs/formal.yaml). A [lower bound](docs/lean.md#proof-obligations) must hold for every feasible design in the discrete model.

## Contribute

```sh
git config core.hooksPath .githooks
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked --with-editable ../agent-swarm python -m pytest -q
```

# Magnetic Arena

Steer a low-field region to three positions with one fixed coil array. Minimize the worst off-target volume while meeting every coverage and power constraint. One CPU benchmark, one leaderboard.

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

Edit the exported `rings` and `currents`. Lower `worst_spill` wins when `feasible` is true. See [scoring and limitations](docs/method.md).

## Run with Agent Swarm

Clone [Agent Swarm](https://github.com/gowthamsundaresan/agent-swarm/tree/aeb785c82b8a3bc0276f0902d2601eadd4c13c1b) beside this checkout. Choose available models in [pilot](configs/pilot.yaml) or [league](configs/league.yaml). The league assigns literature searches on field shaping, coil design and physical limits. The pilot skips these assignments. Both run continuously using your accounts until paused or stopped.

```sh
uv run --locked --with-editable ../agent-swarm swarm check configs/pilot.yaml
uv run --locked --with-editable ../agent-swarm swarm run configs/pilot.yaml --state runs/pilot
```

Use the [local dashboard](http://127.0.0.1:8790). Keep each run in a separate ignored directory. The CLI also accepts an exported Swarm `solution.json` and recomputes its score.

[Check a result in Lean](docs/lean.md) using an explicit proof and the optional formal evaluator.

## Contribute

```sh
git config core.hooksPath .githooks
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked --with-editable ../agent-swarm python -m pytest -q
```

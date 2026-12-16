# Magnetic Arena

**Can one fixed coil array steer a compact low-field region to three different positions?** Choose the rings once. Change only the currents between settings. Minimize the largest volume of unwanted low field while covering each target under placement error.

This CPU benchmark scores a simulated magnetic field in a finite cylinder. It accepts a JSON design and recomputes every metric. You can run it on a laptop without a GPU, an agent account or an external dataset.

## Try it

With [uv](https://docs.astral.sh/uv/) installed, run these commands from the repository root.

```sh
uv sync --locked
uv run magnetic-arena
mkdir -p runs
uv run magnetic-arena --reference > runs/candidate.json
uv run magnetic-arena runs/candidate.json --level dev
uv run magnetic-arena runs/candidate.json --level league
uv run magnetic-arena runs/candidate.json --level audit
```

The first invocation scores a simple opposed pair. Edit the exported file or generate a design with your own optimizer. The file has two arrays.

- `rings` contains 2–8 pairs of radius and axial position in millimetres. Every setting uses this geometry.
- `currents` contains three rows, one each for target centers at −25, 0 and +25 mm. Each row gives the signed ampere-turns in ring order.

A lower `worst_spill` wins, provided `feasible` is true. A spill of 2 means that the weighted low-field volume outside the target equals twice the target volume. Every target must reach at least 95% weighted coverage, including the prescribed placement errors. Each setting has its own 120 W ideal copper-loss limit. Ties keep the incumbent. The CLI returns 0 for a feasible evaluation, 1 for a failed constraint and 2 for invalid input.

The development grid is fast. The league checks two grids and takes the worse measurements. Use the finer audit on a frozen design to assess sensitivity to discretization. All three are public. See the [complete scoring rules and limitations](SPEC.md).

## Start from a field constraint

```python
from magnetic_arena.benchmark import design, evaluate

rings = [[70, -45], [70, 45]]
candidate = design(rings, gradients=[0.09, 0.09, 0.09])
print(evaluate(candidate, "dev"))
```

This helper solves for the minimum modeled copper loss subject to a field zero and an axial gradient in mT/mm at each nominal center. A field zero alone says little about the surrounding volume. You can submit any admissible currents, including settings that move the zero away from the nominal center.

## Optional Agent Swarm integration

Clone [Agent Swarm](https://github.com/gowthamsundaresan/agent-swarm) beside this repository. The adapter was tested with revision `5ac1f969a9898309276726d953f16350fa5b8672`. These checks do not start models.

```sh
uv run --locked --with-editable ../agent-swarm swarm check swarm.yaml
uv run --locked --with-editable ../agent-swarm python -m pytest -q
```

The example launches one two-person team with unlimited turns. Choose models available to your accounts before running it. The next command uses model subscriptions continuously until paused or stopped. Keep the dashboard private.

```sh
uv run --locked --with-editable ../agent-swarm swarm run swarm.yaml --state runs/first
```

Every team competes against the same incumbent. Use the development tools `problem_steer` and `problem_replay` to explore candidates. The controller re-evaluates submissions independently. Keep experiments, solutions and reports under the ignored `runs/` directory. A fresh state directory starts a new competition.

## Check the benchmark

```sh
uv run --locked python -m pytest -q
uv run --locked ruff check
uv run --locked ruff format --check
```

The physics tests compare the analytic implementation with numerical Biot–Savart integration and check symmetry, volume weights, infeasible designs and grid refinement. The optional Swarm test is skipped when the controller is absent.

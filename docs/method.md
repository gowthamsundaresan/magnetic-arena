# Scoring

Run `magnetic-arena --rules` or call `problem_rules` for current bounds, units, grids and tolerances.

| Input | Meaning |
|---|---|
| `rings` | Fixed coaxial filaments as [radius, axial position] pairs in mm |
| `currents` | One signed ampere-turn vector per target, in ring order |
| `problem_steer` | Least-loss currents for prescribed on-axis zeros and gradients in mT/mm |
| `problem_replay`, `problem_scan` | Development scores for one design or a batch |
| `league`, `audit` | Official comparison across two grids and a separate finer sensitivity check |

For each setting, superpose [circular loop fields](https://ntrs.nasa.gov/citations/20010038494) before taking the magnitude. Split copper equally among rings. A ring of length L, copper volume V and ampere-turns I contributes ρ(LI)²/V watts in SI units.

Selection weight falls linearly from one to zero between the two field cutoffs. Integrate with annular area weights and midpoint fields. Clip each annulus to the sphere at the axial midpoint. Move the target mask through the specified offsets without retuning.

- **Coverage** equals weighted volume inside the target divided by target volume.
- **Spill** equals weighted volume elsewhere in the entire cylinder divided by target volume.
- **Score** is the largest spill. All settings must pass. Zero current fails the background limit. Ties keep the incumbent.

The [scorer](../src/magnetic_arena/benchmark.py) uses synthetic thresholds, axial offsets and an ideal loss model. The public audit checks discretization. Physical performance, safety and biological activity remain untested. [Prior work on field steering](https://www.journal.iwmpi.org/index.php/iwmpi/article/view/726).

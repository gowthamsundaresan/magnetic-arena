# Steerable field minimum · steer-1

## One design, three operating points

The evaluation domain is the full cylinder with radius 50 mm and axial coordinates from −80 to +80 mm. The target is a sphere of radius 10 mm on the axis. The three nominal axial positions are −25, 0 and +25 mm. At each position, the scorer shifts only the target mask by the specified offsets. The currents stay fixed through these errors. The hardware stays fixed throughout the benchmark.

The cylinder, tolerances, material allowance and selection window are synthetic benchmark choices. The two outer targets are mirror images. An asymmetric design still has to work on both sides.

## Admissible hardware

- Use two to eight coaxial circular current filaments. Radius is 60–110 mm and axial position is −100 to +100 mm, inclusive. In the radius–axis plane every center pair must be separated by at least 12 mm.
- Each entry in the three current rows is a signed value between −1800 and +1800 ampere-turns. Only finite JSON numbers are valid. The scorer rejects wrong lengths, additional keys, boolean values and malformed designs.
- Each of N rings receives the same copper volume V = 50 × 10⁻⁶ / N m³, including inactive rings. For circumference L in metres and signed ampere-turns I, sum ρ(LI)²/V over the array at each setting, with ρ = 1.72 × 10⁻⁸ Ω m. The limit is 120 W at each setting. This proxy assumes uniform current density, identical turn lengths and constant resistivity. It omits leads, packing, heat removal and power electronics.

## Field and volume

Use μ₀ = 4π × 10⁻⁷ H/m as a benchmark convention. The solver superposes signed radial and axial field components before taking the magnitude. It evaluates circular filaments with complete elliptic integrals and uses the axial limit at radius zero. See [Simpson et al., Simple Analytic Expressions for the Magnetic Field of a Circular Current Loop](https://ntrs.nasa.gov/citations/20010038494).

A point gets weight 1 at or below 0.8 mT, 0 at or above 1.2 mT, and (1.2 − |B|)/0.4 in between, with |B| in mT. This is equivalent to averaging binary selection over a uniformly distributed cutoff on that interval. It smooths grid crossings and defines a geometric objective. It carries no biological interpretation.

For each setting and offset, integrate the weights inside and outside the target separately. Divide both by the target volume. The first ratio is coverage and the second is spill. All disconnected pockets inside the evaluation cylinder count. Regions outside the cylinder are unscored. Zero currents fail because they select almost the entire cylinder.

| Evaluation | Radial and axial spacing | Axial placement offsets in mm |
|---|---|---|
| Development | 1 mm | −1, 0, +1 |
| League | 0.5 mm and 0.25 mm | −1, 0, +1 on the first grid and −1 to +1 in 0.5 steps on the second |
| Audit | 0.125 mm | −1 to +1 in 0.25 steps |

Use midpoint fields on each radial and axial cell. Integrate with annular area weights. For a sphere boundary, clip the annulus to the sphere's cross-section at the axial midpoint. Use the same quadrature for the target volume. Within each setting take the minimum coverage and maximum spill across the applicable grids and offsets. Peak field is the largest sampled magnitude and is diagnostic only.

Round coverage and spill to nine decimal places and power in watts to seven before testing limits. Each setting requires coverage ≥ 0.95, spill ≤ 100 and copper loss ≤ 120 W. The loose spill cap rejects nearly uniform low-field backgrounds. Among feasible entries compare the maximum of the three spills rounded to three decimal places. Strict decreases win. Use Python rounding as implemented in the [scorer](src/magnetic_arena/benchmark.py).

## Interpretation

The benchmark tests static spatial selectivity for fixed synthetic parameters. It does not evaluate exposure safety, tissue response, RF, thermal behavior or feasibility of constructing a device. Placement errors are discrete and axial. Differences near the resolution of the quadrature deserve a finer independent check, especially near coverage constraints. The audit is a sensitivity test on known settings. It cannot establish generalization or prove a global optimum.

Field-free point steering and power optimization have prior art in [magnetic particle imaging](https://www.journal.iwmpi.org/index.php/iwmpi/article/view/726). This task asks how much unwanted volume accompanies a covered target when one fixed array must serve all positions. A benchmark win alone establishes neither novelty nor an advantage over classical optimizers.

# M01-r3 · Both faults cleared the saved checks

**Proceed only to an owner decision on four blind static field checks.** The new model
accepts both low-current samples and removes the phase B jump at 59 A. It passed the
saved checks at one fixed motor configuration. Independent validation is outstanding.
Energized replay remains blocked. No new field, controller or frequency run took place.

[Manifest](manifest.json) · [Frozen model](freeze.json) · [Phase errors](errors.csv) · [Boundary data](boundaries.csv) · [Segments](segments.csv) · [Worst cases](limits.csv) · [Full arrays](result.json) · [Four predictions](predictions.json)

![Linkage on both sides of 59 A, midpoint work and segment bounds](continuity.png)

## What changed at 59 A

At tick 36 (10.384615°), A/C/D remain 38.8/67.2/0 A. The [r2 selector](../m01-r2/README.md)
changes models at B = 59 A. Its right minus left gaps were −0.121744 mWb·turn
and −180.870 mJ. The local minimum eigenvalues were positive on both sides.
The r1 slope change at 56.138418 A is a separate event.

| Phase B current | r2 B linkage, mWb·turn | r3 B linkage, mWb·turn |
| --- | ---: | ---: |
| 58.99 A | 88.279501 | 88.225651 |
| 59.01 A | 88.166240 | 88.233540 |

The [independent r2 arithmetic](reproduction.json) matched the actual selector.
At ±0.01 A, ΔiᵀΔψ changed from −2.26522 to +0.157794 µJ. The new directional
increment was 394.485 µH. The estimated midpoint linkage gap fell below
1.1 × 10⁻¹² mWb·turn. These are model checks. No FE reference exists at this midpoint.

## Low current and the other transitions

At tick 42, iᵀ(ψ − Li) was −0.230318 and +0.762925 mJ at the two turn-on samples.
The first field matrix had a minimum eigenvalue of +553.44 µH. The new equations use
projected current spacing and never divide by this signed term. Tests also exercise
the exact zero limit and perturbations of both signs.

| Pair | Tick | r2 work, µJ | r3 work, µJ | r3 full minimum on grid, µH | Segment lower estimate, µH |
| --- | ---: | ---: | ---: | ---: | ---: |
| Turn-on | 42 | Fit failed | 0.299823 | 552.12 | 550.43 |
| Overlap | 35 | −0.858750 | 0.243167 | 270.90 | 270.90 |
| Extinction | 131 | −0.524558 | 0.138449 | 311.62 | 311.62 |
| Critical | 36 | −2.265222 | 0.157794 | 203.35 | 203.35 |

Work uses ±0.01 A along each unit segment direction. The pass threshold there is
0.0004 µJ. This quantity tests monotonicity. It does not measure dissipated energy.
At ±0.1, ±0.01 and ±0.001 A, each midpoint and both ends cleared the directional
test. Forward and reverse grids gave identical energy, linkage, torque and matrices.

## Calibration and regression have different meanings

Only the [eight calibration fields and 52 loaded anchors](../m01-r2/registration.json)
entered the fit. The loaded and calibration rows reproduce linkage within 2.8 × 10⁻¹⁷
Wb·turn and torque to floating-point precision by construction. The three earlier failures
were excluded from fitting. They lie close to same-angle calibration currents.

| Known case | Worst phase | Maximum error, mWb·turn | Signed torque error, N·m | Absolute error × speed, W |
| --- | --- | ---: | ---: | ---: |
| Near peak | D | 0.000266 | −0.005155 | 10.24 |
| Before stop | A | 0.007661 | +0.035083 | 69.66 |
| Frozen neighbor | C | 0.000644 | +0.006257 | 12.42 |
| Limit | Any | 1.000000 | ±0.125902 | 250 |

Near peak, B had zero current and 5.67989 mWb·turn induced linkage. With all phases off,
both 100 and 50 ns checks preserved zero current, linkage, torque and returned energy
over 527.376 µs. The all-off complementarity calculation retained flux between steps.
Only the off-state calculation uses an electrical path, with the original −297 V diode path.

## One scalar potential

The [same evaluator](../../../../../examples/converter/r3/model.py) handles every check.
At each of 55 angle knots, project current onto the pair direction or a lone loaded
anchor direction. Use one coordinate for all states at that angle. Tick 36 includes
both critical samples and the loaded anchor. Zero is a knot with zero energy and gradient.

At zero, the model borrows the first positive sample's tangent. That is an assumption.
Estimate consecutive knot energy differences by integrating a cubic Hermite linkage
along the straight current vector between knots. For difference d, this gives
½dᵀ(ψ₀ + ψ₁) + dᵀ(L₀ − L₁)d/12. The measured fields do not supply absolute coenergy.

The transverse quadratic expansions supply endpoint energy, slope and curvature
for quintic Hermite interpolation in projected current. Beyond the final knot use
its quadratic continuation for two-sided checks. Reflect negative projection by
reversing the current vector. These joins preserve energy and both current derivatives.

Torque samples specify angular slopes of coenergy at the knots. Their current dependence
uses a common secant on each measured pair. Periodic seventh-degree Hermite weights
interpolate coenergy across angles. Their second and third angular derivatives vanish
at the knots. The evaluator differentiates the entire potential, including the weights.

## Domain and numerical checks

[The registration](../../../../../examples/converter/r3/plan.json) covers zero over one
pitch, measured anchors, four segments, derivative neighborhoods and three known probes.
Projected knot spacing is 4.00–179.44 A and angle spacing is 1–4 ticks (0.2885–1.1538°).
The largest tangent condition number at the knots was 10.65. Each interval uses a unit coordinate.

Each segment used 64 equal intervals each way. The audit made 1,345 point checks,
including repeated locations. Outside the origin, no validation establishes accuracy
across intervening rotor angles, along gaps to the loaded stroke or for arbitrary off-axis
currents. Continuity alone gives no guarantee of positive response in those regions.

At fixed pair angle, the model Hessian along a segment has polynomial degree at most five.
As a separate check, [the reporter](../../../../../examples/converter/saved_report.py)
recovered six Bernstein coefficient matrices from saved grid indices 0, 13, 26, 38, 51, 64.
The basis is nonnegative and sums to one. The lowest coefficient eigenvalue bounds the
polynomial below, subject to numerical reconstruction error.

The reconstruction matrix had condition number 30.21. Agreement across the 65 recorded
matrices was within 7.15 × 10⁻¹⁰ µH per entry. This is a numerical cross-check of the
interpolant. It gives no independent evidence about the motor's field between samples.

| Check | Most limiting result | Location or scope | Limit |
| --- | ---: | --- | ---: |
| Full matrix minimum | 184.37 µH | Tick 164, loaded neighborhood | >1 µH |
| Conducting minimum | 198.59 µH | Loaded index 42 | >1 µH |
| Directional increment | 275.87 µH | Tick 164, ±0.001 A | >1 µH |
| Reciprocity | 1.39 × 10⁻¹⁷ H | Overlap, step 23 | 10⁻¹¹ H |
| Gradient discrepancy with allowance | 3.84 × 10⁻⁹ Wb·turn | Tick 56 | 10⁻⁷ Wb·turn |
| Jacobian discrepancy with allowance | 7.66 × 10⁻⁸ H | Loaded index 9 | 10⁻⁷ H |
| Torque derivative discrepancy with allowance | 7.52 × 10⁻⁷ N·m | Tick 164 | 10⁻⁵ N·m |

Central differences used 40/20 µA and 0.2/0.1 µrad. The allowance adds the observed
change on halving the step and a subtraction estimate. The closest derivative check
was the Jacobian at loaded index 9. Estimated one-sided coenergy gaps were below
1.5 × 10⁻¹³ J. [Full and conducting matrices](result.json) retain the original phase order.

## Frozen predictions and decision

[Registration commit 2413fe0](https://github.com/yusnimawl/srm-forge/commit/2413fe07c8578a8ee6c1a32fd159b3d8ef21b170)
pinned the evaluator, [coefficients](coefficients.json), test plan and tolerances before scoring.
The four [predictions](predictions.json) were saved only after all gates passed, in the original
order of turn-on, overlap, extinction and critical. Each has its own SHA-256.

The prediction file SHA-256 is
`454ee922524e5754a01d918f699a97a06cab56c75f303ecced06f5be343cbf44`.
No blind answers were queried, imported or inferred. The turn-on midpoint lies on a
structural test segment. Its calculated value remains a model prediction.

**Proposed only.** Compare those frozen predictions with the four reserved static fields,
one at a time. Stop on a miss or missing evidence. Allow roughly two minutes based on
r2 timings, with a proposed five-minute ceiling. No refit. An alternative is to hold.
Even four passes would leave unseen angles and the energized drive unverified.

## Reproduction

Study H `7a2c586a1c28c54a` retained geometry, winding, materials, 295 V, 18,961.8 rpm
and the 20 kHz reference. The [34.858 kW result](../high-speed-phase/README.md) belongs
to the ideal limiter. Switched shaft power, SiC suitability, boost and cooling remain open.
There was no energized run, frequency sweep, M02, merge or deployment.

The public checks below need only the checkout and project environment. The last command
regenerates the CSV tables and plot from saved arrays. The original registration and score
commands are in the manifest. Their revision guard is now on owner hold.

```bash
python -m pytest -q tests/app/test_m01_saved_r3.py
python tools/engine_digest.py
python -m examples.converter.saved_report
```

[Scoring](score-status.json) took 18.56 s with peak process RSS 49,908 KiB on CPUs 8–15.
The evaluator uses NumPy and standard Python modules. Tests check imports and prevent worker
launch during registration. A first isolation test misclassified SQLite's read-only query.
After correcting the test, 44 focused tests, Ruff and the unchanged engine digest passed.

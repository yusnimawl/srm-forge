# M01-r46 · Settled operation needs more validated field coverage

**Blocked for an owner decision.** No tested magnetic model supports
the required switched windows within the remaining 5,281 s. The
30 kW adjusted shaft gate and device limits are unresolved. No M02
run is queued. No change to the case cap has been made.

[Cost calculation](cost.csv) · [Initial fits](scores.csv) · [Regularized fits](smooth-scores.csv) · [Individual states](fields.csv) · [Regularized states](smooth-fields.csv) · [Manifest](manifest.json)

## Decision requested

I recommend raising the cumulative M01 case allowance from 9,000 to
**180,000 s (50 hours)** for the fixed command only. Keep one worker,
all safety and validity checks, staged permits and measured stop points.
Without more compute, preserve this checkpoint with no power verdict.

At measured rates, separate placement and checks for 256 pitches cost
about 123,419 s. Three-grid replay at the short-run rate adds 3,505 s.
After prior charges a 180,000 s ceiling leaves roughly 49,000 s for
startup, joins, extensions and refinements. This is a planning margin,
with no guarantee of convergence.

If authorized, first measure one further guarded block at a different
carrier offset on the same motor and operating point. Validate fresh
interior and peak excursions before any dense replay. Reprice with the
measured reuse and retry rates before spending the larger allowance.

## What is established

| Question | Evidence and disposition |
| --- | --- |
| Frozen point | H-7.0, 295 V loaded, 18,961.8 rpm, 20 kHz, 125.29 A request, original angles and gains |
| Ideal limiter | [34,858.21 W adjusted, 15.31 W spread](../m01-r8/reference.json). Separate from switching |
| Model validity | [r5](../m01-r5/README.md) exposed the angular defect. [r40](../m01-r40/README.md) crossed it on all grids. Support is local |
| Switched startup | [8,284.54 W converted](../m01-r40/startup.csv) through 1.375 ms at 50 ns. [Direct placements](../m01-r44/README.md) continue to 2.425 ms |
| Adjusted shaft above 30,000 W | Unresolved. No settled windows, converged magnetic replay or closed loss ledger |
| 170 A peak and provisional 100 A switch RMS | Unresolved. 66.57 A is the largest phase sample in r44. Dense per-device peaks and RMS are missing |
| 20 A/mm² phase RMS, pack and thermal | Unresolved. No settled winding heat, source sensitivity or hardware rating |
| Remaining checks | Carrier coverage, successive windows, independent time and field refinements, branch losses, energy closure and uncertainty |

## What stopped the cheaper methods

The [loaded corrections](../m01-r16/README.md) missed all 52 loaded
states. [Symmetric factorization](../m01-r26/README.md) gave a 3.21×
median speedup. [Local interpolation](../m01-r39/README.md) passed
75 checks on one path. [Thinning](../m01-r38/README.md) missed even
with every second placement retained.

[Two energy surfaces](../m01-r43/README.md) passed 12 fresh interior
fields, but [only 58 of 152](../m01-r44/README.md) later states met
both limits for stored energy. [Three centers](../m01-r45/README.md)
raised coverage to 60 of 73 on the fourth path. Changing segments
cannot assure continuity. Smooth blending missed at least 18.

## A continuous alternative

Fit one scalar potential to 225 fields from [r31](../m01-r31/README.md),
[r37](../m01-r37/README.md) and r44 through 1,897.95 µs. At each
field use energy, four first derivatives, ten distinct curvatures,
the angular slope and four mixed derivatives. Score the same 73
previously opened states as r45. These are regression diagnostics.

Use a periodic Gaussian in angle, even under simultaneous reversal
of all currents or linkages. Remove the zero-excitation mode. For
stored energy, transform the curvature and angular derivatives and
invert jointly from the closest angular training sample. Reject
invalid response or energy and cap Newton at twelve steps.

| Potential | Scale | Angular width | Within both | Error above limit | No admissible estimate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Coenergy | 40 A | 0.07 rad | 33 | 11 | 29 |
| Coenergy | 40 A | 0.14 rad | 21 | 34 | 18 |
| Stored | 40 mWb·turn | 0.07 rad | 0 | 0 | 73 |
| Stored | 40 mWb·turn | 0.14 rad | 0 | 0 | 73 |
| Coenergy | 100 A | 0.07 rad | 14 | 59 | 0 |
| Coenergy | 100 A | 0.14 rad | 10 | 63 | 0 |
| Stored | 100 mWb·turn | 0.07 rad | 16 | 57 | 0 |
| Stored | 100 mWb·turn | 0.14 rad | 21 | 51 | 1 |

[Initial graph](fit.png). After response and inversion failures, raise
the diagonal regularization from 10⁻⁸ to 10⁻⁵ and widen the scale.
Convergence improves but angular torque errors still exceed 250 W
equivalent and linkage errors exceed 1 mWb·turn. No fit is accepted.

![Regularized errors against the two limits](smooth-fit.png)

## Why stop now?

The [measured pair rate](../m01-r41/cost.csv) buys 3.06 placements
with independent checks per pitch across four offsets and two
32-pitch windows, even before replay. If only the 13 uncovered
r45 states per pitch needed repair, one pair each would cost
22,460 s. Further local successes would leave most windows unsupported.

[Perfect grouping within 5 µs](../m01-r45/groups.csv) still costs
7,024 s before joins and replay. Matching firing masks already failed
the local radius at all 40 checked states. Costs are scenarios, not a
mathematical lower bound. No demonstrated sharing method bridges the
gap while keeping the magnetic and convergence checks.

## Reproduce the diagnostics

Python 3.14.4, NumPy 2.5.4, SciPy 1.18.1, Matplotlib 3.11.2.
Two serial saved-data batches took 11.63 and 11.46 s with 710,816 KiB
peak RSS under 90 s limits. Charged total 3,718.70 s including both.
177 focused tests, Ruff and engine digest passed. No new FE or replay.

```bash
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m examples.converter.r46.rebuild
python -m examples.converter.r46.cost
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

# M01-r31 · Sampled feedback over eleven more carrier periods

**All 74 coupled fields converged.** Sampled electromagnetic torque
ranged from −0.578 to 10.168 N·m. At this speed 30 kW requires
15.11 N·m mean shaft torque. The low samples warrant investigation.
Startup samples alone cannot decide the settled gate.

[Field table](placement.csv) · [Controller samples](commands.csv) · [Gates](gates.json) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Registration](../../../../../examples/converter/r31/plan.json)

![Phase currents and field torque with carrier boundaries](placement.png)

## Where the current went

| Phase | Largest sampled current, A | Time, µs |
| --- | ---: | ---: |
| A | 46.349 | 335.0 |
| B | 43.062 | 475.2 |
| C | 56.284 | 605.0 |
| D | 55.004 | 725.0 |

C was conducting at 355 µs and blocked at 365 µs. All four phases
carried current at 525 µs. Torque was negative at 551.75, 559.50 and
567.25 µs. The lines connect discrete samples. The table does not
bound peaks between samples or distinguish switch and diode peaks.

## How to read the evidence

Start from the [50 ns endpoint](../m01-r30/result-50.json) at 275 µs.
Reconstruct the controller and effective gates. At each sample feed
the newly solved currents through the ADC and controller. Apply the
request one carrier period later. A negative request means gates off.

The C bridge advances at 50 ns. Direct magnetic fields use the gate
edges, sample boundaries and subdivisions up to 10 µs. Joint inversion
includes a trapezoidal resistance drop. For intervals above 1.5 µs,
start Newton at zero. This changes the initial guess only.

Minimum full incremental eigenvalue 474.80 µH. Maximum difference
between virtual work and Arkkio torque times speed 1.35 W or less.
A shared mesh limits this comparison. Coarse integration can shift
feedback codes near an ADC threshold or misplace diode extinction.

## What remains

Next freeze an interpolation test at new angles and currents across
these intervals. Check actual excursions, timing and ADC changes on
fine grids before using any of this path for ratings. Settling, offsets,
losses and uncertainty remain open. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/f7992ab4363c0efc291ee5f91af034592a8282a7)
pinned `taskset -c 8-15 python -m examples.converter.r31.run`.
[253.58 of 465 s](status.json), 255.62 s including startup,
[537,800 KiB peak RSS](receipt.json). Cumulative charge 2,157.86 of 9,000 s.

132 focused tests, Ruff and engine digest passed. Rebuild the table,
controller arithmetic and figure without a solver. Same optional
CVXOPT 1.3.3 as [r26](../m01-r26/README.md) for original fields.

```bash
python -m examples.converter.r31.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

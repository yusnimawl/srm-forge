# M01-r43 · Two energy interpolations pass all twelve interior fields

**Interpolating stored energy gave the smaller worst errors.** Its
maximum linkage error was 0.414 mWb·turn or less and its worst
torque error times speed was 181.90 W. Both models pass these
points. Neither is cleared for a trajectory outside the old guard.

[Paired measurements](checks.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen vectors](../../../../../examples/converter/r43/plan.json)

![Errors between the two paths](checks.png)

## Construction

Pair the [first current path](../m01-r35/README.md) with the smooth
[r39 center](../m01-r39/README.md) one rotor pitch later. Use a
quintic between endpoints to match energy and two directional
derivatives. Use cubic transverse gradients and linear transverse
curvature. Compute torque at fixed current or fixed flux as appropriate.

Use magnetic coenergy in current coordinates for the first model.
For the second use stored energy in flux coordinates and invert
jointly for the prescribed test currents. Preserve the full matrix.
Both use the same nonlinear FE fields started from zero.

| Model | Passes | Max mWb·turn | Max W equivalent | Min tested µH |
| --- | ---: | ---: | ---: | ---: |
| Coenergy | 12/12 | 0.6441 | 238.91 | 461.58 |
| Stored energy | 12/12 | 0.4136 | 181.90 | 465.97 |

## Limits

A first implementation using the piecewise straight center had
a derivative mismatch at 1,325 µs. Smooth coordinates remove it.
One-sided torque tests now cover that knot. This change applies
only to the connection between paths. The r40 replay is unchanged.

Samples lie 35%, 50% or 65% between currents at twelve new angles.
This does not establish transverse reach. At 1,375 µs the actual
current is 31.78 A from the line between the two prior centers
at the same rotor angle. Next test coverage beyond the line.
No settled shaft or device verdict. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/b062724efd27b57715c97dad46a7dcdb43e7a062)
pinned `taskset -c 8-15 python -m examples.converter.r43.run`.
[59.88 of 115 s](status.json), 62.44 s including startup,
[606,392 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

167 focused tests, Ruff and engine digest passed. Rebuild without FE.

```bash
python -m examples.converter.r43.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

# M01-r15 · First commutation approaches the linkage limit

**All 11 new static comparisons passed.** At the last probe, phase D
was at 51.24 A and the largest linkage error was 0.8962 mWb·turn.
Only 0.1038 mWb·turn remains to the limit. Check a nonlinear correction
before extending to the 59 A transition. No new switched trajectory here.

[Scores](reach.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen forecasts](../../../../../examples/converter/r15/plan.json)

![Six static checks around first turn-off and extinction](reach.png)

## How much of the pitch is supported?

Carry the [zero-current response](../m01-r12/README.md) forward 52 ticks
by mapping ABCD to D, −A, B, C. Reflect about tick 52 by mapping to C, −B,
A, D and reversing the angular derivative. Apply each transformation to both
axes of the tangent. Interpolate the resulting matrices with cubic Hermite
segments. These signs retain the mutual response of the alternating winding.

Five fresh angles including ticks 0.15 and 207.85 passed with [3, 4, 2, 1] A.
The worst errors were 0.681 mWb·turn and 13.90 W equivalent. These are spot
checks at low current. They do not establish the accuracy of loaded operation.

[Off-state check](off.json) uses the [r14 bridge](../m01-r14/receipt.json)
with zero effective edges. Across 5,274 and 10,548 intervals the zero-current
candidate satisfies the blocked diode inequalities. Linkage, torque and return
are zero. The cubic matrix controls bound every full eigenvalue above 538 µH.
This verifies the inactive solution directly without advancing a Newton solver.

## Turn-off and extinction

Estimate volt-seconds from BCD at +293 V. After 49.6 µs, B sees a −297 V
candidate while C and D continue. Solve the active-set inequalities at each
angle, ignoring resistance for point selection. B is open at the last two
probes. These are six separate nonlinear field comparisons at 18,961.8 rpm.

| Nominal age | Phase D | Largest phase error | Torque error × speed |
| --- | ---: | ---: | ---: |
| 49.6 µs | 26.48 A | 0.536 mWb·turn | 11.54 W |
| 85 µs | 44.18 A | 0.581 mWb·turn | 62.15 W |
| 105 µs | 51.24 A | 0.896 mWb·turn | 93.27 W |

The largest incremental matrix entry error reached 265.36 µH despite
positive symmetric responses. A passing flux error does not establish current
accuracy after inversion. Test the archived nonlinear self response with
signed coupling, including loaded and displaced regressions. Settling, loss,
power, device and thermal checks remain open. M02 stays excluded.

## Reproduce

[Pre-solve commit](https://github.com/yusnimawl/srm-forge/commit/31d6a7c29a7fabeae5f3dd0ecc2aa9915c377864)
preceded one serial run of `taskset -c 8-15 python -m examples.converter.r15.run`.
[97.01 of 300 s](status.json), 99.24 s including startup, [715,004 KiB peak RSS](receipt.json).
97 focused tests, Ruff and engine digest passed. Replay the evidence without FE.

```bash
python -m examples.converter.r15.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

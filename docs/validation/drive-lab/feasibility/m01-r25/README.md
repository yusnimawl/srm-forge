# M01-r25 · One startup expansion predicts eleven displaced fields

**Both hypotheses passed 11 new static comparisons.** The coupled
quadratic gave the smaller maximum phase error. Keep it as the first
candidate for reusing fields. The original 2 A bridge guard is unchanged.
These probes do not establish shaft power or the currents at other offsets.

[CSV](transfer.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen predictions](../../../../../examples/converter/r25/plan.json)

![Log-scale linkage and torque errors at displaced currents](transfer.png)

## Transfer between current paths

| Static model | Max phase error, mWb·turn | Max torque error × speed, W |
| --- | ---: | ---: |
| Coupled quadratic | 0.3547 | 98.50 |
| With nonlinear self remainder | 0.6305 | 55.97 |

Retain the [startup expansion](../m01-r22/README.md) and evaluate the
same analytic polynomial at explicitly registered test vectors. For the
second hypothesis add each C and D self coenergy integral minus its quadratic
Taylor polynomial at the moving center. Both keep the same local derivatives.

## What the offsets represent

Estimate changes in C and D linkage at 293 V using the first turn-on shifts
from the three other carrier phases. For ¼, ½ and ¾ the C/D shifts in µs
are (−12.5, 37.5), (−25, 25) and (12.5, 12.5). Set A and B open.
Exclude the quarter case at 222.5 µs because the firing window has changed.

Invert the center tangent for test selection only. Currents are 5.32–18.51 A
from the center at 182.5, 197.5, 211.5 and 222.5 µs. This omits changes in
resistance drop, feedback, initial mutual linkage and switching. The results
cover these directions only. Three of four half-period displacements in
[r17](../m01-r17/README.md) still fail in a more strongly coupled region.

## Cost and next action

Sharing fields looks plausible in this early region. The number of paths
needed at load remains unknown. Benchmark a faster factorization on the
same mesh against existing nonlinear references before scaling up.
The startup pilot remains at 225 µs. M02 stays excluded.

## Verify

[Registration](https://github.com/yusnimawl/srm-forge/commit/4c53560d63a49f4fef231fc8b456f682506b3b13)
pinned `taskset -c 8-15 python -m examples.converter.r25.run`.
[107.26 of 245 s](status.json), 109.55 s including startup, [705,688 KiB peak RSS](receipt.json).
114 focused tests, Ruff and engine digest passed. Replay the scores without FE.

```bash
python -m examples.converter.r25.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

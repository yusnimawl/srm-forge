# M01-r21 · Two replacement centers cover the estimated linkage demand

**The largest remaining current correction fell from 8.03 A to 0.177 A.**
Both anchors are now close enough to test a new local interpolant. This
is a calibration result. The switched trajectory still ends at 180.6 µs.

[Placement](placement.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Plan](../../../../../examples/converter/r21/plan.json)

## Keep demand fixed

At each of the two [unsupported positions](../m01-r20/README.md), solve
the old FE tangent system for the C and D current shift. Use those currents
in fresh nonlinear field solves. Recompute the distance to the same estimated
linkage using the new tangent. A and B are open.

| Nominal time | New C / D, A | Largest C or D residual before / after, mWb·turn | Remaining correction, A |
| --- | ---: | ---: | ---: |
| 216 µs | 9.369 / 52.544 | 2.023 / 0.0136 | 0.0202 |
| 225 µs | 9.518 / 50.840 | 5.743 / 0.1215 | 0.1770 |

The remaining corrections use the new local tangent. They are estimates,
not observations of bridge error. The original linear startup model failed
both new fields, with maximum errors of 8.087 mWb·turn and 15,038.21 W
equivalent. No r20 model evaluation outside its radius was used.

## Next check

Test the revised potential from first actuation through the next requested
duty update. Check fresh angles and displacements before any energized
extension. Settled performance, device limits, pack and losses remain open.
No M02.

## Replay

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/759789769b4153a2e63891804e0040a1bcc966f6)
pinned `taskset -c 8-15 python -m examples.converter.r21.run`.
[39.98 of 90 s](status.json), 42.21 s including startup, [661,220 KiB peak RSS](receipt.json).
107 focused tests, Ruff and digest passed. Public verification uses saved data.

```bash
python -m examples.converter.r21.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

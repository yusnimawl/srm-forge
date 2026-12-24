# M01-r22 · Thirteen new startup comparisons pass

**The revised coupled approximation supports a guarded pilot through
225 µs at carrier offset zero.** Worst linkage error was 0.05767 mWb·turn
or less. Worst instantaneous torque error times speed was 76.62 W or less.
These checks do not establish settled power or any device limit.

[Checks CSV](checks.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen test cases](../../../../../examples/converter/r22/plan.json)

## Connect the two models

Use the signed zero-current response for the first 5 µs of conduction.
Match its full tangent and angular slope at 80.6 µs. Continue with the
[r20 moving center](../m01-r20/README.md), replacing its last two fields
with the [shifted anchors](../m01-r21/README.md).

Two early [r13 fields](../m01-r13/README.md) lack mixed derivatives.
Estimate those slopes from the zero-current matrix derivative times
the anchor current. The cubic matrix controls bound the full minimum
above 541.76 µH after the join. Retain the 2 A local radius.

## Fresh displaced checks

| Time from startup | Passes | Max error, mWb·turn | Max torque error × speed, W |
| --- | ---: | ---: | ---: |
| 80.45–80.75 µs | 2/2 | 0.00767 | 0.619 |
| 90–171.45 µs | 6/6 | 0.05767 | 18.379 |
| 194–224.8 µs | 5/5 | 0.00177 | 76.616 |

The probes use independent currents and angles. The bridge must still
check every proposed state and stop at a domain violation. No extrapolation
to later commutations or other carrier phases. Repeat startup from zero
with within-step extinction timing. M02 remains excluded.

## Verify

[Pre-solve commit](https://github.com/yusnimawl/srm-forge/commit/c2cb25e62b676d9ebd919d18fe485b28758d9ae1)
pinned `taskset -c 8-15 python -m examples.converter.r22.run`.
[123.53 of 275 s](status.json), 125.77 s including startup, [708,200 KiB peak RSS](receipt.json).
109 focused tests, Ruff and engine digest passed. No solver needed below.

```bash
python -m examples.converter.r22.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

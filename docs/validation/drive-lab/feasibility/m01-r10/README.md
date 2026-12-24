# M01-r10 · Four passes and three misses on fresh fields

**The 30-mode basis loses torque accuracy two ticks from its center and misses
a high-current state near the center.** Its good local results do not extend
to a drive trajectory. Switched power and device limits remain unresolved.
All seven fields converged. No retry, converter run or M02.

[CSV](reach.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Frozen predictions](../../../../../examples/converter/r10/plan.json)

![Torque at matched currents and errors relative to the frozen limits](reach.png)

## Fixed current across angle

The [r9 subspace](../m01-r9/README.md) used 30 modes from ticks 35–36.
Hold A/B/C/D at 34.2/54.1/66.0/0.1 A. Each tick is π/624 mechanical radians.
The two misses below still cleared the linkage gate. At tick 39.5 even the
torque sign changed. Error watts are instantaneous equivalents at 18,961.8 rpm.

| Tick | Predicted / FE N·m | Torque error W | Max Δψ mWb·turn | Decision |
| ---: | ---: | ---: | ---: | --- |
| 34.5 | 9.167 / 9.083 | 166.63 | 0.00059 | Pass |
| 35.4 | 9.215 / 9.215 | 0.92 | 0.00033 | Pass |
| 36.5 | 9.192 / 9.249 | 113.58 | 0.00061 | Pass |
| 37.5 | 8.445 / 9.127 | 1,354.70 | 0.00965 | Miss |
| 39.5 | −0.727 / 8.502 | 18,326.48 | 0.11986 | Miss |

## New currents at tick 35.6

At [27, 45, 73, 8] A, torque error was 2.28 W and maximum linkage error
0.01896 mWb·turn. At [14, 24, 134, 80] A both limits failed at 4,810.96 W and
7.592 mWb·turn. The latter is a static stress probe. It establishes no actual
switched peak. Both used the same original geometry and nonlinear materials.

## Implications for cost

A naive repeat of six snapshots per two ticks would take 624 fields per pitch.
At r9's 89.19 s per six including setup, separate repeats would exceed 9,000 s
even before high-current enrichment. Shared setup could reduce that estimate.
Test wider, sparser supports on saved fields before spending this budget.

## Reproduction

[Prediction commit](https://github.com/yusnimawl/srm-forge/commit/2301e8e392659c572aa5b8070c6c39ffbbc58177)
preceded all seven solves. Private preparation used 23.62 of 120 s and the
[serial run](status.json) used 102.31 of 300 s with [peak RSS](receipt.json)
697,624 KiB. All seven comparisons now become regressions.

The original commands were `taskset -c 8-15 python -m examples.converter.r10.plan`
and `taskset -c 8-15 python -m examples.converter.r10.run`. The one-shot guard
is spent. Rebuild the table and chart without the original nodal snapshots.
88 focused tests, Ruff and the engine digest passed locally.

```bash
python -m examples.converter.r10.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

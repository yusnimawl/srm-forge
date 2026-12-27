# M01-r24 · All six checks on the actual startup path pass

**The largest phase linkage error was 0.001693 mWb·turn and the largest
torque error was equivalent to 5.085 W.** This supports the [r23 startup
fragment](../m01-r23/README.md) through 225 µs. The first partial duty
command remains unapplied. No settled shaft or device verdict follows.

[Measurements](occupied.csv) · [Cost scenarios](cost.json) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Frozen states](../../../../../examples/converter/r24/plan.json)

## Where the approximation was tested

| Event | Time, µs | Maximum phase error, mWb·turn | Torque error × speed, W |
| --- | ---: | ---: | ---: |
| B peak | 125.200 | 0.000047 | 0.019 |
| B conducting | 171.750 | 0.000167 | 3.523 |
| B blocked | 171.800 | 0.000161 | 5.085 |
| D peak | 202.150 | 0.001693 | 3.881 |
| Largest current displacement | 206.850 | 0.001028 | 0.806 |
| C peak and endpoint | 225.000 | 0.000045 | 0.033 |

All six current vectors come from the 50 ns trace before decimation.
The two near extinction give B linkage discrepancies equivalent to less
than 0.086 ns at 297 V after one local correction holding C and D linkage
fixed. This sensitivity omits motion and previous trajectory error.

## Can this approach fit the case budget?

The calibration spans 13 intervals in 56.95 ticks. At that density a
pitch takes 48 intervals. Assume one anchor and one check per interval.
The median field time after worker startup was 9.40 s across 46 samples
from r17 and r19–r22. This estimates about 903 s per independent path.

The last eleven encoder-based firing windows give 8–11 distinct histories
at a given tick across the four offsets and 64 pitches. These histories
omit duty and feedback. They do not establish how many magnetic paths
are needed. Several could share coverage, or a single one could need more.

Eight independent paths would take about 7,220 s for static fields alone.
The remaining case allowance is at most 7,385 s. The 4,725,296 minimum
time steps, startup, mesh refinement and sensitivity runs also cost time.
Test coverage reuse before committing to repeated full paths. M02 excluded.

## Verification

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/896513e5356fa3dd30bf41b7f673fa01dd8c83f8)
pinned `taskset -c 8-15 python -m examples.converter.r24.run`.
[69.96 of 165 s](status.json), 72.28 s including startup, [701,880 KiB peak RSS](receipt.json).
112 focused tests, Ruff and engine digest passed. All nine CI jobs passed
on each r17–r23 head. Rebuild from compact records with the commands below.

```bash
python -m examples.converter.r24.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

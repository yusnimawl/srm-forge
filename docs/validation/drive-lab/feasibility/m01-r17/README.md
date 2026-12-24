# M01-r17 · Local errors grow with current displacement

**Both angular spacings passed 12 of 15 fresh comparisons.** They missed
the same three linkage checks. All torque checks passed, including the
three samples around 59 A. A narrower angular interval alone cannot repair
this current dependence. Settled shaft and device performance remain open.

[Scores](reach.csv) · [Manifest](manifest.json) · [Ordered attempts](ledger.json) · [Predictions](../../../../../examples/converter/r17/plan.json)

![Absolute linkage error at signed flux perturbations of A and B](reach.png)

## What the perturbations mean

Use the [local coupled model](../m01-r11/README.md) around [34.2, 54.1, 66,
0.1] A. Apply a linkage displacement equal to 293 V times a signed duration
to one active phase. Invert the conducting tangent with D opened. These
synthetic inputs measure the model's reach. They are not observed gate errors.

| Static displacement | Passes per model | Maximum phase error, 2 / 5 ticks, mWb·turn |
| --- | ---: | ---: |
| ±5 µs | 4/4 | 0.093 / 0.102 |
| ±12.5 µs | 4/4 | 0.629 / 0.625 |
| ±25 µs | 1/4 | 3.413 / 3.406 |
| B at 58.99, 59.00, 59.01 A | 3/3 | 0.490 / 0.447 |

The 25 µs misses were A in both directions and B negative. Worst torque
error across all comparisons was equivalent to 127.17 W or less.
Full and conducting minimum eigenvalues exceeded 193 µH. Both models
share the lower anchor at tick 34.5 and use the same 15 reference fields.

## Cost and coverage

A provisional pitch with 5-tick cells needs 42 anchors on one current path.
One check per cell doubles that to 84 fields. At this batch's 13.72 s mean,
one such path costs about 1,152 s. At 2 ticks the corresponding cost is
about 2,853 s. Both estimates exclude settling and magnetic refinement.

At most 7,849 s of the 9,000 s case allowance remained after this run.
The samples span ticks 35.11–35.965 only. They establish neither the needed
number of paths nor accuracy across a whole cell. Measure actual current
excursions through first extinction before committing to further coverage.
M02 stays excluded.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/c09be8a53d2e212bc081de7110daa02879f28d30)
preceded `taskset -c 8-15 python -m examples.converter.r17.run`.
[205.75 of 390 s](status.json), 207.98 s including startup, [707,848 KiB peak RSS](receipt.json).
No retries. All 101 focused tests, Ruff and engine digest passed. CI passed
all nine jobs per revision from r7 through r16.

```bash
python -m examples.converter.r17.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

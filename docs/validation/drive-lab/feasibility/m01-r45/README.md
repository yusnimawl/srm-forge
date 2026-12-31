# M01-r45 · Three paths still miss fourth-path currents

**The best stored-energy segment estimate meets both magnetic
limits at 60 of 73 states.** Seven exceed the linkage limit and six
lack a guarded prediction. Even matching the encoder history leaves
large current differences. No settled power or device result.

[All scores](scores.csv) · [State comparisons](transfer.csv) · [Clock test](history.csv) · [Cost scenarios](groups.csv) · [Manifest](manifest.json)

![Fourth path errors](transfer.png)

## Adding the third path

Use the [r43 centers](../m01-r43/README.md) and fit the first pitch of
[r44](../m01-r44/README.md) through 1,897.95 µs. Score later fields
from 1,902.90 to 2,401.45 µs only where all three angular ranges overlap.
These fields were already opened. Use them for diagnosis only.

Choose the closest current segment with an interior projection before
looking at the answer. Its identity or availability changes four times.
Such selection cannot guarantee continuous energy. Also test a smooth
blend of local quadratic potentials weighted by inverse fourth power
of distance. Differentiate weights too, including in the magnetic matrix.

| Method | Within limits, two paths | Within limits, three paths |
| --- | ---: | ---: |
| Coenergy segment | 23 | 49 |
| Stored energy segment | 26 | 60 |
| Coenergy blend | 45 | 44 |
| Stored energy blend | 53 | 55 |

Stored energy uses linkage coordinates and joint inversion. The segment
test here starts inversion at the nearest linearization. The earlier
r44 diagnostics started on the linkage chord. No outlying estimate
enters a trajectory. Keep 1 mWb·turn and 250 W as simultaneous limits.

## Can similar clocks share field data?

Two pitches earlier, 40 of 73 firing histories matched the last eleven
sample masks and next mask. Sample age differed by 4.752 µs. Distances
to that smooth center ran from 2.55 to 13.65 A, above the 1.27 A radius.
Extending the local quadratic solely as a diagnostic misses at 10 of 40.

All 256 pitch phases differ in the four-offset check. The closest
are 102.05 ns apart. At one offset exact carrier recurrence takes
94,809 pitches. Apply the [r42 grouping](../m01-r42/README.md) to
all 6,912 sections, assuming perfect sharing within each group.

| Sample age span | Equivalent pitches | Estimated field seconds |
| ---: | ---: | ---: |
| Exact | 256.0 | 123,419 |
| 1 µs | 46.6 | 22,469 |
| 5 µs | 14.6 | 7,024 |
| Whole carrier | 10.0 | 4,803 |

Use the [measured placement and check rate](../m01-r41/cost.csv).
These scenarios omit joins, prior coverage, replay, startup and
refinements. They are neither lower bounds nor a proof of reuse.
The 5,304 s remaining cannot fund even the 5 µs scenario as priced.

## Next check

Test whether fitting the angular and four current derivatives jointly
can predict across paths without abrupt segment changes. Use saved
fields only. No further pulses or M02.

## Reproduce

173 focused tests, Ruff and engine digest passed. No solver dispatch.

```bash
python -m examples.converter.r45.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

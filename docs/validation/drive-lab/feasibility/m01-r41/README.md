# M01-r41 · The two saved paths cannot cover the carrier histories

**210 of 256 later pitch windows rule out both whole-path choices.**
Even treating 20 µs sections independently leaves 574 exclusions.
The remaining sections are unproven. These are necessary conditions
for using the saved paths. No replay, shaft or device verdict follows.

[Exclusions](sections.csv) · [Individual paths](translation.csv) · [Cost](cost.csv) · [Manifest](manifest.json)

![Fraction of the tested time ruled out by voltage constraints](coverage.png)

## Which histories fit?

Use one pitch beginning at 825 µs and repeat at shifts 3 through 66
for offsets 0, ¼, ½ and ¾ of a carrier period. Preserve running phase.
Test the [first](../m01-r35/README.md) and [second](../m01-r39/README.md)
current centers at matching mechanical angles on the 50 ns grid.

| Independent section | Sections excluded | Time excluded | Field cost if addressed separately |
| --- | ---: | ---: | ---: |
| 527.376 µs pitch | 210 of 256 | 82.03% | 101,242 s |
| 50 µs | 693 of 2,816 | 25.67% | 31,676 s |
| 20 µs | 574 of 6,912 | 8.50% | 10,495 s |

The centers stay at least 14.29 A apart. Project the cubic difference
on its midpoint direction and bound the four Bernstein coefficients
in each common interval. Two 1.27 A neighborhoods cannot meet there.
A continuous current cannot jump between them inside an interval.

## Voltage test

Enclose each phase linkage by its center value plus or minus 1.27 A
times the corresponding incremental row norm. Enclose the resistance
drop from the two endpoint current intervals. Relax the step whenever
either endpoint could be blocked. Both original windows pass this test.

After the sampled command delay, a disabled conducting leg returns
at −297 V once the fall delay expires. An enabled lower switch gives
at least −2 V after the rise delay. A guaranteed high pulse gives
293 V. Otherwise permit the full possible range.

Use the largest possible ADC sample and zero integrator to bound duty
from below. Require the pulse to persist through the turn-on delay.
Accumulate allowed linkage increments and check every starting
interval against every later one. A positive gap above 1 nWb·turn
excludes the section for that model.

## Cost is conditional

Use 149 placements per 1.1 ms and one independent check per placement.
The measured mean pair cost after setup was 6.749 s in r31, r32, r37
and r39. Even the shortest scenario exceeds the roughly 5,876 s left
before this analysis. This estimate excludes time integration.

The table assumes no sharing of **new** data. Section tests also
ignore the cost of joining them. Next assess whether repeated gaps
can share new fields before spending the remaining budget. Keep
the original limits and command. M02 stays excluded.

## Verify

154 focused tests, Ruff and engine digest passed. Reproduce the
saved-data analysis on one CPU thread per library.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m examples.converter.r41.coverage
python -m examples.converter.r41.sections
python -m examples.converter.r41.cost
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

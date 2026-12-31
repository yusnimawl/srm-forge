# M01-r42 · Similar clock histories could reduce field requests

**At 1 µs sample age span, 574 excluded sections fall into 109 groups.**
Pricing one section per group gives 1,993 s of field work. This
assumes perfect reuse within each group and no cost to connect
them. It does not establish either assumption.

[Group counts](groups.csv) · [Voltage test](schedule.csv) · [Manifest](manifest.json)

![Sensitivity of the group count to the sample age span](groups.png)

## Matching clocks

Group the [r41 exclusions](../m01-r41/README.md) by angular section,
the last eleven encoder firing masks and the next mask. Within each
group, cover sorted sample ages starting at the earliest uncovered
age. Never wrap across a new sample.

| Age span, µs | Groups | Field cost scenario, s |
| ---: | ---: | ---: |
| 0 | 574 | 10,495 |
| 0.5 | 202 | 3,693 |
| 1 | 109 | 1,993 |
| 2 | 62 | 1,134 |
| 5 | 39 | 713 |
| 50 | 30 | 548 |

## Check against the controller

Bound ADC error by half a count. Bound PI memory between zero and its
largest possible update since the last reset. Apply the 600 ns rise
and 200 ns fall delays to guaranteed and possible switch commands.
Allow unknown controller state at the start of each translated path.

Only 19 of 256 full windows for the first center and 27 for the second
survive this screen. These are candidates only. The test does not
show that the same phase currents or stored energy recur.

## What would make sharing useful?

The two existing current neighborhoods stay at least 14.29 A apart.
Test whether one coenergy surface can connect them without a
nonpositive response or an accuracy failure. Keep the drive guard
unchanged. No new waveform, rating or M02.

## Verify

163 focused tests, Ruff and engine digest passed. Use the public records.

```bash
python -m examples.converter.r42.schedule
python -m examples.converter.r42.report
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

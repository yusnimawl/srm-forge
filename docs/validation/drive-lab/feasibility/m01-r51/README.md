# M01-r51 · Applied duty lags by 8.545° mechanical

The [512 crossings](timing.csv) in the two saved windows pair with
all 512 request, latch and effective commutation events. At 18,961.8 rpm
the 50 µs latch delay accounts for 5.68854° mechanical. The mean delay
to the sampled request adds 2.85652°. Neither is a shaft-power estimate.

| Transition | Mean applied lag | Mean gate lag |
| --- | ---: | ---: |
| Enable | 8.51175° | 8.58002° |
| Disable | 8.57837° | 8.60113° |
| Both | 8.54506° | 8.59057° |

## Interpretation

The average enabled window moves from 17.50°–48.17° to about
26.01°–56.75° phase-local mechanical. Multiply lag by six for
electrical degrees. A fixed 8.55° correction would center the delay
distribution but leave the event-to-event sampling error.

## Evidence

Recompute the ideal edges from speed, pitch and ABCD phase offsets.
The encoder floor postpones two requests one sample. Check all 2,760
latched values including the r40 boundary. Exclude 1,118 PWM chop
edges. [Summary and source hashes](timing.json) · [Manifest](manifest.json)

## Next diagnostic

Keep the frozen r50 case. Screen separate control strategies on
saved currents only. No new trajectories, offsets, extended windows or
M02. Limit this diagnostic stage to 7,200 additional seconds within
180,000 s and retain the 1.27 A guard.

## Registered solver comparison

[Six matched pairs](../../../../../examples/converter/r51/controls.json)
cover six blocks. Compare baseline, exact-pattern symbolic reuse
including scatter indices, then reuse plus fused P1 assembly. Rotate
order, preserve cold starts, numeric refactorization and independent checks.

Allow 36 static solves or 600 s. Stop on any limit, changed iteration
count, mesh mismatch, or failed reference check. This benchmarks known
controls and does not qualify new magnetic states. Use CVXOPT 1.3.3
on the guarded host only. Five timing and algebra tests passed locally.

```bash
python -c "from examples.converter.r51.timing import BASE, audit; audit(BASE/'m01-r51')"
python -m pytest -q tests/app/test_m01_timing_r51.py tests/app/test_m01_static_r51.py
taskset -c 8-15 python -m examples.converter.r51.benchmark
```

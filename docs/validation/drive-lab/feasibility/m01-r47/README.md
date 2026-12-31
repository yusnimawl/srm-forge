# M01-r47 · Half-carrier startup passes local checks, longer windows threaten the budget

**All 69 independent field comparisons passed.** At 50 ns the first
600 µs averaged 6,970.06 W converted. Settled adjusted shaft power,
device peak and RMS, winding density, pack and thermal limits remain
unresolved. No broad run or M02 was started.

[Cluster analysis](cluster.md) · [Field checks](checks.csv) · [Grid results](grid.csv) · [Measured costs](forecast.csv) · [Window costs](windows.csv) · [Clock coverage](clocks.csv) · [Manifest](manifest.json)

## Owner decision

**Hold broad execution.** With reuse, the loaded estimate is 152,513 s
for 32-pitch windows. It reaches 194,928 s at 42. The stress estimate
crosses 180,000 s at 34. The 0.6 ms pilot cannot show how many pitches
settling takes. The uncertainty does not fit the ceiling.

I recommend keeping the cumulative ceiling and authorizing one
zero-offset convergence trial up to 45,000 additional seconds within
it, with no commitment to the other offsets. Measure two successive
32-pitch windows if the guards permit, then reprice. No new permit
exists. The alternative is to retain this checkpoint.

![Cumulative cost with startup credit](cost.png)

## What failed near 2 ms

At 2,018 and 2,025 µs the [prior zero-offset comparison](cluster.md)
overpredicts phase A linkage by 1.199 and 1.189 mWb·turn. The direct
torque estimators agree within 0.7 W equivalent. Gates remain 3300.
The nearest trained current centers are 11.20 and 10.86 A away.

The 2,025 µs duty change applies the previous request. The new off
command waits until 2,075 µs. The observations implicate inadequate
current coverage. They do not identify a gate error. These states
remain outside 1.27 A. No rejected model enters the half-offset run.

## The independently checked block

Keep H-7.0 at 295 V loaded, 18,961.8 rpm, 20 kHz and the archived
125.29 A command. Shift only the PWM carrier by 25 µs. The original
sample rule gives the first ADC at zero and the first latch at 50 µs.
The spinning machine stays unexcited through the 600 ns turn-on delay.

Place 69 nonlinear linked-field states using the production C gates,
coupled inversion and sampled feedback. Freeze a displaced prediction
inside each energized interval before any reference solve. Solve from
zero at those new angles and currents. The reference uses the same
1,248-division mesh, so the test measures interpolation accuracy.

Worst linkage error was 0.01180 mWb·turn. Worst torque error times
speed was 95.93 W. The full-matrix interpolation bound was 471.07 µH.
All comparisons cleared the original limits before any dense replay.
[Predictions](frozen.json) · [Ledger](ledger.json) · [Gate commands](gates.json)

![Half-carrier current samples and field checks](offset.png)

## Replay

| Step | Worst timing | Maximum distance | Peak phase | Converted startup | Balance after latch |
| --- | ---: | ---: | ---: | ---: | ---: |
| [200 ns](result-200.json) | 193.30 ns, failed | 0.723 A | 51.697 A | 6,967.87 W | −0.00937 W |
| [100 ns](result-100.json) | 93.30 ns | 0.748 A | 51.694 A | 6,969.18 W | −0.00240 W |
| [50 ns](result-50.json) | 45.38 ns | 0.743 A | 51.696 A | 6,970.06 W | −0.00053 W |

The 100 and 50 ns grids agree within 0.88 W, 0.003 A peak and
0.004 A RMS. The 200 ns timing failure excludes that grid from ratings.
Startup power includes the initial zero interval. Energy balance uses
the 550 µs from first latch. No comparison to the [34,858.21 W
ideal-limiter shaft estimate](../m01-r8/reference.json) is valid yet.

## Cost and recovery

| Component | Measured seconds |
| --- | ---: |
| Worker setup, bridge, zero prefix and mesh before first reservation | 16.35 |
| 69 direct placements | 205.43 |
| 69 independent field checks | 218.29 |
| Successful three-grid replay including trace writes | 11.08 |
| Lost first 200 ns attempt through worker shutdown | 1.88 |
| Other process startup, reconstruction, freeze and bookkeeping | 5.12 |
| Total including recovery | 458.16 |

The [first worker](status.json) reported a generic placement failure.
The ledger shows all 138 fields saved. Serialization of a variable-size
conducting matrix failed after the coarse replay. Preserve the original
failure and pad the local trace arrays using an explicit active mask.
The [recovery](replay.json) took 13.46 s wall time including setup.

Original run 444.70 s wall, 622,328 KiB peak RSS. Recovery peak
249,640 KiB. No fields repeated. The failed coarse solve alone could
not be timed separately from shutdown. Charge 3,718.70 + 458.16 =
4,176.86 s cumulatively, leaving 175,823.14 s. Raw traces remain local.

## Forecast and remaining risk

Assume four warm-up pitches per offset, two successive windows per
offset and a worker restart every four pitches. Budget a failed coarse
attempt per block and two complete three-grid replays. Reserve 1,000
additional field pairs for local checks, repairs and magnetic refinement.
These are planning assumptions. No convergence criterion changed.

Use the pilot pace of 6.14 s per pair separately. The loaded scenario
uses 152 pairs per 1,050 µs and pooled mean times from r31, r32, r37,
r39, r44 and r47. Stress uses the sum of the two empirical 90th
percentiles. These scenarios are neither confidence bounds nor guarantees.

| Pitches per window | Pilot pace | Loaded mean | Stress |
| --- | ---: | ---: | ---: |
| 32 | 126,113 s | 152,513 s | 173,575 s |
| 33 | 129,578 s | 156,756 s | 178,417 s |
| 34 | 133,043 s | 160,999 s | 183,259 s |
| 42 | 160,784 s | 194,928 s | 221,978 s |

[Window costs](windows.csv) credit both replayed prefixes and even
the r44 placement time if all those fields can be reused. The
[original 33-pitch estimate](forecast.csv) before these credits
was 159,210 s loaded and 181,151 s under stress.

All 32-pitch windows cover all 20 clock bins. Successive starts slip
23.965 µs and the net enabled sample count changes by up to six.
At 42 pitches the slip falls to 0.204 µs and the count changes by
at most one. These counts cannot establish a 50 W power agreement.
42 pitches is a sensitivity case, not a required window length.

Even removing all 1,000 reserve pairs leaves 188,339 s at 42 pitches
at loaded rates. Separately, repeating the [r33](../m01-r33/README.md)
stop and r34–35 recovery once per three comparable blocks would cost
8,960 s at 32 pitches. The additive column assumes reserve already
spent elsewhere. Newer interpolation may reduce repair frequency.

## Verify without new field solves

[Registration](https://github.com/yusnimawl/srm-forge/commit/0afe7397cfb2b8816b7f265f567ffd6f06631d6e)
pinned `taskset -c 8-15 python -m examples.converter.r47.run`.
[Recovery](https://github.com/yusnimawl/srm-forge/commit/7455be94fad0b03c1c6447c2084fb71cfab91e0c)
pinned `taskset -c 8-15 python -m examples.converter.r47_retry`.
Both permits are spent. The production engine is unchanged.

185 focused tests, Ruff and engine digest passed. The private trace
audit independently integrated terminal work, RMS and peaks and
checked matrix padding and support. Public checks use compact records.

```bash
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m examples.converter.r47.cluster
python -m examples.converter.r47_report
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

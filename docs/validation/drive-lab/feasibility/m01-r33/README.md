# M01-r33 · The 100 ns replay stops on magnetic coverage

**Reject the proposed step at 628.1 µs.** The current displacement
was 1.272256 A against a registered 1.27 A radius. The 200 ns run
finished with a timing failure. The 50 ns run never started.
Shaft and device verdicts remain unresolved.

[Rejected state and matrices](rejected.json) · [Feedback](feedback.csv) · [Manifest](manifest.json) · [Guard](../../../../../examples/converter/r33/plan.json)

## Which check failed

The rejected A–D displacement was [−0.06188, +0.07007, −0.11378,
+1.26370] A. D dominates shortly after turn-on. All four pivots
exceeded 527 µH and the largest circuit residual was below 7 × 10⁻¹⁸
Wb·turn. The rejected state was never accepted as field evidence.

| Grid | Progress from 275 µs | Finding |
| --- | --- | --- |
| [200 ns](result-200.json) | Through 825 µs | Worst effective edge 197.46 ns late |
| 100 ns | Stopped at proposed 628.1 µs | Outside local coverage |
| 50 ns | Unattempted | Earlier guard stopped the batch |

## What the coarse replay tells us

Four of 44 phase ADC readings differed from [r31](../m01-r31/README.md).
Only D at 775 µs changed the next request, by 0.001704 duty.
That change would first apply at 825 µs. The A notch requested during
the 425 µs period lasted 49.50 ns and produced no effective edge.

The coarse replay converted 5.9034 J in 550 µs, about 10.73 kW.
This is a transient electromagnetic estimate on a grid that missed
timing. Next add targeted field support near D turn-on and check
fresh angles with the unchanged guard. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/ed1bb881243769e2f339c182177a781c65a12765)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r33.run`.
[5.61 of 60 s](receipt.json), 6.46 s including startup, 217,360 KiB
peak RSS. 136 focused tests, Ruff and engine digest passed.

Reconstruct the rejected step and compare the ADC histories offline.

```bash
python -m examples.converter.r33.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

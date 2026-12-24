# M01-r7 · Retain the full grid for validation

**All eight spatial comparisons passed.** The 1,248-division full mesh differed
from the finer grid by at most 29.84 W instantaneous torque-equivalent and
0.04329 mWb·turn across these four controls. The screening mesh consumes up
to 190.18 W of the 250 W allowance against full, leaving little room for a fit.

[Results and timing](spatial.csv) · [Ordered ledger](ledger.json) · [Manifest](manifest.json) · [Registration](../../../../../examples/converter/r7/README.md)

## Matched controls

The values below use the same four-phase currents and mechanical angle on each
mesh. Differences are signed torque differences times 18,961.8 × π/30 rad/s.
No current was commanded by a bridge. The first two references are from r4.
The high-load references come from the archived 52-position coupled stroke.

| Tick and state | Full N·m | Full − screen W | Full − fine W | Screen − fine W |
| --- | ---: | ---: | ---: | ---: |
| 42 turn-on | 0.32056 | −9.15 | +3.12 | +12.28 |
| 131 extinction | −8.52628 | +177.26 | +6.94 | −170.32 |
| 112 maximum loaded torque | 23.02709 | −140.91 | −29.84 | +111.07 |
| 164 lowest loaded tangent eigenvalue | 16.78333 | −190.18 | −19.86 | +170.31 |

## Cost and limits

Screening used 48,963 nodes and 888 divisions, full 94,231 and 1,248,
fine 161,436 and 2,496 with 0.75 length scale. After mesh startup, the three
loaded solves took 6.23–6.65 s each on screen and 28.99–31.51 s on fine.
No combination of these costs supports a fresh solve at every switching step.

All full and conducting matrices cleared 1 µH and symmetry within 10⁻¹¹ H.
The largest full-to-screen phase difference was 0.10589 mWb·turn against 1.
The check files use ½ iᵀψ as a linear diagnostic only. Their delta_j values
cannot measure nonlinear coenergy error because the old fields lack coenergy.

## Next discrimination

Keep the full grid as reference. Test sparse energy reconstruction on the archived
coupled states before buying more samples. These four mesh comparisons give no
global accuracy guarantee. The [r6 patch](../m01-r6/README.md) remains local.
Switched shaft and device limits remain open. No bridge run or M02.

## Reproduction

[Commit before fields](https://github.com/yusnimawl/srm-forge/commit/e062723f07c766ef8438e498f144f1ae946fa8b9)
pinned all inputs. [Eight reservations](status.json) used 172.44 of 480 s with
[peak RSS](receipt.json) 1,038,048 KiB. The spent command was
`taskset -c 8-15 python -m examples.converter.r7.run`. No retries.

The following use saved fields. 82 focused tests, Ruff and the engine digest passed.

```bash
python -m examples.converter.r7.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

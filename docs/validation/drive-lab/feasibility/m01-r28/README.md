# M01-r28 · Field samples through the first partial duty

**Nine nonlinear fields converged.** During 6.15 µs of freewheeling
D fell from 45.91 to 41.77 A. A rose from 11.67 to 15.16 A.
These coarse placements provide calibration for one command.
The intervening waveform and settled M01 decision remain open.

[Field table](placement.csv) · [Gate voltages](gates.json) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Registration](../../../../../examples/converter/r28/plan.json)

![Coarse current samples through D freewheel](placement.png)

## Circuit and field

Start with [r23](../m01-r23/result-50.json) at 225 µs, including signed
mutual flux on blocked phases. Use [r24](../m01-r24/end.json) only as
the initial Newton guess. Replay all prior ADC decisions and C gates.
The 175 µs sample commands D at 88.4324% from 225 to 275 µs.

| Time in µs | Effective change | Candidate phase voltage |
| ---: | --- | ---: |
| 225.20 | C return | −297 V |
| 225.60 | A excitation | +293 V |
| 247.35 | D freewheel | −2 V |
| 253.50 | D excitation | +293 V |

Sample effective gates every 50 ns. Split constant-voltage segments
at 7.25 µs or less here. Apply the [r27](../m01-r27/README.md) joint
inversion with trapezoidal resistance. For an open diode, actual linkage
can exceed the target. B remained blocked at every placement.

## Limits

Minimum full incremental eigenvalue 539.06 µH or higher. Relative
field residual below 2 × 10⁻⁹. Torque from Arkkio and virtual work
differed by less than 0.00023 N·m at each placement. Both use the
same mesh. The lines on the plot only connect discrete samples.

Next freeze interpolation predictions and check displaced currents
at new angles before accepting any intervening steps. Closed-loop
settling, convergence, device and loss accounting remain open.
The fixed command, geometry, 295 V and 20 kHz remain unchanged. No M02.

## Verification

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/50dcc83dc87ca8775e584d844b40672b7203f9f1)
pinned `taskset -c 8-15 python -m examples.converter.r28.run`.
[49.42 of 125 s](status.json), 51.44 s including startup, [541,428 KiB peak RSS](receipt.json).
Private CVXOPT 1.3.3 and seed basis. Cumulative case charge 1,847.25 s.

126 focused tests, Ruff and engine digest passed. Rebuild the table
and plot from public records without dispatching the field solver.

```bash
python -m examples.converter.r28.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

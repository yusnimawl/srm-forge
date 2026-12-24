# M01-r16 · Two nonlinear corrections fail loaded operation

**Both corrections passed 23 early startup probes but failed all 52 loaded
states and all 10 displaced checks.** The model still lacks nonlinear coupling.
Do not use either correction to compute switched shaft power or device limits.
All comparisons use opened fields. No new trajectory, FE or M02.

[All 255 scores](scores.csv) · [Self response](coefficients.json) · [Manifest](manifest.json) · [Plan](../../../../../examples/converter/r16/plan.json)

## Maximum errors by group

| Saved group | Current coupling, mWb·turn / W | Flux coupling, mWb·turn / W | Passes each |
| --- | ---: | ---: | ---: |
| r13 initial command | 0.178 / 12.8 | 0.226 / 18.4 | 12/12 |
| r15 symmetry and commutation | 0.687 / 35.0 | 0.787 / 51.7 | 11/11 |
| r1 interrupted trajectory controls | 11.309 / 5,467 | 13.455 / 776 | 0/3 |
| r10 displaced current and angle | 10.418 / 4,430 | 14.605 / 4,180 | 0/7 |
| Archived ideal loaded stroke | 26.237 / 13,620 | 23.461 / 15,485 | 0/52 |

The 250 W limit applies to instantaneous torque error times speed. The two
maxima in a cell can occur at different states. The 1 mWb·turn linkage limit
covers all four phases. At load even the smaller peak phase error exceeded
that limit by a factor of 23. The linear response reached 231.25 mWb·turn.

## What changed

Integrate the original nonlinear self linkage from zero after periodic cubic
interpolation in angle and natural cubic interpolation in current. Discard
the old loaded corrections. Add ½ fᵀ M f with M the signed off-diagonal
part of the [r15 tangent](../m01-r15/README.md).

Use either phase current or self linkage divided by zero-current self
inductance for f. Derive torque, linkage and the full differential matrix
from the same coenergy. Synthetic derivatives and zero checks passed.
Positive matrices alone did not guarantee predictive accuracy.

## What next

Measure the reach of a trajectory-specific nonlinear potential with field
values and slopes. Compare the field density needed for calibration and
independent holdouts against the remaining case time. Keep high-current
switching gated. The archived ideal stroke is a stress test, not a prediction
of the actual current path.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/7d276d135450a3fcd90c9636d654e09f522144f1)
preceded `timeout 30 taskset -c 8-15 python -m examples.converter.r16.extract`
on the private hash-checked r1 table. Wall time 2.12 s, [215,660 KiB peak RSS](receipt.json).
The following use public coefficients. 99 focused tests, Ruff and engine digest passed.

```bash
python -m examples.converter.r16.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

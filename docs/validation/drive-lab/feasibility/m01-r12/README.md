# M01-r12 · Zero-centered response passes three turn-on regressions

**Maximum phase error was 0.1051 mWb·turn and torque error equivalent was
22.13 W or less.** All three comparisons share tick 42. They support testing
fresh angles at low current. The provisional model remains ineligible for
switched operation. Neither shaft nor device performance was assessed.

[Turn-on CSV](turn-on.csv) · [Interval bounds](bounds.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Plan](../../../../../examples/converter/r12/README.md)

## Fixed-angle checks

| B/C/D currents in A with A open | Model / FE torque N·m | Maximum phase error mWb·turn | Error W |
| --- | ---: | ---: | ---: |
| 0.6 / 6 / 11 | 0.20142 / 0.20567 | 0.06880 | 8.44 |
| 1 / 9 / 17 | 0.44970 / 0.46084 | 0.10503 | 22.12 |
| 0.8 / 7.5 / 14 | 0.31327 / 0.32056 | 0.09213 | 14.47 |

These are two r2 calibrations and one opened r4 control. All four linkage
components enter each comparison. A zero phase current permits induced linkage.
The 250 W test converts instantaneous torque error at the fixed speed.
This linearization has no demonstrated high-current range.

## Why zero matters

At zero the full four-phase incremental matrix H comes directly from field
sensitivities. Its angular derivative is the negative virtual rotation derivative
of band stiffness projected onto those sensitivities, scaled by the squared
turns ratio. End inductance contributes to H and is independent of angle.

Use cubic Hermite interpolation for H and coenergy ½ iᵀH i. The same potential
gives linkage H i and torque ½ iᵀH′ i. The cubic matrix Bézier controls bound
the minimum above 538.59 µH throughout ticks 20–54. The patch vanishes at
zero excitation. There is no full-pitch or time-domain claim.

## Scope and replay

[Registered before calibration](https://github.com/yusnimawl/srm-forge/commit/f6b8da746a3c53e618059de5db949b38e302a549).
All 11 zero fields completed in 41.26 of 240 s with [peak RSS](receipt.json)
709,980 KiB. The spent command was `taskset -c 8-15 python -m examples.converter.r12.run`.
Next freeze fresh probes covering first actuation and growing current.

The following reproduce the angular patch and scores without private nodal fields.
91 focused tests, Ruff and the unchanged engine digest passed.

```bash
python -m examples.converter.r12.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

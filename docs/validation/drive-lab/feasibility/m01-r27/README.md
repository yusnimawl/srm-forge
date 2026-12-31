# M01-r27 · Recover current from flux at five known fields

**All five recoveries passed.** The maximum phase current error was
7.10 × 10⁻¹² A. All conducting sets agreed, including B just before
and after extinction. These are same-mesh controls with constructed
targets. They establish neither switching times nor shaft output.

[Current and flux errors](inverse.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Registration](../../../../../examples/converter/r27/plan.json)

## What was solved

Each target equals the saved linkage plus half the step resistance
term R Δt i / 2. Subtract 14.85 µWb·turn on every open phase to
test a finite blocking margin. This represents 297 V over 50 ns.
Only the target, angle and series term enter the magnetic inversion.

At each Newton iterate solve for current using the core linkage and
positive end inductance plus the series term. An open diode carries
zero current when the core linkage already meets or exceeds the target.
Solve the resulting coupled tangent by a low-rank update on active coils.

| State | Conducting | Maximum error in A | Newton steps |
| --- | --- | ---: | ---: |
| Startup peak D | CD | 2.90e-12 | 11 |
| B returning | BCD | 1.35e-13 | 11 |
| B blocked | CD | 7.12e-13 | 11 |
| Loaded A4 | ABC | 7.10e-12 | 12 |
| High | ABCD | 2.07e-12 | 12 |

The largest linkage error was 1.24 × 10⁻¹⁶ Wb·turn or less.
The separate current-driven postcheck at the saved currents used
the recovered field as its initial guess. All six field quantities
also agreed with the archived controls. Raw basis arrays stay local.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/a56dcb507cd2a0455c8ce40db97969489d970f60)
pinned `taskset -c 8-15 python -m examples.converter.r27.run`.
[33.24 of 165 s](status.json), 35.48 s including startup, 616,580 KiB
peak RSS. Same optional CVXOPT 1.3.3 environment as [r26](../m01-r26/README.md).

123 focused tests, Ruff and engine digest passed. Rebuild without FE.
Next use actual gate voltages for direct field placement through the
first fractional duty. Time integration and independent field checks
remain open. No M02.

```bash
python -m examples.converter.r27.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

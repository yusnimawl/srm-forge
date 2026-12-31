# M01-r18 · Phase B returns 21.65 mJ during first commutation

**At 50 ns the pilot brackets the first zero crossing between 170.400 and
170.450 µs.** B still has 1.085 mWb·turn of induced linkage when its current
first reaches zero. Phase D reaches 50.829 A. This is a provisional startup
result at carrier offset zero, with no settled power or device verdict.

[Event CSV](event.csv) · [Manifest](manifest.json) · [Receipt](receipt.json) · [Guards](../../../../../examples/converter/r18/plan.json)

## Time resolution

| Step | Last positive / first zero, µs | B returned, mJ | Residual, W |
| --- | ---: | ---: | ---: |
| [200 ns](result-200.json) | 170.400 / 170.600 | 21.652644 | −0.01449 |
| [100 ns](result-100.json) | 170.400 / 170.500 | 21.652607 | −0.00371 |
| [50 ns](result-50.json) | 170.400 / 170.450 | 21.652588 | −0.00097 |

The first zero sample moves by 150 ns across all grids, exceeding the
100 ns timing criterion. The two finer grids differ by 50 ns. Brackets
overlap but the coarse event is unresolved. Use within-step extinction
timing for acceptance. No time-step result bounds the magnetic error.

## Where the energy went

Restore the [r14 endpoint](../m01-r14/README.md) at 120.6 µs including
saved samples, pending request and gate timing. Both B switches turn off
at 125.2 µs. B returns current through both diodes as C and D draw from
the stiff bus. A stays blocked. The pilot stops at 180.6 µs.

At 50 ns gross input was 838.826 mJ. Subtract B's 21.653 mJ return and
5.834 mJ of assumed path loss for 811.340 mJ terminal work. That splits
into 8.497 mJ winding heat, 692.565 mJ extra stored energy and 110.278 mJ
converted work over this 60 µs extension. Pack and switching losses are open.

## Scope of the result

All steps stayed within 0.414 A of the [r15 selection curve](../m01-r15/README.md)
against a 0.5 A guard. This measures distance from static probes. It does
not bound the inverse current error. Check the actual extinction and end
states with fresh nonlinear fields before extending magnetic coverage.

At 175 µs the controller requests 88.26% duty on D, due at 225 µs beyond
this pilot. Full nonlinear coverage, other carrier phases, settled windows,
losses and uncertainty remain open. No 30 kW, 170 A, 100 A RMS, 20 A/mm²,
pack or thermal verdict. M02 remains excluded.

## Reproduce

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/eae74cfdbb8e01af93a328adac22440388c0160b)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r18.run`.
Wall time 3.31 s with 204,692 KiB peak RSS including startup. The following
verify the compact evidence. All 102 focused tests, Ruff and engine digest passed.

```bash
python -m examples.converter.r18.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

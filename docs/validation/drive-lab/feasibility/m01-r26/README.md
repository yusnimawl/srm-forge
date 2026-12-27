# M01-r26 · Same field answers with a 3.21× median speedup

**All five controls passed.** The four comparisons after setup took a
median 3.77 s with symmetric assembly and CHOLMOD versus 12.10 s with
the historical UMFPACK path. This improves the field budget. It does
not validate a new current path or establish switched shaft power.

[Timings and errors](factor.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Registration](../../../../../examples/converter/r26/plan.json)

## Matched field controls

| Control | Original s | Symmetric s | Newton steps, both |
| --- | ---: | ---: | ---: |
| Displaced startup | 8.67 | 18.50 including setup | 11 |
| D peak | 8.15 | 2.28 | 10 |
| A4 | 11.38 | 3.51 | 14 |
| B5 | 12.81 | 4.03 | 16 |
| High current | 14.35 | 4.65 | 20 |

Check identical mesh hashes, currents and angles. Exclude the first row
from the median because only the new run includes mesh startup there.
All comparisons start Newton from zero. Historical timings include field
capture and may differ in host load. No repeated timing trials.

## Why the solver costs less

Assemble the same linear triangular elements directly into six symmetric
entries. Retain the sparse symbolic factorization for each mesh during
Newton and solve the four sensitivity loads together. Keep the original
Newton tolerances, material laws, scaling and field postprocessing.

Maximum differences were below 5.1 × 10⁻¹⁷ Wb·turn, 3.1 × 10⁻¹⁵ H and
3.0 × 10⁻¹³ N·m for Arkkio torque. Virtual work differed by less than
8.4 × 10⁻¹¹ N·m. Both energy differences were below 2.7 × 10⁻¹⁵ J.
These are algebra checks in the same discretization.

## Budget and scope

At 3.77 s per field the [eight-path scenario](../m01-r24/README.md)
would take about 2,895 s for fields before startup and refinements.
The actual path count remains open. Next check direct flux-constrained
field placement for the commanded pulses. M02 remains excluded.

This experiment affects only the isolated M01 scripts. The adapter runs
only with an explicit registration and pinned source and package version.
The production engine and caches are unchanged. No deployment.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/71c8e1c6d5c60803bf32c32d2f72ed4db995c787)
pinned `taskset -c 8-15 python -m examples.converter.r26.run`.
[32.99 of 165 s](status.json), 35.22 s including startup, [608,312 KiB peak RSS](receipt.json).
The optional CVXOPT 1.3.3 wheel was installed only in a private run folder.

116 focused tests with CVXOPT, Ruff and engine digest passed. The small
factorization test skips if CVXOPT is absent. Rebuild the comparisons
without the optional package or an FE run.

```bash
python -m examples.converter.r26.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

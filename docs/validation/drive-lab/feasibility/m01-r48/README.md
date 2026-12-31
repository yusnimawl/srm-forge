# M01-r48 · Both finer grids cross the phase A error cluster

At zero carrier offset, direct field support and **152 independent
checks** extend valid local replay to 2,425 µs. The 200 ns grid
missed two notches and stops here. The two successive 32-pitch
measurements and settled shaft and device verdicts remain open.

[Field scores](checks.csv) · [Frozen probes](frozen.json) · [Direct checks](validation.json) · [Cluster currents](cluster.json) · [Manifest](manifest.json)

## Reuse and validation

Resume each grid from [r40](../m01-r40/README.md), reusing all
[r44 placements](../m01-r44/README.md). Independently solve displaced
midpoints from zero on the same mesh. Worst errors were 0.01910
mWb·turn and 127.98 W equivalent. Keep the 1.27 A gate.

| Grid | Distance at 2,018 µs | At 2,025 µs | Maximum | Worst timing | Converted W over 1,375–2,425 µs |
| --- | ---: | ---: | ---: | ---: | ---: |
| [100 ns](result-100.json) | 0.1087 A | 0.1111 A | 0.4348 A | 95.53 ns | 10,116.13 |
| [50 ns](result-50.json) | 0.0394 A | 0.0391 A | 0.4317 A | 48.65 ns | 10,115.95 |

## Recovery

[Attempt 1](attempt-1.json) stopped at the [old high-duty check](rejected-200.json).
The new continuous edge calculation verifies stable levels on both sides
of each crest and agrees with the old check where applicable. Test
69.97% duty against the compiled converter on all grids.

[Attempt 2](attempt-2.json) exposed [missing effective edges](rejected-clock-200.json)
at 1,800 and 2,200 µs. The 343 and 331 ns notches each have one
sample on a 200 ns grid. The fall delay cancels both. Preserve the
rejection. [Attempt 3](attempt-3.json) verifies both finer grids.

## Trial budget

Charge 559.26, 21.65 and 34.38 s, leaving 44,384.71 s of the 45,000 s
zero-offset trial. Each attempt records the registered commit and plan
hash. Runner paths and dense caches stay local. The remaining offsets
and M02 are excluded. Continue only through pitch 68.

## Reproduce

203 focused tests, Ruff and engine digest passed. Production engine unchanged.
The guarded command was `taskset -c 8-15 python -m examples.converter.r48.run`.
Check published records without spending a permit.

```bash
python -m examples.converter.r48_audit
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

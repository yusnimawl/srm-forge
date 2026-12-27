# M01-r38 · One startup pitch does not predict the next

**No direct or nearest symmetry prediction passed both error
screens at any of 72 states.** Even choosing the most favorable
transformation using the answers gives only three passes. Neither
transfer nor uniform thinning is eligible for switched use.

[Transfer errors](transfer.csv) · [Omitted fields](omitted.csv) · [Manifest](manifest.json)

![Current displacement and error divided by the limit](transfer.png)

## Transfer between paths

Use the corrected [r35 potential](../m01-r35/README.md) and opened
[r37 fields](../m01-r37/README.md). Test the static quadratic expression
off its local path strictly as an error diagnostic. No trajectory step
uses these values. The 1.27 A guard stays in place.

| Choice | Inside radius | Within both screens | Median distance |
| --- | ---: | ---: | ---: |
| Same angle one pitch earlier | 0/72 | 0/72 | 21.32 A |
| Nearest transformed currents | 0/72 | 0/72 | 21.20 A |
| Best after seeing the answers | 0/72 | 3/72 | 26.68 A |

Map both coil groups with the alternating polarity signs. Try eight
stator rotations with and without reflection. Reverse the torque sign
on reflection and undo the phase map on linkage. Score the larger
fraction of 1 mWb·turn and 250 W torque equivalent. No new FE.

## Can fewer samples cover one path?

Rebuild on each path separately. Keep both endpoints plus every
second or third placement and score the omitted states. The table
counts the magnetic screens separately from the current radius.
These opened fields can identify risks, not validate a new model.

| Source and stride | Retained | Inside radius | Magnetic screens | Worst torque error × speed |
| --- | ---: | ---: | ---: | ---: |
| r31 every second | 38 | 32/36 | 35/36 | 264 W |
| r37 every second | 38 | 31/37 | 36/37 | 251 W |
| r31 every third | 26 | 39/48 | 37/48 | 487 W |
| r37 every third | 26 | 37/49 | 38/49 | 508 W |

## Implication

Preserve field support around transitions. Check the new path on
independent displaced currents before a dense replay across the old
failure. A separate representation of carrier history is needed
to assess long-window feasibility. No shaft verdict or M02.

## Rebuild

145 focused tests, Ruff and the engine digest passed. These commands
use public inputs only and do not dispatch the solver.

```bash
python -m examples.converter.r38.transfer
python -m examples.converter.r38.sparsity
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

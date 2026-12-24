# M01-r23 · Corrected bridge startup reaches 225 µs

**Phase B extinguishes at 171.755 µs, 1.320 µs later than in the earlier
model.** The actual shift agrees closely with the 1.33 µs sensitivity
estimate in [r19](../m01-r19/README.md). Peak D is 53.696 A. Less than
half a rotor pitch is covered. The 30 kW and device verdicts remain open.

[Three-grid CSV](startup.csv) · [Manifest](manifest.json) · [Receipt](receipt.json) · [Guard](../../../../../examples/converter/r23/plan.json)

![Startup after first conduction, with B turn-off and extinction marked](startup.png)

## What changed

Start at zero current, spinning at 18,961.8 rpm on 295 V with zero carrier
offset. Use the [revised coupled model](../m01-r22/README.md) and actual
20 kHz samples. Jointly invert linkage with a blocked diode inequality.
Locate B extinction within the last conducting step.

| Step | Extinction, µs | Peak D, A | D RMS, A | Balance, W |
| --- | ---: | ---: | ---: | ---: |
| [200 ns](result-200.json) | 171.754746 | 53.695933 | 31.611818 | −0.008070 |
| [100 ns](result-100.json) | 171.754746 | 53.695946 | 31.611831 | −0.002052 |
| [50 ns](result-50.json) | 171.754746 | 53.695956 | 31.611834 | −0.000494 |

The three roots agree within 0.001 ns within this approximation. The
largest current distance from the moving center was 0.757 A, within 2 A.
This is numerical agreement. The observed 1.320 µs magnetic sensitivity
exceeds 100 ns and requires independent checks along the occupied path.

## First return and next duty

The plot starts after turn-on at 75.6 µs. A stays open. Dashed lines mark
B turn-off at 125.2 µs and extinction. The RMS interval includes initial
off-time. At 175 µs D measures 49.059 A, yielding an 88.43% request due
at 225 µs. The simulation ends just before that new command takes effect.

At 50 ns the bus supplied 1.88232 J gross and received 0.02162 J. Assumed
path losses were 0.01291 J. Of 1.84780 J terminal work, 0.02024 J went
to winding heat, 1.23080 J into storage and 0.59676 J to conversion. No
settled shaft rating follows. Switching energy and downstream losses remain open.

## What remains

Check actual extrema, first extinction and the cost of extending coverage
over the sampled command history. Later switching, other offsets, settling,
magnetic refinement, device, pack and thermal limits remain open.
Keep the ideal 34.858 kW baseline separate. M02 excluded.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/b5f565ea3956f558979d4c8c2ba17f365f524234)
pinned `timeout 60 taskset -c 8-15 python -m examples.converter.r23.run`.
Wall time 5.14 s of 60 s with 217,200 KiB peak RSS. The following check
the compact records. 111 focused tests, Ruff and engine digest passed.

```bash
python -m examples.converter.r23.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

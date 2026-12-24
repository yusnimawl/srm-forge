# M01-r14 · First 45 µs of conduction agree across three time steps

**The first pulse stayed inside the startup guard.** Peak phase D current
was 23.852 A. At 120.6 µs the pilot stopped as planned, before commutation.
This covers only carrier offset zero. There is no settled power or device
verdict. The ideal 34.858 kW remains a separate baseline.

[Summary CSV](pulse.csv) · [Manifest](manifest.json) · [Receipt](receipt.json) · [Guard](../../../../../examples/converter/r14/plan.json)

## Sampled command and bridge

At 295 V and 18,961.8 rpm the first two 20 kHz center samples saw zero
current. The first requested B, C and D fully on at 25 µs. One period later
the request reached the bridge. Assumed blanking plus rise took 600 ns.
The second sample requested C and D only, due after this pilot ends.

| Step | First effective edge | Peak B / C / D, A | D RMS, A | Residual over conduction, W |
| --- | ---: | ---: | ---: | ---: |
| [200 ns](result-200.json) | 75.6 µs | 2.943 / 7.284 / 23.852 | 8.260 | −0.006606 |
| [100 ns](result-100.json) | 75.6 µs | 2.943 / 7.284 / 23.852 | 8.260 | −0.001670 |
| [50 ns](result-50.json) | 75.6 µs | 2.943 / 7.284 / 23.852 | 8.260 | −0.000400 |

Across resolutions the largest peak spread was below 0.000001 A and RMS
spread below 0.000042 A including initial off time. Both active switches
per conducting phase carried phase current. A stayed open with induced
linkage reaching 0.430 mWb·turn at the endpoint. No diode return yet.

At 50 ns the bus supplied 239.235 mJ. Assumed path drops took 1.622 mJ,
winding resistance 0.832 mJ and field storage 224.046 mJ. Converted work
was 12.735 mJ. Both work estimates use the same linearized field.
No switching energy, steel loss, drag or shaft rating follows.

## Coverage and limits

The [static checks](../m01-r13/README.md) sample the first command. Current
differed from the zero-resistance forecast by at most 0.083 A against a
0.15 A guard. The all-off bridge gave zero edges over a pitch at 100 and
50 ns. Zero magnetic equilibrium there is analytic. Full-pitch inversion
and nonlinear coverage remain open.

Next test the cost and accuracy of extending the model through commutation
and loaded operation. The 30 kW shaft, 170 A peak, provisional 100 A switch
RMS, 20 A/mm² phase RMS, source, thermal and uncertainty checks remain open.
M02 stays excluded.

## Reproduce

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/0eb903600321ee7fff033ee100cee1fe5c0110f5)
pinned the sources. The spent command was
`timeout 60 taskset -c 8-15 python -m examples.converter.r14.run`.
Wall time was 3.26 s including startup with 203,032 KiB peak RSS.

Verify the compact records with the following commands. Raw traces stay
local. All 95 focused tests, Ruff and the unchanged engine digest passed.

```bash
python -m examples.converter.r14.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

# M01-r19 · First extinction is sensitive to magnetic error

**All four pilot states passed. The first later forecast failed at 189 µs.**
The 50 ns trajectory ended at 180.6 µs. Keep switching beyond that point
gated. Neither the present model nor the nonlinear self correction passed
all five later static comparisons. Power and device limits remain unresolved.

[Field CSV](checks.csv) · [Event CSV](events.csv) · [Manifest](manifest.json) · [Ledger](ledger.json) · [Predictions](../../../../../examples/converter/r19/plan.json)

## Numerical timing and magnetic uncertainty

The [r18 first zero samples](../m01-r18/README.md) span 150 ns. Within
each last interval, solve the C and D equations with B exactly zero.
Find when the B residual vanishes with A still blocked. All three roots
agree within 0.001 ns at 170.43475 µs. This corrects the sampling error only.

At 170.45 µs the model overestimates B linkage by 0.372 mWb·turn.
One FE tangent update holding C and D linkage fixed gives 0.395 mWb·turn,
equivalent to 1.33 µs at 297 V. This scale exceeds 100 ns. It cannot predict
a time shift without motion, winding voltage and the preceding current history.

## Fresh static references

| State | Startup model, mWb·turn / W | Nonlinear self correction, mWb·turn / W |
| --- | ---: | ---: |
| Worst of four actual pilot samples | 0.8954 / 93.09 | 0.6854 / 32.46 |
| Forecast at 189 µs | 1.0385 / 76.76 | 0.8312 / 69.77 |
| Forecast at 198 µs | 1.2041 / 40.79 | 1.0057 / 18.28 |
| Forecast at 225 µs | 5.7432 / 8,970.82 | 1.3821 / 125.77 |

Errors are maximum absolute phase linkage and torque difference times speed.
Forecasts use the last C and D linkages plus 293 V less the endpoint copper
drop, at fixed speed. Both methods predict at identical currents. No gate
was advanced beyond the previous pilot. These values give no shaft margin.

## Next test

Use coupled coenergy, linkage, mixed derivatives and incremental matrices
along the sampled current path. Check angular interpolation and the open B
residual on withheld points. Preserve the failed forecasts. Settlement,
losses, current and thermal checks remain open. M02 stays excluded.

## Reproduce

[Registration](https://github.com/yusnimawl/srm-forge/commit/2955f7e6da2e823eb5adcce7c568e7a10b6cd377)
pinned `taskset -c 8-15 python -m examples.converter.r19.run`.
[94.08 of 240 s](status.json), 96.33 s including startup, [708,112 KiB peak RSS](receipt.json).
104 focused tests, Ruff and engine digest passed. Public replay uses no FE.

```bash
python -m examples.converter.r19.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

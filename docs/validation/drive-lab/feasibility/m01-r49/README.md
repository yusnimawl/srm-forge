# M01-r49 · First 32 pitches average 9.798 kW converted

Zero offset only. After four initial pitches, the [first window](window-1.json)
falls 20.20 kW below the shaft threshold even before shaft deductions.
Wait for the second window and numerical checks before judging settling.

[Energy and torque](power.csv) · [Each switch and diode](devices.csv) · [Manifest](manifest.json)

## From pitch 4 to 36

| Step | Torque power | Flux power less stored energy change | Maximum delay error |
| --- | ---: | ---: | ---: |
| 100 ns | 9,799.86 W | 9,799.86 W | 99.91 ns |
| 50 ns | 9,798.00 W | 9,798.00 W | 49.77 ns |

At 50 ns the highest switch peak was 68.39 A and highest RMS was
28.65 A. Count off-time in each denominator and use the entire
phase current for each conducting device. The two winding paths
are downstream of the bridge. Device losses here are conduction only.

## Recovery

The guard exhausted file descriptors because the queue reader left
connections open. Close each read immediately, including on a queue
stop. Restore only the interrupted 50 ns grid after checking hashes.
Retry failed warm field starts once from zero at unchanged currents
or flux targets. Preserve the original failed records.

The 100 ns grid requested 1.286 A displacement at 6,268.9 µs as C
approached zero. Reject the proposal. Insert a direct field inside
the cell, preserve neighboring coefficients, test both halves with
fresh fields and replay. Keep the 1.27 A limit throughout.

## Scope

17 blocks through 19.225 ms. The ledger charges 17,292.46 s to the
trial through attempt 8, including the interrupted runs. Continue
only to the second window under both time ceilings. Other offsets
and M02 remain unqueued.

## Verification

206 focused checks, Ruff and digest passed. Rebuild the tables from
the published record. Exact window integration requires the local
traces. The guarded worker is [r48.run](../../../../../examples/converter/r48/run.py).

```bash
python -m examples.converter.r49.report
python -m pytest -q tests/app/test_m01_records_r49.py
```

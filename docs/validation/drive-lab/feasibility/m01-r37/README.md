# M01-r37 · Direct fields cross the old stop, but one pitch cannot cover the next

**At 1,144.1 µs the full incremental minimum was 452.70 µH.** All
75 fields converged. None of 72 points overlapping the preceding pitch
fell within its 1.27 A current radius. Median displacement was 21.32 A.
This blocks direct reuse of that local model.

[Fields](placement.csv) · [Commands](commands.csv) · [Pitch distances](transfer.csv) · [Ledger](ledger.json) · [Manifest](manifest.json) · [Registration](../../../../../examples/converter/r37/plan.json)

![Direct field samples and torque](placement.png)

## The historical failure

At [the original stop time](n1144100.json) A–D carried 17.82, 28.12,
59.07 and 0 A. Arkkio torque was 9.796 N·m. These are the new coarse
feedback path’s currents. The old trajectory failed at different currents.
A successful field here does not validate the old model.

## Coverage and cost

Reconstruct the C bridge from the [50 ns history](../m01-r36/result-50.json).
Sample feedback every 50 µs through 1,375 µs. Place coupled fields
at gate edges, at most 10 µs apart, plus the original stop time.
Minimum incremental eigenvalue across samples exceeded 403.64 µH.

For each new angle subtract one mechanical rotor pitch. Compare current
with the previous model center only inside its angular domain. Do not
evaluate switched torque outside the guard. The largest sampled phase
current was 60.49 A. Sampled torque spanned −1.84 to 9.99 N·m.

At this cost even 64 independent placements of 550 µs would take
over 16,700 s, before validation or additional offsets. About 6,177 s
remain. Next use saved fields to test transfer between current paths.
The shaft and device decisions remain open. No M02.

## Verify

[Pre-run commit](https://github.com/yusnimawl/srm-forge/commit/2b37c1ba8f4bda610c975fdd846a66ea49aa88a2)
pinned `taskset -c 8-15 python -m examples.converter.r37.run`.
[259.80 of 485 s](status.json), 261.84 s including startup,
[543,804 KiB peak RSS](receipt.json). Same [r26](../m01-r26/README.md) solver.

143 focused tests, Ruff and engine digest passed. Rebuild without a solver.

```bash
python -m examples.converter.r37.rebuild
python -m pytest -q -m "not slow" tests/app/test_m01*.py tests/app/test_phase_audit.py tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

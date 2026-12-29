# HIL timing observer · compile only

The existing R8 connections are owner-reported. No active hardware test is authorized pending confirmed isolation.
The installed ID remains 3aff69f9. Recovery artifacts remain untouched. Earlier builds may need matching original sources.
Clean and cache-bearing fixtures now both hash to 5aaf218d. Real source changes still invalidate a match.
The separate observer build is fcd3754a. Both PlatformIO targets compiled. No upload command is present in the observer builder.

## Encoder compare

The [portable scheduler](../../../../../examples/converter/observer/compare.c) quantizes the r54 angle compensation at 1,024 counts.
At 18,961.8 rpm this is 323,615 edges/s within the 400,000 limit. At 4,096 it is 1,294,459 and remains disallowed on this emulator.
The host SIL comparison covers two revolutions and all 48 transitions per revolution. Adjacent events can be two counts or 6.18 µs apart.
The count spacing is 3.09 µs. The observer rejects a late count, reverse motion or an incomplete revolution.

## Timing instrumentation

The [STM32 observer](../../../../../examples/converter/observer/timing.c) uses TIM4 CC3 with no output pin or bridge writes.
The index starts the schedule. The observer records compare entry, count, execution cycles and trigger-to-controller entry after DMA.
The [build script](../../../../../examples/converter/observer/compile.py) adds Teensy GPT2 encoder deadline and gate ISR stamps in an isolated copy.
See [RM0468](https://www.st.com/resource/en/reference_manual/dm00603761.pdf) for the timer registers. Both boards need a common reference before measuring cross-board latency.

## Protection and limits

The host model tests per-phase freewheel at 125.29 A, release at 124.29 A, invalid sensing and a latched stop at 170 A.
No power-stage trip is wired or exercised. The software latch at the absolute device ceiling provides no hardware delay margin.
Actual ADC acquisition, ISR worst case, output jitter and clamp overshoot remain unmeasured. The observer sees sampled timing only.
Stock outputs still follow the sampled R8 controller. [Resolver, ADC and latency evidence](../m01-r54/hil-source.md) remains separate.

## Reproduction

Use the existing pinned PlatformIO runtime with local packages, a new ignored destination and the repository virtual environment.
The builder stages only tracked HIL sources, applies the instrumentation there and invokes a single compilation worker.

```bash
PYTHONPATH=tests/sil:src python -m examples.converter.observer.compile runs/observer-build --runtime hil/.runtime
python -m pytest -q tests/hil/test_compare_observer.py tests/sil/test_hil_firmware_identity.py
```

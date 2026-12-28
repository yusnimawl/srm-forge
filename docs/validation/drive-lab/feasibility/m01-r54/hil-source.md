# H-7.0 control timing and HIL feasibility

**The checked-in HIL cannot run the proposed 4,096-count asynchronous current-clamp schedule.**
At 18,961.8 rpm, 1,024 counts/rev clears the emulator rate check. Its stock controller still reads position in the sampled ISR and preloads duty.
This is a source audit against `2888a8b`. Historical results below use the old 1,000 rpm bench case. Both boards returned 0x3aff69f9 in a passive identity check. Physical wiring and isolation remain unverified. [Pilot proposal](../m01-r53/README.md#proposed-next-coupled-experiment-pending-owner-approval) · [Bench results](../../../../r8b-hil-results.md#re-run-sensed-value-age-jitter-and-the-ripple-median-2026-10-24)

## At 18,961.8 rpm, 295 V loaded and 20 kHz

The frozen four-phase 8/6 point turns at 316.03 rev/s. One revolution takes 3,164.26 µs and each 60° rotor pitch takes 527.38 µs, or 10.55 nominal supervisor periods. [Frozen point](../m01-r46/README.md) · [Pulse and timing audit](../m01-r53/README.md#timing-and-available-voltage)

| Decoded counts/rev | A/B edges/s | Edge spacing | Mechanical angle/count | Electrical angle/count | Speed at 400,000 edges/s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4,096 | 1,294,459 | 0.773 µs | 0.08789° | 0.52734° | 5,859 rpm |
| 1,024 | 323,615 | 3.090 µs | 0.35156° | 2.10938° | 23,438 rpm |

Compute edges/s as `CPR × rpm / 60` and mechanical degrees/count as `360 / CPR`. CPR is already ×4 decoded. Multiply mechanical angle by six for electrical angle. The nominal edge-rate ceiling permits at most 1,265 counts/rev here. The 1,024-count rate is 80.9% of the guard and averages 1.94 edges per 6 µs step. The host and fixed-speed firmware enforce the guard. Passing it supplies no target-rate timing measurement. [Host guard](../../../../../src/srmsil/hil/config.py) · [Emulator guard](../../../../../hil/emulator/encoder.cpp)

| Timing interval | Rotation, mechanical | Significance |
| --- | ---: | --- |
| 50 µs | 5.68854° | Nominal ADC sample to PWM compare activation. A crossing can add nearly another period before its first sample. |
| 6 µs | 0.68262° | Emulator plant/output update. Current peaks within a step can escape the capture. |
| 12 µs | 1.36525° | Two-step offset in the emulator's encoder schedule. |
| 1.545 µs | 0.17578° | Half a count at 1,024 CPR, assuming centered quantization. |
| 0.386 µs | 0.04395° | Half a count at 4,096 CPR, assuming centered quantization. |

The angle rate is 0.1137708° mechanical/µs. A 1 µs loss of excitation costs 0.295 mWb·turn of gross terminal-voltage integral at 295 V. With the modeled 2 V switch drops, 269.55 µs at +293 V supplies 78.98 mWb·turn versus 78.52 required on average. The 0.455 mWb·turn average margin equals about 1.55 µs at +293 V. Phase D needs 79.10 mWb·turn. The margin is a screen on the saved trajectory. [Voltage budget](../m01-r53/README.md#timing-and-available-voltage)

## Acquisition and ISR timing

| Path | Source capability and evidence |
| --- | --- |
| Emulated AD7606 | TIM1 underflow triggers a 150 ns CONVST pulse. The Teensy latches its latest output frame and times BUSY with hardware. BUSY falling starts the STM32 SPI1 DMA read of four 16-bit currents and four voltages. At nominal 12.5 MHz, 128 bits take 10.24 µs, in addition to 4.15 µs nominal conversion and software overhead. The bench recorded 17.0–17.1 µs trigger to ISR after the BUSY change. An earlier pattern test found 25 MHz usable on those wires and 50 MHz had errors. [Sense driver](../../../../../hil/controller/sense_ad7606.c) · [Wire checks](../../../../r8b-hil-results.md#wired-bench-continued-2026-10-22) · [Hardware BUSY](../../../../r8b-hil-results.md#step-1c-ad7606-convst-and-busy-in-hardware-2026-10-23) |
| Internal ADC | TIM1 TRGO2 starts two 16-bit ADCs at 50 MHz, with 8.5 acquisition cycles per rank and DMA. A/B sample together, then C/D. External DACs provide the analog values. This route has no voltage channels or recorded wired timing. [Internal driver](../../../../../hil/controller/sense_internal.c) · [Bench status](../../../../r8b-hil-results.md#step-5-internal-current-sensing) |
| Controller instrumentation | Completion of all selected DMA sources calls the priority-3 controller ISR. DWT reports trigger-to-entry mean, execution mean and max, and overrun count. `LIVE_CTRL.sample_us` is the mean acquisition-to-entry observable. The host health summary omits this field and the firmware exposes no per-sample acquisition maximum. Three consecutive unfinished or hung triggers stop the rig. The 1,000 rpm reference PWM controller recorded 5.29–5.31 µs mean and 5.90–5.91 µs max execution. [Scheduler](../../../../../hil/controller/srm_hal_stm32.c) · [Protocol](../../../../../hil/common/hil_proto.h) · [Health aggregation](../../../../../src/srmsil/hil/session.py) · [Bench repeat](../../../../r8b-hil-results.md#re-run-sensed-value-age-jitter-and-the-ripple-median-2026-10-24) |
| Sample to gate | TIM1/TIM8 run at 200 MHz nominal, center-aligned with ARR 5,000 at 20 kHz. Both `set_switches` and `set_pwm` write preloaded compares. The next update applies the request after `1 / (isr_hz × measured clock ratio)`; partial-duty switching edges then follow the carrier. Accepted ISR rates are carrier divided by odd integers, so a faster independent controller or ADC clock requires a change. [Timer setup](../../../../../hil/controller/pwm_ahb.c) · [Matching model](../../../../../src/srmsil/hil/compare.py) |
| Clock and plant timing | Controller clock derives from ST-LINK's nominal 8 MHz output. Teensy timestamps CONVST, or SAMPLE in internal ADC plus resolver mode, to measure the rate ratio per live window. Internal ADC plus encoder exposes neither trigger. Historical ratios of 1.01015–1.014672 imply 49.50–49.28 µs actual for a nominal 50 µs period. The source builds the Teensy at 912 MHz and updates the plant every 6 µs. Prior PWM step maxima were 5.03–5.14 µs at 1,000 rpm. New encoder interrupt load and step margin are unmeasured. [Clock setup](../../../../../hil/controller/main.c) · [Trigger measurement](../../../../../hil/emulator/outputs.cpp) · [Clock bench](../../../../r8b-hil-results.md#trigger-rate-clock-measurement-2026-10-22-teensy-41-at-1008-mhz-boards-wired) · [Build](../../../../../hil/platformio.ini) |

## Commutation, resolver and instrumentation

- TIM4 reads unfiltered A/B ×4 and the Z interrupt zeros the count. The first index establishes absolute mechanical phase. The controller reads the count inside its ISR. The Teensy schedules interpolated edges on 24 MHz GPT2, with 41.7 ns tick granularity and a two-step offset. Edges are emitted by the GPT2 interrupt, so tick granularity does not bound output jitter. Missed compares and queue overflow invalidate the run. [Controller encoder](../../../../../hil/controller/pos_encoder.c) · [Edge scheduler](../../../../../hil/emulator/encoder.cpp)
- The Teensy timestamps a GPIO snapshot on each serviced gate interrupt, then averages gate voltage over each 6 µs plant step. Current feedback and capture samples have the plant's step resolution. `latency_us` measures last observed gate edge to completion of the output stage. `edge_jitter_ns` uses phase A rising-period variation and computes `sqrt(var) / f × 10^9` for variance in cycles². No raw position-to-gate or comparator-to-gate latency histogram is available from those fields. [Gate input](../../../../../hil/emulator/gates.cpp) · [Statistics](../../../../../hil/emulator/step.cpp)
- The emulated AD2S1210 latches sampled digital angle. STM32 SAMPLE falls, then starts a 24-bit SPI3 read after 2 µs. At one resolver pole pair, 316.03 electrical rev/s is within the modeled 10-, 12- and 14-bit velocity ranges (2,500, 1,000 and 500 rev/s) and exceeds the 16-bit range (125 rev/s). Two pole pairs exceed the 14-bit range as well. The emulator synthesizes angle and clips velocity. Real tracking and fault behavior remain unverified. The resolver still feeds the sample chain and `both` still runs the encoder guard. [Resolver emulator](../../../../../hil/emulator/ad2s1210_slave.cpp) · [Resolver driver](../../../../../hil/controller/pos_ad2s1210.c) · [Bench at 1,000 rpm](../../../../r8b-hil-results.md#step-4-ad2s1210-ad7606--ad2s1210-hysteresis)
- The wiring record specifies USB-powered boards with common grounds and 3.3 V logic, eight gate inputs, A/B/Z, current SPI, resolver SPI and RUN/READY. It specifies 330 Ω series on the shared ADC/DAC SCK and a high-impedance Nucleo SCK pin in DAC mode. Historical bench faults included open encoder and resolver wires. The 295 V bus is a plant/configuration value in this rig. [Pin and ground map](../../../../r8b-hil-wiring.md) · [Wire faults](../../../../r8b-hil-results.md#wired-bench-continued-2026-10-22)

## Protection and what a future run could establish

- The proposed 125.29 A threshold with 1 A hysteresis selectively freewheels a phase inside its pulse. The repo exposes sampled current and a separate global READY/RUN interlock. Timer setup has no comparator/BKIN route or angle-to-gate hardware compare. Historical READY-to-all-low was 0.232–0.252 µs from a software READY write to a Teensy gate interrupt. This timing excludes sensing, threshold detection, propagation through any physical power stage, and phase-selective re-enable. [Clamp assumptions](../m01-r53/methods.md#timing-assumptions) · [Gate driver](../../../../../hil/controller/pwm_ahb.c) · [Interlock timing](../../../../r8b-hil-results.md#wired-bench-continued-2026-10-22)
- The arithmetic gap from 125.29 A to the 170 A device peak limit is 44.71 A before tolerance. For a bound with rising slope `S` in A/µs and worst late threshold error `E` in A, require `S × total_delay ≤ 44.71 − E`. Fence the slope over the actual switching trajectory using `di/dt = (v − Ri − ω ∂λ/∂θ) / (∂λ/∂i)` for a single-phase map, or the coupled flux Jacobian when phases interact. The ideal flat-clamped trace supplies no bound. Even at zero threshold error a 100 µs sampled wait plus latch would allow only 0.447 A/µs before device propagation. The 1.27 A replay guard is numerical and does not set hardware allowance. [Device requirement](../m01/README.md#decision-at-the-review-hold) · [Numerical guard](../m01-r50/README.md) · [Replay limits](../m01-r53/methods.md#timing-assumptions)
- A 1,024-count timing comparison needs a matched build and independent edge timestamps at the target rate. A faithful hardware replay of the proposed schedule needs an angle-triggered gate event path, angle input at the required rate, and a measured phase-selective current clamp. A separate fast protection path would need its own threshold, propagation and worst-case peak evidence. The current bench can answer controller and I/O timing questions with emulated signals. [Firmware match](../../../../../src/srmsil/hil/session.py) · [Wiring](../../../../r8b-hil-wiring.md)
- Stock HIL uses one 180 × 192 float32 current/torque map per pitch with translated phase lookups and 6 µs steps. Its buffered records hold 8,192 samples, or 49.152 ms. The matched SIL adjusts clock, ADC scaling and sensed-value age (uniform 6 µs span inferred from mean output latency). Its reference tolerances are 3% mean torque, 3% RMS current and 5 points median ripple. Those checks use a common table model and do not verify coupled magnetic fields, fine-grid switched waveforms, or 295 V shaft power and thermal performance. [Tables](../../../../../src/srmsil/tables.py) · [Emulator plant](../../../../../hil/emulator/step.cpp) · [Capture and matching](../../../../../src/srmsil/hil/compare.py) · [Capture limit](../../../../../src/srmsil/hil/session.py)

## What the connected hardware established

USB exposed one Teensy serial device (16c0:0483) and one ST-LINK V3 (0483:374e).
Both answered HELLO with the same ID and AD7606 plus encoder settings. MCP4922x2 is configured but unused in AD7606 mode.
A two-second [idle capture](identity.json) returned 147 controller windows, zero emulator windows and two bad controller frames.
The zero ISR and sample fields are idle values. They supply no timing measurements.

The original checkout reproduces 3aff69f9 with the analytic motor, hysteresis controller and default scenario and modes.
The clean worktree gives 5aaf218d. The [hash walk](../../../../../src/srmsil/hil/build.py) includes ignored Python cache files under hil/scripts.
Matching IDs support identification only. Existing ELF, BIN and HEX files were copied and byte-checked locally. Their hashes do not prove flash contents.
Physical isolation and continuity were unconfirmed. No CONFIG, START, reset, upload or firmware change was sent.

## Matched evidence available

The [prior Linux test with 3aff69f9](../../../../r8b-hil-results.md#packet-loss-on-a-linux-host-2026-11-03) at 1,000 rpm and 1 N·m records matched HIL versus SIL differences of −0.26% torque, −0.29% RMS current and −0.02 ripple points.
ISR mean/max were 4.54/5.25 µs and plant mean/max 2.77/4.57 µs. The 6.75 µs figure measures the emulator feedback path.
This is historical summary evidence. A new matched run needs verified isolation and wiring. The existing build cannot validate H-7.0 compare timing.
For a future 1,024-count test, capture encoder, trigger, ISR entry/exit, compare and gate timestamps on one timebase. Match SIL to measured clocks, sample age and quantization.

## Protection remains untested

No pilot phase reached the trip. Synthetic [delay tests](../../../../../tests/app/test_m01_compare_r54.py) exercise the modeled trip and release.
At 50 ns resolution the largest observed rising slope was 0.825 A/µs, far below the trip in current.
A hypothetical sustained slope of that size would add 0.165 A in 200 ns or 41.3 A in 50 µs. Neither bounds hardware overshoot.
[ST AN4277](https://www.st.com/resource/en/application_note/an4277-using-stm32-device-pwm-shut-down-features-for-motor-control-and-digital-power-conversion-stmicroelectronics.pdf) describes timer break shutdown. Phase selection, sensor delay and recovery still need independent proof. [Resolver tracking](https://www.analog.com/en/products/ad2s1210.html) depends on resolution and clock.

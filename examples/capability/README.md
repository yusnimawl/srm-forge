# Local bike feasibility study

Use the archived maps, the original development environment and an isolated checkout of this branch.
The workflow reads the main checkout's job queue in read-only mode. It never rebuilds missing maps.
Output, caches and a pause flag live under the directory passed to `--out`. Use a fresh path for
new input files or a changed evaluator. Keep one writer per study.

## Commands on the LattePanda

The shell below starts in the service checkout. The first command that runs finite elements is
`study screen`, for the two imported rotors' elastic checks. The coupled drive cases require a
separate explicit list. Check disk, queue, CPU temperature and memory before starting.

```bash
source .venv/bin/activate
export BASE="$PWD"
cd runs/lattepanda-capability
export OUT="$PWD/runs/map1"
export PYTHONPATH="$PWD:$PWD/src"
study() { python -m examples.capability --base "$BASE" --out "$OUT" "$@"; }
study screen
study test
study coupled H-7.0:295:14851.2
taskset -c 8-15 python -m examples.capability.coupled --workers 7 H-7.0:295:12880.8 H-7.0:295:19890 H-7.0:295:14000
taskset -c 8-15 python -m examples.capability.coupled --workers 7 H-7.0:295:884 H-7.0:300:14851.2 H-7.0:355:14851.2 H-7.0:295:14000:0:1:104 F-7.0:295:14851.2 H-7.0:295:13403.21
taskset -c 8-15 python -m examples.capability.coupled --workers 7 F-7.0:295:13403.21 H-7.0:295:1768 H-7.0:295:8840
taskset -c 8-15 python -m examples.capability.coupled --workers 7 H-7.0:295:1768:0:0.90:104
study refine
study report
python -m examples.capability.verify
```

On the i5-1340P runner the efficiency cores are CPUs 8 through 15. The first two strokes used seven
unpinned workers. The initial 19,890 and 14,000 rpm cases used five. After throttling, the remaining
checks used seven workers pinned to the efficiency cores. Use these cores for replay on this machine.

Each coupled argument names a motor, loaded volts and rpm. Optional fields are the zero-based rank
of the control, current ceiling multiplier and sample count. The default uses 52 positions for
four phases and 62 for three. The count must divide the band positions per pitch. A repeat skips
completed cases. A partial case reuses completed field passes via the solver cache and reads the
saved final field before repeating any missing loss calculation.

The runner checks for queued or active web jobs, 60 GB free disk, about 5 GB available memory,
sustained heat or throttling and a file called `pause` under the output directory. Each coupled
case gets at most eight passes. The guard checks a 9,000 second limit per case, not a whole-batch
budget. Resume with the same arguments after resolving the cause of a pause. Do not run a second
field calculation or a refinement concurrently. Use `study compare` to rebuild the vehicle ranking
from completed map samples. The report command reads saved data only.

## What the two stages measure

- O and F are Open slot and Field cut. H is 33c2faff1cb9-s0. E is the corrected e460.
  `original` denotes the archived winding and stack. Numbers label target active kg.
  The 7.0 rows target 6.9999 kg to avoid classification by floating-point rounding.
  This gives no practical manufacturing tolerance. The winding metal includes both end turns.
- The common screen uses full reference maps, 180 steps per rotor pitch, 28 turn-on settings
  and a turn-off grid extended past alignment. It tries 100%, 90% and 80% of each ripple-limited
  ceiling. It retains the three best controls at each cap. Single pulse and continuous conduction
  compete by mean converted work. The screen ranks shaft estimates using a common loss proxy
  within a given motor and speed. `screen/*.json` includes failed-control counts.
- The proxy uses Open slot regional iron losses of 98.394, 184.997 and 254.9 W at electrical
  frequencies of 530.4, 1,034.28 and 1,591.2 Hz. It interpolates from zero and scales the final
  value linearly above that range. It scales by iron mass. Flux, current and topology effects
  can invalidate that estimate. Mechanical drag uses the candidate bearing and physical stack.
- Each coupled case starts with a new 360-step, 80-setting firing search at 100%, 95%, 90%
  and 80% of the chosen ceiling. There is no 30 kW stopping rule. The FE mesh uses the actual
  stack. All phases settle together. Iron loss comes from their regional fields and current
  from each phase's own dense trace. Winding loss is added to converted power for input.
  Subtract iron and mechanical drag once from field and both loop powers to get shaft watts.
- Accept full coupling with relative RMS current change below 0.5%, flux residual below 1%,
  complete periodic traces, valid switching modes, signed rail checks and no clipped tail.
  Device peak includes the existing 420 V, 20 kHz ripple rule. Phase RMS density is limited to
  20 A/mm². A spread above 50 W or a split outcome is unresolved. Every estimate must strictly
  exceed each requested threshold. Sparse samples cannot certify a band, duration or hardware.
- `summary.csv` reports intervals as [first rpm, last rpm, sample count]. A sustained crossing
  needs two adjacent passing samples. Gaps break intervals. The descriptive knee is the first
  sample after the torque maximum below 95% of peak. `without_coupled_check.csv` lists every
  common-screen cell without a valid coupled check at exactly that speed.

## Vehicle comparison

Use ratios 9 to 44 in integer steps, with high gear at most 15. Try shifts from 52 to 148 km/h
in steps of 2 km/h, at least 6 km/h apart. Minimize the worst 50–150 time across the three
buses with the same ratios and separately optimized shifts. Compare the 355 V choice on all
buses. Keep the original 12, 14 and 21 → 14 baselines. When the full transit is infeasible,
leave its duration unknown. Reaching 150 for an instant does not establish a continuous rating.

Interpolate torque within a single screen curve. Missing samples block interpolation. Integrate
net tractive force in 0.25 km/h increments, with analytic coastdown during zero-drive shifts.
The 80–120 roll-on starts in the gear scheduled at 80. Stop reporting speed at 150. The 10 s
speed assumes peak operation until then. Longer times assume the same output beyond 10 s.
The model omits traction, wheelie, rotating inertia, transmission torque limits and auxiliary loads.

`sensitivity.csv` changes one input at a time with ratios fixed and shifts reoptimized.
The extra penalties are the tolerable additional kg, absolute efficiency reduction or additional
seconds per shift against the preceding gear count at default assumptions. `scenario.csv` uses
the denser H screen and tests a discretionary 19,000 rpm ceiling and uniform power derates.
These derates test sensitivity. The shift study also varies the minimum motor speed after coasting.
The finer H grid uses 360 time steps, 52 angle settings and a fourth current setting at 95%.
Use the common grid for comparisons across motor families. The fine H results compare gearboxes
on that single motor. A gear set missing a 50–150 trajectory is excluded from the all-bus optimum.

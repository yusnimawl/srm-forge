# Study H polarity comparison, 20 December 2026

**Keep alternating as the reference.** Both saved strokes reproduce exactly
on the checked outputs. Both miss the requested torque after the drive
allowance. The owner paused the long comparison. No grouped result or
regional iron watts are available to choose a connection for the next design.

## Results available now

These are simulated values for the 9.04 kg aluminium 8/6 motor
`33c2faff1cb9-s0` at 355 V. Dashes mean uncomputed. Each imposed row
will apply the alternating currents to the grouped field at identical angles.

| Speed in r/min | Connection and drive | Need N·m | Mean EM N·m | Adjusted N·m | Share of need | Adjusted kW | Iron W |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,342.8 | Alternating, archive replay | 27.6984 | 30.6407 | 27.3169 | 98.62% | 29.587 | — |
| 10,342.8 | Grouped, own drive | 27.6984 | — | — | — | — | — |
| 10,342.8 | Grouped, imposed currents | 27.6984 | — | — | — | — | — |
| 15,912 | Alternating, archive replay | 18.0040 | 19.0239 | 16.8634 | 93.67% | 28.100 | — |
| 15,912 | Grouped, own drive | 18.0040 | — | — | — | — | — |
| 15,912 | Grouped, imposed currents | 18.0040 | — | — | — | — | — |

The [old ratios of 1.163 and 1.440](../full-accuracy-2/summary.md) scale
an envelope. Here the drive subtracts 12% of requested torque from the mean
field torque. Power uses that estimate times r/min × π / 30. The allowance
is 3.60 kW at each speed. No further loss is subtracted from these estimates.

At top speed the simulated electromagnetic power is 31.70 kW. Only 1.70 kW
separates it from the 30 kW reference, compared with 3.19 kW at base.
A waveform-specific loss budget and a speed sweep are needed before claiming
shaft output. No maximum, continuous rating or 10-second rating follows.

## What reproduced

The [original setup](../full-accuracy-2/seed3-33c2faff1cb9-s0-full.srm-setup.json)
selects turns automatically. The [resolved winding](../full-accuracy-2/seed3-33c2faff1cb9-s0-full.json)
has 59 turns per pole, two paths and one strand in density mode. Both fixed
setups retain the full mesh, 78.131 mm stack, aluminium 1350 and 10JNEX900.

The winding has 0.1006211 Ω per phase at 120 °C. Both inputs specify a
170 A device peak, 20 kHz and 20 A/mm² RMS. The saved alternating map gives
133.28 A after ripple. The grouped map was absent from the study cache.
The CLI checks that limit again after each full evaluation.

| Point | On / off rad | Control A | RMS A, phases A to D | Sample peak A, each phase | Passes | Current change | Flux residual |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| Base | 0.34907 / 0.86103 | 133.28 | 79.22, 80.50, 84.42, 84.30 | 133.28 | 7 | 0.0147% | 0.0710% |
| Top | 0.31998 / 0.85521 | 91.63 | 53.48, 52.02, 55.09, 56.21 | 91.63 | 4 | 0.0022% | 0.0131% |

Both strokes settled at full coupling on the full request. The [read-only
replay](../../../../examples/polarity_archive.py) found all eleven stored
field evaluations. It reproduced the torque, angles, control limit and four
RMS values with zero difference on srmapp 0.27.1 versus 0.27.0 in the archive.

## How strong is that evidence?

The 60 angles are slightly uneven. Weighting torque by the angle intervals
gives 30.6378 and 19.0112 N·m. Integrating the four closed current–flux
loops and dividing by the rotor pitch gives 30.5708 and 18.9876 N·m.
The latter differ from the sample means by 0.23% and 0.19%.

Both checks share the same magnetic model. They cannot measure physical
accuracy or establish voltage margin. [Reference-machine comparisons](../../../validation-report.md)
show gaps of 15% for aligned inductance and peak flux linkage and 19.2%
for peak torque against a 10–15% target. This motor has no measured result here.

## Next comparison

The [diagnostic](../../../../examples/polarity_iron_loss.py) allows overlap,
requests full torque directly and uses up to 12 passes. It retains failed
attempts. A missing stroke, reduced request, unsettled pass or partial
strength leaves that point unresolved. A settled torque miss stays visible.

For each settled stroke it sends the four phase currents to the loss model
with the reference winding scale 59 / (2 × 20) applied once. The imposed
field solve takes unscaled phase currents and scales them internally. It
cannot show voltage feasibility. All rows use the original cut process.

Compare grouped minus alternating for the stator teeth and yoke, rotor
teeth and yoke, and total watts. Check the largest change alongside torque,
current limits and material warnings. Retune to matched shaft output if the
lower-loss connection also makes less torque. Leave efficiency open until then.

## Reproduce without a field solve

Run from the checkout with the saved study cache. The first command checks
inputs. The second reads stored fields and stops on a missing key. Both
leave the source cache unchanged. On a fresh checkout without the archive,
omit `--archive-cache` and use only `--check-inputs` in a fresh directory.

```bash
source .venv/bin/activate
export R="$PWD/runs/polarity-study-h"
export TMPDIR="$R/tmp" MPLCONFIGDIR="$R/tmp/mpl" NUMBA_CACHE_DIR="$R/tmp/numba"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "$TMPDIR"
args=(--archive-cache cache-bike-studies --output "$R/comparison-elastic" --cache-dir "$R/comparison-elastic/cache" --workers 4)
python examples/polarity_iron_loss.py "${args[@]}" --check-inputs
python examples/polarity_iron_loss.py "${args[@]}" --replay-archive
```

## Start or resume only when authorized

This command remains unrun. Use the same shell settings above on an idle
LattePanda. Check active jobs, available memory and at least 60 GB free on
the run disk. This diagnostic never starts the cancelled heat rating.

```bash
systemd-run --user --scope -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G \
  "$PWD/.venv/bin/python" examples/polarity_iron_loss.py "${args[@]}" --run
```

## Local records

The checkout started at `a54fa12` with local documentation edits. Python
3.14.4 loaded srmcore 0.8.0 and srmapp 0.27.1 from this checkout. The
input check took 0.30 s and the archive replay took 7.11 s. The only
difference between the saved normalized inputs is `geometry.machine.coil_polarity`.

| Under `runs/polarity-study-h/comparison/` | Contents |
| --- | --- |
| `manifest.json` and both `*.srm-setup.json` files | Versions, code and input hashes, fixed inputs and map keys |
| `events.jsonl` and `archive-replay.json` | Commands, elapsed times, cache keys, currents, work and differences |
| `results.json` and `comparison.md` | Future run only. The CLI retries unfinished points and rejects changed inputs, code or damaged rows. |
| `cache/` | Future run only. Separate field caches per experiment and polarity. |

The [shape screen](../../shape-lab/summary.md) added a mechanical solver.
This changed the code fingerprint. A separate replay in
`runs/polarity-study-h/comparison-elastic/` preserved the originals and
returned zero differences again. Both map keys stayed unchanged.

## Verification

The drive, iron loss, efficiency map, case and layer test run passed 210
checks. The materials, models, topology and diagnostic run passed 293,
including all 18 [diagnostic tests](../../../../tests/app/test_polarity_iron_loss.py).
The runs overlap. The engine digest stayed current. The full suite was not run.

The orchestration tests replace the expensive field solves. They check the
six rows, unequal phase currents, scaling, warnings, rejection, interrupted
work and resume. The archived replay uses real stored values. The new grouped
field calculations and the end-to-end comparison remain untested on Study H.

See the [bike roadmap](../../../ROADMAP.md) for how these checks affect selection.

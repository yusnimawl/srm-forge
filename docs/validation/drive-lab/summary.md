# Bike drive and 2D cut trial, 21 December 2026

**Keep Open slot and Field cut for a finer comparison.** A single torque
request cannot locate a motor's maximum. The strict screen asks for 30 kW
after subtracting 12% of requested torque at both speeds. No motor has a
verified shaft rating here. Keep the order on hold.

## 1. Check the drive at 355 V

The [three earlier sections](../shape-lab/summary.md) use their 56-angle
matched lengths. Field cut keeps Open slot's length. The 8/6 machine has
59 turns, two paths, 50% fill and aluminium conductors sized to the slots.
The screen uses 120 °C resistance, 20 A/mm² RMS and 170 A including estimated ripple.

| Section | Stack mm | Active kg | 10,342.8 r/min, kW | 15,912 r/min, kW |
| --- | ---: | ---: | ---: | ---: |
| Reference | 78.13 | 9.041 | 28.730 | 28.128 |
| Open slot | 85.22 | 9.530 | 29.966 | 29.999 |
| G1 · 04 | 79.07 | 9.374 | 29.985 | 28.573 |
| Field cut | 85.22 | 9.342 | 30.022 | 29.820 |

**Stage 1 current check is sampled-only.** The table uses 16 positions in
simultaneous four-phase field solves. The repeat below uses 32. Peak with
estimated ripple and winding RMS use those samples. The dense time trace
could exceed the limits between samples, including on an accepted stroke.

Each point starts from its own minimum-copper control search. Acceptance
also requires full coupling, convergence, a small flux residual and the
requested power after allowance. The allowance substitutes for a loss
calculation. The [retuned comparison](refinement.md) checks separate
strokes on the dense drive grid.

At 32 angles Open slot gives **29.813 / 29.586 kW** and Field cut gives
**29.793 / 29.413 kW**. The 22 W apparent pass disappears. The base-speed
ranking also reverses. Sampling changes exceed the apparent advantage.
Keep both sections until the comparison converges.

The independent phase maps use screening meshes with 20 angles and eight
current levels, including the inserted level. Controls use 361 time points
and 80 × 80 firing choices in the dense envelope. Reconstructed voltage
reaches 355.26 V. Resolve discretization and inverter headroom before selection.

## 2. Compare three search methods

Use the lower of the two independent-phase electromagnetic powers and
minimize active mass. The 90 choices combine three existing sections, ten
lengths from 55 to 190 mm and 75%, 87.5% or 100% of the ripple-limited current.
All methods reuse the same three maps and start with the same six observations per seed.

| Search, 18 trials each | Seed 3 | Seed 7 | Seed 11 | Mean share of grid area |
| --- | ---: | ---: | ---: | ---: |
| Projected Latin hypercube | 1081.63 | 1105.38 | 1095.10 | 94.1% |
| Rank and crowding with mutation | 1113.33 | 1050.55 | 1092.97 | 93.3% |
| Bayesian expected hypervolume improvement | 1133.73 | 1132.84 | 1122.81 | 97.1% |

Area in kg·kW uses 30 kg and 0 kW as the reference. Exhaustive sampling
after the trials gave 1163.12. The Bayesian method uses known mass with a
Matérn 5/2 Gaussian process for power. These seeds favour it on this grid.
Equal map queries give no timing advantage or evidence about new geometries.

The 190 mm Open slot at 20.716 kg reached 57.38 kW in the coarse search
and 57.47 kW with denser control sampling. This electromagnetic estimate
sits on the search boundary. It lacks coupled and thermal checks. Map reuse
assumes linear active-length scaling in 2D and recomputes resistance and end effects.

## 3. Remove material in the sheet plane

Field cut uses Open slot's 20 kW field. Average squared flux density over
pole copies and mirror pairs. Threshold the smoothed cost with a radial
penalty in each yoke and restore the target area. This is one frozen-field
step with a prescribed number of windows. It does not optimize the pole tips.

Eight 32 mm² stator voids and six 12 mm² rotor voids save 188 g at equal
stack. Each 24-edge polygon passed a 1 mm minimum width screen. The model
passed the iron checks and re-imported with identical DXF contours. Supplier
radii, kerf, tolerances and fatigue remain open. Exclude COILS from cutting.

[The separate web comparison](imposed.json) uses the same 24 imposed
current samples at 30.635 N·m. With stack adjusted, mass falls from 9.544
to 9.408 kg, ripple rises from 36.65% to 37.99%, and DC plus iron loss
rises about 10 W. Saliency changes from 2.485 to 2.481.

## 4. Check heat, losses and stress

At base speed request 20 kW electromagnetic on each independent-phase map.
Impose those currents together for loss fields. Start at 65 °C with a
65 °C jacket inlet. Hold the waveform for 10 s, updating DC heat with
temperature. The stress calculation uses a free bore at 19,094.4 r/min.

| Section | DC W at 120 °C | Iron W | Mechanical W | Hot spot °C | Peak MPa |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | 718 | 145 | 8 | 71.67 | 102.6 |
| Open slot | 613 | 145 | 10 | 70.03 | 120.0 |
| G1 · 04 | 648 | 156 | 13 | 70.35 | 148.2 |
| Field cut | 615 | 148 | 10 | 70.04 | 122.8 |

All four extrapolate iron loss above the fit range. A 0.02 °C difference
cannot choose a geometry. Check cut damage, AC conductor loss, repeated
duty, cooling tolerances, window corner stress and shaft fit. No result
establishes 20,000 r/min operation or continuous capability.

## Reproduce

Run from the repository root in the Linux development environment. Choose
an unused output directory. The command uses a separate map and stroke cache.
It never starts a web job, the grouped-polarity experiment or the paused rating.

```bash
python -m examples.drive_lab --solve --output runs/drive-repeat --cache runs/drive-cache --workers 4
python -m pytest -q tests/app/test_drive_lab.py
```

[Results](results.json) contain the per-point checks, representative
window vertices in metres, search traces and exhaustive grid. The original
runs used separate calls to the same functions. The command also produces
the cut model and drawing. The web comparison uses the earlier shape workflow.

The [validation gaps](../../validation-report.md) are 15% for aligned
inductance and peak flux linkage and 19.2% for peak torque against a 10–15%
target. These are separate reference comparisons. The [refinement](refinement.md)
retunes controls and checks mesh and time steps separately at both speeds.

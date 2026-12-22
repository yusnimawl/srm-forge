# Retuned 355 V bike drive, 21 December 2026

**Keep Open slot as the power reference.** At the same 85.22 mm length,
Field cut saves 188 g but loses 434 W of electromagnetic power at base
speed and 382 W at top speed. It also has higher ripple. The 30 kW base
screen is too close to call for a build. No duty or supplier release follows.

See [the 5,304 r/min check](block-a/summary.md) for the 12:1 Bike ratio, 300 V gate
and comparison at equal shaft power. It uses a separate loss balance.

## Which requests do these controls cover?

| Design | Active kg | r/min | Coupled EM kW | Screen covered kW | Next step short kW | Torque ripple |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Open slot | 9.530 | 10,342.8 | 33.684 | 30.00 | 30.25 | 31.9% |
| Field cut | 9.342 | 10,342.8 | 33.250 | 29.50 | 29.75 | 34.6% |
| Open slot | 9.530 | 15,912 | 44.962 | 40.00 | 40.25 | 40.5% |
| Field cut | 9.342 | 15,912 | 44.580 | 39.75 | 40.00 | 45.3% |

Keep Field cut in the mass comparison. Its electromagnetic output per
active kilogram rises to 3.56 and 4.77 kW/kg, against 3.53 and 4.72 for
Open slot. The advantage is about 1% and excludes the housing, gearing
and cooling system. Compare at equal shaft power before choosing a shape.

Each row describes one retuned stroke. To cover a request P, the torque
integral and both flux-loop estimates must each reach 1.12 × P. The next
quarter-kW step misses that test at the same controls. The bracket is
specific to that stroke. Other firing schedules might produce more.

The [earlier study](summary.md) chose low winding loss near a single
30 kW request. Here each independent-phase map first maximizes work in
its firing grid. Then the four-phase model checks that control. The earlier
failure at one low-loss setting did not establish a maximum.

## What changes with the two meshes?

| Design | r/min | Refined minus screening W | Half-grid change W | 360 to 720 steps W |
| --- | ---: | ---: | ---: | ---: |
| Open slot | 10,342.8 | +20.6 | 9.2 | +0.47 |
| Field cut | 10,342.8 | +27.4 | 10.1 | +0.46 |
| Open slot | 15,912 | +16.2 | 5.5 | -0.87 |
| Field cut | 15,912 | +27.0 | 8.7 | -0.79 |

Both meshes see the same four phase currents at 52 evenly spaced angles
over 60 mechanical degrees. The screening band has 936 divisions. The full
mesh uses 1,560 so every angle exists on both. Half-grid change compares
52 samples to the even or odd subset of 26, holding the field solution fixed.

Field cut clears the 39.75 kW screen by only 22 W on its lowest estimate.
The 27 W change in field torque power between meshes exceeds that margin.
The two motors stay in the same order, but do not count on that last step.

The time-step check repeats the joint drive integration with the same local
field linearization and switching angles. The phase maps still use 20 angles
and eight currents, without interpolated repairs. This checks spatial and
sampling sensitivity. Map interpolation and model bias remain open.

## How much headroom is there?

| Design | r/min | On / off degrees | Device peak A | Winding RMS A/mm² | Map request kW | First higher grid miss kW |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Open slot | 10,342.8 | 19.67 / 53.83 | 169.953 | 13.46 | 31.264 | 31.50 |
| Field cut | 10,342.8 | 19.67 / 53.83 | 169.834 | 13.51 | 31.143 | 31.25 |
| Open slot | 15,912 | 18.83 / 51.00 | 169.953 | 12.67 | 41.706 | 41.75 |
| Field cut | 15,912 | 18.33 / 50.67 | 169.834 | 12.71 | 41.568 | 41.75 |

The last two columns describe the independent-phase search at 355 V.
Every map request fell short once phase interaction was included. For
example, Open slot converts 33.684 kW at base. Subtracting 12% of the
31.264 kW request gives 29.933 kW. Testing a 30 kW request reserves 3.6 kW.

Open slot clears the 33.6 kW threshold by only 59 W on the lowest of the
three estimates. At 20 kHz the peak including estimated ripple is within
0.05 A of the 170 A device limit. Keep the 20 A/mm² RMS screen. A higher
winding density limit alone would leave the device constraint in place.
Reconstructed map voltage reaches 355.26 V on the nominal 355 V bus.
Resolve the numerical overshoot before claiming inverter feasibility.

The search uses 80 turn-on settings and an 80-point turn-off grid extended
past alignment. It tests the next quarter-kW request using the same map.
Eight nearby half-degree timing changes per point use the final linearized
model. At base speed, turning on 0.5° later and off 0.5° earlier predicts
another 185 W for Open slot and 210 W for Field cut. These are candidates
for another field solve. They do not enter the supported requests.

## Separate loss budget

| Design | r/min | DC W | Iron W | Mechanical W | Nominal shaft kW |
| --- | ---: | ---: | ---: | ---: | ---: |
| Open slot | 10,342.8 | 2892 | 185 | 10.2 | 33.489 |
| Field cut | 10,342.8 | 2906 | 187 | 10.2 | 33.053 |
| Open slot | 15,912 | 2602 | 255 | 30.0 | 44.677 |
| Field cut | 15,912 | 2616 | 255 | 30.0 | 44.295 |

Nominal shaft power subtracts regional iron loss and mechanical drag from
coupled electromagnetic power. DC loss at 120 °C contributes to input and
heating. The fixed 12% screen and this estimate use different loss budgets.
All four iron calculations extrapolate above the fit range.

These two speeds leave the rest of the drive cycle open. Check real bus
droop, switching overshoot, saturation, losses and repeated heating before
a rating. The previous 20 kW short pulse has different currents. The long
polarity comparison and earlier bike heat rating remain paused.

## Publish the saved comparison

Use a finished [Shapes](../shape-lab/summary.md) snapshot with a solved
Open slot and its original section model beside it. From the repository
root, run the following command to update the snapshot in place.

```bash
python -m examples.drive_lab.view runs/shape-lab/current.json docs/validation/drive-lab/refinement.json
```

Open **Shapes → Compare retuned controls**. On the 11-section sweep,
Field cut appears only in this panel. The publisher checks its saved
vertices and design hash. If the sweep already includes Field cut, its
model and drawing must also match. No mesh solve or new sweep row is needed.

## Evidence and reproduction

[Record](refinement.json) includes the control limits, residuals, four
current traces, torque on each mesh, sensitivity checks and regional
losses. [Cut vertices in metres](field-cut-m.json) preserve all 14 windows
after CAD rounding. Both sections must reproduce their earlier design hashes.

Only the command with `--solve` starts a new field study.

```bash
python -m examples.drive_lab.refine --solve --workers 7 --cache runs/refine-cache --output runs/refined-drive.json
python -m pytest -q tests/app/test_drive_refinement.py
```

The [validation comparison](../../validation-report.md) found 15% gaps for
aligned inductance and peak linkage and 19.2% for peak torque against a
10–15% target. Those gaps concern a different reference motor. They do
not establish error bounds for these simulated operating points.

# Bike shift check at 295 V

**Prioritize 18 → 14.3 at 118.68 km/h.** The steady point after the 20 → 15 shift at 112 km/h
clears the power test. Its high gear leaves only 110 rpm at 150 km/h. The 14.3 high gear leaves 1,038 rpm
and gives up about 2 km/h after ten seconds. Keep 18 → 14 as the higher-margin alternative.
These are candidate overall reductions. No gearbox has been selected for manufacture.

[42 vehicle estimates](shifts.csv) · [Power and cutting losses](power.csv) · [Dense checks](dense-checks.csv) · [Numerical result](result.json) · [Original study](../README.md)

## One new coupled point

Study H at **14,708 rpm and 295 V** delivered **30.831 kW** in the field calculation.
The most conservative of the three shaft estimates retained **766.6 W** over 30 kW after
the upper cutting adjustment. All three passed. This checks one steady state after the nominal shift.
It does not simulate the shift itself or show how long the motor can hold that output.

| Shaft estimate | Nominal W | Shaft W with upper cutting loss |
| --- | ---: | ---: |
| Mean field torque less iron and drag | 30,831.43 | 30,770.78 |
| 360-step flux loop less iron and drag | 30,828.02 | 30,767.37 |
| 720-step flux loop less iron and drag | 30,827.20 | 30,766.56 |

The spread was 4.22 W against a 50 W limit. The adjustment subtracts 60.65 W
(31.57% of nominal iron loss) from each result.
The test uses `min(shaft_w) - iron_w * max(cut_edge_rel) - 30000 > 0`.
At 14,000 rpm the older 104-position repeat falls from 30,024 W field to 29,965 W on this test.

![Margins at four speeds and all three estimates at the receiving point](margin.png)

### What the converter model checked

The 52-position field calculation settled at full coupling after 4 passes.
The final relative change was 0.000227 and flux residual was 7.88e-05.
Both dense traces closed within 1.13e-07 Wb-turn.
The reconstructed voltages stayed within ±295 V to numerical tolerance.
Both traces passed the signed rail, clamp and zero-current switching checks.

| Steps | Flux closure, Wb-turn | Rail error V | Peak with ripple A | Highest phase RMS A | RMS A/mm² |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 360 | 1.57e-13 | 3.69e-12 | 169.936 | 85.220 | 14.152 |
| 720 | 1.67e-13 | 7.39e-12 | 169.936 | 85.219 | 14.151 |

The original rank-zero search chose 18.333° on and 50.667° off, with a 125.29 A command.
The 420 V, 20 kHz ripple model leaves 0.064 A to the 170 A device limit.
The 720-step phase RMS currents were 73.97, 81.41, 81.96, 85.22 A.
Phase density stays below 20 A/mm². These currents cannot establish the RMS of any individual switch.

### Power balance

The coupled calculation gave 31,037.64 W electromagnetic, down from the 33,811.80 W map estimate.
Mean electromagnetic torque was 20.151 N·m and shaft torque was 20.018 N·m.
Subtract 192.08 W iron and 14.13 W drag to get nominal shaft power.
Adding 2,253.47 W DC winding loss to electromagnetic power gives 33,291.11 W input.
Total modeled loss was 2,459.69 W. Ideal mean DC-link current was 112.85 A.

At 14,851.2 rpm and 295 V the saved Field cut case delivered 31.459 kW versus H at 31.002 kW.
DC winding losses were 1,918 and 2,247 W respectively. The outputs differ by 457 W.
These are distinct operating points. A loss ranking requires equal delivered shaft power.
All vehicle estimates below use H alone.

## What the bike gains

The 20 → 15 shift gives the fastest sprint of these five options. Compared with 18 → 14.3 it gains
1.89 km/h on the refined curve and 2.02 km/h on the sparse curve after ten seconds.
The lower high gear gains 928.2 rpm of headroom. The nominal shift for 18 → 14.3 lands at a saved
H point after coasting. The 18 → 14 alternative gains another 397.8 rpm for about 0.4 km/h less.

![Rolling acceleration and motor speed margin](gearing.png)

### Five choices on the same motor

Each pair shows the **refined screen / sparse coupled interpolation**. Neither predicts a validated
vehicle trajectory. The 50 km/h result for H in 20∶1 is 21.218 kW at 8,840 rpm, about 1,421 N gross
at the wheel. It describes the rolling start. The boost requirement applies to the motor duty.

| Reductions | Shift km/h | Before → after, rpm | rpm at 150 | 50–90 s | km/h after 10 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15 | — | — | 19,890 | 3.481 / 3.829 | 136.72 / 130.98 |
| 20 → 15 | 112 | 19,802 → 14,708 | 19,890 | 2.673 / 2.933 | 140.50 / 135.40 |
| 18 → 14 | 118 | 18,776 → 14,457 | 18,564 | 2.922 / 3.202 | 138.20 / 132.99 |
| 14.3 | — | — | 18,962 | 3.658 / 4.030 | 134.56 / 128.74 |
| 18 → 14.3 | 118.68 | 18,884 → 14,851 | 18,962 | 2.922 / 3.202 | 138.61 / 133.38 |

The [42 scenarios](shifts.csv) include the signed margins before and after the shift and at 150 km/h.
The 15 and 14.3 single speeds have no shift time to vary. A blank means inapplicable or outside coverage.
The CSV records speed-limit violations separately from missing torque samples.

### What could change the decision

The 15 high gear reaches the ceiling at just **0.553%** above nominal wheel rpm at 150 km/h.
With 1% more wheel rpm, the 20 low reaches 19,999.616 rpm before shifting. This is below 20,000 rpm
but beyond the refined limit of 19,999 and sparse limit of 19,890. Neither curve supports the full shift.
High gear then calls for 20,088.9 rpm at 150 km/h regardless of the missing torque data.

| One change at a time | 20 → 15 receiving rpm | 20 → 15 km/h at 10 s | 18 → 14.3 receiving rpm | 18 → 14.3 km/h at 10 s |
| --- | ---: | ---: | ---: | ---: |
| Wheel rpm −1% | 14,561 | 140.21 / 135.06 | 14,703 | 138.26 / 133.02 |
| Wheel rpm +1% | 14,855 | Unknown | 15,000 | 138.95 / 133.73 |
| Shift 0.10 s | 14,794 | 141.43 / 136.36 | 14,942 | 139.67 / 134.46 |
| Shift 0.25 s | 14,708 | 140.50 / 135.40 | 14,851 | 138.61 / 133.38 |
| Shift 0.50 s | 14,567 | 138.89 / 133.74 | 14,703 | 136.78 / 131.52 |

At +1% wheel rpm the 18 → 14.3 case keeps 927 rpm before shifting and 849 rpm at 150 km/h.
The 14,708 rpm check is close to the 14,703 rpm sensitivity cases. It does not verify either one.
The wheel variation is an assumption. Loaded rolling radius, slip, tyre growth and overshoot need data.
Real tooth counts, shift losses, rotor inertia, traction and wheel lift can change the result.

### How to read the speed estimates

The nominal model uses 300 kg, 1,326 wheel rpm at 150 km/h, 93% efficiency, a level road,
CdA 0.55 m², air density 1.20 kg/m³ and rolling coefficient 0.015. Wheel radius changes inversely
with rpm. Shift setpoints stay fixed in road speed. The bike coasts under road load during the interruption.
For 18 → 14.3 the nominal 118.680 km/h setpoint comes from reversing 0.25 s of coast.

Both curves use linear interpolation of torque at 295 V. The [refined screen](../refined.csv)
uses 77 speeds. The [sparse check](../coupled.csv) uses seven accepted speeds including the
104-position repeat at 14,000 rpm. The new point stays separate to preserve the comparison.
The original curves had no coupled point between 14,851 and 19,890 rpm. The two estimates share modeling assumptions.

## Top-speed follow-up

**[Completed at 18,961.8 rpm](../high-speed-phase/README.md).** The lowest adjusted estimate
was 34.858 kW. The original test plan follows for reference.

**Check H once at 18,961.8 rpm, 295 V.** This is 150 km/h in 14.3 high. It also tests the
large unsampled interval above 14,851 rpm. Keep this winding, 52 positions, rank zero,
170 A with ripple and 20 A/mm² RMS. Stop after this case. Require valid traces,
spread ≤50 W and all three adjusted estimates above 30 kW to support boost at this speed.

A result between 27.65 and 30 kW could cover the default instantaneous road load while missing
boost. Below 27.65 kW it would miss both. A pass would still leave cruise and temperature open.
The assumed road load at 120 km/h is 14.72 kW. The separate 12 kW continuous requirement
cannot cover that demand at the assumed drag.

### Before any hardware decision

The ten-second sprint integrates a curve. A ten-second boost from hot, repeatability after recovery
and continuous operation need separate evidence. Switch RMS, battery current and real converter
limits remain unknown. Peak current includes modeled ripple. The losses omit AC winding and inverter
loss. Iron loss extrapolates beyond 1.3 T. The cutting adjustment cannot bound that extrapolation.

The 6.9999 kg active mass includes end turns and leaves 0.1 g against 7.00 kg.
Allow for manufacturing tolerances. A [separate validation motor](../../../../validation-report.md)
showed 15% differences in aligned inductance and peak flux linkage and 19.2% in peak torque
against a 10–15% target. Those differences do not bound this drive's error. No hardware release follows.

## Reproduction and checks

The coupled command took 7 min 57.095 s wall time on 23 December 2026.
The runner recorded 430.33 s through field convergence and 42.45 s for loss calculation.
The shaft-power recheck used all 52 raw torque samples. Both dense loops agreed with a separate
flux-work integration to within 2.9e-08 W.
These checks share the original field solution.
Using every second torque sample moves mean power by 13.58 W. This does not bound mesh error.

The 59.667814 mm stack uses alternating polarity, 59 turns, two parallel paths and aluminium 1350.
Phase resistance is 0.086410 Ω at 120 °C. Motor hash `7a2c586a1c28c54a` identifies the geometry.
The [result](result.json) and [comparison CSV](power.csv) carry the full study key.


The isolated checkout and [PR baseline](https://github.com/yusnimawl/srm-forge/tree/84913c0e550a53d7555e6b35aa49775a06c5678b)
matched at `84913c0e550a53d7555e6b35aa49775a06c5678b`. The cached table checksums,
[H motor record](../motors.json), winding and map provenance matched. The preflight found no
matching field result. The service queue was empty. Both locks were free and both pause flags absent.

The [existing runner](../../../../../examples/capability/README.md) used the service environment
and a private output folder. Five workers shared CPUs 8–15. Starting CPU temperature was 45 °C,
with 202 GB free disk and 29 GB available memory. The time, web queue, heat, disk, memory,
writer lock and pause checks remained enabled. Raw solver files stay on the runner.

<details>
<summary>Runner commands and saved-data checks</summary>

The commands start in the service checkout. The coupled command was the only new field case.
The preflight and audit helpers are local to this run. A completed case reuses the saved result.

```bash
source .venv/bin/activate
export BASE="$PWD"
cd runs/lattepanda-capability
export OUT="$PWD/runs/shift-14708"
export PYTHONPATH="$PWD:$PWD/src"
export TMPDIR="$OUT/tmp" MPLCONFIGDIR="$OUT/mpl"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
taskset -c 8-15 python "$OUT/preflight.py"
python "$OUT/compare.py" "$OUT/shifts.csv"
taskset -c 8-15 python -m examples.capability --base "$BASE" --out "$OUT" coupled H-7.0:295:14708
python "$OUT/check.py" 14708
python "$OUT/charts.py"
python -m examples.capability --base "$BASE" --out "$OUT" test
python -m pytest -q tests/test_import_rules.py tests/app/test_app_layering.py tests/maps/test_engine_revision.py
python tools/engine_digest.py
```

The 40 focused tests and 15 import, layer and revision checks passed. The engine digest matched.
The reference calculation and second integration reproduced all ten speeds within
0.05 km/h. Halving the midpoint increment from 0.025 to 0.0125 km/h changed every available time
and speed by less than 0.001 s or 0.001 km/h. Invalid revs stop integration. Earlier milestones
remain available. Durations beyond ten seconds assume peak output continues.

Run this cross-check from the published checkout with standard Python. It reads only the review data.

```python
from pathlib import Path
import csv, json, math

folder = Path("docs/validation/drive-lab/feasibility/shift-check")
r = json.loads((folder / "result.json").read_text())
with (folder / "shifts.csv").open() as f:
    variants = list(csv.DictReader(f))
assert len(variants) == 42
for v in variants:
    assert math.isclose(float(v["rpm150"]), float(v["wheel_rpm_150"]) * float(v["high"]))
    if v["overspeed150"] == "True":
        assert v["t50_150_s"] == ""
    if v["covered_shift"] == "False":
        assert v["speed10_kmh"] == ""
with (folder / "dense-checks.csv").open() as f:
    traces = list(csv.DictReader(f))
assert [int(t["steps"]) for t in traces] == [360, 720]
assert all(t["valid"] == t["periodic"] == t["modes_ok"] == "True" for t in traces)
assert r["valid"] and r["settled"] and r["strength"] == 1
assert max(r["shaft_w"]) - min(r["shaft_w"]) <= 50
assert math.isclose(r["input_w"] - r["total_loss_w"], r["shaft_w"][0])
extra = r["iron_w"] * max(r["cut_edge_rel"])
margin = min(r["shaft_w"]) - extra - 30000
with (folder / "power.csv").open() as f:
    cases = list(csv.DictReader(f))
case = next(c for c in cases if c["case_sha256"] == r["cache"])
assert math.isclose(margin, float(case["margin_w"]))
assert (margin > 0) == (case["adjusted_gate"] == "pass")
print(round(margin, 2), "W adjusted margin")
```

</details>

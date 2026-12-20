# Bike recovery review, 20 December 2026

**No saved result qualifies a motor for ordering.** Five study H stacks met
the magnetic ranking threshold at 355 V. None of those five reached 30 kW at
both saved operating points using the drive model's loss allowance.
The tests below read saved records. They do not establish maximum shaft power.

## Which question was tested?

| Source | Bus | Question |
| --- | --- | --- |
| [Current bike preset](../../examples/bike_search.json) | 300 V, separate boost at 355 V | Can the design sustain the specified duties, including a 30 kW peak for 10 s? The 40 kW boost is a reported result. |
| [Study H](../validation/coupling/study-h/summary.md) | 355 V | How do alternating poles and phase overlap affect the magnetic goals? |
| [Recovery proposal supplied by the owner](../archive/2026-12-15-srm-forge-recovery.md) | 295 V | Can a motor below 20,000 r/min deliver over 30 kW at the shaft for 10 s with at most 7.00 kg of iron stacks and winding metal? The 32 kW point is a proposed test. |

The proposal describes commit `0fd244e`. This review uses `a54fa12`, which
includes the joint solver, continuation, polarity and setup-limit changes.
The proposal's duty, pack, switch limits and cooling assumptions still need
confirmation. Its companion scripts were absent. The checks below use only
Python's standard library. The original preset and all run files remain intact.

## Study H at the two saved operating points

The [first batch](../validation/coupling/full-accuracy/summary.md) has one
passing stack. The [second batch](../validation/coupling/full-accuracy-2/summary.md)
has four. Two stacks share a cross-section. Each row below has its own
full-mesh run, a full request and a settled solution at full coupling strength.

| Stack | Base goal | Top goal | Estimated kW at 10,342.8 r/min | Estimated kW at 15,912 r/min |
| --- | ---: | ---: | ---: | ---: |
| 33c2faff1cb9-s4 | 1.731 | 1.895 | 29.68 | 29.83 |
| 33c2faff1cb9-s0 | 1.163 | 1.440 | 29.59 | 28.10 |
| 455f815f7702-s2 | 1.219 | 1.608 | 23.20 | 27.50 |
| a2a6697625b4-s1 | 1.334 | 1.440 | 31.24 | 29.45 |
| f9543fb7ac10-s1 | 1.256 | 1.376 | 29.48 | 28.91 |

[The ranking](../../src/srmapp/goals.py) scales the uncoupled envelope by
the relative change in electromagnetic torque at the tested stroke.
[The drive check](../../src/srmapp/drive/coupled.py) subtracts a fixed
allowance of 12% of requested torque. The last two columns use that stroke's
`coupled_nm × rpm × π / 30000`. They omit a waveform-specific loss calculation.

The lighter 33c2 stack weighs 9.04 kg. Its heat rating was cancelled.
The [corrected e460 run](../validation/coupling/full-accuracy/seed1-e460d8d749db-s0-full-jlimit.json)
gave 30.70 and 30.43 kW but missed the magnetic margin at 1.072 and 1.108.
Count that rerun once in place of the earlier reduced request. The first
batch exports lacked the explicit cap. The second batch set it to 20 A/mm².
The controls have not been optimised here.
No result establishes a 7 kg design or rules one out.

## Check the current after coupling

The corrected 8.08 kg e460 case exceeds the study's 20 A/mm² screen at
base speed. Its highest phase carries 77.99 A RMS through four parallel
paths of 0.9321 mm² each. That gives **20.92 A/mm²** at base and 19.52
at top. The two power estimates alone would hide the base-speed miss.

[Winding selection](../../src/srmapp/turns.py) caps RMS on the envelope.
The [joint stroke](../../src/srmapp/drive/coupled.py) then changes the currents.
Recheck the highest phase on that stroke. The 9.04 kg case gives 14.02
and 9.33 A/mm². This comparison alone cannot establish temperatures.

The [original screen](../HANDOFF.md#7-owner-rules-for-contributors) stands in for a heat
calculation. At 120 °C the three e460 phases dissipate an estimated 4.94 kW
in DC resistance at base speed. The highest phase dissipates 9.39% more
than at 20 A/mm² with the same winding and resistance. This excludes AC loss.

For a ten-second pulse at constant RMS currents and resistance that is
49.4 kJ across the three phases. The actual hot spot depends on starting
temperature, changing resistance, heat paths and cooling. Check the benefit
of more current on the torque curve separately from the allowable duration.
See the RWTH studies on [winding losses](https://publications.rwth-aachen.de/record/49862/files/Carstensen_Christian.pdf#page=16)
and [torque under magnetic saturation](https://publications.rwth-aachen.de/record/730125/files/730125.pdf#page=21).

Run this check in the project environment. It reconstructs each selected
winding and checks its resistance before using the archived phase currents.

```bash
python - <<'PY'
import json
import math
from pathlib import Path
from examples.coupling_check import read_setup
from srmapp.case import FixedWinding, _fixed
from srmapp.sizing.estimates import active_mass

root = Path("docs/validation/coupling")
for path in [root / "full-accuracy/seed1-e460d8d749db-s0-full-jlimit.json",
             root / "full-accuracy-2/seed3-33c2faff1cb9-s0-full.json"]:
    record = json.loads(path.read_text())
    case = read_setup(path.with_suffix(".srm-setup.json"))
    saved = record["winding"]
    spec = FixedWinding(**{k: saved[k] for k in ("turns", "paths", "strands")})
    w = _fixed(case.model_copy(update={"winding": spec}))
    assert case.j_limit == 2e7 and math.isclose(w.resistance, saved["resistance_ohm"])
    print(path.stem, active_mass(case.design.machine).iron + w.copper_mass, "kg")
    for p in record["points"]:
        assert p["ask_share"] == p["strength"] == 1 and not p["unsettled"]
        j = max(p["i_rms_phases_a"]) / (w.paths * w.copper_area)
        print(p["point"], round(j / 1e6, 2), "A/mm²", j <= case.j_limit)
        watts = w.resistance * sum(i**2 for i in p["i_rms_phases_a"])
        print(round(watts, 1), "W DC", round(100*((j / case.j_limit)**2 - 1), 2),
              "% change in the highest phase against the screen")
PY
```

## Winding identity at 300 V

For the 8/6 design `22cb25162f06`, the local December search log contains
two records for ratio 15, seed 0 and jacket cooling. Their design objects
differ only in `turns_per_pole`. The later [coupling check](../validation/coupling/coupling-22cb25162f06.json)
read the winner setup with automatic winding selection.

| Record | srmapp | Turns | Paths | Recorded limit |
| --- | --- | ---: | ---: | ---: |
| Search line | 0.18.1 | 47 | 1 | 116.20 A |
| [Rated line](../bike-v1-gates-results.md) | 0.18.1 | 46 | 1 | 118.73 A |
| Coupling evaluation | 0.22.0 | 60 | 1 | 155.72 A |

The winner setup contains 46 turns in its geometry but `winding.mode` is
`auto` and `fixed` is null. The [setup fix](../reports/study-setup-limits.md)
passes limits through [finalist_inputs](../../src/srmapp/study.py).
It still selects Auto. Even [FixedWinding](../../src/srmapp/case.py)
does not store a resolved current limit. Check that value separately.
The records establish different windings. They do not isolate the cause.

Local inputs are outside Git. The following SHA-256 values identify the
files read on the runner. A fresh clone will lack those two inputs.

| File | SHA-256 |
| --- | --- |
| `runs/bike-full/search.jsonl` | `254f4411cdc10ab257f5a5bb38969cbbfa4e99e57975a912914b3b0ec1ba5a05` |
| `runs/bike-full/setups/r15-jacket-winner.srm-setup.json` | `a0ceb2decb40f282a042d25eb425ded4cb3a37bed5870a11eacb2519a8be7b51` |

This read-only check lists the stored windings without importing the solver.
It stops if the local sources are missing. It does not replay a case.

```bash
python3 - <<'PY'
import json
from pathlib import Path

folder = Path("runs/bike-full")
record = Path("docs/validation/coupling/coupling-22cb25162f06.json")
winner = folder / "setups/r15-jacket-winner.srm-setup.json"
log = folder / "search.jsonl"
for path in (log, winner, record):
    if not path.is_file():
        raise SystemExit(f"Missing source: {path}")
with log.open() as lines:
    for entry in map(json.loads, lines):
        if entry.get("id") == "22cb25162f06":
            print(entry["kind"], entry["srmapp_version"], entry["winding"])
setup = json.loads(winner.read_text())
print("export", setup["geometry"]["machine"]["turns_per_pole"], setup["winding"])
check = json.loads(record.read_text())
print("coupling", check["srmapp"], check["winding"])
PY
```

## Independent arithmetic checks

Run from the repository root. The first loop reads both batches, including
the corrected e460 run. The second loop uses the six older 300 V diagnostics.
It computes the maximum positive change in flux linkage divided by elapsed
time over 15 consecutive sample intervals, using mechanical angles in radians.

```bash
python3 - <<'PY'
import json
import math
from pathlib import Path

root = Path("docs/validation/coupling")
for path in sorted(root.glob("full-accuracy*/*-calls.jsonl")):
    result = path.with_name(path.name.replace("-calls.jsonl", ".json"))
    events = map(json.loads, path.read_text().splitlines())
    e = next(row for row in events if row["kind"] == "evaluate")
    ratios = {"base": e["env_torque_base_nm"] / e["need_torque_nm"],
              "top": e["env_power_top_w"] / e["need_power_w"]}
    for p in json.loads(result.read_text())["points"]:
        loss = p["em_nm"] - p["required_nm"]
        factor = (p["coupled_nm"] + loss) / (p["uncoupled_nm"] + loss)
        goal = ratios[p["point"]] * factor
        kw = p["coupled_nm"] * p["rpm"] * math.pi / 30000
        full = p["ask_share"] == 1 and p["strength"] == 1 and not p["unsettled"]
        print(result.stem, p["point"], round(goal, 3), round(kw, 2), full)

for path in sorted(root.glob("diag-*.json")):
    d = json.loads(path.read_text())
    a, flux = d["arrays"]["angles"], d["arrays"]["psi_all"]
    omega = d["rpm"] * math.pi / 30
    rise = max((v - u) * omega / (a[i + 15] - a[i])
               for i in range(len(a) - 15)
               for u, v in zip(flux[i], flux[i + 15]))
    print(path.stem, round(rise, 1), d["bus_v"])
PY
```

| Early diagnostic | Base rise rate in V | Top rise rate in V |
| --- | ---: | ---: |
| 22cb25162f06 | 745.0 | 2610.6 |
| a51649947f0f | 636.2 | 1813.0 |
| d41eff3ddb1a | 805.4 | 2998.8 |

These six values agree with the proposal to its displayed precision.
Under its unipolar phase assumptions the flux rise exceeds the available
300 V in each trace. These are earlier unsettled trajectories. They cannot
be used to infer a required supply voltage or judge the later study H strokes.

## Follow-up for the 300 V case

The [bike roadmap](../ROADMAP.md) starts with the separate
[355 V polarity comparison](../validation/coupling/polarity-iron-loss/summary.md).
Before reusing the older 300 V ratings, resolve the following issue.

Start with a read-only regression for the three winding records. Keep
automatic selection available for exploration. Require a resolved winding
for a fixed replay. Check geometry, material, paths, turns, limits and duty
through export and import. Report missing inputs and the first discrepancy.

Then check the same waveform against the circuit, losses and heat model.
Keep low-load convergence, delivered power and measurement error separate.
The reported gaps against measured machines remain 15% for aligned inductance
and peak flux linkage and 19.2% for peak torque against a 10–15% target.
No new solver run, measured validation or order approval is part of this review.

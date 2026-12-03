# Iron-loss factor without the AC copper double count: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Implementers: Sonnet. Reviewers: Opus. Runs that take hours (Tasks 5, 8, 9) are started by the controller, not by an implementer and not inside a test.

**Goal:** Re-derive the rated iron factor (`K_IRON_HI`, `K_IRON_HI_CONTINUOUS`) so it no longer holds the AC (skin and proximity) copper loss that the thermal model already adds on its own, cross-check it on two more measured machines, and re-run the rated row diagnosis on the two bike finalists as the acceptance evidence.

**Architecture:** (1) `srmapp.copper` gets an exact round-wire proximity factor (Bessel form), used only where a low estimate of AC copper is needed (the derivation); the rating keeps the low-frequency formula, which is the higher, safe value for heat. (2) `examples/kiyota_losses_check.py` and `examples/materu_losses_check.py` compute the model's AC copper loss of every stroke from the stroke's own coil field, with the real wire, and write it into their JSON records. (3) A new tool `tools/iron_factor.py` reads the records, forms the corrected ratio (measured iron-and-other minus model AC copper, low end) over model iron, applies rule R2 and writes `docs/validation/iron_factor_rederive.json`. (4) The constants in `src/srmapp/cooling.py` take the record's curves; a fast test keeps code and record equal. (5) Gate V4 and the rated row diagnosis are re-run.

**Tech Stack:** Python 3.12, numpy, scipy (`jve`), pytest. No new dependency.

**Spec:** this plan, the diagnosis `docs/bike-v1-gates-results.md` (rated row diagnosis, raw output `runs/rated-row-diagnosis/summary.md`), the research `docs/research/iron-loss-factor.md` (ranked plan item 1) and its notes, the current derivation `docs/r3-loss-results.md` ("Kiyota 18/12" and "Refined current-limit grid and conduction-mode iron factor (2026-11-29)"), sources `docs/r3-sources.md` sections 4 (Materu) and 5 (Newcastle).

## Facts this plan rests on (checked while planning)

**F1. Kiyota's "copper loss" is DC only, so the measured "iron and other" holds the AC copper.** Table III copper against 3 I_rms² R with R = 97.8 mΩ at 20 °C taken to 75 °C (0.1191 Ω): (a) 3 x 137² x 0.1191 = 6.71 kW against 6.8 kW printed; (b) 6.04 kW against 6.0; (c) 0.448 kW against 0.5. Task 2 asserts this within the reading error. The rating adds the model's AC copper as coil heat (`srmapp/thermal_load.py` `point_heat` and `load_fn`, lines 47 to 55 and 93 to 99) and also multiplies iron by a factor that already contains it: a double count.

**F2. The "6 % stray" assumption belongs to Materu, not to Kiyota.** `docs/r3-loss-results.md` line 35 is in the Materu section: Materu's core loss = total - copper (DC, 3 x 3.4 Ω x I²) - friction and windage - stray, stray **assumed** at 6 % of the total loss (`docs/r3-sources.md` section 4, p. 89). Kiyota subtracts copper and the mechanical loss only (2014 pp. 5718 to 5719, `docs/r3-loss-results.md` Kiyota finding 5): stray is still inside Kiyota's figure, and nothing removes it.

**F3. Stray stays in the factor on purpose.** The thermal model has no stray heat term. The factor is "heat not modelled elsewhere, put into the iron", so stray must stay in it; only AC copper (modelled elsewhere) comes out. No stray allowance is subtracted from Kiyota (no cited value for this machine). For Materu the assumed 6 % is added back, so both machines measure the same quantity (Task 3).

**F4. The proximity formula in `srmapp.copper` is the low-frequency limit.** P' = π ω² a⁴ B² / (8 ρ) per strand and unit length is valid for d well below the skin depth δ and over-estimates above it. Kiyota's strand is 0.9 mm; δ at 75 °C is about 1.38 mm at 2780 Hz, so harmonics from the 3rd up are near or above d/δ = 1. Over-estimating AC copper in the subtraction lowers the factor, the unsafe side. So the derivation uses the exact Bessel solution (always at or below the low-frequency value).

**F5. Gate V4 depends on `k_iron_hi(1500)`.** `tests/kiyota_thermal.py` `iron_load` puts the measured 4400 W into the stator as `watts / k_iron_hi(1500) * coeffs.iron_factor`. A new 1500 Hz value moves the V4 nominal peak and so `END_WINDING_PEAK_RESIDUAL` (Task 8).

**F6. The Newcastle 12/8 is not modelled in the repo.** It is only a paragraph in `docs/r3-sources.md` section 5 (Urgera 2024 thesis, Table 8.6: 32.4 W measured against 2.57 W FEA with build factor 1.8 at 150 r/min; 118 W against 21.13 W at 1600 r/min). There is no machine fixture and no M250-35 loss table in the library. Task 4 is a feasibility read with a stop point.

**F7. No Kiyota stroke cache exists any more** (`cache-kiyota/` was deleted after the 2026-11-29 records). Task 5 re-solves the maps and strokes at `full` (hours).

## Rule R2 (the new factor)

1. Per measured stroke: `ratio = (measured_iron_and_other_w + stray_addback_w - ac_copper_low_w) / model_iron_w`. `stray_addback_w` is 0 for Kiyota and for any source that does not subtract stray; for Materu it is `0.06 / 0.94 x (core + copper)` (Task 3). `ac_copper_low_w` is skin plus exact-Bessel proximity, active length only.
2. Per conduction mode, bands and nodes as today: single pulse (0, 1500] Hz → node 1500 Hz, (1500, 2780] Hz → node 2780 Hz; continuous (0, 1740] Hz → node 1740 Hz, (1740, 2780] Hz → node 2780 Hz. Each node is the largest ratio in its band over every machine, both Kiyota yokes and every stroke variant (Kiyota torque and current, Materu nominal and shifted turn-on), rounded up to 0.1. Linear between nodes, held outside (unchanged `k_iron_hi`), and a continuous stroke never gets less than a single pulse (unchanged `max`).
3. The tool also writes the Kiyota-only curves, for the owner decision O2.

**Uncertainty of the subtracted AC copper (stated in the record).** No cited band exists for the round-wire model. Every simplification sits on the low side, so the subtraction is the low end: exact Bessel proximity (not the low-frequency limit); no proximity in the end turns (`ac_copper_parts` counts 2 x stack only); no circulating current between the 9 parallel strands; the 2D field is a few % low (M5d flux deficit), which lowers B²; at the Kiyota torque stroke the model RMS current is at or below the measured one at (a) and (b). The model's iron loss and AC copper share the same B field, so their errors are correlated; this is noted, not quantified.

## Owner decisions this plan flags

- **O1. Continuous factor below 1740 Hz.** Default: held at the 1740 Hz node (no continuous point below it; unchanged behaviour). Alternative from the research (item 2): ramp down to the single-pulse value below 1740 Hz, which is an unmeasured extrapolation on the unsafe side. The plan does not change it.
- **O2. Do the cross-check machines set the curve?** Materu's raw ratios already reach 4.5 at 155 Hz (T5.1, 20.6 W against 4.53 W) with an M19 stand-in steel and noisy, non-monotonic subtraction data; the Newcastle 12/8 printed ratio is about 12.6 even after its own build factor 1.8. Under R2 they fall into the single-pulse (0, 1500] Hz band, the band that holds the bike's 1.1 to 1.4 kHz strokes, and may raise it above today's 3.3. Task 6 stops if the all-machine 1500 Hz node is above the Kiyota-only node and asks the owner to pick: (a) R2 as written (all machines), (b) Kiyota only (same steel, same frequency range as the bike), with the cross-checks reported, or (c) a frequency node at each machine's measured frequency, so the low-frequency machines do not set the value at 1.1 to 1.5 kHz.
- **O3. V4 residual.** If the V4 nominal peak leaves the 36.5 to 42.5 K band, or `END_WINDING_PEAK_RESIDUAL` turns negative, Task 8 stops and asks the owner.

## Global Constraints

- srmapp 0.16.0 becomes 0.17.0 (`src/srmapp/__init__.py`; it is the only place, checked with `grep -rn "0\.16\.0" src tests`). The bike search run hash includes the srmapp version (`src/srmapp/bike_search.py` line 120), so older output folders are refused on resume; that is intended. srmcore, srmweb and `web/` keep their versions. No srmcore change: the engine digest and `ENGINE_REVISION` stay.
- Work in a worktree on branch `iron-factor-rederive`; run everything with `PYTHONPATH=src` (`PYTHONPATH=src:tests` for the examples), because the shared `.venv` imports the main checkout otherwise. Ad-hoc scripts that build maps need `if __name__ == "__main__":`.
- Caches for the long runs go under the repo's ignored `cache/` (`cache/kiyota`, `cache/materu`), never under /tmp. Delete them only after the records are committed.
- Fast tests only in the suites: literals and the committed JSON records, no map builds. CI fast suite stays under 30 min. Before the PR: `python -m pytest tests/app -m "not slow"` and `python -m pytest -m "not slow" --ignore=tests/app` (holds the web response-model parity test) both pass.
- Code goes by PR with CI green. Markdown-only follow-ups may go straight to main. Comments describe the code as it is (no plan history). Writing style: `docs/writing-plan.md`.
- The drag torque (loss torque in `ThermalContext.load_at`) is scaled by the same iron factor; that stays as is: it follows the corrected iron loss.

## Review Focus

1. Sign of the exact proximity term: the factor tends to 1 as d/δ → 0 and is at most 1 everywhere (Task 1 tests). A sign slip in `(1 - 1j)` gives a negative or above-1 factor.
2. The subtraction uses the **low** AC copper (exact) and never the low-frequency value; `corrected_ratio` refuses an AC copper above the measured figure instead of returning a negative ratio.
3. Kiyota gets no stray subtraction; Materu gets the 6 % added back, not subtracted (F2, F3).
4. `curve` bands are half-open `(lo, f]` and raise on an empty band; no point is silently dropped.
5. `K_IRON_HI[-1][0]` stays 2780 Hz (`srmapp.limits` iron-frequency limit reads it) and `K_IRON_HI_CONTINUOUS[-1][0] == K_IRON_HI[-1][0]` (existing test).
6. The rating heat path (`thermal_load.py`) still calls `ac_copper_parts` with the default `exact_proximity=False`.

---

### Task 1: Exact proximity factor in `srmapp.copper`

**Files:**
- Modify: `src/srmapp/copper.py`
- Test: `tests/app/test_copper_ac.py`

**Interfaces:**
```python
def proximity_factor(d: float, omega: float, rho: float) -> float:
    """Exact over low-frequency proximity loss of a round conductor of diameter `d` in a uniform transverse field at
    angular frequency `omega`: 1 for d << skin depth, below 1 above it."""

def ac_copper_parts(winding, wire, current, period_s, b_coil, coil_side, coil_areas, machine, temperature_c,
                    exact_proximity: bool = False) -> tuple[float, float] | None
```

- [ ] **Step 1: Write the failing tests** (append to `tests/app/test_copper_ac.py`; `_setup` and `_loss` exist there)

```python
from srmapp.copper import proximity_factor, MU0

RHO = 2.1e-8


def _delta(omega):
    return math.sqrt(2 * RHO / (omega * MU0))


def test_proximity_factor_low_frequency_limit():
    omega = 2 * math.pi * 50
    assert proximity_factor(0.05 * _delta(omega), omega, RHO) == pytest.approx(1.0, rel=1e-3)


def test_proximity_factor_at_most_one_and_falling():
    omega = 2 * math.pi * 1000
    x = np.linspace(0.1, 10, 60)
    k = [proximity_factor(xi * _delta(omega), omega, RHO) for xi in x]
    assert all(0 < v <= 1 + 1e-12 for v in k)
    assert all(b <= a + 1e-12 for a, b in zip(k, k[1:]))


def test_proximity_exact_grows_as_sqrt_omega_when_thick():
    d, omega = 20e-3, 2 * math.pi * 5000            # d/delta about 20
    low = lambda w: w**2                              # low-frequency loss up to a constant
    exact = lambda w: proximity_factor(d, w, RHO) * low(w)
    assert exact(4 * omega) / exact(omega) == pytest.approx(2.0, rel=0.1)


def test_exact_proximity_not_above_default():
    wire, w = _setup(d=1.0e-3)
    args = (w, wire, 30.0 * np.sin(2 * np.pi * np.arange(64) / 64), 1 / 3000.0,
            np.stack([0.3 * np.sin(2 * np.pi * np.arange(64) / 64)[:, None].repeat(4, 1), np.zeros((64, 4))], axis=2),
            np.array(["a", "a", "b", "b"]), np.ones(4) * 1e-5, P, 120.0)
    skin, prox = ac_copper_parts(*args)
    skin_x, prox_x = ac_copper_parts(*args, exact_proximity=True)
    assert skin_x == skin and 0 < prox_x <= prox
```
(add `import math` and `from srmapp.copper import ac_copper_parts` at the top if missing).

- [ ] **Step 2: Run, expect failure** — `PYTHONPATH=src python -m pytest tests/app/test_copper_ac.py -q` → ImportError on `proximity_factor`.

- [ ] **Step 3: Implement** in `src/srmapp/copper.py`

```python
def proximity_factor(d: float, omega: float, rho: float) -> float:
    """Exact over low-frequency proximity loss of a round conductor of diameter `d` in a uniform transverse field at
    angular frequency `omega`: 1 for d << skin depth, below 1 above it. Exact loss per unit length
    pi a² omega B² / mu0 * Im(-J2(ka) / J0(ka)), k = (1 - j) / delta; its small-ka limit is the low-frequency term."""
    a = d / 2
    ka = (1 - 1j) * a * math.sqrt(omega * MU0 / (2 * rho))
    exact = math.pi * a**2 * omega / MU0 * float(np.imag(-jve(2, ka) / jve(0, ka)))
    return exact / (math.pi * omega**2 * a**4 / (8 * rho))
```
In `ac_copper_parts` add the keyword `exact_proximity: bool = False` and change the proximity sum to multiply each harmonic term by `(proximity_factor(d, h * omega, rho) if exact_proximity else 1.0)`. Docstring line: "`exact_proximity` takes the exact round-wire solution (at or below the low-frequency term); the rating keeps the low-frequency term, the higher value." `jve(2, z) / jve(0, z)` equals `jv(2, z) / jv(0, z)` (same scaling), so large arguments do not overflow.

- [ ] **Step 4: Run** — same command, all pass, then `PYTHONPATH=src python -m pytest tests/app/test_copper_ac.py tests/app/test_thermal_load*.py -q` (rating path unchanged).

- [ ] **Step 5: Commit** — `git commit -am "feat(srmapp): exact round-wire proximity factor for a low AC copper estimate"`

---

### Task 2: AC copper in the Kiyota check

**Files:**
- Modify: `examples/kiyota_losses_check.py`
- Test: `tests/app/test_iron_factor_rule.py` (new; created in Task 6, the Kiyota DC check goes there too)

**Interfaces (module level in the example):**
```python
WIRE = RoundWire(diameter=k18.WIRE_D, outer_diameter=k18.WIRE_D)     # insulation does not enter the AC loss
TABLE_III_COPPER_W = {"a": 6800.0, "b": 6000.0, "c": 500.0}           # 2014 Table III, copper loss (DC)

def kiyota_winding(peak: float) -> Winding:
    """The 18/12 phase: 20 turns per pole of 9 parallel 0.9 mm strands, one path, R_PHASE at T_COIL_C."""
    return Winding(turns=k18.TURNS_PER_POLE, strands=k18.WIRES, copper_area=k18.COPPER_AREA / k18.TURNS_PER_POLE,
                   current=peak, resistance=R_PHASE, copper_mass=0.0, wire=0, paths=1)

def ac_copper(sl: StrokeLoss, trace: StrokeTrace, machine, rpm: float) -> dict:
    """Skin and proximity loss (W, all phases, T_COIL_C) of a stroke from its own coil field: the low estimate (exact
    proximity) and the low-frequency one."""
```
Check before coding: `k18.COPPER_AREA` is one coil side (20 turns x 9 strands), so one turn's copper is `COPPER_AREA / TURNS_PER_POLE`; and the 6 phase poles are in series (97.8 mΩ is consistent with about 31 m of 5.73 mm² copper), so `paths=1`.

- [ ] **Step 1:** Add imports `from srmapp.copper import ac_copper_parts`, `from srmapp.sizing.winding import Winding`, `from srmapp.wire import RoundWire`.
- [ ] **Step 2:** Implement `ac_copper` as `thermal_load.stroke_ac_parts` does it:

```python
def ac_copper(sl, trace, machine, rpm):
    f = sl.fields
    tau = f.stator.pitch
    phase = phase_current_samples(trace.current, f.angles, tau, machine.n_phases)[:, 0]
    args = (kiyota_winding(float(trace.current.max())), WIRE, phase, tau / (rpm * 2 * math.pi / 60), f.b_coil,
            f.coil_side, f.coil_areas, machine, T_COIL_C)
    skin, prox_low = ac_copper_parts(*args, exact_proximity=True)
    _, prox_lf = ac_copper_parts(*args)
    return dict(ac_skin_w=skin, ac_prox_low_w=prox_low, ac_prox_lf_w=prox_lf,
                ac_copper_low_w=skin + prox_low, ac_copper_lf_w=skin + prox_lf)
```
- [ ] **Step 3:** In `losses(...)` merge `ac_copper(sl, trace, d.machine, rpm)` into the returned dict. The corrected ratio is not formed here: `tools/iron_factor.py` (Task 6) forms it from the record, in one place for every machine.
- [ ] **Step 4:** In `run(...)` add `dc_copper_check` to the output: for each of a, b, c, `dict(model_w=3 * rms**2 * R_PHASE, table_w=TABLE_III_COPPER_W[name])`. Print one line per point and the AC columns (`ac low`, `ac lf`) in the table.
- [ ] **Step 5: Smoke run at `screening`** (minutes, controller or implementer): `PYTHONPATH=src:tests python -u examples/kiyota_losses_check.py --preset screening --points c --cache-dir cache/kiyota-screening --json /tmp/k_c.json`. Expected: `0 < ac_copper_low_w < measured_iron_w`, `ac_prox_low_w <= ac_prox_lf_w`, and `dc_copper_check` c within 15 % (0.448 kW against 0.5 kW read off a figure-precision table).
- [ ] **Step 6: Commit** — `git commit -am "feat(examples): model AC copper and corrected iron ratio in the Kiyota check"`

---

### Task 3: AC copper and the stray add-back in the Materu check

**Files:**
- Modify: `examples/materu_losses_check.py`

**Interfaces:**
```python
WIRE = RoundWire(diameter=math.sqrt(4 * k64.AWG19_AREA / math.pi), outer_diameter=math.sqrt(4 * k64.AWG19_AREA / math.pi))
T_AC_C = 20.0                    # R_PHASE has no stated temperature; the AC terms are taken at the same one
STRAY_SHARE = 0.06               # Materu p. 89: stray assumed at 6 % of the total loss and subtracted from the core loss

def materu_winding(peak: float) -> Winding:
    return Winding(turns=k64.TURNS_PER_POLE, strands=1, copper_area=k64.AWG19_AREA, current=peak,
                   resistance=R_PHASE, copper_mass=0.0, wire=0, paths=1)

def stray_addback(core_w: float, copper_w: float) -> float:
    """Materu's assumed stray loss given back: 0.06 of a total of core + copper + stray (friction and windage are
    not tabulated and are left out, which lowers the add-back by 6.4 % of them)."""
    return STRAY_SHARE / (1 - STRAY_SHARE) * (core_w + copper_w)
```

- [ ] **Step 1:** In `_evaluate` compute `ac = ac_copper(...)` from `by_process["unspecified"]` and the pulse trace exactly as in Task 2 (with `materu_winding`, `WIRE`, `T_AC_C`); add the AC keys and `stray_addback_w=stray_addback(iron, copper)`; `_evaluate` gets the measured `copper` as a new argument (both call sites in `materu_rows` pass it). Record `f_elec_hz = rpm / 60 * 4` and `conduction="single pulse"`.
- [ ] **Step 2:** Add a check in `materu_rows`: `ac_copper_low_w < 0.01 * measured_iron_w` on every row, else log a warning line (expected: d/δ below 0.2 at ≤ 155 Hz, so the AC term is negligible and the temperature choice does not matter at 0.1 rounding).
- [ ] **Step 3: Smoke** at `screening`, one row: `PYTHONPATH=src:tests python -u examples/materu_losses_check.py --preset screening --rows 5:0 --skip-yan --cache-dir cache/materu-screening --json /tmp/m.json`. Expected T5.1 `stray_addback_w` = 0.0638 x (20.6 + 7.7) W = 1.81 W and `ac_copper_low_w` below 0.2 W.
- [ ] **Step 4: Commit** — `git commit -am "feat(examples): AC copper and stray add-back in the Materu check"`

---

### Task 4: Newcastle 12/8 feasibility (stop point)

**Files (only on "go"):** `tests/urgera_12_8.py`, `tests/materials/m250_35_loss_fixture.py`, `examples/urgera_losses_check.py`; record in `docs/r3-sources.md` section 5.

- [ ] **Step 1:** Read Urgera 2024 (http://hdl.handle.net/10443/6496, PDF theses.ncl.ac.uk/jspui/bitstream/10443/6496/1/Urgera%20G%202024.pdf; all rights reserved, so read and cite, do not copy the PDF into the repo) with the `web-fetch` agent. Needed, each with a page number: (1) full 2D geometry of the 12/8 (radii, arcs, yokes, gap, stack, shaft); (2) turns per pole, wire diameter and strands, phase resistance and its temperature; (3) bus voltage and the control (angles, current limit) of each Table 8.6 point; (4) speed, torque or power, measured iron loss and how it was separated (copper DC or AC, stray assumed or not, mechanical loss); (5) a W/kg against B and f loss table of the core steel (M250-35HS toroid data of section 5.5 or a cited datasheet) with its thickness.
- [ ] **Step 2: Go / no-go.** Go only if (1) to (5) are all there. On no-go, write one paragraph under the Newcastle entry in `docs/r3-sources.md` naming what is missing, and the rule rests on Kiyota and Materu. On go, build the three files on the Kiyota pattern (fixture with `ASSUMED`, `waivers()`, `design(preset)`; loss fixture as `m19_loss_fixture.py`; check script with the same JSON keys as Task 2, including the AC keys, `f_elec_hz`, `conduction` and `stray_addback_w` if the source subtracted an assumed stray), add a screening smoke test `tests/validation/test_urgera_mesh.py` (design validates and meshes at `screening`, slow-marked if over 30 s), commit, and run it in Task 5.
- [ ] **Step 3: Commit** — `git commit -m "docs: Newcastle 12/8 reproducibility"` (or the fixture commit on go).

---

### Task 5: Long runs (controller, LattePanda)

- [ ] **Step 1: Kiyota, both yokes, `full`** (hours each; maps and strokes cached):
```bash
cd <worktree>
systemd-run --user --scope -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop -p KillMode=mixed \
  env PYTHONPATH=src:tests python -u examples/kiyota_losses_check.py --preset full --cache-dir cache/kiyota \
  --json docs/validation/kiyota_ac_16p3.json | tee runs/kiyota_ac_16p3.log
# same with --stator-yoke 0.0155 --json docs/validation/kiyota_ac_15p5.json
```
Check: every `model_iron_w` and stroke current equals `kiyota_grid_16p3.json` / `kiyota_grid_15p5.json` to 1e-9 relative (same code path; only the AC keys are new). A difference means the stroke path changed: stop.
- [ ] **Step 2: Materu, `full`** (about 3 h): `... examples/materu_losses_check.py --preset full --skip-yan --cache-dir cache/materu --json docs/validation/materu_ac.json`. Check: `iron_w` equals `docs/r3-data/materu.json` within 1 % (that run was on the laptop, Windows; small mesh differences are possible).
- [ ] **Step 3 (only on Task 4 go):** `examples/urgera_losses_check.py --preset full --json docs/validation/urgera_ac.json`.
- [ ] **Step 4: Commit** the JSON records — `git commit -m "docs(validation): Kiyota and Materu loss records with model AC copper"`

---

### Task 6: Rule R2 tool and record (stop point O2)

**Files:**
- Create: `tools/iron_factor.py`
- Create: `tests/app/test_iron_factor_rule.py`
- Create: `docs/validation/iron_factor_rederive.json` (tool output)

**Interfaces:**
```python
SINGLE_NODES = (1500.0, 2780.0)
CONTINUOUS_NODES = (1740.0, 2780.0)

@dataclass(frozen=True)
class Point:
    machine: str          # "kiyota_16p3", "kiyota_15p5", "materu", "urgera"
    name: str             # "a", "f7", "T5.1"
    variant: str          # "torque", "current", "nominal", "shifted"
    f_hz: float
    conduction: str       # "single pulse" or "continuous"
    measured_w: float
    stray_addback_w: float
    ac_low_w: float
    ac_lf_w: float
    model_iron_w: float
    ratio_raw: float
    ratio: float          # corrected, rule R2 step 1

def round_up(x: float) -> float:            # to 0.1, float noise ignored
    return math.ceil(round(10 * x, 9)) / 10

def corrected_ratio(measured_w: float, stray_addback_w: float, ac_low_w: float, model_iron_w: float) -> float:
    """(measured + stray add-back - AC copper) / model iron; ValueError when the AC copper exceeds the rest."""

def curve(points: list[Point], conduction: str, nodes: tuple[float, ...]) -> tuple[tuple[float, float], ...]:
    """Node f_k takes round_up(max ratio) of the `conduction` points in (f_{k-1}, f_k] (f_0 = 0); ValueError on an
    empty band."""

def uncovered(points: list[Point], single, continuous) -> list[Point]:
    """Points whose ratio is above the factor at their frequency (np.interp held outside; continuous takes the max of
    both curves), as srmapp.cooling.k_iron_hi computes it."""

def kiyota_points(path: Path, machine: str) -> list[Point]
def materu_points(path: Path) -> list[Point]
def urgera_points(path: Path) -> list[Point]       # only on Task 4 go

def main(argv=None) -> dict:
    """python tools/iron_factor.py --kiyota A.json B.json --materu M.json [--urgera U.json] --json OUT.json"""
```
The record holds: `rule` (the R2 text), `points` (every `Point` as a dict), `curves.all_machines` and `curves.kiyota_only` (each `single` and `continuous`), `chosen` (`"all_machines"` unless the owner picks otherwise), `uncovered` (must be empty for the chosen curves), `ac_copper_band` (the low-side list from this plan), `stray` (F2, F3 in two sentences), `old_curves` (today's constants) and the srmapp version.

- [ ] **Step 1: Failing tests** (`tests/app/test_iron_factor_rule.py`; `tools` is on pytest's pythonpath):
```python
import pytest
import iron_factor as itf


def _p(f, ratio, conduction="single pulse", machine="kiyota_16p3"):
    return itf.Point(machine, "x", "torque", f, conduction, 1.0, 0.0, 0.0, 0.0, 1.0, ratio, ratio)


def test_round_up():
    assert itf.round_up(3.204) == 3.3 and itf.round_up(3.0) == 3.0 and itf.round_up(0.1 + 0.2) == 0.3


def test_corrected_ratio():
    assert itf.corrected_ratio(4400.0, 0.0, 400.0, 451.0) == pytest.approx(4000.0 / 451.0)
    assert itf.corrected_ratio(20.6, 1.8, 0.0, 4.53) == pytest.approx(22.4 / 4.53)
    with pytest.raises(ValueError):
        itf.corrected_ratio(100.0, 0.0, 101.0, 10.0)


def test_curve_bands_half_open():
    pts = [_p(554, 3.11), _p(1500, 2.6), _p(2780, 5.83), _p(1740, 8.1, "continuous"), _p(2780, 11.2, "continuous")]
    assert itf.curve(pts, "single pulse", itf.SINGLE_NODES) == ((1500.0, 3.2), (2780.0, 5.9))
    assert itf.curve(pts, "continuous", itf.CONTINUOUS_NODES) == ((1740.0, 8.1), (2780.0, 11.2))
    with pytest.raises(ValueError):
        itf.curve(pts[:2], "single pulse", itf.SINGLE_NODES)


def test_uncovered_finds_point_between_nodes():
    single = ((1500.0, 3.0), (2780.0, 5.0))
    cont = ((1740.0, 8.0), (2780.0, 11.0))
    assert itf.uncovered([_p(2140.0, 4.1)], single, cont)            # curve reads 4.0 there
    assert not itf.uncovered([_p(2140.0, 3.9), _p(1000.0, 7.9, "continuous")], single, cont)


def test_kiyota_dc_copper_matches_table_iii():
    rec = itf.load_record()          # docs/validation/iron_factor_rederive.json
    for c in rec["dc_copper_check"].values():
        assert c["model_w"] == pytest.approx(c["table_w"], rel=0.15)
```
(`load_record()` reads `ROOT / "docs/validation/iron_factor_rederive.json"`; `main` copies Kiyota's `dc_copper_check` into the record. The last test fails until Step 4 writes the record.)
- [ ] **Step 2: Run, expect failure** — `PYTHONPATH=src python -m pytest tests/app/test_iron_factor_rule.py -q`.
- [ ] **Step 3: Implement** `tools/iron_factor.py` (standard library plus numpy; no srmcore import, so it reads records only). `kiyota_points` takes every point and variant with a non-null stroke, `f_hz = f_elec_hz`, `conduction` from the record; `materu_points` takes `nominal` and `shifted` of every row. `main` raises `SystemExit(1)` with the list when `uncovered` is not empty for the chosen curves.
- [ ] **Step 4: Run the tool** on the Task 5 records → `docs/validation/iron_factor_rederive.json`; tests pass.
- [ ] **Step 5: Stop point O2.** If `curves.all_machines.single[0][1] > curves.kiyota_only.single[0][1]` (a cross-check machine raises the band that holds the bike's strokes), stop and report both curves and the points that set them to the controller for the owner (O2). Also report the change against today's constants per node. Continue after the owner's choice (set `chosen` and re-run the tool).
- [ ] **Step 6: Commit** — `git commit -m "feat(tools): rule R2 iron factor from model AC copper corrected ratios"`

---

### Task 7: New constants, tests and version

**Files:**
- Modify: `src/srmapp/cooling.py:29-42` (constants and their comments), `src/srmapp/__init__.py` (0.17.0)
- Modify: `tests/app/test_cooling.py:72-81`, `tests/app/test_iron_factor_kiyota.py`

- [ ] **Step 1: Failing test first** — replace `tests/app/test_iron_factor_kiyota.py` with:
```python
import pytest

import iron_factor as itf
from srmapp.cooling import K_IRON_HI, K_IRON_HI_CONTINUOUS, k_iron_hi

REC = itf.load_record()
CURVES = REC["curves"][REC["chosen"]]
MACHINES = {"kiyota_16p3", "kiyota_15p5"} if REC["chosen"] == "kiyota_only" else None
POINTS = [p for p in REC["points"] if MACHINES is None or p["machine"] in MACHINES]


def test_constants_equal_record():
    assert K_IRON_HI == tuple(map(tuple, CURVES["single"]))
    assert K_IRON_HI_CONTINUOUS == tuple(map(tuple, CURVES["continuous"]))


def test_records_cover_both_modes():
    assert {p["conduction"] for p in POINTS} == {"single pulse", "continuous"}


@pytest.mark.parametrize("p", POINTS, ids=lambda p: f"{p['machine']}-{p['name']}-{p['variant']}")
def test_rated_factor_covers_corrected_ratio(p):
    assert k_iron_hi(p["f_hz"], continuous=p["conduction"] == "continuous") >= p["ratio"]
```
Run: fails on `test_constants_equal_record`.
- [ ] **Step 2:** Set the constants to the record's chosen curves. Rewrite the two comments to say what the numbers are now: "measured iron and other minus the model's AC copper (low estimate, exact proximity), over model iron, on the Kiyota 18/12 [and the cross-check machines]; rule R2 in docs/r3-loss-results.md; record docs/validation/iron_factor_rederive.json". Keep "held below 1740 Hz (no continuous point below it)" (O1 default).
- [ ] **Step 3:** Update the literals in `tests/app/test_cooling.py` lines 72 to 77 to the new node values (the interpolated 2140 Hz value is the mean of the two single-pulse nodes); keep lines 78 to 81 as they are.
- [ ] **Step 4:** `src/srmapp/__init__.py` → `__version__ = "0.17.0"`.
- [ ] **Step 5: Run** — `PYTHONPATH=src python -m pytest tests/app -m "not slow" -q` and `PYTHONPATH=src python -m pytest -m "not slow" --ignore=tests/app -q`. Both pass. (`tests/kiyota_thermal.py` is used by the slow V4 test only; it reads `k_iron_hi` and needs no edit.)
- [ ] **Step 6: Commit** — `git commit -am "feat(srmapp): iron factor without the AC copper double count, srmapp 0.17.0"`

---

### Task 8: Gate V4 re-run (controller, about 1 h, stop point O3)

- [ ] **Step 1:** `PYTHONPATH=src:tests python examples/kiyota_thermal_check.py --json /tmp/v4_new.json` in the memory-limited scope of Task 5.
- [ ] **Step 2:** Compare the nominal end-lump peak with the record `docs/validation/r5_v4_kiyota.json` (39.2192 K). If it moved: new `END_WINDING_PEAK_RESIDUAL = 39.5 / peak - 1` rounded as the old one (check the formula against the 0.007159 / 39.2192 pair in the record before using it), update `src/srmapp/cooling.py:62`, its comment, the record and `docs/validation/r5_v4_kiyota.json`; run `tests/app/test_thermal_network.py`. If the peak leaves 36.5 to 42.5 K or the residual turns negative: stop, report to the owner (O3).
- [ ] **Step 3: Commit** — `git commit -am "fix(srmapp): V4 residual after the iron factor change"` (only if it moved).

---

### Task 9: Acceptance — rated row diagnosis on the two finalists (controller)

- [ ] **Step 1:** New output folder (the old one is resumable and would skip every line):
```bash
systemd-run --user --scope -p MemoryHigh=20G -p MemoryMax=24G -p MemorySwapMax=4G -p OOMPolicy=stop -p KillMode=mixed \
  env PYTHONPATH=src python -u examples/rated_row_diagnosis.py \
  runs/bike-smoke-stack/setups/r15-jacket-1-d41eff3ddb1a.srm-setup.json \
  runs/bike-smoke-stack/setups/r15-jacket-2-0981911c9c8e.srm-setup.json \
  --out-dir runs/rated-row-diagnosis-k17 --cache-dir cache-bike
```
- [ ] **Step 2:** Read `runs/rated-row-diagnosis-k17/summary.md`. Record honestly, pass or fail: per design, which rows still fail alone, which windings pass `all`, and the failing speed and reason (`ho` hot spot, `no` no stroke). Compare with the old table (iron failed alone on all 24 windings). If designs still fail on `iron` alone, say so and give the stator electrical frequency and conduction mode at the failing speed, so the next step (research items 2 to 5) starts from evidence.
- [ ] **Step 3:** Put a compact copy of the summary under the rated row diagnosis entry in `docs/bike-v1-gates-results.md` ("after the iron factor re-derivation, srmapp 0.17.0").

---

### Task 10: Records, docs and merge

- [ ] **Step 1: `docs/r3-loss-results.md`**: new section "Iron factor without the AC copper double count (2026-12-03)": F1 (DC copper check table), F2 and F3 (stray), the AC copper per Kiyota point (low and low-frequency, skin and proximity) and per Materu row, raw and corrected ratios, rule R2, old and new curves, the cross-check outcome (and the O2 choice), the O1 default, accuracy against the owner's 10 to 15 % target (rated iron heat against measured iron-and-other minus AC copper at each Kiyota point; nominal still far outside). Mark the "open: no cited split of stray and AC copper loss" line in the 2026-11-29 section as half closed: AC copper is now removed; stray is still inside and stays (F3).
- [ ] **Step 2:** `CLAUDE.md`: the cooling paragraph values of `k_iron_hi` and `K_IRON_HI_CONTINUOUS`, srmapp 0.17.0 in the bike search paragraph, one sentence on rule R2 and the record. `docs/research/iron-loss-factor.md`: one line under the ranked plan that item 1 is done, with the record path.
- [ ] **Step 3:** Step report `docs/reports/bike-v1-iron-rederive.md` from `docs/reports/TEMPLATE.md` and a row in `docs/reports/README.md` (after CI is green).
- [ ] **Step 4:** Both fast suites pass (Global Constraints); push the branch, open the PR, wait for CI green, merge.
- [ ] **Step 5 (controller):** Notion project-history page (section and a dated row for the merge), Tracker rows (status, Status note), progress page lead and the wiki Owner summary in plain words with accuracy against the 10 to 15 % target. Delete `cache/kiyota` and `cache/materu` only after the records are on main.

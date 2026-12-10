# Boost rating and device-peak windings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every evaluated bike design reports its boost power (the most shaft power it holds for 10 s at about 355 V within the 170 A device peak) beside the normal 30 kW / 10 s rating; density-mode windings carry up to the 170 A device peak instead of a fixed 20 A/mm²; the bike study runs three coolings (jacket, spray-only nozzle rig, spray-only shaft rig).

**Architecture:** `Requirements` gains an optional `boost` block. The rating runs a second, peak-only pass on a `ThermalContext` whose requirements carry the boost bus voltage and duration; it gives a rated boost torque per rating speed (the same `_search` peak bracket, from the same continuous start), its binding (heat, current, voltage) and the boost kW/kg. Boost is an output, never a feasibility test. Density windings take `req.phase_current_a` as their current when it is set, capped by the peak screen density.

**Tech Stack:** Python 3.12+, pydantic, numpy, pytest; React/TypeScript for the design sheet line.

**Spec:** core spec `docs/superpowers/specs/2026-09-28-srm-core-engine-design.md` §11 row 2026-12-10 (boost and cooling placeholders) and §10 item "[Bike v1] Boost and cooling"; owner answers 2026-12-11 below.

## Global Constraints

Owner answers, 2026-12-11:
- O1. Boost is an **output**: per rating speed, the largest shaft torque held for `boost.duration_s` at `boost.bus_voltage_v` within the winding current limit; 40 kW is shown as pass/fail beside it and never makes a design infeasible or changes the ranking.
- O2. Boost speeds: the same rating speeds as the normal peak (`rating_speeds(req)`, base speed = top/3 for the bike).
- O3. No fixed 20 A/mm²: in density mode with `phase_current_a` set, every winding carries `phase_current_a` (the 170 A device peak, then `turns.ripple_limited`), so the 10 s heat check sets the usable density. A winding whose peak density `phase_current_a / (copper_area * paths)` exceeds the peak screen (`j_peak_max`, default `J_PEAK_SCREEN` 80 A/mm²) is left out (it would leave the map range). Without `phase_current_a`, density mode is unchanged (`J_PEAK`).
- O4. The inverter limit stays 170 A; a boost (or normal peak) limited by it is reported (binding `current`).
- O5. Bike coolings: `jacket` (today's default `CoolingSetup()`), `spray_nozzle` and `spray_shaft`: `{"jacket": null, "end_spray": {"inlet_c": 60.0, "flow_m3s": 6.67e-5, "rig": "nozzle_hairpin" | "shaft_spray"}}`. With spray there is no water jacket (owner). The spray-only cases have no stator cooling path apart from the housing to still air; every spray-only result carries the note "spray-only: no direct stator cooling modelled (owner's final cooling sprays the stator too); continuous rating is pessimistic".
- Bike requirement values: `peak_duration_s` 10.0; `boost` = `{"power_w": 40000.0, "bus_voltage_v": 355.0, "duration_s": 10.0}` (355 V is an estimate: 96 NMC cells at about 50 % charge under load).
- `Boost` model (frozen, extra forbid): `power_w > 0` (the reference for pass/fail), `bus_voltage_v > 0`, `duration_s > 0`. `Requirements` validator: `boost.bus_voltage_v` must not exceed `max_bus_voltage_v` when that is set.
- The normal rating, its numbers and every existing test stay unchanged when `boost` is None and `phase_current_a` is None. Copper/aluminium, the RSS stack rules S1 to S7 and the worst case are untouched.
- Version bumps: srmapp 0.20.0, srmweb and `web/` 0.14.0; srmcore unchanged. No map hash or `ENGINE_REVISION` change.
- Every comment explains the code as it is (no plan history). SI units internally.

## Review Focus

1. A design with `boost` None and density mode without `phase_current_a` must give bit-identical evaluations (regression on the existing evaluate and thermal tests).
2. The boost pass must use the boost bus voltage in every stroke and envelope it solves, and must not share the stroke cache with the normal pass (key on voltage).
3. Boost binding: `current` when the bracket top is the envelope and the top stroke's peak current is at the winding current limit (within 1 %); `voltage` when the bracket top is the envelope and the current is below the limit; `heat` when the 10 s hot spot sets it. Zero torque over the limit gives boost 0 with binding `heat`.
4. Device-peak density windings that would exceed the map's peak screen are dropped, never extrapolated.
5. A study line for a spray-only design carries the spray-only note, and resume of an older study folder is refused as today (run hash changes with the requirements).

---

### Task 1: Density windings carry the device peak

**Files:** Modify `src/srmapp/sizing/winding.py` (`density_windings`, `fixed_winding`), `src/srmapp/turns.py` (`choose_turns` passes the cap; `ripple_note`'s `own`). Test: `tests/app/test_app_device_peak.py`.

**Interfaces:** Produces `density_windings(p, req, j_peak, max_turns=DENSITY_MAX_TURNS, j_peak_max=J_PEAK_SCREEN)`: with `req.phase_current_a` set, current = `req.phase_current_a` for every (turns, paths) whose `phase_current_a / (area * paths) <= j_peak_max`; otherwise unchanged.

- [ ] Step 1: tests: (a) with `phase_current_a=170`, every density winding's current is 170.0 and its peak density is at most 80e6; (b) without `phase_current_a`, the list equals the old one exactly (compare against `current == j_peak * area * paths`); (c) `fixed_winding` density mode with `phase_current_a` carries 170 A and raises `ValueError` naming `turns` when the density exceeds the cap; (d) `ripple_note` uses `phase_current_a` as `own` in density mode with a device peak.
- [ ] Step 2: run, expect FAIL. Step 3: implement. Step 4: run the new tests and `tests/app -m "not slow"` parts that touch turns and windings (`tests/app/test_app_turns.py`, `tests/app/test_app_winding*.py`); fix tests whose literals depend on the old density-mode current only if the test sets `phase_current_a` (say which in the report).
- [ ] Step 5: commit `feat(srmapp): density-mode windings carry the device peak current`.

### Task 2: Boost requirement and rating

**Files:** Modify `src/srmapp/requirements.py` (`Boost`, `Requirements.boost`), `src/srmapp/thermal.py` (boost pass, `SpeedRating`-compatible boost records, binding), `src/srmapp/evaluate.py` (`Evaluation` boost fields), `src/srmapp/__init__.py` version 0.20.0. Test: `tests/app/test_app_boost.py` (use the cheapest existing rated-evaluation fixture in `tests/app`; grep for `rate_context` / `thermal=True` fixtures; mark slow only if no fast fixture exists, and say so).

**Interfaces:**
- `Boost(power_w, bus_voltage_v, duration_s)`; `Requirements.boost: Boost | None = None`.
- `BoostRating(rpm, torque_nm, power_w, binding: Literal["heat", "current", "voltage"], hot_spot: HotSpot, start_nm)` (frozen dataclass in `thermal.py`).
- `Rating.boost: tuple[BoostRating, ...] = ()` (rated set, the statistical stack as the normal peak) and `Rating.boost_nominal: tuple[BoostRating, ...] = ()`.
- `Evaluation.boost_kw_per_kg` (lowest rated boost power over the speeds / mass, NaN without boost), `boost_min_kw`, `boost_meets` (bool | None: lowest rated boost power >= `boost.power_w`), `boost_binding` (binding at the speed of the lowest boost power, "" without boost).

- [ ] Step 1: tests: `Boost` validation (above `max_bus_voltage_v` refused); a rating with `boost` None has `boost == ()` and equal normal numbers; with `boost` set: every boost record's speeds equal the normal rated speeds, the boost torque is at least the normal rated peak torque at the same speed when the boost voltage is higher and the durations are equal (monotone in voltage; strict check only where the normal peak's binding is not heat), the boost pass solved strokes at the boost voltage (assert through the context's stroke keys or a spy on `min_copper_stroke`'s `bus_voltage` argument), `boost_meets` follows `boost.power_w`, binding `current` reproduced on a case whose envelope is current-limited.
- [ ] Step 2: run, expect FAIL.
- [ ] Step 3: implement: a `ThermalContext` for the boost with `req.model_copy(update={"bus_voltage_v": b.bus_voltage_v, "peak_duration_s": b.duration_s})`, sharing the mesh, domain, network cache and rescaled map with the normal context (no new map, no second `build_machine_mesh`), with its own stroke and envelope caches. Per speed: start state = the steady state at the required continuous torque at that speed (as the normal peak, rule unchanged), then the peak bracket of `_search` up to the boost envelope shaft top; the rated set uses `rate_speed_stack`'s peak function, the nominal set `rate_speed`'s. Binding as Review Focus 3. Notes: one line per evaluation stating the boost voltage is an estimate when it differs from `bus_voltage_v`.
- [ ] Step 4: run new tests plus `tests/app/test_app_evaluate.py tests/app/test_thermal*.py -m "not slow"`; all pass. Measure and report the extra rating time on the fixture (seconds and strokes, boost vs normal).
- [ ] Step 5: commit `feat(srmapp): boost rating (10 s at the boost bus voltage) as an output`.

### Task 3: Study lines, bike specs and CLI

**Files:** Modify `src/srmapp/study.py` (`design_line`: `boost_kw_per_kg`, `boost_min_kw`, `boost_meets`, `boost_binding`, `cooling_note`), `src/srmapp/bike_search.py` (`report` prints boost kW, kW/kg, meets, binding per winner), `examples/bike_search.json` and `examples/bike_search_smoke.json` (O5 coolings, `peak_duration_s` 10, `boost`). Test: extend `tests/app/test_app_study*.py` / `tests/app/test_app_bike_search*.py` (grep the existing names).

- [ ] Step 1: tests: a design line from a boost evaluation carries the four boost fields; a spray-only line carries the O5 note; both example specs validate and hold three coolings, `peak_duration_s` 10 and the boost block; the web bike preset (`GET /api/studies/presets/bike`) returns them.
- [ ] Step 2 to 4: FAIL, implement, PASS (`tests/app -m "not slow" -k "study or bike"`, `tests/web -k preset`).
- [ ] Step 5: commit `feat(srmapp): boost and spray-only coolings in the bike study`.

### Task 4: Web: boost in the result views

Use the shadcn and modern-web-guidance skills. **Files:** `src/srmweb/results.py` (`EvaluationOut` boost fields, None for older evaluations), `src/srmweb/schemas.py` if study lines are typed there, `src/srmweb/__init__.py` 0.14.0, `web/package.json` 0.14.0, regenerate `web/openapi.json` and `web/src/api/schema.ts` (`python -m srmweb.openapi web/openapi.json; cd web; npm run gen:api`), the study design sheet and gallery card (`web/src/components/` study files: grep "rated_peak_kw_per_kg"), the Thermal tab per-speed table (one "Boost" column: torque, kW, binding; "–" when absent). Tests: vitest next to the touched components; `tests/web` route test for the new fields.

- [ ] Step 1 to 4: tests first, then implement; `npx vitest run`, `npm run build`, `python -m pytest tests/web -m "not slow" -q`.
- [ ] Step 5: commit `feat(web): boost power in the design sheet, gallery and Thermal tab`.

### Task 5: Docs

**Files:** `CLAUDE.md` (srmapp paragraph: boost and device-peak density windings; versions), `docs/bike-search.md` (coolings and boost), `docs/bike-v1-gates-results.md` (a short "Boost and device peak" section: what changed; results follow the study).
- [ ] Commit `docs: boost rating and device-peak windings`.

After merge (controller): smoke study in the web app with `examples/bike_search_smoke.json`, then the full bike study; step report `docs/reports/bike-v1-boost.md` with the comparison against today's winner (2.08 EM, 1.87 rated, 1.00 continuous kW/kg).

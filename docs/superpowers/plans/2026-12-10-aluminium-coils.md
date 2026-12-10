# Aluminium coils Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A design can use aluminium (alloy 1350-O) coils instead of copper, in the search, a study and a case, with resistance, mass and thermal network following the coil material.

**Architecture:** `RegionMaterials.coil` already selects the conductor, and resistance, AC copper loss and copper mass already read it. Only the thermal network and the cooling coefficients still load `"copper"` by name. Add the material file, make those two places read `machine.materials.coil`, and test.

**Tech Stack:** Python 3.12+, pydantic, pytest.

**Spec:** none apart from this plan; owner decision 2026-12-10 ("add aluminium coils as a small PR before stage 2"), research `docs/research/srm-power-density-levers.md` (lever: aluminium coils).

## Global Constraints

- Material name `aluminium_1350`, file `src/srmcore/materials/data/aluminium_1350.json`, kind `conductor`, same layout as `copper.json`.
- Electrical values (NBS Handbook 109, "Aluminum Wire Tables", 1972, Table 1, printed p. 5, PDF p. 13, column EC-O 61.8 %): resistivity 2.7898e-08 ohm m at 20 degC, temperature coefficient 0.00408 per degC at 20 degC, density 2703 kg/m3 (same table, row "Density at 20 degC"). Cross-check printed: Kanthal 1350 Aluminum datasheet (2021-02-04): 0.00408, 2.703 g/cm3, 61.8 % IACS.
- Thermal block, `confidence` "C", `temperature_c` 25.0:
  - `specific_heat` 896.9 J/(kg K): NIST-JANAF (Chase 1998, NIST Chemistry WebBook, aluminum, solid, Cp 24.20 J/(mol K) at 298 K) divided by 26.9815 g/mol; pure aluminium, 1350 is 99.5 % Al.
  - `expansion` 23.8e-06 1/K: MWS Wire "Aluminum and Aluminum Alloys" data sheet (mwswire.com, 2024-01), row 1350(EC), "Coefficient of linear expansion (um/m at 20 degC) 23.8".
  - `conductivity` 256.0 W/(m K): no printed value was reachable. Derived by Wiedemann-Franz, k = L0 T / rho, L0 = 2.44e-08 W ohm/K2 (Sommerfeld), T = 293.15 K, rho = 2.7898e-08. The provenance string must say it is derived, not measured, and that measured Lorenz numbers of aluminium are lower, so the value is likely high (optimistic sign).
- Provenance strings carry the source, page or table and date as in `copper.json`.
- `copper.json` and every copper number stay unchanged. No map hash, engine digest or `ENGINE_REVISION` change (material JSON is outside the digest; thermal blocks are outside `material_digest`).
- No web form change. A study selects it with `settings.materials = {"stator": ..., "rotor": ..., "coil": "aluminium_1350"}` (already accepted by `srmapp.study`).

## Review Focus

1. A copper design must give bit-identical thermal, cooling and evaluation numbers before and after (the refactor must not change copper).
2. An aluminium design's end-winding lump capacity and coil capacity use aluminium density x specific heat, not copper's.
3. The cooling `cross_wire` row and the Milton winding conductivity use the coil material's conductivity.
4. `available_materials()` lists the new file and every library test that enumerates materials still passes.
5. A material without a thermal block used as a coil gives a clear `ValueError`, as an iron without one does.

---

### Task 1: Aluminium 1350 conductor and coil-material thermal network

**Files:**
- Create: `src/srmcore/materials/data/aluminium_1350.json`
- Modify: `src/srmapp/thermal_network.py:56` (and its uses of `copper` in lines 84, 103, 106, 111)
- Modify: `src/srmapp/cooling.py:226`
- Modify: `docs/r5-sources.md` (one row in the thermal-properties table section for the aluminium winding, grade C, with the derivation note), `CLAUDE.md` (one sentence in the R5b/thermal paragraph: coil properties follow `materials.coil`; `aluminium_1350` exists)
- Test: `tests/materials/test_aluminium.py`, `tests/thermal/test_thermal_coil_material.py`

**Interfaces:**
- Produces: material `aluminium_1350`; `build_network` and `coefficients` read `load_material(machine.materials.coil)`.

- [ ] **Step 1: Write failing tests**
  - `test_aluminium_loads`: `load_material("aluminium_1350")` is a `ConductorMaterial`; resistivity 2.7898e-8, coefficient 0.00408, density 2703.0, thermal conductivity 256.0, specific heat 896.9, expansion 23.8e-6, confidence "C".
  - `test_aluminium_resistance_and_mass`: for `make_8_6` with `materials.coil="aluminium_1350"` vs copper (same turns and conductor area), `series_resistance` ratio at 120 degC equals the ratio of `resistivity_at(120)` to 1e-12, and `copper_mass` ratio equals 2703/8890 to 1e-12.
  - `test_network_uses_coil_material`: build the 8/6 network (reuse the fixture pattern of an existing `tests/thermal` or `tests/app` network test) once with copper and once with aluminium; every coil element capacity and every end-winding lump capacity scales by (2703 x 896.9) / (8890 x 385.2) to 1e-12.
  - `test_cooling_uses_coil_material`: `coefficients(...)` winding conductivity with aluminium equals `milton_k(fill, 256.0, resin, xi)`, and at the `cross_wire` end equals `hashin_shtrikman_lower(fill, 256.0, resin)`.
  - `test_copper_unchanged`: the copper network and coefficients equal those built with the old literal `"copper"` path (compare against values computed in the test from `load_material("copper")` explicitly).
- [ ] **Step 2: Run, expect FAIL** (`python -m pytest tests/materials/test_aluminium.py tests/thermal/test_thermal_coil_material.py -q`; missing material).
- [ ] **Step 3: Implement.** Write the JSON with the Global Constraints values. In `thermal_network.py` replace `load_material("copper")` by `load_material(machine.materials.coil)` and rename the local to `conductor`; raise `ValueError(f"coil material {name} has no thermal data")` when `.thermal` is None or `.thermal.specific_heat` is None. In `cooling.py` line 226 load `machine.materials.coil` the same way; update its comment.
- [ ] **Step 4: Run the new tests and the affected suites:** `python -m pytest tests/materials tests/thermal tests/app/test_app_cooling*.py tests/app/test_app_thermal*.py -q -m "not slow"` (use `PYTHONPATH=src` in a worktree). Expected: all pass.
- [ ] **Step 5: Commit** `feat(srmapp,srmcore): aluminium 1350 coils; thermal network and cooling follow the coil material`.

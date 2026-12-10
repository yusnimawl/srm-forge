# Aluminium coils

Merged 2026-12-10, PR #59. No version changed (srmcore 0.8.0, srmapp 0.19.0, srmweb and `web/` 0.13.0).
Plan `docs/superpowers/plans/2026-12-10-aluminium-coils.md`. Research `docs/research/srm-power-density-levers.md`.

## Goal

Let a design use aluminium coils instead of copper, to cut active mass (copper is 37 % of the bike winner's 16 kg). Done when merged with CI green and one aluminium bike study is run.

## What shipped

- Material `aluminium_1350` (alloy 1350-O, 61.8 % IACS), `src/srmcore/materials/data/aluminium_1350.json`.
- `srmapp.thermal_network.build_network` and `srmapp.cooling.coefficients` read the coil material from `machine.materials.coil`. Resistance, AC loss and coil mass already did.
- A coil material without thermal data gives a `ValueError`.
- A study picks aluminium with `settings.materials.coil = "aluminium_1350"`. The web form has no coil field yet.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Coil and end-winding capacity, aluminium over copper | (2703 x 896.9) / (8890 x 385.2), to 1e-12 | `tests/thermal/test_thermal_coil_material.py` |
| Copper network and coefficients | unchanged | same file |
| Resistance ratio at 120 degC, mass ratio | resistivity ratio, 2703 / 8890, to 1e-12 | `tests/materials/test_aluminium.py` |

## Decisions

- 2026-12-10, owner: add aluminium coils as a small PR before Generate stage 2.
- 2026-12-10, builder: thermal conductivity 256 W/(m K) is derived by Wiedemann-Franz (Sommerfeld Lorenz number) from the cited resistivity, grade C. No printed value was reachable. Measured Lorenz numbers of aluminium are lower, so the value is likely about 10 % high (optimistic).
- 2026-12-10, builder: specific heat 896.9 J/(kg K) is pure aluminium (NIST-JANAF at 298 K); 1350 is 99.5 % Al.

## Open after this step

- One aluminium bike study (tracker row "Aluminium coils (alloy 1350) in the tool").
- A printed thermal conductivity for 1350 to replace the derived value.
- A coil-material field on the Generate form.

## Evidence

CI run 48432622425 on the PR: all fast parts and the web job green. `tests/materials` 99 passed; thermal, cooling, thermal-network, thermal-load and thermal-stack tests passed. Review by the planner on the diff.

# Magnetic design: alternating coil polarity

Merged 2026-12-18, PRs #72 and #73. Versions after the merge: srmapp 0.27.0 (srmcore stays 0.8.0 with a new design field; srmweb and `web/` unchanged except `web/openapi.json`).
Detailed results `docs/validation/coupling/polarity/summary.md`.

## Goal

Test whether the coil polarity pattern cuts the coupling loss, as Deng et al. measured on a 12/10 machine, and let a study search with the better pattern. Done when the design and the search can set the polarity and its effect is measured on study F's two overlap designs.

## What shipped

- `RadialSRMParams.coil_polarity`: "grouped" (default, N N N N S S S S on the 8/6, left out of the JSON so design hashes stay) or "alternating" (each odd position in a group flipped: N S N S S N S N on the 8/6). `topology/radial.py` flips the coil sides; the engine digest pin follows, `ENGINE_REVISION` stays 1.
- `SearchSettings.coil_polarity` and the study and bike-spec setting `coil_polarity` give every candidate that polarity; `study.run_hash` adds it when not grouped (PR #73).
- `GoalSettings.max_passes` up to 16 (was 8), for the 6 to 9 pass climb of the coupled check.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Settled coupled output over need, grouped to alternating, 15aa | base 0.535 to 0.676, top 0.644 to 0.783 | cloud, screening, 12 passes |
| Same, 2d89 | top 0.504 to 0.660; base unsettled at 24 passes | same |
| Gain from alternating poles | +22 to 31 % settled; +12 to 17 % on the first all-phase pass | same |
| Single-phase maps | equal under both patterns (only phase A excited) | – |

## Decisions

- 2026-12-18, owner: "Test polarity", then "Merge and run study".
- 2026-12-18, builder: the default stays grouped so every stored design keeps its hash.

## Open after this step

- No design reaches the 1.12 gate yet; the best point is 0.78. A study ranked on coupled output with alternating poles runs next (tracker row "Generative magnetic design").
- The search ranks on single-phase maps, where polarity plays no part; thicker back iron may help (these yokes are 6.6 and 9.3 mm).

## Evidence

PR #72: CI green on 1c48a8a (9 jobs). PR #73: CI green on b459018 (9 jobs); local generator, study, goals, pipeline, layering and web study tests, 189 passed.

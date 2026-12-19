# Study setup files carry the study's winding limits

Merged 2026-12-19, PR #74. Versions after the merge: srmapp 0.27.1 (srmcore, srmweb and `web/` unchanged).
Detailed results `docs/validation/coupling/full-accuracy/summary.md`.

## Goal

A case opened from a study (setup file, Make case, finalist rating) should choose its winding under the same limits as the study. Done when a magnetic-only study's `j_limit` reaches the case and CI is green.

## What shipped

- `study.finalist_inputs` passes the study's `margin`, `j_peak`, `j_limit` and `j_peak_max` into `CaseInputs` where they differ from the `SearchSettings` defaults. Studies that keep the defaults get the same setup files as before.
- Test `test_finalist_inputs_carry_the_study_j_limit`.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Study H design e460d8d749db-s0 before the fix | winding chosen at 40 A/mm² (159 turns, 4 paths); no stroke reached the full ask | LattePanda, full mesh |
| Same design with the study's 20 A/mm² | 125 turns, 4 paths (the study's 31.25 equivalent turns); reaches the ask | same |

## Decisions

- 2026-12-19, owner: "If pass, merge".
- 2026-12-19, builder: limits equal to the search defaults stay unset, so other studies' setup files do not change.

## Open after this step

- The goal settings (single pulse, coupled passes) are not case inputs, so a case still evaluates with continuous conduction and without the coupled gate (tracker row on single-pulse cases).

## Evidence

CI on the PR head 5511ca0: 9 jobs green. Locally: study, bike search, study goals and web study tests, 189 passed.

# Magnetic design: stack length stops at the bending limit

Merged 2026-12-16, PR #70. Versions after the merge: srmapp 0.25.0 (srmcore, srmweb and `web/` unchanged).
Detailed results `docs/coupling-results.md`, "Single-pulse studies A to C".

## Goal

Stop the stack solve and the stage-2 stack sweep at a stack whose shaft fails the bending check. In the single-pulse study with no length limit (study C), 9 of 12 final stacks failed bending because both steps ran to 1.2 x the outer diameter. Done when solved and swept stacks pass bending and the suites pass.

## What shipped

- `srmapp.limits.bending_stack_top(machine, req, top)`: the longest stack at most `top` that does not fail `bending_limit`. It bisects to `BENDING_STACK_TOL` (1e-6) x top on the passing side; it returns `top` when that passes or the check cannot run, and 0.0 when no stack passes. The first bending speed falls as the stack grows, so one boundary exists.
- `generator.sample_candidates(stack_solve=True, bending_cap=True)`: each candidate's top stack is cut to that boundary after the validity and fit checks, so the drop counts do not change. A candidate that fails at every stack keeps the length top, so the search's limit check rejects it.
- `evaluate_stage2`: the stack sweep runs to the smaller of `generator.stack_top` and the bending boundary (only when the sweep has more than one stack).
- `study.backfill` samples lines written before srmapp 0.25.0 without the cut, so their candidate ids and cached maps still match.
- The stack-solve note reads "not reached at the top stack (length or bending limit)". CLAUDE.md and `docs/bike-search.md` describe the new top.

## Results

| Check or measurement | Value | Where measured |
| --- | --- | --- |
| Study C final stacks that fail bending (before this fix) | 9 of 12, margins 0.68 to 1.25 against 1.3 | LattePanda, srmapp 0.24.0 |
| Time added by the cut | about 0.2 to 0.4 s per candidate (24 s against 2.6 s for 120 candidates) | local, `sample_candidates` |
| Effect on electromagnetic numbers | none: the cut changes only which stacks are solved | – |

## Decisions

- 2026-12-16, owner: "Merge when green".
- 2026-12-16, builder: backfill keeps the old sampling for lines written before 0.25.0, because the cut changes candidate ids.

## Open after this step

- No note says when bending cuts the sweep below the evaluated stack.
- The bending span uses the 15 mm per side placeholder (`SPAN_ALLOWANCE`), and Dunkerley reads high (the unsafe sign); a shaft and bearing model is a HANDOFF item.
- Study D (aluminium coils, base share 0.65, seeds 1 to 3) runs on srmapp 0.24.0, so its stacks are not cut yet.

## Evidence

CI on the PR head 2c8c549: 9 jobs green (fast suite on 3.12 and 3.14 in four parts, web). Local before the push: limits, generator, sweep, backfill, study, pipeline, stack solve, bike search and web backfill tests, 193 passed. An independent review found two real faults (the cut ran before validation and moved fit drops into validator drops; backfill of older studies would have lost their candidates), both fixed before the PR.

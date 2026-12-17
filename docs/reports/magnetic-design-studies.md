# Magnetic design: single-pulse studies A to G

Written 2026-12-17, the summary of the magnetic design work before the handoff (owner, 2026-12-17: "Write up and hand off"). No code change: the studies ran on srmapp 0.24.0 (A to D) and 0.25.0 (E to G) on the runner. Plan `docs/superpowers/plans/2026-12-13-magnetic-design.md`. Detailed results `docs/coupling-results.md`, sections "Results after PR #68" to "Single-pulse study G".

## Goal

Find a stator and rotor that meet the bike requirement on magnetic numbers alone, with phase coupling counted (owner, 2026-12-12). A current-density cap of 20 A/mm² RMS and the 170 A device peak stand in for heat (owner, 2026-12-14). A design passes when both goal points reach 1.12 of the requirement before coupling and its coupled strokes settle.

## What shipped

- Phase coupling in the drive check: PR #64 (coupled stroke), PR #67 (coupling check fix), PR #68 (joint coupled stroke). Reports `coupled-stroke.md`, `joint-coupled-stroke.md`.
- Four goals, the stack sweep and magnetic-only studies: PRs #65 and #66. Reports `magnetic-goals-backend.md`, `generate-2.md`.
- Single-pulse search: PR #69 (`goals.single_pulse`). Report `single-pulse-search.md`.
- Stack solve and sweep stop at the bending limit: PR #70. Report `bending-stack-top.md`.
- Seven single-pulse studies with aluminium coils (A to G), recorded in `docs/coupling-results.md`.

## Results

The worst ratio is the lower of torque at base speed over the required peak torque and power at top speed over the required peak power. A design needs 1.12.

| Study | Change from the one before | Stacks | Best worst ratio | Best design | Binds |
| --- | --- | --- | --- | --- | --- |
| A | aluminium, ratio 15, base speed 0.5 x top | 12 | 1.046 | 8/6, 12.6 kg, 152 mm | no stroke at base, bending |
| B | base speed 0.65 x top | 12 | 1.081 | 8/6 | |
| C | no length limit (stack up to 1.2 x OD) | 12 | 1.054 | 190 mm stack | bending (9 of 12) |
| D | B with 3 seeds, 180 candidates | 44 | 1.102 | 8/6, 15.9 kg, 140 mm | power at top |
| E | ratio 12 (top 15 912 r/min), bending-limited stack | 44 | 1.087 | 8/6, 13.3 kg, 150 mm | power at top |
| F | E at a 355 V bus | 64 | 1.109 | 8/6, 8.4 kg, 148 mm, 53 turns on 2 paths, 117 A | power at top |
| G | F with 250 A and 30 A/mm² (a test only) | 128 | 1.121 to 1.128 before coupling | 6/4 24.6 kg; 12/8 15.7 kg | power at top; both fail after coupling |

- Power at top speed binds on every best design from D on. Torque at base on the best designs is 1.09 to 1.90.
- A longer stack, a 20 % lower top speed, an 18 % higher bus voltage and higher current caps each move power at top by 0.05 or less.
- In G neither cap is reached: the winding current is 61 to 80 % of 250 A (held by the ripple limit) and the RMS density 18 to 44 % of 30 A/mm².
- The two G stacks above 1.12 lose 12 to 15 % at base speed to phase coupling (one does not settle).
- On single pulses the coupling check settles at -2 to -5 % (2026-12-15 probe on three earlier designs). With every phase on (continuous conduction) it does not settle, also after PR #68, because the iron cross-saturates.

Accuracy against the owner's 10 to 15 % target: the EM model is 15 % off on La and psi_max and 19.2 % on peak torque. The 0.01 to 0.03 gaps above sit well inside that error, so a ranking between close designs is more reliable than any absolute ratio (inferred; no source measures how much more).

## Decisions

- 2026-12-12, owner: magnetic design before more heat or cooling work, with phase coupling built in.
- 2026-12-14, owner: 20 A/mm² RMS cap for magnetic-only studies (provisional until slot oil cooling is modelled).
- 2026-12-15, owner: search low-overlap (single-pulse) designs.
- 2026-12-16, owner: aluminium coils; base speed 9 000 to 13 000 r/min is fine; a no-length-limit study; a check at 355 V; a test with the caps lifted.
- 2026-12-17, owner: write up and hand off.

## Open after this step

- No design meets the bike requirement on single pulses. The limit is the single pulse at top speed: the pulse is too short for the bus voltage to build more flux (the runner's reading after G, not tested by a separate run). Next lever: allow phase overlap at the top-speed point only. HANDOFF section 6.1 gives the code change and the first check. Tracker row "Generative magnetic design of the stator and rotor".
- The coupling check does not settle with every phase on (HANDOFF 6.1b). The overlap check on study F's two best designs (2026-12-17) shows overlap lifts uncoupled power at top to 1.375 and 1.450, but the coupled stroke does not settle and reads 0.78 to 0.80, so the joint stroke comes before overlap at top speed.
- Optimiser, free-shape poles, critical speed model, slot oil cooling, full-accuracy finalists: HANDOFF sections 6.3 to 6.7.

## Evidence

- The studies ran in the web app on the runner (LattePanda). Summaries are in `runs/single-pulse-al/*-summary.md` there; run outputs are not committed.
- PRs #64 to #70 merged with CI green. The whole test suite passed on the LattePanda on main 548f673 on 2026-12-17 (2767 passed, 1 skipped, 7 h 51 min).

# Roadmap step reports

Each report describes the result at merge time. Use the [project history](https://app.notion.com/p/41d7b4b6b24e813abe64e25d1cae8)
for chronology and the result files for details. Read the
[20 December review](../reviews/2026-12-20-recovery-review.md) before interpreting the bike results.

| Step | Name | Merged | PR | Report |
| --- | --- | --- | --- | --- |
| Rev B M01 | Conditional high-speed audit | 2026-12-31 | #76–#79 | [m01.md](m01.md) |
| R1 | UI reskin and label rename | 2026-10-13 | not recorded | [r1.md](r1.md) |
| R2 | DXF round trip | 2026-10-16 | not recorded | [r2.md](r2.md) |
| R3 | Losses and drive tail | 2026-10-20 | #4 | [r3.md](r3.md) |
| R3b | Run report | 2026-10-20 | #5 | [r3b.md](r3b.md) |
| R3c | Cut-edge build factor | 2026-10-20 | #7 | [r3c.md](r3c.md) |
| R4 | End effects | 2026-11-05 to 2026-11-06 | #18 to #20 | [r4.md](r4.md) |
| R5 | Thermal ratings and rotor stress | 2026-11-28 | #23, #24, #34, #35, #41, #43, #46 | [r5.md](r5.md) |
| R5a | Thermal solver and rotor stress core | 2026-11-09 | #23 | [r5a.md](r5a.md) |
| R5b | Cooling options, thermal network and ratings | 2026-11-09 | #24 | [r5b.md](r5b.md) |
| R5c | Ratings replace j_limit | 2026-11-19 | #34 | [r5c.md](r5c.md) |
| R5d | Thermal tab | 2026-11-22 | #35 | [r5d.md](r5d.md) |
| R5e V0 and V2 | Thermal input readings and Faiz comparison | 2026-11-24 to 2026-11-26 | #41, #43 | [r5e.md](r5e.md) |
| R5e V4 (Bike v1, part 2) | Peak-heat check V4 | 2026-11-28 | #46 | [r5e-v4.md](r5e-v4.md) |
| R6d | Optimisation research | 2026-11-06 | #21 | [r6d.md](r6d.md) |
| R8a | Control software-in-the-loop | 2026-10-20 | #6 | [r8a.md](r8a.md) |
| R8b | Control HIL | 2026-10-29 | #8 | [r8b.md](r8b.md) |
| Bike v1, part 3 | Continuous conduction in the drive model | 2026-11-27 | #44 | [bike-v1-2.md](bike-v1-2.md) |
| Bike v1, part 0 | Gates and ranking | 2026-11-28 | #47 | [bike-v1-0.md](bike-v1-0.md) |
| Bike v1, part 1 | Speed checks | 2026-11-28 | #47 | [bike-v1-1.md](bike-v1-1.md) |
| Bike v1, rating speed-up | Warm-started strokes, assumed expansion | 2026-11-29 | #48 | [bike-v1-speedup.md](bike-v1-speedup.md) |
| Bike v1, part 4 | Bike search command | 2026-11-29 | #49 | [bike-v1-4.md](bike-v1-4.md) |
| Bike v1, iron factor | Refined current grid, conduction-mode iron factor | 2026-11-29 | #50 | [bike-v1-iron-grid.md](bike-v1-iron-grid.md) |
| Bike v1, loss-only search | Loss-only search, finalist rating, setup export | 2026-11-30 | #51 | [bike-v1-loss-only.md](bike-v1-loss-only.md) |
| Bike v1, rating memory | Rating memory fix, finalist interruption rule | 2026-11-30 | #52 | [bike-v1-rating-memory.md](bike-v1-rating-memory.md) |
| Bike v1, stack solve | Stack-length solve per lamination | 2026-11-30 | #53 | [bike-v1-stack-solve.md](bike-v1-stack-solve.md) |
| Bike v1, iron factor re-derivation | Iron factor without the AC copper double count, per-machine nodes | 2026-12-04 | #54 | [bike-v1-iron-factor.md](bike-v1-iron-factor.md) |
| Bike v1, statistical stack | Rated set as a root-sum-square stack, worst case beside | 2026-12-05 | #55 | [bike-v1-rss-stack.md](bike-v1-rss-stack.md) |
| Bike v1, stroke pruning | Search deletes each step's strokes, stops at 60 GB free | 2026-12-05 | #56 | [bike-v1-stroke-pruning.md](bike-v1-stroke-pruning.md) |
| Generate stage 1 | Bike search as a study in the web app, server monitor, CLI as a client | 2026-12-10 | #58 | [generate-1.md](generate-1.md) |
| Aluminium coils | Aluminium 1350 coil material; thermal network and cooling follow the coil material | 2026-12-10 | #59 | [aluminium-coils.md](aluminium-coils.md) |
| Bike v1, boost and device peak | Boost power as a 10 s output at 355 V; coils up to the 170 A device peak; spray-only coolings | 2026-12-11 | #60 | [bike-v1-boost.md](bike-v1-boost.md) |
| Bike v1, shared search | One search across cooling options | 2026-12-11 | #61 | [shared-cooling-search.md](shared-cooling-search.md) |
| Bike v1, bearing and gap | Bearing preload derating, SKF 7005 in the bike specs, gap closure over every rated speed | 2026-12-11 | #62 | [bike-v1-bearing-gap.md](bike-v1-bearing-gap.md) |
| Magnetic design part A, coupled stroke | Phase-to-phase mutual flux re-checked in an all-phase stroke | 2026-12-13 | #64 | [coupled-stroke.md](coupled-stroke.md) |
| Magnetic design part B backend | Four coupled goals, stack sweep, magnetic-only studies with a current-density cap, backfill | 2026-12-14 | #65 | [magnetic-goals-backend.md](magnetic-goals-backend.md) |
| Magnetic design part B web | The four goals on cards, sheet, compare table and plots, stack-sweep lines, Magnetic only switch, Add goal values button | 2026-12-14 | #66 | [generate-2.md](generate-2.md) |
| Coupling check fix | The coupling check lowers the torque asked in 1 % steps until a stroke exists and prints the share reached | 2026-12-14 | #67 | [coupled-stroke.md](coupled-stroke.md) |
| Magnetic design, joint coupled stroke | All phase voltage equations solved together in the coupled check; does not settle on the bike designs yet | 2026-12-15 | #68 | [joint-coupled-stroke.md](joint-coupled-stroke.md) |
| Magnetic design, single-pulse search | A magnetic-only study can restrict every chosen stroke to a single pulse; phases on reported; coupled check stays the gate | 2026-12-16 | #69 | [single-pulse-search.md](single-pulse-search.md) |
| Magnetic design, bending-limited stack | The stack solve and the stack sweep stop at the longest stack that passes the bending check | 2026-12-16 | #70 | [bending-stack-top.md](bending-stack-top.md) |
| Magnetic design, single-pulse studies | Studies A to G: no single-pulse design meets the bike requirement; power at top speed binds; next lever is overlap at top speed | 2026-12-17 | – | [magnetic-design-studies.md](magnetic-design-studies.md) |
| Magnetic design, coupling climb | The coupled check climbs back to full coupling strength and settles on the overlap designs; coupling costs 36 to 52 % of the torque | 2026-12-18 | #71 | [coupling-continuation.md](coupling-continuation.md) |
| Magnetic design, coil polarity | Alternating coil polarity, in the design and as a search setting; it raises the settled coupled output 22 to 31 % | 2026-12-18 | #72, #73 | [coil-polarity.md](coil-polarity.md) |
| Study setup limits | Setup files and cases from a study carry the study's winding limits (its current-density cap in particular) | 2026-12-19 | #74 | [study-setup-limits.md](study-setup-limits.md) |
| Generate research | Compare eleven stator and rotor sections at equal torque in Shapes | 2026-12-21 | #75 | [shape-screen.md](shape-screen.md) |
| Handoff | Handoff guide for a cold start: state, verified and open items, how to run, next steps | 2026-12-15 | – | [HANDOFF.md](../HANDOFF.md) |

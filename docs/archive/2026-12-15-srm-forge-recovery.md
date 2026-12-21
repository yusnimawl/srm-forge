# SRM-Forge | From wheel demand to a lamination order

**Engineering work order • 15 December 2026 • [Code snapshot 0fd244e](https://github.com/yusnimawl/srm-forge/tree/0fd244efaed69aae9876ecac6f7e59a9965e3756)**

Build one repeatable bike case first. It should either produce a manufacturable rotor, stator and winding that survive the stated checks, or show the nearest misses and which constraint binds. Then reuse the same evaluator for one geared motor per car wheel. A new field solver is a separate research deliverable.

**Work backward from release.** The supplier needs closed iron contours, stack specifications, winding fit and tolerances. Those require verified shaft, gap and thermal margins. The margins require the actual waveform and losses. The waveform requires a real circuit and a frozen winding. The required torque comes from the road duty. That last dependency is where the work begins.

**Why restart here.** The [December study](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/bike-v1-gates-results.md) reported 8.94–9.16 kg aluminium finalists at 3.60–3.70 electromagnetic kW/kg. The rated checks missed torque reach twice and the hot-spot limit once. The 7 kg goal requires more than 4.29 shaft kW/kg. Even the lightest candidate needs 1.94 kg removed before allowing for uncertainty. There is no demonstrated 7 kg design and no general impossibility result. The [wiki](https://app.notion.com/p/srm-forge-wiki-41c7b4b6b24e810391f0e009e0b0abdb) cites 15–19% gaps on selected magnetic metrics. Keep numerical consistency and measured accuracy separate.

## 1. Freeze the question

| Item | Treatment in the next study |
|---|---|
| Hard objective | More than 30 kW mechanical at the motor shaft for 10 s in a declared speed band. At most 7.00 kg of both steel stacks and all winding metal including end turns. Maximum operating speed strictly below 20,000 rpm. |
| Power convention | Separate shaft kW, electromagnetic kW, electrical kW and wheel kW. Use 32 kW as a study point. A 32 kW prediction leaves only 6.25% before it falls to 30 kW. It cannot cover an unknown model error by itself. |
| Secondary mass report | Include joints and crossovers in the metal account. List any excluded metal separately. Also report complete motor, cooling loop, gearbox and inverter masses. Use the combined system to decide whether an extra gear or extra switches are worthwhile. |
| Bus | Run a low-voltage study at 295 V. Confirm cell type, series and parallel count, temperature, pack resistance, current and BMS derating before specifying charge voltage or a guaranteed minimum. At [3.65 V/cell for an example LFP cell](https://www.gobelpower.com/download/EVE-LF105-LiFePO4-Battery-Cell-Product-Specification-20191202.pdf), 96s is 350.4 V. A 403.2 V pack implies 4.20 V/cell. Never use this as an LFP charge setting. |
| Inverter | Treat 170 A peak and about 100 A RMS as per-switch study limits. Record RMS window, diode and channel current, peak including ripple, switching loss and junction temperature. Establish the actual device, cooling and [pulse capability](https://community.infineon.com/t5/Knowledge-Base-Articles/How-to-calculate-ID-and-ID-pulse-of-SiC-MOSFETs/ta-p/804078) separately. Rate pack discharge and regeneration separately. |
| Thermal availability | Disable boost below 30% SOC. Estimate 0–10 s of available boost at the requested load and temperatures. Treat 45–55 K rise as an initial winding design allowance. A cooler winding is acceptable. Verify absolute component limits and the time to the next burst. |
| Technology | Start with 0.10 mm JFE 10JNEX900 and a formed electrical-grade Al control winding. Compare cast or printed samples as separate material and process cases. Keep the dry rotor, slot liner, sleeve, direct oil, wedge and return path in the packaging budget. |
| Pending decisions | The vehicle, cell, device, oil, cooling flow, boost band and recovery duty remain provisional. Save input ranges so a change to one assumption can be rerun. |

The [bike preset](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/examples/bike_search.json) uses 300 V, a 420 V maximum, 30 kW peak, and a separate 40 kW boost at 355 V. The [requirements](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/requirements.py) make boost a reported result. Create a separate study version with a hard low-voltage requirement. Preserve the old setup for regressions.

## 2. Choose a vehicle duty before a base speed

For an initial touring motorcycle use 300 kg loaded, 0.300 m effective rolling radius, 0.015 rolling coefficient, 0.55 m² drag area, air density 1.20 kg/m³ and 93% mechanical transmission efficiency. These are planning assumptions. For scale, the [Honda NX500](https://www.honda.co.uk/motorcycles/range/adventure/nx500/specifications-and-price.html) has a 199 kg kerb mass and a 160/60 R17 rear tyre. Check loaded rollout and coastdown before freezing gearing.

Use wheel force equal to inertia plus grade, rolling and aerodynamic resistance. Multiply by loaded radius and divide by reduction, transmission efficiency and number of driven motors. At zero speed specify starting torque over all rotor positions. A power figure alone leaves that undefined.

| Proposed check | Shaft requirement or calculation |
|---|---|
| Start on level ground, 0.4 g | 28.14 N·m with 14:1. Also check the least favourable starting angle and tyre load transfer. |
| Climb 20% at 10 km/h | 14.35 N·m with 14:1. Test for the chosen climb duration. Low-speed winding heating may dominate. |
| 50 km/h with 32 kW already available | 49.37 N·m at 6,189 rpm with 14:1 or 32.91 N·m at 9,284 rpm with 21:1. |
| 75 km/h with 32 kW available | 32.91 N·m at 9,284 rpm with 14:1. This one-gear case still meets the assumed starting torque if the motor holds that torque down to zero. |
| Cruise at 120 km/h | 14.72 kW at about 14,854 rpm with 14:1. Drag areas of 0.45 and 0.65 m² give 12.33 and 17.11 kW. Treat 12–15 kW as a sensitivity range. |
| Reach 150 km/h | 18,568 rpm with 14:1. Level steady demand is 27.65 kW at nominal drag. A 10 s boost does not give indefinitely sustainable top speed. |
| Boost at speed | Check 32 kW at 9,284, 11,141, 14,854 and 18,568 rpm plus the intermediate worst points at 295 V. Include continuous cruise followed by boost and recovery. |

A constant-torque then constant-power example at 32.91 N·m and 32 kW gives these results on flat ground.

| Reduction | 50 to 90 km/h | Speed after 10 s from 50 | Ideal launch before traction limits |
|---|---:|---:|---:|
| 14:1 | 2.784 s | 135.59 km/h | 0.47 g |
| 21:1 then 14:1, 0.25 s coast shift at 90 | 2.495 s | 135.51 km/h | 0.71 g |

These are comparisons under identical assumed motor capability. A 50–150 km/h target in 10 s would need about 40.3 kW even with constant power available throughout, and 41.0 kW with the assumed shift. Treat this as a separate acceleration objective only if desired. Vehicle integration uses a 1 ms step, no wind, no rotating inertia and no wheel slip. The actual comparison needs the motor map, shift duration, efficiency, added mass, wheel-load transfer and tyre limit.

**Car reuse.** Start with four inboard motors and individual reductions. A 1,900 kg loaded example with 0.335 m rolling radius, drag area 0.65 m² and rolling coefficient 0.012 takes 5.89 kW per motor at 120 km/h on flat ground at equal sharing. [Hyundai KONA Electric](https://dmassets.hyundai.com/is/content/hyundaiautoever/KONA_EV_Tech_Specpdf) gives a reference size. Four simultaneous 32 kW commands imply about 482 A average pack current at 295 V and assumed 90% DC-to-shaft efficiency, before auxiliaries. Check turn-dependent wheel speeds, traction allocation, grade, one-drive fault, regeneration, common bus and cooling limits. An actual in-wheel motor adds unsprung mass, sealing and impact requirements. Direct drive needs a different torque-speed study.

## 3. First work for the developer

Keep the existing mesh, materials, FEM solvers, reference fixtures, winding rescaling, stress checks and DXF import/export. Freeze unrelated UI, HIL, new material catalogues and broad searches until the following tests are useful.

**First assignment for a coding agent**

> Create one read-only reproduction command and a regression test for the recorded 8/6 winding change. Preserve automatic selection for design exploration. Make the command refuse an unresolved winding when it claims to reproduce a fixed design. Test that export followed by import preserves geometry, turns, paths, current limit, material and duty. Show the 46-turn and 60-turn cases side by side and label any missing source. Attach the case hashes, commands, results and first physical inconsistency. Do not change physics, thresholds, UI or the study ranking in this change. Stop at the reproducible failure.

### A. Reproduce a complete design

1. Recover the December winner's resolved geometry, 46-turn winding and settings from the local setup and saved evaluation. The [reported run directory](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/bike-v1-gates-results.md) is ignored by Git. If it is missing, label any reconstruction. Store the later 60-turn winding as a separate case.
2. Assign an immutable case ID over geometry, material data, mesh, stack, winding, polarity, paths, converter, controls, temperature, duty and code version. An automatic winding selection must resolve to fixed turn and path counts on export. Editing the case creates a new ID.
3. Replay the existing 300 V scenarios before changing the bus. Preserve 295 V as a separate experiment. Save the current and flux of every phase, bridge state, actual terminal voltage, shaft and electromagnetic torque, power balance, RMS windows, individual losses and convergence reason in compact files. Keep large field snapshots only where needed.
4. Add distinct outcomes for invalid input, solver failed, target missed at the tested controls, provisional screening result and qualified simulation. A failed solve cannot eliminate the entire geometry. A carried correction from a nearby stack cannot pass a final design.

**Exit test** — The case round trip preserves the winding, replay is deterministic within documented numerical tolerances and every plotted point links to its own inputs. See [coupling_check.py](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/examples/coupling_check.py), [goals.py](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/goals.py) and [the 60-turn record](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/validation/coupling/coupling-22cb25162f06.json).

### B. Prove one physically achievable operating point

The [six archived diagnostics](https://github.com/yusnimawl/srm-forge/tree/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/validation/coupling) all used reduced torque requests and stopped unsettled. An independent check uses the integral of the phase equation. Under unipolar current, nonnegative resistance and phase voltage bounded above by the DC link, a rise in flux linkage cannot exceed the bus voltage multiplied by elapsed time. The maximum positive rise rate across 15-sample-interval windows rejects the following traces even before resistive drop.

| Geometry ID | Winding, turns / paths | Minimum voltage indicated at 6,630 rpm | At 19,890 rpm |
|---|---|---:|---:|
| 22cb25162f06 | 60 / 1 | 745 V | 2,611 V |
| a51649947f0f | 101 / 2 | 636 V | 1,813 V |
| d41eff3ddb1a | 111 / 2 | 805 V | 2,999 V |

The bus was 300 V. These are contradictions in the archived trajectories. They do not predict a new voltage rating. The separate December aluminium candidates have different IDs.

1. Audit circuit direction, mechanical vs electrical angles, flux units and scaling, phase sequence, polarity and symmetry. Check one phase, two phases and all phases at low and saturated current. Compare integrated voltage residuals against both the map and direct FE. Check angle refinement before attributing all discrepancies to cross-saturation.
2. Use the [joint solver proposal](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/superpowers/plans/2026-12-15-joint-coupled-stroke.md) as a starting point. Solve every phase voltage with nonlinear flux linkage as a function of all currents and angle. Enforce feasible excitation, freewheel, current regulation and demagnetization. Verify rail constraints in both directions, zero-current clamping and periodic steady state.
3. Test zero coupling against the single-phase model, linear coupling against a direct circuit integration, then a saturating case. Test passive energy balance, winding polarity reversals and the archived failures. Start at low demand. Increase current and speed by continuation. Re-optimize firing angles and current for each duty point. The uncoupled optimum is only an initial guess.
4. Proposed numerical gates are under 0.5% RMS difference on analytic cases, below 1% normalized flux and energy residual, periodic closure under 0.1% of peak flux, and under 2% change in mean torque and RMS current on time and mesh refinement. Inspect instantaneous violations independently. These are development tolerances. Measurement error needs a separate budget.
5. Compute shaft power after rotational losses using consistent energy accounting. Feed the **same converged waveform** into the [loss model](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/losses.py) and [thermal rating](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/thermal.py). Never credit a reduced request, an unsettled pass, or a fixed torque allowance as delivered shaft power.

**Exit test** — One reference case closes at a reachable low-load point, then at the most demanding point it can actually reach. Publish the deficit if it misses 32 kW. Validate a finalist independently with transient circuit-coupled FE or instrumented data.

### C. Choose the winding and converter together

Run the 8/6 comparison with two opposite poles per phase and a [conventional asymmetric bridge](https://www.mdpi.com/2076-3417/12/3/1688). Repeat on 6/4. For 12/8 enumerate its actual pole groups. Separate the choice of polarity from the series or parallel connection. [Liu and Pillay](https://users.encs.concordia.ca/~pillay/6.pdf) measured how the directions and overlap of phase currents affect saturation and torque. [Miller, section V](https://eprints.gla.ac.uk/2843/1/unbalance2miller.pdf) compares the unbalanced forces and faults of these connections.

| Example topology | At 170 A per conducting switch, ideal | Active switches on 8/6 | Failure to test |
|---|---|---:|---|
| One bridge per phase, two series coils | 170 A through each. Both share the phase voltage. | 8 | Insufficient voltage to change flux at speed, unequal voltage sharing |
| One bridge per phase, two parallel coils | 85 A per coil with equal sharing. Each sees phase voltage. | 8 | Branch imbalance, different induced voltages, circulating current and side pull |
| One bridge per pole coil | Up to 170 A per coil under independent control with full bus available to each | 16 | More devices, sensing, fault modes, switching loss, bus loading and asymmetric force |

**Reduced simulation.** The supplied Python example uses the [Krishnan 8/6 FEMM reference](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/tests/validation/fixtures/femm_krishnan_8_6.json). It integrates voltage minus resistive drop over piecewise-linear flux curves. The rotor stays fixed and only one pole pair is excited. Assumptions are 295 V, 1,001 ampere-turns per pole, equal metal fill, ideal matched branches, 80 °C Al 1350, a 0.50 m mean turn and no lead or switching losses.

| Winding option | Required bridge current | Time to target at 15° mechanical from alignment |
|---|---:|---:|
| Series, 10 turns/pole | 100.1 A | 206.3 µs |
| Parallel, 10 turns/pole | 200.2 A | Over peak limit |
| Independent, 10 turns/pole | 100.1 A each | 102.9 µs |
| Parallel, 20 turns/pole | 100.1 A | 206.3 µs |

Doubling the turns in the parallel case preserves ampere-turns, voltage per turn and DC resistance at the bridge with fixed ideal fill. The real distinction then comes from packing, insulation, branch imbalance and AC losses. Independent bridges buy more electrical capability by adding hardware. Compare both fixed per-device limits and equal total silicon area, losses, cost and cooling. This stationary test establishes a regression case. It cannot rank rotating candidates.

**Exit test** — For each bridge option optimize turns, paths, conductor section, polarity and control timing. Compare at the same wheel duty, loaded bus, active mass and cooling. Report per-switch peak and RMS, diode duty, DC current, torque ripple, radial force, winding loss and junction temperature. Try reconfigurable windings only if fixed connections leave a clear voltage or current shortfall. See [Yu et al., DOI 10.1109/TTE.2024.3416151](https://doi.org/10.1109/TTE.2024.3416151).

### D. Make the slot and the cooling real

1. Derive the iron-to-iron magnetic gap from running clearance, sleeve, bonding and assembly layers. Check the remaining physical clearance under thermal growth, eccentricity, shaft motion, pressure deflection and overspeed. Account for eddy loss if the sleeve conducts. Keep rotor drag and bearing loss.
2. Sweep rotor diameter, bore, shaft, stack, pole arcs, yoke thicknesses and fillets. For zero stator taper, set tooth width to twice the bore radius times the sine of half the stator pole arc. Derive outside diameter from bore, tooth depth and yoke. Construct exact root fillets and tapered slot boundaries.
3. Offset the slot contour by liners and manufacturing clearances. Pack integer square or rectangular turns layer by layer with corner radii, oxide allowance, inter-turn oil gaps, central wedge, retention and insertion path. Verify leads, end turns, joints and end manifolds in 3D. Derive real fill, length, mass, resistance, flow area and hydraulic diameter from this same geometry. Re-evaluate electromagnetic performance with the actual conductor locations.
4. Compare electrical-grade Al with the measured printed or cast alloy. The [Al 1350 file](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmcore/materials/data/aluminium_1350.json) uses 61.8% IACS. [Wrought 6061-T6](https://online.kaiseraluminum.com/depot/PublicProductInformation/Document/1011/Kaiser_Aluminum_Soft_Alloy_Tube.pdf) is about 43% IACS, giving about 44% higher resistance at 20 °C for the same dimensions. Actual printed conductivity must be measured. Test insulating quality at edges, bends and joints after thermal cycling and oil exposure, including repetitive inverter pulses and partial discharge. [Anodized-strip study](https://doi.org/10.3390/en15155362) and [additive winding losses](https://pure.strath.ac.uk/ws/portalfiles/portal/265501803/McKay-etal-IEEE-Access-2025-Power-loss-observations-in-algorithmically-designed-PMSM-stator-winding.pdf) provide starting points.
5. Compute conductor loss from actual coil RMS and resistance versus temperature. Add AC proximity and skin loss from a local conductor FE model or calibrated measurements. The existing [density-mode code](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/thermal_load.py) omits AC conductor loss. At 80 °C start, 10 s and 50 K rise, the uniform DC-only adiabatic estimate is 18.0 A/mm² RMS, around 5.56 mm² per 100 A coil RMS. This is a sanity check. Oil, iron heat, contact resistance, AC losses and local hot spots change the result.
6. Use a hydraulic network with actual oil viscosity versus temperature, flow split, bypass and pressure losses, valid heat-transfer regimes, pump curve, exchanger and ultimate heat sink. The current [slot channel](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmapp/cooling.py) takes water-glycol only. Calibrate a thermal network against one slot or motorette with the intended coil, coating, liner, wedge and oil flow before trusting the full motor.
7. Obtain [JFE data](https://www.jfe-steel.co.jp/en/research/report/021/pdf/021-04.pdf) and supplier cut, stack, coating, tolerance and anneal details. Keep representative coupon losses separate from catalogue values. At 18,568 rpm the 6/4, 8/6 and 12/8 pole-passing rates are about 1.24, 1.86 and 2.48 kHz. Include harmonics and saturation. The old project's correction factor and assumed thermal properties need sensitivity checks.

**Exit test** — An insertable winding fits, every intended oil route has a return, and one heat-and-pressure-drop budget closes. A missing process property remains an explicit uncertainty. No purchase is assumed.

### E. Define the boost quota

Use a state estimate for slot hot spot, end turns, core, rotor, coolant and semiconductor junctions. From the current state simulate the requested duty up to 10 seconds and the post-pulse heat soak. Report the longest duration allowed by all temperature, current, bus, speed and SOC constraints. Recompute with actual ride load and coolant conditions. Full availability means the next whole ten seconds fit. A partial bar can show remaining seconds. Use separate re-enable thresholds to prevent chatter. Invalid sensing, loss of flow and protection events must override availability.

Test a cold start, a hot start after steady cruise, a partial burst, a second request after 15/30/60/120 s under both light riding and cruise, an SOC crossing, and reduced flow. Also report the earliest full re-arm time and whether the system ever recovers during cruise. Simulate repeated cycles to a repeatable thermal state. A plate exchanger needs a defined sink on its other side. Increased pump flow alone may have little effect. [Example predictive thermal controller](https://msoe.tind.io/nanna/record/922/files/MSE-Anderson-2021.pdf?registerDownload=1&version=1&withWatermark=0#page=43).

### F. Search, verify and export

| Order | Skills and tools | Evidence required to continue |
|---|---|---|
| 1. Filter | Vehicle dynamics, Python, NumPy, SciPy, exact slot geometry | Mass and clearance budget, pack power, turn fit, optimistic torque and voltage bounds. Keep borderline cases for false-rejection checks. |
| 2. Screen | SRM design, Gmsh, NGSolve, existing map rescaling, seeded Latin hypercube | Compare 6/4, 8/6 and 12/8 with common duties. Keep at least one near miss per topology. A screened estimate always carries its modelling limits. |
| 3. Verify | Nonlinear drives, coupled waveforms, thermal networks, loss calibration | Check selected cases at required duties first. Retune angles and windings, then run full envelopes on survivors. No borrowed coupling correction in a finalist. Revisit a sample of early rejects. |
| 4. Challenge | Numerical verification, independent analysis and tolerance studies | Refine mesh and time, vary gap, material, current, bus and cooling. Check withheld cases and an independent solver or measured curves. Show predicted ranges. Mark unsupported cases unresolved. |
| 5. Mechanical release | Rotor stress and fatigue, rotor dynamics, tolerancing, supplier DFM | Include shaft fit, pole-root stress, bearing stiffness, critical speeds, growth, hot clearance, sleeve and containment review. Require specialist approval for high-speed and high-voltage testing. |
| 6. Prototype release | CAD, ezdxf, dimensional inspection, test planning | Round-trip closed rotor and stator DXFs, dimensioned drawings, stack and process specifications, winding and connection drawing, coolant layout, traceable mass and frozen test predictions. Label each package by release status. |
| 7. Correlate | Instrumentation, controlled test facility, uncertainty analysis | Verify resistance, static flux and torque, losses, hot spot and recovery. Compare measured waveforms and shaft power with frozen predictions across loads, then test another design without refitting. |

Report a passing set and separate near-miss tables for minimum mass at the power target and maximum power at 7 kg. Show the minimum electrical or cooling change that helps each miss. Preserve both original targets. No passing sample only establishes the result of that particular search.

## 4. Control effort and cost

- **First two working sessions** — lock cases and replay failures. Next, test the joint circuit solver on analytic cases. Hold large runs until a complete waveform passes. These are priorities, not completion estimates.
- **First scarce hardware spend** — after the software-only stage, price a conductor coupon, processed steel sample and cooled slot rig. Keep the full lamination stack on hold until the chosen prototype release criteria are met.
- **Performance** — the [old profile](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/docs/reports/bike-v1-speedup.md) attributed 1,096 of 1,388 seconds to field solves. [NGSolve](https://ngsolve.org/) has a C++ core. The [adapter](https://github.com/yusnimawl/srm-forge/blob/0fd244efaed69aae9876ecac6f7e59a9965e3756/src/srmcore/solvers/ngsolve_adapter.py) also has Python-controlled Newton steps, NumPy kernels and UMFPACK. Time the actual new workload by component, including worker startup, file I/O and failed trajectories. Reuse worker pools and converged fields. Cache by resolved case. Run pass/fail at the requested point before trying to find every maximum.
- **Rust decision** — keep the Python reference. Benchmark one isolated kernel through PyO3 and maturin only after profiling. As a proposed investment rule require at least 1.5× end-to-end speedup across three real cases at equal tolerances, with no material change in pass/fail or balance. A stand-alone solver product should earn its own benchmark and validation programme after the reference workflow works.
- **Control AI spending** — one change, one physical question, one before/after table, one test that could falsify the result. Require a recorded commit, resolved inputs, elapsed time, numerical residuals and decision. A documentation change alone earns no motor-development milestone.

## 5. Reproduce the early checks

The two companion scripts use Python 3.10+ with the standard library. Run them from their download folder. The default trace check replays extracted endpoints. The optional checkout scan verifies all six selected windows against the full saved arrays at the pinned revision.

```bash
python3 srm_trace_check.py
python3 srm_trace_check.py --repo /path/to/srm-forge --verify
python3 srm_first_pass.py
python3 srm_first_pass.py --kw 30 --cda 0.65 --high 15 --low 22.5 --shift 0.25
```

No fresh nonlinear motor solve, physical prototype test or fabrication release is included. All new results above are checks of stored arrays, a reduced electrical simulation and assumed vehicle and thermal scenarios.

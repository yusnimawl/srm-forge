# What makes an SRM light, and how far the bike motor can go

**Summary for the owner (2026-12-10):**

1. Peak above 3 kW/kg on active mass is not realistic for today's bike requirement on silicon steel. The tool's best is 2.08 EM and 1.87 rated. A sound target is about 2.5.
2. Above 3 becomes possible only if the requirement changes. Options: full 30 kW from half of top speed (not a third), more inverter current, or a peak shorter than 30 s. Add compressed aluminium coils to that. No source shows a silicon-steel SRM this small above 3 kW/kg below 50 000 r/min.
3. The big published numbers come from motors 2 to 10 times larger, and most are manufacturer claims: AEM 10.4, Enedym 5.6 to 7.7. Size explains only part of their lead. Liquid-cooled coils, aluminium coils and more inverter current per kW explain the rest.
4. Continuous is 1.0 kW/kg rated with the water jacket (1.35 nominal). Oil spray on the end windings plus slot cooling could give about 1.5 to 2. That is an estimate. The tool can already model the spray and a water-glycol slot channel.
5. Accuracy: the tool's torque is up to 19.2 % off measured motors, above the 10 to 15 % target. The lever gains below are estimates of the same size, so the prototype test decides.

Evidence marks used below: **C** manufacturer claim, **P** patent statement, **M** modelled or design value, **T** measured, **E** my estimate from the numbers given (simple scaling, no FE run). Sources marked "via search index" were read only as abstract or index text, because the full text refused automated access.

## The bike motor today

| Item | Value | Source |
|---|---|---|
| Design | 8/6, OD 196.9 mm, rotor 111.7 mm, stack 96.4 mm, gap 0.49 mm, 46 turns | `runs/bike-full/setups/r15-jacket-winner.srm-setup.json` |
| Active mass | 16.05 kg: stator iron 7.17, rotor iron 2.88, copper 5.99 (37 %) | `srmapp.sizing.estimates.active_mass` (M) |
| Requirement | 30 kW from 6630 to 19 890 r/min (3:1), 30 s peak, 12 kW continuous, 300 V (420 V max), 170 A, 20 kHz | `examples/bike_search.json`, setup file |
| EM peak | 2.08 kW/kg, so 33.4 kW and 48.1 N·m at 6630 r/min, 3.0 N·m/kg | `runs/bike-full/search.jsonl` (M) |
| Rated | peak 1.87, continuous 1.00 (nominal 1.35, worst case 0.56) kW/kg, 13 K headroom | same (M) |
| Winding current | 118.7 A against the 170 A device cap, about 20 A/mm² peak at fill 0.5 (E). I did not check which rule set 118.7 A | same, `srmapp/sizing/estimates.py` |
| End turns | 37.5 % of the mean turn length, so about 2.2 kg of the copper sits outside the stack (E) | `estimates.mean_turn_length` |
| Air-gap shear | 48.1 N·m over 2 x rotor volume 9.45e-4 m³ gives about 25 kPa (TRV about 51 kN·m/m³) (E) | geometry above |

## What the leaders report

| Machine | Peak kW/kg active | N·m per active kg | How it gets there | Mark |
|---|---|---|---|---|
| AEM SSRD CV3 | 10.4 (308 kW at 8000 r/min, 29.6 kg) | 12.8 (378 N·m) | Compressed aluminium coils, water-glycol cooling, 30 000 r/min max. Grade, voltage, duty and active-mass members not given | C ([datasheet 03-2025](https://advancedelectricmachines.com/wp-content/uploads/2025/10/SSRD_Datasheet.pdf), [11-2025](https://cdn.asp.events/CLIENT_CloserSt_D86EA381_5056_B739_5482D50A1A831DDD/sites/ivt-expo-europe-2025/media/libraries/exhibitor-brochures/843571-ssrd.pdf)) |
| Enedym 200 kW prototype | 5.6 (200 kW, 35.9 kg) | 9.2 (330 N·m) | 400 V, 18 000 r/min, 220 mm OD, JFE SuperCore 0.1 and 0.2 mm. Dyno run claimed, no report | C ([Emadi post](https://www.linkedin.com/posts/ali-emadi_dysprosium-rareearth-permanentmagnets-activity-7318991198595993600-KU_C)) |
| Enedym Trillium | 7.7 (280 kW, 36.5 kg) | not given | not given | C ([owner ranking file, A02](https://ca.linkedin.com/company/enedym)) |
| Kiyota/Chiba 18/12 | about 4.1 (109 kW at 7500 r/min, 26.4 kg) | 5.3 at that point | 10JNEX900 0.10 mm (our steel), 650 V, natural cooling, 10 s test, fill 56 % | power T, mass M from our tool on the printed geometry (Kiyota 2014 IEEE TIE 61(10), recorded in `docs/r5-sources.md` §9.2) |
| Widmer SRSRM4 (Newcastle, segmental rotor) | 2.4 (80 kW, 32.8 kg) | 8.5 | 400 V, 500 A, fill 0.46, 17.2 A/mm², M270-35A | M, prototype tested ([Widmer 2015](https://pure.coventry.ac.uk/ws/portalfiles/portal/26450940/Binder1.pdf)) |
| Widmer SRSRM2 | 3.2 (80 kW, 25.2 kg) | 11.0 | Same, at 30.4 A/mm². Rejected: winding rise above 150 K | M (same) |
| Ferreira 30 kW starter-generator | about 3.7 (40 hp, 18 lb EM weight) | not given | 270 V, 52 000 r/min. Lamination not confirmed | M/T mix, as quoted by [NASA TM-2005-213800](https://ntrs.nasa.gov/api/citations/20060003628/downloads/20060003628.pdf) p. 7, [Ferreira 1995](https://www.osti.gov/scitech/biblio/64397) |
| Radun GE fuel-pump SRM | about 7.5 to 8 (100 hp, 22 lb EM weight) | not given | Cobalt-iron, 270 V. Excluded from ranking | as quoted by NASA TM-2005-213800, [Radun 1992](https://manuscript.isc.ac/Inventory/49/1213157.htm) |
| UT Dallas DSSRM 2018 | 2.9 to 3.3 design, 1.5 measured (81 kW) | not given | 30JNE300, double stator | M and T ([owner ranking file, R05](https://www.academia.edu/119418057/Comprehensive_Report_on_Design_and_Development_of_a_100_kW_DSSRM)), not re-read here |

Three facts change how the table reads:

1. **The AEM patent named in the brief is not an SRM.** [US11336137B2](https://patents.google.com/patent/US11336137B2/en) (Widmer, Kimiabeigi) is a spoke rotor with ferrite magnets on a non-magnetic fir-tree hub. It gives no speed, stress or density numbers. The AEM patent that matters is [US10855152B2](https://patents.google.com/patent/US10855152B2/en), the compressed coil. It claims fill "up to 99.5 %" of conductor plus enamel, gross fill "typically of 75 % or greater", and torque density "around 30 %" higher than conventional coils (P).
2. **The Enedym patent is a design study.** [US9742243B2](https://patents.google.com/patent/US9742243B2/en) describes a 12/8 that "will be capable of delivering 150 kW at 22,000 rpm". It uses bar-wire coils, axial and end-turn cooling ducts, a jacket and potted windings. Its own thermal model says the jacket and end-turn cooling were not enough without further cooling. It cites NASA's windage of about 8 kW for a salient rotor against 2 kW for a filled cylindrical one (P, M).
3. **The SSRD's 10.4 kW/kg has no published test.** The 11-2025 sheet calls it a "technology demonstrator" and "In Development". The 2022 SSRD sheet gave "up to 6.8 kW/kg" for an earlier version ([2022 brochure](https://advancedelectricmachines.com/wp-content/uploads/2022/03/SSRD.pdf), C).

## Levers, one by one

| Lever | What the sources show | Size of effect | Mark |
|---|---|---|---|
| Current density at peak | Widmer: 17.2 to 30.4 A/mm² cut active mass from 32.8 to 25.2 kg (−23 %). The 30.4 A/mm² design was rejected at more than 150 K rise | −23 % mass per +77 % J, capped by cooling | M |
| Direct coil cooling | Lund motorettes held 27 A/mm² continuously in an SRM thermal test ([IEEE TIA 54(4) 2018](https://lup.lub.lu.se/record/6058416a-9b4e-41e4-9c8d-6cbf08b44b78), via search index). Nonneman tooth test with ATF: hot spot 73.0 °C combined, 79.7 °C slot, 91.6 °C end-winding cooling ([core.ac.uk](https://core.ac.uk/download/333624003.pdf), via search index) | Continuous J about 2x a jacket. Spray-only gains are smaller | T (motorette, tooth) |
| Oil spray on end windings | A review reports doubled continuous power and current density (23 A/mm²) for sprayed machines, not SRMs ([Chalmers](https://research.chalmers.se/publication/540879/file/540879_Fulltext.pdf), via search index) | Up to 2x continuous, machine-dependent | T, second-hand |
| Compressed aluminium coils | AEM patent: fill 75 % or more, torque density +30 % (P). Widmer: 50 % more aluminium volume matches copper loss at about 75 % fill ([solar-plane paper](https://typeset.io/pdf/solar-plane-propulsion-motors-with-precompressed-aluminum-394jfu6a57.pdf), via search index) | On the bike: copper 5.99 kg becomes about 2.7 kg aluminium in the same slot, at 3 to 9 % more resistance. Active mass 16.05 to about 12.8 kg, EM peak 2.08 to about 2.6 kW/kg | P, E |
| Segmental rotor | Widmer: "up to 65 % more torque per unit winding loss" than a conventional SRM, from more teeth carrying flux. It also brings strong mutual coupling between phases | Up to 1.65x torque per loss | M ([Widmer 2015](https://pure.coventry.ac.uk/ws/portalfiles/portal/26450940/Binder1.pdf)) |
| Speed | Enedym patent: higher speed allows a smaller rotor (P). Ferreira's 30 kW reaches about 3.7 kW/kg at 52 000 r/min | Torque falls as 1/speed at fixed power | P, M |
| Inverter current and voltage | Widmer: 400 V x 500 A for 80 kW, 2.5 kVA per kW. Kiyota: 650 V, 205 A peak for 103 kW. Bike: 300 V x 170 A for 30 kW, 1.7 kVA per kW, and the winding runs at 118.7 A | More volt-amperes per kW let the motor run more ampere-turns without losing top-speed power | E |
| Steel grade | Widmer: a 2 % lower saturation flux than assumed needed 16 % more phase current at rated torque. 10JNEX900 is 1.80 T at stacking 0.90. NO20 is 2.00 T at 0.95 (library files) | NO20 has about 17 % more stack saturation flux. Torque gain unknown, iron loss higher at 2 kHz | T (Widmer), E |
| 3D end effects | Widmer: end effects raised the current for rated torque by 18 % (14 % predicted by 3D FE) | Lower for long stacks | T |
| Air gap | Krishnan: 0.3 to 0.5 mm for integral-hp machines (Krishnan, *SRM Drives*, ch. 3). Widmer used 0.3 mm minimum | Direction only. No source quantifies torque per mm of gap in a saturated SRM | M |
| Rotor shaping and holes | The bike rotor iron is 2.88 kg. Removing 20 % of it saves 0.58 kg (3.6 %) | Small | E |
| Pole count | More poles give a thinner yoke but a higher frequency. The bike's 12/8 runs at 2652 Hz at top speed, 16/12 at 3978 Hz | Limited by iron loss at 20 000 r/min | E |
| Cobalt-iron, cryogenics | Radun about 8 kW/kg, NASA LN2 17.4 kW/kg | Out of scope | M, as quoted |

Two things matter for the bike and are absent from most papers:

1. **The requirement shape.** Torque is required power over base speed. Changing base speed from a third to half of top speed cuts the required torque from 43.2 to 28.8 N·m. The stack solve scales the stack with torque, and the 2.2 kg of end copper stays. A rough scaling puts active mass near 11.5 kg, about 2.6 kW/kg rated (E). A 2:1 constant-power range also lets the winding carry more turns at the same voltage.
2. **Peak duration.** With no direct cooling, a 30 s peak is nearly adiabatic for the copper. The rise is J² ρ t / (ρ_m c). Copper at 120 °C with 15 A/mm² RMS rises about 1.6 K/s, so 47 K in 30 s. A 10 s peak, like Kiyota's test, allows about √3 ≈ 1.7x the RMS current density for the same rise (E). The inverter must supply that current.

## Why 30 kW is harder than 300 kW

Torque scales with rotor volume times shear stress, and shear stress scales with electric loading (Krishnan output equation, ch. 3: P ∝ B · A_s · D² · L · n). Electric loading is current density times slot depth. Slot depth grows with machine size. So at fixed current density and flux density, torque per kg grows in proportion to linear size, as mass^(1/3) (E).

Scaled down to 16 kg by that rule, each leader would give this torque per kg (E):

| Machine | N·m/kg claimed or modelled | Scaled to 16.05 kg | Against the bike's 3.0 |
|---|---|---|---|
| SSRD | 12.8 | 10.4 | 3.5x |
| Enedym 200 kW | 9.2 | 7.0 | 2.3x |
| Widmer SRSRM4 | 8.5 | 6.7 | 2.2x |
| Kiyota (109 kW point, not peak torque) | 5.3 | 4.5 | 1.5x |

So size explains only 1.2x to 1.3x of the leaders' advantage. The rest comes from higher peak current density with liquid-cooled or aluminium coils, more inverter current per kW, segmental or other topologies, and for SSRD and Enedym, numbers without a published test.

Speed works the other way. At a fixed rotor tip speed, a smaller machine can spin faster, and power per kg stays about constant with size (E). The bike cannot use this. Its top speed is fixed near 20 000 r/min by the gearbox, the bearings and rotor stress, and its rotor tip runs at 116 m/s. SSRD's peak power sits at 8000 r/min, only 1.2x the bike's base speed. Its lead is torque per kg (4.3x), not speed.

Continuous ratings favour small machines. Loss grows with volume and cooling area with area, so a large machine must run a lower continuous current density for the same rise (E). SSRD's continuous is 45 % of peak (C). The bike's rated continuous is 54 % of its rated peak (M).

## Verdict

**Peak, active mass.** Above 3 kW/kg is not realistic for the bike at today's requirement: 30 kW from 6630 to 19 890 r/min, a 30 s peak, 300 V and 170 A on 10JNEX900. The best documented silicon-steel point near our size is Kiyota's measured 109 kW at about 4.1 kW/kg. That machine is 1.6x heavier, runs a 650 V bus and was tested for 10 s with natural cooling. The only 30 kW SRM near 3.7 kW/kg ran at 52 000 r/min, and its steel is unconfirmed. A target of about 2.5 kW/kg rated is sound (E): compressed aluminium coils (about +25 %) plus the optimiser and a stack sweep. Above 3 needs two changes together (E): a requirement change (2:1 constant power, more inverter current, or a 10 s peak) and aluminium coils.

**Continuous.** With the jacket alone, 1.0 kW/kg rated is near the limit, and 1.35 is the nominal value without the uncertainty stack. Oil spray on the end windings plus a slot cooling channel could give 1.5 to 2 kW/kg rated (E, from the doubling of continuous J in direct-cooling tests). Above 2 needs in-slot direct oil cooling and a lower iron-loss factor. That factor is 5.3 today, from measured-over-model loss on other machines. Only a test of our own prototype can lower it.

## Where each lever sits in the tool

Checked in the code on 2026-12-10.

| Lever | In the tool | Where, or the work needed |
|---|---|---|
| Base speed share, gear ratio, peak duration, insulation class | Modelled (owner inputs) | `BikeSpec.base_share`, `ratios`, `Requirements.peak_duration_s` (30 s), `insulation_class` (H, hot spot 160 °C). Re-running the bike study at base share 0.5 answers the biggest open question. Cost: one study, no code |
| Bus voltage, device current, switching frequency | Modelled | `Requirements.bus_voltage_v`, `max_bus_voltage_v`, `phase_current_a`, `switching_frequency_hz`. The ripple rule `turns.RIPPLE_HALF_SHARE` 0.25 assumes hard chopping at zero back-EMF, twice the soft-chopping ripple. A soft-chopping option is small work |
| Water jacket | Modelled | `srmapp.cooling.Jacket` |
| End-winding oil spray | Modelled, not refused | `cooling.EndSpray`, two measured rigs in `SPRAY_H` (190 to 910 and 3500 to 4800 W/(m² K)), Diala oil cp. The bike spec has no spray entry yet. Needs the owner's spray values and a second `coolings` entry |
| Slot channel cooling | Modelled for water-glycol only | `cooling.SlotOil` with `water_glycol_50`. Oil in the slot and shaft oil raise `MissingCoolingData` (no cited h or oil properties). Needs cited oil data and a duct correlation for oil: medium |
| Wet direct coil cooling (oil touching the conductors) | Not modelled | New network path in `srmapp.thermal_network` and a cited h. Medium to large |
| Aluminium, compressed coils | Not modelled | `materials/data` has only `copper.json`. `Design.coil` is a material name. Needs an aluminium material file (resistivity, density, thermal data), a fill above `max_slot_fill` 0.6 (field allows 0.9), and mass and resistance paths that read the coil material. Small to medium |
| Peak current density | Modelled | The thermal rating sets it. `J_SCREEN` and `J_PEAK_SCREEN` are wide screens |
| Steel grade | B-H only | NO20, NO10, 20JNHF1300 have B-H curves. Only 10JNEX900 has loss, thermal and mechanical data, so other grades cannot be rated (`MissingLossData`). Needs cited loss tables and thermal and strength blocks: small per grade |
| Pole count | Modelled | `generator.POLE_SETS`. 16/12 and 24/16 drop above the 2780 Hz iron cap, which is the end of the measured loss factor, not a physical limit |
| Air gap | Fixed rule | `generator._machine`: OD/400, clamped to 0.3 to 0.8 mm. Generate stage 3 open question 3 makes it a parameter with the gap-closure check. Small |
| Main dimensions, stack | Modelled | Random search now. Generate stage 2 (stack sweep), stage 3 (Bayesian optimiser) |
| Pole tip and outline shape | Planned | Generate stage 4 splines. Mostly ripple, little mass |
| Rotor holes | Planned | Generate stage 4 Refine, with the rotor elastic FE. Worth about 3 to 4 % mass on the bike rotor (E) |
| Segmental rotor, double stator, axial flux | Not modelled | New topology in `srmcore.topology` and `geometry`, new stress model, and a drive model with mutual coupling (maps hold one excited phase today). Large |
| Windage of a filled rotor | Partly | `srmcore.thermal.windage` is a smooth-cylinder lower bound. Interpolar filler is not a geometry option |
| Iron-loss factor (continuous) | Modelled, conservative | `cooling.K_IRON_HI_CONTINUOUS` 5.3. Needs a measurement on our prototype |

## Gaps

- No source gives the SSRD's active-mass members, peak duration, current density, voltage or rotor type.
- No source quantifies, for one SRM, how much each lever adds alone. The lever sizes above come from different machines or from my scaling.
- I could not read Besharati (Newcastle 60 kW), the Nottingham 45 kW aerospace paper, Radun 1992 or the UT Dallas papers in full. Their numbers here come from the owner's ranking file or from NASA's quotation.
- The base-share, aluminium and peak-duration estimates assume torque scales with stack and current density alone. A tool run must check them before any decision.

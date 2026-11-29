# Tesla and Lucid traction motors: what the companies publish

Research note, 2026-11-29. Benchmarks for power density and design choices for the bike motor and the car motor.

## Question

What do Tesla and Lucid publish about their traction motors? For each motor family: type, peak and continuous power and torque, top speed, mass, power density, cooling, rotor and stator design, lamination, bus voltage and efficiency.

Grades follow `docs/r5-sources.md`: **A** a published measurement or standard, **B** a manufacturer figure or a paper or datasheet with a stated method, **C** secondary, inferred or carried over. A patent is grade B for what it discloses. The link from a patent to a named product is grade C unless the company states it. Downloaded pages were kept outside the repo. Only URLs are recorded.

## Summary

Power is peak power, as the source prints it. No source gives a duration for the peak. "DU" is the complete drive unit (motor, inverter, gearbox and differential).

| Motor | Type | Peak kW | Peak N·m | Max rpm | Mass | kW/kg | kW/L | Grade |
|---|---|---|---|---|---|---|---|---|
| Tesla 3D7 (Model 3/Y rear) | PM synchronous | 194 | 340 (motor) | 19 000 (as printed, see 1.1) | not found | not found | not found | B |
| Tesla 3D6 (Model Y rear) | PM synchronous | 220 at 5000 rpm | 440 | not found | not found | not found | not found | B |
| Tesla 4D2 (Model 3/Y Performance rear) | PM synchronous | 265 (Model 3), 291 (Model Y, GB/T 18488-2024) | 459 / 490 | 19 000 (as printed) | not found | not found | not found | B |
| Tesla 3D3 (AWD front) | induction | 137 | 219 | 17 000 (as printed) | not found | not found | not found | B |
| Tesla TL2 (AWD front, newer) | not stated | 176 | 238 | 19 000 (as printed) | not found | not found | not found | B |
| Tesla Model S/X Plaid, per motor | PM synchronous, carbon-fibre-wrapped rotor | 295 | not found | not found | not found | not found | not found | B |
| Tesla Semi, 3 motors | not stated | 800 total | not found | not found | not found | not found | not found | C |
| Lucid Zeus single DU (Air) | PM (C) | 500 | 5800 at the output shaft | 20 000 motor (C), 3700 output | 74 kg DU | 6.8 stated, 6.76 computed (DU) | 12.9 computed (DU box) | B |
| Lucid Zeus twin DU (Air Sapphire, Gravity) | PM (C) | 1000 | 10 000 at the output shafts | 3700 output | 145 kg DU | 6.9 stated, 6.90 computed (DU) | 9.3 computed (DU box) | B |
| Lucid Atlas DU (midsize, 2026) | PM or induction variants | not found | not found | not found | not found | up to 3.7 stated (DU) | not computable | B |
| Lucid Air motor alone | PM, 6 poles | not stated for the motor | not found | 20 000 | 31.4 kg (C) | not computable on one basis | not found | C |

Formulas. kW/kg = peak kW / DU mass. kW/L = peak kW / (length x width x height of the bounding box Lucid prints). The box volume is larger than the solid volume, so kW/L reads low.

## 1. Tesla

### 1.1 Model 3 and Model Y (PM rear, induction front)

Source: Tesla Model 3 and Model Y owner's manuals, section "Subsystems" (China English edition, read 2026-11-29): https://www.tesla.cn/ownersmanual/model3/en_cn/GUID-E414862C-CFA1-4A0B-9548-BE21C32CAA58.html and https://www.tesla.cn/ownersmanual/modely/en_cn/GUID-E414862C-CFA1-4A0B-9548-BE21C32CAA58.html. The tesla.com editions returned HTTP 403.

- **Type (B):** "Rear motor: AC permanent magnet synchronous motor, liquid-cooled, with variable frequency drive. Front motor (AWD vehicles): AC induction motor, liquid-cooled". The manual does not say "PMSynRM". That name, and the "permanent magnet switched reluctance" label, come from interviews and press only (C).
- **Model 3 table (B), "Max Power / Max Torque / Voltage":** 3D3 137 kW at 17 000 rpm, 219 N·m, 320 V. 3D7 194 kW at 19 000 rpm, 340 N·m, 320 V. 4D2 265 kW at 19 000 rpm, 459 N·m, 330 V. TL2 176 kW at 19 000 rpm, 238 N·m, 330 V. Gearbox 9.03:1.
- **Model Y table (B):** 3D3 137 kW at 6380 rpm, 3D6 220 kW at 5000 rpm (440 N·m), 3D7 194 kW at 5400 rpm, 4D3 220 kW at 5810 rpm (410 N·m). Rows marked "GB/T 18488-2024": 3D6 225 kW at 5500 rpm (428 N·m), TL2 176 kW at 8200 rpm, 4D2 291 kW at 6900 rpm (490 N·m). Gearbox 9:1.
- **Conflict:** the two manuals print different rpm for the same motor code (3D3: 17 000 against 6380 rpm). The Model Y rpm reads as the speed of peak power. The Model 3 rpm may be the top motor speed. The manuals do not define it, so the top speed is not confirmed.
- **What the power means:** "Max Power" is motor peak power. The GB/T 18488 rows state the Chinese motor test standard, so their method is named. No duration, no continuous power, no temperature.
- **Continuous power (B, vehicle level):** Tesla's Austrian support page "Maximale 30-Minuten-Leistung" (https://www.tesla.com/de_at/support/maximum-30-minute-power-values) gives the UN ECE R85 30-minute power per version. A search excerpt shows 88 kW and 114 kW (rear axle) for rear-wheel-drive Model 3 rows. The page returned 403, so the version mapping was not read. Treat as C until read.
- **Bus voltage (B):** pack nominal 350 V DC (Model 3, built after about July 2025). The motor table prints 320 V and 330 V.
- **Rare earth (C):** at Investor Day 2023 Colin Campbell (Tesla VP powertrain engineering) said Tesla cut rare earth use in new Model 3 drive units by 25 % from 2017 to 2022, and that the next drive unit's PM motor uses no rare earth. Read only in press (Electrek, TechCrunch, 2023-03-01). Slides not read.
- **Cooling design (B, patent):** US 12,398,797 B2 (Tesla, priority 2017-06-30), "Electric drive unit cooling systems with annular oil distribution assembly". Oil from a pump and heat exchanger feeds a stator cooling ring around the stator. Jet rings spray oil onto the end windings, twelve holes per ring. No flow, temperature or motor type is printed. The link to the Model 3 drive unit is not stated (C).
- **Rotor design (B, patent):** US 2026/0155691 A1 (Tesla, priority 2024-12-02; inventors include K. Laskaris), "Rotor structure with non-magnetic filler". A polymer, fibre or aluminium filler bonded in a lamination cavity replaces steel bridges and ribs, which short-circuit magnet flux. Example: four-pole rotor. No speed, stress, magnet grade or lamination thickness.
- **Not found:** motor or drive-unit mass, lamination grade and thickness, slot and pole count of the production motors, winding type, efficiency.

Use for srm-forge: Tesla's production motors spin to about 17 000 to 19 000 rpm on a 9:1 gear (if the Model 3 rpm column is the top speed). That is in the same range as the bike's 20 000 rpm limit.

### 1.2 Induction motor (Model S/X before 2019, AWD front)

Source: US 8,154,167 B2, "Induction motor lamination design" (Tesla Motors, Y. Tang, priority 2010-02-18), https://patents.google.com/patent/US8154167B2/en. Grade B for the design. The link to a named product is not stated (C).

- Three-phase, four-pole. Stator 60 slots (48 and 72 as alternatives). Rotor 74 teeth with a single layer of solid conductors, "copper and aluminum" named as options.
- Air gap 0.5 to 0.8 mm (preferred). Air-gap peak flux density near 1.6 T, rotor tooth bridge near 2.4 T. Stator diameter to length at least 1.5:1. Tooth length 4 to 6 times tooth width.
- Lamination: "steel" with an insulating coating. Thickness not stated. No speed, power or torque.

Use for srm-forge: none for the SRM directly. The 0.5 to 0.8 mm gap is a reference point for a production traction machine.

### 1.3 Model S/X Plaid (carbon-wrapped PM rotor)

Sources: Tesla Model S and Model X owner's manuals, China English edition, https://www.tesla.cn/ownersmanual/models/en_cn/GUID-E414862C-CFA1-4A0B-9548-BE21C32CAA58.html (B); WO 2021/225902 A1, "Permanent magnet motor with wrapping" (Tesla, priority 2020-05-04; US 2023/0179045 A1; AU 2021268591), https://patents.google.com/patent/WO2021225902A1/en (B).

- **Type (B):** "AC permanent magnet synchronous motor, carbon-fiber-wrapped rotor, liquid-cooled, with variable frequency drive (2x motors in the rear)".
- **Power (B):** "Rated Max Power" Plaid front 295 kW, rear 295 kW. Non-Plaid AWD: front 240 kW, rear 202 kW. The table does not say whether the rear 295 kW is per motor or for both rear motors. Gear 7.56:1 on all Plaid motors. Top vehicle speed 280 km/h (Model S Plaid, China). Vehicle peak 1020 hp is on tesla.com/models (search excerpt only, page returned 403; C).
- **Rotor (B, patent):** the fibre sleeve holds the magnet pole pieces. No metallic retention, and the magnets are not fully enclosed by the rotor. Carbon fibre wound under pre-tension on filament-winding equipment. Sleeve "0.1-2 mm" (other embodiments up to 5 mm). Poles "for example, a three-phase, four pole design or a six pole design". The patent states "a peak power increase of up to 25% or more" against a design with bridges, without a stated baseline. No speed, magnet grade, lamination or tension value.
- **Not found:** top motor speed, mass, torque per motor, lamination, stator winding, efficiency.

Use for srm-forge: an SRM rotor has no magnets to retain. The Plaid sleeve exists to remove the iron bridges of a PM rotor, so it is no benchmark for an SRM rotor sleeve. The rotor stress limit stays the 10JNEX900 strength check in `srmapp.limits`.

### 1.4 Cybertruck and Semi

- **Cybertruck (B):** owner's manual, https://www.tesla.cn/ownersmanual/cybertruck/en_ca/GUID-32CD64C8-5661-45A8-BFB6-35603858F7FB.html. Cyberbeast: front one PM synchronous motor, rear "Two AC induction motors". Premium AWD: front induction, rear PM synchronous. Long Range: rear PM synchronous. Gear 15.02:1. The table, as extracted, prints the Cyberbeast rear as induction. This is the opposite of what press reports, so check the page before use. No power, torque or mass in this section.
- **Semi (C):** "Three independent motors on the rear axles", drive power up to 800 kW, 1.7 kWh/mile, as quoted by electrive.com (2026-02-10) from tesla.com/semi. The Tesla page returned 403 and was not read. No motor type, mass or voltage.

## 2. Lucid

"Wunderbox" is Lucid's on-board charger and high-voltage management unit (up to 21 kW AC, 1000 V), not a motor. Lucid's drive units are named Zeus (Air, Gravity) and Atlas (midsize platform).

### 2.1 Zeus drive units (Lucid Air, Gravity)

Source: Lucid Technologies page, "Motor Drive Units", https://lucidmotors.com/technologies (read 2026-11-29). Grade B: a manufacturer figure, no test method stated. "Complete drive unit" = inverter, motor and gearbox.

| Item | Zeus single | Zeus twin |
|---|---|---|
| Power | up to 500 kW (650 hp) | 1000 kW (1340 hp) |
| Output torque | up to 5800 N·m | up to 10 000 N·m |
| Output speed | up to 3700 rpm | up to 3700 rpm |
| Mass, complete DU | down to 74 kg | 145 kg |
| Voltage range | 400 to 1000 V | 400 to 1000 V |
| Box size | 282 x 357 x 386 mm | 646 x 338 x 491 mm |
| Power-to-weight, stated | up to 6.8 kW/kg | up to 6.9 kW/kg |
| Axle torque-to-weight, stated | up to 78 N·m/kg | up to 69 N·m/kg |
| kW/L, computed (box) | 500 / 38.9 L = 12.9 | 1000 / 107.2 L = 9.3 |

- "Up to" and "down to" mean the best configuration. The 500 kW and the 74 kg may belong to different versions.
- **Older claim (C):** "more than 650 hp" and "41 hp per liter" (30.6 kW/L) for the 2020 Air drive unit, quoted in press (electriccarsreport.com, 2020-09). The volume basis is not stated, so it does not match the box figure above.
- **Motor (C):** 20 000 rpm PM motor (IEEE Spectrum, 2021, author's narration). Motor alone 31.4 kg, against 40.1 kg for a Tesla motor, from Lucid's Tech Talk "Drive Unit: Motor" with P. Rawlinson and E. Dlala (2022), as reported by InsideEVs. The video was not watched. The motor's own peak power is not stated, so a motor-only kW/kg is not computable on one basis.
- **Cooling (B, patent):** US 10,158,263 B2, "Motor cooling system utilizing axial cooling channels" (Atieva, Lucid's former name; inventors include E. Dlala; priority 2016-08-17), https://patents.google.com/patent/US10158263B2/en. Dielectric motor or transmission oil runs in axial channels about 1 mm wide, one per stator tooth, inside the lamination stack. It enters a manifold at mid-stack, flows to both ends and then over the end windings. Flow 10 to 20 L/min, pressure drop 2 to 30 kPa, oil temperature rise 5 to 20 °C. Against a water jacket, the patent's case (about 3100 W loss) lowers peak lamination temperature by about 40 °C, and by about 23 °C against round yoke channels. Press reports ATF in stator channels for the Air motor (C).
- **Winding (B, patent):** US 11,855,498 B2, "Patterns for balanced stator windings in electric motor" (Atieva; inventors Y. Deshpande, V. Meenakshi Sundaram, E. Dlala; priority 2020-11-19), https://patents.google.com/patent/US11855498B2/en. Wave winding of rectangular conductors, six per slot. 72 slots, six-pole rotor, three phases, three balanced parallel paths. It names hairpins as the earlier approach with about 216 welds. The patent does not name the Air. Press says the Air motor is six-pole and wave-wound (C).
- **Bus voltage:** 400 to 1000 V DU range (B). Pack "Peak Voltage: Up to 926 V" (B, same page). IEEE Spectrum states 924 V (C).
- **Vehicle (B):** Lucid Gravity page, https://lucidmotors.com/gravity: max power 560, 828 and 1070 hp by trim (model year 2027).
- **Not found:** continuous power or torque, peak duration, lamination grade and thickness, magnet grade, rotor topology, motor efficiency (Lucid states only vehicle efficiency, "up to 4.6 miles per kWh", C).

Use for srm-forge: 6.8 kW/kg for a complete drive unit with inverter and gearbox is the published top car benchmark. A bike motor plus planetary gear, compared on the same basis, needs its inverter mass added. The oil-in-tooth-channel cooling is a patented option, with numbers from the patent's own case, that the cooling setup does not yet model (`srmapp.cooling` refuses slot oil and end spray today).

### 2.2 Atlas drive unit (midsize platform, 2026)

Sources: Lucid Technologies page (B, above); Lucid 8-K exhibit 99.1, 2024-09-10, https://www.sec.gov/Archives/edgar/data/1811210/000162828024039963/ex991-techandmanufacturing.htm (B); Lucid Investor Day story, 2026-03-12, https://lucidmotors.com/stories/lucid-investor-day-midsize-platform-atlas-drivetrain-unveiled (B).

- "Permanent magnet & induction motor variants available." Complete unit power-to-weight "Up to 3.7 kW/kg (4.9 hp/kg)". Voltage 400 to 1000 V. Box 406 x 382 x 286 mm (44.4 L).
- The 2024 filing calls the current (Zeus) drive unit "miniaturized" and Atlas "in development". The 2026 story says Atlas is "smaller, lighter, and simpler" with identical front and rear housings. No power, torque, speed or mass. Press reports 30 % fewer parts and 23 % lighter than Zeus (C).
- Atlas power is not published, so its kW/L is not computable.

### 2.3 Lucid racing drive unit (C)

About 32 kg and up to 469 hp, "14.7 hp/kg" (about 10.9 kW/kg), quoted from Rawlinson in press (motor1.com, 2022). Not a road motor. Included only as the highest Lucid number found.

## Not found

- Mass of any Tesla motor or drive unit from a Tesla source.
- Continuous power or torque of any motor from either company, except Tesla's R85 30-minute vehicle power (page not read).
- Peak power duration for any motor.
- Lamination grade and thickness for any Tesla or Lucid motor. Tesla and Lucid patents say only "steel". The Munro teardown reports (leandesign.com) list lamination thickness, but they are paid and were not read.
- Motor efficiency claims with a number, from either company.
- Top motor speed of the Plaid and Cybertruck motors from a primary source.
- Slot and pole counts of the production Tesla motors.
- Any SAE or IEEE paper by Tesla or Lucid engineers on these motors. A search found none. No ORNL benchmark of a Tesla or Lucid motor was found.
- The Lucid Tech Talk video and Tesla Investor Day 2023 slides were not read (video or not reachable).

## What this means for the bike and the car motor

1. Car benchmark: Lucid Zeus 6.8 kW/kg and about 12.9 kW/L (box), for a complete drive unit with inverter and gearbox (grade B, no peak duration).
2. The 6.76 kW/kg and 12.9 kW/L above are computed from Lucid's own figures, and the box sizes and masses are exact as printed. The error against the owner's 10 to 15 % target comes from the unknown basis (best-case "up to" figures, peak duration unknown), not from the arithmetic.
3. Top motor speeds near 17 000 to 20 000 rpm are normal in production (Tesla B with a column conflict, Lucid C). The bike's 20 000 rpm limit is in that range.
4. No lamination thickness is published by either company. The 0.10 mm 10JNEX900 choice has no Tesla or Lucid benchmark.
5. Lucid's oil channels in the stator teeth (patent, B) are the one published cooling design with numbers that the cooling setup could take up later.

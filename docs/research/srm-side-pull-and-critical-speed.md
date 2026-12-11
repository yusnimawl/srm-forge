# Side pull and first critical speed: sources for the finalist checks

**Partial: research stopped 2026-12-11 by owner decision; work moved to the Duet channel.**

Scope: the owner's 2026-12-11 finalist checks (core spec §11): (a) the side pull (unbalanced magnetic pull, UMP) of an off-centre rotor, added to the air-gap check (`GAP_SHARE` 0.5), and (b) a first critical speed from a shaft-and-stack model with cited bearing stiffness, at least 1.3 x top speed (`BENDING_MARGIN`), with the Dunkerley check kept beside it.

Marks: **P** primary source (catalogue, paper, standard) read by me; **S** secondary (a paper quoting another, or a search-index text only); **E** my estimate from the numbers given (no FE run); **R** read in this repository.

## 1. Bearing stiffness

### What the catalogues print

| Bearing | Printed value | Source | Mark |
|---|---|---|---|
| SKF 7005 CD/P4A (steel balls, 15°) | DB/DF static **axial** stiffness: A 25, B 33, C 46, D 64 N/µm; preload GA 35, GB 70, GC 140, GD 280 N; 14 balls of 6.35 mm; fHC 1 | SKF product data sheet, generated 2020-10-27, [rs-online copy](https://docs.rs-online.com/6f8a/A700000007135878.pdf) | P |
| SKF 70 .. CD series, size 05 and 06 | Table 28b "Static axial stiffness for two bearings arranged back-to-back or face-to-face – 70 .. D series": size 05 (25 mm) A 25, B 33, C 46, D 64; size 06 (30 mm) A 30, B 40, C 55, D 77 N/µm | SKF Super-precision bearings catalogue 13383_2 EN, printed p. 177 ([PDF](https://cdn.skfmediahub.skf.com/api/public/0901d19680495562/pdf_preview_medium/Super-precision_bearings_catalogue_-_13383_2_EN_pdf_preview_medium.pdf)) | P |
| SKF hybrid (HC) | "the calculated value should then be multiplied by a factor of 1,11 (for all arrangements and preload classes)" | same catalogue, "Axial stiffness", printed p. 172 | P |
| SKF, conditions | "These values apply to bearing pairs mounted with a near zero interference fit on a steel shaft, under static conditions and subjected to moderate loads." | same, p. 172 | P |
| SKF, radial | No radial stiffness table for angular contact bearings. The only radial values are Diagram 10 (below) and the cylindrical-roller table 7 (p. 275) | same | P (absence) |
| NSK 30BNR19H (ceramic balls, 18°) | DB/DF preload EL 25, L 112, M 224 N; axial rigidity EL 31, L 55, M 73 N/µm; limiting speed 46 800 (grease) and 72 800 (oil-air) r/min | NSK Super Precision Bearings, CAT. No. E1254n (2026), printed p. 63 ([PDF](https://www.nsk.com/content/dam/nsk/common/catalogs/ctrgPdf/bearings/e1254.pdf)) | P |
| NSK web page 30BNR19HTYNSUMP3 | Same EL/L/M table, 18°; limiting speeds 32 000 / 37 000 r/min ("ball guided cage ... lower") | [nsk.com](https://www.nsk.com/engineering/30bnr19htynsump3-apn.html) | P |

The NSK speeds differ. The catalogue row 30BNR19H gives 46 800 / 72 800 r/min. The YN web page gives 32 000 / 37 000 r/min, and `docs/r5-sources.md` §11 uses the web page. The cage suffix (TYN or T) decides which speed applies. I did not check that further.

### From axial to radial (cited rules)

| Rule | Source | Mark |
|---|---|---|
| NSK Table A: radial rigidity = axial rigidity x factor. 15°: EL 6.5, L 6.0, M 5.0, H 4.5. 18°: 4.5. 25°: 2.0. 30°: 1.4 | NSK E1254n, p. 63, "Calculation of radial rigidity" | P |
| Schaeffler: "cr ≈ 6 · ca for α = 15°", "cr ≈ 5 · ca for α = 17°", "cr ≈ 2 · ca for α = 25°" | Schaeffler SP 1, §1.4.3, p. 38 ([PDF](https://www.schaeffler.com/remotemedien/media/_shared_media/08_media_library/01_publications/schaeffler_2/catalogue_1/downloads_6/sp1_de_en.pdf)) | P |
| Schaeffler B7005-C-T-P4S-UL axial rigidity L 30.4, M 45.5, H 62 N/µm | search-index text of a distributor data sheet (download failed) | S |

### Radial stiffness of each candidate pair (E)

Per DB pair at preload A or EL, before the speed effect:

| Pair | Axial (N/µm) | Radial (N/µm) |
|---|---|---|
| SKF 7005 CD/HC DBA | 25 x 1.11 = 27.8 | x 6 = 167 (Schaeffler), x 6.5 = 180 (NSK EL) |
| SKF 7006 CD/HC DBA | 30 x 1.11 = 33.3 | 200 to 216 |
| NSK 30BNR19H DB, EL | 31 | x 4.5 = 140 |
| NSK 30BNR19H DB, L / M | 55 / 73 | 248 / 329 |

If the "M" in the owner's NSK designation means medium preload (open in `docs/r5-sources.md` §11), its radial stiffness is 329 N/µm. This is about twice the stiffness at EL.

Open point: the catalogue values are for two bearings side by side. If the bike puts one bearing at each end of the shaft, each support has about one bearing. That is about half of the pair value, and the preload then goes through the shaft. I did not find a catalogue rule for that layout.

### Speed and fit effects

- SKF Diagram 10, "Radial stiffness of spring preloaded bearings", printed p. 68 (read from the rendered figure, **P**). 7007 CE with steel balls falls from about 193 N/µm at rest to about 107 N/µm at speed factor A = n·dm = 2.2 x 10⁶ mm/min (−45 %). 7007 CE/HC with ceramic balls falls from about 214 to about 151 N/µm at A = 2.5 x 10⁶ (−30 %). At A = 1.0 x 10⁶ the curves read about 207 (hybrid, −3 %) and about 165 (steel, −15 %).
- Bike speed factors (E). 7005: dm 36 mm, so A = 0.72 x 10⁶ at 19 890 r/min and 0.93 x 10⁶ at 1.3 x top speed. 7006: dm 42.5 mm, so 0.85 and 1.10 x 10⁶. NSK 30BNR19: dm 38.5 mm, so 0.77 and 1.00 x 10⁶. On the hybrid curve the drop at 1.3 x top speed is about 3 to 5 % (E). The curve is for a different size and for a spring (constant) preload.
- Schaeffler SP 1 §1.8.3.2, p. 57 (**P**): "The rigidity of a rigidly preloaded bearing arrangement increases during mounting due to the influence of fit compared with the catalogue data. In operation, it increases further due to the expansion of the ring as a result of centrifugal force at high speeds and due to the thermally induced radial expansion of the shaft and inner ring." So with a fixed-position (rigid) preload, the stiffness goes up with speed. With a spring preload it goes down (SKF Diagram 10).
- SKF p. 162 (**P**): the preload rises with the centrifugal force for "constant position arrangements", with temperature differences and with the fits. The mounted preload is Gm = f f1 f2 fHC G. For 7005 CD the data sheet gives f 1.05, f1 1, f2A 1, fHC 1.
- SKF p. 68 (**P**): "A loose fit on a mating component can have a negative influence on the stiffness of a bearing arrangement."
- Safe-side choice for the check (E): use the catalogue static value with a fixed preload. A spring preload needs the speed drop from Diagram 10.

## 2. Rotordynamic model

### Sources

- Friswell, Penny, Garvey, Lees, *Dynamics of Rotating Machines*, Cambridge University Press 2010, excerpt p. 9 ([excerpt](https://assets.cambridge.org/97805218/50162/excerpt/9780521850162_excerpt.pdf), **P** for the excerpt only). Electrical machine rotors "are often laminated ... which gives rise to uncertainty about the rotor stiffness". "Unbalanced magnetic pull (UMP) ... can significantly influence the rotordynamics (see Chapters 5 and 7)." Excerpt p. 2: gyroscopic moments change natural frequencies with speed, and bearing stiffness varies with speed. I did not read chapters 5 and 7.
- dos Santos, Bavastri, Luersen, "Assessment of numerical models to represent the laminated rotor core of electrical machines", COBEM 2009 ([PDF](https://www.abcm.org.br/anais/cobem/2009/pdf/COB09-3141.pdf), **P**; they quote API 684 and Kim and Kim 2006, which are **S** here).
  - API 684 (2005), as quoted: model the stack as an equivalent shaft diameter, chosen so that the added mass equals the core mass.
  - Kim and Kim 2006, as quoted: increase the shaft diameter at the core by 17 to 23 % of (core OD − shaft diameter).
  - Chen et al. 2008, as quoted: fitted E is 225 GPa for the shaft and 15 GPa for the laminates.
  - Own tests: 9 squirrel-cage rotors, free-free hammer tests.
    - Table 5 (minimum-error parameters): equivalent-diameter increase pt 10 to 55 % (mean 31.2 %); stack modulus E_pct 5.1 to 21 GPa (mean 12.0 GPa, that is 2.5 to 10 % of steel); shaft-to-core spring Kc 1e10 to 1.7e11 N/m.
    - Table 6, with one fixed parameter: frequency errors 1.3 to 20 %. The branched model (Model 03) stays below 5 % on 7 of 9 rotors.
    - These rotors have cage bars and end rings, which add stiffness. An SRM rotor has neither, so its stack stiffness should be lower (E).
- Garvey, Penny, Friswell, Lees, "The stiffening effect of laminated rotor cores on flexible-rotor electrical machines", IMechE 2004 (found only in reference lists, **S**). It models the core as an orthotropic material.
- Dunkerley and the beam formulas used today: `docs/r5-sources.md` §10 (R). Grade C, with no measured check.

### Recommended minimal model (E)

1. Use a 1D Timoshenko beam FE of the stepped shaft: 45 mm at the stack, the journal diameter at the bearings (25 or 30 mm bore, which is smaller than the 45 mm shaft), with shear deformation.
2. Model the stack as added mass and diametral inertia, spread over the stack elements, with zero bending stiffness. This is the safe side. Add a sensitivity case with E_stack about 5 GPa over the yoke annulus: the lowest fitted value in COBEM 2009 Table 5, and the paper's rotors have cage bars.
3. Model each bearing as a radial spring at its centre, using the §1 values per support. Test two cases: half pair per end, and full pair per end. Leave out bearing damping (it has little effect on undamped criticals, E).
4. Add gyroscopic terms (polar inertia x Ω) and compute the forward-whirl first critical at Ω = ω. Without them the result is the stationary first mode.
5. Add the magnetic negative stiffness −k_m (§3) at the stack nodes, spread over the stack length. The other source of negative stiffness is the bearing drop with spring preload (above).
6. Benchmarks for the tests (closed form, E):
   - uniform Euler beam on rigid simple supports: ω₁ = (π/L)² √(EI/ρA), the formula already in `first_bending_rpm`;
   - the same beam with very soft springs k: rigid-body modes ω = √(2k/m) (bounce) and √(k L² / (2 J_t)) (rocking);
   - a Jeffcott rotor (massless shaft, central disk m) on springs: 1/ω² = m (1/k_shaft + 1/(2 k_b)), with k_shaft = 48 EI/L³;
   - for the Timoshenko correction, a published simply supported closed form (Han, Benaroya, Wei 1999, J. Sound Vib. 225(5); not read, **S**).

### Size of the bearing effect on the bike (E, illustrative)

- Shaft EI for 45 mm and E 200 GPa: I = 2.01e-7 m⁴, EI = 40.3 kN·m².
- For an illustrative span of 0.20 m (the real span is a placeholder, `SPAN_ALLOWANCE`): 48 EI/L³ = 241 N/µm.
- With 85 N/µm per end (half a 7005 pair), the system stiffness is 1/(1/241 + 1/170) = 100 N/µm. The frequency falls by a factor √(100/241) = 0.64 against rigid supports.
- So bearing compliance is not small. The present Dunkerley value (rigid supports) can be about 35 % high.

## 3. Magnetic stiffness (side pull)

### Sources

- Dorrell, Chindurza, Cossar, "Effects of rotor eccentricity on torque in switched reluctance machines", IEEE Trans. Magn., Oct. 2005 ([UTS copy](https://opus.lib.uts.edu.au/bitstream/10453/9198/1/2009005191.pdf), **P**).
  - Machine and method: 4-phase 8/6, air gap 0.3 mm, series-connected phase coils, SPEED PC-FEA 2D FE with an eccentric rotor, rig with movable bearing housings.
  - Peak UMP "200 N and 350 N for 30 % and 45 % eccentricities", at about 0.5 N·m torque and 7.5 A. "This force is quit[e] high and possibly enough to move the rotor slightly."
  - Mechanism: "there is more flux in the right hand pole than in the left", although the two poles of the phase are in series. UMP comes from a Maxwell stress around the gap.
  - Feedback: "during operation the unbalanced magnetic pull will tend to increase the eccentricity". The measured torque change suggests the real eccentricity was near 45 %, not the 33 % that was set.
  - Torque rises by 2 to 8 % with eccentricity (FE and measurement).
- Husain et al., "Unbalanced force calculation in switched-reluctance machines", IEEE Trans. Magn. 36(1), 2000, pp. 330–338 (index text only, **S**). The force is the difference in radial force between opposite stator poles, computed with a model of the displaced rotor. The side pull "will stress the bearings".
- Miller, "Faults and unbalance forces in the switched reluctance machine", IEEE Trans. Ind. Appl. 31(2), 1995, pp. 319–328 ([core.ac.uk record](https://core.ac.uk/works/406408), abstract only, **S**). The main source is the difference in pull between opposite poles. The forces are periodic and highly concentrated.
- "Radial force characteristics of a switched reluctance machine", 18/12, magnetic equivalent circuit ([scispace](https://typeset.io/pdf/radial-force-characteristics-of-a-switched-reluctance-38c2eohac7.pdf); full text not readable, index text only, **S**). "Parallel connected windings ... naturally and significantly reduce the unbalanced magnetic pull."
- Li and Cho 2010 on a 12/8 ([IDEAS record](https://ideas.repec.org/a/eee/matcom/v81y2010i2p407-419.html), **S**): parallel branches balance the currents and reduce the unbalanced forces.
- A lumped-parameter SRM model with "undesirable negative stiffness characteristics ... caused by the URFs" (IEEE record [infona](https://www.infona.pl/resource/bwmeta1.element.ieee-art-000006872811), now 404; index text only, **S**). I did not get the title or the numbers.
- Patent US5422525, an SRM with coils that compensate the unbalance forces ([Google Patents](https://patents.google.com/patent/US5422525)). Not read.
- Induction machines: an IEEE Access 2020 paper reports that UMP lowers the rotor natural frequency ([DOAJ](https://doaj.org/article/363233df344e4cba86c29d52671c0495), index text only, **S**). This is the usual way to combine the two: the bearing (or shaft) stiffness minus k_m.

### Size for the bike (E, no FE run)

The Dorrell machine has a gap of 0.3 mm. Its 200 N at 30 % (0.09 mm) gives k_m ≈ 2.2 N/µm. The pole area of that machine was not read, so I did not scale this to the bike.

Linear first-order estimate for one pole pair: F₀ = B²A/(2μ₀). With B 1.8 T and a pole face of about 20° x 55.9 mm x 96.4 mm = 1.88e-3 m², F₀ ≈ 2.4 kN per pole.

If the two gap fluxes differed fully as 1/g (no series coupling), k_m ≈ 4F₀/g ≈ 4 x 2.4 kN / 0.49 mm ≈ 20 N/µm. That is 10 to 20 % of the bearing stiffness in §1.

In a series flux loop through both gaps, the first-order term cancels. What is left comes from leakage, fringing and the other poles. Dorrell's FE shows that it does not vanish. Saturation reduces it further.

This bracket (about 0 to 20 N/µm) is too wide for a check. A 2D FE of the eccentric rotor is needed.

### Eccentricity to assume

I found no cited tolerance for the bike. Dorrell used 30 to 45 % in tests. A 10 % static eccentricity (0.049 mm at a 0.49 mm gap) is a common design assumption, but I did not find a source for it. **Not found.**

## 4. What exists in the repository (R)

| Piece | Where | Reusable for |
|---|---|---|
| `bending_limit`, `BENDING_MARGIN` 1.3, `GAP_SHARE` 0.5, `gap_limit` (larger closure of the continuous and peak overspeed cases against 0.5 x gap) | `src/srmapp/limits.py` | Keep as they are. The side pull adds a term to the closure in `gap_limit` |
| `first_bending_rpm` (Dunkerley, laminations lumped at mid-span, rigid simple supports, solid shaft over the span), `bearing_span` (stack + end windings + 2 x 15 mm placeholder), `rotor_weight_n`, `BearingSetup` (`span_m`, candidate, lubrication) | `src/srmapp/mechanical.py` | The Dunkerley check stays beside the FE check. The span, shaft material and masses feed the beam FE. `BearingSetup` needs a stiffness and the journal diameter |
| `rotor_stress`, `OVERSPEED` 1.2, `gap_closure` (centrifugal + thermal, with the `_rim_relief` factor; it reads up to 9.4 % low against FE) | `src/srmcore/post/rotor_stress.py` | The air-gap sum: closure + side-pull deflection ≤ 0.5 g |
| `GROWTH_LOW` 0.094 (centrifugal growth raised by 1/(1−0.094)) | `srmapp.thermal` (CLAUDE.md) | same |
| `pole_forces(problem, solution, n_stator_poles)`: per-pole [radial, tangential] force from the Maxwell stress in the moving band, scaled by depth/(band thickness) | `src/srmcore/post/forces.py` | A concentric rotor gives the per-pole forces. Their vector sum is the net pull, which is zero for a centred rotor by symmetry |
| `pole_force` in every map point, dimensions (angle, current, pole, component) | `src/srmcore/maps/point.py`, `maps/dataset.py` | The per-pole force F₀(θ, i) of the centred machine feeds the analytic 1/g² or permeance estimate with no new solve |
| Moving band: `band_inner_radius` = r_rotor + g/3, `band_outer_radius` = r_rotor + 2g/3; `mesh_at_angle` rotates the rotor nodes about the origin and zips two concentric rings by angle (`zipper_band`) | `src/srmcore/model/design.py`, `mesh/machine.py`, `mesh/band.py` | An offset rotor is not supported. To add it, translate the rotor nodes (rotor iron, shaft, `airgap_rotor` layer, inner band ring) by e after the rotation. Use e well below g/3 (0.163 mm on the bike; 10 % eccentricity is 0.049 mm). The zipper still works by angle, but the band thickness then varies by ±e. The raw-area and minimum-angle gates in `mesh_at_angle` would catch a bad band |
| Arkkio torque and `pole_forces` use (r_out − r_in) as the band thickness | `post/quantities.py`, `post/forces.py` | With an offset band this scale is wrong by up to about e/(g/3) locally (E). Compute the net force by virtual displacement instead (`virtual_work_torque` already moves the band nodes at fixed A), or by a Maxwell stress on the fixed `airgap_stator` layer |
| Test-only 2D plane-stress elastic FE: `rotor_elastic_fe`, `rotor_sector_fe`, `sector_fe`, `elastic_fe_mesh` | `tests/post/rotor_elastic_fe.py` | §5 |

Recommended side-pull approach (E):

1. Add an eccentric option to `mesh_at_angle` (a rotor translation).
2. Solve the finalist at peak current over one stroke at e = ±e₀ on one axis.
3. Take the net force by virtual work.
4. k_m = ΔF / (2e₀), the worst value over angle and current.
5. Pull deflection = F(e₀) / (k_bearing,radial,system − k_m).
6. Add it to the closure in `gap_limit`.

The cheaper analytic route, from the centred map `pole_force` with a 1/g² scaling, ignores the series-flux coupling. It over-estimates the pull by an amount no source quantifies. I found no source that gives its error against an eccentric FE.

## 5. Owner Q1: the detailed 2D stress FE on a finalist (R)

- Whole-rotor function: `rotor_elastic_fe(static, density, youngs_modulus, poisson_ratio, omega, machine)`.
  - Inputs: a `StaticMesh` (`srmcore.mesh.static.build_static_mesh(Design)`, as used in `tests/post/test_rotor_stress_fe.py`), the solid density, E, ν, ω in rad/s, and the `RadialSRMParams`.
  - Model: P2 elements on the `rotor_iron` elements only (no shaft).
  - Returns `FeStress(bore_peak, root_peak, tip_displacement)`.
- Half-pole sector function: `rotor_sector_fe(machine, density, youngs_modulus, poisson_ratio, omega, per_radius=30, element=None, body=None)`.
  - Model: its own curved gmsh mesh with a refined fillet. This is the V6 reference.
  - Returns `SectorStress`: bore_peak, root_peak, peak, peak_xy, tip_displacement, fillet and rim stresses.
  - Note: `SectorStress` has no `closure` field; its last field is `n_dofs`, and `sector_fe` passes the DOF count there correctly (checked 2026-12-11). The sector FE gives the tip displacement, not a gap closure; the closure is computed only by the analytic `gap_closure`.
- Run on a finalist with ω = 1.2 x 19 890 x 2π/60. Take E, ν and density from `load_material("10JNEX900").mechanical`, as the test does (`MECH`). Use the `PYTHONPATH` of the tests (`src;tests;tests/post`).
- **Load: centrifugal only.** The only body force is ρω²r (`LinearForm load`). There is no temperature field and no thermal strain. The hottest-temperature part of the owner's check today exists only in the analytic `gap_closure` (uniform α ΔT expansion of rotor and bore). A uniform rotor temperature with a free bore gives no thermal stress. A radial gradient, or a shaft fit, would need a thermal-strain term and a shaft interference, and neither exists.
- The material strength at temperature is not in the FE either. `rotor_stress` handles the strength and the grade allowance.

## Recommended plan inputs

1. Bearing radial stiffness per DB pair = catalogue axial x NSK Table A factor (15° EL 6.5, 18° 4.5), x 1.11 for SKF hybrid. 7005: about 170, 7006: about 205, NSK EL: 140 N/µm.
2. Decide the layout per support (one pair per end, or one bearing per end); halve the stiffness for one bearing.
3. Use fixed-position preload, so no speed reduction (Schaeffler p. 57). If spring preload is used, take the SKF Diagram 10 drop (hybrid about −5 % at A = 1e6).
4. Use a 1D Timoshenko beam FE, a stepped shaft with the real journal diameters, stack mass and inertia, stack stiffness 0, and a sensitivity case at 5 GPa.
5. Compute the forward-whirl first critical with gyroscopic terms, require at least 1.3 x top speed, and keep `first_bending_rpm` beside it.
6. Benchmark tests: the rigid simply supported beam, rigid-body bounce and rocking on soft springs, and the Jeffcott series stiffness.
7. Get the side pull from a 2D FE with a translated rotor (e₀ well below g/3), the net force by virtual work, and k_m = ΔF/2e₀ at worst angle and current.
8. Subtract k_m from the bearing stiffness in the critical-speed model.
9. Add the pull deflection F/(k_sys − k_m) to the `gap_limit` closure.
10. The owner sets the eccentricity tolerance (no source found; Dorrell tested 30 to 45 %).
11. Owner Q1: the existing FE is centrifugal only. Hot temperatures enter through `gap_closure` only. (An earlier version of this note claimed a `SectorStress.closure` argument-order bug; there is no such field, so there is nothing to fix.)

## Not found / not done

- A cited eccentricity tolerance (10 % of gap or other) for small high-speed motors.
- A quantified error of an analytic or map-based UMP against an eccentric FE for an SRM.
- Full text of Husain 2000, Miller 1995, the 18/12 radial-force paper, and the "negative stiffness" lumped-model paper.
- Friswell et al. chapters 5 and 7 (UMP as negative stiffness, laminated cores), API 684 itself, and Garvey et al. 2004 (only quoted second hand).
- A measured stack bending stiffness for an SRM rotor (all values found are for cage induction rotors).
- A catalogue rule for the stiffness of a preloaded pair split across the two shaft ends.
- The NSK speed factor for sets, and which cage (TYN or T) the owner's NSK has; this decides 32 000 against 46 800 r/min grease.
- The real bearing span and journal diameters of the bike (the span is still the 15 mm-per-end placeholder).
- A first-critical estimate for the bike motor. I did not run one (no heavy computation allowed).

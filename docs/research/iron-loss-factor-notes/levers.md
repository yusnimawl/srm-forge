# Design and operating levers to cut iron-loss heating in a 20 000 rpm SRM

Research status: WebSearch worked; WebFetch of full texts failed (ECONNREFUSED on macsphere/Newcastle, 403 on Nottingham/Semantic Scholar). Everything below rests on search-result snippets, so few quantitative magnitudes were obtained. Gaps are stated per section. Nothing here is a verified number unless it is in "Cited Findings".

## Pole count and stator electrical frequency (6/4, 8/6, 12/8; gear ratio / top speed)

### Takeaway
Published sources agree qualitatively that fewer poles means lower commutation/electrical frequency and lower core loss at high speed; a 12/8 was nonetheless chosen for a 22 000 rpm, 150 kW traction SRM (Fairall thesis), so frequency is traded against torque ripple and phase count. No source found gives a quantitative loss-vs-pole-count curve at 10 to 20 krpm. Lowering top speed to cut f = Nr x rpm/60 is consistent with the physics, but I found no published practice statement on gear-ratio choice for this reason.

### Cited Findings
- Stator/rotor pole numbers set the switching frequency, and lower pole numbers are more effective at reducing core loss in the high-speed region; that study used 4/2 and 4/4 machines — [MDPI Machines 6(1):4](https://www.mdpi.com/2075-1702/6/1/4) (snippet only)
- A 43 kW hybrid-vehicle SRM study compared 6/4, 8/6 and 12/8: 6/4 simplest but more torque ripple; 12/8 lower ripple; 4-phase 8/6 expected at lower commutation frequency than 12/8 but needs a 4th phase and costlier drive — [Nottingham 43 kW SRM](https://nottingham-repository.worktribe.com/OutputFile/869966) (snippet only)
- A thesis on high surface-speed SRMs selected a parallel-connected 12/8 for a 22 000 rpm, 150 kW traction machine — [Fairall, McMaster 2017](https://macsphere.mcmaster.ca/bitstream/11375/22047/2/Fairall_Earl_W_2017Sept_PhD.pdf) (snippet only; reasons and loss numbers not read)
- Iron loss rises in proportion to speed and to flux density or its square (patent statement of the standard model) — [US 5760565](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5760565)
- High-speed operation raises AC copper loss (skin, proximity) and iron loss — [Besharati, Newcastle 2017](https://dspace.ncl.ac.uk/jspui/bitstream/10443/3878/1/Besharati%2C%20M%202017.pdf) (snippet only)

### Inferences
- Frequency scales with Nr x rpm. With our own test numbers, Nr=4 at 16 575 rpm is 1105 Hz and Nr=6 at 13 260 rpm is 1326 Hz; these sit near the 1.5 kHz knee of the repo's iron-factor curve, so keeping stator frequency below about 1.1 to 1.3 kHz is the cleanest pass criterion. A gear ratio that lowers top motor speed is the same lever as fewer rotor poles (unverified as published practice).
- Pole-count reduction costs torque ripple and (6/4 and 12/8 aside) self-start/phase-count flexibility; ripple matters less for a geared bike motor.

### Gaps
- No quantitative iron-loss vs pole-count comparison at 10 to 20 krpm found.
- Fairall and Lin (McMaster) theses and Besharati (Newcastle) likely hold this; could not be fetched. Retry offline.
- No source on gear ratio chosen to limit electrical frequency.

## Flux density, lamination thickness, material grade

### Takeaway
Iron loss falls with lower peak B (roughly B^2 and above for eddy/excess), thinner laminations, and higher-resistivity steel. 6.5% Si (10JNEX900) is the Chiba/Kiyota choice for their HEV SRM; Co-Fe (Hiperco-50) is reported more efficient than 35A300 in one SRM study, while in PM machines 6.5% Si beats Co-Fe because Co-Fe core loss outweighs its copper savings. No SRM-specific 0.10 vs 0.20 mm number found.

### Cited Findings
- Kiyota/Chiba's rare-earth-free HEV SRM uses high-silicon steel with low iron loss; experiments showed efficiency, torque density, size and speed range matching or beating a rare-earth PM motor — [Chiba et al., IEEE TEC 30(1)](https://vufind-test.katalog.k.utb.cz/SummonRecord/FETCH-LOGICAL-c541t-867f6e9784cb0727e72597aaa86192b8b0336c952c26302a342a310bbe34fd053) (abstract only; no loss breakdown)
- High-speed SRM with Hiperco-50 (Co-Fe) reached higher efficiency than with 35A300 Si-steel; no power density/weight reported — [Nottingham repository](https://nottingham-repository.worktribe.com/OutputFile/790804) (as quoted in search summary; page not readable)
- A rare-earth-free SRM from 6.5% Si steel was compared with low-loss 35A300 and reported a core-loss reduction (figure cut off) — same source
- PM machines: 6.5% Si at high core flux density gives lower weight and losses than Co-Fe designs; Co-Fe core loss outweighs its copper benefit — [Fernando et al., IEEE TIE 2017 / Nottingham](https://research.nottingham.edu.cn/en/publications/impact-of-soft-magnetic-material-on-design-of-high-speed-permanen)
- Higher Si raises resistivity and lowers eddy loss; 6.5% Si gives low loss and noise from 400 Hz to 10 kHz; JNEX grade is 0.10 mm (10JNEX900) — [JFE/KIT snippets](https://publikationen.bibliothek.kit.edu/1000125982/128560422), [Nippon Steel/JFE search](https://www.jstage.jst.go.jp/article/ieejias/140/1/140_29/_article/-char/en)
- Soft magnetic composite cores in a 12/8 SRM showed lower high-frequency iron loss than silicon steel despite lower Bsat — [Tohoku 2019](https://www.magnetics.jp/kouenkai/2019/doc/program/27pA-3.pdf) (snippet only)

### Inferences
- The repo already uses 10JNEX900 (the best commodity option); further gain from material is small. Remaining levers are lower B (more iron, lower power density) and amorphous/SMC (low Bsat, unproven for a 20 krpm stack).
- Lowering peak B in yoke/pole is the strongest lever by physics (loss ~ B^1.8 to 2.5), cost is mass (power density).

### Gaps
- No 10JNEX900 W10/1k vs 0.20 mm numbers extracted; use JFE datasheet.
- No SRM-specific quantification of B reduction vs power density; no amorphous SRM source found.

## Current waveform: single pulse vs continuous conduction, advance angle, freewheeling

### Takeaway
Control can trim iron loss a little at base speed (5.7 % iron loss reduction with single-pulse plus freewheeling in one 2025 IEEJ paper) but I found no source showing a large iron-loss lever at high speed, and none quantifying continuous conduction vs single pulse. Our own repo finding that continuous conduction needs a higher iron factor (10.9 to 13 vs 3.3 to 7) agrees with expecting more iron loss there, but is not a published result.

### Cited Findings
- Single-pulse with freewheeling under V/f control: copper loss -21.4 %, iron loss -5.7 % at base speed, rated torque — [IEEJ JIA 14(6), Kato et al. 2025](https://www.jstage.jst.go.jp/article/ieejjia/14/6/14_20250035/_article/-char/ja)
- Freewheeling reduces the voltage-time integral (flux), hence iron loss — same source
- Patent: long freewheel early in the pulse reduces iron loss at low/mid speed; energisation control reduces iron loss especially at mid/high speed and low torque — [US 5760565](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5760565), [US 6157160](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6157160)
- Core loss in continuous current mode has been computed by FE plus analytic methods (J. Magn. Magn. Mater. 2015); no earlier report existed — [Ris.ui.ac.ir listing](https://ris.ui.ac.ir/fa/profile/article/predicting-core-losses-and-efficiency-of-srm-in-continuous-current-mode-of-operation-using-improved-analytical-technique) (no numbers seen)
- Unipolar excitation gives lower iron loss than bipolar (single-layer SRM, IEEE TMag 2016) — [White Rose](https://eprints.whiterose.ac.uk/102967/1/2016-06-17%20Trans.Magn.%20Single%20layer%20SRMs%20supplied%20by%20square%20wave%20current%20V17.pdf)
- Turn-on/off angles have considerable effects on motoring; iron-loss dependence on angle not quantified — [Mehran Univ. 2023](https://publications.muet.edu.pk/index.php/muetrj/article/download/2714/696)

### Inferences
- Field weakening with single pulse and late turn-on keeps the flux excursion below saturation; expected to cut peak flux, hence iron loss, at the cost of torque. Unquantified; derive with srmcore maps instead.
- Because the stroke search already picks least-copper strokes, add iron loss to the stroke objective (minimum total loss) as the cheapest lever; no power-density cost.

### Gaps
- No published single-pulse vs continuous conduction iron-loss comparison at kHz.
- No advance-angle sweep showing iron loss share.

## Cooling levers and hot-spot rise per W/kg of iron loss

### Takeaway
Oil spray / direct oil cooling is the main published route for end-winding and stator cooling; I could not retrieve numeric HTCs or temperature-rise-per-loss figures. Reported HTC depends strongly on nozzle, flow and sump formation.

### Cited Findings
- Review: Wang, Li, Gerada et al., "A critical review on thermal management technologies for motors in electric cars", Applied Thermal Engineering 201 (2022): covers jacket, jet impingement, spray, immersion and slot-channel cooling for stator, winding and rotor — [Nottingham Ningbo record](https://research.nottingham.edu.cn/en/publications/a-critical-review-on-thermal-management-technologies-for-motors-i/) (numbers not seen)
- Liu, Gerada et al. (IEEE TTE 2021): reduced-parameter HTC estimation for oil spray on hairpin windings; many studies omit HTC — [Nottingham Ningbo PDF](https://research.nottingham.edu.cn:443/files/31284227/Estimation_of_oil_spray_cooling_heat_transfer_coefficients_on_hairpin_windings_with_reduced_parameter_models.pdf)
- Local end-winding HTC measurements: sump formation markedly lowers HTC; global HTC methods cannot predict hot spots — Hoffmann et al., via [Aalto](https://acris.aalto.fi/ws/portalfiles/portal/100889999/Final_oil_spray.pdf) (search summary)
- Spray cooling described as high HTC and low surface temperature — [Energies 2022 review](https://doaj.org/article/afa8c2770264467e83095169068358e0)

### Inferences
- Spray reaches end windings and ends of the stack; iron-loss heat is generated in the stator core, so a jacket (or oil on the stator back/in axial ducts) is needed to relieve it. Spray alone does not remove core heat (physics, unverified for our geometry).

### Gaps
- No HTC (W/m2K) values or K per W/kg found; fetch the Wang 2022 review and Liu 2021 tables.
- No shaft-oil or rotor-cooling numbers found.

## Published high-speed SRMs: iron-loss share and handling

### Takeaway
Papers state iron loss is significant at high speed and handled it with high-Si steel (Chiba/Kiyota), Co-Fe (Hiperco-50), SMC, pole-count selection, and control; I found no published iron-loss percent of total loss for the Kiyota 18/12 or other kHz SRMs in snippets.

### Cited Findings
- Review chapter: at high speed, where SRM performs best, core losses have a significant weight with mechanical losses — [McMaster/Newcastle theses and review](https://theses.ncl.ac.uk/jspui/bitstream/10443/5155/1/Lu%20Yang%20%20Thesis.pdf) (snippet only)
- Takeno, Chiba et al., 50 kW HEV SRM test: SRM better if idling iron loss is considered — [Semantic Scholar record](https://www.semanticscholar.org/paper/Test-Results-and-Torque-Improvement-of-the-50-kW-Takeno-Chiba/2716c1a156c89dbde7281a7b0812ad81038e4722)
- Kiyota, Kakishima, Chiba (IPEC 2014) estimate windage loss of a 60 kW HEV SRM; Chiba and Kiyota 2015 review covers iron loss — search listing, no numbers
- 22 000 rpm, 150 kW 12/8 SRM thesis (Fairall) and Newcastle high-speed, high-power SRM thesis: iron/AC-copper loss growth at speed — see above

### Inferences
- Chiba/Kiyota's approach (6.5% Si, thin gauge, geometry tuned) is the published template; repo data (iron 3 to 7x model) suggests iron loss is under-predicted there, not that it is solved.

### Gaps
- Iron-loss share of total loss in Kiyota 18/12, 15 to 100 krpm SRMs: not found.
- Full texts of Chiba 2015 TEC, Takeno 2012 TIA, Fairall, Lin, Besharati need reading.

## Ranked levers (preliminary, mostly by physics; magnitudes unverified)
1. Lower stator electrical frequency: fewer rotor poles / lower top motor speed (gear ratio) — largest, loss ~ f^1.3 to 2; costs torque ripple, possibly higher volts-per-pole.
2. Lower peak B in yoke and poles (more iron, wider yoke) — strong (~B^2); costs mass/power density.
3. Stroke choice: single pulse, later turn-on, freewheeling, field weakening; min-total-loss objective — 5.7 % iron loss at base speed published; high-speed magnitude unknown; costs torque.
4. Material: stay on 6.5% Si 0.10 mm; Co-Fe only if B-limited; SMC/amorphous unproven.
5. Cooling: stator-jacket flow up, oil to stator back; end spray for windings only (does not target core heat).

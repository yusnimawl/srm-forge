# Why measured SRM iron loss at kHz exceeds loss-separation models

Research depth: limited. About 17 tool calls; most full texts were paywalled, 403, or too large, so most claims rest on abstracts and search snippets. Nothing below was checked at a primary full text unless stated. Repo-internal numbers come from `docs/r3-loss-results.md` and `docs/r3-sources.md`.

## What causes the gap, and how large is each part?

### Takeaway
No source found splits the 3.3x to 13x gap into causes. Published evidence supports several separate contributors: manufacturing effects (about 2x at 10 kHz in assembled stators, Millinger 2018), DC bias (up to about 30 %, same paper), skin effect (less benefit from 0.1 mm than expected), and frequency-dependent coefficients. A large share of our factor is probably not iron at all, because the Kiyota "iron and other" figure is a subtraction that includes stray and AC copper loss.

### Cited Findings
- Repo: Kiyota 2014 measured "iron and other" divided by model iron is about 3 below 1.5 kHz (3.08 at 554 Hz, 2.76 at 1.50 kHz), 5.07 to 6.96 at 2.78 kHz single pulse, 9.3 to 13.0 in continuous conduction. The measured figure also holds stray and AC copper loss, so the ratio overstates the iron error; the paper's mechanical loss is a separate row and is not in it. Rule R: largest ratio per mode and frequency, rounded up to 0.1 (3.3, 7.0, 10.9, 13.0). — `docs/r3-loss-results.md` (sections "Continuous-conduction points", "Refined current-limit grid and conduction-mode iron factor (2026-11-29)")
- Kiyota's own model shows the same trend: correction factor 4 at 1 kHz and 10 at 2.78 kHz. The paper names coefficient error at high frequency, additional losses, and skin effect in the winding (as read in the repo's results doc; the paper itself was not opened by me). — `docs/r3-loss-results.md` finding 1
- Source paper identity: Kiyota, Kakishima, Chiba, "Comparison of Test Result and Design Stage Prediction of Switched Reluctance Motor Competitive With 60-kW Rare-Earth PM Motor", IEEE Trans. Ind. Electron. 61(10), 5712-5721, Oct 2014. Abstract says the prediction is close to the test except in two operating regions. Catalogue record only. — [motor.ee.eng.isct.ac.jp](https://www.motor.ee.eng.isct.ac.jp/en/paper/1420/)
- Manufacturing: measured losses of fully assembled stators in 0.1, 0.2 and 0.3 mm non-oriented SiFe are about twice the Epstein results at 10 kHz (tested 10 to 100 kHz). The authors attribute it to manufacturing effects. — [Millinger, Wallmark, Soulard, IEEE Trans. Ind. Appl. 2018 (abstract)](https://wrap.warwick.ac.uk/id/eprint/99428)
- DC bias raises iron loss by up to about 30 % (bias up to 1.6 T, same study). — same source
- Skin effect: 0.3 mm to 0.1 mm cuts loss about 50 % at 10 kHz but only about 30 % at 100 kHz, "much lower than anticipated". This is a statement about thin-lamination benefit, not about a model under-prediction at 1 to 3 kHz. — same source
- Cutting: stator-tooth punching raised iron loss 49 % (measured) and 44 % (FE) in one Tampere study, at about 50 Hz; the same group says no frequency dependence was measured. Excess loss is the component most sensitive to cutting clearance (2021 MDPI). JFE: deterioration from punching is smaller in thinner sheet (0.20 to 0.50 mm tested; not 0.1 mm). Snippets only. — [Rasilo group](https://homepages.tuni.fi/paavo.rasilo/pubs/Rasilo2016b.pdf); [MDPI 2021](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8622082/)
- Minor loops and rotation in SRM: SRM rotors see minor hysteresis loops only (unidirectional current). A Sheffield thesis (Calverley) has chapters on rotational flux components, minor-loop loss and "measured vs predicted minor loop losses"; I could not read it (file over size limit), so no numbers. — [Calverley thesis](https://etheses.whiterose.ac.uk/id/eprint/3539/1/392474.pdf)
- Repo: our Torrent-style/FIP skill notes say the Torrent 2010 model ignores rotational and minor-loop loss and is slightly low against test; Li 2022 FIP is 1 to 4 % vs FEA (11 % at 100 Hz). These are model-vs-FEA or low-frequency checks, not kHz measurements. — srm-core-loss-papers skill, `cheatsheet.md`/`patterns.md`
- Repo, low-speed side: Materu 6/4 (0.36 mm, Epstein-based) has every computed iron loss 18 to 78 % below measurement; Newcastle 12/8 measured 32.4 W vs 2.57 W predicted at 150 rpm and 118 W vs 21.13 W at 1600 rpm even with build factor 1.8 (Urgera 2024 thesis, subtraction-based). — `docs/r3-loss-results.md`, `docs/r3-sources.md` line 202
- Operating-point check: advancing turn-on 3 to 5 deg reproduces the measured current and copper loss but does not move the model iron loss, so the gap is not the stroke. — `docs/r3-loss-results.md`

### Inferences
- Measured over model rises with frequency (3 to 7) and is higher again in continuous conduction (10.9 to 13). That pattern fits (a) harmonic/minor-loop content and skin effect growing with f, and (b) AC copper plus stray loss in the subtracted figure growing with f and current. The data cannot separate them.
- A single factor near 3 below 1.5 kHz is consistent with a manufacturing/build factor (about 1.3 to 2) plus the stray term; the extra growth above 1.5 kHz needs a frequency-dependent term.
- DC bias (up to +30 %) and cut-edge (R3c already models it, -4 to +39 %) are each too small to explain 3x on their own; together with a build factor they could reach about 2x.

### Gaps
- No primary-source split of the Kiyota 18/12 loss into iron, stray, AC copper and extra. The paper was not read; the repo digitised only the readings.
- No measured value found for 10JNEX900 or any 0.1 mm NO steel at 1 to 3 kHz in an SRM, and no JFE 10JNEX900 loss-separation parameters (the repo has digitised JFE curves, grade C).
- Yan 2020, Torrent 2010, Li 2022, Melo 2024: only the repo's skill summaries were used; none compares with measurement at kHz.
- Rotational-flux and minor-loop magnitudes in SRM: not found (thesis unread).
- Rotor-end, end-region and inter-lamination losses and temperature effect at kHz: no numbers found.

## Which published models close the gap, and with what error?

### Takeaway
Frequency- and induction-dependent coefficients are the established remedy at Epstein level, but I found no paper that applies one to an SRM at 1 to 3 kHz and reports a residual error. The Kiyota paper's own model needed a correction factor of 4 to 10.

### Cited Findings
- Ionel et al. (IEEE Trans. Ind. Appl. 2006): hysteresis coefficients vary with frequency and induction, eddy and excess coefficients with induction only; "much lower errors" than fixed-coefficient models over 20 to 400 Hz and 0.05 to 2 T, with IPM and induction motor examples. No kHz data. — [Glasgow eprint 3438](https://eprints.gla.ac.uk/3438)
- Popescu and Ionel (IEEE Trans. Magn. 2007): best-fit variable-coefficient model validated on many NO steels, 20 Hz to 2.1 kHz, 0.05 to 2 T; errors "substantially lower" than conventional. Closest to our band but abstract only, no thin (0.1 mm) steel stated. — [Kentucky scholars](https://scholars.uky.edu/en/publications/on-the-variation-with-flux-and-frequency-of-the-core-loss-coeffic/)
- Classical-loss exponent changes and skin-effect corrections to the classical term are described as ways to extend loss separation to higher frequency (survey snippet); Ragusa et al. study the classical term in NO sheets (INRIM paper, 403, not read). — search snippet only; [INRIM](https://iris.inrim.it/retrieve/a5ddf171-c087-42f9-a99b-661aedcf0119/Skin_Effect_and_Losses_in_Soft_Magnetic_Sheets_From_Low_Inductions_to_Magnetic_Saturation.pdf)
- Epstein tests cannot separate classical from excess loss, so any split at kHz is model-dependent (snippet, two papers, not opened). 10JNEX900 Epstein data exist at 5 kHz in the JFE datasheet (the repo has them). — [Polito paper](https://iris.polito.it/bitstream/11583/1662493/1/1662493.pdf)
- Time-domain extension of frequency-domain models can misestimate loss under non-sinusoidal waveforms (snippet). — [Rasilo 2014](https://homepages.tuni.fi/paavo.rasilo/pubs/Rasilo2014f.pdf)
- Variable Steinmetz (Yan 2020) and FIP (Li 2022) are in the repo's skill notes; no kHz residual reported there.

### Inferences
- The cheapest evidence-backed fix is frequency-dependent hysteresis and eddy coefficients fitted to the 10JNEX900 table up to 5 kHz (the repo's `fit_loss` is valid only to 1.3 T and fits a fixed form). That would address the model-side part only.
- Reducing our factor needs the measurement-side part separated first: subtract AC copper and stray from the Kiyota "iron and other" figure (the repo already computes AC copper in wire mode) and re-derive the ratio.

### Gaps
- No residual error for any model against SRM kHz measurement.
- Faiz 2009, Krishnan and Materu were not re-read for this question; Faiz 2009 and Kiyota 2014 primary texts are unread.
- Skin-effect and Ionel papers: abstracts only.

Not verified at a primary source: every external number above except those marked as from the repo.

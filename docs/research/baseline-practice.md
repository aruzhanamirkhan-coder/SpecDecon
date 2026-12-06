# Baseline practice for Gaussian deconvolution of carbon-dot UV-Vis spectra

Research note behind SpecDecon's held-baseline hint, fitted background and edge band.
Written 2026-12-01. Sources are numbered [n] and listed at the end.

**How sure each claim is**
- **[V]**: I read it myself in the primary source (full text, supplementary file or vendor document).
- **[P]**: Partly verified. It comes from search-engine excerpts of the primary source, but the publisher blocked the full text.
- **[U]**: Unverified or not found. It is stated as such.

---

## Short answer

1. **Anchoring a drawn baseline at both ends is a common convention, not a standard.** OriginLab's Peak Analyzer has eight baseline modes. Its own example script for user-defined anchors adds the first and last data points as anchors [1–3] [V]. Nothing in the documentation requires this. The usual reason to do it: the baseline is then defined over the whole range, and the subtracted curve goes to zero at both ends, which a sum of Gaussians can reproduce.
2. **Anchoring down to 200 nm has a published precedent.** One example is a 2024 *Scientific Reports* paper on carbon dots [4] [V]. They draw an "exponential" baseline in Origin with anchors down to the last point near 6.2 eV (200 nm), subtract it, then fit 5–7 Gaussians on an eV axis in PeakFit. After subtraction the spectrum drops to zero at about 6.1–6.2 eV, and an extra Gaussian near 5.7–6.0 eV is often needed.
3. **Physically, the 200 nm end is not background.** The rise below about 230 nm is mostly real absorption: the π→π\* edge of the sp² carbon core, which onsets near 5.4–5.5 eV [7] [V]. In samples containing chloride (for example in HCl or saline), the tail of chloride absorption is added below about 215 nm [10, 11] [P]. On top of that, the instrument's photometric limit near 200 nm makes these points the least reliable (Lambda 35: stray light < 1 %T at 200 nm, so readings above about 2 A are unreliable) [9] [V].
4. **Anchoring at 200 nm therefore removes real absorbance.** Areas and percentages of the UV bands (around 250 and 275 nm, and any band near 5.8–6.0 eV) depend on where that anchor sits. Percentages should be reported as "of the baseline-corrected signal", together with the baseline method.
5. **For SpecDecon:** warn about a baseline held level beyond its last anchor, but only as an informational, dismissible hint that never blocks anything. Also support the alternatives the literature uses:
   - restricting the fit range (start at 210–230 nm);
   - an "edge band" whose centre may lie beyond the data range (opt-in, flagged);
   - a smooth background fitted together with the peaks (power law, exponential or Urbach).

---

## Q1. Is anchoring a user-defined baseline at both ends standard in peak fitting? Why?

### What OriginLab actually offers
- **Peak Analyzer baseline modes** [1] [V]: Constant, User Defined, XPS (Shirley/Tougaard), None (Y = 0), Min&Max, End Points Weighted, Straight Line, and Asymmetric Least Squares (Pro). The *Create Baseline* goal offers only User Defined, XPS and End Points Weighted [3] [V].
- **User Defined anchors** can be found automatically or added and moved by hand [1, 2] [V].
  - Automatic methods: 2nd derivative (zeroes), 1st + 2nd derivative, 2nd derivative (peaks), a script, or an existing dataset.
  - The anchors are joined by "Interpolation" (Line, Spline or BSpline) or by "Fit with Function" (Pro) [2] [V].
- **Origin's tutorial script puts anchors at both ends** [5] [V]. It "treat[s] the minimum between every two adjacent peaks as one baseline anchor point, then add[s] the first and last data points as two baseline anchor points". The script comments read "Set 1st data point as 1st anchor point" and "Set last data point as last anchor point".
- **End Points Weighted builds its baseline from the end points** [1, 6] [V]. It is "a smoothed curve as baseline using data points from two ends of the input data". The docs warn: "This method depends heavily on the selection of end points. You should select the end points fraction very carefully."
- **Origin also shows a non-subtractive route** [8] [V]. In the "Peak Fitting with Baseline" tutorial, anchors are fitted with a function (ExpDec2) and "Fit Baseline with Peaks" is ticked. The baseline is then fitted at the same time as the peaks, not fixed and subtracted first.
- **[U]** I found no OriginLab statement on what a User Defined interpolated baseline does beyond the outermost anchor (extrapolate, hold, or stop). The only out-of-range rule in the docs is for XPS Shirley ("set to 0 outside the specified range") [6]. So I cannot say that Origin's behaviour matches SpecDecon's "hold the level".

### Why people anchor both ends
This is my reasoning, not a quoted rule:
- **Interpolation needs anchors on both sides.** Interpolation is only defined between anchors. Anchoring the first and last points avoids any extrapolation choice, which is presumably why Origin's example script does it.
- **It makes the fit tidy.** After subtraction the curve is zero at both ends, and Gaussians decay to zero, so a finite sum of Gaussians can close the spectrum at both edges.

**The condition behind it:** an anchor should sit where the measured signal is (believed to be) pure background.
- Origin's automatic anchor finders pick points away from peaks: points where the 2nd derivative is near zero and that lie close to a smooth fitted line [6] [V].
- Fluorescence-software documentation on scatter correction says the same thing. It fits the scatter baseline in the non-absorbing region and warns that "the fitted scatter baseline [must be] below the absorption spectrum throughout the entire spectrum" [17] [V via search excerpt; vendor/software documentation, not peer-reviewed].
- For carbon dots, the long-wavelength end (≥ 600–800 nm) roughly meets this condition. The 200 nm end does not (see Q3).

**[U]** I did not find an IUPAC or textbook definition that prescribes anchoring at both ends. I found no such rule, and it is not presented here as one.

---

## Q2. What do carbon-dot (CD) UV-Vis deconvolution papers actually do?

**General observation.** Most CD papers do not deconvolve the absorption spectrum at all. They assign bands by eye (π→π\* near 230–250 nm, n→π\* near 330–350 nm, surface or molecular states at ≥ 400 nm) or use Tauc plots. Gaussian decomposition appears mainly for PL or transient absorption [12, 13, 7].

The papers that do decompose absorption work on an energy axis (eV). They handle the deep UV in one of these ways:
- a baseline anchored at the 200 nm end (option a);
- extra high-energy Gaussians (option d);
- leaving the deep UV out of the analysis (options e and Tauc).

I found **no CD paper** that subtracts a λ⁻ⁿ (Rayleigh/Mie) scattering background before Gaussian fitting (option b) [U]. The nearest analogues come from other fields: a dual power-law separation for brown-carbon aerosol extracts [18] [P], and a carbon-nanotube study arguing that empirical polynomial baselines have "little physical meaning" [19] [P]. Exponential/Urbach tails (option c) appear as a separate analysis (Urbach energy) rather than as a fitted background under Gaussians [14] [V].

### Table: carbon-dot papers surveyed

| # | Paper | Sample | Axis / range | Baseline or background | Gaussians | Deep UV (< 230 nm) | Status |
|---|---|---|---|---|---|---|---|
| 1 | Zhylkybayeva et al., *Sci. Rep.* 2024, 14, 27812 [4] | CDs from citric acid/urea/3-(trifluoromethyl)aniline, ±Gd³⁺, size-filtered, colloidal (aqueous) | eV, about 1.5–6.2 eV (about 200–825 nm) | "Exponential baselines" drawn in Origin Peak Analyzer. Hand-placed anchors run from the first point (about 1.55 eV) to the last point (about 6.18 eV); the baseline rises steeply (about 1 at 5.85 eV, about 2.4 at 6.18 eV) to meet the raw data at 200 nm. Subtracted, then fitted in PeakFit v4.12 with "Gauss Amp" peaks plus a linear background | 5–7 | (a) Baseline goes through the 200 nm end, so the corrected spectrum falls to 0 at about 6.1–6.2 eV. Often (d-like) an extra Gaussian at about 5.65–6.0 eV inside the window. In the largest fraction, the fit does not follow the forced drop at the edge | [V] SI text and Figs S2–S8 |
| 2 | Mancini et al., *J. Mater. Chem. B* 2025, 13, 13048 [15] (shares co-authors with #1: Lysenko, Paliienko) | Gd-doped CDs from peanut shells | eV ("2–5.5 eV range" in abstract) | "Spectral deconvolution … after subtraction of an exponential-like baseline, in the full … range using ORIGIN 2018" | not seen | probably as in #1 | [P] Abstract verified via Europe PMC. The baseline sentence is a search excerpt and may refer to FTIR ("wavenumber") |
| 3 | Mura et al., *J. Phys. Chem. C* 2021, 125, 4836 [16] | Citrazinic acid (a molecular model for CDs) in water | eV, "spectral deconvolution in the energy space with Gaussian bands" | not reported in the excerpts | 1–2 bands at 3.0–4.0 eV (e.g. 3.63 eV, FWHM 0.60 eV), **plus two high-energy bands near 4.5 and 5.5 eV "to account for the far UV contributions"** | (d) The far UV is modelled with explicit Gaussians, not baseline | [P] Full text blocked; consistent excerpts from several searches |
| 4 | Stagi, Mura et al., *ACS Omega* 2020, 5, 10958 [20] | Citrazinic acid from pH 1 (acid) to strongly basic | nm and eV | not stated | High-energy band deconvolved (SI Fig S1). Excitation spectrum split into 3.40 and 3.78 eV, plus 4.96 eV | Describes the strong absorption at about 200 nm (π→π\*) as a real band; at low pH the 235 nm band shifts to 214–218 nm and overlaps it | [V] PMC full text (SI not read) |
| 5 | Dua et al., *RSC Adv.* 2026, 16, 62724 [7] | N-doped CQDs in water; **PerkinElmer Lambda 35, 200–700 nm** (same instrument as hers) | nm and eV (Tauc) | No Gaussian deconvolution. Raw spectra, Tauc fits | 0 | Absorption below 230 nm assigned to π→π\* of the sp² framework; core gap 5.43–5.52 eV. They flag that "absorbance at 200 nm exceeds the linear range of the spectrophotometer" | [V] PMC full text |
| 6 | Mamand et al., *Sci. Rep.* 2026, 16, 30773 [14] | Biomass CQDs and chitosan composite films | eV | Absorption edge and **Urbach energy** (α ∝ exp(hν/E_U)) analysed; no Gaussian absorption fit | 0 | (c) The tail is described as exponential (Urbach) | [V] PDF |
| 7 | Li et al. (soybean CDs), *Beilstein J. Nanotechnol.* 2020, 11, 606 [21] | Soybean CDs | nm | none | 0 | A **real peak at 208 nm** (π–π\* of C=C) inside the 200–230 nm window | [V] PDF (first-author name not checked; cite by DOI) |
| 8 | Nanomaterials 2023, 13, 1344 [12]; Sci. Rep. 2020, 10, 4770 [13] | Citric-acid(/urea) CDs | eV for PL and TA only | PL "deconvoluted with Gaussian bands without constraints, except for the background value" | (PL only) | π–π\* near 234–235 nm, n–π\* near 345–350 nm; absorption not deconvolved | [V] PDFs |

**Not verified [U].** These carbon-dot or analogue papers turned up but were not readable, so they are not in the table:
- Khan et al., *Nano Lett.* 2015;
- Dhenadhayalan et al., *J. Phys. Chem. C* 2016;
- Siddique et al., *Sci. Rep.* 2018 (PDF read: no absorption deconvolution found);
- Carbonaro et al. (citric acid/urea CDs in silica).

**What the table shows:**
- Only #1 (and probably #2) uses the "baseline anchored at 200 nm" approach.
- #3 handles the far UV with extra Gaussians instead.
- Many papers simply do not decompose the deep UV.
- No paper I could verify says why its anchor sits at 200 nm.

---

## Q3. What is behind the rise below about 230 nm, and what does subtracting it imply?

### Contributions, roughly in order of size for CDs in water
1. **Real CD absorption (π→π\* of C=C / aromatic sp² domains).**
   - Dua et al. (Lambda 35, aqueous CQDs) report "strong absorption below ∼230 nm, attributed to π → π\* transitions of the sp²-conjugated carbon framework", with a Tauc core-state gap of 5.4–5.5 eV (about 225–230 nm) [7] [V].
   - Zhylkybayeva et al. assign bands "exceeding 4.5 eV" to π→π\* of sp² aromatic carbon (citing Sudolská et al., *J. Phys. Chem. C* 2015) [4] [V].
   - Soybean CDs show an actual peak at 208 nm [21] [V].
   - So in CD spectra the < 230 nm region is the *low-energy flank of a strong band centred at or beyond 6 eV*. It is not background.
2. **Chloride (samples in HCl or saline) and water.**
   - The lowest aqueous Cl⁻ band is a charge-transfer-to-solvent (CTTS) band peaking near 7.1 eV (about 175 nm). 200 nm lies on its long-wavelength tail [10] [P].
   - Ranjan et al. "do not detect Cl⁻ absorption" above about 215 nm. Their Cl⁻ data agree with Birkmann et al. (2018) from 200–215 nm and are "much lower than reported by Perkampus (1992)" [11] [P]. The numbers are in a figure only; I could not extract them.
   - Water's own absorption rises below about 200 nm [10] [P].
   - The pharmacopoeial stray-light test relies on exactly this: a KCl solution (12 g/L, 1 cm) is used as a filter that must read > 2 A at about 198–200 nm [9] [V that the Lambda 35 spec uses a KCl test at 200 nm]. The 12 g/L and > 2 A values are [P], from vendor pages in search results.
   - In a double-beam measurement with the same chloride solution in the reference, chloride cancels *in principle*. But the total attenuation in both beams pushes the instrument towards its photometric limit near 200 nm.
3. **Instrument limits near 200 nm.**
   - The Lambda 35 specification is stray light "< 1 %T" at 200 nm (KCl), against < 0.01 %T at 220 nm (NaI) and 340 nm [9] [V]. That is 100× worse at 200 nm.
   - So the instrument cannot report much above about 2 A at 200 nm. Above that, measured absorbance flattens or bends down.
   - Dua et al. hit this with the same instrument [7] [V].
   - An apparent "turn-over" or hump in the last few nm before 200 nm can be partly instrumental. This last step is my inference.
4. **Scattering.** Rayleigh/Mie scattering grows towards short wavelengths and adds a smooth rising background [17, 18, 22] [P]. For small, well-dissolved CDs at low concentration it is probably small compared with the π→π\* absorption, but no paper I read quantifies it for CDs [U]. It matters more for aggregated samples (the tail into the visible) than at 200 nm specifically.

### What subtracting it as "baseline" implies
- **Real absorbance is removed with the baseline.** When the anchor is the measured value at 200 nm (as in [4], Fig. S3: the baseline reaches about 2.4 at 6.18 eV while the CD bands are about 0.3–1.3), that absorbance is no longer in any band. The steeper the baseline near 200 nm, the more of the 250/275 nm bands' high-energy wings it also takes.
- **The area of each UV band depends on the anchor.** Moving the last anchor, or changing spline to line, changes the UV band areas. A Gaussian near 5.8–6.0 eV ([4], 2 of 4 fractions in Fig. S7, 3 of 4 in Fig. S8) partly describes the *shape left over by the forced zero at 200 nm*. It should not be read as a resolved electronic transition without independent support. This is my interpretation of their figures.
- **Percentages are percent of the corrected signal, not of total absorbance.** Band areas as % of total fitted area are percentages of the baseline-corrected signal. They change when the baseline changes, because the denominator changes.
  - Visible and near-UV bands (410, 335 nm) are least affected in absolute area.
  - Their percentages still shift with the UV baseline choice.
- **Practical safeguard.** Report the baseline method and the fit range, and check that conclusions survive a second, reasonable baseline choice (see Q4).

---

## Q4. Recommendations for users and for the app

### For carbon-dot spectra measured 200–800 nm and fitted in eV
- **Matching figures that anchor both ends:** use the anchor-both-ends method (as in [4]). It has a published precedent, so it is defensible. When you do, you should:
  - say in the methods that the baseline was drawn through the end points, including 200 nm, and that the deep-UV π→π\* absorption is therefore not part of the band analysis;
  - treat any band fitted near 5.7–6.0 eV as an "edge component", not a resolved transition;
  - compare band ratios (for example 410/335) across samples, rather than reading absolute UV percentages.
- **Samples containing chloride:** the 200–215 nm points carry chloride plus stray-light uncertainty. That is a reason to anchor or cut there and not interpret that region. It is not a reason to trust a band there.
- **A good robustness check:** fit the same spectrum two ways and compare the bands you report.
  - (i) Both-ends style: anchors at both ends, including 200 nm.
  - (ii) Fit range starting at about 215–220 nm (5.6–5.8 eV), with a low-energy anchor only, plus one broad edge Gaussian allowed to centre at or beyond the window edge.
  - If the 410/335/275 conclusions agree, they are robust.

### For SpecDecon
1. **Held-baseline warning: keep it, but as an informational hint.**
   - Make it non-blocking, dismissible ("don't show again for this project"), and switchable off in settings.
   - Practice varies: both-ends anchoring is one convention [4, 5], and range restriction, extra edge Gaussians [16] and simultaneous background fits [8] are others. So the hint should *describe what the app does*, not prescribe. For example: "Beyond the last anchor (x nm) the baseline is held at its last value. If that end should be background, add an anchor there. If the signal there is real absorption, you can restrict the fit range or add an edge band instead."
   - Show the held or extended part of the baseline visibly (for example dashed), so the user sees what happens without reading a message.
2. **Fit-range restriction.** Make it easy to start the fit at 210–230 nm independently of the plotted range. This is the simplest alternative and needs no new physics.
3. **Edge band (currently impossible: the centre is clamped to the data range).**
   - Allow, opt-in per peak, a centre up to some margin beyond the data range (for example up to about 1 eV past 6.2 eV, or user-set). This represents the flank of the deep-UV band, as in [16]'s high-energy bands.
   - Label it "edge band", keep the width bounded, and exclude it from percentage tables by default (or show percentages with and without it). Its area is extrapolated and not physically meaningful.
4. **Smooth background fitted together with the peaks.**
   - Options: A·λ⁻ⁿ (scattering, n ≈ 4 for Rayleigh, lower for larger particles) and A·exp(E/E₀) (Urbach-like or "exponential baseline" in eV).
   - Ideally fit them together with the Gaussians, as in Origin's "Fit Baseline with Peaks" [8], with the option to fix them from a user-chosen non-absorbing region (the scatter-correction workflow in [17]).
   - Caution in the UI: a free background and a free edge band can trade off against each other (identifiability). Suggest using one or the other.
5. **Beyond-anchor behaviour.** Holding the level is a reasonable default. Origin's behaviour is undocumented [U]. Consider offering "hold / linear extrapolation / zero" only if users ask; the hint plus the visual cue is probably enough.
6. **Record the choices in exports.** Exports should record the baseline mode, the anchor positions, the fit range, any edge band and any background model. That lets the methods section state them, and keeps percentages traceable.

---

## Sources

1. OriginLab. *Peak Analyzer, Baseline Mode Page* (Origin Help 19.1.10.2). https://docs.originlab.com/origin-help/peakanalyzer-baselinemode/ [V]
2. OriginLab. *Peak Analyzer, Create Baseline Page* (19.1.10.6). https://docs.originlab.com/origin-help/peakanalyzer-createbaseline/ [V]
3. OriginLab. *Creating Baselines with the Peak Analyzer* (19.1.3). https://docs.originlab.com/origin-help/createbaseline-pa/ [V]
4. Zhylkybayeva N., Paliienko K., Topchylo A., Zaderko A., Géloën A., Borisova T., Grishchenko L., Mariychuk R., Skryshevsky V., Mussabek G., Lysenko V. "Size dependent properties of Gd³⁺-free versus Gd³⁺-doped carbon dots for bioimaging application." *Sci. Rep.* **14**, 27812 (2024). DOI 10.1038/s41598-024-76500-z. Open access. The Supplementary Materials ("Algorithm for Processing CDs Absorption Spectra", Figs S2–S8) are the key part: https://static-content.springer.com/esm/art%3A10.1038%2Fs41598-024-76500-z/MediaObjects/41598_2024_76500_MOESM1_ESM.docx [V]
5. OriginLab. *Use Script to Search for Baseline Anchor Points in Peak Analyzer* (Tutorial 4.4.2). https://docs.originlab.com/tutorials/use-script-anchors/ [V]
6. OriginLab. *Algorithms (Peak Analyzer)* (19.1.9). https://docs.originlab.com/origin-help/pa-algorithm/ [V]
7. Dua S., Kumar P., Kapoor S., Khanna M. K., Bhatt G. "Tuning carbon quantum dot optics through nitrogen surface chemistry." *RSC Adv.* **16**, 62724 (2026). DOI 10.1039/d6ra07516a. PMC13662548 [V]
8. OriginLab. *Peak Fitting with Baseline* (Tutorial 4.4.7.1). https://docs.originlab.com/tutorials/peakfitting-baseline/ [V]
9. PerkinElmer. *Technical Specifications for the LAMBDA 25/35/45 UV/Vis Spectrophotometers*, doc. 006658_02 (2004): stray light < 1 %T at 200 nm (KCl), < 0.01 %T at 220 nm (NaI) and 340/370 nm (NaNO₂); range 190–1100 nm. https://cdn.shopify.com/s/files/1/2597/0370/files/PE_Lambda_25_Tech_Spec_sheet.pdf [V]. The KCl test details (12 g/L, 1 cm, > 2 A) are from vendor pages seen only in search results: Mettler-Toledo white paper *Stray light and performance verification*, https://www.mt.com/us/en/home/library/white-papers/lab-analytical-instruments/stray-light-and-performance-verification.html; Agilent 5994-1188EN [P]
10. *Phys. Chem. Chem. Phys.* 2021, issue 15 (CTTS spectrum of aqueous Cl⁻, band peaking at about 7.1 eV, fits over about 170–210 nm at 0.025 and 0.25 M KCl). DOI 10.1039/D1CP00930C [P]. The authors and title are not verified; the DOI and content come from search excerpts. Also: Fox, Barker, Hayon, *J. Chem. Soc. Faraday Trans. 1* 1978, DOI 10.1039/F19787401776 (far-UV chloride spectra) [P]
11. Ranjan S., Kufner C. L., Lozano G. G., Todd Z. R., Haseki A., Sasselov D. D. "UV transmission in natural waters on prebiotic Earth." *Astrobiology* (2022). DOI 10.1089/ast.2020.2422; arXiv:2110.00432 [P]. Cl⁻ not detected above about 215 nm; agrees with Birkmann et al., *Water Pract. Technol.* 13, 879 (2018), DOI 10.2166/wpt.2018.097.
12. "Exploring the Impact of Nitrogen Doping on the Optical Properties of Carbon Dots Synthesized from Citric Acid." *Nanomaterials* **13**, 1344 (2023). DOI 10.3390/nano13081344 [V]
13. "Integrating sol-gel and carbon dots chemistry for the fabrication of fluorescent hybrid organic-inorganic films." *Sci. Rep.* **10**, 4770 (2020). DOI 10.1038/s41598-020-61517-x [V]
14. Mamand D. M. et al. "Hydrothermal synthesis of morus alba waste biomass-derived carbon dots with enhanced quantum yield for optoelectronic chitosan nanocomposites." *Sci. Rep.* **16**, 30773 (2026). DOI 10.1038/s41598-026-60658-9 [V]. Urbach analysis only.
15. Mancini F., Menichetti A., Adamiano A., Montalti M., Paliienko K., Géloën A., Lysenko V., Iafisco M. "Gadolinium-doped carbon dots derived from peanut shell waste for bioimaging applications." *J. Mater. Chem. B* **13**, 13048–13061 (2025). DOI 10.1039/D5TB01420D [P] (abstract [V])
16. Mura S. et al. "Insight into the Molecular Model in Carbon Dots through Experimental and Theoretical Analysis of Citrazinic Acid in Aqueous Solution." *J. Phys. Chem. C* **125**, 4836 (2021). DOI 10.1021/acs.jpcc.0c10916 [P]
17. Preus S. *a|e – UV-Vis-IR Spectral Software: Scatter in UV-Vis absorption spectra* (software documentation). https://www.fluortools.com/software/ae-uv-vis-ir-spectral-software/ae-documentation-pages/aes-spectral-tools/scatter-in-uv-vis-absorption-spectra [P]. Not peer-reviewed; used only as a workflow illustration.
18. "Spectroscopic comparison of water- and methanol-soluble brown carbon particulate matter." *Aerosol Sci. Technol.* (2017). DOI 10.1080/02786826.2017.1334109 [P]. Dual power-law separation of absorption and particle extinction; also notes that a flat baseline assumes wavelength-independent extinction.
19. "Origin of the Background Absorption in Carbon Nanotubes: Phonon-Assisted Excitonic Continuum." arXiv:2107.08659 (OSTI 1976907) [P]
20. Stagi L., Mura S., Malfatti L., Carbonaro C. M., Ricci P. C., Porcu S., Secci F., Innocenzi P. "Anomalous Optical Properties of Citrazinic Acid under Extreme pH Conditions." *ACS Omega* **5**, 10958 (2020). DOI 10.1021/acsomega.0c00775. PMC7241015 [V]
21. "Soybean-derived blue photoluminescent carbon dots." *Beilstein J. Nanotechnol.* **11**, 606–619 (2020). DOI 10.3762/bjnano.11.48 [V]
22. "Free Radical-Resistant Carbon Dots for Bulky Luminescent Solar Concentrators with High Optical Efficiency." *ACS Appl. Energy Mater.* **5**, 7850 (2022) (a measured Rayleigh-scattering curve subtracted from CD extinction) [P]. Abstract-level only.

### Gaps and limits
- Several key full texts were blocked by publisher bot protection: [15], [16], the RSC and ACS versions, and the iris.unica/unipa repositories. Their entries rely on search excerpts and are marked [P].
- I could not get numerical Cl⁻ molar absorptivities for 200–215 nm, so I cannot estimate the absorbance of a given chloride concentration.
- Origin's behaviour beyond the outermost user anchor is undocumented in the pages I read.
- No IUPAC or textbook rule on baseline anchoring was found or verified.

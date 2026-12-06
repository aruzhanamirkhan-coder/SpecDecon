# SpecDecon: design decisions

The decisions SpecDecon was built on, agreed with the author (Amirkhanova Aruzhan Bauyrzhankyzy) in a design interview on 2026-11-30 and refined while it was built. Read this before proposing a change that touches one of them.

## Context
- SpecDecon replaces a peak-fitting workflow in OriginLab Origin's Peak Analyzer: x converted to energy (eV), Subtract Baseline → User Defined, anchor points dragged with the mouse and connected by spline interpolation, then Gaussian peaks fitted to what is left. Origin is paid and does not run on macOS.
- First use: UV-Vis absorption spectra of carbon dots, measured on a PerkinElmer Lambda 35 (UV WinLab ASCII export, 800→200 nm, 1 nm step, lamp change at 326 nm), at several concentrations; the highest ones reach the instrument's ceiling.
- Users: chemists who are not programmers, mostly on Windows, some on macOS.

## Decisions
1. **General tool**, not specific to carbon dots. No automatic defaults for range or trimming; the user picks the range.
2. **Stack**: Python + lmfit desktop app. Ready-to-run builds for Windows (.exe) and macOS (.app) made by GitHub Actions; no Python install for end users.
3. **Inputs**: PerkinElmer UV WinLab ASCII; any two-column text (decimal comma or point; tab, semicolon or comma separators); Excel .xlsx.
4. **Saturation**: highlight points above a user-set threshold; never trim automatically.
5. **Lamp-change step** (e.g. 326 nm): detect it and offer a correction button; never change data automatically.
6. **Axes**: energy in eV is primary (E = 1239.84 / λ[nm]), switchable to nm, wavenumber or a custom X formula. Y = A by default, plus a field for a custom Y formula.
7. **Baseline, Origin-style**: click to add anchor points, drag to move, right-click to delete. Interpolation: line, spline or B-spline. "Snap to spectrum" toggle. A Subtract button keeps both the "subtracted" and "baseline" columns; the baseline can be edited and subtracted again. Optional: a smooth background (power law or exponential) fitted at the anchors, not the default.
8. **Peaks**: Gaussian preselected; per-peak choice of Lorentzian or Voigt. Peak-position suggestions from the second derivative; the user accepts or edits them. Double-click adds a peak; dragging the apex moves center and height, side handles change width. A "Fit" button runs lmfit from the current guesses. Parameters can be locked.
9. **Series**: save a template (peaks, range, baseline anchor positions), apply it to other spectra, batch fit, touch up each spectrum by hand, and collect a summary table.
10. **Formulas**: the general formula, each peak's formula with fitted numbers, and the formula of the sum, copyable as plain text and as Word equations (UnicodeMath/LaTeX).
11. **Tables**: per peak: center (eV and nm), height, FWHM, area, % area, with uncertainties; R² and adjusted R² for the whole fit. Export to one Excel workbook (with an editable chart and a figure) plus high-resolution PNG figures.
12. **UI language**: Russian with a switch to English. Axis and table labels in English.
13. **Project file** (spectrum, baseline points, peaks, settings) that reopens on another machine. Undo/redo (Ctrl+Z / Cmd+Z).
14. **Onboarding**: a guided tour on first launch (replayable from Help); a collapsible step-by-step side panel (open, range and units, baseline, subtract, peaks, fit, check, export); a RU/EN user guide with screenshots, opened from Help.
15. **Authorship**: the program is named SpecDecon. Author: Amirkhanova Aruzhan Bauyrzhankyzy / Амирханова Аружан Бауыржанқызы. Credit only in the main places (About dialog, README, CITATION.cff, LICENSE); not in the window title, a splash screen or exported files.
16. **Distribution**: open source under the MIT License (public since version 0.2.0). Releases on GitHub with the Windows and macOS builds attached.
17. **Test data**: the repository holds no real measurements. Test spectra are synthetic, written by `scripts/make_synthetic_spectra.py` in the PerkinElmer format.

## Later decisions
- Templates store the baseline anchors' x positions, interpolation and snap. Applying one snaps the anchors onto each spectrum's own curve, so each spectrum gets its own baseline built the same way. "Peaks only" stays possible.
- Beyond the outermost anchor the baseline is held level, and that part is drawn dashed with a dismissible hint, because anchoring both ends of the range is a common convention, not a rule (see [`research/baseline-practice.md`](research/baseline-practice.md)). The guide describes the alternatives: anchors down to 200 nm, as in published work; a fitted background; or an edge band whose centre may lie beyond the data range.
- A common practice for carbon-dot spectra, written into the guide: fit the whole measured range with at least four peaks; suggestions only propose.

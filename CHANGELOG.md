# Changelog

## Unreleased

- SpecDecon has a DOI on Zenodo, [10.5281/zenodo.25112260](https://doi.org/10.5281/zenodo.25112260). The reference in Help → About and the link in exported workbooks give it.

## 0.2.1

- Help → About says how to cite SpecDecon, with a button that copies the reference, and gives the author's ORCID.
- An exported workbook's Info sheet links to “How to cite”, and so does the last note of a batch summary. As before, no exported file names a person.
- `CITATION.cff` gives the author's ORCID and affiliation, so that an archive such as Zenodo can credit the author.

## 0.2.0 (first public release)

The source code is public from this version on, under the MIT License. The test spectra in the repository are synthetic.

New since 0.1.0:
- Undo and redo.
- Open two-column text files and Excel workbooks, besides PerkinElmer UV WinLab exports.
- Wavenumber axis (cm⁻¹) and a custom X formula.
- Save and apply templates (peaks, range, baseline anchor positions); batch-fit a series and collect a summary table.
- Detect the lamp-change step and correct it on request.
- Peak suggestions from the second derivative.
- An optional fitted background (power law or exponential) instead of an interpolated baseline.
- Where the baseline is held level beyond its last anchor, it is drawn dashed, with a dismissible hint.
- Edge band: an optional peak centred beyond the data range.
- Results and export for peaks placed by hand, without Fit.
- An editable Excel chart and the PNG figure in the exported workbook.
- Open `.specdecon` project files by double-click on macOS and Windows.
- A guided tour on first launch and an in-app user guide (Russian and English).

## 0.1.0

First version, shared privately: open a PerkinElmer spectrum and see it in eV or nm; working range and saturation; custom Y formula; Origin-style baseline with draggable anchors; mouse-placed Gaussian, Lorentzian and Voigt peaks and Fit; peak table with locks and uncertainties; results with formulas; Excel and PNG export; project files; step-by-step panel; Russian and English; Windows and macOS builds.

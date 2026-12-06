# Comparing with Origin, step by step

How to decompose the same spectrum in OriginPro (Peak Analyzer) and compare it with SpecDecon.
The button names come from OriginLab's documentation; in OriginPro 8 and in newer versions they
may differ a little. Origin runs on Windows only.

(This is a translation of [`origin-comparison.md`](origin-comparison.md), which is in Russian.)

To make the comparison fair, do **everything in Origin as in SpecDecon**: the same baseline
points, the same working range, the same number of peaks of the same shape.

## Which Origin you need

- Fitting peaks needs **OriginPro**: the **Fit Peaks** step is only in it. The version is shown
  under Help → About.
- Peak Analyzer appeared in version 8, so OriginPro 8 will do. The Gaussian fit is calculated by
  the same method as in newer versions.
- If the **Goal** list in Peak Analyzer has no **Fit Peaks (Pro)**, this is a plain Origin, not
  Pro. Then you need a trial of OriginPro (originlab.com/try).

## Preparation: the data from SpecDecon

Do not open the instrument's file in Origin: it has decimal commas. Take the numbers from
SpecDecon:

1. In SpecDecon open the spectrum and export to Excel (a fit is not needed for this).
2. In Excel, on the **Data** sheet, copy two columns: **Energy (eV)** and **Absorbance (A)**.
3. In Origin paste them into an empty table (Book1): the first column is X, the second is Y.

## Part 1. The baseline

4. Select the Y column → menu **Analysis → Peaks and Baseline → Peak Analyzer**.
5. **Goal:** **Subtract Baseline** → **Next**.
6. **Baseline Mode:** **User Defined**.
   - Clear the **Enable Auto Find** box.
   - Tick **Snap to Spectrum**.
   - Press **Add** and click the same points as in SpecDecon (for example 1.6, 1.9, 2.15, 2.35 eV).
   - **Next**.
7. **Create Baseline:** Connect by → **Interpolation**, type **Spline** → **Next**.
8. **Subtract** (or **Finish**). A column "spectrum minus baseline" appears in the table.

## Part 2. Fitting the peaks

9. In the new column select **only the rows of the working range** (for example 2.3–5.4 eV).
10. Open **Peak Analyzer** again. **Goal:** **Fit Peaks (Pro)** → **Next**.
11. **Baseline Mode:** the baseline is already subtracted, so **None** (or **Constant** with the
    value 0) → **Next** to the **Find Peaks** page.
12. **Find Peaks:** turn off the automatic search, press **Add** and click the tops of the same
    peaks as in SpecDecon → **Next**.
13. **Fit Peaks:**
    - **Fit Control**: every peak **Gaussian** (or the same shape as in SpecDecon).
    - The **y0** parameter (offset): value **0** and the **Fixed** box ticked.
    - **Fit Until Converge** → **OK**.
14. **Finish**. Origin creates a sheet with the report.

## What to compare with what

| Origin report | SpecDecon (Results) |
|---|---|
| Center | Center (eV) |
| FWHM | FWHM (eV) |
| Area Fit | Area |
| Area FitTP (percent) | Area (%) |
| Adj. R-Square | Adjusted R² |

- Origin's Gaussian formula has a parameter **w**, and it is **not** the FWHM (FWHM = w·√(ln 4)).
  Compare the **FWHM** column of the report.
- The area in SpecDecon is the integral of the peak over the whole axis (from −∞ to +∞). If a peak
  is strongly cut off by the edge of the range, Origin may calculate the area only inside the
  range, and it may differ.
- This recipe does not cover SpecDecon's edge bands and fitted backgrounds. To compare, use a
  fit without them.
- Differences in the 3rd or 4th digit are normal. A large difference usually means that the
  baseline, the range or the starting peaks are not the same.

## Sources

- [Create and Subtract Baseline with Peak Analyzer](https://docs.originlab.com/tutorials/create-subtract-baseline/)
- [Peak Fitting with Baseline](https://docs.originlab.com/tutorials/peakfitting-baseline/)
- [Peak Analyzer: Quick Start](https://docs.originlab.com/origin-help/peakanalyzer-qs/)
- [Fit Peaks page (Pro only)](https://docs.originlab.com/origin-help/fitpeak-pa/)
- [Is there a Mac version of Origin?](https://www.originlab.com/doc/Quick-Help/mac-origin)

"""The PNG figure: data, each peak, their sum and the residual, with English labels."""

import matplotlib
import numpy as np
import pytest
from matplotlib.text import Text
from PIL import Image

from specdecon.core import (
    EV_NM,
    AnalysisSession,
    AxisUnit,
    ExportError,
    ExportErrorReason,
    PeakParameter,
    PeakShape,
)
from specdecon.core.figure_export import build_figure

SPECTRUM = "Synthetic A 0.1 gl"


@pytest.fixture
def fitted(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(1.9, 5.6)
    for nm in (800.0, 600.0):
        session.add_anchor(1239.84193 / nm, 0.0)
    session.subtract_baseline()
    keys = [session.add_peak(*apex) for apex in ((3.0, 1.2), (3.75, 0.8), (5.0, 2.4))]
    session.set_peak_shape(keys[1], PeakShape.VOIGT)
    session.fit()
    return session


def drawn(figure):
    """After a draw, so that limits, ticks and layout are final."""
    figure.canvas.draw()
    return figure


def lines_by_label(axes):
    return {line.get_label(): line for line in axes.get_lines()}


def texts_of(figure):
    """Every text in the figure, tick labels included."""
    return [t.get_text() for t in figure.findobj(Text) if t.get_text() and t.get_visible()]


def test_the_png_has_at_least_300_dpi(fitted, tmp_path):
    path = tmp_path / "figure.png"

    fitted.export_png(path)

    with Image.open(path) as image:
        assert image.format == "PNG"
        # PNG stores whole pixels per metre: 300 dpi must not read back as 299.9994.
        assert min(image.info["dpi"]) >= 300
        width, height = image.size
    # Wide enough to fill a thesis page (6 inches or more) at that resolution.
    assert width >= 1800 and height >= 1200


def test_there_is_a_main_panel_and_a_residual_panel_below_it(fitted):
    main, residual = drawn(build_figure(fitted)).axes[:2]

    assert main.get_position().y0 >= residual.get_position().y1
    assert main.get_shared_x_axes().joined(main, residual)
    assert main.get_ylabel() == "Absorbance (A)"
    assert residual.get_ylabel() == "Residual"
    assert residual.get_xlabel() == "Energy (eV)"


def test_the_main_panel_shows_the_data_each_peak_and_the_sum(fitted):
    figure = drawn(build_figure(fitted))
    lines = lines_by_label(figure.axes[0])

    legend = [text.get_text() for text in figure.legends[0].get_texts()]
    assert legend == ["Spectrum − baseline", "Peak 1", "Peak 2", "Peak 3", "Sum"]
    used = fitted.fit_mask()
    data = lines["Spectrum − baseline"]
    np.testing.assert_allclose(data.get_xdata(), fitted.x_values()[used])
    np.testing.assert_allclose(data.get_ydata(), fitted.subtraction.subtracted[used])
    peaks = fitted.peaks()
    for number, peak in enumerate(peaks, start=1):
        x, y = lines[f"Peak {number}"].get_data()
        np.testing.assert_allclose(y, peak.values(x))
        # Smooth enough to show its top.
        assert y.max() == pytest.approx(peak.height, rel=1e-3)
    x, y = lines["Sum"].get_data()
    np.testing.assert_allclose(y, sum(peak.values(x) for peak in peaks))


def test_each_peak_is_numbered_at_its_top(fitted):
    main = drawn(build_figure(fitted)).axes[0]

    numbered = {text.get_text(): text.xy for text in main.texts}

    for number, peak in enumerate(fitted.peaks(), start=1):
        assert numbered[str(number)] == pytest.approx(peak.apex)


def test_the_residual_panel_shows_the_residual_and_r_squared(fitted):
    figure = drawn(build_figure(fitted))

    x, y = lines_by_label(figure.axes[1])["Residual"].get_data()

    np.testing.assert_allclose(x, fitted.x_values())
    np.testing.assert_allclose(y, fitted.residual_values())  # NaN gaps included
    low, high = figure.axes[1].get_ylim()
    assert low < np.nanmin(y) and high > np.nanmax(y)
    assert f"R² = {fitted.fit_result.r_squared:.5f}" in texts_of(figure)


def test_the_x_axis_covers_the_working_range(fitted):
    main = drawn(build_figure(fitted)).axes[0]

    assert main.get_xlim() == pytest.approx((1.9, 5.6))


def secondary_axis_of(figure):
    main = figure.axes[0]
    return next(child for child in main.child_axes)


@pytest.mark.parametrize(
    "axis, label, other_label",
    [
        (AxisUnit.EV, "Energy (eV)", "Wavelength (nm)"),
        (AxisUnit.NM, "Wavelength (nm)", "Energy (eV)"),
    ],
)
def test_the_fit_axis_is_below_and_the_other_unit_above(perkinelmer_file, axis, label, other_label):
    session = AnalysisSession()
    session.set_axis(axis)
    session.load(perkinelmer_file(SPECTRUM))
    center = 3.0 if axis is AxisUnit.EV else 330.0
    session.add_peak(center, 1.2)
    session.set_range(*((1.9, 5.6) if axis is AxisUnit.EV else (220.0, 650.0)))
    session.fit()

    figure = drawn(build_figure(session))

    assert figure.axes[1].get_xlabel() == label
    top = secondary_axis_of(figure)
    assert top.get_xlabel() == other_label
    ticks = [(t.get_position()[0], t.get_text()) for t in top.get_xticklabels() if t.get_text()]
    assert len(ticks) >= 4
    positions = []
    for position, text in ticks:  # each tick says what its place is in the other unit
        assert float(text) == pytest.approx(EV_NM / position, rel=1e-5)
        positions.append(position)
    # And they have room: none closer than a twentieth of the axis.
    low, high = figure.axes[0].get_xlim()
    assert np.diff(sorted(positions)).min() > (high - low) / 20


def test_saturated_points_do_not_flatten_the_figure(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))  # 12 points at A = 10
    session.set_saturation_threshold(5.0)
    session.set_range(1.9, 6.0)
    session.add_peak(3.0, 3.0)
    session.fit()

    main = drawn(build_figure(session)).axes[0]

    used = session.y_values()[session.fit_mask()]
    assert used.max() < main.get_ylim()[1] < 8
    assert "Spectrum" in lines_by_label(main)  # not subtracted, and says so


def test_a_custom_y_formula_names_the_y_axis(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_y_formula("A*E")
    session.set_range(2.5, 4.2)
    session.add_peak(3.0, 3.6)
    session.fit()

    assert drawn(build_figure(session)).axes[0].get_ylabel() == "Y = A*E"


def test_many_peaks_stay_distinguishable(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file(SPECTRUM))
    session.set_range(1.9, 5.6)
    keys = [session.add_peak(2.2 + 0.3 * i, 0.5) for i in range(10)]
    for key in keys:
        for parameter in ("center", "fwhm"):
            session.set_peak_lock(key, parameter, True)
    session.fit()

    lines = lines_by_label(drawn(build_figure(session)).axes[0])

    looks = {
        (lines[f"Peak {n}"].get_color(), lines[f"Peak {n}"].get_linestyle())
        for n in range(1, 11)
    }
    assert len(looks) == 10


def test_no_person_is_credited_in_the_figure(fitted, tmp_path):
    path = tmp_path / "figure.png"

    fitted.export_png(path)

    with Image.open(path) as image:
        texts = [str(value) for value in image.info.values()]
        assert image.info["Software"] == "SpecDecon"
    texts += texts_of(drawn(build_figure(fitted)))
    for forbidden in ("Amirkhanova", "Aruzhan", "Амирханова", "Аружан", "Analyst"):
        assert not [text for text in texts if forbidden.lower() in text.lower()], forbidden


def test_the_users_matplotlib_settings_do_not_change_the_figure(fitted, tmp_path):
    with matplotlib.rc_context({"savefig.bbox": "tight", "savefig.dpi": 72, "text.usetex": True}):
        path = tmp_path / "figure.png"
        fitted.export_png(path)

    with Image.open(path) as image:
        assert min(image.info["dpi"]) >= 300


def test_a_figure_that_cannot_be_written_is_reported(fitted, tmp_path):
    with pytest.raises(ExportError) as refused:
        fitted.export_png(tmp_path / "no such folder" / "figure.png")

    assert refused.value.reason is ExportErrorReason.CANNOT_WRITE


@pytest.mark.parametrize("height", [1e308, 1.7e308])
def test_a_figure_too_large_to_draw_is_reported(fitted, tmp_path, height):
    fitted.set_peak_value(fitted.peaks()[0].id, PeakParameter.HEIGHT, height)
    path = tmp_path / "figure.png"

    with pytest.raises(ExportError) as refused:
        fitted.export_png(path)

    assert refused.value.reason is ExportErrorReason.CANNOT_DRAW
    assert not path.exists()

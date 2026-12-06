"""The Origin-style baseline: anchors, interpolation and subtraction."""

import numpy as np
import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    BaselineInterpolation,
    FormulaError,
    InputError,
    InputErrorReason,
    NoSpectrumError,
    SpectrumReadError,
)
from specdecon.core.units import BUILT_IN_UNITS


@pytest.fixture
def session(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.01 gl"))
    return session


def place(session, *points):
    """Add anchors exactly where given (snap off). Returns their ids."""
    session.set_snap_to_spectrum(False)
    return [session.add_anchor(x, y) for x, y in points]


def positions(session):
    return [(anchor.x, anchor.y) for anchor in session.anchors()]


def test_a_line_baseline_joins_the_anchors_with_straight_segments(session):
    session.set_baseline_interpolation(BaselineInterpolation.LINE)

    place(session, (4.0, 0.5), (2.0, 0.1), (3.0, 0.2))

    assert positions(session) == [(2.0, 0.1), (3.0, 0.2), (4.0, 0.5)]
    np.testing.assert_allclose(
        session.baseline_at([2.0, 2.5, 3.0, 3.5, 4.0]), [0.1, 0.15, 0.2, 0.35, 0.5]
    )


def test_snap_is_on_by_default_and_a_new_anchor_takes_the_spectrum_y(session):
    session.set_axis(AxisUnit.NM)
    assert session.snap_to_spectrum

    session.add_anchor(800.0, 123.0)

    # The file's line for 800 nm reads "800,000000	0,049811".
    assert positions(session) == [(800.0, 0.049811)]


def test_a_snapped_anchor_between_two_points_lies_on_the_drawn_segment(session):
    raw = dict(zip(session.spectrum.wavelength_nm, session.spectrum.absorbance))
    session.set_axis(AxisUnit.EV)
    # Half way in energy between the points measured at 400 and 401 nm.
    middle = (1239.84193 / 400 + 1239.84193 / 401) / 2

    session.add_anchor(middle, 0.0)

    (anchor,) = session.anchors()
    assert anchor.x == middle
    assert anchor.y == pytest.approx((raw[400.0] + raw[401.0]) / 2, rel=1e-12)


def test_with_snap_on_a_moved_anchor_takes_the_spectrum_y_at_its_new_x(session):
    session.set_axis(AxisUnit.NM)
    key = session.add_anchor(500.0, 0.0)

    session.move_anchor(key, 800.0, 9.0)

    assert positions(session) == [(800.0, 0.049811)]


def test_with_snap_off_y_follows_the_mouse_even_below_the_curve(session):
    session.set_axis(AxisUnit.NM)
    session.set_snap_to_spectrum(False)
    key = session.add_anchor(500.0, -0.2)
    assert positions(session) == [(500.0, -0.2)]

    session.move_anchor(key, 600.0, 7.5)

    assert positions(session) == [(600.0, 7.5)]


def test_switching_snap_does_not_move_anchors_already_placed(session):
    (key,) = place(session, (2.0, -1.0))

    session.set_snap_to_spectrum(True)

    assert positions(session) == [(2.0, -1.0)]


def test_an_anchor_keeps_its_id_while_moved_past_another(session):
    first, second = place(session, (2.0, 0.1), (3.0, 0.2))

    session.move_anchor(first, 4.0, 0.4)

    assert [(a.id, a.x) for a in session.anchors()] == [(second, 3.0), (first, 4.0)]


def test_a_deleted_anchor_no_longer_shapes_the_baseline(session):
    _, middle, _ = place(session, (2.0, 0.0), (3.0, 1.0), (4.0, 0.0))

    session.delete_anchor(middle)

    assert positions(session) == [(2.0, 0.0), (4.0, 0.0)]
    np.testing.assert_array_equal(session.baseline_at([3.0]), [0.0])


def test_there_is_no_baseline_until_there_are_two_anchors(session):
    assert session.baseline_values() is None
    place(session, (2.0, 0.1))
    assert session.baseline_values() is None
    assert session.baseline_curve() is None

    place(session, (3.0, 0.2))

    assert len(session.baseline_values()) == len(session.x_values())


@pytest.mark.parametrize("unit, outside, end", [(AxisUnit.NM, 100.0, 200.0), (AxisUnit.NM, 950.0, 800.0)])
def test_an_anchor_dragged_off_the_data_stops_at_its_end(session, unit, outside, end):
    session.set_axis(unit)
    session.set_snap_to_spectrum(False)

    session.add_anchor(outside, 1.0)

    assert positions(session) == [(end, 1.0)]


@pytest.mark.parametrize("x, y", [(float("nan"), 0.1), (2.0, float("inf"))])
def test_an_anchor_needs_finite_numbers(session, x, y):
    session.set_snap_to_spectrum(False)

    with pytest.raises(InputError) as caught:
        session.add_anchor(x, y)

    assert caught.value.reason is InputErrorReason.NOT_A_NUMBER
    assert session.anchors() == []


def test_two_anchors_cannot_share_an_x(session):
    session.set_axis(AxisUnit.NM)
    first, second = place(session, (300.0, 0.1), (400.0, 0.2))
    # The same photon as 300 nm, named in eV.
    session.set_axis(AxisUnit.EV)

    for attempt in (
        lambda: session.add_anchor(1239.84193 / 300, 0.5),
        lambda: session.move_anchor(second, 1239.84193 / 300, 0.5),
    ):
        with pytest.raises(InputError) as caught:
            attempt()
        assert caught.value.reason is InputErrorReason.ANCHOR_SAME_X

    assert [a.id for a in session.anchors()] == [second, first]
    assert sorted(a.y for a in session.anchors()) == [0.1, 0.2]
    session.move_anchor(first, 1239.84193 / 300, 0.3)  # its own x is not "taken"


def test_snapping_where_the_y_formula_has_no_value_is_refused(session):
    session.set_axis(AxisUnit.NM)
    session.set_y_formula("log(A - 0.1)")  # A = 0.049811 at 800 nm

    with pytest.raises(InputError) as caught:
        session.add_anchor(800.0, 0.0)

    assert caught.value.reason is InputErrorReason.ANCHOR_NO_Y
    assert session.anchors() == []


def test_a_baseline_needs_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().add_anchor(2.0, 0.1)


# Interpolation

# Uneven spacing and a zigzag, in nm, some between two measured points.
ZIGZAG_NM = [(230.0, 1.4), (262.4, 0.2), (300.0, 0.9), (455.5, 0.1), (610.0, 0.35), (780.0, 0.0)]


def zigzag(session, unit, kind):
    session.set_axis(AxisUnit.NM)
    place(session, *ZIGZAG_NM)
    session.set_axis(unit)
    session.set_baseline_interpolation(kind)
    anchors = session.anchors()
    return np.array([a.x for a in anchors]), np.array([a.y for a in anchors])


def test_interpolations_are_named_as_in_origin():
    assert [str(kind) for kind in BaselineInterpolation] == ["Line", "Spline", "BSpline"]
    assert AnalysisSession().baseline_interpolation is BaselineInterpolation.SPLINE


@pytest.mark.parametrize("unit", BUILT_IN_UNITS)
@pytest.mark.parametrize("kind", [BaselineInterpolation.LINE, BaselineInterpolation.SPLINE])
def test_line_and_spline_pass_through_every_anchor(session, kind, unit):
    x, y = zigzag(session, unit, kind)

    np.testing.assert_allclose(session.baseline_at(x), y, atol=1e-12)
    # The drawn curve goes through them too, and keeps the order of the data.
    curve_x, curve_y = session.baseline_curve()
    for anchor_x, anchor_y in zip(x, y):
        (index,) = np.nonzero(curve_x == anchor_x)[0]
        assert curve_y[index] == pytest.approx(anchor_y, abs=1e-12)
    steps = np.diff(curve_x)
    assert (steps > 0).all() if unit is AxisUnit.NM else (steps < 0).all()


def test_the_spline_is_the_natural_cubic_spline(session):
    session.set_baseline_interpolation(BaselineInterpolation.SPLINE)

    place(session, (2.0, 0.0), (3.0, 1.0), (4.0, 0.0))

    # Worked by hand: second derivatives 0, -3, 0 give 0.6875 half way along each side.
    np.testing.assert_allclose(session.baseline_at([2.5, 3.0, 3.5]), [0.6875, 1.0, 0.6875])


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
def test_two_anchors_give_a_straight_line(session, kind):
    session.set_baseline_interpolation(kind)

    place(session, (2.0, 1.0), (4.0, 2.0))

    np.testing.assert_allclose(session.baseline_at([2.0, 2.5, 3.0, 4.0]), [1.0, 1.25, 1.5, 2.0])


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
def test_beyond_the_outer_anchors_the_baseline_stays_level(session, kind):
    session.set_baseline_interpolation(kind)

    place(session, (2.0, 0.3), (3.0, 0.8), (4.0, 0.5), (5.0, 0.9))

    np.testing.assert_allclose(session.baseline_at([1.6, 1.9, 5.1, 6.1]), [0.3, 0.3, 0.9, 0.9])


def test_bspline_uses_the_anchors_as_control_points_of_a_cubic(session):
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)

    place(session, (2.0, 0.0), (3.0, 8.0), (4.0, 0.0), (5.0, 0.0))

    # Four control points are one Bezier segment: half way it is (0 + 3*8 + 0 + 0) / 8.
    np.testing.assert_allclose(session.baseline_at([2.0, 3.5, 5.0]), [0.0, 3.0, 0.0], atol=1e-6)


def test_bspline_of_three_anchors_is_the_quadratic_through_the_ends(session):
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)

    place(session, (2.0, 0.0), (3.0, 4.0), (4.0, 0.0))

    np.testing.assert_allclose(session.baseline_at([2.0, 3.0, 4.0]), [0.0, 2.0, 0.0], atol=1e-6)


@pytest.mark.parametrize("unit", BUILT_IN_UNITS)
def test_bspline_is_smooth_and_never_overshoots_the_anchors(session, unit):
    x, y = zigzag(session, unit, BaselineInterpolation.BSPLINE)
    fine = np.linspace(x[0], x[-1], 20001)

    curve = session.baseline_at(fine)

    assert curve[0] == pytest.approx(y[0], abs=1e-6)
    assert curve[-1] == pytest.approx(y[-1], abs=1e-6)
    assert curve.min() >= y.min() - 1e-9 and curve.max() <= y.max() + 1e-9
    # No corners: between neighbouring samples the slope changes very little, while
    # the Line through the same anchors turns sharply at each of them.
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    sharpest_corner = np.abs(np.diff(np.diff(session.baseline_at(fine)))).max()
    assert np.abs(np.diff(np.diff(curve))).max() < sharpest_corner / 10


def test_bspline_stays_close_to_anchors_taken_from_a_smooth_curve(session):
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)
    x = np.arange(2.0, 5.01, 0.25)

    place(session, *zip(x, 0.05 * x**2))

    # A cubic B-spline misses a smooth curve by about spacing^2 / 6 * curvature (0.001).
    np.testing.assert_allclose(session.baseline_at(x), 0.05 * x**2, atol=0.003)


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
def test_the_axis_only_changes_how_the_baseline_is_shown(session, kind):
    session.set_baseline_interpolation(kind)
    place(session, (1.8, 0.1), (2.6, 0.3), (3.9, 0.4), (5.7, 1.1))
    in_ev = session.baseline_values()

    session.set_axis(AxisUnit.NM)

    np.testing.assert_array_equal(session.baseline_values(), in_ev)
    assert [a.x for a in session.anchors()] == pytest.approx(
        [1239.84193 / ev for ev in (5.7, 3.9, 2.6, 1.8)]
    )
    session.set_axis(AxisUnit.EV)
    assert [a.x for a in session.anchors()] == [1.8, 2.6, 3.9, 5.7]  # no drift


# Subtraction

AT_800_NM = 0.049811  # the file's line "800,000000	0,049811"


def level_baseline(session, y):
    """Two anchors at the same height: a baseline whose value is known everywhere."""
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    return place(session, (2.0, y), (5.0, y))


def at_800_nm(session, values):
    (index,) = np.nonzero(session.spectrum.wavelength_nm == 800)[0]
    return values[index]


def test_subtract_gives_the_subtracted_spectrum_and_the_baseline_curve(session):
    raw = session.spectrum.absorbance.copy()
    level_baseline(session, 0.05)
    assert session.subtraction is None

    result = session.subtract_baseline()

    assert session.subtraction is result
    np.testing.assert_allclose(result.baseline, np.full(601, 0.05))
    assert at_800_nm(session, result.subtracted) == pytest.approx(AT_800_NM - 0.05)
    np.testing.assert_allclose(result.subtracted + result.baseline, raw)
    # The data itself is untouched, and the results cannot be altered by accident.
    np.testing.assert_array_equal(session.y_values(), raw)
    np.testing.assert_array_equal(session.spectrum.absorbance, raw)
    for array in (result.baseline, result.subtracted):
        with pytest.raises(ValueError):
            array[0] = 1.0


def test_subtracting_again_after_an_edit_starts_from_the_raw_data(session):
    low, high = level_baseline(session, 0.05)
    session.subtract_baseline()
    session.subtract_baseline()  # twice in a row must not subtract twice
    assert at_800_nm(session, session.subtraction.subtracted) == pytest.approx(AT_800_NM - 0.05)

    session.move_anchor(low, 2.0, 0.01)
    session.move_anchor(high, 5.0, 0.01)
    session.subtract_baseline()

    assert at_800_nm(session, session.subtraction.subtracted) == pytest.approx(AT_800_NM - 0.01)


@pytest.mark.parametrize("count", [0, 1])
def test_subtracting_needs_two_anchors(session, count):
    place(session, *[(2.0, 0.1)][:count])

    with pytest.raises(InputError) as caught:
        session.subtract_baseline()

    assert caught.value.reason is InputErrorReason.BASELINE_TOO_FEW_ANCHORS
    assert session.subtraction is None


def test_the_subtraction_works_on_the_y_formula_result_and_keeps_its_gaps(session):
    session.set_y_formula("log10(A - 0.05)")  # undefined where A <= 0.05
    level_baseline(session, -1.0)

    result = session.subtract_baseline()

    (at_500,) = np.nonzero(session.spectrum.wavelength_nm == 500)[0]
    # A is 0.056083 at 500 nm; at 800 nm it is below 0.05, so there the formula has no value.
    assert result.subtracted[at_500] == pytest.approx(np.log10(0.056083 - 0.05) + 1.0)
    np.testing.assert_array_equal(np.isnan(result.subtracted), session.spectrum.absorbance <= 0.05)
    assert np.isfinite(result.baseline).all()


# Synthetic spectrum: two known Gaussians (in eV) on a known, curved baseline.

NOISE = 0.002
PEAKS = [(2.9, 0.15, 0.8), (4.6, 0.18, 0.5)]  # centre eV, sigma eV, height
PEAK_FREE_EV = [(1.6, 2.2), (3.62, 3.78), (5.55, 6.15)]  # over 4.5 sigma from both
ANCHORS_EV = [1.6, 1.9, 2.2, 3.62, 3.78, 5.55, 5.85, 6.15]


def true_baseline(energy):
    return 0.05 + 0.004 * energy**2


@pytest.fixture
def synthetic(tmp_path, perkinelmer_file):
    """A made-up file's header with made-up data."""
    wavelength = np.arange(800.0, 199.0, -1.0)
    energy = 1239.84193 / wavelength
    absorbance = true_baseline(energy) + np.random.default_rng(1).normal(0, NOISE, energy.size)
    for centre, sigma, height in PEAKS:
        absorbance += height * np.exp(-((energy - centre) ** 2) / (2 * sigma**2))

    header = perkinelmer_file("Synthetic A 0.01 gl").read_bytes().split(b"#DATA\r\n")[0]
    lines = "".join(f"{nm:.6f}\t{a:.6f}\r\n" for nm, a in zip(wavelength, absorbance))
    path = tmp_path / "synthetic"
    path.write_bytes(header + b"#DATA\r\n" + lines.replace(".", ",").encode("ascii"))
    session = AnalysisSession()
    session.load(path)
    return session


@pytest.mark.parametrize("kind", list(BaselineInterpolation))
def test_anchors_on_peak_free_regions_leave_nothing_but_noise_there(synthetic, kind):
    synthetic.set_baseline_interpolation(kind)
    for energy in ANCHORS_EV:
        synthetic.add_anchor(energy, 0.0)  # snap is on

    result = synthetic.subtract_baseline()

    energy = synthetic.x_values()
    for low, high in PEAK_FREE_EV:
        rest = result.subtracted[(energy >= low) & (energy <= high)]
        assert len(rest) >= 10
        assert abs(rest.mean()) < NOISE
        assert np.sqrt(np.mean(rest**2)) < 2 * NOISE
        assert np.abs(rest).max() < 5 * NOISE
    # And the peaks keep their heights.
    for centre, _, height in PEAKS:
        nearest = np.argmin(np.abs(energy - centre))
        assert result.subtracted[nearest] == pytest.approx(height, abs=0.02)


# What happens to the baseline when something else changes.


def test_a_subtraction_is_discarded_as_soon_as_it_no_longer_matches(session):
    low, high = level_baseline(session, 0.05)
    edits = {
        "add": lambda: session.add_anchor(3.0, 0.2),
        "move": lambda: session.move_anchor(low, 2.1, 0.05),
        "delete": lambda: session.delete_anchor(high),
        "interpolation": lambda: session.set_baseline_interpolation(BaselineInterpolation.SPLINE),
    }
    for name, edit in edits.items():
        session.subtract_baseline()
        edit()
        assert session.subtraction is None, name


def test_what_does_not_change_the_baseline_keeps_the_subtraction(session):
    low, _ = level_baseline(session, 0.05)
    session.set_axis(AxisUnit.EV)
    result = session.subtract_baseline()

    session.set_axis(AxisUnit.NM)
    session.set_axis(AxisUnit.EV)
    session.set_range(low=2.0, high=5.0)
    session.set_saturation_threshold(0.5)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)  # already Line
    session.set_snap_to_spectrum(True)
    session.set_snap_to_spectrum(False)
    session.move_anchor(low, 2.0, 0.05)  # where it already is
    session.set_y_formula(" A ")  # the same formula
    with pytest.raises(FormulaError):
        session.set_y_formula("B")
    with pytest.raises(InputError):
        session.add_anchor(2.0, 0.7)

    assert session.subtraction is result
    assert positions(session) == [(2.0, 0.05), (5.0, 0.05)]


def test_a_new_y_formula_removes_the_anchors_and_the_subtraction(session):
    level_baseline(session, 0.05)
    session.subtract_baseline()

    session.set_y_formula("A^2")

    assert session.anchors() == []
    assert session.baseline_values() is None
    assert session.subtraction is None
    assert session.baseline_interpolation is BaselineInterpolation.LINE


def test_opening_another_file_removes_the_baseline_but_keeps_the_choices(session, perkinelmer_file):
    level_baseline(session, 0.05)
    session.set_baseline_interpolation(BaselineInterpolation.BSPLINE)
    session.subtract_baseline()

    session.load(perkinelmer_file("Synthetic A 0.05 gl"))

    assert session.anchors() == []
    assert session.subtraction is None
    assert session.baseline_interpolation is BaselineInterpolation.BSPLINE
    assert not session.snap_to_spectrum


def test_a_file_that_fails_to_open_keeps_the_baseline(session, tmp_path):
    level_baseline(session, 0.05)
    result = session.subtract_baseline()

    with pytest.raises(SpectrumReadError):
        session.load(tmp_path / "missing")

    assert session.subtraction is result
    assert len(session.anchors()) == 2


def test_subtracting_needs_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().subtract_baseline()

"""Fit: lmfit refines the user's peaks on the points a fit may use."""

from pathlib import Path

import numpy as np
import pytest
from lmfit.models import GaussianModel

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    BaselineInterpolation,
    FitError,
    FitErrorReason,
    NoSpectrumError,
)

EV_NM = 1239.84193
WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # nm, in the order of a PerkinElmer file
ENERGY = EV_NM / WAVELENGTH
NOISE = 0.002

# (center, height, FWHM)
IN_EV = [(3.0, 0.60, 0.50), (3.7, 0.35, 0.40), (5.1, 0.90, 0.80)]
ROUGH_IN_EV = [(2.85, 0.4, 0.8), (3.85, 0.2, 0.25), (4.85, 0.6, 1.3)]
IN_NM = [(300.0, 0.50, 40.0), (420.0, 0.80, 70.0)]
ROUGH_IN_NM = [(312.0, 0.3, 70.0), (400.0, 0.5, 40.0)]


def bands(x, peaks):
    """Gaussians written independently of the program: sigma = FWHM / 2.35482."""
    sigmas = [width / (2 * np.sqrt(2 * np.log(2))) for _, _, width in peaks]
    return sum(h * np.exp(-((x - c) ** 2) / (2 * s**2)) for (c, h, _), s in zip(peaks, sigmas))


def noise(seed=20261130):
    return np.random.default_rng(seed).normal(0.0, NOISE, len(WAVELENGTH))


def place(session, peaks):
    """Put peaks as a user would: an apex, then a side handle."""
    for center, height, width in peaks:
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)


def parameters(session):
    return [(peak.center, peak.height, peak.fwhm) for peak in session.peaks()]


def assert_recovered(session, truth, center_abs):
    for found, (center, height, width) in zip(parameters(session), truth, strict=True):
        assert found[0] == pytest.approx(center, abs=center_abs)
        assert found[1] == pytest.approx(height, rel=0.015)
        assert found[2] == pytest.approx(width, rel=0.02)


# Known Gaussians


def test_fit_recovers_known_gaussians_from_rough_guesses(synthetic):
    session = synthetic(bands(ENERGY, IN_EV) + noise())
    place(session, ROUGH_IN_EV)
    ids = [peak.id for peak in session.peaks()]

    result = session.fit()

    assert_recovered(session, IN_EV, center_abs=0.005)
    assert [peak.id for peak in session.peaks()] == ids
    assert result is session.fit_result
    assert result.point_count == 601
    assert 0.999 < result.r_squared <= 1.0
    assert np.nanstd(session.residual_values()) == pytest.approx(NOISE, rel=0.1)


def test_fit_works_on_the_baseline_subtracted_data(synthetic):
    def background(energy):
        return 0.04 + 0.02 * energy

    session = synthetic(bands(ENERGY, IN_EV) + background(ENERGY) + noise())
    session.set_snap_to_spectrum(False)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    for energy in (1.6, 6.1):
        session.add_anchor(energy, background(energy))
    session.subtract_baseline()
    place(session, ROUGH_IN_EV)

    session.fit()

    assert_recovered(session, IN_EV, center_abs=0.005)


def test_fit_works_on_the_wavelength_axis(synthetic):
    session = synthetic(bands(WAVELENGTH, IN_NM) + noise(), axis=AxisUnit.NM)
    place(session, ROUGH_IN_NM)

    session.fit()

    assert_recovered(session, IN_NM, center_abs=0.3)


def test_peaks_dragged_flat_or_to_the_edge_of_the_range_can_still_be_fitted(synthetic):
    session = synthetic(bands(ENERGY, IN_EV) + noise())
    session.set_range(2.0, 5.1)  # the last band's center is the end of the range
    place(session, ROUGH_IN_EV)
    flat, _, edge = (peak.id for peak in session.peaks())
    session.move_peak(flat, 2.85, 0.0)
    session.move_peak(edge, 5.1, 0.6)

    session.fit()

    assert_recovered(session, IN_EV, center_abs=0.02)


# Which points take part


def spoilt(seed):
    """Known bands, but nonsense outside 2.0-5.9 eV and a plateau at A = 10 inside it."""
    absorbance = bands(ENERGY, IN_EV) + noise()
    outside = (ENERGY < 2.0) | (ENERGY > 5.9)
    absorbance[outside] = np.random.default_rng(seed).uniform(0.0, 3.0, outside.sum())
    plateau = (ENERGY > 2.95) & (ENERGY < 3.1)  # over the top of the first band
    absorbance[plateau] = 10.0 + seed
    return absorbance, ~outside & ~plateau


def test_fit_uses_only_the_selected_range_and_never_the_saturated_points(synthetic):
    results = []
    for seed in (1, 2):  # the two files differ only in the points to be left out
        absorbance, used = spoilt(seed)
        session = synthetic(absorbance, name=f"spoilt {seed}")
        session.set_range(2.0, 5.9)
        session.set_saturation_threshold(5.0)
        place(session, ROUGH_IN_EV)

        result = session.fit()

        assert result.point_count == used.sum()
        assert_recovered(session, IN_EV, center_abs=0.005)
        results.append((parameters(session), result.r_squared))
    assert results[0] == results[1]


def test_fit_leaves_out_the_points_where_the_y_formula_has_no_value(synthetic):
    absorbance = bands(ENERGY, IN_EV) + noise()
    absorbance[ENERGY < 2.0] += 1.0
    session = synthetic(absorbance)
    session.set_y_formula("A*sqrt(E-2)/sqrt(E-2)")  # plain A above 2 eV, nothing below
    place(session, ROUGH_IN_EV)

    result = session.fit()

    assert result.point_count == (ENERGY > 2.0).sum()
    assert_recovered(session, IN_EV, center_abs=0.005)


def test_on_a_saturated_spectrum_the_plateau_is_left_out(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.5 gl"))
    session.set_saturation_threshold(9.9)
    place(session, [(3.0, 3.5, 0.8), (5.0, 4.0, 2.0)])

    assert session.fit().point_count == 601 - 12  # the file has 12 points at A = 10


# The made-up spectra against a plain lmfit computation


def read_export(path: Path):
    """(wavelength, absorbance), read without the program's reader."""
    rows = path.read_text(encoding="latin-1").split("#DATA")[1].split()
    values = np.array([float(row.replace(",", ".")) for row in rows])
    return values[0::2], values[1::2]


def plain_lmfit(x, y, starts, low, high):
    """The same model built from lmfit's own GaussianModel (area and sigma)."""
    models = [GaussianModel(prefix=f"band{i}_") for i in range(len(starts))]
    model = models[0]
    for extra in models[1:]:
        model = model + extra
    params = model.make_params()
    for i, (center, height, width) in enumerate(starts):
        sigma = width / 2.35482
        params[f"band{i}_center"].set(value=center, min=low, max=high)
        params[f"band{i}_sigma"].set(value=sigma, min=1e-4)
        params[f"band{i}_amplitude"].set(value=height * sigma * np.sqrt(2 * np.pi), min=0.0)
    result = model.fit(y, params, x=x)
    assert result.success
    found = []
    for i in range(len(starts)):
        sigma = result.params[f"band{i}_sigma"].value
        area = result.params[f"band{i}_amplitude"].value
        found.append(
            (
                result.params[f"band{i}_center"].value,
                area / (sigma * np.sqrt(2 * np.pi)),
                sigma * 2 * np.sqrt(2 * np.log(2)),
            )
        )
    r_squared = 1 - np.sum((y - result.best_fit) ** 2) / np.sum((y - y.mean()) ** 2)
    return found, r_squared


# Typical heights of the four bands in each spectrum, for the starting guesses.
@pytest.mark.parametrize(
    ("name", "heights", "threshold"),
    [
        ("Synthetic A 0.01 gl", (0.15, 0.09, 0.17, 0.2), None),
        ("Synthetic A 0.05 gl", (0.75, 0.45, 0.85, 1.0), None),
        ("Synthetic A 0.1 gl", (1.5, 0.9, 1.7, 2.0), None),
        ("Synthetic A 0.5 gl", (2.0, 1.5, 3.0, 3.0), 4.3),
    ],
)
def test_on_made_up_spectra_fit_matches_a_plain_lmfit_computation(
    perkinelmer_file, name, heights, threshold
):
    path = perkinelmer_file(name)
    low, high = 1.9, 5.6  # eV

    session = AnalysisSession()
    session.load(path)
    # A straight baseline through the measured points at 800 and 600 nm.
    session.set_axis(AxisUnit.NM)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    session.add_anchor(800.0, 0.0)
    session.add_anchor(600.0, 0.0)
    session.subtract_baseline()
    session.set_axis(AxisUnit.EV)
    session.set_range(low, high)
    session.set_saturation_threshold(threshold)
    place(
        session,
        [
            (3.1, heights[0], 0.5),
            (3.7, heights[1], 0.4),
            (4.5, heights[2], 0.4),
            (5.2, heights[3], 0.9),
        ],
    )
    result = session.fit()

    wavelength, absorbance = read_export(path)
    energy = EV_NM / wavelength
    ends = [800.0, 600.0]  # ascending energy, as np.interp needs
    baseline = np.interp(
        energy, [EV_NM / nm for nm in ends], [absorbance[wavelength == nm][0] for nm in ends]
    )
    used = (energy >= low) & (energy <= high)
    if threshold is not None:
        used &= absorbance <= threshold
        assert (absorbance > threshold).any()
    expected, r_squared = plain_lmfit(
        energy[used],
        (absorbance - baseline)[used],
        [
            (3.07, heights[0], 0.55),
            (3.75, heights[1], 0.45),
            (4.55, heights[2], 0.45),
            (5.25, heights[3], 1.0),
        ],
        low,
        high,
    )

    assert result.point_count == used.sum()
    for found, other in zip(parameters(session), expected, strict=True):
        assert found == pytest.approx(other, rel=2e-4)
    assert result.r_squared == pytest.approx(r_squared, abs=1e-7)
    assert result.r_squared > 0.97


# A fit that cannot be done


@pytest.fixture
def rough(synthetic):
    session = synthetic(bands(ENERGY, IN_EV) + noise())
    place(session, ROUGH_IN_EV)
    return session


def refusal(session, **options):
    """The error of a fit that must fail, having checked that it changed nothing."""
    before = (session.peaks(), session.fit_result, session.fit_out_of_date)
    with pytest.raises(FitError) as caught:
        session.fit(**options)
    assert (session.peaks(), session.fit_result, session.fit_out_of_date) == before
    return caught.value


def test_a_fit_that_does_not_converge_keeps_the_starting_peaks(rough):
    error = refusal(rough, max_evaluations=5)

    assert error.reason is FitErrorReason.NOT_CONVERGED
    assert rough.fit_result is None


def test_a_failed_second_fit_keeps_the_first_result(rough):
    first = rough.fit()

    refusal(rough, max_evaluations=1)

    assert rough.fit_result is first


def test_a_fit_needs_at_least_one_peak(synthetic):
    session = synthetic(bands(ENERGY, IN_EV))

    assert refusal(session).reason is FitErrorReason.NO_PEAKS


def test_a_fit_needs_more_points_than_it_has_parameters(rough):
    energies = np.sort(ENERGY[ENERGY > 3.0])
    rough.set_range(float(energies[0]), float(energies[8]))  # nine points
    for peak in rough.peaks():
        rough.move_peak(peak.id, float(energies[4]), 0.3)

    error = refusal(rough)

    assert error.reason is FitErrorReason.TOO_FEW_POINTS
    assert error.details == {"points": 9, "parameters": 9}


def test_a_fit_with_every_point_excluded_says_there_are_none(rough):
    rough.set_saturation_threshold(-1.0)

    error = refusal(rough)

    assert error.reason is FitErrorReason.TOO_FEW_POINTS
    assert error.details["points"] == 0


def test_peaks_centred_outside_the_working_range_are_named(rough):
    rough.set_range(2.0, 3.4)

    error = refusal(rough)

    assert error.reason is FitErrorReason.PEAK_OUTSIDE_RANGE
    assert error.details == {"peaks": "2, 3"}  # numbered in the order of peaks()


def test_numbers_too_large_to_compute_with_fail_cleanly(session_with_huge_y):
    assert refusal(session_with_huge_y).reason is FitErrorReason.CALCULATION


@pytest.fixture
def session_with_huge_y(rough):
    rough.set_y_formula("A*10^200")  # the squares of the residual overflow
    place(rough, ROUGH_IN_EV)
    return rough


def test_a_fit_needs_a_spectrum():
    with pytest.raises(NoSpectrumError):
        AnalysisSession().fit()


# When a result stops describing what is on screen


@pytest.fixture
def fitted(rough):
    rough.set_snap_to_spectrum(False)
    rough.add_anchor(1.6, 0.0)
    rough.add_anchor(6.1, 0.0)
    rough.subtract_baseline()
    rough.fit()
    return rough


def first_anchor(session):
    return session.anchors()[0].id


def first_peak(session):
    return session.peaks()[0].id


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.add_anchor(3.0, 0.01),
        lambda s: s.move_anchor(first_anchor(s), 1.7, 0.01),
        lambda s: s.delete_anchor(first_anchor(s)),
        # All anchors on zero, so the numbers do not change, but the subtraction is gone.
        lambda s: s.set_baseline_interpolation(BaselineInterpolation.LINE),
        lambda s: s.set_range(2.0, 5.9),
        lambda s: s.set_saturation_threshold(0.5),
        lambda s: s.add_peak(4.2, 0.1),
        lambda s: s.move_peak(first_peak(s), 3.1, 0.5),
        lambda s: s.resize_peak(first_peak(s), 3.5),
        lambda s: s.remove_peak(first_peak(s)),
    ],
)
def test_a_change_to_the_data_or_the_peaks_puts_the_fit_out_of_date(fitted, change):
    assert fitted.fit_result is not None and not fitted.fit_out_of_date

    change(fitted)

    assert fitted.fit_result is None
    assert fitted.fit_out_of_date


def test_subtracting_a_different_baseline_after_a_fit_puts_it_out_of_date(rough):
    rough.fit()  # on the data as measured

    rough.set_snap_to_spectrum(False)
    rough.add_anchor(1.6, 0.0)
    rough.add_anchor(6.1, 0.0)
    assert rough.fit_result is not None  # anchors alone change no data yet
    rough.subtract_baseline()

    assert rough.fit_result is None and rough.fit_out_of_date


def reset_to_the_same_peak(session):
    peak = session.peaks()[0]
    session.move_peak(peak.id, peak.center, peak.height)
    session.resize_peak(peak.id, peak.center + peak.fwhm / 2)


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.set_axis(AxisUnit.EV),
        lambda s: s.set_y_formula("A"),
        lambda s: s.set_snap_to_spectrum(True),
        lambda s: s.set_baseline_interpolation(s.baseline_interpolation),
        lambda s: s.subtract_baseline(),  # the same anchors give the same data
        lambda s: s.set_range(0.0, 9.0),  # still the whole spectrum
        lambda s: s.reset_range(),
        lambda s: s.set_saturation_threshold(5.0),  # nothing is above it
        reset_to_the_same_peak,
    ],
)
def test_a_change_that_leaves_data_and_peaks_alone_keeps_the_fit(fitted, change):
    result = fitted.fit_result

    change(fitted)

    assert fitted.fit_result is result
    assert not fitted.fit_out_of_date


def test_a_new_fit_brings_an_outdated_result_up_to_date(fitted):
    fitted.set_range(2.0, 5.9)

    fitted.fit()

    assert fitted.fit_result is not None and not fitted.fit_out_of_date


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.set_axis(AxisUnit.NM),
        lambda s: s.set_y_formula("2*A"),
        lambda s: s.load(Path(__file__).parents[1] / "fixtures/perkinelmer/Synthetic A 0.05 gl"),
        lambda s: [s.remove_peak(peak.id) for peak in s.peaks()],
    ],
)
def test_without_peaks_there_is_no_result_and_nothing_out_of_date(fitted, change):
    change(fitted)

    assert fitted.peaks() == []
    assert fitted.fit_result is None
    assert not fitted.fit_out_of_date


# The centers' limits and the edge warnings of a fit are those of its working range.


@pytest.mark.parametrize(
    "move",
    [
        lambda s: s.set_range(low=2.0001),
        lambda s: s.set_range(high=5.8999),
    ],
    ids=["low", "high"],
)
def test_moving_a_range_bound_puts_the_fit_out_of_date_even_with_the_same_points(fitted, move):
    fitted.set_range(2.0, 5.9)
    fitted.fit()
    points = fitted.fit_mask()

    move(fitted)

    np.testing.assert_array_equal(fitted.fit_mask(), points)  # no point came or went
    assert fitted.fit_result is None
    assert fitted.fit_out_of_date
    assert fitted.fit_results() is None and fitted.results().manual


def test_giving_the_range_its_own_bounds_again_keeps_the_fit(fitted):
    fitted.set_range(2.0, 5.9)
    result = fitted.fit()

    fitted.set_range(2.0, 5.9)
    fitted.set_range(low=2.0)

    assert fitted.fit_result is result

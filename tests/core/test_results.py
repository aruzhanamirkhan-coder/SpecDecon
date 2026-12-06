"""The results of a fit: per-peak numbers in eV and nm, areas, uncertainties, statistics."""

import numpy as np
import pytest
from lmfit.models import GaussianModel, LorentzianModel, VoigtModel
from scipy.integrate import quad
from scipy.optimize import brentq

from specdecon.core import (
    AxisUnit,
    Basis,
    FitWarningReason,
    HeldBy,
    HeldValue,
    Peak,
    PeakParameter,
    PeakShape,
    Quantity,
)
from specdecon.core.labels import format_quantity, result_headers, result_rows
from specdecon.core.peaks import voigt_sigma_gamma

EV_NM = 1239.84193
ENERGY = EV_NM / np.arange(800.0, 199.0, -1.0)
CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
G, L, V = PeakShape.GAUSSIAN, PeakShape.LORENTZIAN, PeakShape.VOIGT
TRUTH = [(3.0, 0.6, 0.5), (5.0, 0.9, 0.8)]
ROUGH = [(2.9, 0.45, 0.7), (5.15, 0.7, 1.0)]


def gaussians(x, peaks=TRUTH):
    return sum(h * np.exp(-4 * np.log(2) * ((x - c) / w) ** 2) for c, h, w in peaks)


def noise(seed=11, size=0.002):
    return np.random.default_rng(seed).normal(0.0, size, len(ENERGY))


def place(session, guesses, shapes):
    keys = []
    for (center, height, width), shape in zip(guesses, shapes, strict=True):
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)
        session.set_peak_shape(key, shape)
        keys.append(key)
    return keys


def mixed_fit(synthetic, shapes=(G, V)):
    session = synthetic(gaussians(ENERGY) + noise())
    place(session, ROUGH, shapes)
    session.fit()
    return session


def integral(peak):
    """Numerically over the whole axis, in units of the width so a narrow peak is not missed."""

    def part(low, high):
        return quad(
            lambda t: float(peak.values(peak.center + peak.fwhm * t)),
            low,
            high,
            epsabs=0,
            epsrel=1e-11,
            limit=500,
        )[0]

    return peak.fwhm * (part(-np.inf, 0) + part(0, np.inf))


# Areas


def test_there_are_no_results_without_a_current_fit(synthetic):
    session = synthetic(gaussians(ENERGY) + noise())
    assert session.fit_results() is None
    keys = place(session, ROUGH, (G, G))
    assert session.fit_results() is None
    session.fit()
    assert session.fit_results() is not None
    session.move_peak(keys[0], 3.1, 0.5)
    assert session.fit_results() is None


@pytest.mark.parametrize(
    ("shape", "fraction"),
    [(G, None), (L, None), (V, 0.0), (V, 0.02), (V, 0.3), (V, 0.5), (V, 0.9), (V, 0.999), (V, 1.0)],
)
@pytest.mark.parametrize(("center", "height", "width"), [(3.0, 0.6, 0.5), (450.0, 2.4, 3.0)])
def test_the_analytic_area_is_the_numerical_integral_of_the_peak(
    shape, fraction, center, height, width
):
    peak = Peak(1, center, height, width, shape, fraction)

    assert peak.area == pytest.approx(integral(peak), rel=1e-8)


def test_the_results_list_each_peak_with_its_area_and_share_of_the_total(synthetic):
    session = mixed_fit(synthetic, (G, L))

    results = session.fit_results()

    assert [(r.number, r.peak_id, r.shape) for r in results.peaks] == [
        (n, p.id, p.shape) for n, p in enumerate(session.peaks(), 1)
    ]
    for row, peak in zip(results.peaks, session.peaks()):
        assert row.area.value == pytest.approx(integral(peak), rel=1e-8)
    total = sum(integral(peak) for peak in session.peaks())
    assert results.total_area == pytest.approx(total, rel=1e-8)
    for row, peak in zip(results.peaks, session.peaks()):
        assert row.area_percent.value == pytest.approx(100 * integral(peak) / total, rel=1e-8)


@pytest.mark.parametrize("shapes", [(G, G), (L, V), (V, V)])
def test_the_area_percentages_sum_to_100(synthetic, shapes):
    results = mixed_fit(synthetic, shapes).fit_results()

    assert sum(row.area_percent.value for row in results.peaks) == pytest.approx(100, abs=1e-9)


# Uncertainties of the areas. lmfit's own peak models are the independent reference:
# their "amplitude" is the area, so lmfit itself gives its standard error, and the
# error of any expression of the amplitudes (such as a share), covariances included.

K = 2 * np.sqrt(2 * np.log(2))  # FWHM of a Gaussian / its sigma


def lmfit_reference(session, model_types, derived={}, fixed={}):
    """The same fit with lmfit's models, started at the solution.

    derived: {name: expression}, each added as a parameter whose error lmfit propagates.
    fixed: parameters held at a value.
    """
    used = session.fit_mask()
    x, y = session.x_values()[used], session.fit_y_values()[used]
    parts = [kind(prefix=f"band{i}_") for i, kind in enumerate(model_types)]
    model = sum(parts[1:], parts[0])
    params = model.make_params()
    for part, found in zip(parts, session.peaks()):
        if isinstance(part, VoigtModel):
            sigma, gamma = voigt_sigma_gamma(found.fwhm, found.lorentzian_fraction)
            params[f"{part.prefix}gamma"].set(value=gamma, min=0, vary=True, expr="")
        else:
            sigma = found.fwhm / (K if isinstance(part, GaussianModel) else 2)
        params[f"{part.prefix}center"].set(value=found.center)
        params[f"{part.prefix}sigma"].set(value=sigma, min=1e-4)
        params[f"{part.prefix}amplitude"].set(value=found.area, min=0)
    for name, value in fixed.items():
        params[name].set(value=value, vary=False)
    for name, expression in derived.items():
        params.add(name, expr=expression)
    result = model.fit(y, params, x=x)
    assert result.errorbars
    return result.params


SHARES = {
    "share0": "100 * band0_amplitude / (band0_amplitude + band1_amplitude)",
    "share1": "100 * band1_amplitude / (band0_amplitude + band1_amplitude)",
}
MODELS = {G: GaussianModel, L: LorentzianModel, V: VoigtModel}


def overlapping(shapes):
    """Two bands that overlap strongly, so that their errors are far from independent."""
    bands = [(3.2, 0.6, 0.7, 0.4), (3.8, 0.9, 0.9, 0.4)]
    data = sum(
        Peak(i, c, h, w, shape, fraction if shape is V else None).values(ENERGY)
        for i, ((c, h, w, fraction), shape) in enumerate(zip(bands, shapes, strict=True))
    )
    return data + noise()


@pytest.mark.parametrize("shapes", [(G, G), (L, L), (G, L), (V, V)])
def test_area_and_share_errors_take_the_covariances_into_account(synthetic, shapes):
    session = synthetic(overlapping(shapes))
    place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], shapes)
    session.fit()
    assert session.fit_result.warnings == ()

    results = session.fit_results()

    reference = lmfit_reference(session, [MODELS[shape] for shape in shapes], SHARES)
    for i, row in enumerate(results.peaks):
        area = reference[f"band{i}_amplitude"]
        assert row.area.value == pytest.approx(area.value, rel=1e-4)
        assert row.area.error == pytest.approx(area.stderr, rel=0.02)
        assert row.area_percent.error == pytest.approx(reference[f"share{i}"].stderr, rel=0.02)
        assert row.area.basis is row.area_percent.basis is Basis.FIT
        assert row.area.held == ()


def test_the_covariances_are_part_of_the_fit_result(synthetic):
    session = synthetic(overlapping((G, G)))
    first, second = place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], (G, G))

    result = session.fit()

    for key in result.standard_errors:
        assert result.covariance(key, key) == pytest.approx(result.standard_errors[key] ** 2)
    pair = (first, HEIGHT), (second, HEIGHT)
    assert result.covariance(*pair) == result.covariance(*reversed(pair)) != 0
    session.set_peak_lock(first, CENTER, True)
    assert session.fit().covariance((first, CENTER), (first, HEIGHT)) is None


def test_a_locked_value_is_taken_as_exact_and_the_area_says_so(synthetic):
    session = synthetic(overlapping((G, G)))
    first, second = place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], (G, G))
    session.set_peak_value(first, FWHM, 0.7)
    session.set_peak_lock(first, FWHM, True)
    session.fit()

    one, two = session.fit_results().peaks

    reference = lmfit_reference(
        session,
        [GaussianModel, GaussianModel],
        SHARES,
        fixed={"band0_sigma": 0.7 / K},
    )
    assert one.area.error == pytest.approx(reference["band0_amplitude"].stderr, rel=0.02)
    assert one.area.basis is Basis.HELD_EXACT
    assert one.area.held == (HeldValue(1, FWHM, HeldBy.LOCK),)
    # The other area uses no held value; the shares use both areas.
    assert (two.area.basis, two.area.held) == (Basis.FIT, ())
    assert two.area_percent.basis is Basis.HELD_EXACT
    assert two.area_percent.held == (HeldValue(1, FWHM, HeldBy.LOCK),)


def test_an_area_made_only_of_locked_values_has_no_error(synthetic):
    session = synthetic(overlapping((G, G)))
    first, second = place(session, [(3.2, 0.6, 0.7), (3.9, 0.7, 0.8)], (G, G))
    session.set_peak_lock(first, HEIGHT, True)
    session.set_peak_lock(first, FWHM, True)
    session.fit()

    one, two = session.fit_results().peaks

    assert (one.area.error, one.area.basis) == (None, Basis.LOCKED)
    assert two.area.error > 0
    # A row whose own area has no error shows none for its percentage either.
    assert (one.area_percent.error, one.area_percent.basis) == (None, Basis.LOCKED)
    assert two.area_percent.error > 0
    assert two.area_percent.basis is Basis.HELD_EXACT


def steep_voigt_and_gaussians(synthetic, others):
    """A first band whose tails fall off faster than a Gaussian's, so that fitted as a
    Voigt its Lorentzian fraction ends at 0, followed by Gaussian bands."""
    steep = 0.6 * np.exp(-np.log(2) * np.abs(2 * (ENERGY - 3.0) / 0.5) ** 3)
    session = synthetic(steep + gaussians(ENERGY, others) + noise())
    guesses = [ROUGH[0], *((c + 0.1, 0.8 * h, 1.2 * w) for c, h, w in others)]
    place(session, guesses, [V, *[G] * len(others)])
    result = session.fit()
    assert [w.reason for w in result.warnings] == [FitWarningReason.FRACTION_AT_ZERO]
    return session


def test_a_value_that_ended_at_a_limit_leaves_what_is_calculated_from_it_without_error(synthetic):
    session = steep_voigt_and_gaussians(synthetic, TRUTH[1:])

    one, two = session.fit_results().peaks

    held = (HeldValue(1, FRACTION, HeldBy.LIMIT),)
    assert (one.area.error, one.area.basis, one.area.held) == (None, Basis.AT_LIMIT, held)
    # Its percentage has none either: the peak's own area has no error.
    share = one.area_percent
    assert (share.error, share.basis, share.held) == (None, Basis.AT_LIMIT, held)
    # Peak 2's own area does not use it, but its error was computed with it held.
    assert two.area.error > 0
    assert (two.area.basis, two.area.held) == (Basis.HELD_EXACT, held)


def test_the_other_percentages_take_a_value_at_a_limit_as_exact_and_say_so(synthetic):
    session = steep_voigt_and_gaussians(synthetic, [(4.2, 0.5, 0.7), (5.2, 0.9, 0.8)])

    results = session.fit_results()

    # The same fit by lmfit with that fraction fixed at 0, as the errors take it.
    reference = lmfit_reference(
        session,
        [VoigtModel, GaussianModel, GaussianModel],
        {
            f"share{i}": f"100 * band{i}_amplitude / "
            "(band0_amplitude + band1_amplitude + band2_amplitude)"
            for i in range(3)
        },
        fixed={"band0_gamma": 0.0},
    )
    first, *others = results.peaks
    assert first.area_percent.error is None
    for i, row in enumerate(others, start=1):
        assert row.area_percent.error == pytest.approx(reference[f"share{i}"].stderr, rel=0.02)
        assert row.area_percent.basis is Basis.HELD_EXACT
        assert row.area_percent.held == (HeldValue(1, FRACTION, HeldBy.LIMIT),)
    assert format_quantity(others[0].area_percent).endswith(" †")


def test_a_peak_without_height_leaves_the_other_percentages_their_errors(synthetic):
    data = gaussians(ENERGY) + noise() - gaussians(ENERGY, [(2.0, 0.05, 0.3)])
    session = synthetic(data)
    place(session, [*ROUGH, (2.0, 0.1, 0.3)], (G, G, G))
    session.fit()

    one, two, empty = session.fit_results().peaks

    assert (empty.area_percent.error, empty.area_percent.basis) == (None, Basis.AT_LIMIT)
    for row in (one, two):
        assert row.area_percent.error > 0
        assert row.area_percent.basis is Basis.HELD_EXACT
        assert {(h.peak_number, h.by) for h in row.area_percent.held} == {(3, HeldBy.LIMIT)}


def test_a_single_peak_is_100_percent_by_definition(synthetic):
    session = synthetic(gaussians(ENERGY, TRUTH[:1]) + noise())
    place(session, ROUGH[:1], (G,))
    session.fit()

    (only,) = session.fit_results().peaks

    assert only.area_percent.value == 100
    assert (only.area_percent.error, only.area_percent.basis) == (None, Basis.EXACT)


# eV and nm


def half_maximum_in_the_other_unit(peak):
    """(center, FWHM) as read off the peak's curve drawn against the other unit.

    The curve is the actual shape; its two half-height crossings are found numerically.
    EV_NM / x converts in either direction.
    """

    def above_half(other):
        return float(peak.values(EV_NM / other)) - peak.height / 2

    low_x, high_x = peak.center - 2 * peak.fwhm, peak.center + 2 * peak.fwhm
    top = EV_NM / peak.center
    first = brentq(above_half, EV_NM / high_x, top, xtol=1e-13)
    second = brentq(above_half, top, EV_NM / low_x, xtol=1e-13)
    return top, second - first


@pytest.mark.parametrize("axis", [AxisUnit.EV, AxisUnit.NM])
@pytest.mark.parametrize(("shape", "fraction"), [(G, None), (L, None), (V, 0.35), (V, 0.8)])
def test_center_and_fwhm_in_the_other_unit_are_those_of_the_converted_curve(
    synthetic, axis, shape, fraction
):
    center, width = {AxisUnit.EV: (3.2, 0.9), AxisUnit.NM: (390.0, 100.0)}[axis]
    session = synthetic(gaussians(ENERGY) + noise(), axis=axis)
    key = session.add_peak(center, 0.5)
    session.set_peak_shape(key, shape)
    session.set_peak_value(key, CENTER, center)
    session.set_peak_value(key, FWHM, width)
    session.set_peak_lock(key, CENTER, True)
    session.set_peak_lock(key, FWHM, True)
    if shape is V:
        session.set_peak_value(key, FRACTION, fraction)
        session.set_peak_lock(key, FRACTION, True)
    session.fit()  # only the height is fitted

    (row,) = session.fit_results().peaks
    (peak,) = session.peaks()

    here, there = (row.center_ev, row.fwhm_ev), (row.center_nm, row.fwhm_nm)
    if axis is AxisUnit.NM:
        here, there = there, here
    assert [q.value for q in here] == [center, width]
    expected_center, expected_width = half_maximum_in_the_other_unit(peak)
    assert there[0].value == pytest.approx(expected_center, rel=1e-12)
    assert there[1].value == pytest.approx(expected_width, rel=1e-9)
    # Not simply the converted width around the center: the conversion is not linear.
    assert there[1].value != pytest.approx(EV_NM / center**2 * width, rel=1e-3)


def test_each_peak_has_its_fitted_values_and_their_errors(synthetic):
    session = synthetic(overlapping((G, V)))
    first, second = place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], (G, V))
    result = session.fit()

    one, two = session.fit_results().peaks

    for row, key, peak in zip((one, two), (first, second), session.peaks()):
        for quantity, parameter in (
            (row.center_ev, CENTER),
            (row.height, HEIGHT),
            (row.fwhm_ev, FWHM),
        ):
            assert quantity.value == peak.value_of(parameter)
            assert quantity.error == pytest.approx(result.standard_errors[key, parameter])
    assert one.lorentzian_fraction is None
    assert two.lorentzian_fraction.value == session.peaks()[1].lorentzian_fraction
    assert two.lorentzian_fraction.error == pytest.approx(result.standard_errors[second, FRACTION])


@pytest.mark.parametrize("shapes", [(G, G), (L, L)])
def test_errors_in_nm_are_propagated_from_center_and_fwhm(synthetic, shapes):
    session = synthetic(overlapping(shapes))
    place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], shapes)
    session.fit()
    per_sigma = K if shapes[0] is G else 2

    results = session.fit_results()

    derived = {}
    for i in range(2):
        half = f"band{i}_sigma * {per_sigma / 2}"
        derived[f"center_nm{i}"] = f"{EV_NM} / band{i}_center"
        derived[f"fwhm_nm{i}"] = (
            f"{EV_NM} / (band{i}_center - {half}) - {EV_NM} / (band{i}_center + {half})"
        )
    reference = lmfit_reference(session, [MODELS[shape] for shape in shapes], derived)
    for i, row in enumerate(results.peaks):
        assert row.center_nm.error == pytest.approx(reference[f"center_nm{i}"].stderr, rel=0.02)
        assert row.fwhm_nm.error == pytest.approx(reference[f"fwhm_nm{i}"].stderr, rel=0.02)


def test_a_half_maximum_point_at_negative_energy_has_no_wavelength(synthetic):
    session = synthetic(gaussians(ENERGY) + noise())
    key = session.add_peak(3.0, 0.5)
    session.set_peak_value(key, FWHM, 7.0)  # one half-maximum point is at -0.5 eV
    session.set_peak_lock(key, CENTER, True)
    session.set_peak_lock(key, FWHM, True)
    session.fit()

    (row,) = session.fit_results().peaks

    assert (row.fwhm_nm.value, row.fwhm_nm.error, row.fwhm_nm.basis) == (
        None,
        None,
        Basis.UNDEFINED,
    )
    assert row.center_nm.value == pytest.approx(EV_NM / 3.0)


# Statistics of the whole fit


@pytest.mark.parametrize("axis", [AxisUnit.EV, AxisUnit.NM])
def test_the_statistics_describe_the_points_and_parameters_of_the_fit(synthetic, axis):
    session = synthetic(gaussians(ENERGY) + noise(), axis=axis)
    low, high = {AxisUnit.EV: (2.0, 6.0), AxisUnit.NM: (210.0, 620.0)}[axis]
    session.set_range(low, high)
    session.set_saturation_threshold(0.85)  # takes the top of the stronger band out
    guesses = {
        AxisUnit.EV: ROUGH,
        AxisUnit.NM: [(250.0, 0.7, 40.0), (410.0, 0.5, 80.0)],
    }[axis]
    first, _ = place(session, guesses, (G, G))
    session.set_peak_lock(first, CENTER, True)
    session.fit()
    used = session.fit_mask()
    x, y = session.x_values()[used], session.fit_y_values()[used]
    residual = session.residual_values()[used]

    statistics = session.fit_results().statistics

    n, p = len(x), 5  # two Gaussians, one center locked
    assert 0 < n < session.range_mask().sum()
    rss, tss = np.sum(residual**2), np.sum((y - y.mean()) ** 2)
    assert (statistics.point_count, statistics.free_parameter_count) == (n, p)
    assert statistics.r_squared == pytest.approx(1 - rss / tss, rel=1e-12)
    assert statistics.adjusted_r_squared == pytest.approx(
        1 - (rss / (n - p)) / (tss / (n - 1)), rel=1e-12
    )
    assert statistics.adjusted_r_squared < statistics.r_squared
    assert statistics.reduced_chi_squared == pytest.approx(rss / (n - p), rel=1e-12)
    assert statistics.x_range == (x.min(), x.max())
    assert session.fit_results().unit is axis


def test_reduced_chi_squared_is_lmfits(synthetic):
    session = synthetic(overlapping((G, G)))
    place(session, [(3.1, 0.5, 0.8), (3.9, 0.7, 0.8)], (G, G))
    session.fit()
    used = session.fit_mask()
    x, y = session.x_values()[used], session.fit_y_values()[used]
    model = GaussianModel(prefix="a_") + GaussianModel(prefix="b_")
    params = model.make_params()
    for prefix, peak in zip(("a_", "b_"), session.peaks()):
        params[f"{prefix}center"].set(value=peak.center)
        params[f"{prefix}sigma"].set(value=peak.fwhm / K)
        params[f"{prefix}amplitude"].set(value=peak.area)
    reference = model.fit(y, params, x=x)

    statistics = session.fit_results().statistics

    assert statistics.reduced_chi_squared == pytest.approx(reference.redchi, rel=1e-6)
    # The noise has a standard deviation of 0.002, and nothing else is left over.
    assert statistics.reduced_chi_squared == pytest.approx(0.002**2, rel=0.15)


# How the numbers are written in tables


@pytest.mark.parametrize(
    ("value", "error", "basis", "written"),
    [
        # The error to two significant digits, the value to the same decimal place.
        (3.001234, 0.003456, Basis.FIT, "3.0012 ± 0.0035"),
        (0.6, 0.0996, Basis.FIT, "0.60 ± 0.10"),
        (412.3456, 1.26, Basis.FIT, "412.3 ± 1.3"),
        (12345.6, 234.0, Basis.FIT, "12350 ± 230"),
        (3.001234, 0.003456, Basis.HELD_EXACT, "3.0012 ± 0.0035 †"),
        (0.00001234567, 0.0, Basis.FIT, "1.2346e-05 ± 0"),
        (3.001234, None, Basis.AT_LIMIT, "3.0012 ± — ‡"),
        (3.001234, None, Basis.NOT_ESTIMATED, "3.0012 ± — ?"),
        (3.001234, None, Basis.LOCKED, "3.0012 *"),
        (100.0, None, Basis.EXACT, "100"),
        (None, None, Basis.UNDEFINED, "—"),
    ],
)
def test_a_quantity_is_written_with_its_error_and_a_mark(value, error, basis, written):
    assert format_quantity(Quantity(value, error, basis)) == written


def test_the_table_headers_are_english_and_name_the_units(synthetic):
    gaussians_only = mixed_fit(synthetic, (G, G)).fit_results()
    assert result_headers(gaussians_only) == [
        "Peak",
        "Shape",
        "Center (eV)",
        "Center (nm)",
        "Center (cm⁻¹)",
        "Height",
        "FWHM (eV)",
        "FWHM (nm)",
        "FWHM (cm⁻¹)",
        "Area (y·eV)",
        "Area (%)",
    ]
    with_voigt = mixed_fit(synthetic, (G, V)).fit_results()
    headers = result_headers(with_voigt)
    assert headers[9] == "Lorentzian fraction"
    rows = result_rows(with_voigt)
    assert [len(row) for row in rows] == [len(headers)] * 2
    assert [row[:2] for row in rows] == [["1", "Gaussian"], ["2", "Voigt"]]
    assert rows[0][9] == ""  # a Gaussian has no Lorentzian fraction

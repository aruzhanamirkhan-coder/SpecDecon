"""The fitted background: a power law or an exponential through the anchors' places."""

import json
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from scipy.optimize import curve_fit

from specdecon.core import (
    Action,
    AnalysisSession,
    AxisUnit,
    BackgroundModel,
    BackgroundParameter,
    BaselineInterpolation,
    InputError,
    InputErrorReason,
    ProjectError,
    ProjectErrorReason,
    TemplateError,
    TemplateErrorReason,
    read_template,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"
A, N = BackgroundParameter.A, BackgroundParameter.N
E0, C = BackgroundParameter.E0, BackgroundParameter.C
POWER_LAW, EXPONENTIAL = BackgroundModel.POWER_LAW, BackgroundModel.EXPONENTIAL

# What the synthetic fixture writes: 800 down to 200 nm.
WAVELENGTH = np.arange(800.0, 199.0, -1.0)
NOISE = 0.001
# Where a made-up spectrum is background alone, as a user would mark it.
ANCHORS_NM = (200.0, 210.0, 230.0, 260.0, 300.0, 380.0, 500.0, 650.0, 800.0)

# A Rayleigh-like law that is 1 at 200 nm: a = 200 ** 4.
TRUE_A, TRUE_N = 1.6e9, 4.0


def noise(seed=7, size=NOISE):
    return np.random.default_rng(seed).normal(0.0, size, len(WAVELENGTH))


def power_law(wavelength_nm, a=TRUE_A, n=TRUE_N, c=0.0):
    return a * np.asarray(wavelength_nm, dtype=float) ** -n + c


def at(wavelengths_nm, values):
    """The made-up values at these wavelengths, which are whole nm."""
    return np.array([values[WAVELENGTH == nm][0] for nm in wavelengths_nm])


def with_anchors(session, wavelengths_nm=ANCHORS_NM):
    for nm in wavelengths_nm:
        session.add_anchor(nm, 0.0)  # snapped
    return session


@pytest.fixture
def made_up(synthetic):
    """A session on made-up absorbance, on the nm axis, without anchors."""

    def open_session(absorbance):
        return synthetic(absorbance, axis=AxisUnit.NM)

    return open_session


def test_a_power_law_in_noise_is_recovered(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH) + noise()))

    fit = session.fit_background(POWER_LAW)

    assert fit.value_of(N) == pytest.approx(TRUE_N, abs=0.02)
    assert fit.value_of(A) == pytest.approx(TRUE_A, rel=0.1)
    assert [each.parameter for each in fit.parameters] == [A, N]
    assert fit.point_count == len(ANCHORS_NM)
    # Fitting only looks: the baseline is still the manual one, and nothing changed.
    assert session.background_baseline is None


def test_values_and_errors_are_those_of_an_ordinary_least_squares_fit(made_up):
    """Against scipy's own fit of the same points, which knows nothing of SpecDecon."""
    values = power_law(WAVELENGTH) + noise()
    session = with_anchors(made_up(values))
    expected, covariance = curve_fit(
        lambda nm, a, n: a * nm**-n,
        np.array(ANCHORS_NM),
        at(ANCHORS_NM, np.round(values, 6)),  # as the file holds them
        p0=(TRUE_A, TRUE_N),
        x_scale=(TRUE_A, 1.0),
        method="trf",
        jac="3-point",
        ftol=1e-15,
        xtol=1e-15,
        gtol=1e-15,
    )

    fit = session.fit_background(POWER_LAW)

    assert [fit.value_of(A), fit.value_of(N)] == pytest.approx(list(expected), rel=1e-5)
    errors = np.sqrt(np.diag(covariance))
    assert [fit.error_of(A), fit.error_of(N)] == pytest.approx(list(errors), rel=1e-2)


# The exponential on the energy axis, and the constant

TRUE_E0 = 0.8  # eV
EXP_A = np.exp(-1239.84193 / 200.0 / TRUE_E0)  # so that the rise is 1 at 200 nm


def exponential(wavelength_nm, a=EXP_A, e0=TRUE_E0, c=0.0):
    return a * np.exp(1239.84193 / np.asarray(wavelength_nm, dtype=float) / e0) + c


def test_an_exponential_in_energy_in_noise_is_recovered(made_up):
    session = with_anchors(made_up(exponential(WAVELENGTH) + noise()))

    fit = session.fit_background(EXPONENTIAL)

    assert [each.parameter for each in fit.parameters] == [A, E0]
    assert fit.value_of(E0) == pytest.approx(TRUE_E0, abs=0.01)
    assert fit.value_of(A) == pytest.approx(EXP_A, rel=0.1)
    assert 0 < fit.error_of(E0) < 0.01


@pytest.mark.parametrize(
    ("model", "law", "shape", "true_shape", "true_a"),
    [
        (POWER_LAW, power_law, N, TRUE_N, TRUE_A),
        (EXPONENTIAL, exponential, E0, TRUE_E0, EXP_A),
    ],
    ids=["power law", "exponential"],
)
def test_a_constant_can_be_part_of_the_background(made_up, model, law, shape, true_shape, true_a):
    session = with_anchors(made_up(law(WAVELENGTH, c=0.05) + noise()))

    fit = session.fit_background(model, constant=True)

    assert [each.parameter for each in fit.parameters] == [A, shape, C]
    assert fit.value_of(C) == pytest.approx(0.05, abs=0.002)
    assert fit.value_of(shape) == pytest.approx(true_shape, rel=0.02)
    assert fit.value_of(A) == pytest.approx(true_a, rel=0.2)
    for each in fit.parameters:
        assert each.error > 0
    # Without the constant the same points are described worse: the shape comes out off.
    without = session.fit_background(model)
    assert abs(without.value_of(shape) - true_shape) > 5 * abs(fit.value_of(shape) - true_shape)


@pytest.mark.parametrize("exponent", [0.7, 1.0, 2.5, 6.0, 12.0])
def test_the_exponent_has_no_bounds_but_to_be_positive(made_up, exponent):
    law = power_law(WAVELENGTH, a=200.0**exponent, n=exponent)
    session = with_anchors(made_up(law))

    fit = session.fit_background(POWER_LAW)

    assert fit.value_of(N) == pytest.approx(exponent, abs=1e-3)


def test_the_fit_is_to_the_spectrum_at_the_anchors_x_not_to_their_heights(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH) + noise()))
    snapped = session.fit_background(POWER_LAW)
    session.set_snap_to_spectrum(False)
    for anchor in session.anchors():
        session.move_anchor(anchor.id, anchor.x, 7.5)  # far above the spectrum

    assert session.fit_background(POWER_LAW) == snapped


def test_the_fit_is_the_same_on_every_axis(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH) + noise()))
    on_nm = session.fit_background(POWER_LAW)

    session.set_axis(AxisUnit.EV)

    assert session.fit_background(POWER_LAW) == on_nm


@pytest.mark.parametrize(
    ("model", "constant", "needed"),
    [(POWER_LAW, False, 3), (POWER_LAW, True, 4), (EXPONENTIAL, False, 3), (EXPONENTIAL, True, 4)],
)
def test_one_more_anchor_than_there_are_parameters_is_needed(made_up, model, constant, needed):
    law = power_law if model is POWER_LAW else exponential
    session = made_up(law(WAVELENGTH, c=0.05))
    with_anchors(session, (200.0, 300.0, 800.0, 250.0)[: needed - 1])

    with pytest.raises(InputError) as refused:
        session.fit_background(model, constant)

    assert refused.value.reason is InputErrorReason.BACKGROUND_TOO_FEW_ANCHORS
    assert refused.value.details == {"needed": needed, "found": needed - 1}
    with_anchors(session, (200.0, 300.0, 800.0, 250.0)[needed - 1 : needed])
    session.fit_background(model, constant)  # now it can


@pytest.mark.parametrize("constant", [False, True])
@pytest.mark.parametrize("model", [POWER_LAW, EXPONENTIAL])
@pytest.mark.parametrize(
    "absorbance",
    [
        np.full(len(WAVELENGTH), 0.2),  # level
        0.0005 * (WAVELENGTH - 150.0),  # falling towards short wavelengths
    ],
    ids=["level", "falling"],
)
def test_points_that_do_not_rise_towards_short_wavelengths_are_refused(
    made_up, model, constant, absorbance
):
    session = with_anchors(made_up(absorbance))

    with pytest.raises(InputError) as refused:
        session.fit_background(model, constant)

    assert refused.value.reason is InputErrorReason.BACKGROUND_NOT_RISING


@pytest.mark.parametrize(
    ("constant", "level"),
    # Without c, a level of 0.2 would itself be something to fit.
    [(False, 0.0), (True, 0.0), (True, 0.2)],
)
@pytest.mark.parametrize("model", [POWER_LAW, EXPONENTIAL])
def test_a_rise_that_only_one_anchor_sees_is_refused(made_up, model, constant, level):
    absorbance = np.where(WAVELENGTH <= 200.0, level + 1.0, level)  # a jump at the end
    session = with_anchors(made_up(absorbance), (200.0, 300.0, 400.0, 600.0, 800.0))

    with pytest.raises(InputError) as refused:
        session.fit_background(model, constant)

    assert refused.value.reason is InputErrorReason.BACKGROUND_NOT_DETERMINED


def test_an_anchor_where_the_y_formula_has_no_value_is_refused(made_up):
    session = made_up(power_law(WAVELENGTH))
    session.set_y_formula("A*sqrt(λ - 250)/sqrt(λ - 250)")  # none at 250 nm and below
    session.set_snap_to_spectrum(False)
    for nm in (220.0, 400.0, 800.0):
        session.add_anchor(nm, 0.1)

    with pytest.raises(InputError) as refused:
        session.fit_background(POWER_LAW)

    assert refused.value.reason is InputErrorReason.BACKGROUND_NO_Y


# Using it as the baseline

BAND_NM, BAND_HEIGHT = 400.0, 0.4


def band(wavelength_nm):
    return BAND_HEIGHT * np.exp(-(((np.asarray(wavelength_nm) - BAND_NM) / 25.0) ** 2))


# Anchors where the band is nothing.
BESIDE_THE_BAND = (200.0, 210.0, 230.0, 260.0, 300.0, 500.0, 650.0, 800.0)


@pytest.fixture
def with_a_band(made_up):
    """A band on a power law, exact, with anchors beside the band."""
    return with_anchors(made_up(power_law(WAVELENGTH) + band(WAVELENGTH)), BESIDE_THE_BAND)


def on_wavelengths(session, values):
    """values (in the order of x_values) at the file's whole nm, ascending."""
    assert session.spectrum.wavelength_nm.tolist() == WAVELENGTH[::-1].tolist()
    return values


def test_as_the_baseline_it_is_what_subtract_takes_away(with_a_band):
    session = with_a_band

    session.use_background(POWER_LAW)
    session.subtract_baseline()

    nm = session.spectrum.wavelength_nm
    # The band alone is left, and the baseline is the law: the file holds six decimals.
    np.testing.assert_allclose(session.subtraction.baseline, power_law(nm), atol=1e-5)
    np.testing.assert_allclose(session.subtraction.subtracted, band(nm), atol=1e-5)
    used = session.background_baseline
    assert (used.model, used.constant) == (POWER_LAW, False)
    assert used.fit == session.fit_background(POWER_LAW)
    np.testing.assert_array_equal(session.baseline_values(), session.subtraction.baseline)


def test_using_it_discards_the_subtraction_of_the_manual_baseline(with_a_band):
    session = with_a_band
    session.subtract_baseline()

    session.use_background(POWER_LAW)

    assert session.subtraction is None


def test_undo_brings_the_manual_baseline_back(with_a_band):
    session = with_a_band
    session.subtract_baseline()
    manual = session.subtraction
    manual_values = session.baseline_values().tobytes()
    session.use_background(POWER_LAW)
    used = session.background_baseline

    assert session.undo_action is Action.USE_BACKGROUND
    session.undo()

    assert session.background_baseline is None
    assert session.subtraction is manual
    assert session.baseline_values().tobytes() == manual_values
    session.redo()
    assert session.background_baseline == used and session.subtraction is None


def test_the_user_can_go_back_to_the_manual_baseline_later(with_a_band):
    session = with_a_band
    manual = session.baseline_values().tobytes()
    anchors = session.anchors()
    session.use_background(POWER_LAW)
    session.subtract_baseline()

    session.use_manual_baseline()

    assert session.background_baseline is None and session.subtraction is None
    assert session.anchors() == anchors  # they were never touched
    assert session.baseline_values().tobytes() == manual
    assert session.undo_action is Action.USE_MANUAL_BASELINE


def test_using_what_is_in_use_already_changes_nothing(with_a_band):
    session = with_a_band
    session.use_background(POWER_LAW)
    subtraction = session.subtract_baseline()

    session.use_background(POWER_LAW)

    assert session.subtraction is subtraction
    assert session.undo_action is Action.SUBTRACT
    session.use_manual_baseline()
    session.undo()
    session.redo()
    session.use_manual_baseline()
    assert session.undo_action is Action.USE_MANUAL_BASELINE and session.redo_action is None


def test_a_background_that_cannot_be_fitted_is_not_used(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH)), (200.0, 800.0))
    session.subtract_baseline()
    before = session.subtraction

    with pytest.raises(InputError):
        session.use_background(POWER_LAW)

    assert session.background_baseline is None and session.subtraction is before
    assert session.undo_action is Action.SUBTRACT


def test_it_follows_the_anchors_as_the_manual_baseline_does(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH) + noise()))
    session.use_background(POWER_LAW)
    first = session.background_baseline.fit
    session.subtract_baseline()

    extra = session.add_anchor(280.0, 0.0)

    assert session.subtraction is None  # as after any change to the anchors
    assert session.background_baseline.fit == session.fit_background(POWER_LAW) != first
    session.move_anchor(extra, 340.0, 0.0)
    assert session.background_baseline.fit == session.fit_background(POWER_LAW)
    session.delete_anchor(extra)
    assert session.background_baseline.fit == first
    np.testing.assert_array_equal(
        session.baseline_values(), first.at_energy(1239.84193 / session.spectrum.wavelength_nm)
    )


def test_too_few_anchors_leave_it_chosen_but_without_a_curve(made_up):
    """A drag may pass through anchors it cannot be fitted to: the choice stays."""
    session = with_anchors(made_up(power_law(WAVELENGTH)), (200.0, 300.0, 800.0))
    session.use_background(POWER_LAW)

    session.delete_anchor(session.anchors()[0].id)

    assert session.background_baseline.model is POWER_LAW
    assert session.background_baseline.fit is None
    assert session.baseline_values() is None and session.baseline_curve() is None
    with pytest.raises(InputError) as refused:
        session.subtract_baseline()
    assert refused.value.reason is InputErrorReason.BACKGROUND_TOO_FEW_ANCHORS
    session.add_anchor(250.0, 0.0)
    assert session.background_baseline.fit is not None
    session.subtract_baseline()


def test_the_interpolation_does_not_touch_a_background(with_a_band):
    session = with_a_band
    session.use_background(POWER_LAW)
    subtraction = session.subtract_baseline()

    session.set_baseline_interpolation(BaselineInterpolation.LINE)

    assert session.subtraction is subtraction
    session.use_manual_baseline()
    assert session.baseline_interpolation is BaselineInterpolation.LINE


def test_it_is_defined_over_the_whole_range_so_nothing_is_held_level(made_up):
    session = with_anchors(made_up(power_law(WAVELENGTH) + noise()), (260.0, 300.0, 500.0, 650.0))
    assert len(session.uncovered_baseline_ends()) == 2  # the manual one is held at both

    session.use_background(POWER_LAW)

    assert session.uncovered_baseline_ends() == []
    drawing = session.baseline_drawing()
    assert drawing.held == ()
    x, y = drawing.joined
    assert (x.min(), x.max()) == (200.0, 800.0)
    np.testing.assert_array_equal(y, session.baseline_values())
    # It goes on rising beyond the last anchor, at 260 nm.
    assert y[x == 200.0] > 2 * y[x == 260.0]
    session.use_manual_baseline()
    assert len(session.uncovered_baseline_ends()) == 2


def test_the_curve_to_compare_with_covers_the_data(with_a_band):
    session = with_a_band
    manual = session.baseline_values().tobytes()
    fit = session.fit_background(POWER_LAW)

    x, y = session.background_curve(fit)

    np.testing.assert_array_equal(x, session.x_values())
    np.testing.assert_allclose(y, power_law(x), atol=1e-5)
    assert session.baseline_values().tobytes() == manual


def test_a_background_that_runs_above_the_spectrum_is_warned_about(made_up):
    dip = -0.05 * np.exp(-(((WAVELENGTH - 400.0) / 25.0) ** 2))
    session = with_anchors(made_up(power_law(WAVELENGTH) + dip), BESIDE_THE_BAND)
    session.use_background(POWER_LAW)
    session.subtract_baseline()

    ((low, high),) = session.baseline_above_regions()

    assert 350 < low < 400 < high < 450


@pytest.mark.parametrize(
    "change",
    [lambda s: s.set_y_formula("2*A"), lambda s: s.load(s.spectrum_path)],
    ids=["another Y formula", "another file"],
)
def test_it_goes_with_the_anchors_when_they_are_removed(with_a_band, tmp_path, change):
    session = with_a_band
    session.spectrum_path = tmp_path / "synthetic"
    session.use_background(POWER_LAW)

    change(session)

    assert session.anchors() == [] and session.background_baseline is None


def test_a_lamp_step_correction_fits_it_to_the_corrected_data(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.02 gl"))
    for energy in (1.55, 2.3, 4.1, 5.85, 6.0, 6.2):
        session.add_anchor(energy, 0.0)
    session.use_background(EXPONENTIAL)
    measured = session.background_baseline.fit
    session.subtract_baseline()

    session.correct_lamp_step()

    corrected = session.background_baseline.fit
    assert corrected == session.fit_background(EXPONENTIAL) != measured
    np.testing.assert_array_equal(
        session.subtraction.subtracted, session.y_values() - session.baseline_values()
    )
    session.undo()
    assert session.background_baseline.fit == measured


# The project file

POINTS_01 = (2.3, 2.45, 4.0)  # eV, on Synthetic A 0.1 gl, where the exponential fits


@pytest.fixture
def anchored(perkinelmer_file):
    """A made-up spectrum with three anchors on it, on the energy axis."""
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.1 gl"))
    session.set_range(2.3, 4.0)
    for energy in POINTS_01:
        session.add_anchor(energy, 0.0)
    return session


def reopened(session, path):
    session.save_project(path)
    fresh = AnalysisSession()
    fresh.open_project(path)
    return fresh


def rewritten(path, change):
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


@pytest.mark.parametrize("constant", [False, True])
def test_a_background_baseline_is_saved_and_restored_exactly(tmp_path, perkinelmer_file, constant):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.1 gl"))
    for energy in (1.55, 2.0, 2.4, 4.1, 6.0, 6.2):
        session.add_anchor(energy, 0.0)
    session.use_background(EXPONENTIAL, constant)
    session.subtract_baseline()
    for x, height in ((3.0, 0.3), (3.7, 0.5)):
        session.add_peak(x, height)
    session.fit()

    fresh = reopened(session, tmp_path / "work.specdecon")

    assert fresh.background_baseline == session.background_baseline
    assert fresh.subtraction.baseline.tobytes() == session.subtraction.baseline.tobytes()
    assert fresh.subtraction.subtracted.tobytes() == session.subtraction.subtracted.tobytes()
    assert fresh.fit_result == session.fit_result
    assert not fresh.has_unsaved_changes
    # The manual baseline is still there to go back to.
    fresh.use_manual_baseline()
    session.use_manual_baseline()
    assert fresh.baseline_values().tobytes() == session.baseline_values().tobytes()


def test_a_project_is_format_5_only_while_a_background_is_the_baseline(tmp_path, anchored):
    def version():
        return json.loads(anchored.project_data())["version"]

    assert version() == 1
    anchored.fit_background(EXPONENTIAL)  # looking is not using
    assert version() == 1

    anchored.use_background(EXPONENTIAL)
    assert version() == 5

    anchored.use_manual_baseline()
    assert version() == 1
    assert "background" not in json.loads(anchored.project_data())["baseline"]


def test_choosing_the_baseline_is_a_change_to_save(tmp_path, anchored):
    session = reopened(anchored, tmp_path / "work.specdecon")
    session.use_background(EXPONENTIAL)
    assert session.has_unsaved_changes

    session.save_project(tmp_path / "work.specdecon")
    session.use_manual_baseline()
    assert session.has_unsaved_changes
    session.undo()
    assert not session.has_unsaved_changes


def test_a_background_without_a_curve_is_saved_too(tmp_path, anchored):
    anchored.use_background(EXPONENTIAL)
    anchored.delete_anchor(anchored.anchors()[0].id)

    fresh = reopened(anchored, tmp_path / "work.specdecon")

    assert fresh.background_baseline == anchored.background_baseline
    assert fresh.background_baseline.fit is None and fresh.baseline_values() is None


@pytest.mark.parametrize(
    "change",
    [
        lambda fit: fit["parameters"][0].__setitem__(1, fit["parameters"][0][1] * 1.01),
        lambda fit: fit["parameters"][1].__setitem__(1, fit["parameters"][1][1] * 1.01),
        lambda fit: fit["parameters"][1].__setitem__(2, 123.0),
        lambda fit: fit.__setitem__("point_count", 9),
    ],
    ids=["a", "E0", "an error", "the point count"],
)
def test_saved_numbers_that_do_not_belong_to_the_data_are_not_shown(tmp_path, anchored, change):
    anchored.use_background(EXPONENTIAL)
    anchored.subtract_baseline()
    path = tmp_path / "work.specdecon"
    anchored.save_project(path)

    fresh = AnalysisSession()
    fresh.open_project(rewritten(path, lambda d: change(d["baseline"]["background"]["fit"])))

    assert fresh.background_baseline == anchored.background_baseline  # fitted again
    assert fresh.subtraction.baseline.tobytes() == anchored.subtraction.baseline.tobytes()


def background_of(document):
    return document["baseline"]["background"]


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.__setitem__("version", 4),  # a format without backgrounds
        lambda d: background_of(d).__setitem__("model", "polynomial"),
        lambda d: background_of(d).__setitem__("constant", 1),
        lambda d: background_of(d).pop("fit"),
        lambda d: background_of(d).__setitem__("constant", True),  # no c is stored
        lambda d: background_of(d)["fit"]["parameters"][0].__setitem__(1, -1.0),
        lambda d: background_of(d)["fit"]["parameters"][1].__setitem__(1, 0.0),
        lambda d: background_of(d)["fit"]["parameters"][1].__setitem__(1, "0.8"),
        lambda d: background_of(d)["fit"]["parameters"].pop(),
        lambda d: d["baseline"].__setitem__(  # subtracted, but nothing to fit to
            "anchors", d["baseline"]["anchors"][:2]
        ),
    ],
)
def test_a_damaged_background_entry_is_refused(tmp_path, anchored, change):
    anchored.use_background(EXPONENTIAL)
    anchored.subtract_baseline()
    path = tmp_path / "work.specdecon"
    anchored.save_project(path)

    with pytest.raises(ProjectError) as refused:
        AnalysisSession().open_project(rewritten(path, change))

    assert refused.value.reason is ProjectErrorReason.DAMAGED


# Templates: which background it is goes with them, never its numbers


def template_of(session, tmp_path):
    path = tmp_path / "background.specdecon-template"
    session.save_template(path)
    return read_template(path)


@pytest.fixture
def decomposed(perkinelmer_file):
    """A background baseline and a peak on Synthetic A 0.02 gl."""
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.02 gl"))
    for energy in (1.55, 2.0, 2.4, 4.1, 6.0, 6.2):
        session.add_anchor(energy, 0.0)
    session.use_background(EXPONENTIAL)
    session.subtract_baseline()
    session.add_peak(3.6, 0.2)
    return session


def other_spectrum(perkinelmer_file, name="Synthetic A 0.05 gl"):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    return session


def test_a_template_gives_every_spectrum_its_own_background(
    tmp_path, perkinelmer_file, decomposed
):
    template = template_of(decomposed, tmp_path)
    target = other_spectrum(perkinelmer_file)

    target.apply_template(template)

    used = target.background_baseline
    assert (used.model, used.constant) == (EXPONENTIAL, False)
    assert used.fit == target.fit_background(EXPONENTIAL) != decomposed.background_baseline.fit
    np.testing.assert_array_equal(target.subtraction.baseline, target.baseline_values())
    target.undo()
    assert target.background_baseline is None and target.anchors() == []


def test_a_template_is_format_4_only_with_a_background(tmp_path, decomposed):
    def document():
        path = tmp_path / "now.specdecon-template"
        decomposed.save_template(path)
        return json.loads(path.read_text(encoding="utf-8"))

    with_it = document()
    assert with_it["version"] == 4
    assert with_it["baseline"]["background"] == {"model": "exponential", "constant": False}

    decomposed.use_manual_baseline()

    without = document()
    assert without["version"] == 1 and "background" not in without["baseline"]


def test_a_template_with_a_manual_baseline_replaces_a_background(
    tmp_path, perkinelmer_file, decomposed
):
    decomposed.use_manual_baseline()
    decomposed.subtract_baseline()
    template = template_of(decomposed, tmp_path)
    decomposed.use_background(EXPONENTIAL)
    decomposed.subtract_baseline()

    decomposed.apply_template(template)

    assert decomposed.background_baseline is None
    np.testing.assert_array_equal(
        decomposed.subtraction.baseline, decomposed.baseline_values()
    )


def test_applying_its_own_template_again_is_no_step(tmp_path, decomposed):
    template = template_of(decomposed, tmp_path)
    used, subtraction = decomposed.background_baseline, decomposed.subtraction
    decomposed.apply_template(template)  # numbers the peaks: that is a change
    assert decomposed.background_baseline is used
    assert decomposed.subtraction is subtraction
    decomposed.add_peak(2.5, 0.1)

    decomposed.apply_template(template)
    decomposed.apply_template(template)

    assert decomposed.background_baseline is used
    assert decomposed.subtraction is subtraction
    decomposed.undo()  # the second one was no step: this takes back the first
    assert len(decomposed.peaks()) == 2


def test_a_template_with_another_background_replaces_the_one_in_use(tmp_path, decomposed):
    template = template_of(decomposed, tmp_path)
    decomposed.use_background(POWER_LAW)
    decomposed.subtract_baseline()
    power = decomposed.subtraction

    decomposed.apply_template(template)

    assert decomposed.background_baseline.model is EXPONENTIAL
    assert decomposed.subtraction is not power
    np.testing.assert_array_equal(
        decomposed.subtraction.baseline, decomposed.baseline_values()
    )


def test_a_kept_baseline_stays_background_or_manual(tmp_path, perkinelmer_file, decomposed):
    template = template_of(decomposed, tmp_path)
    manual = other_spectrum(perkinelmer_file)
    for energy in (1.6, 3.0):
        manual.add_anchor(energy, 0.0)
    manual.apply_template(template, keep_baseline=True)
    assert manual.background_baseline is None and len(manual.anchors()) == 2

    decomposed.use_manual_baseline()
    plain = template_of(decomposed, tmp_path)
    own = other_spectrum(perkinelmer_file)
    for energy in (1.55, 2.0, 6.0, 6.2):
        own.add_anchor(energy, 0.0)
    own.use_background(EXPONENTIAL)
    used = own.background_baseline
    own.apply_template(plain, keep_baseline=True)
    assert own.background_baseline == used


def test_a_kept_background_follows_a_lamp_step_correction(tmp_path, perkinelmer_file, decomposed):
    decomposed.correct_lamp_step()  # so that the template asks for it
    template = template_of(decomposed, tmp_path)
    own = other_spectrum(perkinelmer_file, "Synthetic A 0.02 gl")
    for energy in (1.55, 2.0, 4.1, 6.0, 6.2):
        own.add_anchor(energy, 0.0)
    own.use_background(EXPONENTIAL)
    own.subtract_baseline()

    own.apply_template(template, keep_baseline=True)

    assert own.lamp_correction is not None
    assert own.background_baseline.fit == own.fit_background(EXPONENTIAL)
    np.testing.assert_array_equal(
        own.subtraction.subtracted, own.y_values() - own.baseline_values()
    )


def test_a_spectrum_the_background_cannot_be_fitted_to_is_refused(tmp_path, made_up, decomposed):
    template = template_of(decomposed, tmp_path)
    level = made_up(np.full(len(WAVELENGTH), 0.2))
    level.set_axis(AxisUnit.EV)
    before = level.project_data()

    with pytest.raises(TemplateError) as refused:
        level.apply_template(template)

    assert refused.value.reason is TemplateErrorReason.BACKGROUND_NOT_FITTED
    assert level.project_data() == before


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.__setitem__("version", 3),  # a format without backgrounds
        lambda d: d["baseline"]["background"].__setitem__("model", "polynomial"),
        lambda d: d["baseline"]["background"].pop("constant"),
        lambda d: d["baseline"].__setitem__("anchor_energies_ev", []),
    ],
)
def test_a_damaged_background_in_a_template_is_refused(tmp_path, decomposed, change):
    path = tmp_path / "background.specdecon-template"
    decomposed.save_template(path)

    with pytest.raises(TemplateError) as refused:
        read_template(rewritten(path, change))

    assert refused.value.reason is TemplateErrorReason.DAMAGED


def test_a_template_without_anchors_says_nothing_of_a_background(tmp_path, decomposed):
    for anchor in decomposed.anchors():
        decomposed.delete_anchor(anchor.id)

    template = template_of(decomposed, tmp_path)

    assert template.background is None


# The Excel workbook

# Wavelength (nm): absorbance, copied from the text of Synthetic A 0.02 gl.
A_0_02 = {800: 0.050342, 540: 0.055245, 302: 0.132258, 212: 0.834001, 200: 1.207854}


@pytest.fixture
def exported(tmp_path):
    def export(session):
        path = tmp_path / "results.xlsx"
        session.export_excel(path)
        return openpyxl.load_workbook(path)["Info"]

    return export


def named_rows(sheet):
    return {
        row[0].value: tuple(cell.value for cell in row[1:])
        for row in sheet.iter_rows()
        if row[0].value is not None
    }


def texts(sheet):
    return " ".join(
        str(value) for row in sheet.iter_rows(values_only=True) for value in row if value is not None
    )


@pytest.fixture
def on_0_02(perkinelmer_file):
    session = AnalysisSession()
    session.load(perkinelmer_file("Synthetic A 0.02 gl"))
    for nm in A_0_02:
        session.add_anchor(1239.84193 / nm, 0.0)
    session.set_snap_to_spectrum(False)
    lowest = session.anchors()[0]
    session.move_anchor(lowest.id, lowest.x, 0.5)  # a height the fit does not use
    session.add_peak(3.6, 0.2)
    return session


@pytest.mark.parametrize(
    ("model", "constant", "formula", "units"),
    [
        (POWER_LAW, False, "power law: y = a·λ^(−n), λ in nm", {"a": "y·nm^n", "n": None}),
        (EXPONENTIAL, False, "exponential: y = a·exp(E/E0), E in eV", {"a": "y", "E0": "eV"}),
        (
            EXPONENTIAL,
            True,
            "exponential: y = a·exp(E/E0) + c, E in eV",
            {"a": "y", "E0": "eV", "c": "y"},
        ),
    ],
)
def test_the_info_sheet_states_the_background_and_its_values(
    on_0_02, exported, model, constant, formula, units
):
    session = on_0_02
    session.use_background(model, constant)
    session.subtract_baseline()
    fit = session.background_baseline.fit

    sheet = exported(session)

    rows = named_rows(sheet)
    assert rows["Baseline"][0] == f"fitted background, {formula}"
    assert rows["Background fitted to"][0] == (
        "the spectrum at the x of 5 anchors (unweighted least squares)"
    )
    for name, parameter in zip(units, fit.parameters, strict=True):
        # A workbook keeps 16 digits.
        assert rows[f"Background {name}"][:2] == (
            pytest.approx(parameter.value, rel=1e-12), units[name]
        )
        assert rows[f"Background {name}, standard error"][:2] == (
            pytest.approx(parameter.error, rel=1e-12), units[name]
        )
    # What a manual baseline is made by does not apply.
    assert "Baseline interpolation" not in rows and "Snap to spectrum" not in rows
    assert "stays level" not in texts(sheet)
    assert "anchors' own heights are not used" in texts(sheet)
    # The points listed are those the background was fitted to: the spectrum itself.
    cells = list(sheet.iter_rows(values_only=True))
    first = next(i for i, row in enumerate(cells) if row[0] == "Background point")
    assert cells[first][4] == "y of the spectrum"
    listed = {round(row[2]): row[4] for row in cells[first + 1 : first + 6]}
    assert listed == pytest.approx(A_0_02)


def test_a_manual_baseline_is_described_as_before(on_0_02, exported):
    session = on_0_02
    session.use_background(POWER_LAW)
    session.use_manual_baseline()
    session.subtract_baseline()

    sheet = exported(session)

    rows = named_rows(sheet)
    assert rows["Baseline interpolation"][0] == "Spline"
    assert "Baseline" not in rows and "Background a" not in rows
    assert "stays level" in texts(sheet) and "Baseline anchor" in rows


def test_a_background_that_was_not_subtracted_is_not_named(on_0_02, exported):
    on_0_02.use_background(POWER_LAW)  # it shaped none of the numbers

    rows = named_rows(exported(on_0_02))

    assert rows["Baseline subtracted"][0] == "no"
    assert "Baseline" not in rows and "Background a" not in rows
    assert "Background point" not in rows


# Files saved by this version


def test_a_project_with_a_background_saved_on_a_mac_goes_on_opening():
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-5.specdecon")

    fit = session.background_baseline.fit
    assert (fit.model, fit.constant, fit.point_count) == (EXPONENTIAL, True, 7)
    assert [fit.value_of(A), fit.value_of(E0), fit.value_of(C)] == pytest.approx(
        [0.00132120, 0.911305, 0.0366042], rel=1e-5
    )
    assert [fit.error_of(A), fit.error_of(E0), fit.error_of(C)] == pytest.approx(
        [0.00058223, 0.059354, 0.012156], rel=1e-4
    )
    assert len(session.anchors()) == 7 and session.subtraction is not None
    # At 200 nm, the first point: a·exp(E/E0) + c from the numbers above.
    at_200 = 0.00132120 * np.exp(1239.84193 / 200 / 0.911305) + 0.0366042
    assert session.subtraction.baseline[0] == pytest.approx(at_200, rel=1e-4)
    assert session.fit_result is not None and not session.fit_not_restored
    assert session.fit_result.r_squared == pytest.approx(0.99423, abs=1e-5)


def test_a_template_with_a_background_saved_by_this_version_goes_on_opening(perkinelmer_file):
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    template = read_template(FIXTURES / "templates" / "version-4.specdecon-template")
    session = other_spectrum(perkinelmer_file)

    session.apply_template(template)

    assert template.background == (EXPONENTIAL, True)
    assert session.background_baseline.fit.point_count == 7
    assert session.subtraction is not None and len(session.peaks()) == 4

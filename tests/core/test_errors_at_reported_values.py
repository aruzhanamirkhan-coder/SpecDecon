"""Standard errors belong to the values that are reported.

They are the covariance s^2 (J^T J)^-1 at those values, with whatever ended at a limit
held fixed: J holds the derivatives of the sum of peaks by the other fitted values and
s^2 = RSS / (points - those values).
"""

from dataclasses import replace

import numpy as np
import pytest
from lmfit import Model

from specdecon.core import AnalysisSession, Basis, PeakParameter, PeakShape
from specdecon.core.fitting import fit_peaks
from specdecon.core.peaks import PROFILES, sum_of_peaks

CENTER, HEIGHT, FWHM = PeakParameter.CENTER, PeakParameter.HEIGHT, PeakParameter.FWHM
FRACTION = PeakParameter.LORENTZIAN_FRACTION
ENERGY = 1239.84193 / np.arange(800.0, 199.0, -1.0)


def three_voigts(path):
    """A case whose weak outer peaks end at limits."""
    session = AnalysisSession()
    session.load(path)
    session.set_saturation_threshold(9.9)
    session.set_range(2.2, 5.0)
    for x in (2.25, 4.95):
        session.add_anchor(x, 0)
    session.subtract_baseline()
    for center in (2.6, 3.3, 4.2):
        session.set_peak_shape(session.add_peak(center, 0), PeakShape.VOIGT)
    return session


def with_a_spike(perkinelmer_file, tmp_path, wavelength=262.0, size=0.4):
    """The B spectrum with one point raised, as an instrument's glitch does: a peak can
    be fitted so narrow that it falls between two data points."""
    lines = perkinelmer_file("Synthetic B 0.05 gl").read_bytes().splitlines(keepends=True)
    start = lines.index(b"#DATA\r\n") + 1
    for at, line in enumerate(lines[start:], start=start):
        x, y = (float(each.replace(b",", b".")) for each in line.split())
        y += size if x == wavelength else 0.0
        lines[at] = f"{x:.6f}\t{y:.6f}\r\n".replace(".", ",").encode()
    path = tmp_path / "spiked"
    path.write_bytes(b"".join(lines))
    return path


def errors_from_scratch(x, y, peaks, held):
    """The definition, computed from the peaks alone: {key: standard error}."""
    free = [
        (peak.id, name)
        for peak in peaks
        for name in peak.parameters
        if name not in peak.locked and (peak.id, name) not in held
    ]
    by_id = {peak.id: peak for peak in peaks}
    columns = []
    for key_id, name in free:
        value = by_id[key_id].value_of(name)
        step = 1e-6 * max(abs(value), 1e-3)
        sides = [
            sum_of_peaks(
                list((by_id | {key_id: replace(by_id[key_id], **{name.value: value + d})}).values()),
                x,
            )
            for d in (step, -step)
        ]
        columns.append((sides[0] - sides[1]) / (2 * step))
    jacobian = np.array(columns).T
    residual = y - sum_of_peaks(peaks, x)
    variance = residual @ residual / (len(x) - len(free))
    lengths = np.linalg.norm(jacobian, axis=0)
    inverse = np.linalg.pinv(jacobian / lengths)
    covariance = variance * (inverse @ inverse.T) / np.outer(lengths, lengths)
    return dict(zip(free, np.sqrt(np.diag(covariance))))


def test_errors_next_to_values_at_limits_are_those_at_the_reported_values(perkinelmer_file):
    session = three_voigts(perkinelmer_file("Synthetic B 0.05 gl"))

    result = session.fit()

    assert result.warnings
    used = session.fit_mask()
    expected = errors_from_scratch(
        session.x_values()[used],
        session.fit_y_values()[used],
        session.peaks(),
        result.held_at_limit,
    )
    for key, error in result.standard_errors.items():
        if key in result.held_at_limit:
            assert error is None, key
        else:
            assert error == pytest.approx(expected[key], rel=1e-4), key


def test_a_weak_peaks_height_error_is_not_inflated_by_a_second_optimisation(
    perkinelmer_file, tmp_path
):
    # A second optimisation used to wander off from a peak this narrow and give its
    # height an error of 4.2e11. The narrowest width allowed is that of the point spacing.
    session = three_voigts(with_a_spike(perkinelmer_file, tmp_path))
    used = session.fit_mask()
    first, second, third = (peak.id for peak in session.peaks())

    peaks, result = fit_peaks(
        session.x_values()[used],
        session.fit_y_values()[used],
        session.peaks(),
        session.range_bounds(),
        min_width=0.0019396776126408,
    )

    # Peak 3 is so narrow that it hides between two data points: with its center moved
    # to match, any height fits as well. So J^T J is singular in those two values.
    # (An inverse that silently drops that direction gives falsely small errors.)
    assert peaks[2].height == pytest.approx(0.02191, rel=1e-3)
    assert peaks[2].fwhm < 0.003  # the points are 0.015 eV apart there
    errors = result.standard_errors
    assert errors[third, CENTER] is None and errors[third, HEIGHT] is None
    assert result.covariance((third, HEIGHT), (second, HEIGHT)) is None
    # Peak 1 has no height left, so only peak 2 has errors; they are those of the
    # definition, computed from the peaks alone at the reported values.
    expected = errors_from_scratch(
        session.x_values()[used], session.fit_y_values()[used], peaks, result.held_at_limit
    )
    assert errors[first, CENTER] is None and errors[first, HEIGHT] is None
    for name in (CENTER, HEIGHT, FWHM):
        # (Within 3 %: J^T J is singular, and what is dropped for it is not exactly alike;
        # the linear algebra libraries of Windows and macOS differ by over 1 % here.)
        assert errors[second, name] == pytest.approx(expected[second, name], rel=3e-2), name


def lmfit_covariance(session):
    """lmfit's own covariance for the same functions, started at the solution."""
    used = session.fit_mask()
    peaks = session.peaks()
    parts = [Model(PROFILES[peak.shape], prefix=f"p{i}_") for i, peak in enumerate(peaks)]
    model = sum(parts[1:], parts[0])
    params = model.make_params()
    names = {}
    for i, peak in enumerate(peaks):
        for name in peak.parameters:
            lmfit_name = f"p{i}_{name.value}"
            params[lmfit_name].set(value=peak.value_of(name), vary=name not in peak.locked)
            names[lmfit_name] = (peak.id, name)
    outcome = model.fit(session.fit_y_values()[used], params, x=session.x_values()[used])
    assert outcome.errorbars
    keys = [names[name] for name in outcome.var_names]
    return {
        (a, b): outcome.covar[i, j] for i, a in enumerate(keys) for j, b in enumerate(keys)
    }


@pytest.mark.parametrize("lock", [False, True], ids=["all free", "one locked"])
def test_without_limits_the_covariances_agree_with_lmfits(synthetic, lock):
    from scipy.special import voigt_profile

    data = 0.6 * np.exp(-4 * np.log(2) * ((ENERGY - 3.2) / 0.7) ** 2) + 0.9 * (
        voigt_profile(ENERGY - 3.9, 0.3, 0.15) / voigt_profile(0.0, 0.3, 0.15)
    )
    session = synthetic(data + np.random.default_rng(11).normal(0.0, 0.002, len(ENERGY)))
    first = session.add_peak(3.1, 0.5)
    second = session.add_peak(3.9, 0.7)
    session.set_peak_shape(second, PeakShape.VOIGT)
    if lock:
        session.set_peak_lock(first, CENTER, True)

    result = session.fit()

    assert result.warnings == ()
    reference = lmfit_covariance(session)
    assert set(result.covariances) == set(reference)
    for (a, b), expected in reference.items():
        # Relative to the two errors: a covariance itself can be close to zero.
        scale = np.sqrt(reference[a, a] * reference[b, b])
        assert result.covariance(a, b) == pytest.approx(expected, abs=1e-3 * scale)
        assert result.covariance(a, b) == result.covariance(b, a)


def test_only_the_values_the_data_cannot_determine_go_without_an_error(synthetic):
    # A peak locked without height: moving or widening it changes nothing at all.
    session = synthetic(
        0.6 * np.exp(-4 * np.log(2) * ((ENERGY - 3.0) / 0.5) ** 2)
        + np.random.default_rng(3).normal(0.0, 0.002, len(ENERGY))
    )
    real = session.add_peak(3.0, 0.5)
    empty = session.add_peak(4.5, 0.1)
    session.set_peak_value(empty, HEIGHT, 0.0)
    session.set_peak_lock(empty, HEIGHT, True)

    result = session.fit()

    errors = result.standard_errors
    assert errors[empty, CENTER] is None and errors[empty, FWHM] is None
    assert all(0 < errors[real, name] < 0.01 for name in (CENTER, HEIGHT, FWHM))
    one, two = session.fit_results().peaks
    assert one.center_ev.error == errors[real, CENTER]
    assert (two.center_ev.error, two.center_ev.basis) == (None, Basis.NOT_ESTIMATED)


@pytest.mark.parametrize("unit", [1e-9, 1e9])
def test_which_errors_can_be_given_does_not_depend_on_the_units_of_y(synthetic, unit):
    data = 0.6 * np.exp(-4 * np.log(2) * ((ENERGY - 3.0) / 0.5) ** 2)
    data = data + np.random.default_rng(3).normal(0.0, 0.002, len(ENERGY))
    session = synthetic(data)
    session.add_peak(3.0, 0.5)
    plain = session.fit().standard_errors
    session.set_y_formula(f"A*{unit}")
    key = session.add_peak(3.0, 0.5 * unit)

    scaled = session.fit().standard_errors

    (center, height, fwhm) = plain.values()
    assert scaled[key, CENTER] == pytest.approx(center, rel=1e-3)
    assert scaled[key, HEIGHT] == pytest.approx(height * unit, rel=1e-3)
    assert scaled[key, FWHM] == pytest.approx(fwhm, rel=1e-3)

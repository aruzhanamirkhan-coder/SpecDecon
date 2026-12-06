"""The warning that the subtracted baseline runs above the spectrum, and where."""

import numpy as np
import pytest

from specdecon.core import AxisUnit

# Synthetic spectrum: a curved background, one band on it, and noise with a fixed seed.
WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # what the synthetic fixture writes
NOISE = 0.0005
BAND_NM, BAND_HEIGHT = 400.0, 0.4


def background(wavelength_nm):
    return 0.05 + 0.2 * np.exp(-(np.asarray(wavelength_nm) - 200.0) / 150.0)


def spectrum(wavelength_nm, noise=NOISE):
    band = BAND_HEIGHT * np.exp(-(((wavelength_nm - BAND_NM) / 40.0) ** 2))
    jitter = np.random.default_rng(12).normal(0.0, noise, len(wavelength_nm))
    return background(wavelength_nm) + band + jitter


# Away from the band, where the spectrum is the background alone.
TAIL_ANCHORS = (200.0, 230.0, 260.0, 300.0, 500.0, 530.0, 560.0, 620.0, 680.0, 740.0, 800.0)


@pytest.fixture
def session(synthetic):
    return synthetic(spectrum(WAVELENGTH), axis=AxisUnit.NM)


def subtract(session, lifted=None):
    """Subtract a line through anchors on the true background, some of them lifted.

    ``lifted`` maps an anchor's wavelength to how far above the background it is put.
    The anchors under the band are left out: there the background is far below.
    """
    session.set_baseline_interpolation("Line")
    session.set_snap_to_spectrum(False)
    for nm in TAIL_ANCHORS:
        height = background(nm) + (lifted or {}).get(nm, 0.0)
        x = nm if session.axis is AxisUnit.NM else 1239.84193 / nm
        session.add_anchor(x, float(height))
    session.subtract_baseline()


def test_a_baseline_under_the_spectrum_gives_no_warning(session):
    subtract(session)

    # The noise alone takes about half of the tail below zero.
    assert (session.subtraction.subtracted < 0).sum() > 100
    assert session.baseline_above_regions() == []


def test_a_baseline_above_the_spectrum_is_reported_with_where_it_is(session):
    subtract(session, lifted={680.0: 0.03})

    ((low, high),) = session.baseline_above_regions()
    # The two straight pieces rise from 620 and fall back by 740, 0.03 high at 680.
    # With noise of 0.0005, they are clearly above it a few nm in from each end.
    assert 620 < low < 640
    assert 720 < high < 740


def test_one_noisy_point_far_below_the_baseline_is_not_reported(synthetic):
    y = spectrum(WAVELENGTH)
    y[WAVELENGTH == 650.0] -= 0.02
    session = synthetic(y, axis=AxisUnit.NM)

    subtract(session)

    assert session.baseline_above_regions() == []


def test_how_deep_is_too_deep_follows_the_noise_where_it_is(synthetic):
    """Spectra can be far noisier at one end than at the other."""
    noise = np.where(WAVELENGTH < 300.0, 0.02, 0.0002)  # 100 times noisier
    session = synthetic(spectrum(WAVELENGTH, noise), axis=AxisUnit.NM)

    # The baseline is the same 0.02 too high in both places: lost in the noise at
    # 230 nm, a hundred times the noise at 680 nm.
    subtract(session, lifted={230.0: 0.02, 680.0: 0.02})

    ((low, high),) = session.baseline_above_regions()
    assert 620 < low < 645 and 715 < high < 740


def test_a_depth_that_is_tiny_beside_the_spectrum_is_not_reported(synthetic):
    """Almost noiseless data: a baseline a hair high is far beyond the noise, and harmless."""
    session = synthetic(spectrum(WAVELENGTH, noise=1e-5), axis=AxisUnit.NM)

    # The spectrum spans about 0.45; the baseline is 0.0005 (0.1 %) too high.
    subtract(session, lifted=dict.fromkeys((620.0, 680.0, 740.0), 0.0005))

    assert session.baseline_above_regions() == []


def test_each_place_is_reported_in_the_current_axis_unit_in_ascending_x(session):
    subtract(session, lifted={230.0: 0.03, 680.0: 0.03})

    (first, second) = session.baseline_above_regions()
    assert 200 < first[0] < first[1] < 260
    assert 620 < second[0] < second[1] < 740

    session.set_axis(AxisUnit.EV)  # the baseline stays with the data points

    in_ev = session.baseline_above_regions()
    expected = [(1239.84193 / high, 1239.84193 / low) for low, high in (second, first)]
    assert in_ev == [pytest.approx(region) for region in expected]


def test_only_the_working_range_and_unsaturated_points_are_looked_at(session):
    subtract(session, lifted={230.0: 0.03, 680.0: 0.03})

    session.set_range(300.0, 800.0)

    ((low, _),) = session.baseline_above_regions()
    assert low > 600

    session.set_range(200.0, 600.0)

    ((_, high),) = session.baseline_above_regions()
    assert high < 260

    session.set_saturation_threshold(0.09)  # leaves out everything below about 360 nm and the band

    assert session.baseline_above_regions() == []


def test_there_is_a_warning_only_while_there_is_a_subtraction(session):
    assert session.baseline_above_regions() == []
    subtract(session, lifted={680.0: 0.03})
    anchors = session.anchors()

    assert session.baseline_above_regions() != []

    assert session.anchors() == anchors  # a warning only: nothing is moved
    session.move_anchor(anchors[-2].id, 740.0, 0.0)
    assert session.subtraction is None
    assert session.baseline_above_regions() == []


# The made-up spectra of tests/fixtures, with the app's defaults: eV axis, Spline, snap on.

SPECTRA = ("Synthetic A 0.01 gl", "Synthetic A 0.05 gl", "Synthetic A 0.1 gl", "Synthetic A 0.5 gl")
# Anchors along the long-wavelength tail, as one would place them by hand.
TAILS_NM = ((550, 650, 710, 800), (540, 600, 660, 710, 760, 800))
# In the saturated spectrum the flank of the 402 nm band and the scattering still fall
# steeply at 550 nm: any anchor there is a hand-placed one on a slope, and a straight
# line to the next lies clearly above the curve. One places the tail further out.
SATURATED_TAILS_NM = ((600, 660, 710, 800), (600, 640, 680, 730, 770, 800))


def tail_session(path, saturation, tail_nm, kind):
    from specdecon.core import AnalysisSession

    session = AnalysisSession()
    session.load(path)
    session.set_saturation_threshold(saturation)
    session.set_baseline_interpolation(kind)
    ids = {nm: session.add_anchor(1239.84193 / nm, 0.0) for nm in tail_nm}
    return session, ids


@pytest.mark.parametrize("kind", ["Line", "Spline", "BSpline"])
@pytest.mark.parametrize("tail_nm", TAILS_NM)
@pytest.mark.parametrize("name", SPECTRA)
def test_a_sensible_tail_baseline_on_a_spectrum_gives_no_warning(
    perkinelmer_file, name, tail_nm, kind
):
    saturation = 4.0 if name.endswith("0.5 gl") else None
    if saturation:
        tail_nm = SATURATED_TAILS_NM[TAILS_NM.index(tail_nm)]
    session, _ = tail_session(perkinelmer_file(name), saturation, tail_nm, kind)

    session.subtract_baseline()

    assert session.baseline_above_regions() == []


@pytest.mark.parametrize("kind", ["Line", "Spline", "BSpline"])
@pytest.mark.parametrize("name", SPECTRA)
def test_an_anchor_dragged_above_a_spectrum_is_warned_about(perkinelmer_file, name, kind):
    saturation = 4.0 if name.endswith("0.5 gl") else None
    session, ids = tail_session(perkinelmer_file(name), saturation, TAILS_NM[1], kind)
    anchor = next(a for a in session.anchors() if a.id == ids[660])
    y = session.y_values()[session.fit_mask()]
    session.set_snap_to_spectrum(False)
    # Dragged up by 5 % of the height of the spectrum: visibly above it.
    session.move_anchor(anchor.id, anchor.x, anchor.y + 0.05 * (y.max() - y.min()))

    session.subtract_baseline()

    regions = session.baseline_above_regions()
    assert any(low < anchor.x < high for low, high in regions)
    # And nowhere outside the two neighbouring anchors on each side of the dragged one.
    assert all(1239.84193 / 760 <= low and high <= 1239.84193 / 540 for low, high in regions)

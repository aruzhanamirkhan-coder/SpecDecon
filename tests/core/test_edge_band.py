"""The edge band: an opt-in peak whose center may lie beyond the high-energy end of
the working range, such as the flank of a strong deep-UV absorption band.
"""

import json
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from specdecon.core import (
    AnalysisSession,
    AxisUnit,
    Basis,
    EdgeBand,
    FitError,
    FitErrorReason,
    FitWarningReason,
    InputError,
    InputErrorReason,
    PeakParameter,
    ProjectError,
    ProjectErrorReason,
    TemplateError,
    TemplateErrorReason,
    read_template,
    rows_from_projects,
    write_summary,
)
from specdecon.core.figure_export import build_figure
from test_project_file import edited, everything_visible

EV_NM = 1239.84193
WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # nm; the data end at 6.1992 eV
ENERGY = EV_NM / WAVELENGTH
NOISE = 0.001

# (center, height, FWHM) in eV. The last one is centred beyond the data.
IN_RANGE = [(3.0, 0.60, 0.50), (3.7, 0.35, 0.40), (4.9, 0.80, 0.80)]
BEYOND = (6.6, 1.50, 1.40)
FIXTURES = Path(__file__).parents[1] / "fixtures"
ROUGH_IN_RANGE = [(2.9, 0.4, 0.7), (3.8, 0.2, 0.3), (4.8, 0.6, 1.0)]


def bands(x, peaks):
    """Gaussians written independently of the program: sigma = FWHM / 2.35482."""
    sigmas = [width / (2 * np.sqrt(2 * np.log(2))) for _, _, width in peaks]
    return sum(h * np.exp(-((x - c) ** 2) / (2 * s**2)) for (c, h, _), s in zip(peaks, sigmas))


def noise():
    return np.random.default_rng(20261201).normal(0.0, NOISE, len(WAVELENGTH))


def place(session, peaks):
    """Put peaks as a user would: an apex, then a side handle."""
    ids = []
    for center, height, width in peaks:
        key = session.add_peak(center, height)
        session.resize_peak(key, center + width / 2)
        ids.append(key)
    return ids


def add_edge_band(session, height=0.8, edge=EdgeBand()):
    """As a user does it: a double-click at the high-energy end of the data (the center
    cannot be put further yet), then the tick box.
    """
    key = session.add_peak(session.x_values().max(), height)
    session.set_edge_band(key, edge)
    return key


def peak(session, key):
    return next(found for found in session.peaks() if found.id == key)


@pytest.fixture
def with_a_band_beyond_the_data(synthetic):
    return synthetic(bands(ENERGY, [*IN_RANGE, BEYOND]) + noise())


def test_a_fit_recovers_a_band_centred_beyond_the_data(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    add_edge_band(session)

    result = session.fit()

    for found, (center, height, width) in zip(session.peaks()[:3], IN_RANGE, strict=True):
        assert found.center == pytest.approx(center, abs=0.005)
        assert found.height == pytest.approx(height, rel=0.015)
        assert found.fwhm == pytest.approx(width, rel=0.02)
    # Only its low-energy flank is in the data, so it is known less precisely.
    edge = session.peaks()[3]
    assert edge.center == pytest.approx(BEYOND[0], abs=0.05)
    assert edge.height == pytest.approx(BEYOND[1], rel=0.05)
    assert edge.fwhm == pytest.approx(BEYOND[2], rel=0.05)
    assert result.r_squared > 0.999
    assert result.warnings == ()


# The limits and the warnings


def reasons(result, key):
    return [warning.reason for warning in result.warnings if warning.peak_id == key]


def test_the_same_peak_without_the_flag_is_held_to_the_data(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    key = session.add_peak(6.6, 0.8)

    assert peak(session, key).center == pytest.approx(session.x_values().max())

    result = session.fit()

    assert FitWarningReason.CENTER_AT_HIGH_EDGE in reasons(result, key)
    assert peak(session, key).center <= session.x_values().max()


def test_an_edge_band_that_runs_to_the_end_of_its_margin_is_warned_about(
    with_a_band_beyond_the_data,
):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    key = add_edge_band(session, edge=EdgeBand(margin_ev=0.2))  # the band is 0.4 eV out
    end = session.range_bounds()[1]

    result = session.fit()

    assert peak(session, key).center == pytest.approx(end + 0.2, abs=0.001)
    assert FitWarningReason.CENTER_AT_MARGIN in reasons(result, key)
    assert FitWarningReason.CENTER_AT_HIGH_EDGE not in reasons(result, key)
    assert result.standard_errors[key, PeakParameter.CENTER] is None


def test_an_edge_band_as_wide_as_it_may_be_is_warned_about(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    key = add_edge_band(session, edge=EdgeBand(max_fwhm_ev=0.9))  # the band is 1.4 eV

    result = session.fit()

    assert peak(session, key).fwhm == pytest.approx(0.9, rel=0.001)
    assert FitWarningReason.FWHM_AT_MAXIMUM in reasons(result, key)
    assert result.standard_errors[key, PeakParameter.FWHM] is None


def test_the_margin_starts_at_the_end_of_the_working_range(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    session.set_range(None, 5.8)
    place(session, ROUGH_IN_RANGE)
    key = add_edge_band(session, edge=EdgeBand(margin_ev=0.5))

    session.fit()

    assert peak(session, key).center <= 5.8 + 0.5 + 1e-9


# Putting an edge band somewhere


def test_a_center_can_be_typed_and_dragged_as_far_as_the_margin(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    key = add_edge_band(session)
    limit = session.range_bounds()[1] + 1.5

    session.set_peak_value(key, PeakParameter.CENTER, 7.5)
    assert peak(session, key).center == 7.5

    with pytest.raises(InputError) as refused:
        session.set_peak_value(key, PeakParameter.CENTER, 7.8)
    assert refused.value.reason is InputErrorReason.CENTER_BEYOND_MARGIN
    assert peak(session, key).center == 7.5

    session.move_peak(key, 9.0, 0.8)
    assert peak(session, key).center == pytest.approx(limit)


def test_the_width_of_an_edge_band_is_limited(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    key = add_edge_band(session)

    session.set_peak_value(key, PeakParameter.FWHM, 3.0)
    with pytest.raises(InputError) as refused:
        session.set_peak_value(key, PeakParameter.FWHM, 3.1)
    assert refused.value.reason is InputErrorReason.EDGE_FWHM_TOO_LARGE

    session.resize_peak(key, 1.0)  # a side handle pulled far away
    assert peak(session, key).fwhm == pytest.approx(3.0)


def test_new_settings_move_what_they_no_longer_allow(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    key = add_edge_band(session)
    end = session.range_bounds()[1]
    session.set_peak_value(key, PeakParameter.CENTER, 7.5)
    session.set_peak_value(key, PeakParameter.FWHM, 2.5)

    session.set_edge_band(key, EdgeBand(margin_ev=0.5, max_fwhm_ev=2.0))

    assert peak(session, key).center == pytest.approx(end + 0.5)
    assert peak(session, key).fwhm == pytest.approx(2.0)


def test_an_ordinary_peak_again_goes_back_into_the_data(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    key = add_edge_band(session)
    session.set_peak_value(key, PeakParameter.CENTER, 7.0)

    session.set_edge_band(key, None)

    assert peak(session, key).edge is None
    assert peak(session, key).center == pytest.approx(session.x_values().max())


@pytest.mark.parametrize(
    "edge, reason",
    [
        (EdgeBand(margin_ev=0.0), InputErrorReason.EDGE_MARGIN_NOT_POSITIVE),
        (EdgeBand(margin_ev=-1.0), InputErrorReason.EDGE_MARGIN_NOT_POSITIVE),
        (EdgeBand(margin_ev=float("nan")), InputErrorReason.NOT_A_NUMBER),
        (EdgeBand(max_fwhm_ev=float("inf")), InputErrorReason.NOT_A_NUMBER),
        (EdgeBand(max_fwhm_ev=0.001), InputErrorReason.EDGE_FWHM_TOO_SMALL),
    ],
)
def test_settings_that_cannot_be_used_are_refused(with_a_band_beyond_the_data, edge, reason):
    session = with_a_band_beyond_the_data
    key = session.add_peak(5.0, 0.8)

    with pytest.raises(InputError) as refused:
        session.set_edge_band(key, edge)

    assert refused.value.reason is reason
    assert peak(session, key).edge is None


def test_turning_it_on_or_changing_it_retires_a_fit(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    key = add_edge_band(session)

    for edge in (EdgeBand(margin_ev=2.0), None, EdgeBand()):
        session.fit()
        session.set_edge_band(key, edge)
        assert session.fit_result is None and session.fit_out_of_date

    session.fit()
    session.set_edge_band(key, EdgeBand())  # what it is already
    assert session.fit_result is not None


def test_a_free_center_beyond_its_margin_is_refused_by_fit(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    key = add_edge_band(session)
    session.set_peak_value(key, PeakParameter.CENTER, 7.5)
    session.set_range(None, 5.5)  # the margin now ends at 7.0

    with pytest.raises(FitError) as refused:
        session.fit()

    assert refused.value.reason is FitErrorReason.PEAK_OUTSIDE_RANGE
    assert refused.value.details == {"peaks": "4"}


# The other axes: the margin and the width are energies, whatever x is


def at_energy(unit, energy):
    return {AxisUnit.NM: EV_NM / energy, AxisUnit.CM1: energy * 1e7 / EV_NM}[unit]


@pytest.mark.parametrize("unit", [AxisUnit.NM, AxisUnit.CM1])
def test_the_margin_is_the_same_energy_on_another_axis(perkinelmer_file, unit):
    session = open_real(perkinelmer_file, unit)
    key = add_real_edge_band(session)

    session.move_peak(key, at_energy(unit, 20.0), 0.5)

    top = EV_NM / 200.0 + 1.5  # the data end at 200 nm
    assert peak(session, key).center == pytest.approx(at_energy(unit, top), rel=1e-9)


def test_the_widest_fwhm_in_nm_is_that_of_a_3_ev_band_at_the_end_of_the_range(
    perkinelmer_file,
):
    session = open_real(perkinelmer_file, AxisUnit.NM)
    key = add_real_edge_band(session)

    session.resize_peak(key, 2000.0)

    end = EV_NM / 200.0  # 6.1992 eV
    expected = EV_NM / (end - 1.5) - EV_NM / (end + 1.5)  # about 103 nm
    assert expected == pytest.approx(102.8, abs=0.1)
    assert peak(session, key).fwhm == pytest.approx(expected)


def test_the_widest_fwhm_in_cm1_is_3_ev_in_wavenumbers(perkinelmer_file):
    session = open_real(perkinelmer_file, AxisUnit.CM1)
    key = add_real_edge_band(session)

    session.resize_peak(key, 0.0)

    assert peak(session, key).fwhm == pytest.approx(3.0 * 1e7 / EV_NM)


def test_a_custom_axis_takes_the_same_energies(perkinelmer_file):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    session.set_custom_axis("E^2")
    key = add_real_edge_band(session)

    session.move_peak(key, 1000.0, 0.5)
    session.resize_peak(key, 0.0)

    end = EV_NM / 200.0
    assert peak(session, key).center == pytest.approx((end + 1.5) ** 2, rel=1e-6)
    assert peak(session, key).fwhm == pytest.approx((end + 1.5) ** 2 - (end - 1.5) ** 2, rel=1e-6)


@pytest.mark.parametrize("unit", [AxisUnit.NM, AxisUnit.CM1])
def test_a_fit_on_another_axis_reaches_beyond_the_data(synthetic, unit):
    """The band is a Gaussian on that axis, centred beyond the data there."""
    x = {AxisUnit.NM: WAVELENGTH, AxisUnit.CM1: 1e7 / WAVELENGTH}[unit]
    center, width = {AxisUnit.NM: (185.0, 60.0), AxisUnit.CM1: (53_000.0, 12_000.0)}[unit]
    session = synthetic(bands(x, [(center, 1.5, width)]) + noise(), axis=unit)
    end = x.min() if unit is AxisUnit.NM else x.max()
    key = session.add_peak(end, 1.0)
    session.set_edge_band(key, EdgeBand())

    result = session.fit()

    found = peak(session, key)
    assert found.center == pytest.approx(center, rel=0.005)
    assert found.fwhm == pytest.approx(width, rel=0.02)
    assert result.warnings == ()


def open_real(perkinelmer_file, unit):
    session = AnalysisSession()
    session.set_axis(unit)
    session.load(perkinelmer_file("Synthetic A 0.02 gl"))
    return session


def add_real_edge_band(session):
    shortest = session.x_scale.from_nm(session.spectrum.wavelength_nm[0])
    key = session.add_peak(float(shortest), 0.5)
    session.set_edge_band(key, EdgeBand())
    return key


# Percentages of the area


@pytest.fixture
def three_and_an_edge_band(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    add_edge_band(session)
    session.fit()
    return session


def gaussian_area(height, width):
    return height * width * np.sqrt(np.pi / (4 * np.log(2)))


def percents(session):
    return [row.area_percent.value for row in session.results().peaks]


def test_percentages_leave_the_edge_band_out_by_default(three_and_an_edge_band):
    session = three_and_an_edge_band
    areas = [gaussian_area(height, width) for _, height, width in IN_RANGE]

    results = session.results()

    assert session.edge_bands_in_percent is False
    assert results.edge_bands_in_percent is False
    assert [row.edge_band for row in results.peaks] == [False, False, False, True]
    assert percents(session)[:3] == pytest.approx(
        [100 * area / sum(areas) for area in areas], rel=0.02
    )
    edge = results.peaks[3]
    assert edge.area_percent.value is None
    assert edge.area_percent.basis is Basis.LEFT_OUT
    # The share's error comes from the other peaks alone.
    assert all(row.area_percent.error > 0 for row in results.peaks[:3])
    # The total is that of the peaks the percentages are shares of.
    assert results.total_area == pytest.approx(sum(areas), rel=0.02)
    assert edge.area.value == pytest.approx(gaussian_area(BEYOND[1], BEYOND[2]), rel=0.08)


def test_the_edge_band_can_be_counted_in(three_and_an_edge_band):
    session = three_and_an_edge_band
    fit = session.fit_result
    areas = [gaussian_area(height, width) for _, height, width in [*IN_RANGE, BEYOND]]

    session.set_edge_bands_in_percent(True)

    results = session.results()
    assert results.edge_bands_in_percent is True
    assert percents(session) == pytest.approx(
        [100 * area / sum(areas) for area in areas], rel=0.06
    )
    assert sum(percents(session)) == pytest.approx(100.0)
    assert results.total_area == pytest.approx(sum(areas), rel=0.06)
    assert session.fit_result is fit  # it changes only what is reported


def test_manual_peaks_leave_it_out_too(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    session.add_peak(3.0, 0.5)
    add_edge_band(session)

    assert percents(session) == [pytest.approx(100.0), None]


def test_with_only_edge_bands_there_are_no_percentages(with_a_band_beyond_the_data):
    session = with_a_band_beyond_the_data
    add_edge_band(session)

    assert percents(session) == [None]
    assert session.results().total_area == 0.0


def test_a_new_spectrum_starts_with_edge_bands_left_out(three_and_an_edge_band, perkinelmer_file):
    session = three_and_an_edge_band
    session.set_edge_bands_in_percent(True)

    session.load(perkinelmer_file("Synthetic A 0.01 gl"))

    assert session.edge_bands_in_percent is False


def test_changing_the_switch_leaves_an_export_behind(three_and_an_edge_band, tmp_path):
    session = three_and_an_edge_band
    session.export_excel(tmp_path / "a.xlsx")

    session.set_edge_bands_in_percent(True)
    assert not session.is_exported

    session.set_edge_bands_in_percent(False)
    assert session.is_exported


# Project files


def test_a_project_brings_back_the_edge_band_its_fit_and_the_switch(
    three_and_an_edge_band, tmp_path
):
    session = three_and_an_edge_band
    session.set_edge_bands_in_percent(True)
    session.save_project(tmp_path / "work.specdecon")

    fresh = AnalysisSession()
    fresh.open_project(tmp_path / "work.specdecon")

    assert everything_visible(fresh) == everything_visible(session)
    assert fresh.fit_result is not None and not fresh.fit_not_restored
    assert fresh.peaks()[3].edge == EdgeBand()
    assert fresh.peaks()[3].center > fresh.x_values().max()
    assert not fresh.has_unsaved_changes


def test_a_fit_with_warnings_of_the_edge_band_comes_back(with_a_band_beyond_the_data, tmp_path):
    session = with_a_band_beyond_the_data
    place(session, ROUGH_IN_RANGE)
    add_edge_band(session, edge=EdgeBand(margin_ev=0.2))
    session.fit()
    session.save_project(tmp_path / "work.specdecon")

    fresh = AnalysisSession()
    fresh.open_project(tmp_path / "work.specdecon")

    assert fresh.fit_result == session.fit_result is not None


def version_of(data):
    return json.loads(data)["version"]


def test_only_a_project_with_an_edge_band_needs_the_new_format(perkinelmer_file):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    key = session.add_peak(3.0, 0.5)
    session.set_edge_bands_in_percent(True)  # an older version loses nothing without one
    assert version_of(session.project_data()) == 1

    session.set_edge_band(key, EdgeBand())
    assert version_of(session.project_data()) == 4

    session.set_edge_band(key, None)
    assert version_of(session.project_data()) == 1


def saved_with_an_edge_band(perkinelmer_file, tmp_path):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    key = add_real_edge_band(session)
    session.set_peak_value(key, PeakParameter.CENTER, 7.0)
    session.save_project(tmp_path / "work.specdecon")
    return tmp_path / "work.specdecon"


@pytest.mark.parametrize(
    "damage",
    [
        lambda d: d.update(version=3),  # a format without edge bands
        lambda d: d["peaks"][0].pop("edge_band"),  # an ordinary peak outside the data
        lambda d: d["peaks"][0].update(center=7.8),  # beyond its margin
        lambda d: d["peaks"][0].update(center=1.0),  # beyond the other end of the data
        lambda d: d["peaks"][0]["edge_band"].update(margin_ev=0),
        lambda d: d["peaks"][0]["edge_band"].update(max_fwhm_ev=-3),
        lambda d: d["peaks"][0]["edge_band"].pop("margin_ev"),
        lambda d: d["peaks"][0].update(edge_band=True),
        lambda d: d.update(edge_bands_in_percent="yes"),
    ],
)
def test_a_damaged_edge_band_entry_is_refused(perkinelmer_file, tmp_path, damage):
    path = saved_with_an_edge_band(perkinelmer_file, tmp_path)

    with pytest.raises(ProjectError) as refused:
        AnalysisSession().open_project(edited(path, damage))

    assert refused.value.reason is ProjectErrorReason.DAMAGED


def test_a_project_with_an_edge_band_saved_by_this_version_goes_on_opening():
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    session = AnalysisSession()

    session.open_project(FIXTURES / "projects" / "version-4.specdecon")

    assert session.fit_result is not None
    edge = session.peaks()[-1]
    assert edge.edge == EdgeBand(margin_ev=1.5, max_fwhm_ev=3.0)
    assert edge.center > session.x_values().max()
    assert session.edge_bands_in_percent is False


# Templates


def test_a_template_keeps_the_edge_band_and_the_switch(three_and_an_edge_band, tmp_path):
    session = three_and_an_edge_band
    settings = EdgeBand(margin_ev=2.0, max_fwhm_ev=2.5)
    session.set_edge_band(session.peaks()[3].id, settings)
    session.set_edge_bands_in_percent(True)
    session.save_template(tmp_path / "t.specdecon-template")

    template = read_template(tmp_path / "t.specdecon-template")

    assert [found.edge for found in template.peaks] == [None, None, None, settings]
    assert template.edge_bands_in_percent is True
    document = json.loads((tmp_path / "t.specdecon-template").read_text(encoding="utf-8"))
    assert document["version"] == 3


def test_applying_a_template_places_its_edge_band_beyond_the_data(
    three_and_an_edge_band, tmp_path, perkinelmer_file
):
    session = three_and_an_edge_band
    session.save_template(tmp_path / "t.specdecon-template")
    template = read_template(tmp_path / "t.specdecon-template")
    other = open_real(perkinelmer_file, AxisUnit.EV)
    other.set_edge_bands_in_percent(True)

    other.apply_template(template)

    assert [found.edge for found in other.peaks()] == [None, None, None, EdgeBand()]
    assert other.peaks()[3].center == template.peaks[3].center > other.x_values().max()
    assert other.edge_bands_in_percent is False  # as in the template
    other.fit()
    other.undo()  # the fit
    other.undo()  # the template
    assert other.peaks() == [] and other.edge_bands_in_percent is True


def test_a_template_without_an_edge_band_is_written_as_before(perkinelmer_file, tmp_path):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    session.add_peak(3.0, 0.5)
    session.save_template(tmp_path / "t.specdecon-template")

    document = json.loads((tmp_path / "t.specdecon-template").read_text(encoding="utf-8"))

    assert document["version"] == 1
    assert "edge_band" not in document["peaks"][0]
    assert "edge_bands_in_percent" not in document


def test_a_template_whose_edge_band_is_out_of_reach_is_refused(
    perkinelmer_file, tmp_path
):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    key = add_real_edge_band(session)
    session.set_peak_value(key, PeakParameter.CENTER, 7.6)
    session.save_template(tmp_path / "t.specdecon-template")
    path = tmp_path / "t.specdecon-template"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["peaks"][0]["edge_band"]["margin_ev"] = 1.0  # reaches 7.2 on these data
    path.write_text(json.dumps(document), encoding="utf-8")
    other = open_real(perkinelmer_file, AxisUnit.EV)

    with pytest.raises(TemplateError) as refused:
        other.apply_template(read_template(path))

    assert refused.value.reason is TemplateErrorReason.PEAK_OUTSIDE_DATA
    assert other.peaks() == []


def test_an_edge_band_entry_in_an_older_template_format_is_refused(perkinelmer_file, tmp_path):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    add_real_edge_band(session)
    path = tmp_path / "t.specdecon-template"
    session.save_template(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document.update(version=2, correct_lamp_step=False)
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(TemplateError) as refused:
        read_template(path)

    assert refused.value.reason is TemplateErrorReason.DAMAGED


def test_a_template_with_an_edge_band_saved_by_this_version_goes_on_opening():
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    template = read_template(FIXTURES / "templates" / "version-3.specdecon-template")

    assert template.peaks[-1].edge == EdgeBand(margin_ev=1.5, max_fwhm_ev=3.0)
    assert template.edge_bands_in_percent is False


# Undo


def test_making_an_edge_band_is_one_undo_step_that_also_moves_it_back(
    with_a_band_beyond_the_data,
):
    session = with_a_band_beyond_the_data
    key = add_edge_band(session)
    session.set_peak_value(key, PeakParameter.CENTER, 7.0)
    before = session.peaks()

    session.set_edge_band(key, None)  # also moves the center back into the data
    session.undo()

    assert session.peaks() == before


# What the exports say


def workbook_of(session, tmp_path):
    session.export_excel(tmp_path / "results.xlsx")
    return openpyxl.load_workbook(tmp_path / "results.xlsx")


def rows_of(sheet):
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


def all_text(sheet):
    return "\n".join(str(v) for row in rows_of(sheet) for v in row if v is not None)


def column(sheet, header):
    """The cells under a header, one for each of the four peaks."""
    index = rows_of(sheet)[0].index(header)
    return [row[index] for row in rows_of(sheet)[1:5]]


def test_the_workbook_marks_the_edge_band_and_leaves_it_out_of_the_percentages(
    three_and_an_edge_band, tmp_path
):
    session = three_and_an_edge_band
    book = workbook_of(session, tmp_path)

    peaks = book["Peaks"]
    assert column(peaks, "Shape") == ["Gaussian"] * 3 + ["Gaussian (edge band)"]
    shares = column(peaks, "Area (%)")
    assert shares[3] is None and sum(shares[:3]) == pytest.approx(100.0)
    assert column(peaks, "Area (%) mark")[3] == "—"
    assert column(peaks, "Area (y·eV)")[3] > 0
    notes = all_text(peaks)
    assert "Edge band (Peak 4)" in notes
    assert "not reported as a resolved transition" in notes
    assert "left out of “Area (%)”" in notes
    assert "share of the sum of all peak areas" not in notes

    header = rows_of(book["Data"])[0]
    assert "Peak 4 (edge band)" in header and "Peak 3" in header
    assert "Total area, edge bands left out" in all_text(book["Fit statistics"])
    assert "Peak 4: Gaussian (edge band)" in all_text(book["Formulas"])

    info = {row[0]: row[1] for row in rows_of(book["Info"])}
    assert info["Edge bands in Area (%)"] == "left out"
    assert info["Edge band, Peak 4"] == (
        "center up to 1.5 eV beyond the high-energy end of the working range, "
        "FWHM at most 3 eV"
    )


def test_the_workbook_says_that_the_edge_band_is_counted_in(three_and_an_edge_band, tmp_path):
    session = three_and_an_edge_band
    session.set_edge_bands_in_percent(True)

    book = workbook_of(session, tmp_path)

    shares = column(book["Peaks"], "Area (%)")
    assert sum(shares) == pytest.approx(100.0) and shares[3] > 0
    notes = all_text(book["Peaks"])
    assert "It is counted in “Area (%)”" in notes
    assert "left out" not in notes
    assert "Total area of all peaks, edge bands included" in all_text(book["Fit statistics"])
    info = {row[0]: row[1] for row in rows_of(book["Info"])}
    assert info["Edge bands in Area (%)"] == "included"


def test_a_workbook_without_edge_bands_says_nothing_of_them(perkinelmer_file, tmp_path):
    session = open_real(perkinelmer_file, AxisUnit.EV)
    session.add_peak(3.0, 0.5)

    book = workbook_of(session, tmp_path)

    for sheet in book.worksheets:
        assert "edge band" not in all_text(sheet).lower()


def legend_of(session):
    return [text.get_text() for text in build_figure(session).legends[0].get_texts()]


def test_the_png_legend_says_what_is_an_edge_band_and_whether_it_counts(
    three_and_an_edge_band,
):
    session = three_and_an_edge_band

    assert "Peak 4: edge band,\nnot in area %" in legend_of(session)
    assert "Peak 3" in legend_of(session)

    session.set_edge_bands_in_percent(True)
    assert "Peak 4: edge band,\nin area %" in legend_of(session)


def test_the_png_numbers_an_edge_band_centred_outside_the_panel_at_its_edge(
    three_and_an_edge_band,
):
    session = three_and_an_edge_band
    main = build_figure(session).axes[0]

    numbers = {text.get_text(): text.xy for text in main.texts}

    assert numbers.keys() == {"1", "2", "3", "4"}
    assert numbers["4"][0] == pytest.approx(session.range_bounds()[1])


def test_the_summary_says_which_peaks_are_edge_bands(three_and_an_edge_band, tmp_path):
    session = three_and_an_edge_band
    session.save_project(tmp_path / "a.specdecon")
    session.set_edge_bands_in_percent(True)
    session.save_project(tmp_path / "b.specdecon")

    write_summary(tmp_path / "summary.xlsx", rows_from_projects(tmp_path))

    sheet = openpyxl.load_workbook(tmp_path / "summary.xlsx")["Summary"]
    rows = rows_of(sheet)
    notes = {row[0]: row[rows[0].index("Notes")] for row in rows[1:3]}
    assert "Edge band, left out of Area (%): Peak 4." in notes["a"]
    assert "Edge band, counted in Area (%): Peak 4." in notes["b"]
    assert "not reported as resolved transitions" in all_text(sheet)

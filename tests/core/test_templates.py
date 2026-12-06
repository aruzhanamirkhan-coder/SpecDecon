"""Saving the way one spectrum was decomposed as a template, and applying it to another."""

import json
from pathlib import Path

import numpy as np
import pytest

from specdecon.core import (
    Action,
    AnalysisSession,
    AxisUnit,
    BaselineInterpolation,
    NoSpectrumError,
    PeakParameter,
    PeakShape,
    ProjectError,
    ProjectErrorReason,
    TemplateError,
    TemplateErrorReason,
    read_template,
)
from test_project_file import everything_visible, prepared

FIXTURES = Path(__file__).parents[1] / "fixtures"
SOURCE = "Synthetic A 0.02 gl"
TARGET = "Synthetic A 0.05 gl"


def loaded(perkinelmer_file, name):
    session = AnalysisSession()
    session.load(perkinelmer_file(name))
    return session


# The absorbance at whole wavelengths, copied from the text of the two files.
NM = (250.0, 300.0, 420.0, 600.0)
SOURCE_A = (0.444491, 0.132234, 0.306039, 0.053316)
TARGET_A = (1.019947, 0.24667, 0.685504, 0.05703)
EV_TIMES_NM = 1239.84193


def decomposed(perkinelmer_file, name=SOURCE):
    """Anchors on the nm axis at the wavelengths of NM, then two fitted peaks on eV."""
    session = loaded(perkinelmer_file, name)
    session.set_axis(AxisUnit.NM)
    session.set_baseline_interpolation(BaselineInterpolation.LINE)
    for nm in NM:
        session.add_anchor(nm, 0.0)
    session.set_axis(AxisUnit.EV)
    session.set_range(2.2, 4.8)
    session.set_saturation_threshold(3.0)
    session.subtract_baseline()
    first = session.add_peak(2.9, 0.2)
    second = session.add_peak(3.6, 0.1)
    session.set_peak_shape(second, PeakShape.VOIGT)
    session.set_peak_lock(first, PeakParameter.FWHM, True)
    session.fit()
    return session


def worked_on(perkinelmer_file, name=TARGET):
    """A spectrum with a baseline, range and fitted peak of its own."""
    session = loaded(perkinelmer_file, name)
    session.set_range(2.4, 4.4)
    for energy in (2.4, 3.5, 4.4):
        session.add_anchor(energy, 0.0)
    session.subtract_baseline()
    session.add_peak(2.9, 0.3)
    session.fit()
    return session


def state(session):
    return (
        session.project_data(),
        everything_visible(session),
        [anchor.id for anchor in session.anchors()],
    )


def saved_template(session, tmp_path):
    path = tmp_path / "work.specdecon-template"
    session.save_template(path)
    return read_template(path)


def anchor_places(session):
    return [anchor.x for anchor in session.anchors()]


def test_applied_to_the_same_spectrum_it_gives_back_the_same_work(tmp_path, perkinelmer_file):
    session = prepared(perkinelmer_file)
    # Only snapped anchors have the same y on the same spectrum: a free one is snapped.
    free = next(a for a in session.anchors() if a.y == 0.1234567890123)
    session.delete_anchor(free.id)
    session.set_snap_to_spectrum(True)
    session.add_anchor(4.35, 0.0)
    session.set_snap_to_spectrum(False)
    session.subtract_baseline()
    fresh = loaded(perkinelmer_file, "Synthetic A 0.1 gl")

    applied = fresh.apply_template(saved_template(session, tmp_path))

    assert applied.anchors_skipped == 0
    assert anchor_places(fresh) == anchor_places(session)
    assert [a.y for a in fresh.anchors()] == [a.y for a in session.anchors()]
    assert fresh.baseline_interpolation == session.baseline_interpolation
    assert fresh.snap_to_spectrum == session.snap_to_spectrum
    assert fresh.subtraction.baseline.tobytes() == session.subtraction.baseline.tobytes()
    assert fresh.subtraction.subtracted.tobytes() == session.subtraction.subtracted.tobytes()
    assert fresh.range_bounds() == session.range_bounds()
    assert fresh.range_mask().tolist() == session.range_mask().tolist()
    assert fresh.saturation_threshold == session.saturation_threshold
    assert fresh.fit_axis == session.fit_axis and fresh.y_formula == session.y_formula
    # Values, shapes, locks, and the ids, so that each keeps its colour.
    assert fresh.peaks() == session.peaks()
    assert fresh.fit_result is None and not fresh.fit_out_of_date


def test_on_another_spectrum_the_anchors_sit_on_its_own_curve(tmp_path, perkinelmer_file):
    source = decomposed(perkinelmer_file)
    template = saved_template(source, tmp_path)
    target = loaded(perkinelmer_file, TARGET)

    applied = target.apply_template(template)

    # The same places (anchors are listed in ascending eV, so from the longest wavelength).
    assert anchor_places(target) == anchor_places(source)
    assert anchor_places(target) == pytest.approx([EV_TIMES_NM / nm for nm in reversed(NM)])
    assert [a.y for a in source.anchors()] == pytest.approx(list(reversed(SOURCE_A)))
    assert [a.y for a in target.anchors()] == pytest.approx(list(reversed(TARGET_A)))
    # Its own baseline: through its own points, so zero is left there once subtracted.
    nm = target.spectrum.wavelength_nm
    at_anchors = [int(np.flatnonzero(nm == each)[0]) for each in NM]
    assert target.subtraction.baseline[at_anchors] == pytest.approx(list(TARGET_A))
    assert target.subtraction.subtracted[at_anchors] == pytest.approx([0.0] * 4, abs=1e-12)
    assert applied.anchors_skipped == 0


def test_the_peaks_have_the_templates_values_exactly_and_are_not_fitted(
    tmp_path, perkinelmer_file
):
    source = decomposed(perkinelmer_file)
    target = worked_on(perkinelmer_file)

    target.apply_template(saved_template(source, tmp_path))

    def without_ids(peaks):
        return [(p.shape, p.center, p.height, p.fwhm, p.lorentzian_fraction, p.locked)
                for p in peaks]

    assert without_ids(target.peaks()) == without_ids(source.peaks())
    assert target.fit_result is None and not target.fit_out_of_date
    assert target.results().manual
    assert target.range_bounds() == source.range_bounds()
    assert target.saturation_threshold == 3.0


def test_peaks_only_keeps_the_current_baseline_and_subtraction(tmp_path, perkinelmer_file):
    source = decomposed(perkinelmer_file)
    target = worked_on(perkinelmer_file)
    anchors, subtraction = target.anchors(), target.subtraction
    interpolation, snap = target.baseline_interpolation, target.snap_to_spectrum

    applied = target.apply_template(saved_template(source, tmp_path), keep_baseline=True)

    assert target.anchors() == anchors  # their ids too
    assert target.subtraction is subtraction  # not computed again
    assert (target.baseline_interpolation, target.snap_to_spectrum) == (interpolation, snap)
    assert interpolation != source.baseline_interpolation
    assert [p.center for p in target.peaks()] == [p.center for p in source.peaks()]
    assert target.range_bounds() == source.range_bounds()
    assert applied.anchors_skipped == 0


def test_peaks_only_without_a_baseline_adds_none(tmp_path, perkinelmer_file):
    target = loaded(perkinelmer_file, TARGET)

    target.apply_template(
        saved_template(decomposed(perkinelmer_file), tmp_path), keep_baseline=True
    )

    assert target.anchors() == [] and target.subtraction is None


@pytest.mark.parametrize("keep_baseline", [False, True])
def test_applying_a_template_is_one_undo_step(tmp_path, perkinelmer_file, keep_baseline):
    template = saved_template(decomposed(perkinelmer_file), tmp_path)
    target = worked_on(perkinelmer_file)
    before, fit, subtraction = state(target), target.fit_result, target.subtraction
    earlier = target.undo_action

    target.apply_template(template, keep_baseline=keep_baseline)
    after = state(target)

    assert target.undo_action == Action.APPLY_TEMPLATE
    target.undo()
    assert state(target) == before
    assert target.fit_result is fit and target.subtraction is subtraction
    assert target.undo_action == earlier
    target.redo()
    assert state(target) == after


def test_new_peaks_never_take_an_id_that_meant_another_one(tmp_path, perkinelmer_file):
    source = decomposed(perkinelmer_file)
    target = worked_on(perkinelmer_file)
    old = {peak.id for peak in target.peaks()}

    target.apply_template(saved_template(source, tmp_path))
    ids = [peak.id for peak in target.peaks()]
    added = target.add_peak(3.0, 0.1)

    assert not old & set(ids) and len(set(ids)) == 2 and added not in {*old, *ids}


def test_applying_what_is_there_already_changes_nothing(tmp_path, perkinelmer_file):
    session = decomposed(perkinelmer_file)
    template = saved_template(session, tmp_path)
    session.apply_template(template)  # the baseline, now on the eV axis
    session.fit()
    session.add_anchor(3.1, 0.0)
    session.undo()
    before, fit = state(session), session.fit_result
    undoable, redoable = session.undo_action, session.redo_action

    session.apply_template(saved_template(session, tmp_path))

    assert state(session) == before and session.fit_result is fit
    assert (session.undo_action, session.redo_action) == (undoable, redoable)


def test_saving_a_template_changes_nothing_in_the_work(tmp_path, perkinelmer_file):
    session = decomposed(perkinelmer_file)
    session.save_project(tmp_path / "work.specdecon")
    before, undoable = state(session), session.undo_action

    session.save_template(tmp_path / "work.specdecon-template")

    assert state(session) == before and session.undo_action == undoable
    assert not session.has_unsaved_changes


def test_what_a_template_changes_is_saved_in_the_project(tmp_path, perkinelmer_file):
    target = loaded(perkinelmer_file, TARGET)
    target.save_project(tmp_path / "work.specdecon")

    target.apply_template(saved_template(decomposed(perkinelmer_file), tmp_path))

    assert target.has_unsaved_changes
    target.save_project(tmp_path / "work.specdecon")
    fresh = AnalysisSession()
    fresh.open_project(tmp_path / "work.specdecon")
    assert everything_visible(fresh) == everything_visible(target)


def test_a_template_holds_no_spectrum_and_nothing_about_it(tmp_path, perkinelmer_file):
    session = decomposed(perkinelmer_file)
    path = tmp_path / "t.specdecon-template"

    session.save_template(path)

    text = path.read_text(encoding="utf-8")
    assert len(text) < 3000  # the spectrum has 601 points
    for told in ("wavelength_nm", "absorbance", SOURCE, session.spectrum.metadata.analyst):
        assert told and told not in text


@pytest.mark.parametrize("saved_on", [AxisUnit.NM, AxisUnit.CM1, AxisUnit.EV])
def test_anchors_are_the_same_places_whatever_axis_they_were_saved_on(
    tmp_path, perkinelmer_file, saved_on
):
    source = loaded(perkinelmer_file, SOURCE)
    source.set_axis(saved_on)
    to_x = {AxisUnit.NM: lambda nm: nm, AxisUnit.EV: lambda nm: EV_TIMES_NM / nm,
            AxisUnit.CM1: lambda nm: 1e7 / nm}[saved_on]
    for nm in NM:
        source.add_anchor(to_x(nm), 0.0)
    source.add_peak(to_x(420.0), 0.3)
    template = saved_template(source, tmp_path)
    target = loaded(perkinelmer_file, TARGET)

    target.apply_template(template)
    target.set_axis(AxisUnit.NM)

    assert anchor_places(target) == pytest.approx(list(NM), rel=1e-12)
    assert [a.y for a in target.anchors()] == pytest.approx(list(TARGET_A))


def test_a_custom_axis_comes_with_its_labels_and_places(tmp_path, perkinelmer_file):
    source = loaded(perkinelmer_file, SOURCE)
    source.set_custom_axis("1/λ", "inverse wavelength", "nm⁻¹")
    source.set_y_formula("2*A")
    source.set_range(1 / 600, 1 / 250)
    for nm in (600.0, 420.0, 250.0):
        source.add_anchor(1 / nm, 0.0)
    source.subtract_baseline()
    source.add_peak(1 / 420, 0.4)
    template = saved_template(source, tmp_path)

    again = loaded(perkinelmer_file, SOURCE)
    again.apply_template(template)
    target = loaded(perkinelmer_file, TARGET)
    target.apply_template(template)

    assert again.fit_axis == source.fit_axis and again.y_formula == "2*A"
    assert again.range_bounds() == source.range_bounds()
    assert again.range_mask().tolist() == source.range_mask().tolist()
    assert again.peaks() == source.peaks()
    assert anchor_places(again) == pytest.approx(anchor_places(source), rel=1e-12)
    assert again.subtraction.subtracted == pytest.approx(source.subtraction.subtracted)
    assert [a.y for a in target.anchors()] == pytest.approx(
        [2 * 0.05703, 2 * 0.685504, 2 * 1.019947]  # ascending 1/λ
    )


# A spectrum that lacks something the template needs


def cut(perkinelmer_file, tmp_path, shortest, longest, every=1):
    """A session on the target spectrum's points from shortest to longest nm, as CSV."""
    data = perkinelmer_file(TARGET).read_text(encoding="ascii").split("#DATA")[1].split()
    rows = [(x.replace(",", "."), a.replace(",", ".")) for x, a in zip(data[::2], data[1::2])]
    kept = [row for row in rows if shortest <= float(row[0]) <= longest]
    path = tmp_path / "cut.csv"
    path.write_text("".join(f"{x},{a}\n" for x, a in kept[::every]), encoding="ascii")
    session = AnalysisSession()
    session.load(path)
    return session


def unranged(perkinelmer_file):
    """The anchors of decomposed() and two peaks put at 2.9 and 3.6 eV, on the whole
    spectrum."""
    session = decomposed(perkinelmer_file)
    session.reset_range()
    for peak, center in zip(session.peaks(), (2.9, 3.6)):
        session.set_peak_value(peak.id, PeakParameter.CENTER, center)
    return session


@pytest.mark.parametrize(
    ("shortest", "longest", "left_out", "kept"),
    [(280, 800, 1, (300.0, 420.0, 600.0)), (280, 500, 2, (300.0, 420.0)),
     (250, 600, 0, NM)],
    ids=["one", "two", "anchors at the very ends"],
)
def test_anchors_outside_the_spectrum_are_left_out_and_counted(
    tmp_path, perkinelmer_file, shortest, longest, left_out, kept
):
    template = saved_template(unranged(perkinelmer_file), tmp_path)
    target = cut(perkinelmer_file, tmp_path, shortest, longest)

    applied = target.apply_template(template)

    assert applied.anchors_skipped == left_out
    assert anchor_places(target) == pytest.approx([EV_TIMES_NM / nm for nm in reversed(kept)])
    expected = [a for nm, a in zip(NM, TARGET_A) if nm in kept]
    assert [a.y for a in target.anchors()] == pytest.approx(list(reversed(expected)))
    assert target.subtraction is not None


def refused(target, template, reason, **options):
    """Applying must fail for this reason and leave everything, the history too."""
    target.add_peak(float(target.x_values()[len(target.x_values()) // 2]), 0.1)
    target.add_peak(float(target.x_values()[len(target.x_values()) // 3]), 0.1)
    target.undo()
    before, history = state(target), (target.undo_action, target.redo_action)

    with pytest.raises(TemplateError) as caught:
        target.apply_template(template, **options)

    assert caught.value.reason is reason
    assert state(target) == before
    assert (target.undo_action, target.redo_action) == history
    return caught.value.details


def test_a_working_range_beyond_the_data_is_refused(tmp_path, perkinelmer_file):
    template = saved_template(decomposed(perkinelmer_file), tmp_path)  # to 4.8 eV, 258 nm

    for options in ({}, {"keep_baseline": True}):
        target = cut(perkinelmer_file, tmp_path, 280, 800)
        details = refused(target, template, TemplateErrorReason.RANGE_OUTSIDE_DATA, **options)
        assert details == {"low": "280", "high": "800"}


def test_a_working_range_with_too_few_points_is_refused(tmp_path, perkinelmer_file):
    source = loaded(perkinelmer_file, SOURCE)
    source.set_axis(AxisUnit.NM)
    source.set_range(501.0, 502.0)
    source.add_peak(501.5, 0.1)
    sparse = cut(perkinelmer_file, tmp_path, 200, 800, every=5)

    refused(sparse, saved_template(source, tmp_path), TemplateErrorReason.RANGE_TOO_FEW_POINTS)


def test_a_peak_outside_the_data_is_refused_by_number(tmp_path, perkinelmer_file):
    template = saved_template(unranged(perkinelmer_file), tmp_path)  # 2.9 and 3.6 eV
    target = cut(perkinelmer_file, tmp_path, 400, 800)  # up to 3.1 eV

    details = refused(
        target, template, TemplateErrorReason.PEAK_OUTSIDE_DATA, keep_baseline=True
    )

    assert details == {"peaks": "2", "low": "400", "high": "800"}


def test_fewer_than_two_anchors_in_the_data_is_refused(tmp_path, perkinelmer_file):
    template = saved_template(unranged(perkinelmer_file), tmp_path)
    target = cut(perkinelmer_file, tmp_path, 320, 560)  # of the anchors only 420 nm

    details = refused(target, template, TemplateErrorReason.TOO_FEW_ANCHORS)

    assert details == {"inside": 1, "total": 4, "low": "320", "high": "560"}
    # The peaks alone need no anchors.
    target.apply_template(template, keep_baseline=True)
    assert len(target.peaks()) == 2


def test_a_template_with_one_anchor_places_it_and_subtracts_nothing(
    tmp_path, perkinelmer_file
):
    source = loaded(perkinelmer_file, SOURCE)
    source.add_anchor(EV_TIMES_NM / 420, 0.0)
    source.add_peak(2.9, 0.1)
    target = worked_on(perkinelmer_file)

    target.apply_template(saved_template(source, tmp_path))

    assert [a.y for a in target.anchors()] == pytest.approx([0.685504])
    assert target.subtraction is None


@pytest.mark.parametrize("keep_baseline", [False, True])
def test_a_template_without_anchors_leaves_the_baseline_there_is(
    tmp_path, perkinelmer_file, keep_baseline
):
    source = loaded(perkinelmer_file, SOURCE)
    source.add_peak(2.9, 0.1)
    target = worked_on(perkinelmer_file)
    anchors, subtraction = target.anchors(), target.subtraction

    target.apply_template(saved_template(source, tmp_path), keep_baseline=keep_baseline)

    assert target.anchors() == anchors and target.subtraction is subtraction
    assert [p.center for p in target.peaks()] == [2.9]


def test_peaks_only_is_refused_for_a_baseline_drawn_for_another_y(tmp_path, perkinelmer_file):
    source = decomposed(perkinelmer_file)
    source.set_y_formula("2*A")  # removes baseline and peaks
    source.add_peak(2.9, 0.3)
    template = saved_template(source, tmp_path)

    details = refused(
        worked_on(perkinelmer_file), template, TemplateErrorReason.Y_FORMULA_DIFFERS,
        keep_baseline=True,
    )

    assert details == {"formula": "2*A", "current": "A"}
    # Without a baseline of the user's own there is nothing in the way.
    bare = loaded(perkinelmer_file, TARGET)
    bare.apply_template(template, keep_baseline=True)
    assert bare.y_formula == "2*A"


def test_a_y_formula_without_values_here_is_refused(tmp_path, perkinelmer_file):
    source = loaded(perkinelmer_file, SOURCE)
    source.set_y_formula("A*sqrt(λ-700)")
    source.add_peak(1.6, 0.1)

    refused(
        cut(perkinelmer_file, tmp_path, 200, 600),
        saved_template(source, tmp_path),
        TemplateErrorReason.Y_FORMULA_NO_VALUES,
    )


def test_an_anchor_where_the_y_formula_has_no_value_is_refused(tmp_path, perkinelmer_file):
    source = loaded(perkinelmer_file, SOURCE)
    source.set_y_formula("A*sqrt(λ-275)")  # nothing below 275 nm
    source.set_snap_to_spectrum(False)
    for nm in (250.0, 420.0, 600.0):
        source.add_anchor(EV_TIMES_NM / nm, 0.0)
    source.add_peak(2.9, 0.1)

    refused(
        worked_on(perkinelmer_file),
        saved_template(source, tmp_path),
        TemplateErrorReason.ANCHOR_NO_Y,
    )


def test_an_x_formula_that_is_no_axis_here_is_refused(tmp_path, perkinelmer_file):
    source = cut(perkinelmer_file, tmp_path, 280, 800)
    source.set_custom_axis("(λ-250)^2")  # turns at 250 nm
    source.add_peak(40000.0, 0.1)

    details = refused(
        worked_on(perkinelmer_file),
        saved_template(source, tmp_path),
        TemplateErrorReason.X_FORMULA_UNUSABLE,
    )

    assert details == {"formula": "(λ-250)^2"}


def test_without_a_spectrum_there_is_nothing_to_save_or_apply_to(tmp_path, perkinelmer_file):
    template = saved_template(decomposed(perkinelmer_file), tmp_path)

    with pytest.raises(NoSpectrumError):
        AnalysisSession().apply_template(template)
    with pytest.raises(NoSpectrumError):
        AnalysisSession().save_template(tmp_path / "none.specdecon-template")


# Saving that fails


def test_a_template_needs_peaks(tmp_path, perkinelmer_file):
    path = tmp_path / "t.specdecon-template"
    path.write_text("kept")

    with pytest.raises(TemplateError) as caught:
        loaded(perkinelmer_file, SOURCE).save_template(path)

    assert caught.value.reason is TemplateErrorReason.NO_PEAKS
    assert path.read_text() == "kept"


def test_a_template_that_cannot_be_written_says_so(tmp_path, perkinelmer_file):
    with pytest.raises(TemplateError) as caught:
        decomposed(perkinelmer_file).save_template(tmp_path / "no such folder" / "t")

    assert caught.value.reason is TemplateErrorReason.CANNOT_WRITE
    assert caught.value.details["system_message"]


# Files that are not usable templates


def put(*keys, value):
    def change(document):
        for key in keys[:-1]:
            document = document[key]
        document[keys[-1]] = value

    return change


DAMAGE = {
    "no version": lambda d: d.pop("version"),
    "version zero": put("version", value=0),
    "no peaks entry": lambda d: d.pop("peaks"),
    "no peaks": put("peaks", value=[]),
    "unknown shape": put("peaks", 0, "shape", value="square"),
    "negative width": put("peaks", 0, "fwhm", value=-1.0),
    "text for a number": put("peaks", 0, "center", value="2.9"),
    "ids out of order": put("peaks", 0, "id", value=9),
    "unknown axis": put("axis", value="kelvin"),
    "custom axis without a formula": put("axis", value="custom"),
    "formula that is no arithmetic": put("y_formula", value="import os"),
    "no range": lambda d: d.pop("working_range"),
    "range end at zero": put("working_range", "short_end", value={"value": 0, "unit": "eV"}),
    "bad custom range end": put(
        "working_range", "short_end",
        value={"value": 1.0, "unit": "custom", "formula": "open()"},
    ),
    "unknown interpolation": put("baseline", "interpolation", value="Bezier"),
    "snap not a flag": put("baseline", "snap_to_spectrum", value=1),
    "anchors not a list": put("baseline", "anchor_energies_ev", value=2.5),
    "anchor below zero": put("baseline", "anchor_energies_ev", value=[-2.5, 3.0]),
    "two anchors at one place": put("baseline", "anchor_energies_ev", value=[2.5, 2.5]),
    "threshold not a number": put("saturation_threshold", value=True),
}


def template_document(perkinelmer_file, tmp_path):
    path = tmp_path / "good.specdecon-template"
    decomposed(perkinelmer_file).save_template(path)
    return json.loads(path.read_text(encoding="utf-8"))


def refused_reading(path):
    with pytest.raises(TemplateError) as caught:
        read_template(path)
    assert caught.value.path == Path(path)
    return caught.value


@pytest.mark.parametrize("damage", DAMAGE.values(), ids=DAMAGE.keys())
def test_a_damaged_template_is_refused(tmp_path, perkinelmer_file, damage):
    document = template_document(perkinelmer_file, tmp_path)
    damage(document)
    path = tmp_path / "damaged.specdecon-template"
    path.write_text(json.dumps(document), encoding="utf-8")

    assert refused_reading(path).reason is TemplateErrorReason.DAMAGED


@pytest.mark.parametrize(
    "content", [b"", b"not JSON", b'{"format": "SpecDecon templ', b"\xff\xfe\x00", b"NaN"],
    ids=["empty", "text", "cut off", "binary", "NaN"],
)
def test_a_file_that_is_not_json_is_refused_as_damaged(tmp_path, content):
    path = tmp_path / "broken.specdecon-template"
    path.write_bytes(content)

    assert refused_reading(path).reason is TemplateErrorReason.DAMAGED


def test_a_newer_template_format_is_refused_by_name(tmp_path, perkinelmer_file):
    document = template_document(perkinelmer_file, tmp_path)
    document.update(version=7, peaks="in a new form")
    path = tmp_path / "newer.specdecon-template"
    path.write_text(json.dumps(document), encoding="utf-8")

    error = refused_reading(path)

    assert error.reason is TemplateErrorReason.NEWER_VERSION
    assert error.details == {"version": 7, "supported": 4}


def test_a_project_is_not_a_template_and_the_other_way_round(tmp_path, perkinelmer_file):
    session = decomposed(perkinelmer_file)
    project, template = tmp_path / "a.specdecon", tmp_path / "a.specdecon-template"
    session.save_project(project)
    session.save_template(template)

    assert refused_reading(project).reason is TemplateErrorReason.NOT_TEMPLATE
    with pytest.raises(ProjectError) as caught:
        session.open_project(template)
    assert caught.value.reason is ProjectErrorReason.NOT_PROJECT


def test_a_missing_template_file_is_refused(tmp_path):
    error = refused_reading(tmp_path / "nowhere")

    assert error.reason is TemplateErrorReason.CANNOT_OPEN
    assert error.details["system_message"]


def test_a_template_saved_by_this_version_goes_on_opening(perkinelmer_file):
    """Never rewrite the fixture to make this pass: later versions must read the files users
    have. (scripts/make_old_format_fixtures.py made it, once, from a made-up spectrum.)"""
    template = read_template(FIXTURES / "templates" / "version-1.specdecon-template")
    session = loaded(perkinelmer_file, TARGET)

    session.apply_template(template)

    assert session.range_bounds() == (2.2, 4.8)
    assert session.saturation_threshold == 3.0
    assert session.baseline_interpolation is BaselineInterpolation.BSPLINE
    assert session.snap_to_spectrum
    assert anchor_places(session) == [2.2, 2.5, 3.2, 4.8]
    assert session.subtraction is not None
    assert [(p.id, p.shape, p.center, p.height, p.fwhm, p.lorentzian_fraction, p.locked)
            for p in session.peaks()] == [
        (1, PeakShape.GAUSSIAN, 2.9, 0.2, 0.45, None, {PeakParameter.CENTER}),
        (2, PeakShape.VOIGT, 3.6, 0.1, 0.6, 0.5, set()),
    ]

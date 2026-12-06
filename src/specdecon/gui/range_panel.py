"""Side panel for the working range, the saturation threshold and the Y and X formulas.

It only shows the session's state and calls session operations. After each one it
emits a signal so that the window redraws from the session.
"""

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from specdecon.core import AnalysisSession, FormulaError, InputError, LampStepStatus
from specdecon.core.custom_axis import MAX_LABEL_LENGTH
from specdecon.core.labels import CUSTOM_AXIS_LABEL, format_lamp_step, format_setting
from specdecon.error_text import error_text
from specdecon.gui.axis_text import unit_text
from specdecon.gui.fields import (
    on_edit,
    parse_number,
    set_text,
    show_text,
    text_field,
    text_label,
)
from specdecon.i18n import Translator

_SECTIONS = ("lamp", "range", "saturation", "formula", "x_formula")
_PREFERRED_WIDTH = 297


class RangePanel(QWidget):
    changed = Signal()  # redraw; the plot coordinates are the same
    coordinates_changed = Signal()  # redraw, and fit the view to the new x or y values

    def __init__(
        self,
        session: AnalysisSession,
        translator: Translator,
        confirm_removing_peaks: Callable[[], bool],  # asked before an X formula does
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator
        self._confirm_removing_peaks = confirm_removing_peaks
        self._errors: dict[str, InputError | FormulaError] = {}
        self._captions: list[tuple[QLabel | QPushButton, str]] = []
        self._error_labels = {section: text_label("error") for section in _SECTIONS}
        for label in self._error_labels.values():
            label.setStyleSheet("color: #b00020;")
        layout = QVBoxLayout(self)

        # The lamp-change step, at the top: shown only while there is something to say
        self._lamp_note = text_label("note")
        self._lamp_note.setStyleSheet("color: #8a4b00; background: #fff1d6; padding: 4px;")
        self.lamp_correct = self._button("lamp.correct")
        self.lamp_correct.clicked.connect(
            lambda _checked=False: self._apply("lamp", self._session.correct_lamp_step)
        )
        self.lamp_remove = self._button("lamp.remove")
        self.lamp_remove.clicked.connect(
            lambda _checked=False: self._apply("lamp", self._session.remove_lamp_correction)
        )
        for button in (self.lamp_correct, self.lamp_remove):
            # Even on macOS, so that a click first submits what is still being typed:
            # the redraw after the operation would drop it.
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for widget in (self._lamp_note, self.lamp_correct, self.lamp_remove):
            layout.addWidget(widget)
        layout.addWidget(self._error_labels["lamp"])

        # Working range
        self._range_title = self._heading()
        self.range_low = text_field()
        self.range_high = text_field()
        form = QFormLayout()
        for key, field in (("range_low", self.range_low), ("range_high", self.range_high)):
            form.addRow(self._caption(f"settings.{key}"), field)
        self.range_reset = self._button("settings.range_reset")
        self.range_reset.clicked.connect(self._reset_range)
        layout.addWidget(self._range_title)
        layout.addWidget(self._caption("settings.range_hint"))
        layout.addLayout(form)
        layout.addWidget(self.range_reset)
        layout.addWidget(self._error_labels["range"])
        for bound, field in (("low", self.range_low), ("high", self.range_high)):
            on_edit(field, lambda bound=bound, field=field: self._enter_bound(bound, field))

        # Saturation
        self.threshold = text_field()
        self._saturation_count = text_label("note")
        layout.addSpacing(12)
        layout.addWidget(self._heading("settings.saturation"))
        layout.addWidget(self.threshold)
        layout.addWidget(self._caption("settings.saturation_hint"))
        layout.addWidget(self._saturation_count)
        layout.addWidget(self._error_labels["saturation"])
        on_edit(self.threshold, self._enter_threshold)

        # Y formula
        self.formula = text_field()
        row, self.insert_lambda = self._formula_line("settings.formula_prefix", self.formula)
        self._formula_note = text_label("note")
        layout.addSpacing(12)
        layout.addWidget(self._heading("settings.formula"))
        layout.addLayout(row)
        layout.addWidget(self._caption("settings.formula_hint"))
        layout.addWidget(self._formula_note)
        layout.addWidget(self._error_labels["formula"])
        on_edit(self.formula, self._enter_formula)

        # Custom X axis: a formula, and what the axis is to be called
        self.x_formula = text_field()
        x_row, self.insert_x_lambda = self._formula_line(
            "settings.x_formula_prefix", self.x_formula
        )
        self.x_name, self.x_unit = text_field(), text_field()
        labels_form = QFormLayout()
        for key, field in (("x_name", self.x_name), ("x_unit", self.x_unit)):
            field.setMaxLength(MAX_LABEL_LENGTH)
            labels_form.addRow(self._caption(f"settings.{key}"), field)
        self._x_note = text_label("note")
        self._x_note.setStyleSheet("color: #8a4b00; background: #fff1d6; padding: 4px;")
        layout.addSpacing(12)
        layout.addWidget(self._heading("settings.x_formula"))
        layout.addLayout(x_row)
        layout.addWidget(self._caption("settings.x_formula_hint"))
        layout.addWidget(self._x_note)
        layout.addWidget(self._error_labels["x_formula"])
        layout.addLayout(labels_form)
        layout.addWidget(self._caption("settings.x_labels_hint"))
        for part, field in self._x_fields().items():
            on_edit(field, lambda part=part, field=field: self._enter_x_axis({part: field.text()}))
        layout.addStretch()

    def _formula_line(self, prefix_key: str, field: QLineEdit):
        """"Y =", the formula's field and a button that types λ into it."""
        insert = self._button(text="λ")
        # The cursor stays in the formula, so clicking does not submit half a formula.
        insert.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        insert.setFixedWidth(40)
        insert.clicked.connect(lambda: field.insert("λ"))
        row = QHBoxLayout()
        prefix = QLabel()  # not wrapped: it is part of the formula's line
        self._captions.append((prefix, prefix_key))
        for widget in (prefix, field, insert):
            row.addWidget(widget)
        return row, insert

    def _x_fields(self) -> dict[str, QLineEdit]:
        return {"formula": self.x_formula, "name": self.x_name, "unit": self.x_unit}

    def sizeHint(self) -> QSize:
        # As for PeaksPanel: Qt would widen the panel for its long texts, squeezing
        # the plot, and the width would change as they change.
        return QSize(_PREFERRED_WIDTH, super().sizeHint().height())

    # Operations

    def commit_edits(self) -> bool:
        """Submit the values still being typed. False if any of them was refused.

        Needed before an action that does not take the focus, such as a toolbar button.
        """
        # All are read first: the redraw after any operation puts the session's values
        # back into the fields.
        bounds = {
            bound: field.text()
            for bound, field in (("low", self.range_low), ("high", self.range_high))
            if _take_edit(field)
        }
        threshold = self.threshold.text() if _take_edit(self.threshold) else None
        formula = self.formula.text() if _take_edit(self.formula) else None
        x_axis = {
            part: field.text() for part, field in self._x_fields().items() if _take_edit(field)
        }

        done = []
        before = self._coordinates()
        if bounds:  # together: one at a time, the first could cross the old other bound
            done.append(self._run("range", self._set_typed_bounds(bounds)))
        if threshold is not None:
            done.append(self._run("saturation", self._set_typed_threshold(threshold)))
        if formula is not None:
            done.append(self._run("formula", lambda: self._session.set_y_formula(formula)))
        if x_axis:
            done.append(self._set_typed_x_axis(x_axis))
        if done:
            self._emit_after(before)
        return all(done)

    def set_range(self, low: float | None, high: float | None) -> None:
        """Set bounds in the current axis unit; None keeps that bound."""
        self._apply("range", lambda: self._session.set_range(low, high))

    def _reset_range(self) -> None:
        self._apply("range", self._session.reset_range)

    def _enter_bound(self, bound: str, field: QLineEdit) -> None:
        self._apply("range", self._set_typed_bounds({bound: field.text()}))

    def _enter_threshold(self) -> None:
        self._apply("saturation", self._set_typed_threshold(self.threshold.text()))

    def _enter_formula(self) -> None:
        before = self._coordinates()
        self._run("formula", lambda: self._session.set_y_formula(self.formula.text()))
        self._emit_after(before)

    def _enter_x_axis(self, typed: dict[str, str]) -> None:
        before = self._coordinates()
        self._set_typed_x_axis(typed)
        self._emit_after(before)

    def _set_typed_x_axis(self, typed: dict[str, str]) -> bool:
        """Give the custom axis what was typed ("formula", "name", "unit"), keeping the
        rest. False if it was refused, or the user chose to keep the peaks. No redraw.
        """
        axis = self._session.fit_axis
        parts = {"formula": axis.formula, "name": axis.name, "unit": axis.unit_name, **typed}
        kept_peaks = False

        def operation() -> None:
            nonlocal kept_peaks
            if self._session.peaks() and parts["formula"].strip() != axis.formula:
                # Only a formula that works is worth asking about.
                self._session.check_custom_axis(parts["formula"])
                if not self._confirm_removing_peaks():
                    kept_peaks = True
                    return
            self._session.set_custom_axis(parts["formula"], parts["name"], parts["unit"])

        return self._run("x_formula", operation) and not kept_peaks

    def _set_typed_bounds(self, texts: dict[str, str]):
        """The operation that gives the range the typed bounds: "low", "high" or both."""
        return lambda: self._session.set_range(
            **{bound: parse_number(text) for bound, text in texts.items()}
        )

    def _set_typed_threshold(self, text: str):
        text = text.strip()  # a blank field means no threshold
        return lambda: self._session.set_saturation_threshold(
            parse_number(text) if text else None
        )

    def _apply(self, section: str, operation) -> None:
        self._run(section, operation)
        self.changed.emit()

    def _run(self, section: str, operation) -> bool:
        """Do the operation and keep why it was refused, if it was. No redraw."""
        try:
            operation()
        except (InputError, FormulaError) as error:
            self._errors[section] = error
            return False
        self._errors.pop(section, None)
        return True

    def _coordinates(self) -> tuple:
        axis = self._session.fit_axis
        return axis.unit, axis.formula, self._session.y_formula

    def _emit_after(self, coordinates_before: tuple) -> None:
        same = self._coordinates() == coordinates_before
        (self.changed if same else self.coordinates_changed).emit()

    def clear_error(self, section: str) -> None:
        self._errors.pop(section, None)

    def clear_errors(self) -> None:
        self._errors.clear()

    # Drawing

    def retranslate(self) -> None:
        for widget, key in self._captions:
            widget.setText(self._translator(key))
        self.threshold.setPlaceholderText(self._translator("settings.saturation_off"))
        for button in (self.insert_lambda, self.insert_x_lambda):
            button.setToolTip(self._translator("settings.formula_insert_lambda"))
        self.x_name.setPlaceholderText(CUSTOM_AXIS_LABEL)  # as it will be on the plot
        self.refresh()

    def refresh(self) -> None:
        tr = self._translator
        session = self._session
        loaded = session.spectrum is not None
        for widget in (self.range_low, self.range_high, self.range_reset, self.threshold):
            widget.setEnabled(loaded)
        axis = session.fit_axis
        self._range_title.setText(tr("settings.range", unit=unit_text(tr, axis)))
        low, high = session.range_bounds() if loaded else (None, None)
        show_text(self.range_low, "" if low is None else format_setting(low))
        show_text(self.range_high, "" if high is None else format_setting(high))
        threshold = session.saturation_threshold
        show_text(self.threshold, "" if threshold is None else format_setting(threshold))
        # A refused formula stays in the field, so that the user can correct it.
        if "formula" not in self._errors:
            show_text(self.formula, session.y_formula)
        if "x_formula" not in self._errors:
            show_text(self.x_formula, axis.formula)
        show_text(self.x_name, axis.name)
        show_text(self.x_unit, axis.unit_name)
        for field in (self.x_name, self.x_unit):
            field.setEnabled(axis.is_custom)  # they name a formula's axis
        dropped = session.dropped_x_formula
        set_text(
            self._x_note,
            "" if dropped is None else tr("settings.x_formula_dropped", formula=dropped),
        )

        self._refresh_lamp_step()
        set_text(
            self._saturation_count,
            tr("settings.saturation_count", count=int(session.saturated_mask().sum()))
            if loaded and threshold is not None
            else "",
        )
        undefined = int(session.undefined_mask().sum()) if loaded else 0
        # A formula kept from another file may have no value anywhere on this one.
        nowhere = loaded and undefined == len(session.spectrum.absorbance)
        set_text(
            self._formula_note,
            tr("settings.formula_undefined", count=undefined)
            if undefined and not nowhere
            else "",
        )
        messages = {section: error_text(tr, error) for section, error in self._errors.items()}
        if nowhere:  # shown as a warning, unless a refused formula has something to say
            messages.setdefault("formula", tr("settings.formula_no_values"))
        for section, label in self._error_labels.items():
            set_text(label, messages.get(section, ""))

    def _refresh_lamp_step(self) -> None:
        correction = self._session.lamp_correction
        step = self._session.lamp_step()
        found = step is not None and step.status is LampStepStatus.FOUND
        if correction is not None:
            note = self._lamp_message("lamp.applied", step.at_nm, correction)
        elif found:
            note = self._lamp_message("lamp.found", step.at_nm, step.size)
        elif step is None or step.status is LampStepStatus.NONE:
            note = ""
        else:
            reason = self._translator(f"lamp.reason.{step.status.value}")
            note = self._translator(
                "lamp.cannot_measure", wavelength=format_setting(step.at_nm), reason=reason
            )
        set_text(self._lamp_note, note)
        self.lamp_correct.setVisible(correction is None and found)
        self.lamp_remove.setVisible(correction is not None)

    def _lamp_message(self, key: str, wavelength: float, size: float) -> str:
        return self._translator(
            key, size=format_lamp_step(size), wavelength=format_setting(wavelength)
        )

    # What is on screen, for tests.

    def lamp_text(self) -> str:
        return self._lamp_note.text()

    def error_text(self, section: str) -> str:
        return self._error_labels[section].text()

    def saturation_count_text(self) -> str:
        return self._saturation_count.text()

    def formula_note_text(self) -> str:
        return self._formula_note.text()

    def x_note_text(self) -> str:
        return self._x_note.text()

    # Construction

    def _caption(self, key: str) -> QLabel:
        label = QLabel(objectName="caption", wordWrap=True)
        self._captions.append((label, key))
        return label

    def _heading(self, key: str | None = None) -> QLabel:
        label = QLabel(wordWrap=True, objectName="caption")
        label.setStyleSheet("font-weight: bold;")
        if key is not None:
            self._captions.append((label, key))
        return label

    def _button(self, key: str | None = None, text: str = "") -> QPushButton:
        button = QPushButton(text)
        # Enter in a field must not press a button.
        button.setAutoDefault(False)
        if key is not None:
            self._captions.append((button, key))
        return button


def _take_edit(field: QLineEdit) -> bool:
    """True if the user changed the field; it then counts as submitted."""
    edited = field.isModified()
    field.setModified(False)
    return edited

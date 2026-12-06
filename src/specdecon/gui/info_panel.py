"""Side panel with the sample name and measurement metadata from the file header."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget

from specdecon.core import AnalysisSession, Spectrum
from specdecon.core.labels import NO_VALUE, format_lamp_step, format_setting
from specdecon.i18n import Translator

# Row order. Each key has a translated caption "info.<key>".
_ROWS = (
    "sample_name",
    "file_name",
    "sheet",  # shown only for a workbook with several sheets
    "measured_at",
    "analyst",
    "instrument",
    "instrument_serial",
    "software",
    "points",
    "range",
    "lamp_change",
    "lamp_correction",  # shown only once one is applied
)
_OPTIONAL_ROWS = ("sheet", "lamp_correction")


class SpectrumInfoPanel(QWidget):
    def __init__(self, session: AnalysisSession, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._session = session
        self._translator = translator

        self._empty_hint = QLabel(wordWrap=True)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self._captions: dict[str, QLabel] = {}
        self._values: dict[str, QLabel] = {}
        for key in _ROWS:
            caption = QLabel(objectName="caption")
            value = QLabel(wordWrap=True)
            # File contents are shown as they are, never interpreted as rich text.
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)  # English only
            form.addRow(caption, value)
            self._captions[key] = caption
            self._values[key] = value

        self._form = form
        layout = QVBoxLayout(self)
        layout.addWidget(self._empty_hint)
        layout.addLayout(form)
        layout.addStretch()

    def retranslate(self) -> None:
        self._empty_hint.setText(self._translator("info.empty"))
        for key, caption in self._captions.items():
            caption.setText(self._translator(f"info.{key}"))
        self.refresh()

    def refresh(self) -> None:
        spectrum = self._session.spectrum
        self._empty_hint.setVisible(spectrum is None)
        texts = {} if spectrum is None else self._describe(spectrum)
        for key, value in self._values.items():
            value.setText(texts.get(key) or NO_VALUE)
        for key in _OPTIONAL_ROWS:
            self._form.setRowVisible(self._values[key], key in texts)
        self._make_room()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._make_room()

    def _make_room(self) -> None:
        """Ask for the height the wrapped texts need at this width. The dock does not by
        itself, and would squeeze them, cutting off lines, when a row is added.
        """
        self.layout().activate()
        self.setMinimumHeight(max(self.layout().totalHeightForWidth(self.width()), 0))

    def value_text(self, key: str) -> str:
        return self._values[key].text()

    def is_row_shown(self, key: str) -> bool:
        return not self._values[key].isHidden()

    def _describe(self, spectrum: Spectrum) -> dict[str, str]:
        tr = self._translator
        metadata = spectrum.metadata
        wavelength = spectrum.wavelength_nm
        texts = {
            "sample_name": metadata.sample_name,
            "file_name": metadata.file_name,
            "analyst": metadata.analyst,
            "instrument": metadata.instrument,
            "instrument_serial": metadata.instrument_serial,
            "software": metadata.software,
            "points": str(len(wavelength)),
            "range": tr(
                "value.nm_range",
                low=format_setting(wavelength[0]),
                high=format_setting(wavelength[-1]),
            ),
        }
        if metadata.sheet_count is not None:
            texts["sheet"] = tr(
                "value.first_sheet", name=metadata.sheet_name, count=metadata.sheet_count
            )
        if metadata.measured_at is not None:
            texts["measured_at"] = metadata.measured_at.strftime("%Y-%m-%d %H:%M")
        if metadata.lamp_change_nm is not None:
            lamp_change = format_setting(metadata.lamp_change_nm)
            texts["lamp_change"] = tr("value.nm", value=lamp_change)
        correction = self._session.lamp_correction
        if correction is not None:
            texts["lamp_correction"] = tr(
                "value.lamp_correction",
                size=format_lamp_step(correction),
                wavelength=format_setting(metadata.lamp_change_nm),
            )
        return texts

"""The About dialog: the program's name and version, its author, how to cite it, its
license and the way to the notices about the third-party software it is built with."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from specdecon import AUTHOR_CYRILLIC, AUTHOR_LATIN, ORCID, __version__, citation
from specdecon.gui.notices_dialog import NoticesDialog
from specdecon.i18n import Language, Translator

_WIDTH = 440


class AboutDialog(QDialog):
    def __init__(self, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator

        self._name = QLabel("SpecDecon")
        font = self._name.font()
        font.setPointSizeF(font.pointSizeF() * 1.6)
        font.setBold(True)
        self._name.setFont(font)
        self._version = QLabel()
        self._description = QLabel()
        self._author_caption = QLabel()
        self._author = QLabel()
        self._orcid = QLabel(f'ORCID <a href="https://orcid.org/{ORCID}">{ORCID}</a>')
        self._orcid.setOpenExternalLinks(True)
        self._cite_caption = QLabel()
        self._cite_text = QLabel()
        self.citation = QLabel(citation())
        self.citation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_citation_button = QPushButton(autoDefault=False)
        self.copy_citation_button.clicked.connect(self.copy_citation)
        self._license = QLabel()
        self._license_text = QLabel()
        self.notices_dialog = NoticesDialog(translator, self)
        self.notices_button = QPushButton(autoDefault=False)
        self.notices_button.clicked.connect(self.notices_dialog.open)
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        for label in (self._name, self._version, self._description):
            layout.addWidget(label)
        layout.addSpacing(12)
        layout.addWidget(self._author_caption)
        layout.addWidget(self._author)
        layout.addWidget(self._orcid)
        layout.addSpacing(12)
        layout.addWidget(self._cite_caption)
        layout.addWidget(self._cite_text)
        layout.addWidget(self.citation)
        layout.addWidget(self.copy_citation_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(12)
        layout.addWidget(self._license)
        layout.addWidget(self._license_text)
        layout.addSpacing(12)
        layout.addWidget(self.notices_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignRight)
        for label in self.findChildren(QLabel):
            label.setWordWrap(True)
        self.setFixedWidth(_WIDTH)
        self.retranslate()

    def retranslate(self) -> None:
        tr = self._translator
        self.setWindowTitle(tr("about.title"))
        self._version.setText(tr("about.version", version=__version__))
        self._description.setText(tr("about.description"))
        self._author_caption.setText(tr("about.author"))
        names = [AUTHOR_CYRILLIC, AUTHOR_LATIN]  # the interface language's spelling first
        if tr.language is Language.EN:
            names.reverse()
        self._author.setText("\n".join(names))
        self._cite_caption.setText(tr("about.cite"))
        self._cite_text.setText(tr("about.cite_text"))
        self.copy_citation_button.setText(tr("about.copy_citation"))
        self._license.setText(tr("about.license"))
        self._license_text.setText(tr("about.license_text"))
        self.notices_button.setText(tr("about.notices"))
        self.close_button.setText(tr("about.close"))
        self.notices_dialog.retranslate()
        self.adjustSize()

    def copy_citation(self) -> None:
        QGuiApplication.clipboard().setText(citation())

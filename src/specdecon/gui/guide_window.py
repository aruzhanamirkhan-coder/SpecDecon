"""Help → User guide: the guide's pages, shown in a window of the program.

In the program, and not the system's browser, because a single-file build unpacks itself
into a folder that is removed when it ends. The pages are in help/ (see help_pages.py),
one set for each language; the window follows the language switch.
"""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QTextDocument
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout

from specdecon import help_pages
from specdecon.i18n import Translator

_SIZE = (900, 720)
_WEB = ("http", "https")
PICTURE_WIDTH = 720  # what the pages say (width="…"); the pictures are larger than that


class _Browser(QTextBrowser):
    def loadResource(self, kind, url):
        """A picture that is larger than it is shown, scaled once and smoothly: Qt would
        scale it again at every drawing, and roughly, and small print would be lost."""
        resource = super().loadResource(kind, url)
        if kind != QTextDocument.ResourceType.ImageResource:
            return resource
        image = QImage.fromData(resource)
        wanted = round(PICTURE_WIDTH * self.devicePixelRatioF())
        if image.isNull() or image.width() <= wanted:
            return image
        return image.scaledToWidth(wanted, Qt.TransformationMode.SmoothTransformation)


class GuideWindow(QDialog):
    def __init__(self, translator: Translator, parent=None) -> None:
        super().__init__(parent)  # not modal: the guide is read beside the work
        self._translator = translator
        self.browser = _Browser()
        self.browser.setOpenLinks(False)  # a link is followed here, or in the system's browser
        self.browser.anchorClicked.connect(self._follow)
        # Its own menu would be in English only.
        self.browser.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.back_button = QPushButton(autoDefault=False)
        self.back_button.clicked.connect(self.browser.backward)
        self.back_button.setEnabled(False)
        self.browser.backwardAvailable.connect(self.back_button.setEnabled)
        self.contents_button = QPushButton(autoDefault=False)
        self.contents_button.clicked.connect(self._show_contents)
        self.close_button = QPushButton(autoDefault=False)
        self.close_button.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.back_button)
        buttons.addWidget(self.contents_button)
        buttons.addStretch()
        buttons.addWidget(self.close_button)
        layout = QVBoxLayout(self)
        layout.addLayout(buttons)
        layout.addWidget(self.browser)
        self.resize(*_SIZE)
        self.retranslate()

    def show_guide(self) -> None:
        """Bring the window up, at the contents the first time."""
        if self.browser.source().isEmpty():
            self._show_contents()
        self.show()
        self.raise_()
        self.activateWindow()

    def retranslate(self) -> None:
        tr = self._translator
        self.setWindowTitle(tr("manual.title"))
        self.back_button.setText(tr("manual.back"))
        self.contents_button.setText(tr("manual.contents"))
        self.close_button.setText(tr("manual.close"))
        source = self.browser.source()
        if not source.isEmpty():  # the same page, in the new language
            kind, _ = help_pages.kind_and_language(source.toLocalFile())
            self._open(help_pages.page(kind, tr.language))

    # What is on screen, for tests and the smoke run.

    def picture_names(self) -> list[str]:
        """The pictures of the page shown, as the page names them."""
        names, block = [], self.browser.document().begin()
        while block.isValid():
            pieces = block.begin()
            while not pieces.atEnd():
                format = pieces.fragment().charFormat()
                if format.isImageFormat():
                    names.append(format.toImageFormat().name())
                pieces += 1
            block = block.next()
        return names

    def picture(self, name: str) -> QImage:
        """A picture of the page as the window loads it; null if it is missing."""
        link = self.browser.source().resolved(QUrl(name))
        image = self.browser.loadResource(QTextDocument.ResourceType.ImageResource, link)
        return image if isinstance(image, QImage) else QImage()

    def _show_contents(self) -> None:
        self._open(help_pages.page(help_pages.GUIDE, self._translator.language))

    def _open(self, path: Path) -> None:
        self.browser.setSource(QUrl.fromLocalFile(str(path)))

    def _follow(self, link: QUrl) -> None:
        if link.scheme() in _WEB:
            QDesktopServices.openUrl(link)
        else:
            self.browser.setSource(link)

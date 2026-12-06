"""The user guide's pages: that they exist, are whole, name the buttons as the screen
does, and say what the ticket asks for. Shown by gui/guide_window.py."""

import html
import re
import struct
from html.parser import HTMLParser

import pytest

from specdecon import help_pages
from specdecon.i18n import STRINGS, Language

LANGUAGES = [(Language.RU, 0), (Language.EN, 1)]
BOTH = pytest.mark.parametrize("language, column", LANGUAGES, ids=["ru", "en"])


class Page(HTMLParser):
    """What the tests need to know of a guide page."""

    def __init__(self, text):
        super().__init__()
        self.images, self.links, self.anchors, self.names, self.headings = [], [], [], [], []
        self._ui, self._heading = None, None
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "img":
            self.images.append(attributes["src"])
            assert attributes.get("alt"), f"a picture without a description: {attributes}"
        elif tag == "a" and "href" in attributes:
            self.links.append(attributes["href"])
        elif tag == "a" and "name" in attributes:
            self.anchors.append(attributes["name"])
        elif tag == "b" and attributes.get("class") == "ui":
            self._ui = ""
        elif tag in ("h2", "h3"):
            self._heading = ""

    def handle_data(self, data):
        if self._ui is not None:
            self._ui += data
        if self._heading is not None:
            self._heading += data

    def handle_endtag(self, tag):
        if tag == "b" and self._ui is not None:
            self.names.append(self._ui)
            self._ui = None
        elif tag in ("h2", "h3") and self._heading is not None:
            self.headings.append(self._heading)
            self._heading = None


def page_text(language):
    return help_pages.page(help_pages.GUIDE, language).read_text(encoding="utf-8")


@BOTH
def test_the_guide_and_the_origin_comparison_exist_in_each_language(language, column):
    for kind in (help_pages.GUIDE, help_pages.ORIGIN):
        path = help_pages.page(kind, language)

        assert path.is_file() and path.stat().st_size > 1000, path


def test_the_origin_comparison_is_the_one_in_docs_and_its_translation():
    ru = help_pages.page(help_pages.ORIGIN, Language.RU).read_text(encoding="utf-8")
    en = help_pages.page(help_pages.ORIGIN, Language.EN).read_text(encoding="utf-8")

    assert "Peak Analyzer" in ru and "Peak Analyzer" in en
    assert "Сравнение с Origin" in ru and "Comparing with Origin" in en
    # The recipe's steps are all in the translation.
    assert re.findall(r"^\d+\. ", ru, re.M) == re.findall(r"^\d+\. ", en, re.M)


@BOTH
def test_every_picture_exists_and_is_a_png_of_its_own_language(language, column):
    page = Page(page_text(language))

    assert len(page.images) >= 8
    for source in page.images:
        assert source.startswith(f"images/{language.value}/"), source
        data = (help_pages.HELP_DIRECTORY / source).read_bytes()
        width, height = struct.unpack(">II", data[16:24])
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and width >= 300 and height >= 50, source


@BOTH
def test_every_link_leads_somewhere(language, column):
    page = Page(page_text(language))

    assert len(page.links) > 8
    for link in page.links:
        if link.startswith("#"):
            assert link[1:] in page.anchors, link
        elif link.startswith("https://"):
            assert re.fullmatch(r"https://[\w.-]+/[\w./-]*", link), link
        else:
            names = {path.name for path in map(help_pages.page_of, [link])}
            assert names, link


@BOTH
def test_a_name_in_bold_ui_type_is_a_name_on_the_screen(language, column):
    page = Page(page_text(language))
    names = set()
    for texts in STRINGS.values():
        name = texts[column].strip()
        names |= {name, name.removesuffix("…")}

    assert len(page.names) > 30
    assert [name for name in page.names if name not in names] == []


@BOTH
def test_the_guide_covers_what_the_ticket_asks_for(language, column):
    page = Page(page_text(language))
    text = page_text(language)

    for anchor in ("workflow", "baseline", "end-200", "peaks", "results", "templates",
                   "project", "origin", "sources"):
        assert anchor in page.anchors, anchor
    # The workflow follows the steps of the step panel.
    for step in ("open", "range", "baseline", "subtract", "add_peaks", "fit", "check", "export"):
        assert f"<b>{html.escape(STRINGS[f'guide.step.{step}'][column])}.</b>" in text, step
    # The marks of the uncertainties.
    for mark in ("†", "‡", "*", "§"):
        assert f"<b>{mark}</b>" in text
    # The two ways at the 200 nm end, and where to read more.
    assert "Zhylkybayeva" in text and "27812" in text
    assert "docs/research/baseline-practice.md" in text
    assert "origin-comparison" in text
    for name in ("Suggest peaks", "Edge bands", "Scattering background"):
        assert STRINGS[{"Suggest peaks": "suggest.button", "Edge bands": "table.edge_toggle",
                        "Scattering background": "background.show"}[name]][column] in page.names
    # The tour is named, so that it can be found again.
    assert STRINGS["action.tour"][column] in page.names
    assert STRINGS["action.user_guide"][column] in page.names


@BOTH
def test_the_guide_does_not_credit_the_author(language, column):
    # The author is credited only in the main places (About, README, CITATION.cff, LICENSE).
    text = page_text(language)

    assert not any(name in text for name in ("Amirkhanova", "Амирханова", "Aruzhan", "Аружан"))

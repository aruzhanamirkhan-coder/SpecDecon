"""Help → User guide: the guide's window."""

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from specdecon import help_pages
from specdecon.i18n import STRINGS, Language


@pytest.fixture
def guide(window):
    window.action_user_guide.trigger()
    return window.guide_window


def test_help_opens_the_guide_in_the_language_of_the_window(window):
    assert window.action_user_guide in window.help_menu.actions()
    assert window.action_user_guide.text() == STRINGS["action.user_guide"][0]

    window.action_user_guide.trigger()

    guide = window.guide_window
    assert guide.isVisible() and guide.windowTitle() == STRINGS["manual.title"][0]
    assert guide.browser.source().fileName() == "guide_ru.html"
    assert "1. Работа шаг за шагом" in guide.browser.toPlainText()
    assert guide.back_button.text() == STRINGS["manual.back"][0]
    assert not guide.back_button.isEnabled()


def test_the_language_switch_changes_the_page_and_the_names_of_the_buttons(window, guide):
    window.action_language[Language.EN].trigger()

    assert guide.browser.source().fileName() == "guide_en.html"
    assert "1. The work, step by step" in guide.browser.toPlainText()
    assert guide.windowTitle() == STRINGS["manual.title"][1]
    assert guide.contents_button.text() == STRINGS["manual.contents"][1]
    assert guide.close_button.text() == STRINGS["manual.close"][1]


@pytest.mark.parametrize("language", [Language.RU, Language.EN], ids=["ru", "en"])
def test_every_picture_of_the_page_is_loaded(window, language):
    window.action_language[language].trigger()
    window.action_user_guide.trigger()
    browser = window.guide_window.browser

    names = window.guide_window.picture_names()

    assert len(names) >= 8 and len(set(names)) == len(names)
    for name in names:
        image = window.guide_window.picture(name)
        assert not image.isNull(), name
        assert image.width() <= 720 * browser.devicePixelRatioF(), name  # as wide as it is shown


def test_the_origin_comparison_opens_in_the_window_and_back_returns(window, guide, monkeypatch):
    window.action_language[Language.EN].trigger()
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    link = QUrl.fromLocalFile(str(help_pages.page_of("origin-comparison.en.md")))

    guide.browser.anchorClicked.emit(link)

    assert guide.browser.source().fileName() == "origin-comparison.en.md"
    assert "Peak Analyzer" in guide.browser.toPlainText()
    assert guide.back_button.isEnabled() and opened == []
    window.action_language[Language.RU].trigger()  # the same page, in the other language
    assert guide.browser.source().fileName() == "origin-comparison.md"
    assert "Сравнение с Origin" in guide.browser.toPlainText()

    guide.contents_button.click()

    assert guide.browser.source().fileName() == "guide_ru.html"

    guide.back_button.click()

    assert guide.browser.source().fileName() == "origin-comparison.md"


def test_a_web_link_goes_to_the_system_browser_and_the_window_stays(window, guide, monkeypatch):
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    before = guide.browser.source()

    guide.browser.anchorClicked.emit(QUrl("https://doi.org/10.1038/s41598-024-76500-z"))

    assert opened == ["https://doi.org/10.1038/s41598-024-76500-z"]
    assert guide.browser.source() == before


def test_a_link_inside_the_page_goes_to_its_part(window, guide):
    window.action_language[Language.EN].trigger()
    scrollbar = guide.browser.verticalScrollBar()
    assert scrollbar.value() == 0

    link = guide.browser.source().resolved(QUrl("#results"))
    guide.browser.anchorClicked.emit(link)

    assert scrollbar.value() > 0


def test_the_window_can_be_closed_and_opened_again_and_has_no_english_menu(window, guide):
    guide.close_button.click()
    assert not guide.isVisible()

    window.action_user_guide.trigger()

    assert guide.isVisible()
    assert guide.browser.contextMenuPolicy().name == "NoContextMenu"

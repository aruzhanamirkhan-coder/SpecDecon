"""The About dialog, and where else the author's name may and may not appear."""

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel

from specdecon.i18n import STRINGS, Language
from specdecon import CITE_URL, ORCID, REPOSITORY_URL, __version__, citation

LATIN = "Amirkhanova Aruzhan Bauyrzhankyzy"
CYRILLIC = "Амирханова Аружан Бауыржанқызы"


def shown_text(dialog):
    return "\n".join(label.text() for label in dialog.findChildren(QLabel) if label.isVisible())


@pytest.fixture
def open_about(window):
    def open_it():
        window.action_about.trigger()
        assert window.about_dialog.isVisible()
        return window.about_dialog

    return open_it


def test_about_shows_name_version_author_and_license_in_russian(open_about):
    dialog = open_about()

    text = shown_text(dialog)
    assert dialog.windowTitle() == "О программе"
    for expected in ("SpecDecon", f"Версия {__version__}", "Автор", CYRILLIC, LATIN, "Лицензия MIT"):
        assert expected in text


def test_about_follows_the_language_switch(window, open_about):
    window.action_language[Language.EN].trigger()

    dialog = open_about()

    text = shown_text(dialog)
    assert dialog.windowTitle() == "About SpecDecon"
    for expected in ("SpecDecon", f"Version {__version__}", "Author", CYRILLIC, LATIN, "MIT License"):
        assert expected in text


@pytest.mark.parametrize(
    "language, caption", [(Language.RU, 0), (Language.EN, 1)], ids=["ru", "en"]
)
def test_about_says_how_to_cite_and_copies_the_citation(window, open_about, language, caption):
    window.action_language[language].trigger()
    dialog = open_about()

    text = shown_text(dialog)
    for key in ("about.cite", "about.cite_text"):
        assert STRINGS[key][caption] in text
    assert ORCID in text
    assert citation() in text
    assert f"(Version {__version__})" in citation() and REPOSITORY_URL in citation()
    assert dialog.copy_citation_button.text() == STRINGS["about.copy_citation"][caption]

    QGuiApplication.clipboard().clear()
    dialog.copy_citation_button.click()

    assert QGuiApplication.clipboard().text() == citation()


def test_the_link_to_how_to_cite_is_the_readme_section():
    readme = (Path(__file__).parents[2] / "README.md").read_text(encoding="utf-8")
    assert CITE_URL == f"{REPOSITORY_URL}#how-to-cite"
    assert "\n## How to cite\n" in readme


def test_about_is_in_the_help_menu_and_can_be_closed_and_reopened(window, open_about):
    assert window.action_about in window.help_menu.actions()
    assert window.help_menu.menuAction() in window.menuBar().actions()
    assert window.action_about.text() == "О программе"

    open_about().close_button.click()
    assert not window.about_dialog.isVisible()

    open_about()


def test_the_author_is_not_named_in_the_window_itself(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    for language in (Language.RU, Language.EN):
        window.action_language[language].trigger()
        outside_about = [window.windowTitle()]
        in_about = set(window.about_dialog.findChildren(QLabel))
        outside_about += [
            label.text() for label in window.findChildren(QLabel) if label not in in_about
        ]
        assert not any(
            name in text for text in outside_about for name in ("Amirkhanova", "Амирханова")
        )


@pytest.mark.parametrize(
    "language, caption", [(Language.RU, 0), (Language.EN, 1)], ids=["ru", "en"]
)
def test_about_leads_to_the_third_party_notices(window, open_about, language, caption):
    window.action_language[language].trigger()
    about = open_about()
    assert about.notices_button.text() == STRINGS["about.notices"][caption]

    about.notices_button.click()

    notices = about.notices_dialog
    assert notices.isVisible()
    assert notices.windowTitle() == STRINGS["notices.title"][caption]
    assert notices.close_button.text() == STRINGS["about.close"][caption]
    text = notices.text()
    for expected in ("PySide6", "License: LGPL-3.0-only", "GNU LESSER GENERAL PUBLIC LICENSE"):
        assert expected in text
    assert notices.view.isReadOnly()
    # Its own menu would be in English only.
    assert notices.view.contextMenuPolicy() is Qt.ContextMenuPolicy.NoContextMenu

    notices.close_button.click()

    assert not notices.isVisible()
    assert about.isVisible()

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QLabel, QToolBar

from specdecon.core import AxisUnit
from specdecon.i18n import STRINGS, Language


def menu_texts(actions):
    """Titles of these actions and, for submenus, of everything inside them."""
    for action in actions:
        if action.isSeparator():
            continue
        yield action.text()
        if action.menu() is not None:
            yield from menu_texts(action.menu().actions())


def fixed_texts(window):
    """The interface's own wording that a user can see (not data read from the file)."""
    texts = list(menu_texts(window.menuBar().actions()))
    for toolbar in window.findChildren(QToolBar):
        # A widget in a toolbar (the zoom hint) is an action without a text of its own.
        texts += [text for text in menu_texts(toolbar.actions()) if text]
    texts += [w.windowTitle() for w in window.findChildren(QDockWidget)]
    texts += [w.windowTitle() for w in window.findChildren(QToolBar)]
    texts += [w.text() for w in window.info_panel.findChildren(QLabel, "caption")]
    return texts


def test_the_interface_starts_in_russian_and_switches_at_runtime(
    window, choose_file, perkinelmer_file
):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    russian = {entry[0] for entry in STRINGS.values()}
    english = {entry[1] for entry in STRINGS.values()}

    assert window.action_open.text() == "Открыть спектр…"
    assert window.action_language[Language.RU].isChecked()
    assert set(fixed_texts(window)) <= russian

    window.action_language[Language.EN].trigger()

    assert window.action_open.text() == "Open spectrum…"
    assert window.info_panel.value_text("lamp_change") == "326 nm"
    assert set(fixed_texts(window)) <= english

    window.action_language[Language.RU].trigger()

    assert set(fixed_texts(window)) <= russian
    assert window.info_panel.value_text("lamp_change") == "326 нм"


def test_plot_labels_stay_english_in_both_languages(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))

    for language in (Language.RU, Language.EN):
        window.action_language[language].trigger()
        for unit, title in [
            (AxisUnit.EV, "Energy (eV)"),
            (AxisUnit.NM, "Wavelength (nm)"),
        ]:
            window.action_axis[unit].trigger()
            assert window.plot.axis_title("bottom") == title
            assert window.plot.axis_title("left") == "Absorbance (A)"


def test_switching_language_keeps_the_users_zoom(window, choose_file, perkinelmer_file):
    choose_file(perkinelmer_file("Synthetic A 0.01 gl"))
    window.plot.setXRange(3.0, 4.0, padding=0)

    window.action_language[Language.EN].trigger()

    assert window.plot.x_view_range() == (3.0, 4.0)
    window.action_reset_view.trigger()
    assert window.plot.x_view_range()[1] > 6.0


def test_right_click_opens_no_untranslated_built_in_menu(window):
    # pyqtgraph's plot menu is English only (and later tickets use right-click on the plot).
    assert not window.plot.getPlotItem().getViewBox().menuEnabled()
    # So is Qt's own Copy / Select All menu on selectable labels.
    for label in window.info_panel.findChildren(QLabel):
        if label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse:
            assert label.contextMenuPolicy() == Qt.ContextMenuPolicy.NoContextMenu

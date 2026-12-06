"""The user guide's pages: where they are, in each language.

The guide and its pictures are in help/, which a build carries with it. The Origin
comparison is one of the project's documents (docs/): a build copies it into help/, a
checkout reads it from docs/.
"""

from pathlib import Path

from specdecon.i18n import Language

GUIDE = "guide"
ORIGIN = "origin"  # the step-by-step comparison with Origin

HELP_DIRECTORY = Path(__file__).parent / "help"
DOCS_DIRECTORY = Path(__file__).parents[2] / "docs"  # only in a checkout

_PAGES = {
    (GUIDE, Language.RU): "guide_ru.html",
    (GUIDE, Language.EN): "guide_en.html",
    (ORIGIN, Language.RU): "origin-comparison.md",
    (ORIGIN, Language.EN): "origin-comparison.en.md",
}


def page(kind: str, language: Language) -> Path:
    """The file of a page. Raises FileNotFoundError if it is nowhere (a broken build)."""
    return _find(_PAGES[kind, Language(language)])


def page_of(name: str) -> Path:
    """The page that a link in a page names, as it is written there."""
    if name not in _PAGES.values():
        raise FileNotFoundError(name)
    return _find(name)


def kind_and_language(path: Path | str) -> tuple[str, Language]:
    """What a page is: the other way round from page()."""
    name = Path(path).name
    for (kind, language), file_name in _PAGES.items():
        if file_name == name:
            return kind, language
    raise KeyError(name)


def _find(name: str) -> Path:
    for folder in (HELP_DIRECTORY, DOCS_DIRECTORY):
        if (folder / name).is_file():
            return folder / name
    raise FileNotFoundError(name)

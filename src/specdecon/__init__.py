"""SpecDecon: interactive deconvolution of UV-Vis absorption spectra."""

__version__ = "0.2.1"
RELEASE_YEAR = 2026  # of date-released in CITATION.cff

# For the About dialog. The author is credited there, in README, CITATION.cff and LICENSE,
# and nowhere else: not in the window title, a splash screen or exported files.
AUTHOR_LATIN = "Amirkhanova Aruzhan Bauyrzhankyzy"
AUTHOR_CYRILLIC = "Амирханова Аружан Бауыржанқызы"
ORCID = "0009-0003-4999-7059"

REPOSITORY_URL = "https://github.com/aruzhanamirkhan-coder/SpecDecon"
# The README's section on citing. Exported files point here instead of naming the author.
CITE_URL = f"{REPOSITORY_URL}#how-to-cite"


def citation() -> str:
    """The reference to SpecDecon, as CITATION.cff gives it (APA style)."""
    return (
        f"Amirkhanova, A. B. ({RELEASE_YEAR}). SpecDecon: Interactive deconvolution of "
        f"UV-Vis absorption spectra into peaks (Version {__version__}) [Computer software]. "
        f"{REPOSITORY_URL}"
    )

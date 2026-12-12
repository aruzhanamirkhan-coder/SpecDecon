"""SpecDecon: interactive deconvolution of UV-Vis absorption spectra."""

__version__ = "0.2.1"
RELEASE_YEAR = 2026  # of date-released in CITATION.cff

# For the About dialog. The author is credited there, in README, CITATION.cff and LICENSE,
# and nowhere else: not in the window title, a splash screen or exported files.
AUTHOR_LATIN = "Amirkhanova Aruzhan Bauyrzhankyzy"
AUTHOR_CYRILLIC = "Амирханова Аружан Бауыржанқызы"
ORCID = "0009-0003-4999-7059"

# Zenodo's concept DOI: it stands for every version and leads to the latest one.
DOI = "10.5281/zenodo.25112260"
# Where to find how to cite SpecDecon. Exported files give this instead of naming the author.
CITE_URL = f"https://doi.org/{DOI}"


def citation() -> str:
    """The reference to SpecDecon, as CITATION.cff gives it (APA style)."""
    return (
        f"Amirkhanova, A. B. ({RELEASE_YEAR}). SpecDecon: Interactive deconvolution of "
        f"UV-Vis absorption spectra into peaks (Version {__version__}) [Computer software]. "
        f"Zenodo. {CITE_URL}"
    )

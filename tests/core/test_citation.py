"""The reference to SpecDecon is the same in the About dialog, the README and CITATION.cff."""

import re
from pathlib import Path

from specdecon import DOI, ORCID, RELEASE_YEAR, __version__, citation

ROOT = Path(__file__).parents[2]


def test_citation_cff_names_this_version_its_year_and_the_orcid():
    cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")

    assert f'version: "{__version__}"' in cff
    assert re.search(rf'date-released: "{RELEASE_YEAR}-\d\d-\d\d"', cff)
    assert f'orcid: "https://orcid.org/{ORCID}"' in cff
    assert f'doi: "{DOI}"' in cff


def test_the_readme_gives_the_reference_of_the_about_dialog():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("\n## How to cite\n", 1)[1].split("\n## ", 1)[0]

    # The README sets the title in italics.
    assert citation().replace("SpecDecon: Interactive", "*SpecDecon: Interactive").replace(
        " (Version", "* (Version"
    ) in section
    assert f"version = {{{__version__}}}" in section
    assert f"year    = {{{RELEASE_YEAR}}}" in section
    assert f"doi     = {{{DOI}}}" in section

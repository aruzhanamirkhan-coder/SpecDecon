"""The notices about the third-party software in the builds, for the About dialog.

The files are in licenses/: the list with names, licenses and addresses, and the LGPL
and GPL. A build adds BUILD_TEXTS, the license texts of the libraries that went into
it (see bundle/license_texts.py). A new dependency needs an entry in the list.
"""

from pathlib import Path

DIRECTORY = Path(__file__).parent / "licenses"
BUILD_TEXTS = "LICENSE_TEXTS.txt"
_PARTS = ("THIRD_PARTY_NOTICES.txt", BUILD_TEXTS, "LGPL-3.0.txt", "GPL-3.0.txt")
_SEPARATOR = "\n\n" + "=" * 78 + "\n\n"


def third_party_notices() -> str:
    """The whole text, in English as the licenses are."""
    return _SEPARATOR.join(
        (DIRECTORY / name).read_text(encoding="utf-8")
        for name in _PARTS
        # From a source checkout there are no collected texts; anything else must be there.
        if name != BUILD_TEXTS or (DIRECTORY / name).is_file()
    )

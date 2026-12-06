"""SpecDecon's own files, as the macOS app declares them in its Info.plist, so that
Finder opens them with SpecDecon when they are double-clicked. specdecon.spec puts
these entries into the app; check_info_plist.py checks the built app."""

from specdecon.core import PROJECT_SUFFIX, TEMPLATE_SUFFIX

# The app's icon, which documents get too: PyInstaller's, as the spec names no other.
ICON = "icon-windowed.icns"

# (type identifier, what Finder calls such a file, file ending)
_TYPES = (
    ("io.github.specdecon.project", "SpecDecon project", PROJECT_SUFFIX),
    ("io.github.specdecon.template", "SpecDecon template", TEMPLATE_SUFFIX),
)


def info_plist_entries() -> dict:
    """The entries about documents, for BUNDLE(info_plist=...)."""
    return {
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": name,
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",  # these files are SpecDecon's own
                "LSItemContentTypes": [identifier],
                "CFBundleTypeIconFile": ICON,
            }
            for identifier, name, _ in _TYPES
        ],
        # Both kinds of file are JSON text.
        "UTExportedTypeDeclarations": [
            {
                "UTTypeIdentifier": identifier,
                "UTTypeDescription": name,
                "UTTypeConformsTo": ["public.json", "public.data"],
                "UTTypeIconFile": ICON,
                "UTTypeTagSpecification": {
                    "public.filename-extension": [suffix.removeprefix(".")]
                },
            }
            for identifier, name, suffix in _TYPES
        ],
    }

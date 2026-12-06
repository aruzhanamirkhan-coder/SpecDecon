"""The macOS app's Info.plist: what it tells Finder about SpecDecon's files, and the
check CI runs on the built app (bundle/check_info_plist.py)."""

import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

BUNDLE = Path(__file__).parents[2] / "bundle"
sys.path.insert(0, str(BUNDLE))

import document_types  # noqa: E402

ICON = "icon-windowed.icns"


def check(app):
    return subprocess.run(
        [sys.executable, str(BUNDLE / "check_info_plist.py"), str(app)],
        capture_output=True,
        text=True,
    )


def built_app(tmp_path, plist, icon=ICON):
    """What of a built SpecDecon.app the check reads."""
    contents = tmp_path / "SpecDecon.app" / "Contents"
    (contents / "Resources").mkdir(parents=True)
    (contents / "Resources" / icon).write_bytes(b"icns")
    (contents / "Info.plist").write_bytes(plistlib.dumps(plist))
    return contents.parent


def specs_plist():
    """CFBundleIconFile is what PyInstaller itself adds to the spec's entries."""
    return {"CFBundleIconFile": ICON, **document_types.info_plist_entries()}


def test_what_the_spec_puts_into_info_plist_passes_the_check(tmp_path):
    result = check(built_app(tmp_path, specs_plist()))

    assert result.returncode == 0, result.stdout + result.stderr


def drop_document_types(plist):
    del plist["CFBundleDocumentTypes"]


def drop_type_declarations(plist):
    del plist["UTExportedTypeDeclarations"]


def drop_the_template(plist):
    del plist["CFBundleDocumentTypes"][1]


def only_view(plist):
    plist["CFBundleDocumentTypes"][0]["CFBundleTypeRole"] = "Viewer"


def not_the_owner(plist):
    plist["CFBundleDocumentTypes"][0]["LSHandlerRank"] = "Alternate"


def wrong_extension(plist):
    tags = plist["UTExportedTypeDeclarations"][1]["UTTypeTagSpecification"]
    tags["public.filename-extension"] = ["template"]


def conforms_to_nothing(plist):
    plist["UTExportedTypeDeclarations"][0]["UTTypeConformsTo"] = []


def another_document_icon(plist):
    plist["CFBundleDocumentTypes"][0]["CFBundleTypeIconFile"] = "missing.icns"


@pytest.mark.parametrize(
    "spoil",
    [
        drop_document_types,
        drop_type_declarations,
        drop_the_template,
        only_view,
        not_the_owner,
        wrong_extension,
        conforms_to_nothing,
        another_document_icon,
    ],
)
def test_the_check_fails_if_a_declaration_is_missing_or_wrong(tmp_path, spoil):
    plist = specs_plist()
    spoil(plist)

    result = check(built_app(tmp_path, plist))

    assert result.returncode != 0
    assert "Info.plist" in result.stdout


def test_the_declared_extensions_are_the_ones_the_program_saves_with():
    from specdecon.core import PROJECT_SUFFIX, TEMPLATE_SUFFIX

    declared = [
        "." + declaration["UTTypeTagSpecification"]["public.filename-extension"][0]
        for declaration in document_types.info_plist_entries()["UTExportedTypeDeclarations"]
    ]

    assert declared == [PROJECT_SUFFIX, TEMPLATE_SUFFIX]

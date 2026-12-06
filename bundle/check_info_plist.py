"""Check that a built macOS app declares SpecDecon's files, so that a double-click on
one opens it with SpecDecon.

    python bundle/check_info_plist.py dist/SpecDecon.app

The expected values are written out here, apart from document_types.py, which the
build uses: CI runs this on the app as built. Exits with 0 only if all is there.
"""

import argparse
import plistlib
import sys
from pathlib import Path

# type identifier: the ending of its files, without the dot
EXPECTED = {
    "io.github.specdecon.project": "specdecon",
    "io.github.specdecon.template": "specdecon-template",
}
CONFORMS_TO = {"public.json", "public.data"}


def problems(app: Path) -> list[str]:
    """What is missing or wrong in the app's Info.plist. Empty if nothing is."""
    plist = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    documents = {
        identifier: document
        for document in plist.get("CFBundleDocumentTypes", [])
        for identifier in document.get("LSItemContentTypes", [])
    }
    declarations = {
        declaration.get("UTTypeIdentifier"): declaration
        for declaration in plist.get("UTExportedTypeDeclarations", [])
    }
    found = []
    for identifier, ending in EXPECTED.items():
        document = documents.get(identifier)
        if document is None:
            found.append(f"CFBundleDocumentTypes has no entry for {identifier}")
        else:
            for key, value in (("CFBundleTypeRole", "Editor"), ("LSHandlerRank", "Owner")):
                if document.get(key) != value:
                    found.append(f"{identifier}: {key} is not {value}")
            icon = document.get("CFBundleTypeIconFile", "")
            if icon != plist.get("CFBundleIconFile"):
                found.append(f"{identifier}: the document icon is not the app's icon")
            elif not (app / "Contents" / "Resources" / icon).is_file():
                found.append(f"{identifier}: the icon {icon} is not in the app")
        declaration = declarations.get(identifier)
        if declaration is None:
            found.append(f"UTExportedTypeDeclarations does not declare {identifier}")
            continue
        if not CONFORMS_TO <= set(declaration.get("UTTypeConformsTo", [])):
            found.append(f"{identifier}: does not conform to {sorted(CONFORMS_TO)}")
        tags = declaration.get("UTTypeTagSpecification", {})
        if tags.get("public.filename-extension") != [ending]:
            found.append(f"{identifier}: the file ending is not {ending}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("app", type=Path)
    app = parser.parse_args().app
    found = problems(app)
    for problem in found:
        print(f"Info.plist: {problem}")
    if not found:
        print("Info.plist declares the project and template files.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

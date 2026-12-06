"""Writing an exported file so that a failure never leaves a broken or half file."""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from specdecon.core.errors import ExportError, ExportErrorReason


def write_file(path: str | os.PathLike, write: Callable[[Path], None]) -> None:
    """Let write() create the file, and put it at path only once it is complete.

    Raises ExportError, leaving any file already at path as it was, if it cannot be
    written: a missing folder, no permission, a full disk, or (on Windows) a workbook
    that is still open in Excel.
    """
    path = Path(path)
    try:
        # A folder of its own beside the target: the same disk, so the move at the end
        # is one step, and write() creates the file with the usual permissions.
        with tempfile.TemporaryDirectory(
            dir=path.parent, prefix=".specdecon-", ignore_cleanup_errors=True
        ) as folder:
            unfinished = Path(folder, "export")
            write(unfinished)
            os.replace(unfinished, path)
    except OSError as error:
        raise ExportError(
            ExportErrorReason.CANNOT_WRITE, system_message=error.strerror or str(error)
        ) from error

"""What PyInstaller starts. It is `python -m specdecon`, plus one thing a bundle needs.

A missing library or module in a build shows up while importing, before smoke mode can
begin to report anything (and a windowed Windows .exe would show an error box and wait).
In smoke mode, write that error to the log and fail instead.
"""

import sys
import traceback


def _run() -> int:
    try:
        from specdecon.gui.app import main
    except BaseException:
        if "--smoke-test" not in sys.argv:
            raise
        if "--smoke-log" in sys.argv[:-1]:
            with open(sys.argv[sys.argv.index("--smoke-log") + 1], "w", encoding="utf-8") as log:
                log.write(f"smoke test FAILED while importing\n{traceback.format_exc()}")
        return 1
    return main()


sys.exit(_run())

"""Native Tk preflight, before any widget exercise or assertions."""
from pathlib import Path
import re
import sys
import unittest
import warnings


def open_window(tk, constructor=None):
    # One real interpreter for the case. Do not create a throwaway root before
    # the application window, which would double the Tk startup/teardown cycle.
    create = constructor or tk.Tk
    try:
        return create()
    except tk.TclError as exc:
        if sys.platform != 'win32' and 'display' in str(exc).lower():
            raise unittest.SkipTest('Tk display unavailable') from exc
        # On repeated Windows interpreter construction, loading an installed Tk
        # script can fail transiently. Retry only preflight, never an exercise.
        missing = re.search(r"""couldn't read file "([^"]+\.tcl)": no such file""", str(exc))
        if sys.platform != 'win32' or not missing or not Path(missing[1]).is_file():
            raise
        warnings.warn('Retrying native Tk initialization for a verified local script', RuntimeWarning)
    return create()

"""Use a real Tk interpreter with the original Windows console handles at startup."""
from contextlib import nullcontext
import sys
import unittest

import pytest


def open_window(tk, constructor=None, *, capture=None):
    # Pytest's descriptor redirection can break Tcl script loading on Windows.
    # Suspend it only during Tk creation. Never skip Windows errors or retry.
    context = capture.disabled() if sys.platform == 'win32' and capture else nullcontext()
    try:
        with context:
            return (constructor or tk.Tk)()
    except tk.TclError as exc:
        if sys.platform != 'win32' and 'display' in str(exc).lower():
            raise unittest.SkipTest('Tk display unavailable') from exc
        raise


class NativeTkCase(unittest.TestCase):
    """Supply the same startup context to unittest methods and pytest functions."""
    capture = None

    @pytest.fixture(autouse=True)
    def _capture(self, capsys):
        self.capture = capsys

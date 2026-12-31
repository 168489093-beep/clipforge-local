"""Keep CLI diagnostics printable on terminals with legacy encodings."""
from __future__ import annotations

import sys


def configure_console() -> None:
    """Preserve the existing encoding, escaping only unsupported characters."""
    for stream in (sys.stdout, sys.stderr):
        adjust = getattr(stream, "reconfigure", None)
        if callable(adjust):
            adjust(errors="backslashreplace")

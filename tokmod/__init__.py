from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Error(Exception):
    """A problem the user can act on; printed without a traceback."""

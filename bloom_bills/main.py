"""Entry point supporting `python3 -m bloom_bills.main`, `python3 bloom_bills/main.py`,
and the `bloom-bills` console script installed by pyproject.toml."""

import importlib
import sys
from pathlib import Path


def bootstrap_package():
    """Put the repository root on sys.path when main.py is run as a plain script.

    Running `python3 bloom_bills/main.py` executes the file outside its package
    (sys.path[0] is the package directory itself), so relative imports fail.
    Registering the repository root lets the interpreter import `bloom_bills`
    normally. With `-m` or an installed copy, `__package__` is already set and
    this is a no-op.
    """
    if __package__ in (None, ""):
        root = Path(__file__).resolve().parent.parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        importlib.import_module("bloom_bills")
        return "bloom_bills"
    return __package__.split(".")[0]


__package__ = bootstrap_package()

from .app import App


def main():
    App().main_loop()


if __name__ == "__main__":
    main()

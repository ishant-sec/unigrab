"""Allow running via `python -m unigrab` or directly."""

import sys
from pathlib import Path

if not __package__:
    _root = str(Path(__file__).resolve().parent.parent)
    if _root not in sys.path:
        sys.path.insert(0, _root)
    from unigrab.cli import main
else:
    from .cli import main

if __name__ == "__main__":
    sys.exit(main())

"""One-command launcher: `python main.py` starts the Local Engine on http://127.0.0.1:8000."""

import sys
from unigrab.cli import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(main(["desktop", "--port", "8000"]))
    sys.exit(main())

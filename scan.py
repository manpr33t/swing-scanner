#!/usr/bin/env python3
"""Zero-install entry point: `python scan.py --demo` (or `--market tsx`)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from swing_scanner.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

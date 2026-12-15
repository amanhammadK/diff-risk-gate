"""Module entrypoint for `python -m diff_risk_gate`."""

from __future__ import annotations

import sys

from diff_risk_gate.cli import main

if __name__ == "__main__":
    sys.exit(main())

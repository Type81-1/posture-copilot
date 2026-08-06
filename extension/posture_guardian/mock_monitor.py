#!/usr/bin/env python3
"""Backward-compatible entry point for the B4 simulated publisher."""

import sys

try:
    from .posture_publisher import main
except ImportError:  # Support direct execution from the repository root.
    from posture_publisher import main


if __name__ == "__main__":
    raise SystemExit(main(["--simulate", *sys.argv[1:]]))

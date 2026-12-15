"""ECHO-7: THE LAST LIGHT — entry point.

Run:
    python main.py
    python main.py --scale 4
    python main.py --fullscreen
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from game.app import main  # noqa: E402

if __name__ == "__main__":
    main()

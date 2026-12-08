"""Run a LynnReal Omni 2 video generation task."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "model"))

from pipeline import main

if __name__ == "__main__":
    main()

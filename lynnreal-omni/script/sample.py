"""Command-line video generation entry point."""

from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parent / "sample/run.py"), run_name="__main__")

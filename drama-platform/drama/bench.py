import argparse
import json
import tempfile
from pathlib import Path

from .state import RESOLUTIONS, Store, config, read, write
from .worker import preflight, run_job


def main():
    parser = argparse.ArgumentParser(description="Generate and time a fixed T2V request.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--height", type=int, choices=RESOLUTIONS, default=540)
    parser.add_argument("--seconds", type=int, choices=range(4, 16), default=4)
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=1)
    args = parser.parse_args()
    settings = config(args.config)
    preflight(settings, ("video",))
    store = Store(settings["state"])
    parent = store.root / "benchmarks"
    parent.mkdir(mode=0o700, exist_ok=True)
    for _ in range(args.repeats):
        work = Path(tempfile.mkdtemp(dir=parent, prefix="sample-"))
        write(work / "input.json", dict(kind="video", mode="t2v", seed=42, height=args.height,
                                      seconds=args.seconds, references=[], prompt=(
            "Wide shot of a red paper boat in a shallow rain puddle. The boat rocks gently while "
            "fine ripples spread across the reflections of streetlights. Static camera. Soft rain."
        )))
        if not run_job(args.config, settings["video"], store, work, "video", tracked=False):
            raise SystemExit(f"Inference failed. See {work / 'worker.log'}")
        print(json.dumps({"output": str(work / "video.mp4"), **read(work / "metrics.json")}), flush=True)


if __name__ == "__main__":
    main()

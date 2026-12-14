"""One persistent GPU process, even when the MCP client disconnects."""

import gc
import json
import logging
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from engine import LiteEngine
from runner import DEFAULT_IDLE_SECONDS, gate, output_size, read, write
from variants import variant


def verify(folder, req):
    width, height = output_size(req)
    path = folder / "video.mp4"
    result = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,nb_frames,avg_frame_rate,channels,duration",
            "-of",
            "json",
            str(path),
        ]
    )
    streams = json.loads(result)["streams"]
    video = next(t for t in streams if t["codec_type"] == "video")
    audio = [t for t in streams if t["codec_type"] == "audio"]
    if (
        int(video["nb_frames"]) != req["frames"]
        or video["avg_frame_rate"] != "24/1"
        or video["width"] != width
        or video["height"] != height
        or len(audio) != int(req.get("generate_audio", True))
        or (
            audio
            and (
                audio[0]["channels"] != 2
                or abs(float(audio[0]["duration"]) - req["frames"] / 24) > 0.05
            )
        )
    ):
        raise RuntimeError(f"Unexpected output: {streams}")
    return {
        "video": str(path),
        "audio": bool(audio),
        "width": width,
        "height": height,
        "fps": 24,
    }


def work(cfg, fd):
    home = Path(cfg["home"])
    idle_seconds = cfg.get("idle_seconds", DEFAULT_IDLE_SECONDS)
    ready = home / "queue.ready"
    unload = home / "unload"

    def expired():
        return idle_seconds >= 0 and time.monotonic() - last >= idle_seconds

    engine = None
    last = time.monotonic()
    while True:
        with gate(cfg):
            pending = []
            for p in Path(cfg["jobs"]).glob("*/status.json"):
                state = read(p)
                if state["state"] == "running" and state.get("pid") != os.getpid():
                    state.update(state="interrupted", error="Worker exited during generation")
                    write(p, state)
                if state["state"] == "queued":
                    pending.append((state["submitted"], p, state))
            if not pending:
                # Clear the wakeup flag under the same lock used to publish a job.
                ready.unlink(missing_ok=True)
                if unload.exists() or expired():
                    unload.unlink(missing_ok=True)
                    os.close(fd)
                    return
            else:
                _, p, state = min(pending)
                folder = p.parent

                def update(*, record=state, path=p, **changes):
                    record.update(changes)
                    write(path, record)

                if (folder / "cancel").exists():
                    update(state="cancelled")
                    continue
                t = time.time()
                update(
                    state="running",
                    stage="startup",
                    pid=os.getpid(),
                    started=t,
                    queue_s=round(t - state["submitted"], 2),
                    warm=engine is not None,
                )
        if not pending:
            # A resident worker need not re-read the whole job history while idle.
            while not ready.exists() and not unload.exists() and not expired():
                time.sleep(0.5)
            continue
        try:
            req = read(folder / "request.json")
            if engine is None:
                engine = LiteEngine(cfg)
            stats = engine.render(folder, req, update)
            result = verify(folder, req)
            receipt = folder / "video.sampling.json"
            duration = round(time.time() - t, 2)
            write(
                receipt,
                dict(
                    model=f"omni2_{variant(cfg)}_lite",
                    elapsed_s=duration,
                    pid=os.getpid(),
                    **(req | stats | result),
                ),
            )
            with gate(cfg):
                if (folder / "cancel").exists():
                    update(state="cancelled", elapsed_s=duration)
                else:
                    update(
                        state="completed",
                        stage="done",
                        elapsed_s=duration,
                        receipt=str(receipt),
                        **stats,
                        **result,
                    )
        except (
            BaseException
        ) as exc:  # The core's InterruptProcessingException derives from BaseException
            if isinstance(exc, (KeyboardInterrupt, SystemExit, GeneratorExit)):
                raise
            trace = traceback.format_exc()
            print(trace, flush=True)
            (folder / "error.log").write_text(trace, encoding="utf8")
            cancelled = (folder / "cancel").exists()
            update(
                state="cancelled" if cancelled else "failed",
                elapsed_s=round(time.time() - t, 2),
                error=None if cancelled else f"{type(exc).__name__}: {exc}"[:600],
            )
            engine = None
        gc.collect()
        last = time.monotonic()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    work(read(Path(sys.argv[1])), int(sys.argv[2]))

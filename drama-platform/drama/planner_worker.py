"""Keep one Qwen engine resident across storyboard and visual-review requests."""
import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
import signal
import socket
import subprocess
from time import monotonic
import traceback

from .production import ReviewPending
from .state import config, read


def close_qwen_group(child):
    # Tensor-parallel ranks can survive a failed or timed-out launcher.
    group = child.pid
    if type(group) is not int or group < 2:
        raise ValueError("Expected a dedicated Qwen process group")
    with suppress(ProcessLookupError):
        os.killpg(group, signal.SIGTERM)
    if child.poll() is None:
        with suppress(subprocess.TimeoutExpired):
            child.wait(timeout=8)
    with suppress(ProcessLookupError):
        os.killpg(group, signal.SIGKILL)
    if child.poll() is None:
        child.wait(timeout=5)


class ResidentPlanner:
    def __init__(self, cfg, log):
        self.cfg, self.log = cfg, log
        self.child = self.channel = None

    def start(self, python, env):
        local, remote = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            with self.log.open("ab") as log:
                self.child = subprocess.Popen(
                    [python, "-u", "-m", "drama.planner_worker", "--config", str(self.cfg),
                     "--socket-fd", str(remote.fileno()), "--defer-between-stages"],
                    pass_fds=(remote.fileno(),), env=env, start_new_session=True,
                    stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                )
        except BaseException:
            local.close()
            raise
        finally:
            remote.close()
        self.channel = local

    def close(self):
        if self.channel is not None:
            self.channel.close()
            self.channel = None
        if self.child is not None:
            try:
                # EOF lets the child's vLLM context release its tensor-parallel workers.
                self.child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                pass
            close_qwen_group(self.child)
        self.child = None

    def run(self, path, python, env, timeout, activity):
        if self.child is None or self.child.poll() is not None:
            self.close()
            self.start(python, env)
        deadline, last = monotonic() + timeout, activity(path.parent)
        try:
            self.channel.sendall(os.fsencode(path))
            with DefaultSelector() as poll:
                poll.register(self.channel, EVENT_READ)
                while monotonic() < deadline:
                    if poll.select(timeout=3):
                        reply = self.channel.recv(8192)
                        if not reply:
                            raise ValueError("The resident Qwen process exited")
                        response = json.loads(reply)
                        if response["ok"]:
                            return
                        if identity := response.get("waiting_review"):
                            raise ReviewPending(identity)
                        break
                    if read(path.with_name("state.json"))["status"] == "canceled":
                        raise ValueError("Production was canceled")
                    current = activity(path.parent)
                    if current > last:
                        deadline, last = monotonic() + timeout, current
                else:
                    raise subprocess.TimeoutExpired("resident Qwen", timeout)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.close()
            raise
        raise ValueError("Qwen could not finish this planning or review request")


def serve(path, fd, *, defer_between_stages=False):
    from .models import discover
    from .planner import chat_session, process_request

    settings = discover(config(path))
    with socket.socket(fileno=fd) as channel, chat_session(settings["llm"]) as complete:
        while raw := channel.recv(8192):
            current = Path(os.fsdecode(raw))
            try:
                print(f"Qwen request {current.parent.name}", flush=True)
                process_request(settings, current, complete=complete, defer_between_stages=defer_between_stages)
                channel.sendall(b'{"ok":true}')
            except ReviewPending as pending:
                channel.sendall(json.dumps({"ok": False, "waiting_review": pending.identity}).encode())
            except Exception:
                traceback.print_exc()
                channel.sendall(b'{"ok":false}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--socket-fd", type=int, required=True)
    parser.add_argument("--defer-between-stages", action="store_true")
    args = parser.parse_args()
    serve(args.config, args.socket_fd, defer_between_stages=args.defer_between_stages)

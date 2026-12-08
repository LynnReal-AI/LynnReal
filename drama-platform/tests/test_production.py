from pathlib import Path
import signal
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import call, patch

from drama import production
from drama.creation import stream_planning
from drama.state import MODEL, Store, read, write
from drama.story_plan import StoryPlanError, ask
from drama.worker import run_job, run_planner


class ProductionTests(unittest.TestCase):
    def test_a_directed_return_to_the_same_camera_selects_registered_coverage(self):
        plan = {"continuous_coverage": True, "shots": [{"reuse_wide_camera": True}]}
        self.assertEqual(production.scene_render_version(plan), 11)
        self.assertEqual(
            production.scene_render_version({**plan, "shots": [{"reuse_wide_camera": False}]}),
            production.PRODUCTION_VERSION,
        )

    def test_native_harness_can_request_cut_position_verification(self):
        plan = {"id": "story", "seconds": 12, "plan": {"title": "At the counter", "shots": [{}],
                                                        "continuous_coverage": True}}
        harness = {"native_scene_takes": True, "native_verified_cut_positions": True}
        native = production.render_request(plan, {"reference_mode": "omni"}, "bf16", harness=harness)
        direct = production.render_request(plan, {"reference_mode": "direct"}, "bf16", harness=harness)
        self.assertEqual(native["production_version"], 17)
        self.assertEqual(direct["production_version"], production.PRODUCTION_VERSION)
        grouped = production.render_request(plan, {"reference_mode": "omni"}, "bf16",
                                            harness={**harness, "native_joint_prop_actions": True})
        self.assertEqual(grouped["production_version"], 21)
        plan["plan"]["shots"][-1] = {"transition": "match", "camera_move": "Pull back from the workbench."}
        self.assertEqual(production.scene_render_version(
            plan["plan"], {**harness, "native_joint_prop_actions": True}), 23)

    def test_planner_times_out_only_when_output_stops_advancing(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            write(folder / "state.json", {"status": "running"})
            command = ["planner"]
            timeout = TimeoutExpired(command, 10)
            with patch("drama.worker.subprocess.Popen") as process, \
                 patch("drama.planner_worker.os.killpg") as kill_group, \
                 patch("drama.worker.time.monotonic", side_effect=[0, 12, 12, 24, 24]), \
                 patch("drama.worker.planner_activity", side_effect=[10, 11, 12]):
                child = process.return_value.__enter__.return_value
                child.pid = 12345
                child.wait.side_effect = [timeout, timeout, 0]
                child.poll.return_value = 0
                run_planner(command, {}, None, folder, 10)
                self.assertEqual(child.wait.call_count, 3)
                self.assertEqual(kill_group.call_args_list, [call(12345, signal.SIGTERM), call(12345, signal.SIGKILL)])
            with patch("drama.worker.subprocess.Popen") as process, \
                 patch("drama.planner_worker.os.killpg") as kill_group, \
                 patch("drama.worker.time.monotonic", side_effect=[0, 11]), \
                 patch("drama.worker.planner_activity", return_value=10):
                child = process.return_value.__enter__.return_value
                child.pid = 12345
                child.wait.side_effect = [timeout, -9]
                child.poll.side_effect = [None, -9]
                with self.assertRaises(TimeoutExpired):
                    run_planner(command, {}, None, folder, 10)
                self.assertEqual(kill_group.call_args_list, [call(12345, signal.SIGTERM), call(12345, signal.SIGKILL)])

    def test_recovers_then_renders_once_without_a_browser(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            for kind in ("llm", "video"):
                write(store.root / "workers" / f"{kind}.json", {"time": time()})
            profile = {"model": MODEL, "reference_mode": "omni", "height": 540, "seed": 42}
            plan = store.new("owner", {"kind": "llm", "operation": "harness_plan", "seconds": 124,
                                       "prompt": "A short film", "delivery": {"profile": profile}}, [])
            folder = store.folder(plan["id"])
            models = {MODEL: "bf16"}
            store.update(folder, "failed")
            with patch("drama.production.time", return_value=time() + 30):
                production.supervise(store, models, lambda *_: True)
            self.assertEqual(read(folder / "state.json")["status"], "queued")
            self.assertEqual(read(folder / "state.json")["recoveries"], 1)
            store.update(folder, "failed", recoveries_at_step=production.MAX_RECOVERIES)
            with patch("drama.production.time", return_value=time() + 30):
                production.supervise(store, models, lambda *_: True)
            self.assertEqual(read(folder / "state.json")["status"], "failed")
            write(folder / "progress.json", {"phase": "storyboard", "step": 5})
            with patch("drama.production.time", return_value=time() + 30):
                production.supervise(store, models, lambda *_: True)
            self.assertEqual(read(folder / "state.json")["status"], "queued")
            self.assertEqual(read(folder / "state.json")["recoveries_at_step"], 1)

            store.update(folder, "done", plan={"title": "First light", "shots": [{}] * 20})
            production.supervise(store, models, lambda *_: False)
            self.assertEqual(read(folder / "state.json")["delivery"]["status"], "waiting_video")
            production.supervise(store, models, lambda *_: True)
            delivery = read(folder / "state.json")["delivery"]
            video = store.folder(delivery["render_id"])
            # Recover the link after a gateway exits between enqueue and recording the render ID.
            store.update(folder, delivery={"profile": profile})
            production.supervise(store, models, lambda *_: True)
            self.assertEqual(len(list(store.list())), 2)
            self.assertEqual(read(folder / "state.json")["delivery"]["render_id"], video.name)

            approved_clip = video / "shot01.mp4"
            approved_clip.write_bytes(b"finished clip")
            store.update(video, "failed")
            with patch("drama.production.time", return_value=time() + 30):
                production.supervise(store, models, lambda *_: True)
            self.assertEqual(read(video / "state.json")["status"], "queued")
            self.assertEqual(approved_clip.read_bytes(), b"finished clip")
            store.update(video, "done")
            production.supervise(store, models, lambda *_: True)
            self.assertEqual(read(folder / "state.json")["delivery"]["status"], "done")

    def test_canceled_production_stays_canceled(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            plan = store.new("owner", {"kind": "llm", "operation": "harness_plan", "prompt": "Test",
                                       "delivery": {"profile": {"model": MODEL}}}, [])
            folder = store.folder(plan["id"])
            store.update(folder, "canceled")
            production.supervise(store, {MODEL: "bf16"}, lambda *_: True)
            self.assertEqual(read(folder / "state.json")["status"], "canceled")
            self.assertEqual(len(list(store.list())), 1)

    def test_stage3d_retry_waits_for_the_visual_reviewer(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            write(store.root / "workers/video.json", {"time": time()})
            job = store.new("owner", {"kind": "video", "operation": "harness_render", "prompt": "A short film",
                                      "reference_mode": "stage3d"}, [])
            folder = store.folder(job["id"])
            failed = store.update(folder, "failed")
            production.recover(store, folder, failed, time() + 30)
            self.assertEqual(read(folder / "state.json"), failed)
            write(store.root / "workers/llm.json", {"time": time()})
            production.recover(store, folder, failed, time() + 30)
            self.assertEqual(read(folder / "state.json")["status"], "queued")
            self.assertEqual(read(folder / "state.json")["recoveries_at_step"], 1)

    def test_pending_review_releases_the_render_worker_without_a_failure(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            review = store.new("owner", {"kind": "llm", "operation": "harness_take_review", "prompt": "Review"}, [])
            render = store.new("owner", {"kind": "video", "operation": "harness_render", "prompt": "Render"}, [])
            folder = store.folder(render["id"])
            with patch("drama.creation.render", side_effect=production.ReviewPending(review["id"])):
                self.assertFalse(run_job(Path("config"), {"python": "python"}, store, folder, "video"))
            parked = read(folder / "state.json")
            self.assertEqual(parked["status"], "queued")
            self.assertIsNone(parked["error"])
            self.assertFalse(production.review_available(store, parked))
            store.update(store.folder(review["id"]), "done")
            self.assertTrue(production.review_available(store, parked))

    def test_planning_yields_at_the_next_request_without_replaying_a_checkpoint(self):
        with TemporaryDirectory() as directory:
            store = Store(directory)
            plan = store.new("owner", {"kind": "llm", "operation": "harness_plan", "prompt": "Plan"}, [])
            folder = store.folder(plan["id"])
            received = []

            def complete(request, on_text):
                received.append(request["stage"])
                return {"text": '{"camera": "wide"}'}, {"engine": "test"}

            run = stream_planning(complete, folder, store)
            args = ("blocking 1", "Choose camera", {}, 80, lambda raw: raw["camera"], [], folder)
            self.assertEqual(ask(run, *args), "wide")
            review = store.new("owner", {"kind": "llm", "operation": "storyboard_choice", "prompt": "Review"}, [])
            with self.assertRaises(production.ReviewPending) as pending:
                run({"stage": "blocking 2"})
            self.assertEqual(pending.exception.identity, review["id"])
            self.assertEqual(ask(run, *args), "wide")
            self.assertEqual(received, ["blocking 1"])
            store.update(store.folder(review["id"]), "done")
            self.assertEqual(run({"stage": "blocking 2"})[0]["text"], '{"camera": "wide"}')
            self.assertEqual(received, ["blocking 1", "blocking 2"])

    def test_restarted_model_gets_previous_validation_error(self):
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory)

            def verify(document):
                if "action" not in document:
                    raise ValueError("Shot 4 needs its scripted action")
                return document["action"]

            args = ("scene 1", "Write the scene", {}, 100, verify, [], checkpoint)
            with self.assertRaises(StoryPlanError):
                ask(lambda _: ({"text": "{}"}, {}), *args, attempts=1)

            def repair(request):
                prompt = request["messages"][0]["content"]
                self.assertIn("Shot 4 needs its scripted action", prompt)
                self.assertIn("recovery round 1", prompt)
                return {"text": '{"action":"opens the door"}'}, {}

            self.assertEqual(ask(repair, *args), "opens the door")
            self.assertFalse((checkpoint / "scene-1.repair.json").exists())

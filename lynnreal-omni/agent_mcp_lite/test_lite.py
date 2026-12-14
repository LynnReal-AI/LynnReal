"""CPU tests. Run with python3.12 -m unittest discover -s agent_mcp_lite."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import race
import runner
import worker


class LiteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.cfg = {
            "home": str(self.home),
            "jobs": str(self.home / "jobs"),
            "input": str(self.home),
            "idle_seconds": 0,
        }
        self.config = self.home / "config.json"
        runner.write(self.config, self.cfg)
        self.prompt = (race.ASSETS[2]).read_text(encoding="utf8")

    def plan(self, **kwargs):
        opts = {
            "prompt": self.prompt,
            "seconds": 2,
            "width": 768,
            "height": 448,
            "seed": 27,
            "first_frame": "",
            "whitebox": "",
            "image_refs": [],
            "dry_run": False,
            "rewrite": False,
        }
        return runner.plan(self.cfg, **(opts | kwargs))

    def submit(self, **kwargs):
        with (
            patch.object(runner, "check", return_value=[]),
            patch.object(runner, "start") as launch,
        ):
            state = runner.submit(self.config, self.prompt, self.plan(**kwargs))
            self.assertEqual(launch.call_count, int(not kwargs.get("dry_run", False)))
        return runner.job_folder(self.cfg, state["job_id"])

    def test_quality_modes(self):
        race.prepare_race(self.home)
        opts = race.race_request(self.home)
        for high, second, count in ((False, False, 8), (True, False, 9), (True, True, 12)):
            with patch.object(runner, "missing_enhancement", return_value=[]) as check:
                folder = self.submit(**opts, dry_run=True, enable_1080p=high, enable_second_pass=second)
                self.assertEqual(runner.read(folder / "status.json")["steps"], count)
                self.assertEqual(check.call_count, int(high))
                if high:
                    check.assert_called_once_with(self.cfg, second)
        with self.assertRaisesRegex(ValueError, "requires enable_1080p"):
            self.plan(enable_second_pass=True)
        with self.assertRaisesRegex(ValueError, "16:9"):
            self.plan(enable_1080p=True)
        with self.assertRaisesRegex(ValueError, "whitebox"):
            self.plan(width=1024, height=576, image_refs=["foo.png"],
                      enable_1080p=True, enable_second_pass=True)

    def test_whitebox(self):
        race.prepare_race(self.home)
        opts = race.race_request(self.home)
        path = self.submit(**opts, dry_run=True)
        self.assertEqual(runner.status(self.cfg, path.name)["state"], "validated")
        req = runner.read(path / "request.json")
        self.assertEqual((req["task"], req["frames"]), ("white-with-image", 96))
        self.assertEqual(self.prompt, (path / "effective.txt").read_text(encoding="utf8"))

    def test_stereo_defaults(self):
        race.prepare_race(self.home)
        opts = race.race_request(self.home)
        for attrs in ({}, opts, {"whitebox": opts["whitebox"]}):
            req = self.plan(**attrs, dry_run=True)
            self.assertTrue(req["generate_audio"])
            with patch.object(runner, "check", return_value=["audio_vae"]) as check:
                with self.assertRaisesRegex(FileNotFoundError, "audio_vae"):
                    runner.submit(self.config, self.prompt, req)
                check.assert_called_once_with(self.cfg, silent=False)
            mute = self.plan(**attrs, generate_audio=False, dry_run=True)
            with patch.object(runner, "check", return_value=[]) as check:
                self.assertFalse(runner.submit(self.config, self.prompt, mute)["generate_audio"])
                check.assert_called_once_with(self.cfg, silent=True)
        req = self.plan(whitebox=opts["whitebox"], rewrite=True)
        self.assertNotIn("overall_soundscape:\nN/A", runner.effective("engine sounds", req))
        self.assertEqual(runner.effective(self.prompt, req), self.prompt)

    def test_race_assets(self):
        race.prepare_race(self.home)
        race.prepare_race(self.home)
        target = self.home / race.SUBDIR / "race_4s.txt"
        target.write_text("local edit", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            race.prepare_race(self.home)
        self.assertEqual(target.read_text(), "local edit")

    def test_race_parameters(self):
        race.prepare_race(self.home)
        opts = race.race_request(self.home)
        graph = json.loads((race.CORE / "workflows/api/omni2_base8_race_4s.json").read_text())
        self.assertEqual(opts["prompt"], graph["138"]["inputs"]["value"])
        self.assertFalse(opts["rewrite"])
        self.assertEqual(opts["seed"], graph["129"]["inputs"]["noise_seed"])
        self.assertEqual(opts["seconds"], graph["132"]["inputs"]["value"])
        for field in ("width", "height"):
            self.assertEqual(opts[field], graph["311"]["inputs"][field])
        self.assertEqual(Path(opts["whitebox"]).name, graph["310"]["inputs"]["file"])
        self.assertEqual(Path(opts["first_frame"]).name, graph["137"]["inputs"]["image"])

    def test_modes(self):
        with patch.object(runner, "asset", side_effect=lambda root, n, k: n):
            self.assertEqual(self.plan(first_frame="a.jpg")["task"], "ti2v")
            self.assertEqual(self.plan(image_refs=["a.jpg", "b.jpg"])["task"], "ref-image")
            self.assertEqual(
                self.plan(first_frame="a.jpg", whitebox="w.mp4")["task"], "white-with-image"
            )
            self.assertEqual(self.plan()["task"], "t2v")

    def test_invalid(self):
        for opts in (
            {"width": 767},
            {"height": 0},
            {"seed": -1},
            {"seconds": 16},
            {"prompt": " "},
            {"image_refs": ["a"] * 10},
            {"first_frame": "a", "image_refs": ["b"]},
        ):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                self.plan(**opts)
        with self.assertRaises(ValueError):
            runner.job_folder(self.cfg, "../x")

    def test_path_escape(self):
        media = self.home / "media"
        media.mkdir()
        (self.home / "outside.png").touch()
        (media / "file.png").symlink_to(self.home / "outside.png")
        for name in ["../outside.png", "file.png"]:
            with self.assertRaises(ValueError):
                runner.asset(media, name, "image")

    def test_rewrite(self):
        req = self.plan(rewrite=True)
        self.assertEqual(runner.effective(self.prompt, req), self.prompt)
        self.assertIn("[Shot 1] 一只猫", runner.effective("一只猫", req))

    def test_cancel(self):
        path = self.submit()
        self.assertEqual(runner.cancel(self.cfg, path.name)["state"], "cancelled")
        self.assertEqual(runner.status(self.cfg, path.name)["state"], "cancelled")

    def test_disconnected(self):
        path = self.submit()
        self.assertEqual(runner.status(self.cfg, path.name)["state"], "interrupted")
        self.assertEqual(runner.read(path / "status.json")["state"], "interrupted")

    def test_reuse_and_receipt(self):
        paths = [self.submit(seed=i) for i in range(2)]
        with (
            patch.object(worker, "LiteEngine") as factory,
            patch.object(worker, "verify") as verify,
        ):
            factory.return_value.render.return_value = {"steps": 8}
            verify.return_value = {"width": 768, "height": 448, "fps": 24, "audio": True}
            worker.work(self.cfg, os.open(os.devnull, os.O_RDONLY))
            factory.assert_called_once()
            self.assertEqual(factory.return_value.render.call_count, 2)
        for i, path in enumerate(paths):
            state = runner.status(self.cfg, path.name)
            self.assertEqual(state["state"], "completed")
            self.assertEqual(state["warm"], bool(i))
            receipt = runner.read(path / "video.sampling.json")
            self.assertEqual((receipt["seed"], receipt["steps"], receipt["width"]), (i, 8, 768))

    def test_unlimited_idle_reconnect_and_unload(self):
        # A new submission after a day of simulated idle time reuses the same engine.
        self.cfg.pop("idle_seconds")
        runner.write(self.config, self.cfg)
        self.assertEqual(runner.DEFAULT_IDLE_SECONDS, -1)
        first = self.submit(seed=17)
        submitted = []

        def advance(_):
            clock.monotonic.return_value += 86400
            if not submitted:
                submitted.append(self.submit(seed=18))
            else:
                (self.home / "unload").touch()

        with (
            patch.object(worker, "time") as clock,
            patch.object(worker, "LiteEngine") as factory,
            patch.object(worker, "verify", return_value={}),
        ):
            clock.time.return_value = 1800000000
            clock.monotonic.return_value = 0
            clock.sleep.side_effect = advance
            factory.return_value.render.return_value = {"steps": 8}
            worker.work(self.cfg, os.open(os.devnull, os.O_RDONLY))
            factory.assert_called_once()
            self.assertEqual(factory.return_value.render.call_count, 2)
        self.assertFalse(runner.read(first / "status.json")["warm"])
        self.assertTrue(runner.read(submitted[0] / "status.json")["warm"])
        self.assertFalse((self.home / "unload").exists())

    def test_explicit_timeout(self):
        self.cfg["idle_seconds"] = 600
        with patch.object(worker, "time") as clock:
            clock.monotonic.side_effect = [0, 0, 599, 600, 600]
            worker.work(self.cfg, os.open(os.devnull, os.O_RDONLY))
            clock.sleep.assert_called_once_with(0.5)

    def test_output_integrity(self):
        streams = [
            {
                "codec_type": "video",
                "nb_frames": "48",
                "width": 768,
                "height": 448,
                "avg_frame_rate": "24/1",
            }
        ]

        def verify(**kwargs):
            with patch.object(
                worker.subprocess, "check_output", return_value=json.dumps({"streams": streams})
            ):
                return worker.verify(self.home, self.plan(**kwargs))

        with self.assertRaises(RuntimeError):
            verify()
        self.assertFalse(verify(generate_audio=False)["audio"])
        streams.append({"codec_type": "audio", "channels": 2, "duration": "2.0"})
        self.assertTrue(verify()["audio"])
        streams[0]["nb_frames"] = "47"
        with self.assertRaises(RuntimeError):
            verify()


if __name__ == "__main__":
    unittest.main()

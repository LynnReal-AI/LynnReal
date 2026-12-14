"""Check the Flash MCP against the two published API graphs on CPU."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import race
import runner
from variants import STEPS, weights


class FlashTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.cfg = {"home": str(self.home), "input": str(self.home), "jobs": str(self.home / "jobs")}
        self.config = self.home / "config.json"
        race.prepare_demo(self.home, "flash3")

    def plan(self, **updates):
        args = {"whitebox": "", "first_frame": "", "dry_run": True}
        args.update(race.demo_request(self.home, self.cfg["variant"]))
        return runner.plan(self.cfg, **(args | updates))

    def test_graph_parity(self):
        for name in ("flash3", "flash30"):
            self.cfg["variant"] = name
            runner.write(self.config, self.cfg)
            path = race.CORE / f"workflows/api/omni2_{name}_lite_reference.json"
            graph = json.loads(path.read_text())
            opts = race.demo_request(self.home, name)
            self.assertEqual(graph["138"]["inputs"]["value"], opts["prompt"])
            self.assertEqual(graph["129"]["inputs"]["noise_seed"], opts["seed"])
            self.assertEqual(graph["124"]["inputs"]["steps"], STEPS[name])
            self.assertEqual(
                graph["205"]["inputs"],
                {"model": ["301", 0], "start_block": 2, "end_block": 28, "spatial_stride": 2},
            )
            self.assertEqual(
                graph["207"]["inputs"], {"model": ["205", 0], "shift_video": 12.0, "shift_audio": 3.0}
            )
            self.assertEqual(
                [Path(f).name for f in opts["image_refs"]],
                [graph[n]["inputs"]["image"] for n in ("137", "139")],
            )
            inventory = weights(name)
            self.assertEqual(len(inventory), 4)
            self.assertEqual(
                [p for p in inventory if p.startswith("diffusion_models/")],
                ["diffusion_models/" + graph["301"]["inputs"]["unet_name"]],
            )
            req = self.plan()
            with patch.object(runner, "check", return_value=[]):
                result = runner.submit(self.config, opts["prompt"], req)
            self.assertEqual(
                (result["variant"], result["steps"], result["frames"]), (name, STEPS[name], 120)
            )
            self.assertTrue(result["generate_audio"])
            self.assertEqual(runner.effective(opts["prompt"], req), opts["prompt"])

    def test_refiner(self):
        for name, steps in [("flash3", 4), ("flash30", 31)]:
            self.cfg["variant"] = name
            runner.write(self.config, self.cfg)
            self.assertEqual(runner.output_size(self.plan()), (1792, 768))
            req = self.plan(enable_1080p=True)
            self.assertEqual(runner.output_size(req), (2520, 1080))
            with patch.object(runner, "check", return_value=[]), patch.object(
                runner, "missing_enhancement", return_value=[]
            ) as check:
                result = runner.submit(self.config, "test", req)
                self.assertEqual(result["steps"], steps)
                check.assert_called_once_with(self.cfg, False)
            regular = self.plan(width=1024, height=576, enable_1080p=True)
            self.assertEqual(runner.output_size(regular), (1920, 1080))
            with self.assertRaisesRegex(ValueError, "Base 8"):
                self.plan(enable_1080p=True, enable_second_pass=True)
            with self.assertRaisesRegex(ValueError, "21:9"):
                self.plan(enable_1080p=True, width=1024, height=768)

    def test_modes(self):
        self.cfg["variant"] = "flash3"
        self.assertEqual(self.plan(seconds=15)["frames"], 360)
        self.assertEqual(self.plan(image_refs=[])["task"], "t2v")
        image = race.demo_request(self.home, "flash3")["image_refs"][0]
        self.assertEqual(self.plan(image_refs=[], first_frame=image)["task"], "ti2v")
        with self.assertRaises(ValueError):
            self.plan(width=1824)
        with self.assertRaisesRegex(ValueError, "Base 8"):
            self.plan(whitebox="white.mp4")
        with self.assertRaises(ValueError):
            self.plan(image_refs=[image] * 10)
        with self.assertRaises(ValueError):
            weights("flash8")


if __name__ == "__main__":
    unittest.main()

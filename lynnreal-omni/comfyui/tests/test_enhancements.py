"""Offline optional weight selection, reuse and integrity checks."""
import hashlib
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py"
spec = importlib.util.spec_from_file_location("enhancements", path)
weights = importlib.util.module_from_spec(spec)
spec.loader.exec_module(weights)


class Options(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "models"

    def test_full_costs(self):
        plan = weights.plan(self.root, "base8")
        self.assertEqual(plan["none"]["bytes"], 0)
        self.assertEqual(plan["refiner"]["bytes"], 40848394577)
        self.assertEqual(plan["second"]["bytes"], 40927126905)
        self.assertFalse(self.root.exists())
        for variant in ("flash3", "flash30"):
            self.assertNotIn("second", weights.plan(self.root, variant))
            with self.assertRaises(SystemExit):
                weights.plan(self.root, variant, "second")

    def test_incremental_download(self):
        def mock_download(repo_id, revision, filename, local_dir):
            self.assertEqual(repo_id, weights.REPO)
            self.assertRegex(revision, "^[0-9a-f]{40}$")
            target = local_dir / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(target.name.encode())
            return target

        fake = {n: (len(n), hashlib.sha256(n.encode()).hexdigest()) for n in weights.FILES}
        with patch.object(weights, "FILES", fake), patch.dict("sys.modules", {
            "huggingface_hub": SimpleNamespace(hf_hub_download=mock_download)
        }):
            weights.fetch(self.root, weights.plan(self.root, "flash3")["refiner"])
            plan = weights.plan(self.root, "base8")
            self.assertEqual(plan["refiner"]["bytes"], 0)
            self.assertEqual(list(plan["second"]["files"]), [weights.SECOND])
            weights.fetch(self.root, plan["second"])
            self.assertEqual(weights.plan(self.root, "base8")["second"]["bytes"], 0)
            sidecar = self.root / weights.FOLDER / weights.SECOND
            sidecar.write_bytes(b"x" * len(weights.SECOND))
            with self.assertRaises(SystemExit):
                weights.plan(self.root, "base8")
            self.assertEqual(sidecar.read_bytes(), b"x" * len(weights.SECOND))

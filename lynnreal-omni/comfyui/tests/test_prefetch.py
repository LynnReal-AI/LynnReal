"""CPU policy and mmap tests for the optional read-ahead worker."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
from unittest import TestCase
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'custom_nodes/ComfyUI-LynnReal-Omni2-Native/prefetch.py'
spec = importlib.util.spec_from_file_location("prefetch", FILE)
prefetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prefetch)


class Prefetch(TestCase):
    def test_graphs_opt_in_without_changing_sampler_inputs(self):
        for path in (ROOT / "workflows/api").glob("*.json"):
            api = json.loads(path.read_text())
            self.assertFalse(prefetch.requested(api, "301"))
            api["314"]["inputs"]["enable_1080p"] = True
            self.assertTrue(prefetch.requested(api, "301"))
            self.assertFalse(prefetch.requested(api, "302"))
            self.assertNotIn(["314", 0], api["125"]["inputs"].values())

    def test_memory_budget_excludes_live_and_dirty_pages(self):
        stats = dict(file=100, inactive_file=4, file_mapped=50, shmem=3,
                     file_dirty=5, file_writeback=1, unevictable=2)
        self.assertEqual(prefetch.reclaimable(stats, "inactive_file"), 39)
        self.assertEqual(prefetch.reclaimable({"total_inactive_file": 5}, "total_inactive_file"), 5)

    def test_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "weights"
            file.touch()
            with patch.object(prefetch, "headroom", return_value=20 * prefetch.GIB), \
                    patch.object(prefetch.threading, "Thread") as worker:
                prefetch.start(file)
                worker.assert_not_called()
            with patch.dict(os.environ, {"LYNNREAL_PREFETCH": "0"}), \
                    patch.object(prefetch, "headroom") as check:
                prefetch.start(file)
                check.assert_not_called()

    def test_read_and_cancel(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "weights"
            file.write_bytes(bytes(8193))
            for cancelled, count in [(False, 1), (True, 0)]:
                event = threading.Event()
                prefetch._pending[file] = event
                if cancelled:
                    prefetch.stop(file)
                with patch.object(prefetch, "headroom", return_value=64 * prefetch.GIB) as free:
                    prefetch._warm(file, event, 8193, lambda: False)
                    self.assertEqual(free.call_count, count)
                self.assertNotIn(file, prefetch._pending)

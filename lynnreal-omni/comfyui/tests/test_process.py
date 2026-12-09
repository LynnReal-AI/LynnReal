"""Verify the subprocess boundary without a model or GPU."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest

mm = types.ModuleType('comfy.model_management')
mm.unload_all_models = lambda: None
mm.soft_empty_cache = lambda: None
mm.throw_exception_if_processing_interrupted = lambda: None
comfy = types.ModuleType('comfy'); comfy.model_management = mm
utils = types.ModuleType('comfy.utils')
utils.ProgressBar = lambda _: types.SimpleNamespace(update_absolute=lambda *args: None)
sys.modules.update({'folder_paths': types.ModuleType('folder_paths'), 'comfy': comfy, 'comfy.model_management': mm, 'comfy.utils': utils})
spec = importlib.util.spec_from_file_location('omni_nodes', Path(__file__).resolve().parents[1] / 'custom_nodes/ComfyUI-LynnReal-Omni2/nodes.py')
nodes = importlib.util.module_from_spec(spec); spec.loader.exec_module(nodes)

class ProcessTests(unittest.TestCase):
    def test_child_failure_does_not_report_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); script=root/'fail.py'; script.write_text('raise RuntimeError("intentional test failure")')
            with self.assertRaisesRegex(RuntimeError, 'intentional test failure'):
                nodes.execute(dict(root=root,python=sys.executable,device='0'),[script],root/'out.mp4')

    def test_zero_exit_without_video_is_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); script=root/'empty.py'; script.write_text('pass')
            with self.assertRaisesRegex(RuntimeError, 'produced no video'):
                nodes.execute(dict(root=root,python=sys.executable,device='0'),[script],root/'out.mp4')

    def test_interrupt_stops_process(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); script=root/'wait.py'; script.write_text('import time\ntime.sleep(30)')
            def interrupt(): raise InterruptedError('ComfyUI interrupt')
            mm.throw_exception_if_processing_interrupted=interrupt
            try:
                with self.assertRaises(InterruptedError):
                    nodes.execute(dict(root=root,python=sys.executable,device='0'),[script],root/'out.mp4')
            finally:
                mm.throw_exception_if_processing_interrupted=lambda:None

if __name__=='__main__':unittest.main()

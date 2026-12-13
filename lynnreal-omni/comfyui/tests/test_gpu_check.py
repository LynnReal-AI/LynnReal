"""Install-time guidance must work before ComfyUI starts."""
import importlib.util
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

path = Path(__file__).resolve().parents[1] / "custom_nodes/ComfyUI-LynnReal-Omni2-Native/check_gpu.py"
spec = importlib.util.spec_from_file_location("omni_gpu_check", path)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class HardwareCheck(TestCase):
    def test_heterogeneous(self):
        cuda = Mock()
        cuda.device_count.return_value = 3
        cuda.get_device_name.return_value = "RTX 4090"
        cuda.mem_get_info.side_effect = [(f*check.GIB, t*check.GIB) for f,t in [(21,24),(45,48),(7,48)]]
        a,b,c = check.inspect_devices(cuda)
        self.assertEqual([a["profile"], b["profile"], c["profile"]], ["bounded", "adaptive", "adaptive"])
        self.assertTrue(a["retry_after_oom"])
        self.assertFalse(b["retry_after_oom"])
        self.assertTrue(c["limited_free_memory"])
        self.assertFalse(b["limited_free_memory"])
        self.assertTrue(all(not card["start_args"] for card in (a,b,c)))

    def test_cpu(self):
        cuda = Mock()
        cuda.device_count.return_value = 0
        self.assertEqual(check.inspect_devices(cuda), [])

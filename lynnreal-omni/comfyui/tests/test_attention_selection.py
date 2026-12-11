"""Exercise GPU backend selection without importing CUDA model dependencies."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[2]


class AttentionSelectionTests(unittest.TestCase):
    def selector(self, source, capability, implementation):
        tree = ast.parse(source.read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == 'inference_attention')
        calls = []
        devices = []

        def get_capability(device):
            devices.append(device)
            return capability

        def validate(requested):
            calls.append(requested)
            return requested, {'implementation': implementation}

        namespace = {'torch': SimpleNamespace(cuda=SimpleNamespace(
            get_device_capability=get_capability)), 'training_attention': validate}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), 'exec'), namespace)
        return namespace['inference_attention'], calls, devices

    def test_hopper_preserves_fa3_and_ada_uses_native_flash(self):
        for source in (ROOT / 'model/runtime.py', ROOT / 'comfyui/repair/model/runtime.py'):
            for capability, implementation, expected in (
                ((9, 0), 'upstream_fa3_autograd', 'auto'),
                ((8, 9), '_native_flash', '_native_flash'),
            ):
                with self.subTest(source=source, capability=capability):
                    fn, calls, devices = self.selector(source, capability, implementation)
                    self.assertEqual(fn('cuda:0')[1]['implementation'], implementation)
                    self.assertEqual(calls, [expected])
                    self.assertEqual(devices, ['cuda:0'])

    def test_unvalidated_implementation_is_rejected(self):
        for source in (ROOT / 'model/runtime.py', ROOT / 'comfyui/repair/model/runtime.py'):
            fn, _, _ = self.selector(source, (8, 9), 'flash')
            with self.assertRaisesRegex(RuntimeError, 'Unsupported inference attention'):
                fn('cuda:0')


if __name__ == '__main__':
    unittest.main()

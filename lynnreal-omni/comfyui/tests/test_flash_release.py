"""Cross-check both public Flash graphs, the MP4 and all public bundles."""
import json
from pathlib import Path
import shutil
import subprocess
from unittest import TestCase
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class FlashRelease(TestCase):
    def test_release(self):
        with ZipFile(ROOT / "release/Omni2_Flash_ComfyUI.zip") as starter:
            self.assertEqual(starter.testzip(), None)
            for name in starter.namelist():
                if Path(name).name in ("lbh_backbone.py", "upscale_core.py", "LICENSE-LBH"):
                    self.assertEqual(starter.read(name), (ROOT.parent / "model" / Path(name).name).read_bytes())
                    continue
                self.assertIn(Path(name).suffix, (".json", ".py", ".png", ".js", ".md"))
                if name.startswith("custom_nodes/"):
                    self.assertEqual(starter.read(name), (ROOT / name).read_bytes())
            for steps in (3, 30):
                variant = f"flash{steps}"
                filename = f"omni2_{variant}_lite_reference.json"
                ui = (ROOT / "workflows" / filename).read_bytes()
                graph = json.loads(ui)
                api = json.loads((ROOT / "workflows/api" / filename).read_text())
                self.assertEqual(ui, starter.read("user/default/workflows/" + filename))
                with ZipFile(ROOT / "release" / f"Omni2_{variant}_lite_workflow.zip") as wf:
                    self.assertEqual(wf.namelist(), [filename])
                    self.assertEqual(wf.read(filename), ui)
                nodes = {n["id"]: n for n in graph["nodes"]}
                self.assertEqual(graph["last_node_id"], max(nodes))
                self.assertEqual(set(api), {str(i) for i in nodes if i != 319})
                self.assertEqual(nodes[314]["widgets_values"], [False])
                self.assertEqual(nodes[319]["type"], "MarkdownNote")
                for phrase in ("超分默认关闭", "off by default", f"{steps} steps"):
                    self.assertIn(phrase, nodes[319]["widgets_values"][0])
                self.assertEqual(api["124"]["inputs"]["steps"], steps)
                self.assertEqual(api["301"]["inputs"]["unet_name"], f"omni2_{variant}_lite.safetensors")
                self.assertEqual(api["136"]["inputs"]["vae"], ["302",0])
                self.assertEqual(api["122"]["inputs"]["vae"], ["302",0])
                self.assertEqual(api["138"]["inputs"]["value"].encode(), (ROOT/"prompts/deepsea.txt").read_bytes())
                self.assertEqual(api["314"]["inputs"], {"enable_1080p": False})
                self.assertNotIn("315", api)
                self.assertEqual(api["316"]["inputs"], dict(
                    samples=["125",0], model=["301",0], clip=["128",0],
                    prompt=["138",0], enabled=["314",0]))
                self.assertEqual(api["122"]["inputs"]["samples"], ["316",0])
                self.assertEqual(api["121"]["inputs"]["samples"], ["125",0])
                self.assertEqual(api["318"]["inputs"],dict(images=["122",0],enabled=["314",0]))
                self.assertEqual(api["208"]["inputs"]["images"], ["318",0])
                self.assertEqual(api["121"]["class_type"], "VAEDecodeAudio")
                self.assertEqual(api["208"]["inputs"]["audio"], ["121",0])
                self.assertEqual(api["130"]["inputs"]["audio"], ["208",1])
                self.assertEqual(api["132"]["inputs"]["value"], 15)
                self.assertEqual(api["129"]["inputs"]["noise_seed"], 777)
                for i, pic in enumerate(("137", "139")):
                    self.assertEqual(api["136"]["inputs"][f"ref_images.ref_image_{i}"], [pic,0])
                    src = "input/" + api[pic]["inputs"]["image"]
                    self.assertEqual(starter.read(src), (ROOT / "examples" / src).read_bytes())
                for link,a,i,b,j,kind in graph["links"]:
                    src, dst = nodes[a]["outputs"][i], nodes[b]["inputs"][j]
                    self.assertIn(link,src["links"])
                    self.assertEqual(link,dst["link"])
                    self.assertEqual(src["type"],kind)
                    self.assertIn(kind,dst["type"].split(","))
                    self.assertEqual(api[str(b)]["inputs"][dst["name"]],[str(a),i])
                    self.assertLess(nodes[a]["order"],nodes[b]["order"])
                if steps == 3 and shutil.which("ffprobe"):
                    meta = json.loads(subprocess.check_output([
                        "ffprobe", "-v","error","-show_entries","format_tags:stream=duration,nb_frames,codec_type",
                        "-of","json",str(ROOT/"examples/demo/deepsea_flash3_15s.mp4")]))
                    self.assertEqual(json.loads(meta["format"]["tags"]["workflow"]),graph)
                    self.assertEqual({s["codec_type"] for s in meta["streams"]},{"audio","video"})
                    self.assertTrue(all(float(s["duration"])==15 for s in meta["streams"]))

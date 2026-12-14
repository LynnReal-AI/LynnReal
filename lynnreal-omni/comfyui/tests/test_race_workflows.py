"""Keep both first-frame and whitebox graphs executable through the same signal paths."""
from pathlib import Path
import json
import shutil
import subprocess
from zipfile import ZipFile
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]


class RaceWorkflow(TestCase):
    def test_graphs(self):
        for seconds in (4, 15):
            name = f"omni2_base8_race_{seconds}s.json"
            ui = json.loads((ROOT/"workflows"/name).read_text())
            api = json.loads((ROOT/"workflows/api"/name).read_text())
            nodes = {n["id"]:n for n in ui["nodes"]}
            self.assertEqual(len(nodes), 28)
            self.assertEqual(set(api), {str(i) for i in nodes if i != 319})
            self.assertEqual(nodes[319]["type"], "MarkdownNote")
            for toggle in (314, 315):
                self.assertEqual(nodes[toggle]["widgets_values"], [False])
            for phrase in ("两个开关默认关闭", "Both switches start off", "12 total"):
                self.assertIn(phrase, nodes[319]["widgets_values"][0])
            self.assertEqual(len(ui["links"]),43)
            inputs = {int(k):v["inputs"] for k,v in api.items()}
            self.assertEqual(inputs[311]["seconds"],["132",0])
            self.assertEqual(inputs[132]["value"],seconds)
            self.assertEqual(inputs[137]["image"],"race_first.png")
            self.assertEqual(inputs[310]["file"],"race_whitebox_15s.mp4" if seconds==15 else "race_whitebox.mp4")
            self.assertEqual(inputs[313],dict(clip=["128",0],prompt=["138",0],structure=["312",0],
                             output_frames=["311",1],model=["301",0],first_frame=["137",0],vae=["302",0]))
            self.assertEqual(inputs[207]["model"],["313",2])
            self.assertEqual(inputs[120]["vae_name"], "minimax_h3_audio_vae_fp32.safetensors")
            self.assertEqual(inputs[121], dict(samples=["125",0], vae=["120",0]))
            self.assertEqual(inputs[208], dict(images=["318",0], audio=["121",0], seconds=["132",0]))
            self.assertEqual(inputs[130]["images"], ["208",0])
            self.assertEqual(inputs[130]["audio"], ["208",1])
            self.assertEqual(inputs[314], {"enable_1080p": False})
            self.assertEqual(inputs[315], {"enable_second_pass": False})
            self.assertEqual(inputs[316]["samples"], ["125",0])
            self.assertEqual(inputs[317]["samples"], ["316",0])
            self.assertEqual(inputs[316]["enabled"], ["314",0])
            self.assertEqual(inputs[317]["enabled"], ["315",0])
            self.assertEqual(inputs[317]["noise"], ["129",0])
            self.assertEqual(inputs[122]["samples"], ["317",0])
            self.assertEqual(inputs[318], dict(images=["122",0], enabled=["314",0]))
            self.assertEqual(inputs[124]["steps"],8)
            self.assertEqual(inputs[130]["fps"],24)
            prompt = (ROOT/f"prompts/race_{seconds}s.txt").read_bytes()
            self.assertEqual(inputs[138]["value"].encode(),prompt)
            self.assertEqual(nodes[138]["widgets_values"][0].encode(),prompt)
            self.assertEqual(prompt.count(b"At four seconds"),int(seconds>4))
            self.assertNotIn(b"sweeps left",prompt)
            self.assertNotIn(b"bends left",prompt)
            for link, a, i, b, j, kind in ui["links"]:
                src, dst = nodes[a]["outputs"][i], nodes[b]["inputs"][j]
                self.assertIn(link,src["links"])
                self.assertEqual(link,dst["link"])
                self.assertEqual(src["type"],kind)
                self.assertIn(kind,dst["type"].split(","))
                self.assertEqual(inputs[b][dst["name"]],[str(a),i])
                self.assertLess(nodes[a]["order"],nodes[b]["order"])

    def test_starter(self):
        name = "omni2_base8_race_4s.json"
        api = json.loads((ROOT / "workflows/api" / name).read_text())
        self.assertEqual(api["301"]["inputs"]["unet_name"], "omni2_base8_lite.safetensors")
        self.assertEqual(api["312"]["inputs"], {"pixels": ["311", 0], "vae": ["302", 0]})
        self.assertEqual(api["313"]["class_type"], "LynnRealOmni2FirstFrameStructure")
        nodes = (ROOT / "custom_nodes/ComfyUI-LynnReal-Omni2-Native").glob("*.py")
        files = {p.relative_to(ROOT).as_posix(): p for p in nodes}
        folder = "custom_nodes/ComfyUI-LynnReal-Omni2-Native/"
        files[folder+"AGENTS.md"] = ROOT / folder / "AGENTS.md"
        files[folder+"web/refiner.js"] = ROOT / folder / "web/refiner.js"
        for asset in ("upscale_core.py", "lbh_backbone.py", "LICENSE-LBH"):
            files[folder+asset] = ROOT.parent / "model" / asset
        files["user/default/workflows/" + name] = ROOT / "workflows" / name
        for node, key in (("137", "image"), ("310", "file")):
            path = "input/" + api[node]["inputs"][key]
            files[path] = ROOT / "examples" / path
        with ZipFile(ROOT / "release/Omni2_Base8_ComfyUI.zip") as z:
            self.assertCountEqual(z.namelist(), files)
            for dst, src in files.items():
                self.assertEqual(z.read(dst), src.read_bytes())
        with ZipFile(ROOT / "release/Omni2_base8_race_workflow.zip") as z:
            self.assertEqual(z.namelist(), [name])
            self.assertEqual(z.read(name), (ROOT / "workflows" / name).read_bytes())

    def test_showcase(self):
        if not shutil.which("ffprobe"):
            self.skipTest("ffprobe not installed")
        data = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height,nb_frames,r_frame_rate:format_tags=workflow,prompt", "-of", "json",
            ROOT / "examples/demo/race_base8_15s.mp4",
        ])
        meta = json.loads(data)
        name = "omni2_base8_race_15s.json"
        for tag, folder in (("workflow", "workflows"), ("prompt", "workflows/api")):
            graph = json.loads((ROOT / folder / name).read_text())
            self.assertEqual(json.loads(meta["format"]["tags"][tag]), graph)
        self.assertEqual(meta["streams"], [dict(
            codec_type="video", width=1024, height=576, nb_frames="360", r_frame_rate="24/1"
        )])

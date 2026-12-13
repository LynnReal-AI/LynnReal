"""Build the native Base 8 first-frame and whitebox workflows and the starter ZIP."""
import json
from build_native import PORTS, ROOT, graph_builder
from build_flash import PACK, archive

WHITE_PORTS = {
    **PORTS,
    310: ["LoadVideo", [("file","COMBO",1)], [("VIDEO","VIDEO")]],
    311: ["LynnRealOmni2StructureFrames", [("video","VIDEO",0),("width","INT",1),
          ("height","INT",1),("seconds","FLOAT",1)], [("pixels","IMAGE"),("output_frames","INT")]],
    312: ["VAEEncode", [("pixels","IMAGE",0),("vae","VAE",0)], [("LATENT","LATENT")]],
    313: ["LynnRealOmni2FirstFrameStructure",
          [("structure","LATENT",0),("clip","CLIP",0),("prompt","STRING",0),
           ("output_frames","INT",0),("first_frame","IMAGE",0),("vae","VAE",0),("model","MODEL",0)],
          [("positive","CONDITIONING"),("empty_av","LATENT"),("render_model","MODEL")]],
    129: ["LynnRealOmni2StructureNoise", [("noise_seed","INT",1)], [("NOISE","NOISE")]],
}


def build(seconds):
    NAME = f"omni2_base8_race_{seconds}s.json"
    nodes, links, api, colors, add, wire = graph_builder(WHITE_PORTS)
    add(301,0,"Base 8 · Lite + distillation",40,120,470,95,"omni2_base8_lite.safetensors")
    add(128,0,"Qwen3-VL · first image + text",40,360,470,145,
        "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors","minimax","default")
    add(302,0,"Light Video VAE · 26 blocks",40,645,470,100,"lynnreal_omni_light_vae_fp16.safetensors")
    add(120,0,"Audio VAE · stereo",40,855,470,100,"minimax_h3_audio_vae_fp32.safetensors")
    add(132,0,"Duration · seconds at 24 fps",40,1080,470,80,float(seconds))
    add(310,1,"Structure · 赛车白模",625,140,450,365,"race_whitebox_15s.mp4" if seconds == 15 else "race_whitebox.mp4")
    add(137,1,"First frame · 外观与首帧",1110,140,390,355,"race_first.png","image")
    add(311,1,"Whitebox · align to 24 fps",625,630,450,162,1024,576,float(seconds))
    wire(310,311,"video")
    wire(132,311,"seconds")
    add(312,1,"VAE Encode · structure only",675,850,350,90)
    wire(311,312,"pixels")
    wire(302,312,"vae")
    add(138,1,f"Prompt · 隧道追车 {seconds}s",625,1010,875,390,(ROOT/f"prompts/race_{seconds}s.txt").read_bytes().decode())
    add(313,1,"Base 8 · First frame + whitebox",1125,645,375,240)
    wire(312,313,"structure")
    wire(128,313,"clip")
    wire(138,313,"prompt")
    wire(311,313,"output_frames",1)
    wire(137,313,"first_frame")
    wire(302,313,"vae")
    wire(301,313,"model")
    add(207,2,"H3 · video / audio shift",1600,120,330,120,12.,3.)
    wire(313,207,"model",2)
    add(129,2,"Whitebox · packed noise",1600,340,330,105,20261209,"fixed")
    add(126,2,"Basic Guider",1600,550,330,85)
    wire(207,126,"model")
    wire(313,126,"conditioning")
    add(123,2,"KSampler Select",1600,750,330,75,"euler")
    add(124,2,"Basic Scheduler · 8 steps",1600,960,330,155,"simple",8,1.)
    wire(207,124,"model")
    add(125,2,"Sampler Custom Advanced",2020,505,365,175)
    for source, pin in [(129,"noise"),(126,"guider"),(123,"sampler"),(124,"sigmas"),(313,"latent_image")]:
        wire(source,125,pin,int(source==313))
    add(122,3,"VAE Decode · video",2500,260,305,90)
    add(121,3,"VAE Decode · audio",2500,510,305,90)
    for dst,vae in [(122,302),(121,120)]:
        wire(125,dst,"samples")
        wire(vae,dst,"vae")
    add(208,3,"Trim video + audio · 24 fps",2500,780,305,110)
    wire(122,208,"images")
    wire(121,208,"audio")
    wire(132,208,"seconds")
    add(130,4,"Create Video · stereo",2920,315,465,190,24,8,"sRGB","none")
    wire(208,130,"images")
    wire(208,130,"audio",1)
    add(92,4,"Save Video · Base 8 whitebox",2920,650,465,415,
        f"video/Omni2/race_{seconds}s","auto","auto","auto")
    wire(130,92,"video")
    groups = [dict(id=i+1,title=title,bounding=box,color=colors[i],font_size=26,flags={})
              for i,(title,box) in enumerate([
                  ("01   Models & duration",[10,10,530,1230]),("02   First frame   +   VAE whitebox",[585,10,955,1440]),
                  ("03   Base 8   /   Sampling",[1565,10,855,1180]),("04   Decode",[2460,130,385,850]),
                  ("05   Output",[2880,190,550,940])])]
    graph = dict(last_node_id=max(nodes),last_link_id=len(links),nodes=list(nodes.values()),
                 links=links,groups=groups,config={},extra={"ds":{"scale":.4,"offset":[50,55]}},version=.4)
    for folder,data in [("workflows",graph),("workflows/api",api)]:
        (ROOT/folder/NAME).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")


def package():
    graph = ROOT / "workflows/omni2_base8_race_4s.json"
    archive("Omni2_base8_race_workflow.zip", [(graph, graph.name)])
    files = [(graph, "user/default/workflows/" + graph.name)]
    for name in ("race_first.png", "race_whitebox.mp4"):
        files.append((ROOT / "examples/input" / name, "input/" + name))
    for src in sorted((ROOT / "custom_nodes" / PACK).glob("*.py")):
        files.append((src, src.relative_to(ROOT).as_posix()))
    archive("Omni2_Base8_ComfyUI.zip", files)


if __name__ == "__main__":
    for sec in (4, 15):
        build(sec)
    package()

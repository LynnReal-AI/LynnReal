"""Build the native Base 8 first-frame and whitebox workflows and the starter ZIP."""
import json
from build_native import PORTS, ROOT, STAGE, graph_builder, usage_note
from build_flash import archive, node_files

WHITE_PORTS = {
    315: ["LynnRealOmni2SecondToggle", [("enable_second_pass","BOOLEAN",1)], [("enabled","BOOLEAN")]],
    317: ["LynnRealOmni2SecondPass", STAGE+[("noise","NOISE",0)], [("LATENT","LATENT")]],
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
    colors.extend(["#aa7525","#8257b8"])
    add(314,5,"1080p 超分   /   Refiner  ·  +1",40,140,470,80,False)
    add(315,6,"细节二采   /   Second pass  ·  +3",40,300,470,80,False)
    usage_note(nodes, 40, 435, 470, 270, (
        f"**Base 8 · {seconds} 秒示例 · 默认 8 步**  \n"
        "首帧图决定外观，白模视频引导动作与构图。替换素材、更新提示词和时长后，点击「运行」。\n\n"
        "两个开关默认关闭。装好增强权重后，开启**超分**可用 9 步输出 1080p。开启**二采**会自动开启超分，再用 3 步细化画面，共 12 步。关闭超分会同时关闭二采。\n\n"
        f"**Base 8 · {seconds} s example · 8 steps by default**  \n"
        "Use the first frame for appearance and the whitebox clip for motion and framing. Update the prompt and duration, then click Run.\n\n"
        "Both switches start off. Install the enhancement weights and enable **Refiner** for 1080p in 9 steps. **Second pass** enables Refiner and adds 3 detail steps (12 total). Turning off Refiner disables both."
    ))
    add(301,0,"Base 8 · Lite + distillation",40,860,470,95,"omni2_base8_lite.safetensors")
    add(128,0,"Qwen3-VL · first image + text",40,1055,470,145,
        "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors","minimax","default")
    add(302,0,"Light Video VAE · 26 blocks",40,1265,470,100,"lynnreal_omni_light_vae_fp16.safetensors")
    add(120,0,"Audio VAE · stereo",40,1440,470,100,"minimax_h3_audio_vae_fp32.safetensors")
    add(132,0,"Duration · seconds at 24 fps",40,1625,470,80,float(seconds))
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
    add(316,5,"1080p Refiner  ·  潜空间单步重建",2520,250,410,190)
    add(317,6,"Second pass  ·  3 步细节二采",2520,750,410,208)
    for dst,src,toggle in ((316,125,314),(317,316,315)):
        wire(src,dst,"samples")
        wire(301,dst,"model")
        wire(128,dst,"clip")
        wire(138,dst,"prompt")
        wire(toggle,dst,"enabled")
        nodes[dst]["color"] = "#414854"
    wire(129,317,"noise")
    add(122,3,"VAE Decode · video",3090,250,340,90)
    add(121,3,"VAE Decode · audio",3090,710,340,90)
    for dst,vae in [(122,302),(121,120)]:
        wire(317 if dst==122 else 125,dst,"samples")
        wire(vae,dst,"vae")
    add(318,3,"1080p · Crop canvas",3090,490,340,85)
    wire(122,318,"images")
    wire(314,318,"enabled")
    add(208,3,"Trim video + audio · 24 fps",3090,960,340,110)
    wire(318,208,"images")
    wire(121,208,"audio")
    wire(132,208,"seconds")
    add(130,4,"Create Video · stereo",3580,315,465,190,24,8,"sRGB","none")
    wire(208,130,"images")
    wire(208,130,"audio",1)
    add(92,4,"Save Video · Base 8 whitebox",3580,650,465,415,
        f"video/Omni2/race_{seconds}s","auto","auto","auto")
    wire(130,92,"video")
    groups = [dict(id=i+1,title=title,bounding=box,color=color,font_size=26,flags={})
              for i,(title,box,color) in enumerate([
                  ("00   Output quality   /   输出画质",[10,10,530,730],"#387081"),
                  ("01   Models & duration",[10,765,530,1000],colors[0]),
                  ("02   First frame   +   VAE whitebox",[585,10,955,1440],colors[1]),
                  ("03   Base 8   /   Sampling",[1565,10,855,1180],colors[2]),
                  ("04   1080p Refiner   /   +1 step",[2460,110,530,395],"#785a2e"),
                  ("05   Second pass   /   +3 steps",[2460,610,530,410],"#594371"),
                  ("06   Decode",[3040,110,440,1030],colors[3]),
                  ("07   Output",[3530,190,570,990],colors[4])])]
    graph = dict(last_node_id=max(nodes),last_link_id=len(links),nodes=list(nodes.values()),
                 links=links,groups=groups,config={},extra={"ds":{"scale":.6,"offset":[180,200]}},version=.4)
    for folder,data in [("workflows",graph),("workflows/api",api)]:
        (ROOT/folder/NAME).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")


def package():
    graph = ROOT / "workflows/omni2_base8_race_4s.json"
    archive("Omni2_base8_race_workflow.zip", [(graph, graph.name)])
    files = [(graph, "user/default/workflows/" + graph.name)]
    for name in ("race_first.png", "race_whitebox.mp4"):
        files.append((ROOT / "examples/input" / name, "input/" + name))
    files.extend(node_files())
    archive("Omni2_Base8_ComfyUI.zip", files)


if __name__ == "__main__":
    for sec in (4, 15):
        build(sec)
    package()

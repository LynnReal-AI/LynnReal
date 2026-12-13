"""Build native Omni 2 UI workflows and executable API graphs from the same edges.
native_ports.json retains the stock sockets and node IDs of the 1.0 R2V workflow.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORTS = {int(k): v for k, v in json.loads((ROOT / "native_ports.json").read_text()).items()}
PORTS.update({
    301: ["LynnRealOmni2LiteLoader", [("unet_name","COMBO",1)], [("MODEL","MODEL")]],
    302: ["LynnRealOmni2LightVAE", [("vae_name","COMBO",1)], [("VAE","VAE")]],
    204: ["LynnRealOmni2Projections", [("model","MODEL",0),("variant","COMBO",1)], [("MODEL","MODEL")]],
    205: ["LynnRealOmni2FlashCompression", [("model","MODEL",0),("start_block","INT",1),
          ("end_block","INT",1),("spatial_stride","INT",1)], [("MODEL","MODEL")]],
    207: ["MiniMaxH3SigmaShift", [("model","MODEL",0),("shift_video","FLOAT",1),
          ("shift_audio","FLOAT",1)], [("MODEL","MODEL")]],
    208: ["LynnRealOmni2TrimAV", [("images","IMAGE",0),("audio","AUDIO",0),("seconds","FLOAT",0)],
          [("IMAGE","IMAGE"),("AUDIO","AUDIO")]],
})
RECIPES = {"flash3": ("Flash 3",3), "flash30": ("Flash 30",30),
           "base": ("Base 30",30), "base8": ("Base 8 · LoRA",8)}


def graph_builder(ports):
    nodes, links, api = {}, [], {}
    colors = ["#294667","#275454","#51416c","#66462e","#305441"]

    def add(i, area, title, x, y, w, h, *values):
        kind, ins, outs = ports[i]
        inputs = [dict(name=k, type=t, link=None, **({"widget":{"name":k}} if widget else {}))
                  for k,t,widget in ins]
        outputs = [dict(name=k, type=t, links=[]) for k,t in outs]
        named = dict(zip([k for k,t,widget in ins if widget],values))
        if i == 129:
            named["control_after_generate"] = "fixed"
        nodes[i] = dict(id=i,type=kind,title=title,pos=[x,y],size=[w,h],order=len(nodes),flags={},mode=0,
                        inputs=inputs,outputs=outputs,properties={"Node name for S&R":kind},
                        widgets_values=list(values),widgets_values_named=named,color=colors[area],bgcolor="#222933")
        api[str(i)] = dict(class_type=kind, inputs={k:v for k,v in named.items()
                           if k not in {"upload","control_after_generate","codec"} or i==130})

    def wire(src, dst, name, slot=0):
        index, pin = next((j,p) for j,p in enumerate(nodes[dst]["inputs"]) if p["name"]==name)
        out = nodes[src]["outputs"][slot]
        assert out["type"] in pin["type"].split(",") and pin["link"] is None
        link = len(links)+1
        links.append([link,src,slot,dst,index,out["type"]])
        pin["link"] = link
        out["links"].append(link)
        api[str(dst)]["inputs"][name] = [str(src),slot]

    return nodes, links, api, colors, add, wire


def build(variant, lite=False):
    label, steps = RECIPES[variant]
    if lite:
        label += " Lite"
    nodes, links, api, colors, add, wire = graph_builder(PORTS)
    if lite:
        add(301,0,"Diffusion Model · "+label,40,120,500,95,"omni2_"+variant+"_lite.safetensors")
    else:
        add(127,0,"Diffusion Model · "+label,40,120,500,95,"omni2_"+variant+".safetensors","default")
    add(128,0,"Qwen3-VL · CLIP Loader",40,310,500,130,
        "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors","minimax","default")
    video_vae = 302 if lite else 119
    if lite:
        add(302,0,"Light Video VAE · 26 blocks",40,535,500,100,"lynnreal_omni_light_vae_fp16.safetensors")
    else:
        add(119,0,"Video VAE",40,535,500,70,"minimax_h3_video_vae_fp16.safetensors")
    add(120,0,"Audio VAE",40,705,500,100 if lite else 70,"minimax_h3_audio_vae_fp32.safetensors")
    add(115,0,"Resolution · 21:9",40,880,500,180,"21:9 (Ultrawide)",1.3125,32)
    add(132,0,"Duration · seconds",40,1150,500,70,15.0)
    add(131,0,"Align frames · 24 fps",40,1310,500,135,
        "max(5, round(a * 24)) + (5 - (max(5, round(a * 24)) % 17)) % 17")
    wire(132,131,"values.a")
    model = 301 if lite else 127
    if variant != "base" and not lite:
        add(204,1,"8-step LoRA" if variant=="base8" else "Flash · projections",635,120,425,90,variant)
        wire(model,204,"model")
        model = 204
    if variant.startswith("flash"):
        add(205,1,"Flash · token compression",1150,120,400,155,2,28,2)
        wire(model,205,"model")
        model = 205
    add(207,2,"H3 · video / audio shift",1650,120,330,120,12.,3.)
    wire(model,207,"model")
    add(137,1,"Picture 1 · 深海甲兽与平台",635,395,425,335,"deepsea_Picture1_platform_destroyed.png","image")
    add(139,1,"Picture 2 · 直升机",635,835,425,335,"deepsea_Picture2_aircraft.png","image")
    add(138,1,"Prompt · 深海甲兽",635,1260,915,210,(ROOT/"prompts/deepsea.txt").read_bytes().decode())
    add(136,1,"MiniMax H3 · Reference to Video",1150,520,400,435,"",1792,768,362,"max")
    for src, pin, slot in [(128,"clip",0),(video_vae,"vae",0),(120,"audio_vae",0),(137,"ref_images.ref_image_0",0),
                           (139,"ref_images.ref_image_1",0),(138,"prompt",0),(115,"width",0),(115,"height",1),(131,"length",1)]:
        wire(src,136,pin,slot)
    add(129,2,"Random Noise",1650,330,330,95,777,"fixed")
    add(126,2,"Basic Guider",1650,525,330,75)
    wire(207,126,"model")
    wire(136,126,"conditioning")
    add(123,2,"KSampler Select",1650,700,330,75,"euler")
    add(124,2,"Basic Scheduler · "+str(steps)+" steps",1650,865,330,150,"simple",steps,1.)
    wire(207,124,"model")
    add(125,2,"Sampler Custom Advanced",2080,470,330,175)
    for src,pin in [(129,"noise"),(126,"guider"),(123,"sampler"),(124,"sigmas"),(136,"latent_image")]:
        wire(src,125,pin,int(src==136))
    add(122,3,"VAE Decode · video",2510,375,310,75)
    add(121,3,"VAE Decode · audio",2510,620,310,75)
    for dst,vae in [(122,video_vae),(121,120)]:
        wire(125,dst,"samples")
        wire(vae,dst,"vae")
    add(208,3,"Trim video + audio · 24 fps",2510,875,310,100)
    wire(122,208,"images")
    wire(121,208,"audio")
    wire(132,208,"seconds")
    add(130,4,"Create Video",2930,375,470,180,24,8,"sRGB","none")
    wire(208,130,"images")
    wire(208,130,"audio",1)
    suffix = "_lite" if lite else ""
    add(92,4,"Save Video · "+label,2930,720,470,400,"video/Omni2/deepsea_"+variant+suffix,"auto","auto","auto")
    wire(130,92,"video")
    groups = [dict(id=j+1,title=title,bounding=box,color=colors[j],font_size=26,flags={})
              for j,(title,box) in enumerate([
                ("01   Models & format",[10,10,560,1490]),("02   "+label+"   /   References",[600,10,985,1490]),
                ("03   Sampling",[1620,10,825,1040]),("04   Decode",[2480,260,370,790]),
                ("05   Output",[2895,260,540,900])])]
    graph = dict(last_node_id=max(nodes),last_link_id=len(links),nodes=list(nodes.values()),links=links,groups=groups,
                 config={},extra={"ds":{"scale":.4,"offset":[50,55]}},version=.4)
    filename = "omni2_"+variant+suffix+"_reference.json"
    for folder, data in [("workflows",graph),("workflows/api",api)]:
        path = ROOT / folder / filename
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")


if __name__ == "__main__":
    for variant in ("flash3", "flash30"):
        build(variant, lite=True)

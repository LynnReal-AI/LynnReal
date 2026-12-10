"""Regenerate UI-format workflows and matching API prompts without model dependencies."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "workflows"
OUT.mkdir(exist_ok=True)


def node(id, type, x, y, widgets, inputs=(), outputs=(), title=None):
    return dict(id=id, type=type, pos=[x,y], size=[440,380], flags={}, order=id-1, mode=0,
                inputs=[dict(name=n,type=t,link=l) for n,t,l in inputs],
                outputs=[dict(name=n,type=t,links=l) for n,t,l in outputs],
                properties={"Node name for S&R":type}, widgets_values=widgets, title=title or type)


MODEL_DOWNLOADS = 'https://huggingface.co/stdstu123/LynnReal-Omni-2-base（HF ❤2、下载 73，最近更新 1 天前；2026-12-10 快照）\nhttps://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora（HF ❤1、下载 33，最近更新 1 天前；2026-12-10 快照）\nhttps://huggingface.co/stdstu123/Lynnreal-Omni-2-flash（HF ❤1、下载 56，最近更新 1 天前；2026-12-10 快照）\nhttps://huggingface.co/stdstu123/Lynnreal-Omni-2-flash-3-step-distil（HF ❤1、下载 62，最近更新 1 天前；2026-12-10 快照）'

def write(name, nodes, links, api):
    note = ("LynnReal Omni 2.0 — native runtime bridge; see VERIFICATION.md for tested configurations.\n"
            "Install the node pack and native runtime first. Set source_root, weights_root and python.\n"
            "Reference files are relative to ComfyUI/input or absolute server paths. Chain Add reference nodes in prompt order.\n"
            "Base supports 30 steps or the exact 8-step LoRA; Flash recipes are fixed at 30 / 3.\n"
            "Weights are NOT included. https://huggingface.co/collections/stdstu123/lynnreal-omni-20\n"
            "Code: https://github.com/LynnReal-AI/LynnReal（★312，最近更新不足 1 天；2026-12-10 快照）\n"
            "1080p second pass: use the separate restore workflow or connect video_path to the restore node.\n"
            "This bridge needs a configured native GPU runtime; importing JSON alone does not install it.")
    note += "\n\nModel downloads / 模型下载（按当前配方选用）：\n" + MODEL_DOWNLOADS
    nodes.append(node(99,"Note",20,1000,[note],title="Setup / 安装与权重"))
    nodes[-1]["size"]=[1100,460]
    data=dict(last_node_id=99,last_link_id=max([l[0] for l in links],default=0),nodes=nodes,
              links=links,groups=[],config={},extra={"ds":{"scale":.8,"offset":[20,20]}},version=.4)
    (OUT / f"{name}.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    (OUT / "api").mkdir(exist_ok=True)
    (OUT / "api" / f"{name}.json").write_text(json.dumps(api,ensure_ascii=False,indent=2)+"\n")


runtime = {"class_type":"LynnRealOmni2Runtime", "inputs":dict(source_root="",weights_root="",python="python",device="0",resident_blocks=-1)}
for name, variant in [("omni2_base_reference","Base 30"),("omni2_flash30_reference","Flash 30"),("omni2_flash3_reference","Flash 3")]:
    prompt = (OUT.parent / "prompts/dual_image_rooftop.txt").read_text()
    nodes=[node(1,"LynnRealOmni2Runtime",20,20,["","","python","0",-1],outputs=[("LYNNREAL_RUNTIME","LYNNREAL_RUNTIME",[1])]),
           node(2,"LynnRealOmni2Reference",490,20,["image","red_superboy_on_city_roof.png"],inputs=[("previous","LYNNREAL_REFERENCES",None)],outputs=[("LYNNREAL_REFERENCES","LYNNREAL_REFERENCES",[3])],title="Picture 1 / 红披风英雄"),
           node(4,"LynnRealOmni2Reference",490,430,["image","mecha_dragon_lightning.png"],inputs=[("previous","LYNNREAL_REFERENCES",3)],outputs=[("LYNNREAL_REFERENCES","LYNNREAL_REFERENCES",[2])],title="Picture 2 / 机械龙"),
           node(3,"LynnRealOmni2Generate",960,20,[variant,"ref2v",prompt,48,832,480,20261209,"fixed",False],
                inputs=[("runtime","LYNNREAL_RUNTIME",1),("references","LYNNREAL_REFERENCES",2)],outputs=[("video_path","STRING",[]),("sampling_receipt","STRING",[])])]
    links=[[1,1,0,3,0,"LYNNREAL_RUNTIME"],[2,4,0,3,1,"LYNNREAL_REFERENCES"],[3,2,0,4,0,"LYNNREAL_REFERENCES"]]
    api={"1":runtime,"2":{"class_type":"LynnRealOmni2Reference","inputs":dict(kind="image",file="red_superboy_on_city_roof.png")},
         "4":{"class_type":"LynnRealOmni2Reference","inputs":dict(kind="image",file="mecha_dragon_lightning.png",previous=["2",0])},
         "3":{"class_type":"LynnRealOmni2Generate","inputs":dict(runtime=["1",0],variant=variant,task="ref2v",prompt=prompt,frames=48,width=832,height=480,seed=20261209,rewrite_prompt=False,references=["4",0])}}
    write(name,nodes,links,api)

nodes=[node(1,"LynnRealOmni2Runtime",20,20,["","","python","0",-1],outputs=[("LYNNREAL_RUNTIME","LYNNREAL_RUNTIME",[1])]),
       node(2,"LynnRealOmni2Restore1080p",490,20,["first_pass.mp4","","",True,True,False,True,"",9182,"fixed",8,1.0],
            inputs=[("runtime","LYNNREAL_RUNTIME",1)],outputs=[("video_path","STRING",[]),("sampling_receipt","STRING",[])])]
api={"1":runtime,"2":{"class_type":"LynnRealOmni2Restore1080p","inputs":dict(runtime=["1",0],video_path="first_pass.mp4",detail_lora_dir="",scene="",deblur=True,deartifact=True,denoise=False,super_resolution=True,cuts="",seed=9182,reference_steps=8,detail_scale=1.0)}}
write("omni2_1080p_second_pass",nodes,[[1,1,0,2,0,"LYNNREAL_RUNTIME"]],api)

# A structure-conditioned whitebox render; no appearance image or audio input.
prompt = (OUT.parent / "prompts/robot_assembly_whitebox.txt").read_text()
nodes=[node(1,"LynnRealOmni2Runtime",20,20,["","","python","0",-1],
            outputs=[("LYNNREAL_RUNTIME","LYNNREAL_RUNTIME",[1])]),
       node(2,"LynnRealOmni2Reference",490,20,["structure","04-robot-assembly-whitebox.mp4"],
            inputs=[("previous","LYNNREAL_REFERENCES",None)],
            outputs=[("LYNNREAL_REFERENCES","LYNNREAL_REFERENCES",[2])],
            title="Whitebox geometry / 白模结构视频"),
       node(3,"LynnRealOmni2Generate",960,20,
            ["Base 30","white-without-image",prompt,144,1024,576,20261209,"fixed",False],
            inputs=[("runtime","LYNNREAL_RUNTIME",1),("references","LYNNREAL_REFERENCES",2)],
            outputs=[("video_path","STRING",[]),("sampling_receipt","STRING",[])],
            title="Whitebox render / 白模渲染（原生无音轨）")]
links=[[1,1,0,3,0,"LYNNREAL_RUNTIME"],[2,2,0,3,1,"LYNNREAL_REFERENCES"]]
api={"1":runtime,"2":{"class_type":"LynnRealOmni2Reference",
     "inputs":dict(kind="structure",file="04-robot-assembly-whitebox.mp4")},
     "3":{"class_type":"LynnRealOmni2Generate","inputs":dict(runtime=["1",0],
     variant="Base 30",task="white-without-image",prompt=prompt,frames=144,width=1024,
     height=576,seed=20261209,rewrite_prompt=False,references=["2",0])}}
write("omni2_whitebox_render",nodes,links,api)

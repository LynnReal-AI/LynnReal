# LynnReal-Omni 2 推理

任务启动脚本位于 `script/sample/standard/bf16/` 和 `script/sample/flash/int8/`。两组脚本使用同一个 Python 入口，分别默认选择 Base 和 Flash 3 步。可用 `--weights` 选择其他同级权重目录。

从 Omni 2 根目录运行命令。文生视频、首帧和混合参考使用仓库自带的 [快速开始素材](../examples/quickstart/README.md)。进阶示例里的 `inputs/` 和 `prompts/` 代表你自己准备的参考素材和提示词文件。

```bash
# 纯文本
bash script/sample/standard/bf16/t2v.sh --prompt-file examples/quickstart/prompt.txt --seed 0 --output output/t2v.mp4

# 首帧参考，可再指定 --last-image
bash script/sample/standard/bf16/ti2v.sh --first-image examples/quickstart/first.jpg --prompt-file examples/quickstart/prompt.txt --seed 0 --output output/ti2v.mp4

# 外观图片参考
bash script/sample/standard/bf16/ref_image.sh --ref image:inputs/subject.png --prompt-file prompts/ref_image.txt --seed 0 --output output/ref_image.mp4

# 白模
bash script/sample/standard/bf16/white.sh --ref structure:inputs/geometry.mp4 --prompt-file prompts/white.txt --seed 0 --output output/white.mp4
bash script/sample/standard/bf16/white_with_image.sh --ref image:inputs/appearance.png --ref structure:inputs/geometry.mp4 --prompt-file prompts/white_with_image.txt --seed 0 --output output/white_with_image.mp4

# 手部 Pose，人体参考使用 body_pose.sh
bash script/sample/standard/bf16/hand_pose.sh --ref image:inputs/appearance.png --ref aligned-video:inputs/pose.mp4 --prompt-file prompts/pose.txt --frames 240 --seed 7300 --output output/pose.mp4

# 音频与图片参考
bash script/sample/standard/bf16/audio_ref.sh --ref image:inputs/appearance.png --ref audio:inputs/voice.flac --prompt-file prompts/audio.txt --frames 120 --seed 0 --output output/audio.mp4

# 混合参考
bash script/sample/flash/int8/mixed.sh --ref image:examples/quickstart/first.jpg --ref aligned-video:examples/quickstart/motion.mp4 --prompt-file examples/quickstart/prompt.txt --seed 0 --output output/mixed.mp4
```

保持提示词、媒体、分辨率、帧数、seed 和 GPU 推理环境一致。可通过 `--prepared-input` 读取保存的条件。视频旁的采样记录保存输入摘要和音视频 latent 校验值。

使用 `--weights Lynnreal-Omni-2-8-step-distil-lora` 时，采样器默认读取适配器目录内的 BF16 投影状态，以复现原始 8 步轨迹。使用 `--no-exact-projections` 可走独立 LoRA 路径。复验已有视频时固定 seed、参考素材、帧数、画布和 GPU 型号，同时传入 `--no-prompt-rewrite`。无损画面对照可追加 `--lossless-rgb`。

Pose 参考用黑底人体骨架、手部骨架或结构模型视频。将人物、手部和场景外观放在单独的图片参考中。输入骨架按输出的帧率和画布生成，手腕左右标识在全段保持一致。

快速转身和肢体交叉可以用无纹理 3D 人体渲染作为参考。渲染时保留身体朝向与肢体的前后遮挡，画布与动作帧号沿用原参考。用白模带图片入口采样，图片提供人物与场景外观。

```bash
bash script/sample/standard/bf16/white_with_image.sh \
  --weights Lynnreal-Omni-2-8-step-distil-lora \
  --ref image:inputs/appearance.png --ref structure:inputs/pose_3d.mp4 \
  --prompt-file prompts/body_pose_3d.txt --frames 240 --width 1344 --height 768 \
  --seed 7300 --output output/body_pose_3d.mp4
```

时序标定得到的整数帧偏差可通过 `--pose-lead-frames` 传入。先用原分辨率采样 240 帧，检查指尖接触、手腕路径和重影，再用同一参考和种子采样长片。

### 连续生成

默认的 `auto` 模式会为 Base 八步的单提示词 T2V、单图 TI2V、单个图片或视频参考（`ref-image`、`ref-video`）和仅带一个 `aligned-video` 的 Pose 选择 `latent` 模式，要求帧数为 120 的整数倍。也可显式指定 `--stream-mode latent`。首窗预测 37 个视频 latent，常规续窗新增 35 个，末窗按编码器网格补齐后裁到目标长度。DiT 使用开头两个和最近两个（TI2V 为七个）原始生成 latent，不额外编码首尾图片，姿态参考不提前。每声道延续 65 个音频 latent。参见[一分钟示例](../examples/streaming/)。

单图或单视频只在首窗输入，`ti2v` 固定首帧，`ref-image` 不锁定首帧，`ref-video` 不会将原视频拼到开头。续窗用近期 latent 估计初始化，并在后四步限制纹理漂移。若动作细节偏软，可加 `--no-stream-texture` 关闭续窗纹理约束。运行 `bash examples/streaming/reference.sh cafe image` 或 `bash examples/streaming/reference.sh lantern video`，场景和参考类型可互换。

其他任务或自定义分窗可使用 `--stream-mode overlap`。该模式每个窗口运行一遍所选模型的去噪调度。下一窗在每一步沿用上一窗重叠区的 latent 状态，所有窗口共享同一条种子噪声时间轴。采样完成后，原生 VAE 对整条时间轴解码并写出 MP4。T2V、单图 TI2V 和 mixed 同时接续立体声音频，Pose 与白模连续入口输出静音视频。

```bash
bash script/sample/stream.sh --task t2v \
  --prompt-file examples/quickstart/prompt.txt --frames 240 --seed 7300 \
  --output output/stream_10s.mp4
```

单图 TI2V 选择 `--task ti2v` 并加 `--first-image examples/quickstart/first.jpg`。mixed 按提示词顺序传入图片和视频参考，可用一条 `aligned-video` 提供完整动作。将自己的 JSON 字幕文件传给 `--stream-prompts`，为每个窗口提供一个描述。JSON 为字符串数组，数量与 `--dry-run` 打印的窗口一致。按全片时间轴写各窗内的动作，让动作在重叠区接得上。带声轨的窗口起点须落在 24 fps 视频与 40 Hz 音频 latent 的公共网格上，默认 136 帧窗口、34 帧重叠满足该条件。

使用 `--stream-mode v2v` 可在 Base 八步模式下每次生成 5 秒，支持 T2V 和对齐的身体、手部姿态。帧数必须为 120 的整数倍，整条视频共用一个提示词。首段之后，每段使用首帧、中段和近期视频 latent 以及单独编码的干净尾帧作为条件。历史默认固定，可用 `--stream-history-noise 0.10` 让压缩历史参与同一轮去噪。每声道默认复用 20 个音频 latent（0.5 秒），传入 `--stream-audio-overlap 0` 可关闭。采样记录保存实际分段、历史 token 数和音频复用长度。可运行 [手部姿态示例](../examples/streaming/) 验证配置。

```bash
bash script/sample/standard/bf16/hand_pose.sh \
  --weights Lynnreal-Omni-2-8-step-distil-lora --prompt-file prompts/pose.txt \
  --ref image:inputs/appearance.png --ref aligned-video:inputs/pose.mp4 \
  --frames 240 --pose-window-frames 136 --pose-overlap-frames 34 \
  --seed 7300 --output output/pose_direct_10s.mp4
```

两分钟样片使用覆盖完整动作的 24 fps 参考，把 `--frames 240` 改为 `--frames 2880`。沿用短片检查通过的参考几何、提示词、seed 和去噪参数，入口直接保存原片及同名采样记录。

两分钟 Pose 可以直接用预设入口。它只加载同级的 Omni 2 Base、8 步适配器及模型自带的编码和解码组件，接收已经准备好的骨架或无纹理手模视频。准备好参考后，采样可以离线运行。

```bash
bash script/sample/pose_120s.sh --task hand-pose \
  --prompt-file prompts/pose.txt --ref image:inputs/appearance.png \
  --ref aligned-video:inputs/pose.mp4 --output output/pose_120s.mp4
```

折纸这类近景可试用 68 帧重叠。全身舞蹈把任务改为 `body-pose`，参考用单色骨架。若要做 10 秒预览，在命令末尾追加 `--frames 240`。

窗口和重叠长度按 17 帧为单位设置。连续 Pose 也支持 `body-pose` 和两种白模入口。白模的时序控制使用 `--ref structure:...`。`--pose-lead-frames` 在参考编码前调整输入帧时序，正值提前，负值延后。若验证表明首窗动作提前，可以用 `--pose-start-delay-frames` 设定起始延迟。延迟在首个重叠区逐步归零。用 `--dry-run` 核对计划。输出记录每个窗口的覆盖范围及承接的 latent 帧数。

采样记录为每个窗口写入 `sampling_passes: 1`，并记录接续的视频和音频 latent 数。窗口质量通过看片核对。此前的 120 秒 Pose 样片来自较早的推理设置，启用过接缝重采的样片仍按原采样记录追溯。

## 1080p 重建与再生成

在标准 Base 和 8 步蒸馏 LoRA 旁放置 `Lynnreal-Omni-2-upscale-Regenerate/`。在标准 BF16 采样命令上追加 `--upscale`。输出为 1920×1080、24 fps，以下示例生成 5 秒。

```bash
bash script/sample/standard/bf16/t2v.sh \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 \
  --upscale --upscale-comparison --output output/t2v_1080p.mp4

bash script/sample/standard/bf16/white.sh \
  --ref structure:inputs/geometry.mp4 --prompt-file prompts/white.txt --frames 120 --seed 0 \
  --upscale --output output/white_1080p.mp4

bash script/sample/standard/bf16/mixed.sh \
  --ref image:inputs/appearance.png --ref aligned-video:inputs/pose.mp4 \
  --prompt-file prompts/mixed.txt --frames 120 --seed 0 \
  --upscale --output output/mixed_1080p.mp4
```

有图白模使用 `white_with_image.sh`，按原顺序传入 `image` 和 `structure`。有图和无图白模的参考只用于生成 756p 草稿。流程用 LBH 将草稿潜变量升到 1920×1088 模型画布，再用一步重建 DiT 预测干净潜变量。随后混入高斯噪声，以标准 Base、8 步蒸馏 LoRA 和 1080p T2V LoRA 做 3 次去噪。有图和无图白模的三步再生成均只用 T2V 文本条件，构图与动作的初始信息来自加噪前的成片潜变量。mixed 的三步再生成继续使用原始参考。音频沿用草稿。

`--upscale-sigma` 直接设置 shift 后的 latent 噪声混合系数。若要按未 shift 的调度比例指定强度，改用 `--upscale-strength`。视频 shift 为 12，因此 strength 0.90 对应实际 sigma 0.990826。`--upscale-steps` 支持 3、4、6、8 次再生成前向。`--upscale-schedule native-tail` 使用 8 步网格末端的可用采样点。采样记录包含实际 sigma 序列、权重步骤、条件类型和参考行数，`--dry-run` 会打印计划时间点。

`--upscale-anchor 0` 取消从渲染草稿提取的低频约束。`--upscale-detail-scale 0` 跳过 1080p 细节 LoRA。该 LoRA 用干净端点的一步目标训练。诊断高噪声重绘时，可先把它关闭以隔离 8 步去噪器。白模的草稿参考清单记录在 `draft_references`。默认值在权重目录的 `upscale_config.json`。

已有 24 fps、1344×756 或 1344×768 的草稿时，可加入 `--upscale-draft output/draft.mp4` 直接进行二采，`--frames` 与草稿帧数一致。复用白模草稿时只需视频和提示词，mixed 仍需传入参考素材。

严重灰模残留的无图白模样片，可以复用已经生成的草稿，使用实测的强再生成参数。

```bash
bash script/sample/standard/bf16/white.sh --upscale \
  --upscale-draft draft_756p.mp4 --prompt-file prompt.txt --frames 120 \
  --upscale-sigma .98 --upscale-steps 4 --upscale-schedule respace \
  --upscale-anchor 0 --upscale-detail-scale 0 --output repaired_1080p.mp4
```

该设置在揉面样片上去除了两只手的灰色多面体，保留了俯拍构图，食材和手指动作存在重绘。构图或动作必须逐帧对齐时，按相同时间点核对。纯噪声诊断使用 sigma 1 和 anchor 0，其初始 latent 不含草稿成分。

## 视频编辑的参考方式

对原片做局部编辑时，用帧对齐方式传入源视频，并在提示词中同时写明修改范围、物体的起始出现时间以及要保留的内容。

```bash
bash script/sample/run.sh --task video-edit --ref aligned-video:source.mp4 \
  --prompt-file edit.txt --width 832 --height 480 --frames 125 --output edited.mp4
```

普通 `ref-video` 将整段当作语义参考。在保持场景构图和未编辑区域的任务上，复测发现普通参考可能重绘主体数量与照明。需要精确接触点或首帧已经出现的新增物体时，按首帧、运动过程和尾帧检查目标要求。

## 低层视频修复

```bash
CUDA_VISIBLE_DEVICES=0 bash script/sample/lowlevel/run.sh \
  --task super-resolution --input draft.mp4 --output restored.mp4 --scene-file scene.txt
```

使用 `denoise` 处理随机噪声，`deblur` 处理偶发模糊，`super-resolution` 补足低分辨率的边缘和纹理。可选的 scene.txt 只写输入可见的主体、位置和运镜。提示词由 [低层修复 Skill](../skills/h3-lowlevel-prompt/SKILL.md) 生成。

同一单卡任务可使用 `--batch` 读取由 `input`、`output`、`task`、可选 `description` 和 `frames` 组成的 JSON 列表，复用同一份模型。 输出按输入宽高比放入 1920×1080 或 1080×1920 画布的尺寸上限。每条输出附带原文提示词和采样记录，便于检查估测噪声与模糊尺度。


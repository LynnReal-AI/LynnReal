import {comfyCanvas, comfyReferences, comfyViewport, parseComfyWorkflow} from "./comfy-workflow.js";
import {createWorkbench, videoPair} from "./story-workbench.js";

const kindNames = {video: "视频模型", encoder: "文本编码器", llm: "语言模型"};

function element(tag, text = "", options = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  Object.assign(node, options);
  return node;
}

function button(label, action) {
  const control = element("button", label, {type: "button"});
  control.addEventListener("click", action);
  return control;
}

function field(label, control) {
  const wrapper = element("label", label);
  wrapper.append(control);
  return wrapper;
}

function select(items) {
  const control = element("select");
  for (const [value, label] of Object.entries(items)) control.add(new Option(label, value));
  return control;
}

function panel(title) {
  const dialog = element("dialog", "", {className: "drama-tool-dialog"});
  dialog.dataset.canvasShortcutsIgnore = "true";
  const header = element("header");
  const heading = element("h2", title, {id: `drama-title-${crypto.randomUUID()}`});
  dialog.setAttribute("aria-labelledby", heading.id);
  const close = button("关闭", () => dialog.close());
  header.append(heading, close);
  const body = element("section");
  const status = element("p", "", {className: "drama-tool-status", role: "status"});
  dialog.append(header, body, status);
  document.body.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), {once: true});
  dialog.showModal();
  return {dialog, body, status};
}

async function request(path, data, signal) {
  const options = {signal};
  if (data) Object.assign(options, {
    method: "POST", headers: {"content-type": "application/json", "x-drama-request": "1"},
    body: JSON.stringify(data),
  });
  const response = await fetch(path, options);
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    const error = new Error(result.detail || "请求未完成，请重试。");
    error.status = response.status;
    throw error;
  }
  const result = await response.json();
  return result;
}

let activeCreation;
const meshEndpoint = "/api/creation/code-to-video-dit-render";

export function mountMeshCreation(host, readPrompt, restorePrompt) {
  const controller = new AbortController();
  const {signal} = controller;
  const key = "drama.code-video.last-job";
  const body = element("section", "", {className: "drama-mesh-inline", ariaLabel: "3D 渲染"});
  const form = element("form", "", {className: "drama-mesh-form"});
  const duration = element("input", "", {type: "number", min: 4, max: 120, value: "30", required: true});
  const seed = element("input", "", {type: "number", min: 0, max: 2 ** 32 - 1, value: "42", required: true});
  const image = element("input", "", {type: "file", accept: "image/jpeg,image/png,image/webp"});
  const custom = element("input", "", {type: "text", maxLength: 240, placeholder: "例如水彩手绘、定格黏土、复古游戏 CG"});
  const ownStyle = field("自定义风格", custom);
  ownStyle.className = "drama-mesh-custom";
  const styles = { "3d": "3D", realistic: "写实", anime: "动漫", custom: "自定义" };
  let style = "3d";
  const chips = element("fieldset", "", {className: "drama-mesh-styles"});
  chips.append(element("legend", "风格"));
  const styleButtons = Object.entries(styles).map(([value, label]) => {
    const control = button(label, () => setStyle(value, true));
    control.dataset.style = value;
    chips.append(control);
    return control;
  });
  function setStyle(value, focus = false) {
    style = Object.hasOwn(styles, value) ? value : "3d";
    for (const control of styleButtons) control.setAttribute("aria-pressed", String(control.dataset.style === style));
    ownStyle.hidden = style !== "custom";
    custom.required = style === "custom";
    if (focus && custom.required) custom.focus();
  }
  setStyle(style);
  const options = element("details", "", {className: "drama-mesh-options"});
  options.append(element("summary", "参考与种子"), field("外观参考", image), field("种子", seed));
  const submit = element("button", "生成视频", {type: "submit", disabled: true});
  const controls = element("div", "", {className: "drama-mesh-controls"});
  controls.append(chips, field("时长（秒）", duration), submit);
  form.append(controls, ownStyle, options);

  const status = element("div", "", {className: "drama-mesh-status", role: "status", hidden: true});
  const result = element("section", "", {className: "drama-mesh-film"});
  const preview = element("section", "", {className: "drama-mesh-shot"});
  const materials = element("div", "", {className: "drama-mesh-materials"});
  const shots = element("div", "", {className: "drama-mesh-shots"});
  const workbench = element("aside", "", {className: "drama-mesh-media", hidden: true, ariaLabel: "网格与分镜"});
  workbench.append(element("h3", "网格与分镜"), materials, shots);
  const results = element("div", "", {className: "drama-mesh-results", hidden: true});
  const playback = element("div", "", {className: "drama-mesh-playback"});
  playback.append(result, preview);
  results.append(playback, workbench);
  body.append(form, status, results);
  host.append(body);

  let opened = false, ready = false, busy = false, selected = null, snapshot = null, manualDuration = false;
  let serviceMessage = "";
  const phaseLabels = {
    mesh_layout: "编写场景和机位", mesh_motion: "编排连续动作", mesh_direction: "编写画面与声音方向",
    mesh_reference: "识别外观参考", mesh_guides: "渲染 3D 引导", mesh_appearance: "生成外观参考",
    mesh_encode: "编码网格与外观", mesh_load: "载入 BF16 DiT", mesh_sample: "DiT 渲染",
    mesh_assembly: "剪辑与声音拼接", mesh_exposure: "校验镜尾曝光",
  };

  function show(value) {
    status.textContent = value;
    status.hidden = !value;
  }

  function syncPrompt() {
    if (!manualDuration && !busy) duration.value = String(Math.min(120, briefDuration(readPrompt())));
    submit.disabled = !ready || busy || !readPrompt().trim();
  }

  async function work(callback) {
    if (busy) return;
    busy = true;
    syncPrompt();
    try {
      await callback();
    } catch (error) {
      if (!signal.aborted) show(error.message);
    } finally {
      busy = false;
      syncPrompt();
    }
  }

  function shotPreview(shot) {
    selected = shot.number;
    for (const tile of shots.children) tile.setAttribute("aria-pressed", String(Number(tile.dataset.shot) === selected));
    preview.replaceChildren(element("h3", `镜头 ${shot.number}`), element("p", shot.action));
    if (shot.guide && shot.take) preview.append(videoPair(shot.guide, shot.take, ["3D 引导", "DiT 成片"]));
    else if (shot.guide) preview.append(element("video", "", {src: shot.guide, controls: true, preload: "metadata", playsInline: true}));
    if (shot.similar_view) preview.append(element("p", "成片与上一镜的开场构图接近。"));
  }

  function display(data) {
    if (JSON.stringify(data) === JSON.stringify(snapshot)) return;
    const active = data.shots.find(shot => shot.number === selected);
    if (active && JSON.stringify(active) !== JSON.stringify(snapshot?.shots.find(shot => shot.number === selected))) {
      shotPreview(active);
    }
    snapshot = data;
    materials.replaceChildren();
    if (data.appearance) materials.append(element("img", "", {src: data.appearance, alt: "全片外观参考", loading: "lazy"}));
    if (data.mesh) materials.append(element("a", "Blender 工程", {href: data.mesh, download: "world.blend"}));
    if (data.program) materials.append(element("a", "场景代码", {href: data.program, download: "scene.py"}));
    shots.replaceChildren(...data.shots.map(shot => {
      const tile = button("", () => shotPreview(shot));
      tile.className = "drama-mesh-tile";
      tile.dataset.shot = shot.number;
      tile.setAttribute("aria-pressed", String(shot.number === selected));
      if (shot.opening) tile.append(element("img", "", {src: shot.opening, alt: "", loading: "lazy"}));
      const detail = element("span");
      detail.append(element("strong", `镜头 ${shot.number} · ${shot.seconds} 秒`));
      if (shot.similar_view) detail.append(element("small", "机位待复核"));
      tile.append(detail);
      return tile;
    }));
    workbench.hidden = !(materials.childElementCount || shots.childElementCount);
    results.hidden = workbench.hidden && !result.childElementCount;
  }

  async function watch(id) {
    const path = encodeURIComponent(id);
    let previous = "";
    while (!signal.aborted) {
      try {
        const row = await request("/api/jobs/" + path, null, signal);
        const {phase, step, steps} = row.progress || {};
        const stage = row.status === "queued" && row.kind === "video" ? "等待渲染节点" : phaseLabels[phase] || "等待 Qwen 接单";
        const state = ({recovering: "自动恢复中", failed: "任务未完成", canceled: "已停止", done: "生成完成"})[row.status];
        show(state || [stage, steps ? `${step} / ${steps} 镜` : ""].filter(Boolean).join(" · "));
        const signature = JSON.stringify([row.status, phase, step]);
        if (signature !== previous) {
          display(await request(meshEndpoint + "/" + path, null, signal));
          previous = signature;
        }
        if (row.status === "done") {
          const video = "/api/jobs/" + path + "/video";
          const header = element("header");
          header.append(element("h3", row.plan?.title || "成片"),
            element("a", "下载视频", {href: video, download: "code-to-video.mp4"}));
          result.replaceChildren(header, element("video", "", {src: video, controls: true, playsInline: true, preload: "metadata"}));
          results.hidden = false;
          return;
        }
        if (row.status === "failed") {
          status.append(" ", button("继续任务", () => work(async () => {
            await request("/api/creation/resume/" + path, {}, signal);
            await watch(id);
          })));
          return;
        }
        if (row.status === "canceled") return;
      } catch (error) {
        if (error.status === 404) sessionStorage.removeItem(key);
        if (signal.aborted || !(error instanceof TypeError || [502, 503, 504].includes(error.status))) throw error;
        show("正在重新连接渲染服务…");
      }
      await new Promise(resolve => setTimeout(resolve, 2500));
    }
  }

  duration.addEventListener("input", () => { manualDuration = true; });
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!ready) return;
    work(async () => {
      const input = {brief: readPrompt().trim(), seconds: Number(duration.value), style, seed: Number(seed.value)};
      if (!input.brief) return show("请填写场景与动作。");
      if (style === "custom") {
        input.custom_style = custom.value.trim();
        if (!input.custom_style) { custom.focus(); return show("请填写自定义风格。"); }
      }
      show("正在提交…");
      if (image.files[0]) {
        const data = new FormData();
        data.append("file", image.files[0]);
        const response = await fetch("/gw/api/assets/upload", {method: "POST", body: data, signal,
                                                              headers: {"x-drama-request": "1"}});
        const asset = await response.json();
        if (!response.ok) throw new Error(asset.detail || "外观参考上传失败。");
        input.appearance = asset.path;
      }
      const job = await request(meshEndpoint, input, signal);
      sessionStorage.setItem(key, job.id);
      selected = snapshot = null;
      results.hidden = workbench.hidden = true;
      for (const node of [result, preview, materials, shots]) node.replaceChildren();
      await watch(job.id);
    });
  });

  async function open() {
    try {
      const info = (await request("/api/creation/status", null, signal)).code_video;
      ready = !!(info?.configured && info.llm);
      syncPrompt();
      serviceMessage = !info?.configured ? "等待配置 3D 渲染服务。"
        : !info.llm ? "生成节点暂未上线。" : !info.video ? "编排完成后将等待渲染节点。" : "";
      if (opened) {
        if (!busy && !snapshot) show(serviceMessage);
        return;
      }
      opened = true;
      const id = sessionStorage.getItem(key);
      if (!id) return show(serviceMessage);
      await work(async () => {
        try {
          const path = encodeURIComponent(id);
          const [row, data] = await Promise.all([request("/api/jobs/" + path, null, signal),
                                                request(meshEndpoint + "/" + path, null, signal)]);
          if (!readPrompt().trim()) restorePrompt(row.prompt);
          manualDuration = true;
          duration.value = row.seconds;
          seed.value = row.seed;
          setStyle(data.style);
          custom.value = data.custom_style || "";
          await watch(id);
        } catch (error) {
          if (error.status !== 404) throw error;
          sessionStorage.removeItem(key);
          show(serviceMessage);
        }
      });
    } catch (error) {
      if (!signal.aborted) show(error.message);
    }
  }

  return {open, syncPrompt, submit: () => { if (!submit.disabled) form.requestSubmit(); },
          dispose: () => { controller.abort(); body.remove(); }};
}

function briefDuration(brief) {
  const pattern = /(?:总时长|总片长|全片|片长)\s*[：:]?\s*(\d+(?:\.\d+)?)\s*(秒|分钟|s\b|min\b)|(?:^|[，,。\s])(?:约\s*)?(\d+(?:\.\d+)?)\s*(秒|分钟|s\b|min\b)/i;
  const match = brief.split("\n").slice(0, 5).join(" ").match(pattern);
  if (!match) return 30;
  const seconds = Math.round(Number(match[1] || match[3]) * (/^(分钟|min)$/i.test(match[2] || match[4]) ? 60 : 1));
  return seconds >= 4 && seconds <= 600 ? seconds : 30;
}

export function openCreationPanel(brief = "") {
  brief = brief.trim();
  if (activeCreation) {
    activeCreation.focus();
    return;
  }
  const page = element("main", "", {className: "drama-creation-page"});
  page.dataset.canvasShortcutsIgnore = "true";
  const bar = element("header", "", {className: "drama-creation-bar"});
  const back = button("返回画布", () => {
    controller.abort();
    document.documentElement.classList.remove("drama-creation-open");
    page.remove();
    activeCreation = null;
  });
  const title = element("h1", "创作 · Agent");
  const sidebar = element("aside", "", {className: "drama-creation-sidebar", id: "drama-creation-assets",
                                        ariaLabel: "制作素材"});
  const toggle = button("隐藏素材", () => setSidebar(sidebar.hidden));
  toggle.setAttribute("aria-controls", sidebar.id);
  const sidebarHead = element("header", "", {className: "drama-creation-sidebar-head"});
  sidebarHead.append(element("h2", "制作素材"), button("关闭", () => {
    setSidebar(false);
    toggle.focus();
  }));
  bar.append(back, title, toggle);

  function setSidebar(open) {
    sidebar.hidden = !open;
    page.classList.toggle("drama-creation-with-assets", open);
    toggle.textContent = open ? "隐藏素材" : "显示素材";
    toggle.setAttribute("aria-expanded", String(open));
  }

  const controller = new AbortController();
  const signal = controller.signal;
  const story = element("textarea", "", {value: brief, rows: 3, maxLength: 5000, required: true,
    placeholder: "写下故事梗概、画风和对白…", ariaLabel: "故事梗概"});
  const duration = element("input", "", {type: "number", min: 4, max: 600, value: String(briefDuration(brief)), required: true});
  const remember = element("input", "", {type: "checkbox"});
  const memoryKey = "drama.agent.last-plan";
  const completedKey = "drama.agent.last-completed-plan";
  const renderKey = "drama.agent.last-render";
  remember.disabled = !sessionStorage.getItem(completedKey);
  const form = element("form", "", {className: "drama-creation-composer"});
  const submit = element("button", "生成", {type: "submit", disabled: true});
  const settings = element("details", "", {className: "drama-creation-settings"});
  const settingFields = element("div");
  const height = select({540: "540p", 720: "720p", 1080: "1080p"});
  const reference = select({omni: "Omni 参考图", direct: "直接生成视频"});
  const model = select({"lynnreal-omni 2.0": "lynnreal-omni 2.0"});
  settingFields.append(field("分辨率", height), field("参考方式", reference), field("模型", model),
                       field("延续上一版角色与场景", remember));
  settings.append(element("summary", "生成设置"), settingFields);
  const composerActions = element("div", "", {className: "drama-creation-composer-actions"});
  composerActions.append(field("时长（秒）", duration), settings, submit);
  form.append(story, composerActions);

  const body = element("section", "", {className: "drama-creation-main", ariaLabel: "创作过程"});
  const transcript = element("div", "", {className: "drama-creation-transcript"});
  const intro = element("h2", "今天想拍什么？", {className: "drama-creation-intro"});
  const briefMessage = element("p", "", {className: "drama-creation-brief", hidden: true});
  const stage = element("p", "", {className: "drama-creation-step", role: "status", hidden: true});
  const reply = element("section", "", {className: "drama-creation-reply", hidden: true});
  const reasoning = element("details", "", {className: "drama-creation-reasoning", hidden: true, open: true});
  const thinkingText = element("p", "", {className: "drama-creation-thinking-text"});
  reasoning.append(element("summary", "Qwen 思考"), thinkingText);
  const replyText = element("p", "", {className: "drama-creation-reply-text"});
  reply.append(element("h2", "Qwen"), reasoning, replyText);
  const drafts = element("section", "", {className: "drama-creation-output", ariaLabel: "Qwen 分镜输出", hidden: true});
  const status = element("p", "", {className: "drama-tool-status", role: "status"});
  const result = element("section");
  const delivery = element("section");
  const board = createWorkbench();
  sidebar.append(sidebarHead, board.element);
  transcript.append(intro, briefMessage, reply, drafts, stage, status, result, delivery);
  body.append(transcript, form);
  page.append(bar, body, sidebar);
  document.querySelector("#root")?.after(page);
  if (!page.isConnected) document.body.append(page);
  document.documentElement.classList.add("drama-creation-open");
  setSidebar(true);
  activeCreation = story;
  if (!brief) story.focus();
  let plan, render, capabilities = {};
  let busy = false;
  let boardRevision = 0;
  let boardUpdatedAt = 0;
  let replyStream, lastDraft;
  const outputNodes = new Map();

  function closeReply() {
    replyStream?.close();
    replyStream = null;
  }

  signal.addEventListener("abort", closeReply, {once: true});

  function showBrief(value) {
    intro.hidden = true;
    briefMessage.hidden = false;
    briefMessage.textContent = value;
  }

  function outputTitle(name) {
    const titles = {film: "全片大纲", story: "故事大纲", "creative reply": "创作思路"};
    const scene = name.match(/^scene (\d+)(?: beat (\d+))?(?: (review|corrections|continuity repair))?$/);
    if (scene) {
      const [, number, beat, task] = scene;
      const work = beat ? `第 ${beat} 镜草稿`
        : {review: "复核", corrections: "修订", "continuity repair": "连续性修订"}[task] || "分镜草稿";
      return `第 ${number} 场 · ${work}`;
    }
    if (/^film .*review$/.test(name)) return "全片大纲复核";
    if (/^film corrections/.test(name)) return "全片大纲修订";
    const shot = name.match(/^shot (\d+)$/);
    return titles[name] || (shot ? `镜头 ${shot[1]} · 拍摄设计` : "Qwen · 制作输出");
  }

  function watchReply(id) {
    closeReply();
    const stream = new EventSource("/api/creation/reply/" + encodeURIComponent(id));
    replyStream = stream;
    stream.onmessage = event => {
      if (replyStream !== stream) return;
      const {id, stage: outputStage, text, reasoning: thought = "", finished, done} = JSON.parse(event.data);
      if (done) {
        reply.setAttribute("aria-busy", "false");
        closeReply();
        return;
      }
      const follow = transcript.scrollHeight - transcript.clientHeight - transcript.scrollTop < 64;
      if (!outputStage) {
        if (thought !== thinkingText.textContent) thinkingText.textContent = thought;
        reasoning.hidden = !thought;
        if (text !== replyText.textContent) replyText.textContent = text;
        reply.hidden = !text && !thought;
        reply.setAttribute("aria-busy", String(!finished));
      } else if (text) {
        if (!outputNodes.has(id)) {
          if (lastDraft) lastDraft.open = false;
          const output = element("details", "", {open: true});
          const content = element("pre", "", {className: "drama-creation-reply-text"});
          output.append(element("summary", outputTitle(outputStage)), content);
          drafts.append(output);
          drafts.hidden = false;
          lastDraft = output;
          outputNodes.set(id, content);
        }
        const content = outputNodes.get(id);
        if (content.textContent !== text) content.textContent = text;
        content.parentElement.setAttribute("aria-busy", String(!finished));
      }
      if (follow) transcript.scrollTop = transcript.scrollHeight;
    };
  }

  function recordProgress(row) {
    const progress = row.progress;
    const phases = {
      loading_model: ["Qwen 已接单，正在载入模型"],
      writing_reply: ["Qwen 正在撰写创作回复"],
      treatment: ["编排故事大纲"], storyboard: ["编排分镜", "镜"],
      assets: ["生成人物、场景和道具设定", "项"], asset_review: ["复核设定图", "项"],
      blocking: ["生成 3D 布局"], reference: ["生成分镜图片", "镜"],
      voices: ["生成角色参考音色", "人"],
      motion: ["生成视频镜头", "镜"], take_review: ["逐镜复核与补拍", "镜"],
      assembly: ["拼接成片", "镜"], cut_review: ["复核成片与剪辑", "镜"], review: ["逐场审看", "场"],
    };
    const kind = {harness_plan: "编排分镜", harness_render: "生成视频", harness_review: "逐场审看"};
    const phase = phases[progress?.phase];
    const label = phase?.[0] || kind[row.operation] || "处理任务";
    const recovering = row.status === "recovering" || row.status === "queued" && row.recoveries;
    const detail = recovering ? "自动修复并继续"
      : progress && !["failed", "canceled"].includes(row.status)
      ? [progress.scene && "第 " + progress.scene + " 场",
         progress.steps && `${progress.step} / ${progress.steps} ${phase?.[1] || "项"}`].filter(Boolean).join(" · ")
      : {queued: row.operation === "harness_plan" ? "等待 Qwen 接单" : "排队中", running: "进行中",
         done: "已完成", failed: "失败", canceled: "已停止"}[row.status];
    const message = [label, detail].filter(Boolean).join(" · ");
    if (stage.textContent !== message) stage.textContent = message;
    stage.hidden = false;
  }

  async function refreshBoard(row, profile) {
    const revision = ++boardRevision;
    try {
      const data = await request("/api/creation/workbench/" + encodeURIComponent(row.id), null, signal);
      if (revision === boardRevision) {
        if (profile?.retake_id) {
          for (const file of data.shots) {
            if (file.number === profile.retake_shot && file.video) {
              file.originalVideo = `/api/creation/shot/${profile.retake_id}/${file.number}/video`;
            }
          }
        }
        board.update(data, row.operation === "harness_plan" ? row.plan : plan?.plan);
      }
    } catch (error) {
      if (!signal.aborted && ![404, 502, 503, 504].includes(error.status)) console.warn(error);
    }
  }

  async function wait(jobId, profile) {
    let delay = 2500;
    while (!signal.aborted) {
      let row;
      try {
        row = await request("/api/jobs/" + encodeURIComponent(jobId), null, signal);
      } catch (error) {
        if (signal.aborted || !(error instanceof TypeError || [502, 503, 504].includes(error.status))) throw error;
        status.textContent = "正在重新连接并查询任务进度…";
        await new Promise(resolve => setTimeout(resolve, delay));
        delay = Math.min(delay * 2, 15000);
        continue;
      }
      delay = 2500;
      recordProgress(row);
      const planning = row.operation === "harness_plan";
      if ((planning || row.operation === "harness_render") &&
          (["done", "failed", "canceled"].includes(row.status) || Date.now() - boardUpdatedAt > (planning ? 2400 : 5000))) {
        boardUpdatedAt = Date.now();
        await refreshBoard(row, profile);
      }
      if (row.status === "done") return row;
      if (row.status === "canceled") {
        status.textContent = "任务已停止。";
        throw new Error(status.textContent, {cause: "resume"});
      }
      if (row.status === "failed") {
        const resume = button("继续任务", () => works(async () => {
          resume.disabled = true;
          try {
            await request("/api/creation/resume/" + encodeURIComponent(jobId), {}, signal);
            if (row.operation === "harness_plan") watchReply(jobId);
            const finished = await wait(jobId, profile);
            if (row.operation === "harness_review") displayFrameReview(finished.plan);
            else if (row.kind === "llm") await displayProduction(finished);
            else displayVideo(finished, profile);
          } finally {
            resume.remove();
          }
        }));
        status.replaceChildren(document.createTextNode((row.error || "任务未完成。") + " "), resume);
        throw new Error(row.error || "任务未完成。", {cause: "resume"});
      }
      status.textContent = row.status === "recovering" ? "已保存当前进度，正在恢复任务…" : "";
      await new Promise(resolve => setTimeout(resolve, delay));
    }
    throw new DOMException("Creation page closed", "AbortError");
  }

  function displayPlan(row) {
    plan = row;
    if (row.plan.case?.brief) showBrief(row.plan.case.brief);
    duration.value = String(row.plan.duration || duration.value);
    refreshBoard(row);
    sessionStorage.setItem(completedKey, row.id);
    remember.disabled = false;
    const shotList = shots => {
      const list = element("ol", "", {start: shots[0]?.number || 1});
      for (const shot of shots) {
        const entry = element("li", shot.seconds + " 秒 · " + shot.action);
        const direction = [shot.framing, shot.cut_reason, shot.sound].filter(Boolean);
        if (typeof shot.dialogue === "string") direction.push(shot.dialogue);
        if (direction.length) entry.append(element("small", " " + direction.join(" · ")));
        if (Array.isArray(shot.dialogue) && shot.dialogue.length) {
          const lines = element("ul");
          for (const line of shot.dialogue) {
            const name = plan.plan.story?.cast?.[line.speaker]?.name || line.speaker;
            lines.append(element("li", `${line.start}–${line.end} 秒 · ${name}${line.offscreen ? "（画外）" : ""}「${line.text}」`));
          }
          entry.append(lines);
        }
        list.append(entry);
      }
      return list;
    };
    const scenes = plan.plan.scenes;
    const outline = scenes ? element("div") : shotList(plan.plan.shots);
    if (scenes) {
      for (const scene of scenes) {
        const item = element("details", "", {open: scene.number === 1});
        item.append(element("summary", scene.title + " · " + scene.seconds + " 秒"),
                    element("p", [scene.bridge, scene.choice, scene.outcome].filter(Boolean).join(" ")),
                    shotList(plan.plan.shots.filter(shot => shot.scene === scene.number)));
        outline.append(item);
      }
    }
    const script = element("details", "", {open: true});
    script.append(element("summary", row.plan.title + " · 分镜"), outline);
    const start = button("生成这版分镜", () => produce(reference.value, Number(height.value), model.value));
    start.className = "drama-creation-continue";
    start.hidden = busy;
    result.replaceChildren(script, start);
  }

  const frameReview = element("section");
  function displayFrameReview(review) {
    frameReview.replaceChildren();
    if (review.story_review) {
      frameReview.append(element("p", review.story_review.summary));
      if (review.story_review.gaps.length) {
        const gaps = element("ul");
        for (const gap of review.story_review.gaps) gaps.append(element("li", gap));
        frameReview.append(gaps);
      }
    }
    for (const scene of review.scenes) {
      const pending = (scene.anchor_checks || []).filter(check => check.status !== "match");
      const actions = (scene.action_checks || []).filter(check => check.status !== "shown");
      const openings = scene.opening_checks || [];
      const section = element("details", "", {open: Boolean(scene.findings.length || pending.length || actions.length || openings.length)});
      section.append(element("summary", "第 " + scene.scene + " 场"),
                     element("p", scene.summary));
      if (pending.length) {
        const comparisons = element("ul");
        for (const check of pending) {
          const statusLabel = check.status === "drift" ? "有偏移" : "画面待核";
          comparisons.append(element("li", [check.name, statusLabel, check.evidence].filter(Boolean).join(" · ")));
        }
        section.append(comparisons);
      }
      if (actions.length) {
        const motion = element("ul");
        for (const check of actions) {
          const label = check.status === "missing" ? "动作缺失" : "动作待核";
          motion.append(element("li", ["镜头 " + check.shot, label, check.expected, check.evidence]
            .filter(Boolean).join(" · ")));
        }
        section.append(motion);
      }
      if (openings.length) {
        const storyboard = element("ul");
        for (const check of openings) storyboard.append(element("li", "镜头 " + check.shot + " · 首帧参考待核 · " + check.evidence));
        section.append(storyboard);
      }
      const findings = element("ul");
      for (const issue of scene.findings) {
        const item = element("li", "镜头 " + issue.shot + " · " + issue.evidence + " " + issue.change);
        if (render) {
          item.append(button("按建议补拍", () => produce(render.profile.reference_mode, render.profile.height,
                                                        render.profile.model, issue.shot, issue.change)));
        }
        findings.append(item);
      }
      if (scene.findings.length) section.append(findings);
      frameReview.append(section);
    }
    status.textContent = render?.row.review_status === "draft" ? "草剪已生成，审看仍有待修镜头" : "画面审看已完成";
  }

  function displayVideo(row, profile) {
    render = {row, profile};
    refreshBoard(row, profile);
    const edited = "/api/jobs/" + row.id + "/video";
    const player = profile.retake_id ? videoPair("/api/jobs/" + profile.retake_id + "/video", edited)
      : element("video", "", {controls: true, playsInline: true, preload: "metadata", src: edited});
    const shot = select(Object.fromEntries(plan.plan.shots.map(item => [item.index, "镜头 " + item.index])));
    const ending = element("input", "", {type: "file", accept: "image/*"});
    const retake = button("补拍所选镜头", () => produce(profile.reference_mode, profile.height, profile.model,
                                                       Number(shot.value), "", ending.files[0]));
    const continuity = element("ul");
    const review = button("连续性复核", async () => {
      try {
        const {cuts} = await request("/api/creation/review/" + row.id, null, signal);
        continuity.replaceChildren(...cuts.map(cut => {
          const transition = cut.transition === "time_jump" || cut.same_location === false
            ? "计划转场" : "分镜状态" + (cut.matched_planned_state ? "一致" : "有变化");
          const anchor = cut.shared_boundary_frame === undefined ? ""
            : cut.shared_boundary_frame ? " · 共用交接帧" : " · 交接帧有变化";
          return element("li", "镜头 " + cut.cut + " → " + (cut.cut + 1) +
            " · " + transition + anchor + " · 画面差值 " + cut.boundary_rgb_mae.toFixed(1));
        }));
        if (!cuts.length) continuity.replaceChildren(element("li", "单镜头，无切点。"));
      } catch (error) {
        if (!signal.aborted) status.textContent = error.message;
      }
    });
    delivery.replaceChildren(player, field("补拍镜头", shot));
    if (profile.reference_mode !== "direct" && profile.reference_mode !== "stage3d" && capabilities.retake_ending) delivery.append(field("补拍尾帧（可选）", ending));
    delivery.append(retake, review, continuity);
    frameReview.replaceChildren();
    if (row.review_job) {
      delivery.append(button("逐场画面审看", () => works(async () => {
        const reviewed = await wait(row.review_job);
        displayFrameReview(reviewed.plan);
      })), frameReview);
    }
    status.textContent = "成片已生成";
  }

  async function works(action) {
    if (busy) return;
    busy = submit.disabled = true;
    try {
      await action();
    } catch (error) {
      if (!signal.aborted && error.cause !== "resume") status.textContent = error.message;
    } finally {
      busy = false;
      submit.disabled = !capabilities.llm || !capabilities.harness;
      const start = result.querySelector(".drama-creation-continue");
      if (start) start.hidden = Boolean(render);
    }
  }

  function produce(...options) {
    return works(() => renderStory(...options));
  }

  async function renderStory(reference_mode, height, model, retake_shot, retake_direction = "", ending = null) {
    if (!capabilities.video) throw new Error("分镜已生成。视频节点尚未就绪。");
    const profile = {plan_id: plan.id, reference_mode, height, model};
    if (retake_shot) Object.assign(profile, {retake_shot, retake_direction, retake_id: render.row.id,
                                             seed: Math.floor(Math.random() * 2 ** 32)});
    if (ending) {
      const body = new FormData();
      body.append("file", ending);
      const response = await fetch("/gw/api/assets/upload", {method: "POST", body, signal,
                                                            headers: {"x-drama-request": "1"}});
      const asset = await response.json();
      if (!response.ok) throw new Error(asset.detail || "尾帧上传失败。");
      profile.retake_ending = asset.path;
    }
    const job = await request("/api/creation/render", profile, signal);
    sessionStorage.setItem(renderKey, JSON.stringify({id: job.id, profile}));
    displayVideo(await wait(job.id, profile), profile);
  }

  async function displayProduction(row) {
    displayPlan(row);
    if (!row.delivery) return;
    const profile = {...row.delivery.profile, plan_id: row.id};
    let delivery = row.delivery;
    while (!signal.aborted && !delivery.render_id) {
      status.textContent = delivery.status === "model_unavailable"
        ? "分镜已保存，正在等待所选视频模型恢复。"
        : "分镜已保存，正在等待视频节点自动开拍。";
      await new Promise(resolve => setTimeout(resolve, 3000));
      try {
        delivery = (await request("/api/jobs/" + encodeURIComponent(row.id), null, signal)).delivery;
      } catch (error) {
        if (!(error instanceof TypeError || [502, 503, 504].includes(error.status))) throw error;
      }
    }
    if (signal.aborted) return;
    sessionStorage.setItem(renderKey, JSON.stringify({id: delivery.render_id, profile}));
    displayVideo(await wait(delivery.render_id, profile), profile);
  }

  function generate() {
    return works(async () => {
      if (!capabilities.llm || !capabilities.harness) throw new Error("创作 Agent 尚未就绪。");
      const input = {brief: story.value.trim(), seconds: Number(duration.value)};
      if (!input.brief || !form.reportValidity()) return;
      if (remember.checked) input.previous_plan = sessionStorage.getItem(completedKey);
      input.delivery = {reference_mode: reference.value, height: Number(height.value), model: model.value};
      showBrief(input.brief);
      closeReply();
      stage.hidden = reply.hidden = drafts.hidden = true;
      replyText.textContent = thinkingText.textContent = "";
      reasoning.hidden = true;
      reasoning.open = true;
      drafts.replaceChildren();
      outputNodes.clear();
      lastDraft = null;
      status.textContent = "正在提交…";
      boardRevision++;
      boardUpdatedAt = 0;
      board.reset();
      plan = render = null;
      result.replaceChildren();
      delivery.replaceChildren();
      const job = await request("/api/creation/plan", input, signal);
      sessionStorage.setItem(memoryKey, job.id);
      sessionStorage.removeItem(renderKey);
      watchReply(job.id);
      await displayProduction(await wait(job.id));
    });
  }

  let enteredDuration = false;
  duration.addEventListener("input", () => { enteredDuration = true; });
  story.addEventListener("input", () => {
    if (!enteredDuration) duration.value = String(briefDuration(story.value));
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    generate();
  });
  if (brief) {
    showBrief(brief);
    status.textContent = "正在检查生成服务…";
  }
  request("/api/creation/status", null, signal).then(info => {
    capabilities = info;
    if (info.max_seconds) duration.max = info.max_seconds;
    if (info.image) reference.add(new Option("Qwen2.1 Image 生成参考图", "image"));
    else settingFields.append(element("small", "部署 Qwen2.1 Image 后可选用它生成分镜图。"));
    if (info.text_encoder?.low_memory) {
      settingFields.append(element("small", info.text_encoder.enabled
        ? "无参考图任务可使用已校准的共享编码器。"
        : "当前使用原文本编码器，完成编码后会自动卸载。"));
    }
    if (info.models?.length) {
      model.replaceChildren(...info.models.map(name => new Option(name, name)));
      const distill = "lynnreal-omni-2-distill-8-step-lora";
      if (info.models.includes(distill)) model.value = distill;
    }
    if (info.stage3d) {
      reference.add(new Option("3D 分镜与逐镜审片", "stage3d"));
    }
    submit.disabled = !info.llm || !info.harness;
    if (brief) {
      generate();
      return;
    }
    const id = sessionStorage.getItem(memoryKey);
    if (id) works(async () => {
      const saved = await request("/api/jobs/" + encodeURIComponent(id), null, signal);
      if (saved.prompt) {
        story.value = saved.prompt;
        showBrief(saved.prompt);
      }
      duration.value = String(saved.seconds || duration.value);
      if (saved.operation === "harness_plan") watchReply(id);
      const finished = await wait(id);
      await displayProduction(finished);
      if (finished.delivery) return;
      const pending = JSON.parse(sessionStorage.getItem(renderKey) || "null");
      if (pending?.profile.plan_id === id) displayVideo(await wait(pending.id, pending.profile), pending.profile);
      else status.textContent = "分镜已生成";
    });
  }).catch(error => {
    if (!signal.aborted) status.textContent = error.message;
  });
}

export function openDeploymentPanel() {
  const {dialog, body, status} = panel("部署");
  const controller = new AbortController();
  dialog.addEventListener("close", () => controller.abort(), {once: true});
  const target = select({linux: "Linux", windows: "Windows（WSL 2）"});
  const platformName = navigator.userAgentData?.platform || navigator.platform || "";
  target.value = /win/i.test(platformName) ? "windows" : "linux";
  const command = element("code");
  const install = element("p", "在运行模型的电脑上，打开项目目录并执行安装器。");
  const copy = button("复制命令", async () => {
    try {
      await navigator.clipboard.writeText(command.textContent);
      status.textContent = "已复制";
    } catch {
      status.textContent = "请选中并复制上方命令。";
    }
  });
  const actions = element("div", "", {className: "drama-tool-actions drama-deployment-command"});
  actions.append(command, copy);
  const services = element("p", "正在检查当前服务…", {role: "status"});
  body.append(field("部署系统", target), install, actions, services);
  function showCommand() {
    command.textContent = target.value === "windows" ? ".\\deploy.cmd" : "bash ./deploy.sh";
  }
  target.addEventListener("change", showCommand);
  showCommand();
  request("/api/status", null, controller.signal).then(result => {
    services.textContent = `当前服务  ·  视频 ${result.video ? "已就绪" : "未就绪"}  ·  语言模型 ${result.llm ? "已就绪" : "未就绪"}`;
    if (result.accelerator_fallback) {
      body.append(element("p", "部分加速算子不可用，可继续使用 PyTorch 兼容路径采样。", {role: "status"}));
    }
  }).catch(error => {
    if (!controller.signal.aborted) services.textContent = error.message;
  });
}

export function openModelLibrary(choose) {
  const {dialog, body, status} = panel("模型");
  const controller = new AbortController();
  const items = element("div", "", {className: "drama-models"});
  const downloads = element("div", "", {className: "drama-downloads"});
  const refresh = button("重新扫描", () => load(true));
  const search = element("input", "", {type: "search", placeholder: "搜索本地模型或精度"});
  search.setAttribute("aria-label", "搜索本地模型");
  const repo = element("input", "", {required: true, placeholder: "用户名/仓库名", maxLength: 200});
  const token = element("input", "", {type: "password", autoComplete: "off", placeholder: "私有或受限仓库", maxLength: 512});
  const revision = element("input", "", {required: true, value: "main", maxLength: 120});
  const source = select({huggingface: "Hugging Face", mirror: "Hugging Face 镜像"});
  const kind = select(kindNames);
  const form = element("form", "", {className: "drama-tool-form"});
  const submit = element("button", "开始下载", {type: "submit"});
  const actions = element("div", "", {className: "drama-tool-actions"});
  const recommended = select({custom: "其他 Hugging Face 仓库"});
  const favorites = new Map();
  recommended.addEventListener("change", () => {
    repo.value = recommended.value === "custom" ? "" : recommended.value;
    if (favorites.has(recommended.value)) kind.value = "video";
  });
  repo.addEventListener("input", () => {
    recommended.value = favorites.has(repo.value.trim()) ? repo.value.trim() : "custom";
  });
  actions.append(submit);
  form.append(field("推荐模型", recommended), field("来源", source), field("模型类型", kind), field("仓库", repo), field("版本", revision),
              field("Hugging Face Token（选填）", token), actions);
  const localPanel = element("div");
  const downloadPanel = element("div", "", {hidden: true});
  const localHead = element("div", "", {className: "drama-tool-actions drama-model-search"});
  const tabs = element("div", "", {className: "drama-model-tabs"});
  const localTab = button("本地模型", () => showSource(true));
  const downloadTab = button("下载模型", () => showSource(false));
  tabs.append(localTab, downloadTab);
  localHead.append(search, refresh);
  localPanel.append(localHead, items);
  downloadPanel.append(form, downloads);
  body.append(tabs, localPanel, downloadPanel);
  showSource(true);
  let timer, models, loading = false;
  let selected = choose();
  search.addEventListener("input", renderModels);
  dialog.addEventListener("close", () => {
    controller.abort();
    clearTimeout(timer);
    token.value = "";
  }, {once: true});

  function showSource(local) {
    localPanel.hidden = !local;
    downloadPanel.hidden = local;
    localTab.setAttribute("aria-pressed", String(local));
    downloadTab.setAttribute("aria-pressed", String(!local));
    status.textContent = "";
  }

  function renderModels() {
    items.replaceChildren();
    const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    for (const [type, label] of Object.entries(kindNames)) {
      const group = (models || []).filter(model => model.kind === type
        && terms.every(term => [model.name, model.precision, label].join(" ").toLowerCase().includes(term)));
      if (!group.length) continue;
      const section = element("section");
      section.append(element("h4", label));
      for (const model of group) {
        const row = element("div", "", {className: "drama-model-row"});
        const current = selected[type] === model.name || (type === "encoder" && selected[type] === model.precision);
        row.append(element("span", model.name), element("small", [
          model.precision?.toUpperCase(), model.on_disk ? "本地权重" : "推理时量化",
        ].filter(Boolean).join(" · ")));
        if (model.usable) {
          const activate = button(current ? "使用中" : "导入并使用", () => {
            selected = choose(model);
            renderModels();
            status.textContent = `已将 ${model.name} 设为画布默认`;
          });
          activate.disabled = current;
          row.append(activate);
        } else row.append(element("small", "待绑定推理"));
        section.append(row);
      }
      items.append(section);
    }
    if (!items.children.length) items.append(element("p", models ? "没有匹配的本地模型" : "正在扫描本地模型…"));
  }

  async function load(force = false) {
    if (loading || controller.signal.aborted) return;
    loading = true;
    refresh.disabled = true;
    clearTimeout(timer);
    try {
      const data = await request(`/gw/api/models${force ? "?refresh=1" : ""}`, null, controller.signal);
      models = data.models;
      if (!favorites.size && data.recommended?.length) {
        for (const model of data.recommended) {
          favorites.set(model.repo, model);
          recommended.add(element("option", `${model.name} · ${model.precision.toUpperCase()} · ${model.steps} 步`,
                                  {value: model.repo}), recommended.options[recommended.options.length - 1]);
        }
        if (!repo.value) {
          recommended.value = data.recommended[0].repo;
          recommended.dispatchEvent(new Event("change"));
        }
      }
      renderModels();
      downloads.replaceChildren(...data.downloads.map(item => {
        const row = element("div", "", {className: "drama-model-row"});
        const bound = favorites.has(item.repo) && (models || []).some(model => model.name === favorites.get(item.repo).name);
        const label = item.status === "done" ? ["已下载", item.precision?.toUpperCase(),
          bound ? "已加入本地模型" : favorites.has(item.repo) ? "等待所需底模" : "待绑定推理"].filter(Boolean).join(" · ")
          : item.status === "failed" ? item.message
          : item.total ? `${Math.floor(item.downloaded / item.total * 100)}%` : "检查仓库中";
        row.append(element("span", item.repo), element("small", label));
        return row;
      }));
      if (data.downloads.some(item => ["queued", "downloading"].includes(item.status))) {
        timer = setTimeout(load, 2500);
      }
    } catch (error) {
      if (!controller.signal.aborted) status.textContent = error.message;
    } finally {
      loading = false;
      refresh.disabled = false;
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      await request("/gw/api/models/downloads", {
        repo: repo.value.trim(), revision: revision.value.trim(), source: source.value,
        kind: favorites.has(repo.value.trim()) ? "video" : kind.value, token: token.value.trim() || null,
      }, controller.signal);
      token.value = "";
      status.textContent = "下载已开始";
      load(true);
    } catch (error) {
      if (!controller.signal.aborted) status.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
  renderModels();
  load();
}

export function openComfyImport({importGraph, upload, model}) {
  const {dialog, body, status} = panel("导入ComfyUI工作流");
  const file = element("input", "", {type: "file", accept: ".json,application/json"});
  const media = element("input", "", {type: "file", accept: "image/*,video/*,audio/*", multiple: true});
  const form = element("form", "", {className: "drama-tool-form"});
  const summary = element("p");
  const submit = element("button", "导入为新画布", {type: "submit", disabled: true});
  const controller = new AbortController();
  let board, title;
  dialog.addEventListener("close", () => controller.abort(), {once: true});
  form.append(field("ComfyUI 工作流 JSON", file), field("关联本地素材（选填，按文件名匹配）", media),
              summary, submit);
  body.append(form);
  file.addEventListener("change", async () => {
    const chosen = file.files[0];
    board = undefined;
    submit.disabled = true;
    status.textContent = "";
    try {
      if (!chosen) return;
      if (chosen.size > 8 * 1024 * 1024) throw new Error("工作流 JSON 不能超过 8 MB。");
      const parsed = parseComfyWorkflow(JSON.parse(await chosen.text()));
      if (file.files[0] !== chosen) return;
      board = parsed;
      title = chosen.name.replace(/\.json$/i, "").slice(0, 100) || "ComfyUI 工作流";
      const references = comfyReferences(parsed);
      summary.textContent = `${parsed.nodes.length} 个节点，${parsed.links.length} 条连线`
        + (references.length ? `；原始素材：${references.join("、")}` : "");
      submit.disabled = false;
    } catch (error) {
      status.textContent = error instanceof SyntaxError ? "工作流 JSON 无法读取。" : error.message;
    }
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!board || submit.disabled) return;
    submit.disabled = file.disabled = media.disabled = true;
    try {
      const references = new Set(comfyReferences(board));
      const matched = new Map();
      for (const asset of media.files) {
        if (!references.has(asset.name) || matched.has(asset.name)) continue;
        status.textContent = `正在上传 ${asset.name}`;
        matched.set(asset.name, await upload(asset, controller.signal));
      }
      controller.signal.throwIfAborted();
      const {graph, runnable} = comfyCanvas(board, title, matched, model());
      const surface = document.querySelector("main");
      const width = Math.max(300, (surface?.clientWidth || window.innerWidth) - 340);
      const height = Math.max(240, surface?.clientHeight || window.innerHeight);
      graph.viewport = comfyViewport(graph.nodes, width, height);
      const missing = Array.from(references).filter(name => !matched.has(name)).length;
      await importGraph(graph, runnable, missing);
      dialog.close();
    } catch (error) {
      if (!controller.signal.aborted) status.textContent = error.message;
      submit.disabled = file.disabled = media.disabled = false;
    }
  });
}

"use strict";

const get = (id) => document.getElementById(id);
const node = (tag, text, className) => {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
};

const modes = {
  t2v: ["文生视频", "", 0, 0],
  i2v: ["首帧", "上传一张首帧图片。", 1, 1],
  fl2v: ["首尾帧", "按首帧、尾帧顺序选择两张图片。", 2, 2],
  ref2v: ["多参考", "可以搭配图片、MP4 和音频。音频需与图片或视频一起使用。", 1, 9],
  white: ["白模渲染", "使用一个白模 MP4，可附一张外观参考图。", 1, 2],
  edit: ["视频编辑", "使用一个源视频，可附参考图。在提示词中描述要修改的内容。", 1, 4],
};
const statusLabels = {queued: "排队中", running: "生成中", done: "已完成", failed: "生成失败"};
const cards = new Map();
const selectedAssets = new Map();
let lastPlan;
let pendingChat = false;
let currentProject = new URLSearchParams(location.search).get("project") || "";
let services = {llm: false, video: false};
let messageTimer;
let pendingPlan = false;
let pendingVideo = false;
let currentStoryboard;

function notify(text) {
  clearTimeout(messageTimer);
  get("message").textContent = text;
  get("message").hidden = false;
  messageTimer = setTimeout(() => { get("message").hidden = true; }, 5500);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "请求未完成。");
  }
  return response.json();
}

function setMode(key) {
  const [, hint, , max] = modes[key];
  get("mode").value = key;
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.mode === key));
  });
  const input = get("references");
  input.value = "";
  input.disabled = max === 0;
  input.required = false;
  selectedAssets.clear();
  renderSelection();
  input.multiple = max > 1;
  input.accept = ["i2v", "fl2v"].includes(key)
    ? "image/jpeg,image/png,image/webp" : "image/jpeg,image/png,image/webp,video/mp4";
  if (key === "ref2v" || key === "edit") input.accept += ",audio/*,.m4a";
  get("reference-zone").hidden = !max;
  get("reference-hint").textContent = hint;
}

document.querySelectorAll("[data-mode]").forEach((button) => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});
setMode("t2v");

function renderStoryboard(row) {
  currentStoryboard = row.id;
  const plan = row.plan;
  const list = node("ol");
  plan.shots.forEach((shot) => {
    const item = node("li");
    const button = node("button", "用于镜头生成");
    button.type = "button";
    button.addEventListener("click", () => {
      get("prompt").value = shot.prompt;
      get("seconds").value = shot.seconds;
      get("prompt").focus();
    });
    item.append(node("strong", `镜头 ${shot.index} · ${shot.seconds} 秒`), node("p", shot.prompt), button);
    list.appendChild(item);
  });
  get("storyboard").replaceChildren(node("h3", plan.title), list);
}

function renderJob(row) {
  const signature = JSON.stringify([row.status, row.progress]);
  const existing = cards.get(row.id);
  if (existing?.dataset.signature === signature) return existing;
  const card = existing ?? node("article", undefined, "job");
  card.dataset.signature = signature;
  const label = row.kind === "video" ? `${modes[row.mode][0]} · ${row.height}p · ${row.seconds} 秒`
    : row.operation === "chat" ? "创作对话" : "故事分镜";
  card.replaceChildren(node("h3", label), node("p", row.prompt, "excerpt"),
    node("p", row.error || statusLabels[row.status]));
  if (row.kind === "video" && row.seed != null) {
    const precision = row.sampling ?? row.requested_precision;
    const fields = [`seed ${row.seed}`];
    if (precision?.dit) fields.push(`DiT ${precision.dit.toUpperCase()}`);
    if (precision?.encoder) fields.push(`文本 ${precision.encoder.toUpperCase()}`);
    card.append(node("p", fields.join(" · "), "hint"));
  }
  if (row.progress && row.status === "running") {
    const progress = node("progress");
    progress.value = row.progress.step;
    progress.max = row.progress.steps;
    progress.setAttribute("aria-label", "采样进度");
    card.append(progress);
  }
  if (row.status === "done" && row.kind === "video") {
    const player = node("video");
    player.controls = true;
    player.playsInline = true;
    player.preload = "none";
    player.src = `/api/jobs/${row.id}/video`;
    const download = node("a", "下载 MP4");
    download.href = player.src;
    download.download = "lynnreal-omni.mp4";
    card.append(player, download);
  }
  if (row.status === "done" && row.kind === "llm") {
    const button = node("button", row.operation === "chat" ? "查看回复" : "查看分镜");
    button.addEventListener("click", () => {
      if (row.operation === "chat") {
        get("chat-answer").textContent = row.plan.text;
        get("chat").parentElement.open = true;
      } else {
        renderStoryboard(row);
      }
    });
    card.append(button);
  }
  cards.set(row.id, card);
  return card;
}

function updateControls() {
  get("plan-submit").disabled = pendingPlan || !services.llm;
  get("video-submit").disabled = pendingVideo || !services.video;
  get("chat-submit").disabled = pendingChat || !services.llm;
}
updateControls();

async function refresh() {
  try {
    services = await api("/api/status");
    const status = get("service");
    status.textContent = services.llm && services.video ? "服务在线"
      : services.video ? "视频服务在线" : services.llm ? "分镜服务在线" : "推理节点未就绪";
    status.classList.toggle("ready", services.llm || services.video);
    const jobs = (await api("/api/jobs")).filter((row) => !currentProject || row.project === currentProject);
    const ids = new Set(jobs.map((row) => row.id));
    for (const [id, card] of cards) {
      if (!ids.has(id)) {
        card.remove();
        cards.delete(id);
      }
    }
    const container = get("jobs");
    jobs.forEach((row, index) => {
      const card = renderJob(row);
      if (container.children[index] !== card) container.insertBefore(card, container.children[index] || null);
    });
    const plan = jobs.find((row) => row.kind === "llm" && row.operation !== "chat" && row.status === "done");
    const chat = jobs.find((row) => row.kind === "llm" && row.operation === "chat" && row.status === "done");
    if (chat && get("chat-answer").dataset.job !== chat.id) {
      get("chat-answer").dataset.job = chat.id;
      get("chat-answer").textContent = chat.plan.text;
    }
    if (plan && plan.id !== currentStoryboard && (!currentStoryboard || plan.id === lastPlan)) renderStoryboard(plan);
    get("job-count").textContent = jobs.length ? `${jobs.length} 项` : "";
    get("empty").hidden = jobs.length > 0;
  } catch {
    get("service").textContent = "连接中断";
    get("service").classList.remove("ready");
    services = {llm: false, video: false};
  } finally {
    updateControls();
  }
}

get("plan").addEventListener("submit", async (event) => {
  event.preventDefault();
  pendingPlan = true;
  updateControls();
  try {
    const result = await api("/api/plans", {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-Drama-Request": "1"},
      body: JSON.stringify({brief: get("brief").value, seconds: Number(get("plan-time").value),
                            project: currentProject || null}),
    });
    lastPlan = result.id;
    await refresh();
  } catch (error) {
    notify(error.message);
  } finally {
    pendingPlan = false;
    updateControls();
  }
});

get("render").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(event.currentTarget);
  const [, , minimum, maximum] = modes[get("mode").value];
  const files = Array.from(get("references").files);
  if (!files.length) data.delete("references");
  if (files.length + selectedAssets.size < minimum || files.length + selectedAssets.size > maximum) {
    return notify("请检查参考素材数量。");
  }
  for (const path of selectedAssets.keys()) data.append("saved", path);
  if (currentProject) data.append("project", currentProject);
  if (files.reduce((total, file) => total + file.size, 0) > 64 * 1024 * 1024) return notify("素材总大小不能超过 64 MB。");
  if (!data.get("seed")) data.delete("seed");
  pendingVideo = true;
  updateControls();
  try {
    await api("/api/videos", {method: "POST", headers: {"X-Drama-Request": "1"}, body: data});
    await refresh();
  } catch (error) {
    notify(error.message);
  } finally {
    pendingVideo = false;
    updateControls();
  }
});

function renderSelection() {
  const chips = [];
  for (const [path, asset] of selectedAssets) {
    const chip = node("button", `${asset.name} ×`);
    chip.type = "button";
    chip.addEventListener("click", () => {
      selectedAssets.delete(path);
      renderSelection();
    });
    chips.push(chip);
  }
  get("selected-assets").replaceChildren(...chips);
}

async function assetLibrary() {
  const project = currentProject;
  const endpoint = project ? `/gw/api/assets?project=${encodeURIComponent(project)}` : "/gw/api/assets";
  const {items} = await api(endpoint);
  if (project !== currentProject) return;
  const records = items.map((asset) => {
    const item = node("article", undefined, "asset");
    const link = node("a", asset.name);
    link.href = `/gw/api/assets/file?download=1&path=${encodeURIComponent(asset.path)}`;
    const use = node("button", "用于参考");
    use.addEventListener("click", () => {
      if (get("mode").value === "t2v") setMode("ref2v");
      const currentMode = get("mode").value;
      if (["i2v","fl2v"].includes(currentMode) && asset.type !== "image") {
        return notify("当前模式需要图片。");
      }
      if (asset.type === "audio" && !["ref2v","edit"].includes(currentMode)) {
        return notify("音频参考可用于多参考或视频编辑。");
      }
      if (!selectedAssets.has(asset.path) && selectedAssets.size >= modes[currentMode][3]) {
        return notify("参考素材已满。");
      }
      selectedAssets.set(asset.path, asset);
      renderSelection();
      get("reference-zone").scrollIntoView({block: "nearest"});
    });
    item.append(link, node("span", asset.type === "image" ? "参考图" : "视频"), use);
    return item;
  });
  get("asset-list").replaceChildren(...(records.length ? records : [node("p", "本项目还没有素材。", "hint")]));
}

async function projects() {
  const rows = await api("/api/projects");
  const picker = get("project");
  picker.replaceChildren(new Option("全部项目", ""), ...rows.map((row) => new Option(row.title, row.id)));
  if (!rows.some((row) => row.id === currentProject)) currentProject = "";
  picker.value = currentProject;
}

async function loadEpisode() {
  const selected = currentProject;
  if (!selected) return;
  const {storyboard} = await api(`/api/projects/${encodeURIComponent(selected)}`);
  if (storyboard && selected === currentProject && !currentStoryboard) renderStoryboard(storyboard);
}

get("project").addEventListener("change", () => {
  currentProject = get("project").value;
  const url = new URL(location.href);
  if (currentProject) url.searchParams.set("project", currentProject);
  else url.searchParams.delete("project");
  history.replaceState(null, "", url);
  selectedAssets.clear();
  renderSelection();
  currentStoryboard = undefined;
  get("storyboard").replaceChildren();
  get("chat-answer").textContent = "";
  get("chat-answer").removeAttribute("data-job");
  Promise.all([refresh(), assetLibrary(), loadEpisode()]).catch((error) => notify(error.message));
});

get("project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const project = await api("/api/projects", {method: "POST",
      headers: {"Content-Type": "application/json", "X-Drama-Request": "1"},
      body: JSON.stringify({title: get("project-title").value})});
    currentProject = project.id;
    get("project-title").value = "";
    await projects();
    get("project").dispatchEvent(new Event("change"));
  } catch (error) {
    notify(error.message);
  }
});

get("asset-upload").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = get("asset-file").files[0];
  if (!file || file.size > 64 * 1024 * 1024) return notify("素材总大小不能超过 64 MB。");
  const data = new FormData();
  data.append("file", file);
  if (currentProject) data.append("project", currentProject);
  get("asset-submit").disabled = true;
  try {
    await api("/gw/api/assets/upload", {method: "POST", headers: {"X-Drama-Request": "1"}, body: data});
    get("asset-file").value = "";
    await assetLibrary();
  } catch (error) {
    notify(error.message);
  } finally {
    get("asset-submit").disabled = false;
  }
});

get("chat").addEventListener("submit", async (event) => {
  event.preventDefault();
  pendingChat = true;
  updateControls();
  try {
    await api("/api/chat", {method: "POST", headers: {"Content-Type": "application/json", "X-Drama-Request": "1"},
      body: JSON.stringify({messages: [{role: "user", content: get("chat-text").value}],
                            project: currentProject || null})});
    get("chat-answer").textContent = "回复生成中";
    await refresh();
  } catch (error) {
    notify(error.message);
  } finally {
    pendingChat = false;
    updateControls();
  }
});

api("/media/v1/presets").then(({video}) => {
  const model = get("render").elements.namedItem("model");
  const current = model.value;
  model.replaceChildren(...video.models.map((name) => new Option(name, name)));
  if (video.models.includes(current)) model.value = current;
}).catch((error) => notify(error.message));
projects().then(() => Promise.all([refresh(), assetLibrary(), loadEpisode()])).catch((error) => notify(error.message));
setInterval(() => { refresh(); assetLibrary().catch(() => {}); }, 6000);

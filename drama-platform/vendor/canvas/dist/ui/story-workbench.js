const labels = {character: "人物设定", location: "场景设定", prop: "关键道具"};

function node(tag, text = "", attributes = {}) {
  const result = document.createElement(tag);
  result.textContent = text;
  return Object.assign(result, attributes);
}

function media(url, label, video = false) {
  return video
    ? node("video", "", {src: url, controls: true, playsInline: true, preload: "metadata"})
    : node("img", "", {src: url, alt: label, loading: "lazy"});
}

export function videoPair(original, edited, labels = ["原视频", "编辑视频"]) {
  const pair = node("div", "", {className: "story-video-pair"});
  for (const [label, url] of [[labels[0], original], [labels[1], edited]]) {
    const figure = node("figure");
    const player = media(url, label, true);
    player.setAttribute("aria-label", label);
    figure.append(node("figcaption", label), player);
    pair.append(figure);
  }
  return pair;
}

export function createWorkbench() {
  const element = node("section", "", {className: "story-workbench"});
  const overview = node("p", "", {className: "story-board-overview", hidden: true});
  const assets = node("div", "", {className: "story-board-assets"});
  const timeline = node("div", "", {className: "story-board-timeline"});
  const inspector = node("section", "", {className: "story-board-inspector", hidden: true});
  element.append(overview, assets, inspector, timeline);
  let current, selected, signature, selectionSignature;

  function inspect(asset, id, data, focus) {
    const digest = JSON.stringify([asset, id, data]);
    if (digest === selectionSignature) return;
    selectionSignature = digest;
    inspector.replaceChildren();
    inspector.hidden = !data;
    if (!data) return;
    if (asset) {
      inspector.append(node("h4", data.name),
        node("p", [data.look, data.wardrobe, data.layout, data.light, data.voice].filter(Boolean).join(" · ")));
      if (data.image) inspector.append(media(data.image, data.name));
      if (data.voice_audio) inspector.append(node("audio", "", {src: data.voice_audio, controls: true,
                                                                  preload: "none", ariaLabel: "角色参考音色"}));
      if (data.mesh) inspector.append(node("a", "下载 3D 模型", {href: data.mesh, download: ""}));
      if (data.review) {
        inspector.append(node("p", (data.review.approved ? "已复核 · " : "待修订 · ") + data.review.evidence));
        if (!data.review.approved && data.review.correction) inspector.append(node("p", data.review.correction));
      }
      if (data.uses.length) {
        const used = node("details");
        used.append(node("summary", `关联 ${data.uses.length} 镜`));
        for (const number of data.uses) {
          const control = node("button", `镜头 ${number}`, {type: "button"});
          control.addEventListener("click", () => focus(number));
          used.append(control);
        }
        inspector.append(used);
      }
    } else {
      const {shot, file, names} = data;
      inspector.append(node("h4", `镜头 ${id} · ${shot.seconds} 秒`), node("p", shot.framing), node("p", shot.action));
      if (file.originalVideo && file.video) inspector.append(videoPair(file.originalVideo, file.video));
      else if (file.video || file.image) inspector.append(media(file.video || file.image, `镜头 ${id}`, Boolean(file.video)));
      if (file.layout) {
        const layout = node("details", "", {open: !file.image && !file.video});
        layout.append(node("summary", "低模构图"), media(file.layout, `镜头 ${id} 低模`));
        inspector.append(layout);
      }
      if (file.take_review?.evidence) inspector.append(node("p", "复核通过 · " + file.take_review.evidence));
      const details = node("ul");
      for (const part of shot.motion || []) {
        details.append(node("li", `${part.start}–${part.end} 秒 · ${part.description}`));
      }
      for (const [key, states] of Object.entries(shot.prop_states || {})) {
        const state = item => `${names.get(item.owner) || item.owner} · ${item.state}`;
        details.append(node("li", `${names.get(key) || key} · ${state(states.start)} → ${state(states.end)}`));
      }
      for (const line of Array.isArray(shot.dialogue) ? shot.dialogue : []) {
        details.append(node("li", `${line.start}–${line.end} 秒 · ${names.get(line.speaker) || line.speaker}「${line.text}」`));
      }
      inspector.append(details);
      if (shot.sound) inspector.append(node("p", shot.sound));
    }
  }

  function tile(label, desc, image, activate) {
    const item = node("button", "", {type: "button", className: "story-board-tile"});
    if (image) item.append(media(image, label));
    item.append(node("strong", label), node("span", desc));
    item.addEventListener("click", activate);
    return item;
  }

  function update(payload, plan) {
    current = payload.plan || plan || current;
    if (!current) return;
    const updated = JSON.stringify([current, payload.assets, payload.shots]);
    if (updated === signature) return;
    signature = updated;
    overview.hidden = false;
    const total = current.shots?.length || 0;
    const completed = payload.shots.filter(item => item.video).length;
    overview.textContent = [`${current.duration} 秒`, `${current.scenes?.length || 1} 场`, `${total} 镜`,
      completed ? `已生成 ${completed} 镜` : null].filter(Boolean).join(" · ");

    const named = new Map(payload.assets.map(item => [item.id, item.name]));
    const files = new Map(payload.shots.map(item => [item.number, item]));
    const selections = new Map();
    const focus = id => {
      selected = id;
      selections.get(id)?.();
    };
    assets.replaceChildren();
    for (const [kind, label] of Object.entries(labels)) {
      const items = payload.assets.filter(item => item.kind === kind);
      const group = node("section", "", {className: "story-board-group"});
      group.append(node("h3", label));
      const lane = node("div", "", {className: "story-board-lane"});
      for (const item of items) {
        const id = item.id;
        const uses = current.shots.filter(shot => shot.location === id || shot.cast?.includes(id) ||
          Object.hasOwn(shot.prop_states || {}, id)).map(shot => shot.number);
        selections.set(id, () => inspect(true, id, {...item, uses}, focus));
        lane.append(tile(item.name, item.look || item.layout || "", item.image, () => focus(id)));
      }
      group.append(items.length ? lane : node("p", "暂无", {className: "story-board-empty"}));
      assets.append(group);
    }
    timeline.replaceChildren(node("h3", "生成图片与视频"));
    const scenes = current.scenes || [{title: "分镜", seconds: current.duration}];
    let elapsed = 0;
    for (const scene of scenes) {
      const group = node("section", "", {className: "story-board-group"});
      const sceneTitle = scene.number ? `${scene.number} · ${scene.title}` : scene.title;
      group.append(node("h4", [sceneTitle, named.get(scene.location), `${scene.seconds} 秒`].filter(Boolean).join(" · ")));
      if (scene.choice) group.append(node("p", scene.choice));
      const lane = node("div", "", {className: "story-board-lane"});
      for (const shot of current.shots.filter(item => item.scene === scene.number || !current.scenes)) {
        const id = shot.number;
        const file = files.get(id) || {};
        const start = elapsed;
        elapsed += shot.seconds;
        if (!file.image && !file.video && !file.layout) continue;
        selections.set(id, () => inspect(false, id, {shot, file, names: named}));
        lane.append(tile(`镜头 ${id} · ${start}–${elapsed}s`, file.video ? "播放视频" : shot.action,
                         file.image || file.layout, () => focus(id)));
      }
      if (lane.children.length) {
        group.append(lane);
        timeline.append(group);
      }
    }
    if (timeline.children.length === 1) {
      timeline.append(node("p", "素材生成后会显示在这里。", {className: "story-board-empty"}));
    }
    if (selections.has(selected)) selections.get(selected)();
    else inspect(false, null, null);
  }

  function reset() {
    current = selected = signature = selectionSignature = undefined;
    overview.hidden = inspector.hidden = true;
    assets.replaceChildren(...Object.values(labels).map(label => {
      const group = node("section", "", {className: "story-board-group"});
      group.append(node("h3", label), node("p", "等待分镜", {className: "story-board-empty"}));
      return group;
    }));
    timeline.replaceChildren(node("h3", "生成图片与视频"),
      node("p", "素材生成后会显示在这里。", {className: "story-board-empty"}));
    inspector.replaceChildren();
  }

  reset();
  return {element, update, reset};
}

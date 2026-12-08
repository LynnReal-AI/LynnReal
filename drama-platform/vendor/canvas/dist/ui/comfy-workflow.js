const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
const positiveFields = ["positive", "positive_prompt", "prompt", "model.prompt", "text", "caption", "description"];
const promptType = /prompt|textencode|primitive.*string|^string|^text$/i;
const generationType = /(?:minimax|hailuo|lynnreal|h3).*(?:to.?video|first.?last.?frame|reference(?:node|to)|2va?|video.?edit|white.?render|camera.?control)|(?:to.?video|2va?).*(?:minimax|hailuo|h3)/i;
const samplerType = /^(?:ksampler(?:advanced)?|samplercustom(?:advanced)?|customsampler)$/i;
const mediaLoader = /(?:load|input|upload).*(?:image|video|audio)|(?:image|video|audio).*(?:load|input|upload)/i;
const ignoredFields = /(?:api[_ .-]?key|access[_ .-]?token|authorization|password|secret|endpoint|server[_ .-]?url|^token$)/i;
const privateValue = /^(?:https?:\/\/[^\s]+|hf_[a-z0-9]+|(?:Bearer|Basic) [^\s]+)$/i;
const aspectRatio = /^(\d+:\d+)(?=\s|$)/;
const inputNames = inputs => Array.isArray(inputs) ? inputs.filter(isObject) : [];

function clean(value) {
  if (Array.isArray(value)) return value.map(clean);
  if (isObject(value)) return Object.fromEntries(Object.entries(value)
    .filter(([key]) => !ignoredFields.test(key)).map(([key, item]) => [key, clean(item)]));
  if (typeof value !== "string") return value;
  return privateValue.test(value) ? "" : value.slice(0, 8000);
}

function positionalWidgets(raw) {
  const values = raw.widgets_values;
  if (isObject(values)) return clean(values);
  if (!Array.isArray(values)) return {};
  if (/^MinimaxHailuo03/i.test(raw.type)) {
    const seedIndex = values.findIndex(value => /^(?:fixed|randomize|increment|decrement)$/.test(value));
    return clean({model: values[0], prompt: values[1],
      resolution: values.find(value => /^(?:540|720|768|1080)p$/i.test(value)),
      ratio: values.find(value => /^\d+:\d+$/.test(value)),
      duration: values.slice(2, seedIndex < 0 ? undefined : seedIndex - 1)
        .find(value => Number.isInteger(value) && value >= 4 && value <= 15),
      seed: seedIndex > 0 && values[seedIndex] === "fixed" ? values[seedIndex - 1] : undefined});
  }
  if (/^MiniMaxH3(?:Image|Reference)ToVideo$/i.test(raw.type)) {
    const [prompt, width, height, length] = values;
    return clean({prompt, width, height, length, widgets: values});
  }
  if (/^RandomNoise$/i.test(raw.type)) return clean({seed: values[1] === "randomize" ? undefined : values[0]});
  if (/^Primitive(?:Float|Int|String(?:Multiline)?)$/i.test(raw.type)) return clean({value: values[0]});
  if (/^ResolutionSelector$/i.test(raw.type)) return clean({ratio: String(values[0]).match(/^\d+:\d+/)?.[0]});
  const named = inputNames(raw.inputs).filter(input => input.widget).map(input => input.name);
  if (named.length === values.length) return clean(Object.fromEntries(named.map((key, i) => [key, values[i]])));
  return clean({widgets: values});
}

function widgets(raw) {
  const values = {...positionalWidgets(raw), ...clean(isObject(raw.widgets_values_named) ? raw.widgets_values_named : {})};
  const seedControl = values.control_after_generate;
  if (seedControl && seedControl !== "fixed") {
    delete values.seed;
    delete values["model.seed"];
    delete values.noise_seed;
  }
  return values;
}

function uiGraph(raw) {
  const groups = Array.isArray(raw.definitions?.subgraphs) ? raw.definitions.subgraphs.filter(isObject) : [];
  const definitions = new Map(groups.map(group => [group.id, group]));
  const nodes = raw.nodes.map((item, i) => {
    const definition = definitions.get(item.type);
    const inner = Array.isArray(definition?.nodes) ? definition.nodes.filter(isObject) : [];
    const generator = inner.find(node => generationType.test(node.type));
    const type = String(generator?.type ?? definition?.name ?? item.type ?? "Unknown");
    let values = widgets(item);
    if (generator) {
      const mapping = (Array.isArray(item.widgets_values) ? item.widgets_values : []).slice();
      const exposed = Array.isArray(item.properties?.proxyWidgets) ? item.properties.proxyWidgets : [];
      const overrides = Object.fromEntries(exposed.flatMap((pair, index) =>
        Array.isArray(pair) && mapping[index] !== undefined ? [[pair[1], mapping[index]]] : []));
      values = {...widgets(generator), ...values, ...clean(overrides)};
    }
    return {id: String(item.id ?? i), type, title: item.title || definition?.name, position: item.pos, size: item.size, values};
  });
  const slots = new Map(raw.nodes.map(node => [String(node.id), inputNames(node.inputs)]));
  const rawLinks = Array.isArray(raw.links) ? raw.links : Object.values(raw.links || {});
  const links = rawLinks.filter(link => Array.isArray(link) || isObject(link)).map(link => {
    const [from, to, index] = Array.isArray(link)
      ? [link[1], link[3], link[4]] : [link.origin_id, link.target_id, link.target_slot];
    return {from: String(from), to: String(to), input: slots.get(String(to))?.[index]?.name ?? "", slot: index};
  });
  return {nodes, links};
}

function apiGraph(raw) {
  const links = [];
  const nodes = Object.entries(raw).filter(([, row]) => typeof row?.class_type === "string").map(([id, item]) => {
    const values = {};
    for (const [key, value] of Object.entries(item.inputs || {})) {
      if (Array.isArray(value) && value.length === 2 && raw[String(value[0])]?.class_type
          && Number.isInteger(value[1])) {
        links.push({from: String(value[0]), to: id, input: key});
      } else if (!ignoredFields.test(key)) values[key] = clean(value);
    }
    return {id, type: item.class_type, title: item._meta?.title, values};
  });
  return {nodes, links};
}

function directPrompt(node) {
  const value = positiveFields.map(key => node.values[key]).find(item => typeof item === "string" && item.trim());
  if (value) return value;
  if (promptType.test(node.type) && typeof node.values.value === "string") return node.values.value;
  if (!Object.hasOwn(node.values, "prompt") && (promptType.test(node.type) || generationType.test(node.type))) {
    return node.values.widgets?.find(value => typeof value === "string" && value.length > 12
      && !/^[^\s]+\.(?:mp4|jpg|png|safetensors|ckpt)$/i.test(value));
  }
}

function omniPrompt(prompt) {
  return prompt.replace(/^(\s*(?:#{1,6}\s*)?(?:\*\*)?)integrated_multimodal_description(?=(?:\*\*)?\s*[:：])/gim,
                        "$1detailed_description").trim();
}

function mediaName(node) {
  if (!mediaLoader.test(node.type)) return "";
  const values = [...Object.values(node.values), ...(node.values.widgets || [])];
  const name = values.find(item => typeof item === "string" && /\.(?:png|jpe?g|webp|avif|gif|mp4|mov|webm|wav|mp3|ogg)$/i.test(item));
  return name?.split(/[/\\]/).pop() ?? "";
}

function mediaType(name) {
  if (!name) return undefined;
  if (/\.(?:mp4|mov|webm)$/i.test(name)) return "video";
  if (/\.(?:wav|mp3|ogg)$/i.test(name)) return "audio";
  return "image";
}

function options(node, upstream, board) {
  const sources = [node, ...upstream];
  const find = (...keys) => sources.flatMap(source => keys.map(key => source.values[key]))
    .find(value => typeof value === "string" || typeof value === "number");
  const widgets = node.values.widgets ?? [];
  const resolution = String(find("resolution", "model.resolution", "size") ?? widgets.find(value => /^(540|720|768|1080)p$/i.test(value)) ?? "");
  const width = Number(find("width"));
  const height = Number(find("height"));
  const dimensions = resolution.match(/^(\d+)\s*[x×]\s*(\d+)$/i);
  const shortEdge = Number(resolution.replace(/p$/i, "")) || (dimensions
    ? Math.min(Number(dimensions[1]), Number(dimensions[2])) : Math.min(width, height));
  const durationSource = upstream.find(source => /^PrimitiveFloat$/i.test(source.type) &&
    (board.outgoing.get(source.id) || []).some(link => /^ComfyMathExpression$/i.test(board.byId.get(link.to).type)));
  const seconds = Number(find("duration_seconds", "model.duration", "video_length", "duration", "seconds") ?? durationSource?.values.value);
  const frames = Number(find("num_frames", "frames", "length"));
  const fps = Number(find("fps", "frame_rate") ?? 24);
  const duration = seconds || (frames > 0 && fps > 0 ? frames / fps : 0);
  const seed = Number(find("noise_seed", "model.seed", "seed"));
  const ratio = String(find("aspect_ratio", "model.aspect_ratio", "ratio")
    ?? widgets.find(value => aspectRatio.test(value)) ?? "").match(aspectRatio)?.[1];
  const size = ratio || (dimensions ? `${dimensions[1]}x${dimensions[2]}` : width > 0 && height > 0 ? `${width}x${height}` : "");
  return {
    size: size || "16:9",
    vquality: [540, 720, 768, 1080].includes(shortEdge) ? String(shortEdge) : "540",
    seconds: String(Math.min(15, Math.max(4, duration || 5))),
    videoSeed: Number.isSafeInteger(seed) && seed >= 0 ? String(seed) : "",
  };
}

function upstreamPaths(board, start, include = () => true) {
  const seen = new Set([start]), queue = [{id: start, role: undefined}];
  for (let i = 0; i < queue.length; i++) {
    for (const link of board.incoming.get(queue[i].id) || []) {
      if (seen.has(link.from) || !include(link)) continue;
      seen.add(link.from);
      queue.push({id: link.from, role: queue[i].role || frameRole(link.input)});
    }
  }
  return queue.slice(1).map(({id, role}) => ({node: board.byId.get(id), role}));
}

function referencePaths(board, start) {
  const seen = new Set([start]), ordered = [];
  function visit(id, role) {
    for (const link of board.incoming.get(id) || []) {
      if (seen.has(link.from) || /negative/i.test(link.input)) continue;
      seen.add(link.from);
      const node = board.byId.get(link.from);
      const inherited = role || frameRole(link.input);
      if (mediaName(node)) ordered.push({node, role: inherited});
      else visit(node.id, inherited);
    }
  }
  visit(start);
  return ordered;
}

function frameRole(input) {
  if (/(?:first|start).*(?:image|frame)/i.test(input)) return "first_frame";
  if (/(?:last|end).*(?:image|frame)/i.test(input)) return "last_frame";
}

function inputOrder(link) {
  if (Number.isInteger(link.slot)) return link.slot;
  return Number(link.input.match(/(?:_|\[)(\d+)\]?$/)?.[1] ?? 0);
}

export function parseComfyWorkflow(payload) {
  if (!isObject(payload)) throw new Error("请选择 ComfyUI 导出的 JSON 工作流。");
  const raw = Array.isArray(payload.nodes) ? payload : payload.workflow ?? payload.prompt ?? payload;
  if (!isObject(raw) || (Array.isArray(raw.nodes) && raw.nodes.some(node => !isObject(node)))) {
    throw new Error("工作流缺少有效的节点。");
  }
  const board = Array.isArray(raw?.nodes) ? uiGraph(raw) : apiGraph(raw);
  if (!board.nodes.length || board.nodes.length > 350 || board.links.length > 2000) {
    throw new Error("工作流应包含 1–350 个节点，连线不得超过 2000 条。");
  }
  board.byId = new Map(board.nodes.map(node => [node.id, node]));
  if (board.byId.size !== board.nodes.length) throw new Error("工作流包含重复节点编号。");
  board.links = board.links.filter(link => board.byId.has(link.from) && board.byId.has(link.to));
  board.incoming = new Map();
  board.outgoing = new Map();
  for (const link of board.links) {
    for (const [map, id] of [[board.incoming, link.to], [board.outgoing, link.from]]) {
      const bucket = map.get(id) || [];
      bucket.push(link);
      map.set(id, bucket);
    }
  }
  for (const links of board.incoming.values()) links.sort((left, right) => inputOrder(left) - inputOrder(right));
  return board;
}

export function comfyReferences(board) {
  return [...new Set(board.nodes.map(mediaName).filter(Boolean))];
}

function dimension(candidate, fallback, min, max) {
  candidate = Number(candidate);
  return Number.isFinite(candidate) ? Math.max(min, Math.min(max, candidate)) : fallback;
}

export function comfyViewport(nodes, width, height) {
  const left = Math.min(...nodes.map(node => node.position.x));
  const top = Math.min(...nodes.map(node => node.position.y));
  const right = Math.max(...nodes.map(node => node.position.x + node.width));
  const bottom = Math.max(...nodes.map(node => node.position.y + node.height));
  const scale = Math.min(0.9, (width - 72) / (right - left), (height - 100) / (bottom - top));
  const generator = nodes.find(node => node.metadata.comfyReferences);
  if (scale < 0.24 && generator) {
    const k = 0.64;
    return {x: width / 2 - (generator.position.x + generator.width / 2) * k,
            y: height / 2 - (generator.position.y + generator.height / 2) * k, k};
  }
  const k = Math.max(0.08, scale);
  return {x: (width - (right + left) * k) / 2, y: (height - (bottom + top) * k) / 2, k};
}

export function comfyCanvas(board, title, media, model = "studio-video::lynnreal-omni 2.0") {
  const ids = new Map(board.nodes.map(node => [node.id, crypto.randomUUID()]));
  const positive = link => !/negative/i.test(link.input);
  const paths = new Map(board.nodes.map(node => [node.id, upstreamPaths(board, node.id, positive)]));
  const sampling = new Map();
  const consumed = new Set();
  for (const node of board.nodes.filter(node => samplerType.test(node.type))) {
    const conditioning = paths.get(node.id).find(item => generationType.test(item.node.type));
    if (!conditioning) continue;
    sampling.set(node.id, conditioning.node);
    consumed.add(conditioning.node.id);
  }
  for (const node of board.nodes) {
    if (generationType.test(node.type) && !consumed.has(node.id)) sampling.set(node.id, node);
  }
  const inputs = new Map();
  let runnable = 0;
  const nodes = board.nodes.map((node, index) => {
    const conditioning = sampling.get(node.id);
    const relevant = paths.get(node.id);
    const prompt = conditioning && (directPrompt(conditioning)
      || paths.get(conditioning.id).map(item => directPrompt(item.node)).find(Boolean));
    const sources = conditioning ? [...new Map([
      ...referencePaths(board, conditioning.id), ...referencePaths(board, node.id),
    ].map(item => [item.node.id, item])).values()] : [];
    const acceptsVideo = prompt && !sources.some(item => mediaType(mediaName(item.node)) === "audio");
    const name = mediaName(node);
    const asset = media.get(name);
    const type = asset?.type ?? mediaType(name) ?? (acceptsVideo ? "video" : "text");
    const title = String(node.title || name || node.type).slice(0, 150);
    const metadata = {comfyNode: {type: node.type, id: node.id, values: node.values}};
    if (asset) Object.assign(metadata, asset.metadata);
    else if (name) Object.assign(metadata, {status: "idle"});
    else if (type === "video") {
      runnable++;
      const operation = [conditioning.type, conditioning.title, node.title].filter(Boolean).join(" ");
      const roles = {first_frame: 0, last_frame: 1};
      if (sources.length === 1 && !sources[0].role && mediaType(mediaName(sources[0].node)) === "image"
          && /(?:i2v|image.*to.*video|first.?last.?frame|camera.?control)/i.test(operation)) {
        sources[0] = {...sources[0], role: "first_frame"};
      }
      sources.sort((left, right) => (roles[left.role] ?? 2) - (roles[right.role] ?? 2));
      inputs.set(node.id, sources);
      const mode = /(?:white|low.?poly|depth.?render)/i.test(operation) ? "white"
        : /(?:video.?edit|video.?to.?video)/i.test(operation) ? "edit"
        : sources.some(item => item.role === "first_frame") && sources.every(item => item.role)
          ? "comfy-frames" : "reference";
      const caption = omniPrompt(prompt).slice(0, 5000);
      Object.assign(metadata, options(conditioning, relevant.map(item => item.node), board), {
        prompt: caption, composerContent: caption, model, videoMode: mode, generateAudio: "true", status: "idle",
        comfyReferences: sources.map(item => ids.get(item.node.id)),
      });
    } else {
      metadata.content = [node.type, directPrompt(node), JSON.stringify(node.values, null, 2)]
        .filter(Boolean).join("\n\n").slice(0, 4500);
      metadata.status = "success";
    }
    return {
      id: ids.get(node.id), title, type, metadata,
      position: {
        x: dimension(node.position?.[0], index % 4 * 360 + 70, -50000, 50000),
        y: dimension(node.position?.[1], Math.floor(index / 4) * 265 + 95, -50000, 50000),
      },
      width: dimension(node.size?.[0], type === "video" ? 400 : 290, 160, 800),
      height: dimension(node.size?.[1], type === "video" ? 250 : 175, 90, 600),
    };
  });
  const connected = new Map();
  const connections = [];
  function connect(from, to, role) {
    if (from === to) return;
    const key = JSON.stringify([from, to]);
    const previous = connected.get(key);
    if (previous) {
      if (role) previous.role = role;
      return;
    }
    const edge = {id: crypto.randomUUID(), fromNodeId: ids.get(from), toNodeId: ids.get(to), role};
    connected.set(key, edge);
    connections.push(edge);
  }
  for (const [to, sources] of inputs) {
    for (const {node, role} of sources) connect(node.id, to, role);
  }
  for (const {from, to, input} of board.links) connect(from, to, frameRole(input));
  return {graph: {title, nodes, connections}, runnable};
}

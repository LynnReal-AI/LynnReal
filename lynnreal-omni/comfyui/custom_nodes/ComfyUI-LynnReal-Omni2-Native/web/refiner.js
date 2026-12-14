import { app } from "../../scripts/app.js";

const first = "LynnRealOmni2Refiner";
const second = "LynnRealOmni2SecondPass";

function source(node, name) {
    const index = node?.inputs?.findIndex(pin => pin.name === name);
    return index >= 0 ? node.getInputNode(index) : null;
}

function toggle(stage) {
    return source(stage, "enabled")?.widgets?.find(w =>
        w.name === (stage.type === first ? "enable_1080p" : "enable_second_pass"));
}

function refresh(graph, changed) {
    if (!graph) return;
    for (const node of graph._nodes.filter(n => n.type === second)) {
        const refiner = source(node, "samples");
        if (refiner?.type !== first) continue;
        const a = toggle(refiner), b = toggle(node);
        if (a && b && b.value && !a.value) {
            if (changed === b) a.value = true;
            if (changed === a) b.value = false;
        }
    }
    for (const stage of graph._nodes.filter(n => n.type === first || n.type === second)) {
        const widget = toggle(stage);
        if (!widget) continue;
        const [label, bright, dim] = stage.type === first
            ? ["1080p Refiner", "#c48a2e", "#785a2e"]
            : ["Second pass", "#9766d2", "#594371"];
        stage.color = widget.value ? bright : "#414854";
        stage.bgcolor = widget.value ? dim : "#222933";
        const group = graph._groups.find(g => g.title.includes(label)
            && g.pos && g.size && stage.pos.every((v, i) => v >= g.pos[i] && v < g.pos[i] + g.size[i]));
        if (group) group.color = widget.value ? bright : dim;
    }
    graph.setDirtyCanvas(true, true);
}

const bound = new WeakSet();

function bind(node) {
    if (!["LynnRealOmni2Toggle", "LynnRealOmni2SecondToggle"].includes(node.type)) return;
    const w = node.widgets?.[0];
    if (!w || bound.has(w)) return;
    const previous = w.callback;
    w.callback = function (...args) {
        previous?.apply(this, args);
        refresh(node.graph, w);
    };
    bound.add(w);
}

app.registerExtension({
    name: "LynnReal.Omni2.OutputQuality",
    afterConfigureGraph() {
        for (const n of app.graph._nodes) bind(n);
        refresh(app.graph);
    },
    nodeCreated(node) { queueMicrotask(() => bind(node)); },
});

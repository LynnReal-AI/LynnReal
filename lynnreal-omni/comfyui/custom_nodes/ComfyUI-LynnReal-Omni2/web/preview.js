import { app } from "/scripts/app.js";
import { api } from "/scripts/api.js";

app.registerExtension({
    name: "LynnReal.Omni2.Preview",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (!["LynnRealOmni2Generate", "LynnRealOmni2Restore1080p"].includes(nodeData.name)) return;
        const original = nodeType.prototype.onExecuted;
        nodeType.prototype.onExecuted = function (message) {
            original?.apply(this, arguments);
            const item = message.videos?.[0];
            if (!item) return;
            if (!this.omniPreview) {
                const video = document.createElement("video");
                video.controls = true;
                video.style.width = "100%";
                video.style.height = "100%";
                video.style.objectFit = "contain";
                this.addDOMWidget("preview", "video", video, { serialize: false });
                this.omniPreview = video;
            }
            this.omniPreview.src = api.apiURL(`/view?${new URLSearchParams(item)}`);
        };
    },
});

"""Attribute one warmed DiT step to GPU work without changing its outputs."""
import torch


class KernelAudit:
    def __init__(self, core, tdm, cursor, step):
        from solarwm.backends.minimax_h3 import model as solar_model

        self.cursor = cursor
        self.step = step
        self.events = {name: [] for name in ("block", "attention", "attention_dot", "feed_forward")}
        self.inside_attention = False

        for block in core.transformer_blocks:
            self.watch(block, "block")
            self.watch(block.attn, "attention")
            self.watch(block.ff, "feed_forward")
        # Only count packed attention calls made within a transformer block.
        original = tdm.h3.dispatch_attention_fn

        def dispatch(*args, **kwargs):
            if not self.inside_attention:
                return original(*args, **kwargs)
            start, end = (torch.cuda.Event(enable_timing=True) for _ in range(2))
            start.record()
            try:
                return original(*args, **kwargs)
            finally:
                end.record()
                self.events["attention_dot"].append((start, end))

        tdm.h3.dispatch_attention_fn = solar_model.dispatch_attention_fn = dispatch

    def watch(self, module, label):
        active = []

        def begin(_, args):
            if self.cursor.step == self.step:
                start, end = (torch.cuda.Event(enable_timing=True) for _ in range(2))
                active.append((start, end, self.inside_attention))
                if label == "attention":
                    self.inside_attention = True
                start.record()

        def finish(_, args, output):
            if active:
                start, end, before = active.pop()
                self.inside_attention = before
                end.record()
                self.events[label].append((start, end))

        module.register_forward_pre_hook(begin)
        module.register_forward_hook(finish, always_call=True)

    def report(self, step_ms):
        rows = {name: {"calls": len(events), "milliseconds": sum(a.elapsed_time(b) for a, b in events)}
                for name, events in self.events.items()}
        elapsed = {name: row["milliseconds"] for name, row in rows.items()}
        return {"step": self.step, "step_ms": step_ms, "groups": rows,
                "attention_projections_and_rotary_ms": elapsed["attention"] - elapsed["attention_dot"],
                "block_other_ms": elapsed["block"] - elapsed["attention"] - elapsed["feed_forward"],
                "outside_blocks_ms": step_ms - elapsed["block"]}

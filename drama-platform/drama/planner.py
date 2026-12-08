import argparse
import base64
import hashlib
import json
import re
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path
from time import monotonic


from .state import Store, config, read, write


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def storyboard(raw, duration):
    raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip())
    model = json.loads(raw)
    shots = model["shots"]
    title = model["title"].strip()
    if not title or len(title) > 200 or not 1 <= len(shots) <= 30:
        raise ValueError("Invalid storyboard")
    result = []
    for position, shot in enumerate(shots, 1):
        seconds, caption = shot["seconds"], shot["prompt"].strip()
        if type(seconds) is not int or not 4 <= seconds <= 15 or not caption or len(caption) > 5000:
            raise ValueError("Invalid shot")
        result.append({"index": position, "seconds": seconds, "prompt": caption})
    if sum(shot["seconds"] for shot in result) != duration:
        raise ValueError("Shot durations differ from request")
    return {"title": title, "shots": result}


def adapter_binding(settings):
    filename = Path(settings["adapter"]) / "adapter_model.safetensors"
    digest = fingerprint(filename)
    if digest != settings["adapter_sha256"]:
        raise ValueError("LLM adapter fingerprint differs")
    model_config = read(Path(settings["model"]) / "config.json")
    if model_config.get("quantization_config", {}).get("quant_algo") != "MIXED_PRECISION":
        raise ValueError("Expected the mixed-precision base")
    return filename, digest


@contextmanager
def packed_engine(settings, filename, digest):
    if settings.get("custom_all_reduce"):
        import os

        # CUDA IPC graph registration needs buffers from the ordinary allocator.
        for name in ("PYTORCH_ALLOC_CONF", "PYTORCH_CUDA_ALLOC_CONF"):
            if name in os.environ:
                os.environ[name] = re.sub(r"expandable_segments\s*:\s*True", "expandable_segments:False", os.environ[name])
    from evaluate_autonomous_diffusion_v269 import lora_only_reduction
    from run_diffusion_focus_sample_v191 import PackedBackend

    shards = settings.get("tensor_parallel_size", 1)
    if shards > 1 or settings.get("decode_graph"):
        from .qwen_parallel import ParallelPackedBackend

        backend = ParallelPackedBackend
    else:
        lora_only_reduction()
        backend = PackedBackend
    engine = backend(dict(
        tensor_parallel_size=shards, decode_graph=settings.get("decode_graph", False),
        custom_all_reduce=settings.get("custom_all_reduce", False),
        fuse_allreduce_rms=settings.get("fuse_allreduce_rms", False),
        speculative_tokens=settings.get("speculative_tokens", 0),
        speculative_model=settings.get("speculative_model"),
        speculative_method=settings.get("speculative_method", "mtp"),
        speculative_batch_graphs=settings.get("speculative_batch_graphs", False),
        draft_local_argmax=settings.get("draft_local_argmax", False),
        original_NVFP4_target=settings["model"], max_length=8192, seed=42,
        gpu_memory_utilization=settings.get("gpu_memory_utilization", .88),
    ), {"v609": digest})
    try:
        engine.select("v609", filename)
        yield engine
    finally:
        engine.close()


def qwen_tool_result(text, tools):
    definitions = {tool["function"]["name"]: tool["function"] for tool in tools}
    calls = []
    for block in re.findall(r"<tool_call>\s*(.*?)\s*</tool_call>", text, re.S):
        function = re.fullmatch(r"<function=([\w-]+)>\s*(.*?)\s*</function>", block, re.S)
        if function is None or function[1] not in definitions:
            continue
        name, content = function.groups()
        schema = definitions[name].get("parameters", {})
        args = {}
        for parameter, value in re.findall(r"<parameter=([\w-]+)>\s*(.*?)\s*</parameter>", content, re.S):
            if schema.get("properties", {}).get(parameter, {}).get("type") == "string":
                args[parameter] = value
            else:
                try:
                    args[parameter] = json.loads(value)
                except ValueError:
                    args[parameter] = value
        if set(schema.get("required", [])) <= args.keys():
            calls.append({"id": "call_" + uuid.uuid4().hex, "type": "function",
                          "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}})
    if not calls:
        return {"text": text}
    return {"text": re.sub(r"<tool_call>.*?</tool_call>", "", text, flags=re.S).strip(), "tool_calls": calls}


def packed_text_completion(backend, messages, max_tokens, on_text, on_reasoning=None, *, output_schema=None):
    from vllm import SamplingParams
    from vllm.sampling_params import RequestOutputKind, StructuredOutputsParams

    llm = backend.engine
    core = llm.llm_engine
    if on_reasoning is not None:
        rendered = backend.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=True)
        inputs = {"prompt": rendered}
    else:
        inputs = backend.prompt(messages, [])
    prompt = llm._preprocess_cmpl_one(inputs)
    structured = StructuredOutputsParams(json=output_schema, disable_any_whitespace=True) if output_schema else None
    output_kind = RequestOutputKind.CUMULATIVE if on_text is not None else RequestOutputKind.FINAL_ONLY
    parameters = SamplingParams(temperature=0, max_tokens=max_tokens, skip_special_tokens=bool(output_schema),
                                spaces_between_special_tokens=False, output_kind=output_kind,
                                structured_outputs=structured)
    identity = uuid.uuid4().hex
    core.add_request(identity, prompt, parameters, lora_request=backend.request)
    try:
        while core.has_unfinished_requests():
            for update in core.step():
                if update.request_id != identity or not update.outputs:
                    continue
                output = update.outputs[0]
                content = output.text
                if on_reasoning is not None:
                    # The Qwen chat template opens <think> in the prompt.
                    thinking, _, content = content.partition("</think>")
                    thinking = re.sub(r"^\s*<think>\s*", "", thinking)
                    on_reasoning(thinking)
                if on_text is not None:
                    on_text(content)
                if update.finished:
                    return content, len(output.token_ids)
    finally:
        core.abort_request([identity])
    raise ValueError("The text completion ended without a final output")


@contextmanager
def chat_session(settings):
    """Reuse the verified model and adapter across the stages of one plan."""
    backend = settings.get("backend", "packed")
    if backend == "director":
        from .sglang import director_ready

        if not director_ready(settings):
            raise ValueError("The local Director checkpoint is not served")
        context = nullcontext()
    else:
        filename, digest = adapter_binding(settings)
        context = nullcontext() if backend == "sglang" else packed_engine(settings, filename, digest)
    with context as engine:
        def complete(request, on_text=None, on_reasoning=None):
            started = monotonic()
            messages, max_tokens = request["messages"], request["max_tokens"]
            tools = request.get("tools", [])
            if on_text is not None and tools:
                raise ValueError("Live public replies must contain text only")
            if backend in {"sglang", "director"}:
                from .sglang import request_completion

                def image_part(part):
                    if part.get("type") != "image":
                        return part
                    encoded = base64.b64encode(Path(part["image"]).read_bytes()).decode("ascii")
                    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}}

                messages = [dict(row, content=[image_part(part) for part in row["content"]])
                            if isinstance(row["content"], list) else row for row in messages]
                output = request_completion(settings, messages, max_tokens, tools=tools, on_text=on_text,
                                            on_reasoning=on_reasoning, output_schema=request.get("output_schema"))
                message = output["choices"][0]["message"]
                result = {"text": message.get("content") or "", "tool_calls": message.get("tool_calls") or []}
                metrics = {"engine": "vllm" if backend == "director" else "sglang",
                           "tokens": output.get("usage", {}).get("completion_tokens")}
                return result, dict(metrics, adapter_verified=True, elapsed=monotonic()-started)
            if on_text is not None or request.get("output_schema"):
                reply, tokens = packed_text_completion(engine, messages, max_tokens, on_text,
                                                      on_reasoning, output_schema=request.get("output_schema"))
                return {"text": reply}, {"engine": "vllm", "tokens": tokens, "adapter_verified": True,
                                         "elapsed": monotonic()-started}
            for message in messages:
                for call in message.get("tool_calls", []):
                    arguments = call["function"]["arguments"]
                    if isinstance(arguments, str):
                        call["function"]["arguments"] = json.loads(arguments)
            output = engine.chat(messages, tools, max_tokens)
            result = qwen_tool_result(output["text"], tools) if tools else {"text": output["text"]}
            metrics = {"engine": "vllm", "tensor_parallel_size": settings.get("tensor_parallel_size", 1),
                       "tokens": output["generated_tokens"],
                       "generation_seconds": output["batch_seconds"]}
            return result, dict(metrics, adapter_verified=True, elapsed=monotonic()-started)

        if engine is not None:
            complete.generate_batch = engine.generate
        yield complete


def chat(settings, request):
    started = monotonic()
    with chat_session(settings) as complete:
        result, metrics = complete(request)
    return result, dict(metrics, elapsed=monotonic()-started)


def plan(settings, request):
    seconds = request["seconds"]
    messages = [
        {"role": "system", "content": (
            "You are a short-film storyboard artist. Produce only a JSON object with a title and a shots array. "
            "Each shot has integer seconds (4 through 15) and a directly usable video prompt. "
            f"The total duration must be exactly {seconds} seconds. "
            "Write shot prompts in the user's language. Repeat shared characters, props and lighting across cuts. "
            "Describe composition, action, camera movement and sound in every shot. No markdown."
        )},
        {"role": "user", "content": request["prompt"]},
    ]
    start = monotonic()
    if settings.get("backend") in {"sglang", "director"}:
        from .sglang import complete

        if settings["backend"] == "director":
            from .sglang import director_ready

            if not director_ready(settings):
                raise ValueError("The local Director checkpoint is not served")
        else:
            adapter_binding(settings)
        answer, metrics = complete(settings, messages, seconds)
    else:
        filename, digest = adapter_binding(settings)
        with packed_engine(settings, filename, digest) as engine:
            answer = None
            for instruction in ("", " Return valid JSON and check the sum of the seconds before answering."):
                chat = [dict(row) for row in messages]
                chat[0]["content"] += instruction
                result = engine.chat(chat, None, min(4096, 300 + 34 * seconds))
                try:
                    answer = storyboard(result["text"], seconds)
                    metrics = {"engine": "vllm", "tokens": result["generated_tokens"],
                               "generation_seconds": result["batch_seconds"]}
                    break
                except (ValueError, TypeError, AttributeError, KeyError):
                    continue
            if answer is None:
                raise ValueError("The model did not generate a valid storyboard")
    return answer, dict(metrics, adapter_verified=True, elapsed=monotonic()-start)


def process_request(settings, file, complete=None, *, defer_between_stages=False):
    from .code_video.service import OPERATION

    request = read(file)
    execute = chat if request.get("operation") == "chat" else plan
    session = nullcontext(complete) if complete is not None else chat_session(settings["llm"])
    if request.get("operation") == "benchmark_llm":
        from statistics import median

        from .story_plan import StoryPlanError

        def progress(label):
            write(file.with_name("progress.json"), {"phase": "benchmark", "case": label})

        with session as run:
            run({**request, "max_tokens": 24})
            samples = []
            for _ in range(3):
                reply, sample = run(request)
                sample["output_sha256"] = hashlib.sha256(reply["text"].encode()).hexdigest()
                samples.append(sample)
            comparisons = {}
            for label, case in request.get("_benchmark_cases", {}).items():
                progress(label)
                run({**case, "max_tokens": min(24, case["max_tokens"])})
                reply, sample = run(case)
                comparisons[label] = {**sample, "text": reply["text"],
                                      "output_sha256": hashlib.sha256(reply["text"].encode()).hexdigest()}
            batches = {}
            for label, batch in request.get("_benchmark_batches", {}).items():
                progress(label)
                max_tokens = batch["max_tokens"]
                messages = batch["messages"]
                run.generate_batch(messages, None, min(24, max_tokens))
                outputs = run.generate_batch(messages, None, max_tokens)
                seconds = outputs[0]["batch_seconds"]
                tokens = [output["generated_tokens"] for output in outputs]
                batches[label] = {"tokens_per_request": tokens, "seconds": seconds,
                                  "aggregate_tokens_per_second": sum(tokens) / seconds,
                                  "texts": [output["text"] for output in outputs],
                                  "output_sha256": [hashlib.sha256(o["text"].encode()).hexdigest() for o in outputs]}
            reviews = {}
            for fixture in sorted((file.parent / "review-inputs").glob("*/input.json")):
                from .take_review import inspect_take

                label = fixture.parent.name
                progress(label)
                try:
                    result, timing = inspect_take(fixture.parent, read(fixture), run)
                    reviews[label] = {"result": result, "timing": timing}
                except StoryPlanError as error:
                    reviews[label] = {"error": str(error)}
            plans = {}
            for fixture in sorted((file.parent / "plan-inputs").glob("*/input.json")):
                from .creation import planned_story

                label = fixture.parent.name
                progress(label)
                try:
                    result, timing = planned_story(settings, read(fixture), fixture.parent, session=run)
                    write(fixture.with_name("plan.json"), result)
                    plans[label] = {"result": result, "timing": timing}
                except StoryPlanError as error:
                    plans[label] = {"error": str(error)}
        metrics = {"tensor_parallel_size": settings["llm"].get("tensor_parallel_size", 1),
                   "decode_graph": settings["llm"].get("decode_graph", False), "samples": samples,
                   "custom_all_reduce": settings["llm"].get("custom_all_reduce", False),
                   "median_tokens_per_second": median(item["tokens"] / item["generation_seconds"] for item in samples)}
        if comparisons:
            metrics["comparisons"] = comparisons
        if batches:
            metrics["batches"] = batches
        if reviews:
            metrics["take_reviews"] = reviews
        if plans:
            metrics["production_plans"] = plans
        result = {"metrics": metrics}
    elif request.get("operation") == OPERATION:
        from .code_video.service import authored_film

        with session as complete:
            result, metrics = authored_film(file.parent, request, complete)
    elif request.get("operation") == "harness_plan":
        from .creation import planned_story

        result, metrics = planned_story(settings, request, file.parent, session=complete,
                                        defer_between_stages=defer_between_stages)
    elif request.get("operation") == "harness_take_review":
        from .take_review import inspect_take

        with session as complete:
            result, metrics = inspect_take(file.parent, request, complete)
    elif request.get("operation") == "harness_review":
        from .film_review import review_film

        with session as complete:
            result, metrics = review_film(settings, file.parent, request, complete)
    elif request.get("operation") == "storyboard_choice":
        from .film_review import storyboard_choice

        with session as complete:
            result, metrics = storyboard_choice(file.parent, request, complete)
    elif request.get("operation") == "harness_asset_review":
        from .asset_review import inspect_assets

        with session as complete:
            result, metrics = inspect_assets(file.parent, request, complete)
    elif execute is chat and complete is not None:
        result, metrics = complete(request)
    else:
        result, metrics = execute(settings["llm"], request)
    if request.get("project") and execute is plan and request.get("operation") != OPERATION:
        from .projects import publish_storyboard

        state = read(file.with_name("state.json"))
        publish_storyboard(Store(settings["state"]), state["owner"], request["project"],
                           state["id"], state["created"], result)
    write(file.with_name("plan.json"), result)
    write(file.with_name("metrics.json"), metrics)


def main():
    from .models import discover

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    request = read(args.file)
    settings = discover(config(args.config))
    if "_benchmark_tensor_parallel_size" in request:
        import os

        if read(args.file.with_name("state.json"))["owner"] != "internal-canary":
            raise ValueError("GPU profiling is specific to internal benchmarking jobs")
        size = request["_benchmark_tensor_parallel_size"]
        if size == 1:
            device = os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0]
            os.environ["CUDA_VISIBLE_DEVICES"] = device
        settings["llm"].update(tensor_parallel_size=size, decode_graph=request.get("_benchmark_decode_graph", False),
                               custom_all_reduce=request.get("_benchmark_custom_all_reduce", False),
                               fuse_allreduce_rms=request.get("_benchmark_fuse_allreduce_rms", False),
                               speculative_tokens=request.get("_benchmark_speculative_tokens", 0),
                               speculative_model=request.get("_benchmark_speculative_model"),
                               speculative_method=request.get("_benchmark_speculative_method", "mtp"),
                               speculative_batch_graphs=request.get("_benchmark_speculative_batch_graphs", False),
                               draft_local_argmax=request.get("_benchmark_draft_local_argmax", False))
    process_request(settings, args.file)


if __name__ == "__main__":
    main()

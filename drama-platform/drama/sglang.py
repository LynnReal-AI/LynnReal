"""SGLang client for a separately qualified mixed-precision deployment."""
import json
import os
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlsplit

from .state import DIRECTOR_MODEL, read


def local_client(settings):
    endpoint = settings["endpoint"].rstrip("/")
    address = urlsplit(endpoint)
    if (address.scheme not in {"https", "http"} or address.hostname not in {"127.0.0.1", "::1"}
            or address.username or address.password or address.path or address.query or address.fragment):
        raise ValueError("Expected a loopback model endpoint")
    return endpoint, build_opener(ProxyHandler({}))


def director_ready(settings):
    try:
        model = Path(settings["model"]).resolve(strict=True)
        manifest = read(model / "config.json")
        if manifest.get("quantization_config", {}).get("quant_algo") != "MIXED_PRECISION":
            return False
        endpoint, client = local_client(settings)
        with client.open(endpoint + "/v1/models", timeout=2) as response:
            records = json.loads(response.read(256 * 1024)).get("data", [])
        return any(row["id"] == DIRECTOR_MODEL and Path(row["root"]).resolve() == model for row in records)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def request_completion(settings, messages, max_tokens, *, json_object=False, tools=(), on_text=None,
                       on_reasoning=None, output_schema=None):
    if settings.get("backend") == "director":
        name = DIRECTOR_MODEL
    else:
        proof = read(Path(settings["qualification"]))
        name = "qwen27b-v609"
        if (proof.get("adapter_sha256") != settings["adapter_sha256"]
                or proof.get("model") != name
                or proof.get("adapter_tensors_loaded") != 418
                or proof.get("base") != settings["model"]
                or proof.get("mixed_precision_parity") is not True):
            raise ValueError("SGLang deployment requires a verified base and adapter")
    endpoint, client = local_client(settings)
    headers = {"Content-Type": "application/json"}
    if env := settings.get("token_env"):
        headers["Authorization"] = "Bearer " + os.environ[env]
    args = {"model": name, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    if output_schema:
        args["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "production_output", "schema": output_schema, "strict": True}}
    elif json_object:
        args["response_format"] = {"type": "json_object"}
    if tools:
        args["tools"] = tools
    if on_text is not None:
        args.update(stream=True, chat_template_kwargs={"enable_thinking": on_reasoning is not None})
    request = Request(endpoint + "/v1/chat/completions", data=json.dumps(args).encode(), headers=headers)
    with client.open(request, timeout=360) as response:
        if on_text is not None:
            return streamed_completion(response, name, on_text, on_reasoning)
        output = json.loads(response.read(2 * 1024 * 1024))
    if output.get("model") != name:
        raise ValueError("SGLang did not confirm the adapter route")
    return output


def streamed_completion(response, model, on_text, on_reasoning=None):
    text, reasoning = "", ""
    usage = {}
    for line in response:
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            return {"model": model, "usage": usage, "choices": [{"message": {"content": text}}]}
        event = json.loads(data)
        if event.get("model") != model:
            raise ValueError("SGLang did not confirm the adapter route")
        usage = event.get("usage") or usage
        for choice in event.get("choices", []):
            delta = choice.get("delta", {})
            thought = delta.get("reasoning_content") if on_reasoning is not None else None
            content = delta.get("content")
            if thought:
                reasoning += thought
                on_reasoning(reasoning)
            if thought or content:
                text += content or ""
                on_text(text)
    raise ValueError("The SGLang reply ended before completion")


def complete(settings, messages, seconds):
    from .planner import storyboard

    for suffix in ("", " Review the JSON and verify the shot duration sum."):
        chat = [dict(row) for row in messages]
        chat[0]["content"] += suffix
        output = request_completion(settings, chat, min(4096, 300 + 34 * seconds), json_object=True)
        try:
            result = storyboard(output["choices"][0]["message"]["content"], seconds)
        except (ValueError, TypeError, AttributeError, KeyError):
            continue
        engine = "vllm" if settings.get("backend") == "director" else "sglang"
        return result, {"engine": engine, "tokens": output.get("usage", {}).get("completion_tokens")}
    raise ValueError("The SGLang model did not generate a valid storyboard")

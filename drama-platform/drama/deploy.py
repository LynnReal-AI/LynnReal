"""Install and start the local workspace with isolated versioned runtimes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen
import venv
import webbrowser

from .placement import GIB, free_ram
from .state import lock, read, write


PROJECT = Path(__file__).resolve().parents[1]
NODE = "v22.23.5"
SGL_KERNEL = "0.3.21"


def retry(action):
    for delay in (0, 2, 5):
        time.sleep(delay)
        try:
            return action()
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired, URLError) as error:
            failure = error
    raise failure


def run(*command, **options):
    return subprocess.run(command, check=True, **options)


def hardware():
    kernel = platform.release().lower()
    system = "Windows / WSL 2" if "microsoft-standard" in kernel else "Windows / WSL 1" if "microsoft" in kernel else "Linux"
    result = {"system": system,
              "release": platform.freedesktop_os_release().get("PRETTY_NAME", "Linux"),
              "architecture": platform.machine(), "python": platform.python_version(),
              "ram_available_gib": round(free_ram() / GIB, 1), "gpus": []}
    try:
        output = run("nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free,compute_cap",
                     "--format=csv,noheader,nounits", capture_output=True, text=True, timeout=8).stdout
        for line in output.splitlines():
            name, driver, total, available, capability = map(str.strip, line.split(","))
            result["gpus"].append(dict(name=name, driver=driver, vram_mib=int(total), free_mib=int(available),
                                        capability=capability))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return result


def environment(folder):
    executable = folder / "bin/python"
    if not executable.is_file():
        venv.EnvBuilder(with_pip=True).create(folder)
    try:
        run(executable, "-m", "pip", "--version", stdout=subprocess.DEVNULL, timeout=20)
    except subprocess.SubprocessError:
        run(executable, "-m", "ensurepip", "--upgrade", timeout=90)
    return executable


def install(executable, manifest, *, public=False):
    stamp = executable.parent.parent / ".requirements.sha256"
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    check = (executable, "-m", "pip", "check")
    if stamp.is_file() and stamp.read_text() == digest:
        if subprocess.run(check, stdout=subprocess.DEVNULL, timeout=60).returncode == 0:
            return
    env = os.environ.copy()
    if public:
        env = {key: value for key, value in env.items() if not key.startswith("PIP_")}
        env["PIP_CONFIG_FILE"] = os.devnull
    retry(lambda: run(executable, "-m", "pip", "install", "--retries", "3", "--timeout", "40",
                      "-r", manifest, cwd=manifest.parent, timeout=3600, env=env))
    run(*check, timeout=60)
    stamp.write_text(digest)


def download(url, destination):
    def attempt():
        with urlopen(url, timeout=45) as source, destination.open("wb") as output:
            shutil.copyfileobj(source, output)

    retry(attempt)


def node_runtime(root):
    architecture = {"x86_64": "x64", "aarch64": "arm64"}.get(platform.machine())
    if not architecture:
        raise RuntimeError("Node requires Linux x86-64 or arm64 for this distribution")
    distribution = f"node-{NODE}-linux-{architecture}"
    node = root / distribution
    if (node / "bin/node").is_file():
        return node
    with tempfile.TemporaryDirectory(dir=root, prefix=".node-") as folder:
        stage = Path(folder)
        remote = f"https://nodejs.org/dist/{NODE}"
        archive = stage / (distribution + ".tar.xz")
        checksums = stage / "SHASUMS256.txt"
        download(f"{remote}/{checksums.name}", checksums)
        download(f"{remote}/{archive.name}", archive)
        expected = {name: digest for digest, name in map(str.split, checksums.read_text().splitlines())}
        with archive.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected.get(archive.name):
                raise ValueError("The Node archive failed SHA-256 verification")
        with tarfile.open(archive) as contents:
            contents.extractall(stage, filter="data")
        run(stage / distribution / "bin/node", "--version", timeout=15)
        (stage / distribution).replace(node)
    return node


def canvas_runtime(root, node):
    source = PROJECT / "vendor/canvas"
    files = (source / "package.json", source / "pnpm-lock.yaml", source / "dist/index.js")
    digest = hashlib.sha256(b"".join(file.read_bytes() for file in files)).hexdigest()[:16]
    directory = root / ("canvas-" + digest)
    if directory.is_dir():
        return directory
    with tempfile.TemporaryDirectory(dir=root, prefix=".canvas-") as folder:
        stage = Path(folder) / "release"
        shutil.copytree(source, stage)
        env = dict(os.environ, PATH=str(node / "bin") + os.pathsep + os.environ.get("PATH", ""),
                   COREPACK_HOME=str(root / "corepack"), COREPACK_ENABLE_DOWNLOAD_PROMPT="0")
        retry(lambda: run(node / "bin/corepack", "pnpm@10.25.0", "install", "--frozen-lockfile", "--prod",
                          cwd=stage, env=env, timeout=900))
        run(node / "bin/node", "--check", stage / "dist/index.js", cwd=stage, env=env, timeout=30)
        stage.replace(directory)
    return directory


def accelerator_report(interpreter, env):
    try:
        result = run(interpreter, "-m", "drama.accelerator_probe", cwd=PROJECT, env=env,
                     capture_output=True, text=True, timeout=120)
        return json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return {"devices": []}


def prepare_acceleration(interpreter, env, config, root):
    cache = root / "accelerator-cache"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    overrides = {"TRITON_CACHE_DIR": str(cache / "triton")}
    report = accelerator_report(interpreter, dict(env, **overrides))
    if not report["devices"] or not all(row["triton"] for row in report["devices"]):
        compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
        repaired = {**overrides, "TRITON_CACHE_DIR": str(cache / "triton-rebuild")}
        if compiler is not None:
            repaired["CC"] = compiler
        result = accelerator_report(interpreter, dict(env, **repaired))
        if sum(row["triton"] for row in result["devices"]) > sum(row["triton"] for row in report["devices"]):
            overrides, report = repaired, result

    wants_sgl = config.setdefault("kernel_backend", "sglang") == "sglang"
    if wants_sgl and any(row["triton"] and not row["sgl"] for row in report["devices"]):
        key = hashlib.sha256(repr((interpreter, report.get("torch"), report.get("cuda"), SGL_KERNEL)).encode())
        extension = cache / ("sgl-kernel-" + key.hexdigest()[:16])
        try:
            if not extension.is_dir():
                with tempfile.TemporaryDirectory(dir=cache, prefix=".sgl-") as temporary:
                    target = Path(temporary) / "wheel"
                    pip_env = {key: value for key, value in env.items() if not key.startswith("PIP_")}
                    pip_env["PIP_CONFIG_FILE"] = os.devnull
                    run(interpreter, "-m", "pip", "install", "--no-deps", "--only-binary=:all:",
                        "--index-url", "https://pypi.org/simple", "--timeout", "15", "--retries", "1",
                        "--target", str(target), f"sgl-kernel=={SGL_KERNEL}", env=pip_env, timeout=150)
                    target.rename(extension)
            pythonpath = os.pathsep.join(filter(None, (str(extension), env.get("PYTHONPATH"))))
            candidate = dict(overrides, PYTHONPATH=pythonpath)
            result = accelerator_report(interpreter, dict(env, **candidate))
            if (len(result["devices"]) == len(report["devices"])
                    and all(all(new.get(key, False) or not old[key] for key in ("triton", "int8", "fp8", "sgl"))
                            for old, new in zip(report["devices"], result["devices"], strict=True))
                    and sum(row["sgl"] for row in result["devices"]) > sum(row["sgl"] for row in report["devices"])):
                overrides, report = candidate, result
        except (OSError, subprocess.SubprocessError):
            print("Warning: SGLang installation failed. Continuing with the available CUDA operators.", flush=True)

    for row in report["devices"]:
        label = f"{row['family']} SM {'.'.join(map(str, row['capability']))}"
        if wants_sgl and not row["sgl"]:
            print(f"Warning: {label} SGLang failed its probe. Trying PyTorch and Triton operators.", flush=True)
        for precision in ("int8", "fp8"):
            if not row[precision]:
                print(f"Warning: {label} {precision.upper()} operator unavailable. Using PyTorch BF16 with packed weights.",
                      flush=True)
    if not report["devices"]:
        print("Warning: acceleration probe failed. Using the PyTorch video path.", flush=True)
    for row in report["devices"]:
        fallback = [precision.upper() for precision in ("int8", "fp8") if not row[precision]]
        if fallback:
            print(f"Warning: {row['family']} will use the packed-weight PyTorch path for {', '.join(fallback)}.",
                  flush=True)
        elif wants_sgl and not row["sgl"]:
            print(f"Warning: {row['family']} is using the bundled or PyTorch CUDA operators.", flush=True)
    config["accelerator_env"] = overrides
    config["accelerator_status"] = report
    write(cache / "status.json", report)


def video_base_ready(interpreter, check, env):
    result = subprocess.run([interpreter, "-c", check], env=env, timeout=180, text=True, capture_output=True)
    if result.returncode == 0:
        return True
    if "No module named 'triton" not in result.stderr:
        return False
    requirements = run(interpreter, "-c",
                       "from importlib.metadata import requires; print(chr(10).join(requires('torch') or ()))",
                       env=env, timeout=25, capture_output=True, text=True).stdout
    requirement = next((line.split(";", 1)[0].strip() for line in requirements.splitlines()
                        if line.startswith(("triton==", "triton ==", "pytorch-triton=="))), None)
    if requirement is None:
        return False
    try:
        run(interpreter, "-m", "pip", "install", "--no-deps", "--only-binary=:all:",
            "--retries", "2", "--timeout", "20", requirement, env=env, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return False
    return subprocess.run([interpreter, "-c", check], env=env, timeout=180).returncode == 0


def backend_ready(kind, config, root, report):
    checkpoint = config.get("checkpoint" if kind == "video" else "model")
    if not checkpoint or not Path(checkpoint).is_dir():
        return False
    if kind == "llm" and config.get("backend") == "director":
        from .sglang import director_ready

        config.setdefault("python", str(root / "web-venv/bin/python"))
        return director_ready(config)
    if kind == "llm" and config.get("backend") == "sglang":
        config.setdefault("python", str(root / "web-venv/bin/python"))
        adapter = config.get("adapter")
        return bool(config.get("endpoint") and adapter and Path(adapter).is_dir())
    if not report["gpus"]:
        print(f"{kind}: no compatible NVIDIA driver was detected", flush=True)
        return False
    if kind == "video" and report["ram_available_gib"] < config.get("streaming_ram_gib", 16):
        print("video: available system memory is below the streaming worker's minimum", flush=True)
        return False
    if interpreter := config.get("python"):
        path = Path(interpreter)
        interpreter = path.resolve() if path.is_file() and not path.is_symlink() else path.absolute()
    dependencies = config.get("runtime_requirements")
    if not interpreter or not interpreter.is_file():
        if not dependencies or not Path(dependencies).is_file():
            print(f"{kind}: configure the release's inference requirements or an existing interpreter", flush=True)
            return False
        interpreter = environment(root / f"{kind}-venv")
        driver = int(report["gpus"][0]["driver"].split(".")[0])
        if driver < 560:
            print(f"{kind}: update the NVIDIA driver to a CUDA 12.6 compatible release", flush=True)
            return False
        blackwell = any(int(row["capability"].split(".")[0]) >= 10 for row in report["gpus"])
        if blackwell and driver < 570:
            print(f"{kind}: Blackwell requires a driver compatible with CUDA 12.8 or later", flush=True)
            return False
        index = "cu128" if driver >= 570 else "cu126"
        retry(lambda: run(interpreter, "-m", "pip", "install", "--index-url",
                          f"https://download.pytorch.org/whl/{index}", "torch", "torchaudio", timeout=3600))
    if dependencies:
        install(interpreter, Path(dependencies).absolute())
    config["python"] = str(interpreter)
    required = ("sampler", "conditioning_root") if kind == "video" else ("adapter",)
    missing = [key for key in required if not config.get(key) or not Path(config[key]).exists()]
    if missing:
        print(f"{kind}: missing configuration entries {', '.join(missing)}", flush=True)
        return False
    if kind == "video":
        from .hardware import video_runtime

        effective = video_runtime(config)
        interpreter = effective["python"]
    else:
        effective = config
    env = dict(os.environ, **effective.get("env", {}), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    check = "import torch; assert torch.cuda.is_available(); assert torch.cuda.is_bf16_supported(including_emulation=False)"
    if kind == "video":
        check += (f"; import sys; sys.path.insert(0,{str(Path(config['sampler']).resolve())!r})"
                  "; import infer, sample_omni20, tdm30_runtime, accelerate, peft, safetensors, triton")
    else:
        check += "; import vllm"
    try:
        if kind == "video":
            if not video_base_ready(interpreter, check, env):
                print("video: base sampler runtime import or CUDA probe failed", flush=True)
                return False
        else:
            run(interpreter, "-c", check, env=env, timeout=180)
    except subprocess.SubprocessError:
        print(f"{kind}: runtime import or CUDA probe failed", flush=True)
        return False
    if kind == "video":
        try:
            prepare_acceleration(interpreter, env, config, root)
        except (OSError, subprocess.SubprocessError):
            config["accelerator_env"] = {}
            config["accelerator_status"] = {"devices": []}
            print("Warning: optional operator setup could not finish. Video will use PyTorch.", flush=True)
    return True


def configure(root, source, report, python):
    settings = read(source) if source else {}
    runtime_state = root / "state"
    settings.setdefault("state", str(runtime_state))
    settings["secure_cookies"] = False
    tools = root / "tools"
    tools.mkdir(exist_ok=True)
    for name in ("ffmpeg", "ffprobe"):
        path = shutil.which(name)
        if not path:
            raise FileNotFoundError(name)
        (tools / name).unlink(missing_ok=True)
        shutil.copy2(path, tools / name)
    settings["media"] = {name: str(tools / name) for name in ("ffmpeg", "ffprobe")}
    models = settings.setdefault("models", {})
    roots = models.setdefault("roots", {})
    roots.setdefault("video", ["models", "../lynnreal-omni"])
    roots.setdefault("encoder", ["models/encoders"])
    roots.setdefault("llm", ["models", "../lynnreal-omni"])
    models.setdefault("install_root", str(root / "models"))
    models.setdefault("download_root", str(root / "downloads"))
    video = settings.setdefault("video", {})
    video.setdefault("backend", "omni2")
    if video["backend"] == "omni2":
        video.setdefault("python", str(root / "video-venv/bin/python"))
        video.setdefault("runtime_code", str(root / "omni-runtime/model"))
    settings = json.loads(run(
        python, "-c", "import json,sys; from drama.models import discover; print(json.dumps(discover(json.load(sys.stdin))))",
        input=json.dumps(settings), text=True, capture_output=True, cwd=PROJECT, timeout=90,
    ).stdout)
    settings["video"].setdefault("streaming_weight_cache", str(root / "weight-cache"))
    if report["gpus"]:
        settings["video"]["deployment_memory"] = {
            "gpu_free_gib": min(row["free_mib"] for row in report["gpus"]) / 1024,
            "system_ram_gib": report["ram_available_gib"],
        }
    node = node_runtime(root)
    release = canvas_runtime(root, node)
    sandbox = shutil.which("bwrap")
    if sandbox is None:
        raise FileNotFoundError("bubblewrap")
    run(sandbox, "--unshare-all", "--ro-bind", "/", "/", "/usr/bin/true", timeout=15)
    settings["canvas"] = {"enabled": True, "sandbox": sandbox, "release": str(release), "node": str(node),
                          "tools": str(tools), "instances": 2}
    kinds = [kind for kind in ("video", "llm") if settings[kind].get("backend") != "omni2"
             and backend_ready(kind, settings[kind], root, report)]
    active = root / "active.json"
    write(active, settings)
    return active, kinds


def native_available(settings):
    from .omni_release import packages

    models = settings["models"]
    return bool(packages([*models["roots"]["video"], models["install_root"]]))


def serve(python, config, kinds, root, port, open_browser, report):
    processes = []
    env = dict(os.environ, DRAMA_CONFIG=str(config), PYTHONDONTWRITEBYTECODE="1")
    settings = read(config)
    native = settings["video"].get("backend") == "omni2" and bool(report["gpus"])

    def start(name, *args):
        with (root / f"{name}.log").open("ab") as output:
            process = subprocess.Popen([str(python), "-m", *args], env=env, cwd=PROJECT,
                                       stdout=output, stderr=output, start_new_session=True)
        processes.append(process)
        return process

    try:
        start("gateway", "uvicorn", "drama.gateway:app", "--host", "127.0.0.1", "--port", str(port))
        address = f"http://127.0.0.1:{port}/"
        for _ in range(80):
            if processes[0].poll() is not None:
                raise RuntimeError(f"Gateway failed to start. See {root / 'gateway.log'}")
            try:
                with urlopen(address + "api/status", timeout=2) as result:
                    if json.load(result).get("model"):
                        break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError(f"Gateway did not become ready. See {root / 'gateway.log'}")
        def start_worker():
            return start("worker", "drama.worker", "--config", str(config), "--kinds", ",".join(kinds))

        worker = start_worker() if kinds else None
        setup = None
        scan_at = 0
        print(address, flush=True)
        if open_browser:
            explorer = shutil.which("explorer.exe") if "microsoft" in platform.release().lower() else None
            if explorer:
                subprocess.Popen([explorer, address], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                webbrowser.open(address)
        failures = 0
        while processes[0].poll() is None:
            if native and setup is None and time.monotonic() >= scan_at:
                scan_at = time.monotonic() + 10
                if native_available(settings):
                    driver = report["gpus"][0]["driver"].split(".")[0]
                    print("Preparing the local video runtime. See video-setup.log for progress.", flush=True)
                    setup = start("video-setup", "drama.omni_setup", "--config", str(config), "--driver", driver)
            if setup is not None and (result := setup.poll()) is not None:
                native, setup = False, None
                if result == 0:
                    if worker is not None and worker.poll() is None:
                        worker.terminate()
                        worker.wait(timeout=20)
                    kinds.append("video")
                    worker = start_worker()
                else:
                    print("Video setup failed. See video-setup.log. The canvas is still available.", flush=True)
            if worker is not None and worker.poll() is not None:
                failures += 1
                if failures > 3:
                    raise RuntimeError(f"The worker stopped after three restarts. See {root / 'worker.log'}")
                time.sleep(2 ** failures)
                worker = start_worker()
            time.sleep(1)
        raise RuntimeError(f"A service stopped. Check the logs in {root}")
    finally:
        for process in processes:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
        for process in processes:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--install-only", action="store_true")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    report = hardware()
    print(json.dumps(report, ensure_ascii=False), flush=True)
    if args.check:
        return
    if report["system"] == "Windows / WSL 1":
        raise RuntimeError("The canvas requires WSL 2. Convert the distribution with wsl --set-version DISTRO 2")
    root = (args.data_dir or Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "drama-studio").resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = args.config or os.environ.get("DRAMA_CONFIG")
    if not source and (root / "config.json").is_file():
        source = root / "config.json"
    with lock(root / ".deploy.lock", blocking=False):
        python = environment(root / "web-venv")
        install(python, PROJECT / "requirements.txt", public=True)
        config, kinds = configure(root, Path(source).resolve() if source else None, report, python)
        if not args.install_only:
            serve(python, config, kinds, root, args.port, not args.no_browser, report)


if __name__ == "__main__":
    def shutdown(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, shutdown)
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Deployment stopped: {error}", file=sys.stderr)
        raise SystemExit(1) from None

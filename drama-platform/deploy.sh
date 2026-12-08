#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
export PYTHONDONTWRITEBYTECODE=1

if [[ $(uname -s) != Linux ]]; then
    printf '%s\n' 'Linux is required. On Windows, open deploy.cmd to use WSL 2.' >&2
    exit 1
fi

install_system() {
    local elevation=()
    if (( EUID != 0 )); then elevation=(sudo); fi
    local attempt
    for attempt in 1 2 3; do
        if command -v apt-get >/dev/null; then
            if "${elevation[@]}" apt-get -o Acquire::Retries=3 update &&
                "${elevation[@]}" apt-get -o Acquire::Retries=3 install -y "$@"; then return; fi
        elif command -v dnf >/dev/null; then
            if "${elevation[@]}" dnf -y install "$@"; then return; fi
        elif command -v pacman >/dev/null; then
            if "${elevation[@]}" pacman -S --needed --noconfirm "$@"; then return; fi
        else
            printf '%s\n' 'No supported package manager found. Use an Ubuntu WSL 2 distribution, Debian, Fedora or Arch.' >&2
            return 1
        fi
        sleep "$attempt"
    done
    printf '%s\n' 'System dependencies failed after three attempts. Check the package manager output above.' >&2
    return 1
}

if [[ ${1:-} != --check ]]; then
    packages=()
    if ! command -v python3 >/dev/null; then
        if command -v pacman >/dev/null; then packages+=(python); else packages+=(python3); fi
    fi
    if command -v apt-get >/dev/null && ! python3 -c 'import ensurepip' 2>/dev/null; then packages+=(python3-venv); fi
    command -v bwrap >/dev/null || packages+=(bubblewrap)
    command -v git >/dev/null || packages+=(git)
    if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then packages+=(ffmpeg); fi
    if (( ${#packages[@]} )); then install_system "${packages[@]}"; fi
    if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
        if ! command -v cc >/dev/null || ! python3 -c 'import pathlib, sysconfig; assert (pathlib.Path(sysconfig.get_path("include")) / "Python.h").is_file()' 2>/dev/null; then
            compiler_packages=(gcc)
            if command -v apt-get >/dev/null; then compiler_packages+=(python3-dev); fi
            if command -v dnf >/dev/null; then compiler_packages+=(python3-devel); fi
            if ! install_system "${compiler_packages[@]}"; then
                printf '%s\n' 'Warning: optional compiler installation failed. Video will use the available operators.' >&2
            fi
        fi
    fi
fi

if ! python3 -c 'import sys; assert sys.version_info >= (3, 11)' 2>/dev/null && [[ ${1:-} != --check ]]; then
    bootstrap="${XDG_DATA_HOME:-$HOME/.local/share}/drama-studio/bootstrap"
    python3 -m venv "$bootstrap"
    "$bootstrap/bin/python" -m pip install --retries 4 --timeout 45 'uv>=0.10,<1'
    "$bootstrap/bin/uv" python install 3.12
    python_exec=$("$bootstrap/bin/uv" python find 3.12)
else
    python_exec=$(command -v python3)
fi
exec "$python_exec" -m drama.deploy "$@"

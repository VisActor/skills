"""Runtime PATH bootstrap and binary discovery for ffmpeg, ffprobe, and node.

Desktop GUI launchers (e.g. macOS apps such as Doubao Desktop) often spawn child
processes with a minimal ``PATH`` (``/usr/bin:/bin:/usr/sbin:/sbin``) that omits
Homebrew (``/opt/homebrew/bin``, ``/usr/local/bin``) and user version managers.
Importing and calling ``bootstrap_runtime_path()`` or ``find_ffmpeg()`` ensures
both Python and Node subprocesses locate installed tools reliably.
"""

import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path


def _candidate_bin_dirs():
    home = Path.home()
    dirs = []
    for env_key in ("FFMPEG_BIN", "FFPROBE_BIN", "NODE_BIN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            p = Path(val)
            dirs.append(p.parent if p.is_file() else p)

    if sys.platform == "darwin":
        dirs.extend([
            Path("/opt/homebrew/bin"),
            Path("/opt/homebrew/sbin"),
            Path("/usr/local/bin"),
            Path("/usr/local/sbin"),
            Path("/opt/local/bin"),
        ])
    elif os.name == "posix":
        dirs.extend([
            Path("/usr/local/bin"),
            Path("/snap/bin"),
        ])

    dirs.extend([
        home / ".local" / "bin",
        home / "bin",
        home / ".volta" / "bin",
        home / ".asdf" / "shims",
        home / ".mise" / "shims",
        home / ".fnm" / "current" / "bin",
    ])

    nvm_root = home / ".nvm" / "versions" / "node"
    if nvm_root.is_dir():
        versions = sorted(nvm_root.iterdir(), reverse=True)
        for v in versions[:3]:
            b = v / "bin"
            if b.is_dir():
                dirs.append(b)

    return dirs


def bootstrap_runtime_path():
    """Append common tool directories to ``os.environ['PATH']`` if present on disk."""
    current = os.environ.get("PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    seen = set(parts)
    changed = False
    for d in _candidate_bin_dirs():
        s = str(d)
        if s not in seen and d.is_dir():
            parts.append(s)
            seen.add(s)
            changed = True
    if changed:
        os.environ["PATH"] = os.pathsep.join(parts)
    return os.environ.get("PATH", "")


def _resolve_binary(name, env_var, install_hint):
    bootstrap_runtime_path()
    explicit = os.environ.get(env_var, "").strip()
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which(name)
    if found:
        return found
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg  # type: ignore

            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).is_file():
                return exe
        except Exception:
            pass
    raise FileNotFoundError(
        f"未找到 {name}（已检索 PATH 与 /opt/homebrew/bin、/usr/local/bin 等常见路径）。{install_hint}"
    )


@lru_cache(maxsize=1)
def find_ffmpeg():
    return _resolve_binary(
        "ffmpeg",
        "FFMPEG_BIN",
        "请先安装：macOS 执行 brew install ffmpeg，Ubuntu/Debian 执行 sudo apt install ffmpeg。",
    )


@lru_cache(maxsize=1)
def find_ffprobe():
    return _resolve_binary(
        "ffprobe",
        "FFPROBE_BIN",
        "请先安装：macOS 执行 brew install ffmpeg，Ubuntu/Debian 执行 sudo apt install ffmpeg。",
    )


@lru_cache(maxsize=1)
def find_node():
    return _resolve_binary(
        "node",
        "NODE_BIN",
        "导出 MP4 需要 Node.js 20+：macOS 执行 brew install node。",
    )

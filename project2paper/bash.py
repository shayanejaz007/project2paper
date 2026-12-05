"""Locate bash: /bin/bash on POSIX, Git Bash on Windows (never WSL's System32\\bash.exe)."""
from __future__ import annotations

import os
import shutil
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def bash_path() -> str:
    if os.environ.get("PROJECT2PAPER_BASH"):
        return os.environ["PROJECT2PAPER_BASH"]
    if sys.platform != "win32":
        return "/bin/bash"
    candidates = []
    git = shutil.which("git")
    if git:  # ...\Git\cmd\git.exe -> ...\Git\bin\bash.exe
        root = os.path.dirname(os.path.dirname(git))
        candidates += [os.path.join(root, "bin", "bash.exe"), os.path.join(root, "usr", "bin", "bash.exe")]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            candidates.append(os.path.join(base, "Git", "bin", "bash.exe"))
    for c in candidates:
        if os.path.isfile(c):
            return c
    found = shutil.which("bash")
    if found and "system32" not in found.lower():
        return found
    raise RuntimeError("bash not found: install Git for Windows (https://git-scm.com) or set PROJECT2PAPER_BASH")


def shell_env(env: dict | None = None) -> dict:
    """Environment for a bash subprocess. On Windows, make the workflows' POSIX assumptions hold on a fresh
    machine: `python`/`python3` resolve to the interpreter running project2paper, and Python child processes
    read and write UTF-8 (the default code page cp1252 cannot encode many characters in agent output)."""
    env = dict(os.environ if env is None else env)
    if sys.platform != "win32":
        return env
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    dirs = [os.path.dirname(sys.executable)]
    if not os.path.isfile(os.path.join(dirs[0], "python3.exe")):
        dirs.insert(0, _python3_shim())
    key = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[key] = os.pathsep.join(dirs + [env.get(key, "")])
    return env


@lru_cache(maxsize=1)
def _python3_shim() -> str:
    """A directory holding a `python3` script that runs this interpreter (Windows has no python3 by default)."""
    import hashlib
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "project2paper-shim-" + hashlib.sha1(sys.executable.encode()).hexdigest()[:10])
    os.makedirs(d, exist_ok=True)
    exe = sys.executable.replace("\\", "/")
    with open(os.path.join(d, "python3"), "w", newline="\n") as f:
        f.write(f'#!/bin/sh\nexec "{exe}" "$@"\n')
    return d

"""Local tools for agents that run through a model API (any provider).

Names and arguments follow the Claude Code tools the role prompts were written for
(Read, Write, Edit, Bash, Glob, Grep, WebFetch), so the same prompts work on every provider.
Write and Edit enforce the assignment's file ownership; reads are unrestricted.
"""
from __future__ import annotations

import fnmatch
import html
import os
import re
import signal
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bash import bash_path, shell_env

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache"}
SCRATCH = ("tmp/", ".project2paper/scratch/")
MAX_READ_CHARS = 60_000
MAX_BASH_CHARS = 30_000
MAX_IMAGE_BYTES = 4_000_000


@dataclass
class ToolOutput:
    text: str
    is_error: bool = False
    image: tuple[str, bytes] | None = None  # (media type, raw bytes)


def _str(desc: str) -> dict:
    return {"type": "string", "description": desc}


SPECS: dict[str, dict[str, Any]] = {
    "Read": {
        "description": "Read a file. Text files return their content (use offset/limit for large files). "
                       "PNG/JPEG/GIF/WebP images are returned as an image you can look at.",
        "parameters": {"type": "object", "properties": {
            "file_path": _str("Path, absolute or relative to the working directory"),
            "offset": {"type": "integer", "description": "First line to return (1-based)"},
            "limit": {"type": "integer", "description": "Maximum number of lines"}},
            "required": ["file_path"]}},
    "Write": {
        "description": "Create or overwrite a file with the given content. Parent folders are created. "
                       "Only paths you own (or tmp/) are writable.",
        "parameters": {"type": "object", "properties": {
            "file_path": _str("Path relative to the working directory"),
            "content": _str("Full file content")}, "required": ["file_path", "content"]}},
    "Edit": {
        "description": "Replace an exact string in a file. old_string must match exactly once unless "
                       "replace_all is true.",
        "parameters": {"type": "object", "properties": {
            "file_path": _str("Path relative to the working directory"),
            "old_string": _str("Exact text to replace"), "new_string": _str("Replacement text"),
            "replace_all": {"type": "boolean", "description": "Replace every occurrence"}},
            "required": ["file_path", "old_string", "new_string"]}},
    "Bash": {
        "description": "Run a bash command in the working directory and return its combined output and exit "
                       "code. Use it to run code, tests, git, and command-line tools.",
        "parameters": {"type": "object", "properties": {
            "command": _str("The command to run"),
            "timeout": {"type": "integer", "description": "Seconds before the command is stopped (default 600)"}},
            "required": ["command"]}},
    "Glob": {
        "description": "List files matching a glob pattern such as **/*.py.",
        "parameters": {"type": "object", "properties": {
            "pattern": _str("Glob pattern"), "path": _str("Folder to search (default: working directory)")},
            "required": ["pattern"]}},
    "Grep": {
        "description": "Search file contents with a regular expression. Returns path:line: text.",
        "parameters": {"type": "object", "properties": {
            "pattern": _str("Regular expression"), "path": _str("File or folder (default: working directory)"),
            "glob": _str("Only search files whose name or path matches this glob, e.g. *.py")},
            "required": ["pattern"]}},
    "WebFetch": {
        "description": "Fetch a public web page or text resource and return its text.",
        "parameters": {"type": "object", "properties": {"url": _str("http(s) URL")}, "required": ["url"]}},
}

FINISH_SPEC = {
    "description": "End the session with your handoff. Call exactly once, after your outputs are written and "
                   "checked, or when you are blocked by something retries cannot fix.",
    "parameters": {"type": "object", "properties": {
        "status": {"type": "string", "enum": ["succeeded", "failed", "blocked"],
                   "description": "succeeded only if every required output exists and your checks passed"},
        "summary": _str("3-8 sentence handoff for the coordinator and downstream agents"),
        "blockers": {"type": "array", "items": {"type": "string"},
                     "description": "External conditions (credentials, data, hardware) that retries cannot fix"},
        "outputs": {"type": "array", "items": {"type": "string"},
                    "description": "Project-relative paths you produced"}},
        "required": ["status", "summary"]},
}


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head, tail = limit // 3, limit - limit // 3
    return f"{text[:head]}\n… [{len(text) - limit} characters omitted] …\n{text[-tail:]}"


class Toolbox:
    def __init__(self, cwd: Path, owns: list[str] | None = None, allowed: list[str] | None = None,
                 env: dict[str, str] | None = None, drop_env: set[str] | None = None):
        self.cwd = cwd.resolve()
        self.owns = [o.rstrip("/") for o in (owns or [])]
        names = allowed if allowed is not None else list(SPECS)
        self.names = [n for n in names if n in SPECS]
        self.unsupported = [n for n in names if n not in SPECS]
        self.env = {k: v for k, v in os.environ.items() if k not in (drop_env or ())}
        self.env.update(env or {})

    def specs(self) -> list[dict[str, Any]]:
        out = [{"name": n, **SPECS[n]} for n in self.names]
        out.append({"name": "Finish", **FINISH_SPEC})
        return out

    # ------------------------------------------------------------------ helpers
    def _path(self, raw: Any) -> Path:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError("file_path must be a non-empty string")
        p = Path(os.path.expanduser(raw))
        return (p if p.is_absolute() else self.cwd / p).resolve()

    def _rel(self, p: Path) -> str:
        try:
            return p.relative_to(self.cwd).as_posix()
        except ValueError:
            return p.as_posix()

    def write_denied(self, p: Path) -> str | None:
        try:
            rel = p.relative_to(self.cwd).as_posix()
        except ValueError:
            return f"{p} is outside the project directory {self.cwd}; writes must stay inside it"
        if rel.startswith(SCRATCH) or not self.owns:
            return None
        for o in self.owns:
            if any(c in o for c in "*?["):
                if fnmatch.fnmatch(rel, o):
                    return None
            elif rel == o or rel.startswith(o + "/"):
                return None
        return (f"{rel} is not one of the paths this assignment owns ({', '.join(self.owns)}). "
                f"Write your outputs there; use tmp/ for scratch files.")

    @staticmethod
    def _walk(base: Path):
        for d, dirs, files in os.walk(base):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for f in sorted(files):
                yield Path(d) / f

    # ------------------------------------------------------------------ dispatch
    def call(self, name: str, args: Any) -> ToolOutput:
        if name not in self.names:
            return ToolOutput(f"unknown tool {name!r}; available: {', '.join(self.names)}, Finish", True)
        if not isinstance(args, dict):
            return ToolOutput("tool arguments must be a JSON object", True)
        try:
            return getattr(self, f"_{name.lower()}")(args)
        except (ValueError, OSError, re.error) as e:
            return ToolOutput(f"{type(e).__name__}: {e}", True)

    # ------------------------------------------------------------------ tools
    def _read(self, a: dict) -> ToolOutput:
        p = self._path(a.get("file_path"))
        if p.is_dir():
            return ToolOutput(f"{self._rel(p)} is a directory; use Glob or Bash ls", True)
        if not p.is_file():
            return ToolOutput(f"file not found: {self._rel(p)}", True)
        if p.suffix.lower() in IMAGE_TYPES:
            data = p.read_bytes()
            if len(data) > MAX_IMAGE_BYTES:
                return ToolOutput(f"image is {len(data)} bytes (limit {MAX_IMAGE_BYTES}); downscale it with "
                                  f"Bash first", True)
            return ToolOutput(f"[image {self._rel(p)}, {len(data)} bytes]", image=(IMAGE_TYPES[p.suffix.lower()], data))
        raw = p.read_bytes()
        if b"\0" in raw[:8192]:
            return ToolOutput(f"{self._rel(p)} is a binary file ({len(raw)} bytes); inspect or convert it with "
                              f"Bash (for example pdftotext for a PDF)", True)
        lines = raw.decode("utf-8", "replace").splitlines()
        start = max(1, int(a.get("offset") or 1))
        limit = int(a.get("limit") or 2000)
        chunk = lines[start - 1:start - 1 + limit]
        text = "\n".join(chunk)
        note = ""
        if len(text) > MAX_READ_CHARS:
            text = text[:MAX_READ_CHARS]
            note = f"\n… [truncated at {MAX_READ_CHARS} characters; continue with offset/limit]"
        elif start - 1 + limit < len(lines):
            note = f"\n… [{len(lines)} lines in total; continue with offset={start + limit}]"
        return ToolOutput(text + note if (text or note) else "(empty file)")

    def _write(self, a: dict) -> ToolOutput:
        p = self._path(a.get("file_path"))
        if denied := self.write_denied(p):
            return ToolOutput(denied, True)
        content = a.get("content")
        if not isinstance(content, str):
            return ToolOutput("content must be a string", True)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return ToolOutput(f"wrote {self._rel(p)} ({len(content)} characters)")

    def _edit(self, a: dict) -> ToolOutput:
        p = self._path(a.get("file_path"))
        if denied := self.write_denied(p):
            return ToolOutput(denied, True)
        if not p.is_file():
            return ToolOutput(f"file not found: {self._rel(p)}", True)
        old, new = a.get("old_string"), a.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            return ToolOutput("old_string and new_string must be strings and old_string must not be empty", True)
        text = p.read_text(encoding="utf-8", errors="replace")
        n = text.count(old)
        if n == 0:
            return ToolOutput("old_string was not found in the file (it must match exactly, including "
                              "whitespace); Read the file again", True)
        if n > 1 and not a.get("replace_all"):
            return ToolOutput(f"old_string occurs {n} times; add surrounding text to make it unique or set "
                              f"replace_all", True)
        p.write_text(text.replace(old, new) if a.get("replace_all") else text.replace(old, new, 1), encoding="utf-8")
        return ToolOutput(f"edited {self._rel(p)} ({n if a.get('replace_all') else 1} replacement(s))")

    def _bash(self, a: dict) -> ToolOutput:
        cmd = a.get("command")
        if not isinstance(cmd, str) or not cmd.strip():
            return ToolOutput("command must be a non-empty string", True)
        timeout = min(3600, max(1, int(a.get("timeout") or 600)))
        proc = subprocess.Popen([bash_path(), "-c", cmd], cwd=self.cwd, env=shell_env(self.env), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=timeout)
            code: Any = proc.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL) if hasattr(os, "killpg") else proc.kill()
            except (ProcessLookupError, PermissionError):
                proc.kill()
            out, _ = proc.communicate()
            code = f"timed out after {timeout}s"
        text = _clip(out.decode("utf-8", "replace"), MAX_BASH_CHARS)
        return ToolOutput(f"{text}\n[exit {code}]".lstrip("\n"), is_error=code != 0)

    def _glob(self, a: dict) -> ToolOutput:
        base = self._path(a.get("path") or ".")
        pattern = a.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            return ToolOutput("pattern must be a non-empty string", True)
        found = []
        for p in base.glob(pattern):
            if any(part in SKIP_DIRS for part in p.relative_to(base).parts):
                continue
            found.append(self._rel(p) + ("/" if p.is_dir() else ""))
            if len(found) >= 500:
                break
        found.sort()
        return ToolOutput("\n".join(found) + ("\n… [first 500 matches]" if len(found) >= 500 else "")
                          if found else "no matches")

    def _grep(self, a: dict) -> ToolOutput:
        rx = re.compile(str(a.get("pattern") or ""))
        base = self._path(a.get("path") or ".")
        name_glob = a.get("glob")
        hits: list[str] = []
        for f in ([base] if base.is_file() else self._walk(base)):
            rel = self._rel(f)
            if name_glob and not (fnmatch.fnmatch(f.name, name_glob) or fnmatch.fnmatch(rel, name_glob)):
                continue
            try:
                if f.stat().st_size > 2_000_000:
                    continue
                raw = f.read_bytes()
            except OSError:
                continue
            if b"\0" in raw[:4096]:
                continue
            for i, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{rel}:{i}: {line.strip()[:300]}")
                    if len(hits) >= 200:
                        return ToolOutput("\n".join(hits) + "\n… [first 200 matches]")
        return ToolOutput("\n".join(hits) if hits else "no matches")

    def _webfetch(self, a: dict) -> ToolOutput:
        url = str(a.get("url") or "")
        if not re.match(r"https?://", url):
            return ToolOutput("url must start with http:// or https://", True)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (project2paper)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                ctype = resp.headers.get("Content-Type", "")
                raw = resp.read(5_000_000)
        except urllib.error.HTTPError as e:
            return ToolOutput(f"HTTP {e.code} fetching {url}", True)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            return ToolOutput(f"could not fetch {url}: {getattr(e, 'reason', e)}", True)
        if "pdf" in ctype or raw[:5] == b"%PDF-":
            return ToolOutput("that URL is a PDF; download it with Bash (curl -L -o tmp/file.pdf URL) and "
                              "convert it with pdftotext", True)
        text = raw.decode("utf-8", "replace")
        if "html" in ctype or "<html" in text[:2000].lower():
            text = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", text)
            text = re.sub(r"(?i)<(br|/p|/div|/h[1-6]|/li|/tr)\s*/?>", "\n", text)
            text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
            text = re.sub(r"[ \t\r\f\v]+", " ", text)
            text = re.sub(r"\n\s*\n\s*", "\n\n", text).strip()
        return ToolOutput(_clip(text, 40_000) or "(empty response)")

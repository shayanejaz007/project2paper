"""Model providers and credentials.

Each user brings their own access. Supported ways to connect:

  openrouter    "Connect account" in the browser (OAuth PKCE) or an API key; one account reaches
                Claude, GPT, Gemini and many others
  anthropic     API key from the Claude Console
  openai        API key
  google        Gemini API key (through Google's OpenAI-compatible endpoint)
  claude-code   the Claude Code login already on this machine (personal use; Anthropic does not
                allow third-party tools to offer Claude.ai login to their users)
  custom        any OpenAI-compatible or Anthropic-compatible endpoint (Ollama, vLLM, Groq, ...)

Keys are stored only on this machine in ~/.project2paper/credentials.json (mode 0600), or read from
environment variables / .env, which take precedence.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
import shutil
import secrets
import threading
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from .http import HttpError, request_json

BUILTIN: dict[str, dict[str, Any]] = {
    "openrouter": {"api": "openai", "base_url": "https://openrouter.ai/api/v1", "env": ["OPENROUTER_API_KEY"],
                   "label": "OpenRouter (connect account in browser; any model)",
                   "key_url": "https://openrouter.ai/keys"},
    "anthropic": {"api": "anthropic", "base_url": "https://api.anthropic.com", "env": ["ANTHROPIC_API_KEY"],
                  "label": "Anthropic API key (Claude)", "key_url": "https://platform.claude.com/settings/keys"},
    "openai": {"api": "openai", "base_url": "https://api.openai.com/v1", "env": ["OPENAI_API_KEY"],
               "label": "OpenAI API key", "key_url": "https://platform.openai.com/api-keys"},
    "google": {"api": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"], "label": "Google Gemini API key",
               "key_url": "https://aistudio.google.com/apikey"},
    "claude-code": {"api": "claude-code", "label": "Claude Code login on this machine (personal use)"},
}
OPENROUTER_AUTH_URL = "https://openrouter.ai/auth"


class AuthError(Exception):
    pass


@dataclass
class Provider:
    name: str
    api: str  # anthropic | openai | claude-code
    base_url: str = ""
    api_key: str = ""
    default_model: str = ""
    source: str = ""  # env:NAME | stored | local

    @property
    def masked_key(self) -> str:
        k = self.api_key
        return "" if not k else (k[:6] + "…" + k[-4:] if len(k) > 14 else "…" + k[-2:])


# ----------------------------------------------------------------------------- store
def home() -> Path:
    if os.environ.get("PROJECT2PAPER_HOME"):
        return Path(os.environ["PROJECT2PAPER_HOME"])
    new, old = Path.home() / ".project2paper", Path.home() / ".agentforge"
    if not new.exists() and old.is_dir():  # keep logins and settings made under the tool's earlier name
        try:
            shutil.copytree(old, new)
        except OSError:
            return old
    return new


def _store_path() -> Path:
    return home() / "credentials.json"


def load_store() -> dict[str, Any]:
    p = _store_path()
    if not p.is_file():
        return {"providers": {}, "default_provider": ""}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise AuthError(f"{p} is not valid JSON ({e}); fix or delete it and run `project2paper login` again")
    data.setdefault("providers", {})
    data.setdefault("default_provider", "")
    return data


def save_store(data: dict[str, Any]) -> None:
    p = _store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p.parent, 0o700)
    except OSError:
        pass
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, p)


def claude_code_available() -> bool:
    return importlib.util.find_spec("claude_agent_sdk") is not None


# ----------------------------------------------------------------------------- lookup
def _base_url(name: str, default: str) -> str:
    return (os.environ.get(f"PROJECT2PAPER_{name.upper().replace('-', '_')}_BASE_URL") or default).rstrip("/")


def get_provider(name: str, store: dict[str, Any] | None = None) -> Provider | None:
    """The provider if it is usable (has a key, or needs none), else None."""
    store = load_store() if store is None else store
    saved = store["providers"].get(name, {})
    if name in BUILTIN:
        spec = BUILTIN[name]
        if spec["api"] == "claude-code":
            if not claude_code_available():
                return None
            return Provider(name, "claude-code", default_model=saved.get("default_model", ""), source="local")
        for env in spec["env"]:
            if os.environ.get(env):
                return Provider(name, spec["api"], _base_url(name, spec["base_url"]), os.environ[env],
                                saved.get("default_model", ""), f"env:{env}")
        if saved.get("api_key"):
            return Provider(name, spec["api"], _base_url(name, spec["base_url"]), saved["api_key"],
                            saved.get("default_model", ""), "stored")
        return None
    if saved.get("base_url"):  # custom endpoint; key optional (local servers)
        return Provider(name, saved.get("api", "openai"), saved["base_url"].rstrip("/"), saved.get("api_key", ""),
                        saved.get("default_model", ""), "stored")
    return None


def known_names(store: dict[str, Any] | None = None) -> list[str]:
    store = load_store() if store is None else store
    return list(BUILTIN) + [n for n in store["providers"] if n not in BUILTIN]


def configured(store: dict[str, Any] | None = None) -> list[Provider]:
    store = load_store() if store is None else store
    return [p for n in known_names(store) if (p := get_provider(n, store))]


def default_provider(store: dict[str, Any] | None = None) -> Provider:
    """--provider / PROJECT2PAPER_PROVIDER, else the saved default, else the only usable one."""
    store = load_store() if store is None else store
    for name, why in ((os.environ.get("PROJECT2PAPER_PROVIDER", ""), "PROJECT2PAPER_PROVIDER / --provider"),
                      (store.get("default_provider", ""), "your saved default")):
        if name:
            p = get_provider(name, store)
            if p is None:
                raise AuthError(f"provider {name!r} ({why}) is not set up. Run `project2paper login {name}`.")
            return p
    usable = configured(store)
    keyed = [p for p in usable if p.api != "claude-code"]
    if len(keyed) == 1:
        return keyed[0]
    if not keyed and usable:
        return usable[0]  # only Claude Code is available
    if not usable:
        raise AuthError("no model provider is set up. Run `project2paper login` to connect one "
                        "(OpenRouter account, an API key, or your Claude Code login).")
    raise AuthError("several providers are set up (" + ", ".join(p.name for p in usable) +
                    "); choose one with `project2paper login --default NAME` or `--provider NAME`.")


def resolve_model(spec: str | None, store: dict[str, Any] | None = None) -> tuple[Provider, str]:
    """'provider:model', 'provider:', a bare model id, or empty -> (provider, model id)."""
    store = load_store() if store is None else store
    spec = (spec or "").strip()
    head, sep, tail = spec.partition(":")
    if sep and head in known_names(store):  # model ids may contain ':' themselves, so only known names split
        p = get_provider(head, store)
        if p is None:
            raise AuthError(f"model {spec!r} needs provider {head!r}, which is not set up. "
                            f"Run `project2paper login {head}`.")
        model = tail.strip() or p.default_model
    else:
        p = default_provider(store)
        model = spec or p.default_model
    if not model and p.api != "claude-code":
        raise AuthError(f"no model chosen for provider {p.name!r}. Set one with `project2paper login {p.name} "
                        f"--model ID`, or pass --set model=ID (see `project2paper models {p.name}`).")
    return p, model


# ----------------------------------------------------------------------------- models
def list_models(p: Provider) -> list[str]:
    if p.api == "claude-code":
        return []
    if p.api == "anthropic":
        data = request_json("GET", f"{p.base_url}/v1/models?limit=1000",
                            {"x-api-key": p.api_key, "anthropic-version": "2023-06-01"}, timeout=60, retries=2)
    else:
        headers = {"Authorization": f"Bearer {p.api_key}"} if p.api_key else {}
        data = request_json("GET", f"{p.base_url}/models", headers, timeout=60, retries=2)
    items = data.get("data", data) if isinstance(data, dict) else data
    ids = [str(m.get("id", "")).removeprefix("models/") for m in items or [] if isinstance(m, dict)]
    return sorted(i for i in ids if i)


def verify(p: Provider) -> list[str]:
    """Check the credential by listing models; raises AuthError with a plain message."""
    try:
        return list_models(p)
    except HttpError as e:
        if e.status in (401, 403):
            raise AuthError(f"{p.name} rejected the key ({e.message()})") from None
        raise AuthError(f"{p.name} answered with an error: {e}") from None
    except ConnectionError as e:
        raise AuthError(str(e)) from None


# ----------------------------------------------------------------------------- mutation
def save_provider(name: str, *, api_key: str | None = None, base_url: str | None = None, api: str | None = None,
                  default_model: str | None = None, make_default: bool = False) -> None:
    store = load_store()
    entry = store["providers"].setdefault(name, {})
    for k, v in (("api_key", api_key), ("base_url", base_url), ("api", api), ("default_model", default_model)):
        if v is not None:
            entry[k] = v
    if make_default or not store.get("default_provider"):
        store["default_provider"] = name
    save_store(store)


def remove_provider(name: str) -> bool:
    store = load_store()
    existed = store["providers"].pop(name, None) is not None
    if store.get("default_provider") == name:
        store["default_provider"] = ""
    save_store(store)
    return existed


def set_default(name: str) -> None:
    store = load_store()
    if get_provider(name, store) is None:
        raise AuthError(f"provider {name!r} is not set up. Run `project2paper login {name}` first.")
    store["default_provider"] = name
    save_store(store)


# ----------------------------------------------------------------------------- OpenRouter PKCE
def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def openrouter_auth_url(challenge: str, callback_url: str | None = None, state: str | None = None) -> str:
    q = {"code_challenge": challenge, "code_challenge_method": "S256", "key_label": "project2paper"}
    if callback_url:
        q["callback_url"] = callback_url
        if state:
            q["state"] = state
    return OPENROUTER_AUTH_URL + "?" + urllib.parse.urlencode(q)


def openrouter_exchange(code: str, verifier: str) -> str:
    base = _base_url("openrouter", BUILTIN["openrouter"]["base_url"])
    try:
        data = request_json("POST", f"{base}/auth/keys",
                            body={"code": code.strip(), "code_verifier": verifier, "code_challenge_method": "S256"},
                            timeout=60, retries=2)
    except HttpError as e:
        raise AuthError(f"OpenRouter did not accept the code ({e.message()}). Codes are single-use and "
                        f"expire after 10 minutes; run `project2paper login openrouter` again.") from None
    key = data.get("key") if isinstance(data, dict) else None
    if not key:
        raise AuthError("OpenRouter returned no key; run `project2paper login openrouter` again.")
    return key


class _Callback(BaseHTTPRequestHandler):
    result: dict[str, str] = {}
    done: threading.Event

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        if url.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return
        q = urllib.parse.parse_qs(url.query)
        type(self).result = {k: v[0] for k, v in q.items()}
        ok = "code" in q
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        msg = ("Connected. You can close this tab and return to the terminal." if ok
               else "Not connected: no authorization code was received. Return to the terminal.")
        self.wfile.write(f"<!doctype html><title>project2paper</title><body style='font:16px system-ui;margin:3rem'>"
                         f"<h2>project2paper</h2><p>{msg}</p></body>".encode())
        type(self).done.set()

    def log_message(self, *a):  # silence
        pass


def openrouter_browser_login(open_url, timeout: float = 300, announce=print) -> str:
    """Local-callback PKCE flow. ``open_url(url) -> bool`` opens the browser. Returns the API key."""
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    handler = type("Handler", (_Callback,), {"result": {}, "done": threading.Event()})
    server = HTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = openrouter_auth_url(challenge, f"http://localhost:{port}/callback", state)
        opened = open_url(url)
        announce(("Your browser should open now. " if opened else "") +
                 f"If it does not, open this link to connect your OpenRouter account:\n\n  {url}\n")
        if not handler.done.wait(timeout):
            raise AuthError("timed out waiting for OpenRouter. Run `project2paper login openrouter --no-browser` "
                            "to paste the code by hand instead.")
        res = handler.result
        if "code" not in res:
            raise AuthError("OpenRouter did not return a code (access was denied or cancelled).")
        if res.get("state") != state:
            raise AuthError("OpenRouter returned an unexpected state value; login cancelled for safety.")
        return openrouter_exchange(res["code"], verifier)
    finally:
        server.shutdown()
        server.server_close()


def openrouter_headless_start() -> tuple[str, str]:
    """No-callback flow: returns (url, verifier); the user pastes the code shown on the page."""
    verifier, challenge = pkce_pair()
    return openrouter_auth_url(challenge), verifier

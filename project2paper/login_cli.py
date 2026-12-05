"""`project2paper login | logout | auth | models`: connect model providers from the terminal."""
from __future__ import annotations

import getpass
import os
import sys
import webbrowser

from . import auth
from .auth import AuthError, BUILTIN, Provider


def _interactive() -> bool:
    return sys.stdin.isatty()


def _ask(prompt: str, default: str = "") -> str:
    try:
        ans = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit("cancelled")
    return ans or default


def _open_browser(url: str) -> bool:
    if os.environ.get("PROJECT2PAPER_NO_BROWSER"):
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001 - no usable browser is not an error
        return False


def _choose_model(p: Provider, models: list[str], requested: str | None) -> str | None:
    """Return the default model id to save, or None to leave it unchanged."""
    if requested:
        if models and requested not in models:
            close = [m for m in models if requested.lower() in m.lower()][:8]
            hint = f" Similar ids: {', '.join(close)}." if close else f" See `project2paper models {p.name}`."
            raise SystemExit(f"{p.name} does not list a model called {requested!r}.{hint}")
        return requested
    if not _interactive() or not models:
        return None
    current = p.default_model
    print(f"\n{len(models)} models are available. Pick the default model agents will use on {p.name}.")
    while True:
        ans = _ask(f"Type part of a model name to search{f' (Enter keeps {current})' if current else ' (Enter to skip)'}: ")
        if not ans:
            return None
        if ans in models:
            return ans
        hits = [m for m in models if ans.lower() in m.lower()]
        if len(hits) == 1:
            return hits[0]
        if not hits:
            print("  no model id contains that text")
            continue
        for i, m in enumerate(hits[:25], 1):
            print(f"  {i:>2}. {m}")
        if len(hits) > 25:
            print(f"  … {len(hits) - 25} more; type more of the name")
        pick = _ask("Number or exact id (Enter to search again): ")
        if pick.isdigit() and 1 <= int(pick) <= min(len(hits), 25):
            return hits[int(pick) - 1]
        if pick in models:
            return pick


def _finish(name: str, args, *, api_key: str | None = None, base_url: str | None = None,
            api: str | None = None) -> None:
    """Verify the credential, choose a default model, and save."""
    spec = BUILTIN.get(name, {})
    probe = Provider(name, api or spec.get("api", "openai"),
                     (base_url or auth._base_url(name, spec.get("base_url", ""))).rstrip("/"), api_key or "")
    existing = auth.get_provider(name)
    if existing:
        probe.default_model = existing.default_model
    models: list[str] = []
    try:
        models = auth.verify(probe)
        print(f"✓ {name}: credential works ({len(models)} models available)")
    except AuthError as e:
        if not getattr(args, "skip_verify", False):
            raise SystemExit(f"✗ {e}\nNothing was saved. (Use --skip-verify to save without checking.)")
        print(f"! could not verify ({e}); saving anyway because of --skip-verify")
    model = _choose_model(probe, models, getattr(args, "model", None))
    auth.save_provider(name, api_key=api_key, base_url=base_url, api=api, default_model=model,
                       make_default=bool(getattr(args, "default", False)))
    store = auth.load_store()
    saved = auth.get_provider(name, store)
    print(f"Saved to {auth.home() / 'credentials.json'} (readable only by you).")
    if saved and not saved.default_model:
        print(f"No default model is set for {name}: pass --set model=ID on runs, or "
              f"`project2paper login {name} --model ID` (list them with `project2paper models {name}`).")
    if store.get("default_provider") == name:
        print(f"{name} is the default provider" + (f" with model {saved.default_model}." if saved and saved.default_model else "."))
    else:
        print(f"Default provider is still {store.get('default_provider')}; switch with "
              f"`project2paper login --default {name}`.")


def _read_key(name: str, args) -> str:
    if getattr(args, "key", None):
        return args.key.strip()
    if getattr(args, "key_stdin", False):
        key = sys.stdin.readline().strip()
        if not key:
            raise SystemExit("no key received on standard input")
        return key
    for env in BUILTIN.get(name, {}).get("env", []):
        if os.environ.get(env):
            if not _interactive() or _ask(f"Found {env} in your environment. Save it for project2paper? [Y/n] ",
                                          "y").lower().startswith("y"):
                return os.environ[env]
    if not _interactive():
        raise SystemExit(f"no key given: pass --key-stdin (and pipe the key), or set "
                         f"{' / '.join(BUILTIN.get(name, {}).get('env', ['the provider key']))}")
    url = BUILTIN.get(name, {}).get("key_url")
    if url:
        print(f"Create or copy a key at {url}")
    key = getpass.getpass(f"Paste your {name} API key (input is hidden): ").strip()
    if not key:
        raise SystemExit("no key entered")
    return key


def login_openrouter(args) -> None:
    if getattr(args, "key", None) or getattr(args, "key_stdin", False):
        return _finish("openrouter", args, api_key=_read_key("openrouter", args))
    try:
        if getattr(args, "no_browser", False) or not _interactive():
            url, verifier = auth.openrouter_headless_start()
            print("Open this link, sign in to OpenRouter and approve access:\n\n  " + url +
                  "\n\nOpenRouter then shows a code.")
            code = _ask("Paste the code here: ")
            if not code:
                raise SystemExit("no code entered")
            key = auth.openrouter_exchange(code, verifier)
        else:
            try:
                key = auth.openrouter_browser_login(_open_browser)
            except OSError as e:
                raise SystemExit(f"could not start the local callback ({e}); "
                                 f"run `project2paper login openrouter --no-browser`")
    except AuthError as e:
        raise SystemExit(f"✗ {e}")
    _finish("openrouter", args, api_key=key)


def login_claude_code(args) -> None:
    if not auth.claude_code_available():
        raise SystemExit("The Claude Code backend is not installed. Install it with:\n"
                         "  pip install claude-agent-sdk\nthen run `project2paper login claude-code` again.")
    auth.save_provider("claude-code", default_model=getattr(args, "model", None),
                       make_default=bool(getattr(args, "default", False)))
    print("Claude Code is set as a provider. It uses the Claude sign-in already on this machine:\n"
          "  • sign in once by running `claude` and following /login, or set ANTHROPIC_API_KEY\n"
          "  • this is for your own use on your own machine; to let other people run project2paper,\n"
          "    have them connect their own provider with `project2paper login`\n"
          "Check it with `project2paper doctor --live`.")


def login_custom(args) -> None:
    name = getattr(args, "name", None) or (_ask("Short name for this endpoint (e.g. ollama): ") if _interactive() else "")
    if not name or name in BUILTIN or ":" in name or " " in name:
        raise SystemExit("give the endpoint a short name without spaces or ':' that is not a built-in provider "
                         "(--name NAME)")
    base = getattr(args, "base_url", None) or (_ask("Base URL (e.g. http://localhost:11434/v1): ") if _interactive() else "")
    if not base.startswith(("http://", "https://")):
        raise SystemExit("a base URL starting with http:// or https:// is required (--base-url URL)")
    key = ""
    if getattr(args, "key", None) or getattr(args, "key_stdin", False):
        key = _read_key(name, args)
    elif _interactive():
        key = getpass.getpass("API key (hidden; Enter if the endpoint needs none): ").strip()
    _finish(name, args, api_key=key, base_url=base.rstrip("/"), api=getattr(args, "api", None) or "openai")


def cmd_login(args) -> None:
    if getattr(args, "default", None) and not args.provider and isinstance(args.default, str):
        try:
            auth.set_default(args.default)
        except AuthError as e:
            raise SystemExit(str(e))
        print(f"Default provider is now {args.default}.")
        return
    name = args.provider
    if not name:
        if not _interactive():
            raise SystemExit("say which provider: project2paper login openrouter|anthropic|openai|google|"
                             "claude-code|custom")
        options = [*BUILTIN, "custom"]
        print("How do you want to connect a model?\n")
        for i, n in enumerate(options, 1):
            label = BUILTIN[n]["label"] if n in BUILTIN else "Custom endpoint (Ollama, vLLM, Groq, any OpenAI-compatible API)"
            print(f"  {i}. {label}")
        pick = _ask("\nChoose 1-%d: " % len(options))
        if not pick.isdigit() or not 1 <= int(pick) <= len(options):
            raise SystemExit("cancelled")
        name = options[int(pick) - 1]
    args.default = bool(args.default)
    existing = auth.get_provider(name) if name != "custom" else None
    if (existing and existing.api != "claude-code" and getattr(args, "model", None)
            and not (getattr(args, "key", None) or getattr(args, "key_stdin", False))):
        try:  # already connected: just change the default model (and optionally the default provider)
            model = _choose_model(existing, auth.verify(existing), args.model)
        except AuthError as e:
            raise SystemExit(f"✗ {e}")
        auth.save_provider(name, default_model=model, make_default=args.default)
        print(f"Default model for {name} is now {model}.")
        return
    if name == "openrouter":
        login_openrouter(args)
    elif name == "claude-code":
        login_claude_code(args)
    elif name == "custom":
        login_custom(args)
    elif name in BUILTIN:
        _finish(name, args, api_key=_read_key(name, args))
    else:
        existing = auth.get_provider(name)
        if existing is None:
            raise SystemExit(f"unknown provider {name!r}. Built in: {', '.join(BUILTIN)}; or `project2paper login "
                             f"custom --name {name} --base-url URL`.")
        args.name, args.base_url = name, getattr(args, "base_url", None) or existing.base_url
        login_custom(args)


def cmd_logout(args) -> None:
    names = [n for n in auth.load_store()["providers"]] if args.all else [args.provider]
    if not names or names == [None]:
        raise SystemExit("say which provider to remove, or use --all")
    for n in names:
        removed = auth.remove_provider(n)
        print(f"{'Removed' if removed else 'Nothing stored for'} {n}.")
        for env in BUILTIN.get(n, {}).get("env", []):
            if os.environ.get(env):
                print(f"  note: {env} is still set in your environment or .env, so {n} remains usable.")


def cmd_auth(args) -> None:
    store = auth.load_store()
    usable = auth.configured(store)
    if not usable:
        print("No model provider is set up. Run `project2paper login`.")
        return
    try:
        default = auth.default_provider(store).name
    except AuthError:
        default = ""
    print(f"Credentials file: {auth.home() / 'credentials.json'}\n")
    for p in usable:
        key = p.masked_key or ("no key" if p.api != "claude-code" else "Claude Code sign-in")
        where = {"stored": "saved by login", "local": "this machine"}.get(p.source, p.source)
        print(f"  {'*' if p.name == default else ' '} {p.name:13} {key:16} {where:22} "
              f"default model: {p.default_model or '-'}")
    print("\n  * = default provider" if default else
          "\nNo default provider: several are set up. Choose with `project2paper login --default NAME`.")


def cmd_models(args) -> None:
    try:
        p = auth.get_provider(args.provider) if args.provider else auth.default_provider()
        if p is None:
            raise AuthError(f"provider {args.provider!r} is not set up. Run `project2paper login {args.provider}`.")
        if p.api == "claude-code":
            print("Claude Code chooses its own default model; pass a Claude model id with --set model=ID if "
                  "you want a specific one.")
            return
        models = auth.verify(p)
    except AuthError as e:
        raise SystemExit(str(e))
    hits = [m for m in models if not args.filter or args.filter.lower() in m.lower()]
    for m in hits:
        print(("* " if m == p.default_model else "  ") + m)
    print(f"\n{len(hits)} of {len(models)} models on {p.name}. Use one with --set model={p.name}:ID "
          f"or make it the default: project2paper login {p.name} --model ID")

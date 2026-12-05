"""Model prices, for cost estimates and spending caps.

Prices are never hard-coded. They come from, in order:
  1. your own entries in ~/.project2paper/prices.json   (`project2paper prices --set SPEC IN OUT`)
  2. OpenRouter's public model list (list prices per token), cached for a week

OpenRouter and Claude Code report what a call actually cost, and that figure is used when present.
For other providers the cost is estimated as tokens x list price, with cached input discounted.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

from . import auth
from .http import HttpError, request_json

CATALOG_TTL = 7 * 24 * 3600
FAMILY = {"anthropic": "anthropic", "claude-code": "anthropic", "openai": "openai", "google": "google"}
_memo: dict[str, Any] = {}


@dataclass
class Price:
    input: float  # USD per token
    output: float
    cache_read: float
    cache_write: float
    source: str

    def cost(self, fresh_in: int, cache_read: int, cache_write: int, out: int) -> float:
        return (fresh_in * self.input + cache_read * self.cache_read + cache_write * self.cache_write
                + out * self.output)

    def describe(self) -> str:
        return f"${self.input * 1e6:.2f} in / ${self.output * 1e6:.2f} out per million tokens ({self.source})"


def _norm(model: str) -> str:
    m = model.lower().split("/")[-1]
    m = re.sub(r"[-_@]?(20\d{6}|latest)$", "", m)  # dated snapshots share the family price
    return re.sub(r"[^a-z0-9]", "", m)


def _user_prices() -> dict[str, dict]:
    p = auth.home() / "prices.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except ValueError:
        return {}


def set_user_price(spec: str, per_million_in: float, per_million_out: float) -> None:
    data = _user_prices()
    data[spec] = {"input_per_million": per_million_in, "output_per_million": per_million_out}
    p = auth.home() / "prices.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _memo.clear()


def catalog(refresh: bool = False) -> dict[str, dict]:
    """OpenRouter's public list: {model id: pricing}. Empty when it cannot be reached and nothing is cached."""
    if "catalog" in _memo and not refresh:
        return _memo["catalog"]
    path = auth.home() / "price_catalog.json"
    cached: dict[str, Any] = {}
    try:
        cached = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        cached = {}
    fresh = cached.get("fetched_at", 0) > time.time() - CATALOG_TTL
    if (not fresh or refresh) and not os.environ.get("PROJECT2PAPER_OFFLINE_PRICES"):
        base = auth._base_url("openrouter", auth.BUILTIN["openrouter"]["base_url"])
        try:
            data = request_json("GET", f"{base}/models", timeout=8, retries=0)
            models = {m["id"]: m.get("pricing") or {} for m in data.get("data", []) if isinstance(m, dict) and m.get("id")}
            if models:
                cached = {"fetched_at": time.time(), "models": models}
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(cached), encoding="utf-8")
        except (HttpError, ConnectionError, OSError, ValueError, KeyError, TypeError):
            pass  # offline or blocked: fall back to whatever is cached
    _memo["catalog"] = cached.get("models", {})
    return _memo["catalog"]


def _num(v: Any) -> float | None:
    try:
        f = float(v)
        return f if f >= 0 else None
    except (TypeError, ValueError):
        return None


def _from_catalog(entry: dict, family: str, source: str) -> Price | None:
    pin, pout = _num(entry.get("prompt")), _num(entry.get("completion"))
    if pin is None or pout is None or (pin == 0 and pout == 0):
        return None
    read = _num(entry.get("input_cache_read"))
    write = _num(entry.get("input_cache_write"))
    return Price(pin, pout, read if read is not None else pin * (0.1 if family == "anthropic" else 0.5),
                 write if write is not None else pin * (1.25 if family == "anthropic" else 1.0), source)


def lookup(provider: str, model: str) -> Price | None:
    """List price for a model, or None when it is not known."""
    key = f"{provider}:{model}"
    if key in _memo:
        return _memo[key]
    price: Price | None = None
    user = _user_prices().get(key)
    family = FAMILY.get(provider, "") or ("anthropic" if model.startswith("anthropic/") else "")
    if user and _num(user.get("input_per_million")) is not None and _num(user.get("output_per_million")) is not None:
        pin, pout = float(user["input_per_million"]) / 1e6, float(user["output_per_million"]) / 1e6
        price = Price(pin, pout, pin * (0.1 if family == "anthropic" else 0.5),
                      pin * (1.25 if family == "anthropic" else 1.0), "your prices.json")
    elif model:
        cat = catalog()
        if provider == "openrouter" and model in cat:
            price = _from_catalog(cat[model], "anthropic" if model.startswith("anthropic/") else "", "OpenRouter list price")
        else:
            want = _norm(model)
            hits = [(i, e) for i, e in cat.items() if _norm(i) == want and ":" not in i
                    and (not family or i.startswith(family + "/"))]
            if len({i.split("/")[0] for i, _ in hits}) == 1:  # unambiguous
                price = _from_catalog(hits[0][1], family or ("anthropic" if hits[0][0].startswith("anthropic/") else ""),
                                      f"list price of {hits[0][0]}")
    _memo[key] = price
    return price


def reset() -> None:
    _memo.clear()

#!/usr/bin/env python3
"""Deterministic helper for the project2paper workflow (standard library only).

Agents call it through Bash; the coordinator calls it as checks and gates. It is the part of
the workflow that does not trust a language model:

  intake            copy the project and source material into the run folder
  lit-search        search OpenAlex and arXiv, and register every result with a stable citation key
  lit-expand        follow the citation graph from a registered paper (what it cites / what cites it)
  lit-add           register one paper by DOI or arXiv id
  lit-list          list registered papers
  lit-check         a topic's selected papers must all be registered
  lit-merge         build literature/library.json and paper/refs.bib from the selections
  brief-check, plan-check, run-check, evidence-check     validate agent-written JSON
  section-check     LaTeX lint, placeholder scan, length, citations and figures for one section
  cite-check        every citation in every section resolves to the library
  numbers           every decimal/percentage in the paper must trace to recorded evidence
  revision-plan     merge the fact check and the peer review into per-section work lists
  assemble          write paper/main.tex, lint it, and build the PDF when LaTeX is installed
  report            write reports/paper-report.md and dist/<name>-paper.zip

Run it from the run folder. Workflow variables arrive as P2P_<name> environment variables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
SECTIONS = ["introduction", "related_work", "method", "experiments", "discussion", "conclusion"]
ALL_SECTIONS = ["abstract", *SECTIONS]
MIN_WORDS = {"abstract": 80, "introduction": 250, "related_work": 200, "method": 250, "experiments": 150,
             "discussion": 120, "conclusion": 60}
MAX_WORDS = {"abstract": 300}
IGNORE_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".tox",
               ".idea", ".project2paper"}
MAX_COPY_BYTES = 25_000_000
SAFE_PUNCT = set("‘’“”–—…")
STOPWORDS = {"a", "an", "the", "on", "of", "for", "in", "to", "and", "with", "towards", "toward", "from", "by",
             "at", "is", "are", "via", "using", "as"}


def E(name: str, default: str = "") -> str:  # noqa: N802
    return os.environ.get(f"P2P_{name}", default)


def die(msg: str, code: int = 1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def read_json(path: str | Path, default=None):
    p = ROOT / path
    if not p.is_file():
        if default is not None:
            return default
        die(f"missing file: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        die(f"{path} is not valid JSON: {e}")


def write_json(path: str | Path, data) -> None:
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


# =============================================================================== intake
def copy_tree(src: Path, dest: Path) -> tuple[int, list[str]]:
    copied, skipped = 0, []
    run_root = ROOT.resolve()
    for d, dirs, files in os.walk(src):
        here = Path(d)
        dirs[:] = [x for x in dirs if x not in IGNORE_DIRS and not (here / x).is_symlink()
                   and (here / x).resolve() != run_root and run_root not in (here / x).resolve().parents]
        for f in files:
            p = here / f
            rel = p.relative_to(src)
            if p.is_symlink() or not p.is_file():
                continue
            if p.stat().st_size > MAX_COPY_BYTES:
                skipped.append(f"{rel.as_posix()} ({p.stat().st_size // 1_000_000} MB)")
                continue
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
            copied += 1
    return copied, skipped


def _local(path: str) -> Path:
    p = Path(os.path.expanduser(path))
    return p if p.is_absolute() else Path(E("invocation_dir") or ".") / p


def cmd_intake(a) -> None:
    for d in ("brief", "literature/found", "literature/selected", "literature/notes", "experiments/runs",
              "paper/sections", "paper/figures", "review/revisions", "reports", "sources", "tmp"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    manifest = read_json("sources/manifest.json", default={})
    origin = E("project")
    dest = ROOT / "project"
    if not origin:
        die("no project given: --set project=<folder or git URL>")
    if not dest.exists():
        if re.match(r"(https?://|git@|ssh://)", origin):
            proc = subprocess.run(["git", "clone", "--depth", "1", origin, str(dest)], capture_output=True, text=True)
            if proc.returncode != 0:
                die(f"could not clone {origin}: {proc.stderr.strip()[-400:]}")
            manifest["project"] = {"origin": origin, "kind": "git"}
        else:
            src = _local(origin)
            if not src.is_dir():
                die(f"project folder not found: {src}")
            copied, skipped = copy_tree(src, dest)
            if not copied:
                die(f"project folder {src} has no files to work from")
            manifest["project"] = {"origin": str(src.resolve()), "kind": "folder", "files": copied,
                                   "skipped_large_files": skipped}
    skills, tools = manifest.setdefault("paper_skills", []), manifest.setdefault("tool_projects", [])
    for raw in [s.strip() for s in re.split(r"[,\n]", E("sources")) if s.strip()]:
        p = _local(raw)
        if not p.exists():
            die(f"source not found: {p}")
        found = False
        for skill in [p, *p.glob("skill-work/dist/*-paper"), *p.glob("dist/*-paper"), *p.glob("dist/*-agent/skill/*")]:
            if (skill / "SKILL.md").is_file():
                out = ROOT / "sources/skills" / skill.name
                if not out.exists():
                    shutil.copytree(skill, out)
                if out.relative_to(ROOT).as_posix() not in skills:
                    skills.append(out.relative_to(ROOT).as_posix())
                found = True
        for proj in [p, p / "mcp-work"]:
            servers = sorted((proj / "src").glob("*_mcp.py")) if (proj / "src").is_dir() else []
            if servers:
                pythons = sorted(proj.glob("*-env/bin/python")) + sorted(proj.glob("*-env/Scripts/python.exe"))
                entry = {"path": str(proj.resolve()), "server": str(servers[0].resolve()),
                         "python": str(pythons[0].resolve()) if pythons else "",
                         "tools": read_json(proj / "reports/expected-mcp-tools.json", default=[])
                         if (proj / "reports/expected-mcp-tools.json").is_file() else []}
                if entry["path"] not in [t["path"] for t in tools]:
                    tools.append(entry)
                found = True
        if not found:
            die(f"{p} is neither a paper skill (SKILL.md) nor a Paper2MCP project (src/*_mcp.py)")
    if E("results_dir") and not (ROOT / "sources/results").exists():
        src = _local(E("results_dir"))
        if not src.is_dir():
            die(f"results folder not found: {src}")
        copy_tree(src, ROOT / "sources/results")
        manifest["results"] = "sources/results"
    if E("bib") and not manifest.get("bib"):
        src = _local(E("bib"))
        if not src.is_file():
            die(f"bib file not found: {src}")
        keys = import_bib(src.read_text(encoding="utf-8", errors="replace"))
        manifest["bib"] = {"origin": str(src.resolve()), "entries": len(keys)}
    write_json("sources/manifest.json", manifest)
    print(f"project ready in project/ ({manifest['project'].get('files', 'cloned')} files); "
          f"{len(skills)} paper skill(s), {len(tools)} tool project(s), "
          f"{manifest.get('bib', {}).get('entries', 0)} reference(s) from your .bib")


# =============================================================================== literature registry
REGISTRY = "literature/registry.json"


class Lock:
    """Cross-process lock so parallel researchers can register papers safely."""

    def __init__(self, path: Path, timeout: float = 60):
        self.path, self.timeout = path, timeout

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        start = time.time()
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 120:
                        self.path.unlink(missing_ok=True)  # stale lock from a killed process
                        continue
                except FileNotFoundError:
                    continue
                if time.time() - start > self.timeout:
                    die(f"could not lock {self.path}")
                time.sleep(0.05)

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", ascii_fold(title).lower())


def identities(rec: dict) -> list[str]:
    ids = []
    if rec.get("doi"):
        ids.append("doi:" + rec["doi"].lower())
    if rec.get("arxiv_id"):
        ids.append("arxiv:" + re.sub(r"v\d+$", "", rec["arxiv_id"].lower()))
    nt = norm_title(rec.get("title", ""))
    if len(nt) >= 20:
        ids.append("title:" + nt)
    return ids


def make_key(rec: dict, taken: set[str]) -> str:
    last = ""
    if rec.get("authors"):
        first = rec["authors"][0]
        last = first.split(",")[0] if "," in first else first.split()[-1] if first.split() else ""
    last = re.sub(r"[^a-z]", "", ascii_fold(last).lower())
    words = [w for w in re.findall(r"[a-z0-9]+", ascii_fold(rec.get("title", "")).lower()) if w not in STOPWORDS]
    base = f"{last or 'anon'}{rec.get('year') or 'nd'}{words[0] if words else ''}"
    key, n = base, 1
    while key in taken:
        n += 1
        key = base + "abcdefghijklmnopqrstuvwxyz"[(n - 1) % 26] + ("" if n <= 26 else str(n // 26))
    return key


def load_registry() -> dict:
    return read_json(REGISTRY, default={"records": {}, "ids": {}})


def register(reg: dict, rec: dict, key: str | None = None) -> str:
    """Add or merge a record; returns its citation key. Caller holds the lock."""
    for ident in identities(rec):
        if ident in reg["ids"]:
            existing = reg["records"][reg["ids"][ident]]
            for k, v in rec.items():  # fill gaps (e.g. abstract from a second source), never overwrite
                if v and not existing.get(k):
                    existing[k] = v
            for i in identities(existing):
                reg["ids"].setdefault(i, existing["key"])
            return existing["key"]
    key = key if key and key not in reg["records"] else make_key(rec, set(reg["records"]))
    rec["key"] = key
    reg["records"][key] = rec
    for ident in identities(rec):
        reg["ids"][ident] = key
    return key


def register_all(recs: list[dict], topic: str | None = None) -> list[str]:
    with Lock(ROOT / "literature/.registry.lock"):
        reg = load_registry()
        keys = [register(reg, dict(r), r.get("key")) for r in recs]
        write_json(REGISTRY, reg)
        if topic:
            found = read_json(f"literature/found/{topic}.json", default={"keys": []})
            found["keys"] = list(dict.fromkeys([*found["keys"], *keys]))
            write_json(f"literature/found/{topic}.json", found)
    return keys


def import_bib(text: str) -> list[str]:
    """Register the user's own BibTeX entries verbatim (trusted; always available to cite)."""
    recs = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        if m.group(1).lower() in ("comment", "string", "preamble"):
            continue
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        raw = text[m.start():i]

        def field(name: str) -> str:
            fm = re.search(rf"\b{name}\s*=\s*(\{{(?:[^{{}}]|\{{[^{{}}]*\}})*\}}|\"[^\"]*\"|\d+)", raw, re.I | re.S)
            return re.sub(r"\s+", " ", fm.group(1).strip("{}\"")).replace("{", "").replace("}", "") if fm else ""

        year = re.search(r"\d{4}", field("year"))
        recs.append({"key": m.group(2), "title": field("title"), "year": int(year.group()) if year else None,
                     "authors": [x.strip() for x in re.split(r"\s+and\s+", field("author")) if x.strip()],
                     "venue": field("journal") or field("booktitle"), "doi": field("doi").lower(),
                     "abstract": field("abstract"), "source": "user-bib", "raw_bibtex": raw, "always_include": True})
    return register_all(recs)


# ------------------------------------------------------------------------------- search sources
def _get(url: str) -> bytes:
    mail = os.environ.get("OPENALEX_MAILTO") or E("contact_email")
    ua = "project2paper-project2paper/0.3" + (f" (mailto:{mail})" if mail else "")
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise ConnectionError(f"{urllib.parse.urlparse(url).netloc}: {getattr(last, 'reason', last)}")


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def parse_openalex(data: dict) -> list[dict]:
    out = []
    for w in data.get("results", [data] if data.get("id") and "results" not in data else []):
        title = _clean(w.get("title") or w.get("display_name"))
        if not title:
            continue
        doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
        m = re.search(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})", doi)
        loc = w.get("primary_location") or {}
        inv = w.get("abstract_inverted_index") or {}
        words = sorted((pos, word) for word, poss in inv.items() for pos in poss)
        out.append({
            "title": title, "year": w.get("publication_year"),
            "authors": [a["author"]["display_name"] for a in w.get("authorships") or []
                        if (a.get("author") or {}).get("display_name")],
            "venue": _clean((loc.get("source") or {}).get("display_name")), "doi": doi,
            "arxiv_id": m.group(1) if m else "",
            "url": loc.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else w.get("id", "")),
            "abstract": _clean(" ".join(word for _, word in words)), "cited_by": w.get("cited_by_count"),
            "source": "openalex", "openalex_id": w.get("id", "")})
    return out


def parse_arxiv(xml_bytes: bytes) -> list[dict]:
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    out = []
    for e in ET.fromstring(xml_bytes).findall("a:entry", ns):
        ident = (e.findtext("a:id", "", ns) or "").rsplit("/abs/", 1)[-1]
        title = _clean(e.findtext("a:title", "", ns))
        if not title or not ident:
            continue
        out.append({
            "title": title, "year": int((e.findtext("a:published", "", ns) or "0000")[:4]) or None,
            "authors": [_clean(x.findtext("a:name", "", ns)) for x in e.findall("a:author", ns)],
            "venue": _clean(e.findtext("x:journal_ref", "", ns)) or "arXiv preprint",
            "doi": (e.findtext("x:doi", "", ns) or "").lower(), "arxiv_id": re.sub(r"v\d+$", "", ident),
            "url": f"https://arxiv.org/abs/{re.sub(r'v[0-9]+$', '', ident)}",
            "abstract": _clean(e.findtext("a:summary", "", ns)), "cited_by": None, "source": "arxiv"})
    return out


def search_sources(query: str, limit: int, year_from: int | None, sort: str = "relevance") -> tuple[list[dict], list[str]]:
    recs, errors = [], []
    q = urllib.parse.quote(query)
    flt = f"&filter=from_publication_date:{year_from}-01-01" if year_from else ""
    order = "&sort=cited_by_count:desc" if sort == "cited" else ""
    try:
        recs += parse_openalex(json.loads(_get(f"https://api.openalex.org/works?search={q}&per-page={limit}{flt}{order}")))
    except (ConnectionError, ValueError) as e:
        errors.append(f"OpenAlex: {e}")
    try:
        got = parse_arxiv(_get(f"https://export.arxiv.org/api/query?search_query=all:{q}&start=0"
                               f"&max_results={limit}&sortBy=relevance"))
        recs += [r for r in got if not year_from or (r["year"] or 0) >= year_from]
    except (ConnectionError, ET.ParseError) as e:
        errors.append(f"arXiv: {e}")
    return recs, errors


def show(rec: dict) -> str:
    authors = rec.get("authors") or []
    who = (authors[0] + (" et al." if len(authors) > 1 else "")) if authors else "unknown authors"
    cites = f" — cited {rec['cited_by']}" if rec.get("cited_by") is not None else ""
    abstract = rec.get("abstract") or "(no abstract available)"
    return (f"[{rec['key']}] {rec.get('title')} ({rec.get('year') or 'n.d.'}) — {who} — "
            f"{rec.get('venue') or 'no venue'}{cites}\n    {abstract[:500]}")


def _search_allowed() -> None:
    if E("lit_search", "on").lower() in ("off", "false", "no", "0"):
        die("Online literature search is turned off for this run (lit_search=off); that is the user's choice, "
            "not an error. Select from the papers already registered (run `lit-list`), however few, and "
            "finish normally.", 2)


def cmd_lit_search(a) -> None:
    _search_allowed()
    recs, errors = search_sources(a.query, a.limit, a.year_from, a.sort)
    for e in errors:
        print(f"warning: {e}", file=sys.stderr)
    if not recs and errors:
        die("Literature search is unavailable (network). Report this as a blocker; do not cite from memory.", 2)
    keys = register_all(recs, a.topic)
    reg = load_registry()
    seen = set()
    for k in keys:
        if k not in seen:
            seen.add(k)
            print(show(reg["records"][k]))
    print(f"\n{len(seen)} paper(s) registered for topic '{a.topic}'. Cite them by the key in [brackets].")


def cmd_lit_expand(a) -> None:
    """Follow the citation graph from a registered paper: what it cites, or what cites it."""
    _search_allowed()
    reg = load_registry()
    rec = reg["records"].get(a.key)
    if not rec:
        die(f"{a.key!r} is not a registered paper; use a key printed by lit-search or lit-list")
    try:
        oid = (rec.get("openalex_id") or "").rsplit("/", 1)[-1]
        if not oid:  # found through arXiv or a .bib entry: resolve it at OpenAlex first
            ident = (f"doi:{rec['doi']}" if rec.get("doi") else
                     f"doi:10.48550/arxiv.{rec['arxiv_id']}" if rec.get("arxiv_id") else "")
            if not ident:
                die(f"{a.key} has no DOI or arXiv id, so its citation graph cannot be looked up; search by topic instead")
            oid = (json.loads(_get(f"https://api.openalex.org/works/{urllib.parse.quote(ident, safe=':/')}")).get("id") or "").rsplit("/", 1)[-1]
            if not oid:
                die(f"OpenAlex has no record of {a.key}; search by topic instead")
        flt = "cited_by" if a.direction == "references" else "cites"
        data = json.loads(_get(f"https://api.openalex.org/works?filter={flt}:{oid}&per-page={a.limit}"
                               f"&sort=cited_by_count:desc"))
    except (ConnectionError, ValueError) as e:
        die(f"citation lookup failed: {e}", 2)
    keys = register_all(parse_openalex(data), a.topic)
    reg = load_registry()
    for k in dict.fromkeys(keys):
        print(show(reg["records"][k]))
    what = "papers it cites" if a.direction == "references" else "papers that cite it"
    print(f"\n{len(set(keys))} of the most-cited {what} registered for topic '{a.topic}'.")


def cmd_lit_add(a) -> None:
    _search_allowed()
    try:
        if a.doi:
            doi = a.doi.replace("https://doi.org/", "")
            recs = parse_openalex(json.loads(_get(f"https://api.openalex.org/works/doi:{urllib.parse.quote(doi)}")))
        else:
            recs = parse_arxiv(_get(f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(a.arxiv)}"))
    except (ConnectionError, ValueError, ET.ParseError) as e:
        die(f"lookup failed: {e}", 2)
    if not recs:
        die("no paper found for that identifier; it cannot be cited")
    key = register_all(recs[:1], a.topic)[0]
    print(show(load_registry()["records"][key]))


def cmd_lit_list(a) -> None:
    reg = load_registry()
    keys = read_json(f"literature/found/{a.topic}.json", default={"keys": []})["keys"] if a.topic else list(reg["records"])
    n = 0
    for k in keys:
        rec = reg["records"].get(k)
        if rec and (not a.grep or a.grep.lower() in json.dumps(rec).lower()):
            print(show(rec))
            n += 1
    print(f"\n{n} paper(s).")


def cmd_lit_check(a) -> None:
    reg = load_registry()
    sel = read_json(f"literature/selected/{a.topic}.json")
    papers = sel.get("papers") if isinstance(sel, dict) else None
    if not isinstance(papers, list):
        die(f"literature/selected/{a.topic}.json must be {{\"papers\": [{{\"key\": ..., \"why_relevant\": ...}}]}}")
    bad = [p.get("key") for p in papers if not isinstance(p, dict) or p.get("key") not in reg["records"]]
    if bad:
        die(f"selected keys are not registered papers: {bad}. Only keys printed by lit-search / lit-list exist.")
    thin = [p["key"] for p in papers if not str(p.get("why_relevant", "")).strip()]
    if thin:
        die(f"why_relevant is missing for: {thin}")
    offline = E("lit_search", "on").lower() in ("off", "false", "no", "0")
    if not papers and not offline and read_json(f"literature/found/{a.topic}.json", default={"keys": []})["keys"]:
        die("no papers selected although the search returned results for this topic; select the relevant ones")
    if len(papers) < 3 and not offline and not str(sel.get("coverage_note", "")).strip():
        die(f"only {len(papers)} paper(s) selected. Search more widely (other queries, lit-expand on the best "
            f"paper) and select at least 3, or add a \"coverage_note\" explaining why the topic is thin")
    if not (ROOT / f"literature/notes/{a.topic}.md").is_file():
        die(f"missing literature/notes/{a.topic}.md")
    print(f"{a.topic}: {len(papers)} selected paper(s) verified")


def tex_escape(text: str) -> str:
    """Plain text -> LaTeX-safe text for BibTeX fields (accents become LaTeX accent commands)."""
    accents = {"\u0301": "{\\'%s}", "\u0300": "{\\`%s}", "\u0302": "{\\^%s}", "\u0308": '{\\"%s}',
               "\u0303": "{\\~%s}", "\u0327": "{\\c{%s}}", "\u030c": "{\\v{%s}}"}
    punct = {"‘": "`", "’": "'", "“": "``", "”": "''", "–": "--", "—": "---", "…": "..."}
    out: list[str] = []
    for ch in unicodedata.normalize("NFKD", text or ""):
        if ch in accents and out and len(out[-1]) == 1 and out[-1].isalpha():
            out.append(accents[ch] % out.pop())
        elif unicodedata.combining(ch):
            continue
        elif ch in "&%$#_":
            out.append("\\" + ch)
        elif ch in "{}~^\\":
            out.append(" ")
        elif ord(ch) < 128:
            out.append(ch)
        elif ch in punct:
            out.append(punct[ch])
    return re.sub(r"\s+", " ", "".join(out)).strip()


def bib_entry(rec: dict) -> str:
    if rec.get("raw_bibtex"):  # the user's own entry, verbatim, under the key the library uses for it
        return re.sub(r"^(@\w+\s*\{)\s*[^,\s]+", lambda m: m.group(1) + rec["key"], rec["raw_bibtex"].strip(), count=1)
    fields = {"title": "{" + tex_escape(rec.get("title", "")) + "}",
              "author": " and ".join(tex_escape(x) for x in rec.get("authors") or ["Unknown"]),
              "year": str(rec.get("year") or "n.d.")}
    venue = rec.get("venue") or ""
    kind = "misc"
    if rec.get("arxiv_id") and (not venue or "arxiv" in venue.lower()):
        fields.update(eprint=rec["arxiv_id"], archivePrefix="arXiv", note="arXiv preprint arXiv:" + rec["arxiv_id"])
    elif venue:
        kind = "article"
        fields["journal"] = tex_escape(venue)
    if rec.get("doi"):
        fields["doi"] = rec["doi"]
    if rec.get("url"):
        fields["url"] = rec["url"]
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items() if v)
    return f"@{kind}{{{rec['key']},\n{body}\n}}"


def cmd_lit_merge(a) -> None:
    reg = load_registry()
    chosen: dict[str, dict] = {k: dict(r) for k, r in reg["records"].items() if r.get("always_include")}
    excluded = {e.get("id") for e in read_json("reports/agent-runs.json", default={}).get("exclusions") or []}
    for f in sorted((ROOT / "literature/selected").glob("*.json")):
        if f.stem in excluded:
            print(f"skipping topic {f.stem}: its researcher did not finish")
            continue
        try:
            papers = json.loads(f.read_text(encoding="utf-8")).get("papers") or []
        except (ValueError, AttributeError):
            die(f"{f.name} is not valid JSON")
        for p in papers:
            rec = reg["records"].get(p.get("key")) if isinstance(p, dict) else None
            if not rec:
                die(f"{f.name}: {p!r:.60} is not a registered paper")
            entry = chosen.setdefault(rec["key"], dict(rec))
            entry.setdefault("topics", []).append(f.stem)
            entry.setdefault("notes", []).append({k: p.get(k) for k in ("why_relevant", "how_we_differ") if p.get(k)})
    if not chosen:
        die("No literature could be gathered, so the paper would have no references. Check that this machine "
            "can reach api.openalex.org and export.arxiv.org, or supply your own references with "
            "--set bib=/path/to/refs.bib")
    write_json("literature/library.json", {"papers": chosen})
    (ROOT / "paper").mkdir(exist_ok=True)
    (ROOT / "paper/refs.bib").write_text("\n\n".join(bib_entry(r) for r in chosen.values()) + "\n", encoding="utf-8")
    print(f"library: {len(chosen)} citable paper(s) -> literature/library.json, paper/refs.bib")


def library_keys() -> set[str]:
    return set(read_json("literature/library.json", default={"papers": {}})["papers"])


# =============================================================================== JSON validators
def _snake(v) -> bool:
    return isinstance(v, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,40}", v) is not None


def cmd_brief_check(a) -> None:
    b = read_json("brief/brief.json")
    errs = []
    for k in ("working_title", "one_sentence", "problem", "approach"):
        if not str(b.get(k, "")).strip():
            errs.append(f"{k} is empty")
    if not isinstance(b.get("contributions"), list) or not 1 <= len(b["contributions"]) <= 5:
        errs.append("contributions must list 1-5 items")
    topics = b.get("lit_topics")
    if not isinstance(topics, list) or not 2 <= len(topics) <= int(E("max_topics", "6") or 6):
        errs.append(f"lit_topics must list 2-{E('max_topics', '6')} topics")
    else:
        ids = [t.get("id") if isinstance(t, dict) else None for t in topics]
        if not all(_snake(i) for i in ids) or len(set(ids)) != len(ids):
            errs.append("every lit_topics item needs a unique snake_case id")
        if any(not isinstance(t, dict) or not t.get("queries") for t in topics):
            errs.append("every lit_topics item needs a non-empty queries list")
    for f in b.get("facts") or []:
        src = str(f.get("source", "")).split("#")[0].split(":")[0] if isinstance(f, dict) else ""
        if not src or not (ROOT / src).exists():
            errs.append(f"fact {f.get('id') if isinstance(f, dict) else f!r}: source {src!r} does not exist "
                        f"(use a path under project/ or sources/)")
    if not (ROOT / "brief/project_brief.md").is_file():
        errs.append("brief/project_brief.md is missing")
    if errs:
        die("brief/brief.json: " + "; ".join(errs))
    print(f"brief ok: {len(topics)} literature topics, {len(b.get('facts') or [])} sourced facts")


def cmd_plan_check(a) -> None:
    p = read_json("experiments/plan.json")
    mode = E("experiments", "run")
    exps = p.get("experiments")
    if not isinstance(exps, list):
        die("experiments/plan.json needs an 'experiments' list (it may be empty)")
    if mode != "run" and exps:
        die(f"experiments={mode}: no new experiments may be planned; list existing results under existing_evidence")
    ids = [e.get("id") if isinstance(e, dict) else None for e in exps]
    if not all(_snake(i) for i in ids) or len(set(ids)) != len(ids):
        die("every experiment needs a unique snake_case id")
    limit = int(E("max_experiments", "6") or 6)
    if len(exps) > limit:
        die(f"at most {limit} experiments (max_experiments); keep the ones that test the main claims")
    for e in exps:
        for k in ("question", "command", "metric"):
            if not str(e.get(k, "")).strip():
                die(f"experiment {e['id']}: {k} is empty")
    for ev in p.get("existing_evidence") or []:
        if not (ROOT / str(ev.get("path", "")).split("#")[0]).exists():
            die(f"existing_evidence path does not exist: {ev.get('path')}")
    print(f"plan ok: {len(exps)} experiment(s) to run, {len(p.get('existing_evidence') or [])} existing result(s)")


def cmd_run_check(a) -> None:
    r = read_json(f"experiments/runs/{a.id}/result.json")
    if r.get("status") != "completed":
        die(f"experiment {a.id}: status is {r.get('status')!r}, not 'completed'")
    log = ROOT / str(r.get("log", ""))
    if not r.get("log") or not log.is_file() or not log.stat().st_size:
        die(f"experiment {a.id}: log file {r.get('log')!r} is missing or empty; results need the raw output")
    m = r.get("metrics")
    if not isinstance(m, dict) or not m or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                   for v in m.values()):
        die(f"experiment {a.id}: metrics must be a non-empty object of numbers")
    if not str(r.get("command", "")).strip():
        die(f"experiment {a.id}: record the exact command that produced the metrics")
    print(f"experiment {a.id}: {len(m)} metric(s) recorded with log")


def _short(text, n: int = 400) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def cmd_plan_show(a) -> None:
    """The experiment plan as the author reviews it before anything is run."""
    p = read_json("experiments/plan.json")
    exps = p.get("experiments") or []
    total = sum(float(e.get("max_minutes") or E("experiment_minutes", "20") or 20) for e in exps)
    print(f"Experiment plan: {len(exps)} experiment(s), at most {E('experiment_minutes', '20')} minutes each "
          f"(about {total / 60:.1f} hours if run one after another). Nothing has been run yet.")
    if p.get("claims_under_test"):
        print("\nClaims under test:")
        for c in p["claims_under_test"]:
            print(f"  - {_short(c, 300)}")
    for n, e in enumerate(exps, 1):
        print(f"\n{n:>2}. {e.get('id')}  [{e.get('kind', '')}, up to {e.get('max_minutes', '?')} min]")
        print(f"    Question:  {_short(e.get('question'), 300)}")
        print(f"    Procedure: {_short(e.get('procedure'))}")
        print(f"    Command:   {_short(e.get('command'), 300)}")
        print(f"    Metric:    {_short(e.get('metric'), 300)}")
    if p.get("existing_evidence"):
        print("\nExisting results that will be used:")
        for ev in p["existing_evidence"]:
            print(f"  - {ev.get('id')}: {ev.get('path')} ({_short(ev.get('what'), 200)})")
    if p.get("not_feasible"):
        print("\nLeft out as not feasible:")
        for nf in p["not_feasible"]:
            print(f"  - {_short(nf.get('what'), 200)}: {_short(nf.get('why'), 200)}")


def cmd_results_show(a) -> None:
    """Results and findings as the author reviews them before the paper is written from them."""
    plan = read_json("experiments/plan.json", default={})
    ev = read_json("experiments/evidence.json", default={})
    ids = [e.get("id") for e in plan.get("experiments") or []]
    ids += sorted(p.parent.name for p in (ROOT / "experiments/runs").glob("*/result.json") if p.parent.name not in ids)
    done = []
    print("Experiments:")
    for i in ids:
        r = read_json(f"experiments/runs/{i}/result.json", default={})
        if r.get("status") == "completed":
            done.append(i)
            m = r.get("metrics") or {}
            shown = ", ".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}" for k, v in list(m.items())[:6])
            more = f" (+{len(m) - 6} more)" if len(m) > 6 else ""
            print(f"  ✓ {i}: {shown}{more}")
        else:
            rep = read_json(f"experiments/reports/{i}.json", default={})
            why = rep.get("summary") or r.get("notes") or r.get("status") or "no result"
            print(f"  ✗ {i}: not completed. {_short(why, 250)}")
    print(f"  {len(done)} of {len(ids)} completed. Raw results: experiments/runs/<id>/result.json and log.txt")
    summary = ROOT / "experiments/summary.md"
    if summary.is_file():
        print("\nFindings the paper will be written from (experiments/summary.md):\n")
        print(summary.read_text(encoding="utf-8").strip())
    findings = ev.get("findings") or []
    print(f"\nEvidence file: {len(findings)} finding(s), {len(ev.get('tables') or [])} table(s), "
          f"{len(ev.get('figures') or [])} figure(s) in experiments/evidence.json")
    if ev.get("not_supported"):
        print("\nClaims the results do NOT support (the paper must not make them):")
        for s in ev["not_supported"]:
            print(f"  - {_short(s, 300)}")


def cmd_evidence_check(a) -> None:
    ev = read_json("experiments/evidence.json")
    errs = []
    if not isinstance(ev.get("findings"), list):
        die("experiments/evidence.json needs a 'findings' list")
    for f in ev["findings"]:
        if not isinstance(f, dict) or not f.get("id") or not str(f.get("statement", "")).strip():
            errs.append(f"finding without id/statement: {f!r:.80}")
            continue
        src = str(f.get("source", "")).split("#")[0]
        if not src or not (ROOT / src).exists():
            errs.append(f"finding {f['id']}: source {src!r} does not exist")
    for fig in ev.get("figures") or []:
        if not (ROOT / str(fig.get("path", ""))).is_file():
            errs.append(f"figure file missing: {fig.get('path')}")
    if errs:
        die("evidence.json: " + "; ".join(errs))
    print(f"evidence ok: {len(ev['findings'])} finding(s), {len(ev.get('figures') or [])} figure(s), "
          f"{len(ev.get('tables') or [])} table(s)")


# =============================================================================== LaTeX checks
def strip_comments(tex: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", tex)


def plain_words(tex: str) -> list[str]:
    t = strip_comments(tex)
    t = re.sub(r"\\(cite[a-zA-Z]*|ref|eqref|autoref|cref|label|includegraphics|begin|end|input)\*?(\[[^\]]*\])*\{[^}]*\}", " ", t)
    t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", t)
    return re.findall(r"[A-Za-z][A-Za-z'’-]*", t)


def cites(tex: str) -> list[str]:
    keys = []
    for m in re.finditer(r"\\[cC]ite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", strip_comments(tex)):
        keys += [k.strip() for k in m.group(1).split(",") if k.strip()]
    return keys


PLACEHOLDERS = re.compile(
    r"\bTODO\b|\bTBD\b|\bFIXME\b|lorem ipsum|\[citation needed\]|\\cite[a-z]*\{\s*\}|\bXX+\b|\?\?\?|"
    r"\[\s*(?:insert|placeholder|add|fill)[^\]]*\]|\bas an AI\b", re.I)


LEAKAGE = re.compile(
    r"\b(evidence file|project brief|the brief\b|library papers?|registered (?:sources|papers|references)|"
    r"recorded abstract|literature search (?:ran|was run|returned)|online search|lit[_-]search|"
    r"(?:result|evidence|brief|outline)\.json|run folder|fact[- ]checker|the outline\b)", re.I)
HEDGES = re.compile(
    r"\b(?:we|this paper|the paper|this study|the study) (?:do|does|did) not (?:claim|establish|show|cover|compare|"
    r"measure|address)|\b(?:we )?make[s]? no claim|\bno claim is made|\b(?:is|are|was|were) not established", re.I)


def text_only(body: str) -> str:
    """Section text with math, verbatim blocks and reference-like arguments removed."""
    t = re.sub(r"(?s)\\begin\{(verbatim|lstlisting|equation\*?|align\*?|tabular\*?|array)\}.*?\\end\{\1\}", " ", body)
    t = re.sub(r"(?s)\$\$.*?\$\$|\\\[.*?\\\]|\\\(.*?\\\)|(?<!\\)\$[^$]*?(?<!\\)\$", " ", t)
    return re.sub(r"\\(?:cite[a-zA-Z]*|[cC]?ref|eqref|autoref|label|includegraphics|input|url|href|verb)\*?"
                  r"(?:\[[^\]]*\])*\{[^}]*\}", " ", t)


def citation_floor(name: str, library_size: int) -> int:
    """How many distinct papers a section must cite, given how many the library offers."""
    if name == "related_work":
        return min(10, (library_size + 1) // 2)
    if name == "introduction":
        return min(3, library_size // 2)
    return 0


def lint_section(name: str, tex: str) -> list[str]:
    errs = escaped_commands(name, tex)
    body = strip_comments(tex)
    if not body.strip():
        return [f"{name}: file is empty"]
    for bad in (r"\documentclass", r"\begin{document}", r"\usepackage", r"\bibliography{", r"\begin{thebibliography}"):
        if bad in body:
            errs.append(f"{name}: remove {bad}; a section file holds only that section's body")
    if name == "abstract":
        if "\\section" in body:
            errs.append("abstract: no \\section command; write the abstract paragraph only")
        if "\\begin{abstract}" in body or "\\end{abstract}" in body:
            errs.append("abstract: remove \\begin{abstract} and \\end{abstract}; the template adds them. "
                        "The file holds the paragraph text only")
        if cites(body):
            errs.append("abstract: do not cite in the abstract")
    elif not re.match(r"\s*\\section\{[^}]+\}", body):
        errs.append(f"{name}: must start with \\section{{...}}")
    elif len(re.findall(r"\\section\*?\{", body)) != 1:
        errs.append(f"{name}: exactly one \\section; use \\subsection inside it")
    m = PLACEHOLDERS.search(body)
    if m:
        errs.append(f"{name}: placeholder text {m.group(0)!r} must be replaced with real content or removed")
    plain = text_only(body)
    m = LEAKAGE.search(plain)
    if m:
        errs.append(f"{name}: \"{m.group(0)}\" describes how the paper was produced; a paper never mentions its "
                    f"own writing process. Rewrite the sentence about the work itself, or delete it")
    hedges = HEDGES.findall(plain)
    if name != "discussion" and len(hedges) > 2:
        errs.append(f"{name}: {len(hedges)} defensive disclaimers (\"we do not claim ...\", \"... is not established\"). "
                    f"State what was found; limitations are stated once, in the discussion's Limitations subsection")
    if re.search(r"(?:^|[.!?]\s+|\n\s*\n\s*)\\cite[p]?\{", body):
        errs.append(f"{name}: a sentence starts with a bare citation; write \\citet{{key}} when the authors are the "
                    f"subject, or move the citation to the end of the sentence")
    if re.search(r"(?<!\\)_", plain):
        where = re.search(r".{0,30}(?<!\\)_.{0,20}", plain).group(0).strip()
        errs.append(f"{name}: unescaped underscore in text near \"{where}\"; write \\_ (also inside \\texttt{{}})")
    if re.search(r"^#{1,6} |\*\*[^*\n]+\*\*|^```", body, re.M):
        errs.append(f"{name}: Markdown syntax found; write LaTeX (\\subsection, \\textbf, verbatim)")
    odd = sorted({c for c in body if ord(c) > 0x17F and c not in SAFE_PUNCT})
    if odd:
        errs.append(f"{name}: characters LaTeX cannot typeset directly: "
                    + " ".join(f"{c!r} (U+{ord(c):04X})" for c in odd[:8]) + "; use LaTeX commands (e.g. $\\rightarrow$, $\\geq$)")
    bare = re.sub(r"\\[{}]", "", body)
    if bare.count("{") != bare.count("}"):
        errs.append(f"{name}: unbalanced braces ({bare.count('{')} open, {bare.count('}')} close)")
    stack = []
    for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", body):
        if m.group(1) == "begin":
            stack.append(m.group(2))
        elif not stack or stack.pop() != m.group(2):
            errs.append(f"{name}: \\end{{{m.group(2)}}} does not match an open environment")
            break
    else:
        if stack:
            errs.append(f"{name}: \\begin{{{stack[-1]}}} is never closed")
    n = len(plain_words(body))
    if n < MIN_WORDS.get(name, 0):
        errs.append(f"{name}: {n} words; this section needs at least {MIN_WORDS[name]}")
    if n > MAX_WORDS.get(name, 10 ** 9):
        errs.append(f"{name}: {n} words; keep it under {MAX_WORDS[name]}")
    lib = library_keys()
    unknown = sorted(set(cites(body)) - lib)
    if unknown:
        errs.append(f"{name}: citations not in literature/library.json: {unknown}. Cite only library keys; "
                    f"remove the claim or cite a library paper that supports it")
    floor = citation_floor(name, len(lib))
    used = len(set(cites(body)) & lib)
    if used < floor:
        errs.append(f"{name}: cites {used} distinct paper(s); with {len(lib)} in the library this section should "
                    f"draw on at least {floor}. Bring in the relevant work from literature/notes/ and "
                    f"literature/library.json where it supports a point")
    for m in re.finditer(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", body):
        if not any((ROOT / "paper" / (m.group(1) + ext)).is_file() for ext in ("", ".pdf", ".png", ".jpg", ".jpeg")):
            errs.append(f"{name}: figure file not found: paper/{m.group(1)}")
    return errs


def section_text(name: str) -> str:
    p = ROOT / f"paper/sections/{name}.tex"
    if not p.is_file():
        return ""
    with p.open(encoding="utf-8", errors="replace", newline="") as f:  # keep a lone CR visible to the lint
        return f.read()


# A LaTeX command whose backslash was eaten as a JSON/string escape: \ref -> CR + "ef", \textbf -> TAB + "extbf",
# \frac -> FF + "rac", \begin -> BS + "egin", \vspace -> VT + "space". Indentation tabs at the start of a line
# are fine; a tab after text on the same line is not. CR LF line ends are fine.
_ESCAPED_CMD = re.compile(r"\r(?!\n)|[\f\b\v]|\t(?=[A-Za-z])")


def _is_indent(tex: str, pos: int) -> bool:
    """True when only whitespace precedes `pos` on its line."""
    return not tex[tex.rfind("\n", 0, pos) + 1: pos].strip()


def escaped_commands(name: str, tex: str) -> list[str]:
    out = []
    for m in _ESCAPED_CMD.finditer(tex):
        if m.group() == "\t" and _is_indent(tex, m.start()):
            continue
        line = tex.count("\n", 0, m.start()) + 1
        near = tex[max(0, m.start() - 25): m.end() + 12]
        out.append(f"{name}: line {line}: control character {m.group()!r} where a LaTeX command is expected "
                   f"(near {near!r}); its backslash was taken as an escape. Write the command with a real backslash")
    return out


def cmd_section_check(a) -> None:
    errs = []
    for name in a.ids:
        if name not in ALL_SECTIONS:
            die(f"unknown section {name!r}; sections are {', '.join(ALL_SECTIONS)}")
        if not (ROOT / f"paper/sections/{name}.tex").is_file():
            errs.append(f"{name}: paper/sections/{name}.tex is missing")
        else:
            errs += lint_section(name, section_text(name))
    if "abstract" in a.ids:
        meta = read_json("paper/meta.json", default={})
        if not str(meta.get("title", "")).strip():
            errs.append('paper/meta.json must hold {"title": "..."}')
    if errs:
        die("\n".join(errs))
    print("section check passed: " + ", ".join(a.ids))


def cmd_cite_check(a) -> None:
    lib = library_keys()
    bad = {n: sorted(set(cites(section_text(n))) - lib) for n in ALL_SECTIONS}
    bad = {n: k for n, k in bad.items() if k}
    if bad:
        die("citations that are not in the library: " + json.dumps(bad))
    used = {k for n in ALL_SECTIONS for k in cites(section_text(n))}
    print(f"cite check passed: {len(used)} distinct paper(s) cited out of {len(lib)} in the library, all resolved")


# ------------------------------------------------------------------------------- numbers
NUM = re.compile(r"(?<![\w.\\])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(\s*\\?%|\s*\\times|\s*×)?")


def _pool_numbers(obj, out: set[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        for m in NUM.finditer(obj):
            out.add(float((m.group(1) + (m.group(2) or "")).replace(",", "")))
    elif isinstance(obj, dict):
        for v in obj.values():
            _pool_numbers(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _pool_numbers(v, out)


def evidence_pool() -> set[float]:
    pool: set[float] = set()
    files = ["experiments/evidence.json", "review/derived_numbers.json", "experiments/plan.json"]
    files += [p.relative_to(ROOT).as_posix() for p in (ROOT / "experiments/runs").glob("*/result.json")]
    for f in files:
        if (ROOT / f).is_file():
            try:
                _pool_numbers(json.loads((ROOT / f).read_text(encoding="utf-8")), pool)
            except ValueError:
                pass
    _pool_numbers(read_json("brief/brief.json", default={}).get("facts"), pool)
    return pool


def claim_numbers(tex: str) -> list[tuple[str, str]]:
    """(number as written, sentence) for decimals, percentages and large integers outside cited sentences."""
    t = strip_comments(tex)
    t = re.sub(r"\\(ref|eqref|autoref|cref|label|includegraphics|begin|end|vspace|hspace|input)\*?(\[[^\]]*\])*\{[^}]*\}(\{[^}]*\})?", " ", t)
    t = re.sub(r"\\(section|subsection|subsubsection|paragraph|caption)\*?", " ", t)
    out = []
    for sent in re.split(r"(?<=[.!?])\s+|\n\s*\n|\\\\", t):
        if re.search(r"\\[cC]ite", sent):
            continue  # attributed to a cited source, checked by the fact checker against that source
        for m in NUM.finditer(sent):
            whole, frac, unit = m.group(1).replace(",", ""), m.group(2) or "", (m.group(3) or "").strip()
            value = float(whole + frac)
            is_year = not frac and not unit and 1900 <= value <= 2100
            if (frac or "%" in unit or value >= 100) and not is_year:
                out.append((m.group(0).strip(), re.sub(r"\s+", " ", sent).strip()[:220]))
    return out


def supported(written: str, pool: set[float]) -> bool:
    m = NUM.search(written)
    value = float((m.group(1) + (m.group(2) or "")).replace(",", ""))
    decimals = len(m.group(2)) - 1 if m.group(2) else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return any(abs(e * s - value) <= tol for e in pool for s in (1.0, 100.0, 0.01))


def cmd_numbers(a) -> None:
    pool = evidence_pool()
    unmatched = []
    for name in ALL_SECTIONS:
        for written, sentence in claim_numbers(section_text(name)):
            if not supported(written, pool):
                unmatched.append({"section": name, "number": written, "sentence": sentence})
    write_json("review/numbers_report.json", {"evidence_values": len(pool), "unmatched": unmatched})
    if unmatched:
        print(f"{len(unmatched)} number(s) in the paper do not appear in the recorded evidence "
              f"(experiments/evidence.json, experiment results, brief facts, review/derived_numbers.json):")
        for u in unmatched:
            print(f"  [{u['section']}] {u['number']}  …{u['sentence']}")
        print("Each one must be corrected to the recorded value, removed, attributed with a citation, or, if it "
              "is correctly derived from recorded values, added to review/derived_numbers.json with its derivation.")
        if a.strict:
            raise SystemExit(1)
    else:
        print(f"numbers check passed: every decimal, percentage and large count traces to evidence "
              f"({len(pool)} recorded values)")


# =============================================================================== review
def cmd_revision_plan(a) -> None:
    fc = read_json("review/fact_check.json", default={})
    pr = read_json("review/peer_review.json", default={})
    per: dict[str, list] = {}
    general = []
    for src, items in (("fact_check", fc.get("issues") or []), ("peer_review", pr.get("weaknesses") or [])):
        for it in items:
            if not isinstance(it, dict):
                continue
            entry = {"from": src, "severity": it.get("severity", "major"),
                     "problem": it.get("problem") or it.get("comment") or "",
                     "evidence": it.get("evidence", ""), "suggested_fix": it.get("fix") or it.get("suggestion") or ""}
            sec = str(it.get("section", "")).strip().lower().replace(" ", "_")
            (per.setdefault(sec, []) if sec in ALL_SECTIONS else general).append(entry)
    sections = [{"id": s, "issues": per[s]} for s in ALL_SECTIONS if s in per]
    write_json("review/revision_plan.json", {"sections": sections, "general": general})
    print(f"revision plan: {sum(len(s['issues']) for s in sections)} issue(s) across {len(sections)} section(s), "
          f"{len(general)} general remark(s)")


# =============================================================================== assemble
DISCLOSURE = ("\\section*{Use of AI assistance}\nDrafting of this manuscript was assisted by AI agents coordinated "
              "with project2paper. The authors are responsible for its content.\n")


def build_main() -> list[str]:
    errs = []
    for name in ALL_SECTIONS:
        if not (ROOT / f"paper/sections/{name}.tex").is_file():
            errs.append(f"{name}: paper/sections/{name}.tex is missing")
        else:
            errs += lint_section(name, section_text(name))
    labels, refs = set(), set()
    for name in ALL_SECTIONS:
        body = strip_comments(section_text(name))
        labels |= set(re.findall(r"\\label\{([^}]+)\}", body))
        refs |= set(re.findall(r"\\(?:ref|eqref|autoref|cref|Cref)\{([^}]+)\}", body))
    missing = sorted(r for ref in refs for r in ref.split(",") if r.strip() not in labels)
    if missing:
        errs.append(f"references to labels that are never defined: {missing}")
    meta = read_json("paper/meta.json", default={})
    title = str(meta.get("title", "")).strip()
    if not title:
        errs.append('paper/meta.json must hold {"title": "..."}')
    if errs:
        return errs
    tpl_path = _local(E("template")) if E("template") else HERE.parent / "template.tex"
    if not tpl_path.is_file():
        return [f"LaTeX template not found: {tpl_path}"]
    tpl = tpl_path.read_text(encoding="utf-8")
    has_cites = any(cites(section_text(n)) for n in ALL_SECTIONS)
    bib = "\\bibliography{refs}" if has_cites else ""
    if bib and "\\bibliographystyle" not in tpl:
        bib = "\\bibliographystyle{plainnat}\n" + bib
    disclosure = DISCLOSURE if E("ai_disclosure", "true").lower() not in ("false", "no", "off", "0") else ""
    if disclosure and not re.search(r",|\band\b|\\and", E("authors") or "Anonymous"):  # one author
        disclosure = disclosure.replace("The authors are", "The author is")
    fill = {"%%TITLE%%": title, "%%AUTHORS%%": E("authors") or "Anonymous",
            "%%ABSTRACT%%": "\\input{sections/abstract}",
            "%%BODY%%": "\n".join(f"\\input{{sections/{s}}}" for s in SECTIONS),
            "%%DISCLOSURE%%": disclosure, "%%BIBLIOGRAPHY%%": bib}
    seen: set[str] = set()
    lines = []
    for line in tpl.splitlines():
        if line.strip() in fill:  # a placeholder alone on its line
            seen.add(line.strip())
            lines.append(fill[line.strip()])
        elif line.lstrip().startswith("%"):  # an ordinary comment: leave it alone
            lines.append(line)
        else:
            for k, v in fill.items():
                if k in line:
                    seen.add(k)
                    line = line.replace(k, v)
            lines.append(line)
    absent = [k for k in ("%%TITLE%%", "%%ABSTRACT%%", "%%BODY%%", "%%BIBLIOGRAPHY%%") if k not in seen]
    if absent:
        return [f"template {tpl_path.name} lacks the placeholder(s) {', '.join(absent)} outside comments"]
    if E("template"):  # bring the template's companion style files along
        for f in tpl_path.parent.iterdir():
            if f.suffix in (".sty", ".cls", ".bst", ".clo") and not (ROOT / "paper" / f.name).exists():
                shutil.copy2(f, ROOT / "paper" / f.name)
    out = "\n".join(lines) + "\n"
    (ROOT / "paper/main.tex").write_text(out, encoding="utf-8")
    return []


def compile_pdf() -> tuple[str, str]:
    paper = ROOT / "paper"
    if shutil.which("latexmk") and shutil.which("pdflatex"):
        steps = [["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "main.tex"]]
    elif shutil.which("pdflatex"):
        tex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "main.tex"]
        steps = [tex, ["bibtex", "main"], tex, tex] if "\\bibliography{" in (paper / "main.tex").read_text(encoding="utf-8") else [tex, tex]
    elif shutil.which("tectonic"):
        steps = [["tectonic", "main.tex"]]
    else:
        return "no-latex", "LaTeX is not installed; paper/main.tex was written and passed the lint checks"
    (paper / "main.pdf").unlink(missing_ok=True)
    output = ""
    for cmd in steps:
        try:
            proc = subprocess.run(cmd, cwd=paper, capture_output=True, text=True, errors="replace", timeout=600)
        except subprocess.TimeoutExpired:
            return "failed", f"{cmd[0]} timed out"
        output = proc.stdout + proc.stderr
        if proc.returncode != 0 and cmd[0] != "bibtex":
            break
    log = (paper / "main.log").read_text(errors="replace", encoding="utf-8") if (paper / "main.log").is_file() else output
    if (paper / "main.pdf").is_file() and (paper / "main.pdf").stat().st_size > 1000:
        undefined = sorted(set(re.findall(r"Citation `([^']+)' .*undefined", log)))
        for ext in ("aux", "log", "out", "bbl", "blg", "fls", "fdb_latexmk", "toc"):
            (paper / f"main.{ext}").unlink(missing_ok=True)
        if undefined:
            return "failed", f"citations undefined in refs.bib: {undefined}"
        return "built", f"paper/main.pdf built with {steps[0][0]}"
    lines = log.splitlines()
    hits = [i for i, ln in enumerate(lines) if re.match(r"(! |.*\.tex:\d+: )", ln)]
    detail = "\n".join("\n".join(lines[i:i + 4]) for i in hits[:6]) or "\n".join(lines[-25:])
    return "failed", "LaTeX errors:\n" + detail


def cmd_assemble(a) -> None:
    errs = build_main()
    if errs:
        write_json("paper/build.json", {"status": "lint-failed", "detail": errs})
        die("\n".join(errs))
    status, detail = compile_pdf()
    write_json("paper/build.json", {"status": status, "detail": detail})
    print(detail)
    if status == "failed":
        raise SystemExit(1)


# =============================================================================== report
def _stamp(text: str | None) -> float | None:
    try:
        from datetime import datetime, timezone
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def active_minutes(runs: list[dict]) -> float:
    """Wall-clock time during which at least one agent was working (pauses between resumes excluded)."""
    spans = sorted((s, e) for r in runs if (s := _stamp(r.get("started_at"))) and (e := _stamp(r.get("finished_at"))))
    total, cur_s, cur_e = 0.0, None, None
    for s_, e_ in spans:
        if cur_e is None or s_ > cur_e:
            total += (cur_e - cur_s) if cur_e is not None else 0.0
            cur_s, cur_e = s_, e_
        else:
            cur_e = max(cur_e, e_)
    total += (cur_e - cur_s) if cur_e is not None else 0.0
    return total / 60


def _fmt_minutes(m: float) -> str:
    return f"{m / 60:.1f} hours" if m >= 90 else f"{max(1, round(m))} minutes"


def cmd_report(a) -> None:
    meta = read_json("paper/meta.json", default={})
    build = read_json("paper/build.json", default={})
    lib = read_json("literature/library.json", default={"papers": {}})["papers"]
    used = {k for n in ALL_SECTIONS for k in cites(section_text(n))}
    plan = read_json("experiments/plan.json", default={})
    ev = read_json("experiments/evidence.json", default={})
    ledger = read_json("reports/agent-runs.json", default={})
    runs = (ledger.get("runs") or []) + (ledger.get("other_runs") or [])
    review = read_json("review/peer_review.json", default={})
    final = read_json("review/final_check.json", default={})
    numbers = read_json("review/numbers_report.json", default={})
    derived = read_json("review/derived_numbers.json", default=[])
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_fold(E("name") or meta.get("title", "paper")).lower()).strip("-")[:50] or "paper"
    words = sum(len(plain_words(section_text(n))) for n in ALL_SECTIONS)
    completed = [p.parent.name for p in (ROOT / "experiments/runs").glob("*/result.json")
                 if json.loads(p.read_text(encoding="utf-8")).get("status") == "completed"]
    lines = [
        f"# Paper report: {meta.get('title', '(untitled)')}", "",
        "## What was produced", "",
        f"- `paper/main.tex` with {len(ALL_SECTIONS)} sections, about {words:,} words",
        f"- `paper/refs.bib`: {len(lib)} papers in the library, {len(used)} cited",
        f"- PDF: {build.get('status', 'not built')} ({str(build.get('detail', '')).splitlines()[0] if build.get('detail') else ''})",
        f"- Package: `dist/{slug}-paper.zip`", "",
        "## What was checked", "",
        f"- Citations: all {len(used)} cited keys resolve to papers returned by OpenAlex/arXiv or supplied in your .bib",
        f"- Numbers: {len(numbers.get('unmatched', []))} unmatched against {numbers.get('evidence_values', 0)} recorded "
        f"evidence values; {len(derived) if isinstance(derived, list) else 0} derived value(s) accepted by the final checker",
        f"- Experiments: {len(completed)} completed with logs ({', '.join(completed) or 'none'}); "
        f"{len(plan.get('experiments') or []) - len(completed)} planned but not completed; "
        f"{len(ev.get('findings') or [])} findings in the evidence file",
        f"- Independent review: recommendation `{review.get('recommendation', 'n/a')}`, scores {json.dumps(review.get('scores', {}))}",
        f"- Final check: {'passed' if final.get('pass') else 'not passed'}", ""]
    approvals = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "approvals").glob("*.json"))
                 if not p.name.endswith(".pending.json")]
    if approvals:
        lines += ["## Author approvals", ""]
        for ap in approvals:
            for h in ap.get("history") or [ap]:
                what = "approved" if h.get("decision") == "approved" else "requested changes"
                extra = f": {h['feedback']}" if h.get("feedback") else (f" ({h['note']})" if h.get("note") else "")
                lines.append(f"- {ap.get('title', ap.get('id'))}: {what} by {h.get('by', 'author')} on "
                             f"{str(h.get('at', ''))[:16].replace('T', ' ')} UTC{extra}")
        lines.append("")
    for title, items in (("Remaining concerns from the final check", final.get("remaining") or []),
                         ("Claims the evidence does not support (left out or softened)", ev.get("not_supported") or []),
                         ("Experiments that could not be run", plan.get("not_feasible") or []),
                         ("Excluded work", [f"{e['kind']} {e['id']}: {e['reason'][:160]}" for e in ledger.get("exclusions") or []])):
        if items:
            lines += [f"## {title}", ""] + [f"- {i if isinstance(i, str) else json.dumps(i)}" for i in items] + [""]
    reported = sum(r.get("cost_usd") or 0 for r in runs)
    estimated = sum(r.get("cost_est_usd") or 0 for r in runs if r.get("cost_usd") is None)
    equivalent = sum(r.get("cost_est_usd") or 0 for r in runs if r.get("cost_usd") is not None)
    by_claude_code = any(r.get("provider") == "claude-code" for r in runs)
    unpriced = sum((r.get("tokens_in") or 0) + (r.get("tokens_out") or 0) for r in runs
                   if r.get("agent") != "shell" and r.get("cost_usd") is None and r.get("cost_est_usd") is None)
    t_in = sum(r.get("tokens_in") or 0 for r in runs)
    t_out = sum(r.get("tokens_out") or 0 for r in runs)
    cached = sum(r.get("tokens_cache_read") or 0 for r in runs)
    models = sorted({f"{r.get('provider')}:{r.get('model')}" for r in runs if r.get("provider") and r.get("model")})
    cost_parts = ([f"${reported:.2f} reported by the provider"
                   + (f" (about ${equivalent:.2f} at list prices)" if equivalent else "")] if reported else []) + \
                 ([f"about ${estimated:.2f} estimated from list prices"] if estimated else []) + \
                 ([f"{unpriced:,} tokens with no known price"] if unpriced else [])
    agent_runs = [r for r in runs if r.get("agent") != "shell"]
    lines += ["## Time and cost", "",
              f"- Time: {_fmt_minutes(active_minutes(runs))} of agent work ({len(agent_runs)} agent attempts)",
              f"- Cost: {' + '.join(cost_parts) or '$0.00'}",
              f"- Tokens: {t_in:,} input ({cached:,} of them cached) and {t_out:,} output",
              f"- Models: {', '.join(models) or 'n/a'}"]
    if by_claude_code:
        lines.append("- With a Claude subscription, Claude Code usage counts against your plan limits instead of "
                     "being billed per token; the cost above is what Claude Code reported.")
    est = read_json("reports/estimate.json", default={})
    if est.get("minutes"):
        before = f"- Estimate before the run: {_fmt_minutes(est['minutes'][0])} to {_fmt_minutes(est['minutes'][1])}"
        if est.get("cost"):
            before += f", ${est['cost'][0]:.2f} to ${est['cost'][1]:.2f}"
        lines.append(before)
    lines += ["",
              "## Before you submit", "",
              "- Read the whole paper. You are the author and are responsible for every claim.",
              "- Re-run the key experiments yourself and compare with `experiments/runs/*/result.json`.",
              "- Open several cited papers and confirm they say what the text says they say.",
              "- Check the venue's policy on AI assistance and edit the disclosure paragraph to match.",
              "- Replace the author line, add acknowledgements, and apply the venue's template if you have not.", ""]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/paper-report.md").write_text("\n".join(lines), encoding="utf-8")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    zpath = dist / f"{slug}-paper.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted((ROOT / "paper").rglob("*")):
            if p.is_file() and p.name not in ("build.json", "outline.json", "meta.json"):
                z.write(p, Path(f"{slug}-paper") / p.relative_to(ROOT / "paper"))
        z.write(ROOT / "reports/paper-report.md", Path(f"{slug}-paper") / "paper-report.md")
    print(f"report: reports/paper-report.md; package: dist/{zpath.name} "
          f"(sha256 {hashlib.sha256(zpath.read_bytes()).hexdigest()[:12]})")


# =============================================================================== cli
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("intake").set_defaults(f=cmd_intake)
    p = sub.add_parser("lit-search")
    p.add_argument("query")
    p.add_argument("--topic", required=True)
    p.add_argument("--limit", type=int, default=int(E("lit_per_query", "8") or 8))
    p.add_argument("--year-from", type=int)
    p.add_argument("--sort", choices=["relevance", "cited"], default="relevance")
    p.set_defaults(f=cmd_lit_search)
    p = sub.add_parser("lit-expand")
    p.add_argument("key")
    p.add_argument("--direction", choices=["references", "cited-by"], required=True)
    p.add_argument("--topic", required=True)
    p.add_argument("--limit", type=int, default=int(E("lit_per_query", "8") or 8))
    p.set_defaults(f=cmd_lit_expand)
    p = sub.add_parser("lit-add")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--doi")
    g.add_argument("--arxiv")
    p.add_argument("--topic", required=True)
    p.set_defaults(f=cmd_lit_add)
    p = sub.add_parser("lit-list")
    p.add_argument("--topic")
    p.add_argument("--grep")
    p.set_defaults(f=cmd_lit_list)
    p = sub.add_parser("lit-check")
    p.add_argument("--topic", required=True)
    p.set_defaults(f=cmd_lit_check)
    sub.add_parser("lit-merge").set_defaults(f=cmd_lit_merge)
    sub.add_parser("brief-check").set_defaults(f=cmd_brief_check)
    sub.add_parser("plan-check").set_defaults(f=cmd_plan_check)
    sub.add_parser("plan-show").set_defaults(f=cmd_plan_show)
    sub.add_parser("results-show").set_defaults(f=cmd_results_show)
    p = sub.add_parser("run-check")
    p.add_argument("id")
    p.set_defaults(f=cmd_run_check)
    sub.add_parser("evidence-check").set_defaults(f=cmd_evidence_check)
    p = sub.add_parser("section-check")
    p.add_argument("ids", nargs="+")
    p.set_defaults(f=cmd_section_check)
    sub.add_parser("cite-check").set_defaults(f=cmd_cite_check)
    p = sub.add_parser("numbers")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(f=cmd_numbers)
    sub.add_parser("revision-plan").set_defaults(f=cmd_revision_plan)
    sub.add_parser("assemble").set_defaults(f=cmd_assemble)
    sub.add_parser("report").set_defaults(f=cmd_report)
    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()

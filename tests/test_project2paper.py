"""project2paper: helper unit tests, and the whole workflow end to end with simulated agents.

The agents are simulated (each writes the files a real agent would); everything a program decides
is real: intake, the literature registry, citation and number checks, LaTeX lint, the revision plan,
assembly and, where LaTeX is installed, the PDF build.
"""
import asyncio
import importlib.util
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from project2paper.backends import MockBackend  # noqa: E402
from project2paper.config import load_workflow  # noqa: E402
from project2paper.engine import Engine  # noqa: E402

WF = ROOT / "workflows" / "project2paper.yaml"
SAMPLE = ROOT / "examples" / "sample-project"


@pytest.fixture()
def p2p(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("p2p_under_test", ROOT / "presets/project2paper/scripts/p2p.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = tmp_path
    for k in ("P2P_lit_search", "P2P_experiments", "P2P_template"):
        monkeypatch.delenv(k, raising=False)
    return mod


# ----------------------------------------------------------------------------- helper units
OPENALEX = {"results": [
    {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1145/5948.315654",
     "title": "Programming pearls: a <i>literate</i> program", "publication_year": 1986, "cited_by_count": 210,
     "authorships": [{"author": {"display_name": "Jon Bentley"}}, {"author": {"display_name": "Donald E. Knuth"}}],
     "primary_location": {"landing_page_url": "https://doi.org/10.1145/5948.315654",
                          "source": {"display_name": "Communications of the ACM"}},
     "abstract_inverted_index": {"common": [2], "Prints": [0], "the": [1], "words": [3]}},
    {"id": "https://openalex.org/W2", "doi": "https://doi.org/10.48550/arxiv.2301.12345",
     "display_name": "Agents That Write Papers", "publication_year": 2023,
     "authorships": [{"author": {"display_name": "Zoë Müller"}}], "primary_location": None},
    {"id": "https://openalex.org/W3", "title": None},
]}
ARXIV = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2301.12345v3</id>
    <published>2023-01-29T00:00:00Z</published>
    <title>Agents That Write
      Papers</title>
    <summary>  We study agents that write papers.  </summary>
    <author><name>Zoe Muller</name></author><author><name>A. Other</name></author>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2402.00001v1</id>
    <published>2024-02-01T00:00:00Z</published>
    <title>Agents That Review Papers</title>
    <summary>Reviewing.</summary>
    <author><name>Zoe Muller</name></author>
  </entry>
</feed>"""


def test_literature_registry_dedup_keys_and_bibtex(p2p, tmp_path, monkeypatch, capsys):
    def fake_get(url):
        return json.dumps(OPENALEX).encode() if "openalex" in url else ARXIV
    monkeypatch.setattr(p2p, "_get", fake_get)
    p2p.main(["lit-search", "agents writing papers", "--topic", "agents"])
    out = capsys.readouterr().out
    reg = p2p.load_registry()["records"]
    # the arXiv paper found by both sources is one record; abstract filled in from the second source
    assert sorted(reg) == ["bentley1986programming", "muller2023agents", "muller2024agents"]
    assert reg["muller2023agents"]["arxiv_id"] == "2301.12345"
    assert reg["muller2023agents"]["abstract"] == "We study agents that write papers."
    assert reg["bentley1986programming"]["abstract"] == "Prints the common words"
    assert "[bentley1986programming] Programming pearls: a literate program (1986)" in out
    p2p.main(["lit-search", "again", "--topic", "other"])  # same papers again: no duplicates, no new keys
    assert len(p2p.load_registry()["records"]) == 3

    (tmp_path / "literature/notes").mkdir(parents=True)
    (tmp_path / "literature/notes/agents.md").write_text("notes", encoding="utf-8")
    sel = tmp_path / "literature/selected/agents.json"
    sel.parent.mkdir(parents=True)
    sel.write_text(json.dumps({"papers": [{"key": "muller2023agents", "why_relevant": "closest"},
                                          {"key": "smith2020invented", "why_relevant": "made up"}]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        p2p.main(["lit-check", "--topic", "agents"])
    assert "smith2020invented" in capsys.readouterr().err
    sel.write_text(json.dumps({"papers": [{"key": "muller2023agents", "why_relevant": "closest"}]}), encoding="utf-8")
    with pytest.raises(SystemExit):  # a thin selection needs more searching or an explanation
        p2p.main(["lit-check", "--topic", "agents"])
    assert "lit-expand" in capsys.readouterr().err
    sel.write_text(json.dumps({"papers": [{"key": "muller2023agents", "why_relevant": "closest"}],
                               "coverage_note": "a new area with one directly relevant paper"}), encoding="utf-8")
    p2p.main(["lit-check", "--topic", "agents"])
    p2p.import_bib((SAMPLE / "refs.bib").read_text(encoding="utf-8"))
    p2p.main(["lit-merge"])
    lib = json.loads((tmp_path / "literature/library.json").read_text(encoding="utf-8"))["papers"]
    # selected papers + the user's own entries; unselected search results stay out. The user's Bentley
    # entry is the paper the search already registered, so it keeps that one key (no duplicate reference).
    assert set(lib) == {"muller2023agents", "bentley1986programming", "knuth1998sorting", "zipf1949human",
                        "georges2007rigorous"}
    bib = (tmp_path / "paper/refs.bib").read_text(encoding="utf-8")
    assert "@misc{muller2023agents," in bib and 'Zo{\\"e} M{\\"u}ller' in bib and "eprint = {2301.12345}" in bib
    assert "@article{bentley1986programming,\n  author  = {Bentley, Jon and Knuth" in bib  # user's fields verbatim
    assert "bentley1986literate" not in bib and "@book{knuth1998sorting," in bib


def test_search_off_and_network_failure_never_fall_back_to_memory(p2p, monkeypatch, capsys):
    monkeypatch.setenv("P2P_lit_search", "off")
    with pytest.raises(SystemExit) as e:
        p2p.main(["lit-search", "x", "--topic", "t"])
    assert e.value.code == 2 and "lit-list" in capsys.readouterr().err
    monkeypatch.delenv("P2P_lit_search")

    def down(url):
        raise ConnectionError("blocked")
    monkeypatch.setattr(p2p, "_get", down)
    with pytest.raises(SystemExit) as e:
        p2p.main(["lit-search", "x", "--topic", "t"])
    assert e.value.code == 2 and "do not cite from memory" in capsys.readouterr().err


def test_number_and_section_checks(p2p, tmp_path, capsys):
    (tmp_path / "paper/sections").mkdir(parents=True)
    (tmp_path / "literature").mkdir()
    (tmp_path / "experiments").mkdir()
    (tmp_path / "literature/library.json").write_text(json.dumps({"papers": {"knuth1998sorting": {}}}), encoding="utf-8")
    (tmp_path / "experiments/evidence.json").write_text(json.dumps(
        {"findings": [{"id": "e1", "statement": "heap is faster", "value": 1.5312, "source": "x"},
                      {"id": "e2", "statement": "accuracy 0.934 on 1200 samples", "value": 0.934, "source": "x"}]}), encoding="utf-8")
    body = ("\\section{Experiments}\\label{sec:experiments}\n" + "We measure things carefully. " * 60 +
            "The heap variant is 1.53$\\times$ faster and reaches 93.4\\% on 1,200 samples in 2024 with 3 agents. "
            "Earlier systems report 71.0\\% \\cite{knuth1998sorting}. % 55.5 in a comment\n")
    sec = tmp_path / "paper/sections/experiments.tex"
    sec.write_text(body, encoding="utf-8")
    p2p.main(["section-check", "experiments"])
    p2p.main(["numbers", "--strict"])  # rounding, ratio->percent, thousands separators, cited sentences exempt
    sec.write_text(body + "Our method improves accuracy by 12.5\\% and uses 4096 units.\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        p2p.main(["numbers", "--strict"])
    report = json.loads((tmp_path / "review/numbers_report.json").read_text(encoding="utf-8"))
    assert [u["number"] for u in report["unmatched"]] == ["12.5\\%", "4096"]
    (tmp_path / "review/derived_numbers.json").write_text(json.dumps(
        [{"value": 12.5, "derivation": "checked"}, {"value": 4096, "derivation": "config.py"}]), encoding="utf-8")
    p2p.main(["numbers", "--strict"])
    capsys.readouterr()

    for bad, message in (("\\section{X}\nTODO write this. " + "word " * 200, "placeholder"),
                         ("\\section{X}\n" + "word " * 200 + "\\cite{nobody2099fake}", "not in literature/library.json"),
                         ("\\section{X}\n**bold** " + "word " * 200, "Markdown"),
                         ("\\section{X}\n" + "word " * 200 + " a → b", "U+2192"),
                         ("\\section{X}\n\\begin{itemize} " + "word " * 200, "never closed"),
                         ("\\section{X}\nToo short.", "at least"),
                         ("No heading. " + "word " * 200, "must start with"),
                         ("\\section{X}\n" + "word " * 200 + "\\includegraphics{figures/missing}", "figure file not found")):
        sec.write_text(bad, encoding="utf-8")
        with pytest.raises(SystemExit):
            p2p.main(["section-check", "experiments"])
        assert message in capsys.readouterr().err, message


def test_writing_quality_checks(p2p, tmp_path, capsys):
    (tmp_path / "paper/sections").mkdir(parents=True)
    (tmp_path / "literature").mkdir()
    lib = {f"paper{i}": {} for i in range(30)}
    (tmp_path / "literature/library.json").write_text(json.dumps({"papers": lib}), encoding="utf-8")
    filler = "The method processes each request in order and records the outcome. " * 40
    ten = " ".join(f"\\citep{{paper{i}}}" for i in range(10))
    good = (f"\\section{{Related Work}}\\label{{sec:related_work}}\n{filler}\n\\citet{{paper0}} measure $x_i$ with "
            f"\\texttt{{top\\_k}}. Others agree {ten}.\n")
    sec = tmp_path / "paper/sections/related_work.tex"
    sec.write_text(good, encoding="utf-8")
    p2p.main(["section-check", "related_work"])
    capsys.readouterr()
    cases = [
        (good + "The literature search ran with online search off.", "how the paper was produced"),
        (good + "Its recorded abstract reports no timings.", "how the paper was produced"),
        (good + "We do not claim speed. We make no claim about scale. This is not established. "
                "The paper does not cover other tasks.", "defensive disclaimers"),
        (good + "\n\n\\cite{paper1} argues that timing is hard.", "bare citation"),
        (good + "We call top_k on the input.", "unescaped underscore"),
        (good.replace(ten, "\\citep{paper1,paper2}"), "should draw on at least 10"),
    ]
    for text, message in cases:
        sec.write_text(text, encoding="utf-8")
        with pytest.raises(SystemExit):
            p2p.main(["section-check", "related_work"])
        assert message in capsys.readouterr().err, message
    # the limitations discussion is the one place disclaimers belong
    (tmp_path / "paper/sections/discussion.tex").write_text(
        "\\section{Discussion}\\label{sec:discussion}\n" + filler + "\\subsection{Limitations}\nWe do not claim "
        "generality. We did not measure scale. This is not established. We make no claim about other machines.\n", encoding="utf-8")
    p2p.main(["section-check", "discussion"])


def test_citation_graph_expansion(p2p, monkeypatch, capsys):
    calls = []

    def fake_get(url):
        calls.append(url)
        if "/works/doi:" in url:
            return json.dumps({"id": "https://openalex.org/W777"}).encode()
        return json.dumps(OPENALEX).encode()
    monkeypatch.setattr(p2p, "_get", fake_get)
    p2p.register_all([{"title": "A Seed Paper About Agents Writing", "authors": ["Ada Seed"], "year": 2020,
                       "doi": "10.1/seed", "source": "arxiv"}], "t")
    p2p.main(["lit-expand", "seed2020seed", "--direction", "references", "--topic", "t"])
    assert "filter=cited_by:W777" in calls[-1] and "sort=cited_by_count:desc" in calls[-1]
    p2p.main(["lit-expand", "bentley1986programming", "--direction", "cited-by", "--topic", "t"])
    assert "filter=cites:W1" in calls[-1]  # already has an OpenAlex id: no extra lookup
    assert "papers that cite it" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        p2p.main(["lit-expand", "nobody2000nothing", "--direction", "references", "--topic", "t"])


# ----------------------------------------------------------------------------- whole workflow
def words(n: int, seed: str = "The system processes each request in a fixed order and records the outcome") -> str:
    base = seed.split()
    return " ".join(base[i % len(base)] for i in range(n)) + "."


def section(title: str, label: str, n: int, extra: str = "") -> str:
    return f"\\section{{{title}}}\\label{{sec:{label}}}\n{words(n)}\n{extra}\n"


def scenario(proj: Path, *, wrong_number: bool = True, final_fixes: bool = True) -> dict:
    brief = {
        "working_title": "Selecting the Most Frequent Words", "one_sentence": "Heap selection beats sorting.",
        "paper_type": "empirical", "problem": "top-k words", "approach": "bounded heap",
        "contributions": ["A reproducible comparison of two top-k strategies"],
        "facts": [{"id": "f1", "statement": "default benchmark size is 200000 words", "value": 200000,
                   "source": "project/bench.py"}],
        "lit_topics": [{"id": "word_frequency", "title": "Word frequency", "why": "background", "queries": ["top-k words"]},
                       {"id": "benchmarking", "title": "Benchmarking", "why": "method", "queries": ["benchmark rigor"]}],
        "measurable": ["python bench.py"], "risks": ["single machine"]}
    plan = {"mode": "run", "experiments": [
        {"id": "speed", "kind": "main", "question": "Is heap selection faster?", "procedure": "run bench",
         "command": "python bench.py", "metric": "speedup"},
        {"id": "huge", "kind": "ablation", "question": "Does it hold at scale?", "procedure": "run bench big",
         "command": "python bench.py --words 99999999", "metric": "speedup"}], "not_feasible": []}
    evidence = {"findings": [{"id": "e1", "statement": "Heap selection is 1.53 times faster than sorting",
                              "value": 1.53, "unit": "x", "kind": "measured",
                              "source": "experiments/runs/speed/result.json"}],
                "tables": [], "figures": [], "not_supported": ["scaling behaviour (experiment huge did not run)"]}
    stated = "1.80" if wrong_number else "1.53"
    experiments_tex = section("Experiments", "experiments", 170,
                              f"Heap selection is {stated}$\\times$ faster than sorting on 200,000 words "
                              f"(Section~\\ref{{sec:method}}).")
    fixed_tex = experiments_tex.replace("1.80", "1.53")

    def revise(key):
        files = {f"review/revisions/{key}.json": json.dumps({"section": key, "actions": []})}
        if key == "experiments":
            files["paper/sections/experiments.tex"] = experiments_tex + "Planned scaling runs were not completed.\n"
        return files

    final_files = {"review/final_check.json": json.dumps({"pass": True, "resolved": 2, "remaining": ["one machine"]})}
    if final_fixes:
        final_files["paper/sections/experiments.tex"] = fixed_tex

    return {
        "brief": {"brief/brief.json": json.dumps(brief), "brief/project_brief.md": "# Brief\n"},
        "literature": lambda k: {
            f"literature/notes/{k}.md": f"Notes on {k}",
            f"literature/selected/{k}.json": json.dumps({"papers": [
                {"key": "bentley1986literate" if k == "word_frequency" else "georges2007rigorous",
                 "why_relevant": "core reference", "how_we_differ": "we measure"}]})},
        "plan_experiments": {"experiments/plan.json": json.dumps(plan)},
        "run_experiment": lambda k: {
            f"experiments/runs/{k}/log.txt": '{"speedup_heap_over_sort": 1.53}\n',
            f"experiments/runs/{k}/result.json": json.dumps(
                {"id": k, "status": "completed", "command": "python bench.py", "metrics": {"speedup": 1.53},
                 "log": f"experiments/runs/{k}/log.txt"})},
        "analyze": {"experiments/evidence.json": json.dumps(evidence), "experiments/summary.md": "Heap wins.\n"},
        "plan_paper": {"paper/outline.json": json.dumps({"thesis": "heap wins", "sections": {
            "experiments": {"points": ["speedup"]}}}), "paper/meta.json": json.dumps({"title": "Working Title"})},
        "write_related_work": {"paper/sections/related_work.tex": section(
            "Related Work", "related_work", 210, "The task is classic \\cite{bentley1986literate}; rigorous "
            "measurement matters \\cite{georges2007rigorous,knuth1998sorting}.")},
        "write_method": {"paper/sections/method.tex": section("Method", "method", 260)},
        "write_experiments": {"paper/sections/experiments.tex": experiments_tex},
        "write_introduction": {"paper/sections/introduction.tex": section(
            "Introduction", "introduction", 260, "Counting words is a classic task \\citep{bentley1986literate}, "
            "and \\citet{georges2007rigorous} show why careful measurement matters.")},
        "write_discussion": {"paper/sections/discussion.tex": section(
            "Discussion", "discussion", 130, "\\subsection{Limitations}\nOnly one machine was used.")},
        "write_conclusion": {"paper/sections/conclusion.tex": section("Conclusion", "conclusion", 70)},
        "write_abstract": {"paper/sections/abstract.tex": words(110) + "\n",
                           "paper/meta.json": json.dumps({"title": "Selecting the Most Frequent Words: Heap versus Sort"})},
        "fact_check": {"review/fact_check.json": json.dumps({"pass": False, "issues": [
            {"section": "experiments", "severity": "major", "problem": "speedup stated as 1.80", "evidence": "1.53",
             "fix": "use 1.53"}]})},
        "peer_review": {"review/peer_review.json": json.dumps({
            "summary": "s", "strengths": ["clear"], "recommendation": "borderline",
            "scores": {"soundness": 3, "clarity": 4, "significance": 2, "originality": 2},
            "weaknesses": [{"section": "introduction", "severity": "minor", "comment": "motivation thin", "suggestion": "tighten"},
                           {"section": "general", "severity": "minor", "comment": "one machine", "suggestion": "say so"}]})},
        "revise": revise,
        "polish": {"review/style_edit.json": json.dumps({"changes": ["method: removed repeated setup"]})},
        "final_check": final_files,
        "typeset": {},
    }


def load(proj: Path, **over):
    wf = load_workflow(WF, overrides={"project": str(SAMPLE), "bib": str(SAMPLE / "refs.bib"), "lit_search": "off",
                                      "authors": "A. Tester", "approve": "auto", **over}, project_root=proj)
    assert wf.validate() == []
    return wf


def test_project2paper_end_to_end(tmp_path):
    proj = tmp_path / "paper-run"
    backend = MockBackend(scenario=scenario(proj), fail={"run_experiment[huge]": 99})
    eng = Engine(load(proj), backend, proj, log=print)
    assert asyncio.run(eng.run())

    # the project was copied in; one researcher per topic; one runner per experiment; failed one excluded
    assert (proj / "project/bench.py").is_file() and not (proj / "project/.git").exists()
    assert {"literature[word_frequency]", "literature[benchmarking]", "run_experiment[speed]"} <= set(backend.calls)
    ledger = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))
    assert [(e["kind"], e["id"]) for e in ledger["exclusions"]] == [("experiment", "huge")]
    # only sections with issues were revised, each by its own reviser assignment
    assert sorted(c for c in backend.calls if c.startswith("revise[")) == ["revise[experiments]", "revise[introduction]"]
    plan = json.loads((proj / "review/revision_plan.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in plan["sections"]] == ["introduction", "experiments"] and len(plan["general"]) == 1

    # the wrong number was corrected before assembly, and the assembled paper is consistent
    assert "1.53$\\times$" in (proj / "paper/sections/experiments.tex").read_text(encoding="utf-8")
    main_tex = (proj / "paper/main.tex").read_text(encoding="utf-8")
    assert "\\title{Selecting the Most Frequent Words: Heap versus Sort}" in main_tex and "A. Tester" in main_tex
    assert "\\input{sections/introduction}" in main_tex and "Use of AI assistance" in main_tex
    build = json.loads((proj / "paper/build.json").read_text(encoding="utf-8"))
    if shutil.which("pdflatex"):
        assert build["status"] == "built" and (proj / "paper/main.pdf").stat().st_size > 5000
    else:
        assert build["status"] == "no-latex"
    report = (proj / "reports/paper-report.md").read_text(encoding="utf-8")
    assert "## Time and cost" in report and "agent attempts" in report
    assert "4 papers in the library, 3 cited" in report and "experiment huge" in report and "one machine" in report
    with zipfile.ZipFile(proj / "dist/sample-project-paper.zip") as z:
        names = z.namelist()
    assert "sample-project-paper/main.tex" in names and "sample-project-paper/refs.bib" in names
    assert "sample-project-paper/sections/abstract.tex" in names

    assert "polish" in backend.calls and backend.calls.index("polish") < backend.calls.index("final_check")

    # resuming a finished run does no agent work
    again = MockBackend(scenario=scenario(proj))
    assert asyncio.run(Engine(load(proj), again, proj, log=lambda *a: None).run()) and again.calls == []


def test_unsupported_number_blocks_the_paper(tmp_path):
    proj = tmp_path / "paper-run"
    backend = MockBackend(scenario=scenario(proj, final_fixes=False))  # final checker "passes" a wrong number
    eng = Engine(load(proj, experiments="run"), backend, proj, log=lambda *a: None)
    assert not asyncio.run(eng.run())
    runs = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))["other_runs"]
    last = [r for r in runs if r["assignment"] == "final_check"][-1]
    assert last["status"] == "failed" and any("1.80" in p for p in last["problems"])
    assert not (proj / "paper/main.tex").exists() and not (proj / "dist").exists()


def test_invented_citation_is_rejected_and_retried(tmp_path):
    proj = tmp_path / "paper-run"
    sc = scenario(proj, wrong_number=False)
    good = sc["write_related_work"]
    attempts = []

    def related(_key):
        attempts.append(1)
        if len(attempts) == 1:
            return {"paper/sections/related_work.tex": section("Related Work", "related_work", 210,
                                                               "As shown by \\cite{smith2021imaginary}.")}
        return good
    sc["write_related_work"] = related
    eng = Engine(load(proj), MockBackend(scenario=sc), proj, log=lambda *a: None)
    assert asyncio.run(eng.run(only={"intake", "research", "experiments", "outline", "draft_core"}))
    runs = json.loads((proj / "reports/agent-runs.json").read_text(encoding="utf-8"))["other_runs"]
    rw = [r for r in runs if r["assignment"] == "write_related_work"]
    assert [r["status"] for r in rw] == ["failed", "succeeded"]
    assert "smith2021imaginary" in rw[0]["problems"][0]


def test_modes_and_independence_rules(tmp_path):
    proj = tmp_path / "p"
    wf = load_workflow(WF, overrides={"project": str(SAMPLE)}, project_root=proj,
                       assign={"fact_check": "results_writer"})
    assert any("must be independent" in e for e in wf.validate())
    wf = load_workflow(WF, overrides={"project": str(SAMPLE)}, project_root=proj,
                       models={"peer_reviewer": "openai:some-model"})
    assert wf.validate() == [] and wf.agents["peer_reviewer"].model == "openai:some-model"
    assert "Role: fact checker" in wf.agents["fact_checker"].system_prompt
    assert "Rules every project2paper agent follows" in wf.agents["abstract_writer"].system_prompt


# ----------------------------------------------------------------------------- author approvals
class RecordingMock(MockBackend):
    """MockBackend that also keeps each assignment's prompt."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.prompts: dict[str, list[str]] = {}

    async def run(self, agent, prompt, cwd, log_path, add_dirs=None, *, files=None, assignment=""):
        self.prompts.setdefault(assignment, []).append(prompt)
        return await super().run(agent, prompt, cwd, log_path, add_dirs, files=files, assignment=assignment)


def test_nothing_runs_before_the_plan_is_approved(tmp_path):
    from project2paper import cli
    proj = tmp_path / "paper-run"
    sc = scenario(proj, wrong_number=False)
    backend = MockBackend(scenario=sc)
    # no terminal: the run stops at the plan, before any experiment
    assert not asyncio.run(Engine(load(proj, approve="ask"), backend, proj, log=lambda *a: None).run())
    assert "plan_experiments" in backend.calls and not any(c.startswith("run_experiment") for c in backend.calls)
    pending = json.loads((proj / "approvals/experiment_plan.pending.json").read_text(encoding="utf-8"))
    assert "Nothing has been run yet" in pending["shown"] and "speed" in pending["shown"]
    with pytest.raises(SystemExit):
        cli.main(["approve", "-p", str(proj), "results"])  # nothing of that name is waiting
    cli.main(["approve", "-p", str(proj), "experiment_plan"])
    assert json.loads((proj / "approvals/experiment_plan.json").read_text(encoding="utf-8"))["decision"] == "approved"

    # resumed: experiments run, then the run stops again for the results; the paper is not written yet
    again = MockBackend(scenario=sc, fail={"run_experiment[huge]": 99})
    assert not asyncio.run(Engine(load(proj, approve="ask"), again, proj, log=lambda *a: None).run())
    assert "run_experiment[speed]" in again.calls and "plan_experiments" not in again.calls
    assert not any(c.startswith("write_") for c in again.calls)
    shown = json.loads((proj / "approvals/results.pending.json").read_text(encoding="utf-8"))["shown"]
    assert "✓ speed" in shown and "✗ huge" in shown and "Heap wins." in shown
    cli.main(["approve", "-p", str(proj), "results", "--note", "checked the logs"])
    rec = json.loads((proj / "approvals/results.json").read_text(encoding="utf-8"))
    assert rec["decision"] == "approved" and rec["note"] == "checked the logs"

    # resumed again: both approvals hold (files unchanged), so the paper is written without asking
    third = MockBackend(scenario=sc)
    assert asyncio.run(Engine(load(proj, approve="ask"), third, proj, log=lambda *a: None).run())
    assert "write_experiments" in third.calls and not any(c.startswith("run_experiment") for c in third.calls)
    report = (proj / "reports/paper-report.md").read_text(encoding="utf-8")
    assert "## Author approvals" in report and "experiment plan: approved by author" in report
    assert "results and findings: approved by author" in report and "(checked the logs)" in report

    # the short inspection commands work on a finished run
    for sub in ("results", "check"):
        with pytest.raises(SystemExit) as e:
            cli.main([sub, "-p", str(proj)])
        assert e.value.code == 0, sub


def test_requested_changes_go_back_to_the_planner(tmp_path):
    proj = tmp_path / "paper-run"
    backend = RecordingMock(scenario=scenario(proj, wrong_number=False))
    answers = iter(["c", "Add a run with seed 7.", "", "y", "", "y", ""])
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return next(answers)
    eng = Engine(load(proj, approve="ask"), backend, proj, log=lambda *a: None, ask=ask)
    assert asyncio.run(eng.run(only={"intake", "research", "experiments"}))
    plans = backend.prompts["plan_experiments"]
    assert len(plans) == 2 and "Add a run with seed 7." in plans[1] and "Add a run with seed 7." not in plans[0]
    rec = json.loads((proj / "approvals/experiment_plan.json").read_text(encoding="utf-8"))
    assert rec["decision"] == "approved" and [h["decision"] for h in rec["history"]] == ["changes_requested", "approved"]
    assert json.loads((proj / "approvals/results.json").read_text(encoding="utf-8"))["by"] == "author"


def test_author_can_stop_at_the_plan(tmp_path):
    proj = tmp_path / "paper-run"
    backend = MockBackend(scenario=scenario(proj, wrong_number=False))
    eng = Engine(load(proj, approve="ask"), backend, proj, log=lambda *a: None, ask=lambda _p: "n")
    assert not asyncio.run(eng.run())
    assert not any(c.startswith("run_experiment") for c in backend.calls)
    assert not (proj / "approvals/experiment_plan.json").exists()

"""Settings file: values fill in what flags leave out, per-workflow blocks override, flags always win."""
from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from project2paper import settings
from project2paper.cli import _load, main, resolve_workflow

WF = """\
name: tiny
vars:
  topic: {default: "x"}
  model: {default: ""}
agent_defaults: {model: "${model}"}
agents:
  writer: {role: writer}
  checker: {role: checker, model: "pinned:model-a"}
stages:
  - id: s
    tasks:
      - {id: write, agent: writer, prompt: "write ${topic}", owns: [out.txt]}
      - {id: check, agent: checker, prompt: "check"}
"""


@pytest.fixture()
def place(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT2PAPER_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PROJECT2PAPER_CONFIG", raising=False)
    monkeypatch.delenv("PROJECT2PAPER_PROVIDER", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tiny.yaml").write_text(WF, encoding="utf-8")
    return tmp_path


def _args(**kw):
    base = dict(workflow=str(Path("tiny.yaml").resolve()), set=None, model=None, assign=None, project=None,
                provider=None, max_usd=None, max_tokens=None, max_parallel=None, verbose=False,
                allow_same_agent=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _apply(args):
    s = settings.load("tiny", None)
    settings.apply(s, args, args.workflow)
    args.settings = s
    return args


def test_template_is_valid_and_changes_nothing(place):
    settings.init(place / "project2paper.yaml")
    s = settings.load("project2paper", None)
    assert s.files and s.get("model") is None and s.maps["set"]["lit_search"] == "true"
    args = _apply(_args(project="out"))
    wf = _load(args)
    assert not wf.agents["writer"].model and wf.agents["checker"].model == "pinned:model-a"
    with pytest.raises(settings.SettingsError):
        settings.init(place / "project2paper.yaml")  # never overwritten without --force


def test_layers_and_precedence(place):
    (place / "home").mkdir()
    (place / "home" / "config.yaml").write_text("model: user:m0\nmax_usd: 3\nmax_parallel: 2\n", encoding="utf-8")
    (place / "project2paper.yaml").write_text(
        "model: proj:m1\nset: {topic: global, unknown_var: ignored}\nmodels: {elsewhere_agent: a:b}\n"
        "workflows:\n  tiny:\n    output_dir: runs/t\n    max_usd: 9\n    set: {topic: tiny-only}\n"
        "  other:\n    set: {topic: not-this-one}\n", encoding="utf-8")
    args = _apply(_args())
    wf = _load(args)
    assert args.project == "runs/t" and args.max_usd == 9.0 and args.max_parallel == 2
    assert wf.vars["topic"] == "tiny-only" and wf.vars["model"] == "proj:m1"
    assert wf.agents["writer"].model == "proj:m1" and wf.agents["checker"].model == "pinned:model-a"

    args = _apply(_args(project="cli", set=["topic=flag"], model=["checker=flag:m"], max_usd=1.0))
    wf = _load(args)  # flags win over every file
    assert args.project == "cli" and args.max_usd == 1.0
    assert wf.vars["topic"] == "flag" and wf.agents["checker"].model == "flag:m"


def test_model_applies_to_workflows_without_a_model_variable(place):
    (place / "tiny.yaml").write_text(WF.replace('  model: {default: ""}\n', "").replace(
        'agent_defaults: {model: "${model}"}\n', ""), encoding="utf-8")
    (place / "project2paper.yaml").write_text("model: proj:m1\nmodels: {checker: other:m2}\n", encoding="utf-8")
    wf = _load(_apply(_args(project="o")))
    assert wf.agents["writer"].model == "proj:m1" and wf.agents["checker"].model == "other:m2"


def test_mistakes_are_reported(place):
    (place / "project2paper.yaml").write_text("modle: x:y\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="unknown setting.*modle"):
        settings.load("tiny", None)
    (place / "project2paper.yaml").write_text("max_usd: lots\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="max_usd"):
        settings.load("tiny", None)
    (place / "project2paper.yaml").write_text("workflows:\n  tiny:\n    models: {nobody: a:b}\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="no agent named 'nobody'"):
        _apply(_args(project="o"))
    (place / "project2paper.yaml").write_text("set: [a, b]\n", encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="`set` must"):
        settings.load("tiny", None)


def test_cli_uses_settings_file(place, capsys):
    (place / "project2paper.yaml").write_text("workflows:\n  tiny:\n    output_dir: runs/t\n    set: {topic: cfg}\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        main(["run", "tiny.yaml", "--backend", "mock"])
    out = capsys.readouterr().out
    assert e.value.code in (0, 1) and "Settings: " in out and (place / "runs/t/reports/agent-runs.json").exists()
    main(["config", "show", "tiny.yaml"])
    out = capsys.readouterr().out
    assert "set.topic" in out and "cfg" in out and "writer" in out and "pinned:model-a" in out
    (place / "project2paper.yaml").unlink()
    with pytest.raises(SystemExit, match="-p DIR"):
        main(["plan", "tiny.yaml"])


def test_bundled_workflows_accept_the_template(place):
    settings.init(place / "project2paper.yaml")
    for name in ("project2paper", "smoke", "paper2agent"):
        wf_path = resolve_workflow(name)
        s = settings.load(name, None)
        args = _args(workflow=wf_path, project=str(place / "o"), set=["project=x"] if name != "smoke" else None)
        settings.apply(s, args, wf_path)


def test_default_workflow_and_folder_with_same_name(place, capsys):
    (place / "project2paper").mkdir()  # a folder named like the workflow must not shadow it
    assert Path(resolve_workflow("project2paper")).as_posix().endswith("workflows/project2paper.yaml")
    main(["agents"])
    assert "abstract_writer" in capsys.readouterr().out


def test_logins_from_the_earlier_name_are_kept(tmp_path, monkeypatch):
    from project2paper import auth
    monkeypatch.delenv("PROJECT2PAPER_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.home() on Windows
    (tmp_path / ".agentforge").mkdir()
    (tmp_path / ".agentforge" / "credentials.json").write_text("{}", encoding="utf-8")
    assert auth.home() == tmp_path / ".project2paper" and (auth.home() / "credentials.json").is_file()

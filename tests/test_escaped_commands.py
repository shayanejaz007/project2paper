"""A LaTeX command whose backslash was taken as a string escape is caught by the section lint.

Found in the TISSUE report run: the discussion writer's file held CR + "ef{tab:abc}" instead of
"\\ref{tab:abc}", which LaTeX printed as "Table eftab:abc".
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("p2p", ROOT / "presets/project2paper/scripts/p2p.py")
p2p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p2p)

BS, CR, LF, TAB, FF, BSP = chr(92), chr(13), chr(10), chr(9), chr(12), chr(8)


def test_eaten_backslashes_are_reported():
    for broken, char in ((f"in Table~{CR}ef{{tab:a}} we", CR), (f"see {TAB}extbf{{x}}", TAB),
                         (f"so {FF}rac{{1}}{{2}}", FF), (f"x {BSP}egin{{itemize}}", BSP)):
        errs = p2p.escaped_commands("discussion", f"{BS}section{{D}}{LF}{broken}{LF}")
        assert len(errs) == 1 and repr(char) in errs[0] and "line 2" in errs[0], (broken, errs)


def test_valid_latex_is_not_reported():
    ok = (f"{BS}section{{X}}{LF}{TAB}Indented, {BS}textbf{{b}}, {BS}ref{{a}}, {BS}frac{{1}}{{2}}.{CR}{LF}"
          f"Windows line end.{LF}{TAB}{TAB}{BS}begin{{itemize}}{LF}")
    assert p2p.escaped_commands("x", ok) == []


def test_section_text_keeps_a_lone_cr(tmp_path, monkeypatch):
    monkeypatch.setattr(p2p, "ROOT", tmp_path)
    (tmp_path / "paper/sections").mkdir(parents=True)
    (tmp_path / "paper/sections/discussion.tex").write_bytes(f"{BS}section{{D}}{LF}Table~{CR}ef{{t}}{LF}".encode())
    assert p2p.escaped_commands("discussion", p2p.section_text("discussion"))

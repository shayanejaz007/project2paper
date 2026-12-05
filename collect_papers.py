"""Copy every paper PDF produced in this project into submission/, with a README index.

    .venv/Scripts/python collect_papers.py

Re-run it after a new paper is built; papers whose PDF does not exist yet are listed as pending.
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "submission"

# (file name in submission/, source PDF, what it is)
PAPERS = [
    ("01_TISSUE_course_report.pdf", "report/tissue_report.pdf",
     "The course report on TISSUE (validated; every number checked by validation/check_report_numbers.py)."),
    ("02_TISSUE_report_v2_new_prompts.pdf", "runs/tissue-report-v2/paper/main.pdf",
     "A second project2paper run on TISSUE with the rewritten role prompts."),
    ("03_split_federated_learning_paper.pdf", "runs/sfl-paper/paper/main.pdf",
     "project2paper on github.com/TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data, "
     "with experiments and code tests run on the local GPU."),
    ("04_computeid_sdk_paper.pdf", "runs/computeid/paper/computeid_paper.pdf",
     "The first test run of project2paper, on github.com/trustedaicompute-ops/computeid-sdk."),
    ("05_project2paper_overview.pdf", "project2paper_overview.pdf",
     "Overview of project2paper for the professor, including how to run it."),
]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    lines = ["# Papers", "", "Every paper produced in this project, as PDF.", "",
             "| File | What it is | Built from |", "|---|---|---|"]
    for name, src, what in PAPERS:
        s = ROOT / src
        if s.is_file():
            shutil.copy2(s, OUT / name)
            lines.append(f"| `{name}` | {what} | `{src}` |")
            print(f"copied   {name}")
        else:
            (OUT / name).unlink(missing_ok=True)
            lines.append(f"| `{name}` (pending) | {what} | `{src}` not built yet |")
            print(f"pending  {name}  ({src} does not exist yet)")
    tissue_pdf = OUT / "inputs" / "TISSUE_paper_Sun2024_preprint.pdf"
    lines += ["", "## Inputs", "",
              "| Path | What it is |", "|---|---|",
              "| `inputs/split_federated_learning_repo/` | The split federated learning repository the instructor "
              "provided, unmodified, at commit `332a88f` (see its `SOURCE.md`). Input of paper 03. |",
              ("| `inputs/TISSUE_paper_Sun2024_preprint.pdf` | The TISSUE paper (Sun et al., bioRxiv preprint of the "
               "Nature Methods 2024 article). Papers 01 and 02 reproduce its analyses. |" if tissue_pdf.is_file() else
               "| `inputs/TISSUE_paper_Sun2024_preprint.pdf` (pending) | The TISSUE paper PDF, not added yet. |"),
              "| `inputs/TISSUE_paper.md` | Citation, DOI, preprint link, code repository and commit of TISSUE. |",
              "", "`sample_repos.txt` lists the GitHub repositories these papers were made from, with the "
              "commits and the exact commands to run project2paper on each."]
    print("inputs   TISSUE paper PDF " + ("present" if tissue_pdf.is_file() else "missing (download it, see inputs/TISSUE_paper.md)"))
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

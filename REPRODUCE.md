# Reproducing the TISSUE course project from a fresh environment

This covers the course project: a multi-agent reproduction of the TISSUE tutorial, validated against a
direct run. For project2paper in general, see [README.md](README.md). For what this project
contributed versus what it reuses, see [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md).

## The example

| | |
|---|---|
| Repository | https://github.com/sunericd/TISSUE (Sun et al.), commit `2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf` |
| Data | Files bundled with that commit in `tests/data/`: `Spatial_count.txt`, `Locations.txt` and `scRNA_count.txt`. That is 3,405 spatial cells, 1,000 scRNA-seq cells and 32 shared genes. No download or account is needed: the data comes with the clone. |
| Analysis | README Tutorials 1 and 2. Hold out *plp1*, predict it with SpaGE (10 folds, `n_pv`=10), build a fixed-radius spatial graph (15 neighbours), calibrate with TISSUE (`kmeans_gene_cell`, k=4, k2=2), then compute prediction intervals with `alpha_level=0.23`. Those are 77% intervals, because the interval spans 1 − alpha. |
| Research question | Do TISSUE's calibrated intervals cover the held-out gene's measured expression at or above the nominal 77%? And does the agent-built pipeline reproduce the direct run exactly? |
| Expected outputs | Coverage 0.859912 for *plp1*, Pearson r 0.309694 and median interval width 7.262453. Computations A, B and C should agree exactly (maximum difference 0.0). `compare_runs.py` should print `VALIDATION PASSED`, and `check_report_numbers.py` should print `REPORT CHECK PASSED`. |

## What you need

- Windows 10/11, Linux or macOS, with **Python 3.10 or newer** for project2paper. The results here used Python 3.13.5 on Windows 11.
- **Git**. On Windows that means Git for Windows, whose Git Bash runs the workflows' shell steps.
- **[uv](https://docs.astral.sh/uv/)**, used to build the Python 3.10 TISSUE environments. It is installed into `.venv` by step 1.
- *Optional:* a LaTeX engine to rebuild the PDF. The PDF here was built with [Tectonic](https://tectonic-typesetting.github.io) 0.15.
- *Only for re-running the agents (steps 5 and 6):* a model provider. The results here used a Claude Pro account through Claude Code (`project2paper login`). No credentials are stored in this package. [.env.example](.env.example) is the template if you want to use API keys instead.

Steps 1–4 need no model provider and no API keys, and they cost nothing.

## 1. Install project2paper

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File setup.ps1      # .venv, install, tests, doctor
```
```bash
# Linux / macOS
./setup.sh && source .venv/bin/activate
```

On Windows, use `.\p2p.ps1` wherever the README says `project2paper`.

## 2. Run the tests (no model calls, no network)

```bash
.venv/Scripts/python -m pytest -q        # Linux/macOS: .venv/bin/python -m pytest -q
```

Expected result: `49 passed`. The agents are simulated. The scheduling, ownership enforcement, retries,
resume, usage-limit handling and the upstream Paper2Agent checkers all run for real.

## 3. Check the recorded agent runs (no model calls)

The package contains each run's ledger (`reports/agent-runs.json`, with SHA-256 for every file), its
reports, its stage markers and every agent's log under `.project2paper/logs/`.

Paper2Agent's checker re-hashes every file in the ledger. That includes the agents' whole virtual
environment (about 28,000 files) and their scratch install checks, more than 2 GB per run, so those are
not in the package. On the packaged copy, the checker therefore stops at the first missing file
(`Missing artifact: TISSUE-env/.gitignore`). The check is re-run on the original run folder:

```bash
.venv/Scripts/python presets/paper2mcp/scripts/verify_workflow.py --project-root runs/tissue-run2 --through complete
```

It passed there on 17 November 2026. The ledger also hashes Python's compiled caches (`__pycache__/*.pyc`).
While the folder was cleaned for submission on 5 December, nine of them were deleted. Five were regenerated
byte-identical by re-running the verifier's tests, but four could not be (compiled output depends on how the
tests were invoked). Re-running the checker now stops at the first of those
(`Missing artifact: notebooks/test_downstream/__pycache__/driver.cpython-310.pyc`). No source file, result
or log was affected. The checker's saved output from the original runs is the evidence, in
[validation/pipeline_evidence/](validation/pipeline_evidence/):

| Run | Result | Evidence |
|---|---|---|
| Run 1 (`runs/tissue`) | Fails with a SHA mismatch | `run1_verify_workflow.json`, `run1_wpca_evidence.md` |
| Run 2 (`runs/tissue-run2`) | Passes | `run2_verify_workflow.json` |

## 4. Validate against a direct run of the tutorial (no agents)

**A, the direct run.** Build a fresh Python 3.10 environment with the exact package versions used:

```bash
git clone https://github.com/sunericd/TISSUE ../TISSUE
git -C ../TISSUE checkout 2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf
uv venv --python 3.10 ../tissue-direct
uv pip install --python ../tissue-direct -r validation/requirements-direct-run.txt
uv pip install --python ../tissue-direct --no-deps -e ../TISSUE
../tissue-direct/Scripts/python validation/tissue_direct_run.py --tissue-repo ../TISSUE --out validation/direct_run
#  (Linux/macOS: ../tissue-direct/bin/python)
```

This writes `metrics.json`, `predictions.npz` and `figure_direct_run.png`. The run takes about a minute
on a laptop and is deterministic, because TISSUE seeds its own cross-validation split with seed 444.
Rebuilt this way from scratch, it reproduced the saved `validation/direct_run` exactly.

**B and C against A.** Re-clone TISSUE into the run folder, which the tools read the data from, and
build the agent project environment:

```bash
git clone https://github.com/sunericd/TISSUE runs/tissue-run2/repo/TISSUE
git -C runs/tissue-run2/repo/TISSUE checkout 2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf
uv venv --python 3.10 runs/tissue-run2/TISSUE-env
uv pip install --python runs/tissue-run2/TISSUE-env -r validation/requirements-agent-env.txt
uv pip install --python runs/tissue-run2/TISSUE-env --no-deps -e runs/tissue-run2/repo/TISSUE
runs/tissue-run2/TISSUE-env/Scripts/python validation/compare_runs.py \
    --direct validation/direct_run --run runs/tissue-run2 --out validation/comparison
```

The comparison covers three computations:

| | Computation | Source |
|---|---|---|
| A | Your direct run | `validation/direct_run` |
| B | The agent's executed tutorial output | `runs/tissue-run2/notebooks/readme_upstream/data/` |
| C | The agent-built MCP server, called as a client | `runs/tissue-run2/src/TISSUE_mcp.py` |

It also runs a negative control with seed 7. Expected output: `VALIDATION PASSED`, with the control showing
differences. What is compared, the discrepancies and their explanations are in
[validation/VALIDATION.md](validation/VALIDATION.md).

**The report against the saved results:**

```bash
.venv/Scripts/python validation/check_report_numbers.py --report report/tissue_report.tex
```

Expected: `REPORT CHECK PASSED`. Every number in the report matches a saved result, and both figures are
byte-identical to the analysis output.

## 5. Re-run the multi-agent pipeline (needs a model provider)

```powershell
.\p2p.ps1 login                                                    # once
.\p2p.ps1 run paper2mcp -p runs/my-tissue --set repo_url=https://github.com/sunericd/TISSUE --max-usd 40 -v
```

This is the command used for run 2. Run 2 took 19 attempts and $2.63 in model usage.

- **What the CLI shows:** each stage, which agent holds which assignment, and every check and retry.
- **Where the logs go:** `runs/my-tissue/.project2paper/logs/`.
- **Usage limits:** on a Claude Pro plan the 5-hour limit can stop a run. Re-run the same command later to resume, and finished work is kept.

Agents are not deterministic, so a new run produces different wording and code. The numerical results
should still match A, because TISSUE is seeded.

## 6. Re-write the report (needs a model provider)

```powershell
powershell -ExecutionPolicy Bypass -File runs\start-tissue-report.ps1   # project2paper workflow, $3.01 here
.venv\Scripts\python report\build_report.py                             # one self-contained .tex plus figures
cd report; tectonic tissue_report.tex                                   # or: latexmk -pdf tissue_report.tex
```

`build_report.py` does not change the run's own files. It does four things:

- inlines the sections into one `.tex` file;
- embeds the bibliography;
- adds the two figures from `validation/`;
- applies the documented 67%→77% label correction, with a footnote.

Then run the report check from step 4 again.

## Building the submission ZIP

```bash
.venv/Scripts/python make_submission.py      # dist/project2paper-tissue-submission.zip
```

The ZIP leaves out virtual environments, cloned repositories and `.env`, and the build stops if any file
looks like it contains a credential.

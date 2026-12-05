# Project summary: a multi-agent reproduction of TISSUE with project2paper

**Author:** Muhammad Shayan Ejaz. Course project, due 6 December 2026.

## What the project does

It takes one published research code base, TISSUE (Sun et al.; https://github.com/sunericd/TISSUE at commit
`2dd4bd2f5fbb7edcd827c7bea3db8b4108f2e3bf`), and has a team of AI agents do four things:

- inspect the code;
- build its environment;
- run its tutorial;
- turn the tutorial into tested tools.

A second team then writes a report about the result. The agents' results were validated against a direct
run of the same tutorial without agents. Every number in the report was then checked by a program against
the saved results.

**Research question.** Do TISSUE's calibrated 77% prediction intervals cover the held-out gene's measured
expression at or above their nominal level on the bundled dataset? And does an agent-built pipeline
reproduce the direct run exactly?

**Second repository, with more testing.** At the instructor's request, project2paper was then run on the
split federated learning repository the instructor provided
(https://github.com/TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data at
commit `332a88f`). The agents ran 11 experiments on the local GPU and put every test in the paper:
correctness tests of the code, three seeds, a Dirichlet heterogeneity sweep and a local-epoch test. Also at
the instructor's request, the workflow now **stops for the author's approval** of the experiment plan
before anything runs, and of the results before the paper is written from them.

## Architecture

The tool is project2paper, a workflow engine of about 4,300 lines of Python. A workflow is a YAML file of
**stages**. Each stage contains **tasks**, and each task is done by an **agent** with a role prompt and a
tool list. The coordinator is deterministic Python code, not a language model. It works like this:

1. **Stages are barriers.** A stage starts only when every task in the previous stage has succeeded and its
   gates (checker scripts) pass.
2. **Each task gets a fresh agent session.** The agent receives its role prompt, the assignment and the files
   it may read. No conversation is shared between agents; they communicate only through files.
3. **Every file has exactly one owner.** Each task lists the files it `owns`. Overlaps within a stage are
   rejected before launch. After an attempt, the engine rejects it if it changed a file owned by another
   task.
4. **A hash ledger records the work.** `reports/agent-runs.json` records every attempt: its agent, status
   and cost, and the SHA-256 of every file it produced. A run can be resumed: work is skipped while its
   recorded hashes still match.
5. **Verifiers are independent.** A verifier must be a different agent and session from the implementer it
   checks (`independent_from`, `pairs_with`).
6. **Failures are bounded.** Rejected attempts are retried with the rejection reason fed back. A failed
   tutorial is excluded rather than stopping the whole run. A provider usage limit pauses the run so it can
   be resumed.
7. **The author approves the plan and the results.** A stage can end with an approval checkpoint. In
   project2paper, the coordinator shows the experiment plan and waits before any experiment runs, then
   shows the results and findings and waits before any section is written. The author approves, requests
   changes (the planner or analyst redoes its work with the author's words, and the author is asked
   again), or stops. Decisions are saved in `approvals/` with the hashes of what was approved and listed in
   the run report.

The roles the assignment asks for map onto the two workflows as follows:

| Role asked for | Agent(s) in this project | Workflow, stage |
|---|---|---|
| Inspect | `tutorial_scanner`, then `coordinator` (reviews the selection) | paper2mcp, `environment_and_selection` |
| Environment | `environment_manager`, the only task allowed to change the environment | paper2mcp, `environment_and_selection` |
| Execute | `tutorial_executor`, one per tutorial, in parallel | paper2mcp, `reference_execution` |
| Verify | `test_verifier`, independent of `tool_implementer`; then `delivery_verifier` tests the ZIP in a clean environment | paper2mcp, `verification` and `delivery` |
| Report | `scout`, `literature_researcher`, section writers, `fact_checker`, `peer_reviewer`, `reviser`, `final_checker`, `typesetter` | project2paper, all 12 stages |

All logs are saved. Each agent's full session log is in `runs/<run>/.project2paper/logs/`, and the ledger
and stage reports are in `runs/<run>/reports/`.

## My contributions and what is reused

**Reused, and credited:**

- **The Paper2Agent architecture** (Miao, Davis, Zhang, Pritchard & Zou, *Nature* 2026; code at
  https://github.com/jmiao24/Paper2Agent, MIT licence). This covers the orchestration contract: a fresh
  session per assignment, stages as barriers, exclusive ownership, independent verifiers and a hash ledger.
- **Paper2Agent's role prompts, stage prompts and checker scripts**, vendored in `presets/paper2mcp`,
  `presets/paper2skill` and `presets/paper2agent-paper`. They are unchanged except for a 5-line Windows path
  fix (see [CHANGES.md](CHANGES.md)). `verify_workflow.py` is the upstream checker that run 1 failed and
  run 2 passed.
- **TISSUE** (Sun et al.): the analysis code and data being reproduced.
- **Libraries:** the Claude Agent SDK and Claude Code (the model provider used), FastMCP, scanpy, squidpy
  and the rest of the scientific Python stack.

**My own work, project2paper 1.0.0:**

| Part | Where |
|---|---|
| Generic engine: YAML workflows, `foreach` fan-out, ownership checks, retries with feedback, exclusions, resume, gates | `project2paper/engine.py`, `config.py`, `gates.py`, `ledger.py` |
| Re-implementation of Paper2Agent's workflows (`paper2mcp`, `paper2skill`, `paper2agent`) as YAML for the engine. The original is a Claude Code skill; here, any provider can run it. | `workflows/` |
| Model providers: Claude Code, Anthropic, OpenAI, Gemini, OpenRouter; login and stored credentials | `backends.py`, `api_backend.py`, `auth.py`, `login_cli.py`, `http.py` |
| The agents' own tool implementations (Bash, file editing, search) for API providers | `tools.py` |
| Time and cost estimate before a run, actual cost after | `estimate.py`, `pricing.py` |
| The `project2paper` workflow: 21 role and rule prompts plus its checks (every citation must be a real paper in the library; every number must have been measured) | `workflows/project2paper.yaml`, `presets/project2paper/` |
| Test suite with simulated agents | `tests/` |

**This course project, built with Claude Code as an assistant** (details in [CHANGES.md](CHANGES.md)):

- **Engine fixes found by the TISSUE runs:**
  - ownership enforced after every attempt, not just declared;
  - provider usage limits pause the run instead of excluding work;
  - the environment stage must install the packages the tutorials need.
- **Native Windows support:** release 1.0.0 needed WSL.
- **Validation** (`validation/`):
  - the direct run;
  - the A/B/C comparison;
  - the negative control;
  - the report-number checker.
- **The report build** (`report/build_report.py`) and the reproduction materials.
- **After the instructor's feedback (December):**
  - author approval of the experiment plan and of the results (`engine.py` `_approve`, the `approve`
    command, `./p2p plan-show` and `results-show`), with three new tests;
  - no project code may run before the plan is approved: the scout and planner only read the code;
  - experiment runners write missing shared code into their own folder instead of giving up, never
    reinstall working packages, and at most 2 experiments share the GPU. In the first split federated
    learning attempt, 8 of 11 experiments had been blocked by exactly these problems;
  - setup pins every package to `uv.lock` and downloads Tectonic, so a fresh clone builds PDFs and passes
    all 52 tests (checked twice on fresh clones of the GitHub repository).

## Results

| Run | Workflow | Attempts | Model cost | Outcome |
|---|---|---|---|---|
| Run 1, `runs/tissue` | paper2mcp | 16 | $2.25 | **Failed** Paper2Agent's integrity check: a later stage edited the environment stage's requirements file, so the SHA-256 in the ledger no longer matched. |
| Run 2, `runs/tissue-run2` | paper2mcp, after the fixes | 19 | $2.63 | **Passed** the integrity check. It delivered an MCP server with 5 tools; the independent verifier passed 30/30 tests, and a clean-environment install passed 13/13 acceptance cases. |
| Report, `runs/tissue-report` | project2paper | 33 | $3.01 | An 11-page report; the peer reviewer's verdict was "weak accept". |
| Report v2, `runs/tissue-report-v2` | project2paper, rewritten role prompts | 32 | $3.49 | An 11-page report; 62 of 62 numbers trace to evidence, 27 citations resolve; "weak accept". |
| Split federated learning, `runs/sfl-paper` | project2paper, 11 GPU experiments | 92 | $12.46 | A 15-page paper; 1,035 of 1,035 numbers trace to evidence, 32 citations resolve; "weak reject", mainly because training ran 15 rounds instead of 200. |

**Validation** (see [validation/VALIDATION.md](validation/VALIDATION.md)) compared three computations:

| | Computation |
|---|---|
| A | The direct run |
| B | The agents' executed tutorial |
| C | The agent-built MCP tools |

- A, B and C are identical for all 3,405 cells, with a maximum absolute difference of 0.0.
- Coverage of the 77% intervals for *plp1* is 0.859912, Pearson r is 0.309694, and the median interval width
  is 7.262453.
- A negative control (cross-validation seed 7 instead of 444) moved the interval bounds by up to 1.21, so
  the comparison can detect a difference.
- Rebuilding the direct-run environment from scratch with `validation/requirements-direct-run.txt`
  reproduced A exactly.

**Report check:** all 98 numbers in the report body match the saved results, and both figures are
byte-identical to the analysis output.

**Error found and corrected:** the report originally called the intervals "67%". That came from a stale
comment in TISSUE's README; the code gives 1 − alpha = 77%. The checker caught it, and the report corrects
it openly in a footnote. No result changed, because coverage was always computed against 0.77.

**Second error, found by reading the rendered PDF:** one sentence printed "Table eftab:abc" instead of
"Table 1". The agent writing the discussion section had lost the backslash of `\ref`, leaving a control
character. `report/build_report.py` repairs it, and project2paper's section check now rejects such
characters so later runs cannot ship them.

**Split federated learning tests** (paper 03 in `submission/`; 15 rounds, 10 clients, 1 local epoch on
CIFAR-10 with ResNet18):

| Final test accuracy (%), mean ± std over 3 seeds | FL | SL | SFL-V1 | SFL-V2 |
|---|---|---|---|---|
| IID split | 76.18 ± 1.5 | 86.34 ± 0.81 | 77.49 ± 0.54 | 76.51 ± 0.62 |
| Repository's non-IID split | 19.64 ± 9.18 | 11.15 ± 1.71 | 17.64 ± 6.43 | 12.88 ± 2.67 |

- Correctness tests: 16 of 17 pass. The client and server halves reproduce the full ResNet18 exactly, every
  training index appears once in every partition, and the same seed gives identical weights. The one
  failure is float rounding (5.96e-8) when averaging identical models.
- Dirichlet sweep (one seed): SFL-V1 falls from 72.63% at alpha 1.0 to 27.76% at alpha 0.1, and SFL-V2
  from 50.03% to 15.09%.
- Label skew costs far more accuracy than the choice of algorithm. On the skewed split the seed variation is
  as large as the differences between algorithms, so the four cannot be ranked at this budget.

## Limitations and unfinished work

- **Narrow scope:** one dataset (the bundled test data), one held-out gene and one prediction method (SpaGE).
  Tangram and gimVI were not installed, so they were not validated.
- **No robustness test across versions:** A and B/C used identical package versions, so bit-identical
  agreement is expected.
- **No published numbers to compare with:** the TISSUE README gives none for this tutorial, so the
  reference is our direct run of the published code.
- **Not checked by a program:** the report's prose, its novelty claims and its literature review. Only
  numbers and citations are checked.
- **API providers:** OpenAI, Gemini, OpenRouter and Anthropic-key runs were tested only against local
  stand-ins. All the course runs used Claude Code.
- **Split federated learning:**
  - training ran 15 rounds and 1 local epoch instead of the repository's 200 rounds and 5 epochs, so the
    accuracies are not converged values;
  - the accuracies under strong skew (Dirichlet alpha 0.1) are low. Whether the cause is the short
    budget, the learning rate, batch normalisation under skew or the harness was not investigated;
  - the Dirichlet sweep and the local-epoch test use one seed;
  - the numbers were not compared with those published for the repository's paper (Han et al., NeurIPS
    2024);
  - the run predates the approval checkpoints, so it has no approval records.
- **Approval checkpoints:** covered by automated tests with scripted answers; not yet used in a full real
  run.
- **Not done:**
  - testing Tangram and gimVI;
  - a Linux re-run of the fixed engine (the tests were run on Windows only for this project).

## Demo outline (about 12 minutes)

1. **Problem and example (1 min):** the TISSUE repository, commit, data, question and expected outputs.
2. **Architecture (2 min):** the stages of `workflows/paper2mcp.yaml`, ownership, the ledger, and what is
   reused from Paper2Agent versus my own work.
3. **Live execution (2 min):** `plan`, then start `run paper2mcp` on TISSUE, stop it, and resume it.
4. **Completed run (1.5 min):** the ledger of run 2, its logs and intermediate files; run 1 fails and run 2
   passes `verify_workflow`.
5. **Validation (2 min):** `compare_runs.py` prints `VALIDATION PASSED`; `check_report_numbers.py` and the
   67%/77% error it caught.
6. **Final output (1.5 min):** the TISSUE report's sections, table and figure.
7. **Second repository and approvals (1.5 min):** the split federated learning paper's tests, and the
   approval prompt.
8. **Limits (0.5 min):** the limitations and unfinished work above.

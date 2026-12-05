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

## Architecture

The tool is project2paper, a workflow engine of about 4,100 lines of Python. A workflow is a YAML file of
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

## Results

| Run | Workflow | Attempts | Model cost | Outcome |
|---|---|---|---|---|
| Run 1, `runs/tissue` | paper2mcp | 16 | $2.25 | **Failed** Paper2Agent's integrity check: a later stage edited the environment stage's requirements file, so the SHA-256 in the ledger no longer matched. |
| Run 2, `runs/tissue-run2` | paper2mcp, after the fixes | 19 | $2.63 | **Passed** the integrity check. It delivered an MCP server with 5 tools; the independent verifier passed 30/30 tests, and a clean-environment install passed 13/13 acceptance cases. |
| Report, `runs/tissue-report` | project2paper | 33 | $3.01 | An 11-page report; the peer reviewer's verdict was "weak accept". |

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
- **Not done:**
  - running the agents on a second repository with the fixed engine;
  - testing Tangram and gimVI;
  - a Linux re-run of the fixed engine (the tests were run on Windows only for this project);
  - the recorded demo, still to be recorded (outline below).

## Demo outline (about 10 minutes)

1. **Architecture (2 min):** the YAML stages of `workflows/paper2mcp.yaml`, ownership, the ledger, and the
   table above showing what is reused and what is mine.
2. **Live start (2 min):** `.\p2p.ps1 run paper2mcp -p runs/demo --set repo_url=https://github.com/sunericd/TISSUE -v`.
   Show the stages, the agent per assignment and the checks, then stop it. Resuming is shown in step 3.
3. **Recorded runs (2 min):** run 1's failed `verify_workflow` versus run 2's pass, and the ownership fix
   that explains the difference.
4. **Validation (2 min):** run `compare_runs.py` (it prints `VALIDATION PASSED`) and the negative control,
   then run `check_report_numbers.py`, including how it caught the 67%/77% error.
5. **Report and limits (2 min):** the PDF's tables and figures, then the limitations and unfinished work above.

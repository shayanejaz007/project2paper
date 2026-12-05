# Changes since project2paper 1.0.0

These are the changes made while running the TISSUE course project, relative to the `project2paper-1.0.0.zip`
release. They were made with Claude Code as an assistant, and each was prompted by a concrete failure seen in
a run or a test. Everything else is unchanged from 1.0.0.

## Engine fixes found by the TISSUE runs

| Change | Files | Why |
|---|---|---|
| **Ownership is enforced, not only declared.** Before an assignment runs, the engine snapshots the recorded hashes of every file that earlier successful assignments own. Afterwards it rejects the attempt if any of those files changed (`ownership violated: modified X, which is owned by Y`). Exempt: the assignment's own `owns`, assignments running concurrently, and the implementation a verifier is paired with. | `project2paper/engine.py` (`_foreign_snapshot`, `_ownership_violations`) | **Run 1 failed** Paper2Agent's `verify_workflow.py` because a late stage added `wpca` to the environment stage's `environment-requirements.txt`, so the SHA-256 recorded for that file no longer matched. |
| **Provider usage limits block a run instead of excluding work.** A reply such as "has stopped accepting requests for now" marks the assignment `blocked` and stops the run so it can be resumed. Exclusions recorded earlier for that reason are cleared on restart. | `project2paper/engine.py` (`_provider_limit`, `_attempts`, `__init__`) | On the Claude Pro plan the 5-hour limit was hit mid-run. Tutorials were then excluded for good, and on resume the run failed with "fan-out produced no assignments". |
| **The environment stage installs what the tutorials need.** One paragraph was added to the environment stage prompt: install optional or commented-out requirements and function-level imports that tutorial code calls, prove it by running them, and record anything left out. | `workflows/paper2mcp.yaml` | `wpca` is commented out in TISSUE's `requirements.txt` but imported inside a function the tutorials call. This is the root cause of the run 1 failure above. |
| `build_staging` declares that it refreshes `review/review-aid/review-queue.json`. | `workflows/paper2skill.yaml` | Found by the ownership check above. The stage re-runs `review-aid` after the build on purpose, so the refresh is now declared rather than flagged. |
| **The section check rejects LaTeX commands whose backslash was lost.** A writer can produce a control character instead of a command: carriage return + `ef` for `\ref`, tab + `extbf` for `\textbf`, form feed + `rac` for `\frac`, backspace + `egin` for `\begin`. The check also reads sections without newline translation, which used to hide a lone carriage return. | `presets/project2paper/scripts/p2p.py` (`escaped_commands`, `section_text`) | Found by looking at the rendered TISSUE report: the discussion section printed "Table eftab:abc" instead of "Table 1". `report/build_report.py` repairs it in the final report. |

## Author approval of the experiment plan and the results

Requested by the course instructor after the split federated learning paper: the agents must ask before they
run anything.

| Change | Files | Why |
|---|---|---|
| **Stages can end with an author checkpoint** (`approval:` in the workflow YAML). The coordinator shows a summary, then waits: approve, request changes (the named `redo` task runs again with the author's words as feedback, then the author is asked again) or stop. Decisions go to `approvals/<id>.json` with the SHA-256 of the approved files, so a resumed run asks again only if they changed. With no terminal the run stops and `project2paper approve` records the decision; `approve=auto` turns the stops off. | `project2paper/engine.py` (`_approve`, `_apply_changes`), `project2paper/config.py`, `project2paper/cli.py` (`approve` command) | The instructor asked that the agent get approval for the experiment plan before running experiments. |
| **project2paper uses two checkpoints:** the experiment plan (after `research`, before any experiment) and the results and findings (after `experiments`, before any section is written). New `./p2p plan-show` and `./p2p results-show` print what the author reviews; the paper report lists every decision. | `workflows/project2paper.yaml`, `presets/project2paper/scripts/p2p.py` | Approval before running, and the author's sign-off on the results the paper is written from. |
| **No project code runs before the plan is approved.** The scout and the experiment planner may no longer run the project's scripts, not even with `--help`. | `presets/project2paper/roles/scout.md`, `experiment_planner.md` | The split federated learning scripts have no argument parsing, so `python fl_cifar10.py --help` would have started a full training run. |
| Experiment runners write or copy missing shared code into their own folder instead of reporting `blocked`, never reinstall working packages, and reuse downloaded data; the planner no longer plans commands that depend on shared code nobody writes; at most 2 experiments run at once. | `presets/project2paper/roles/experiment_runner.md`, `experiment_planner.md`, `workflows/project2paper.yaml` | In the split federated learning run, 8 of 11 experiments were blocked by a missing shared harness and a PyTorch install broken by parallel installs. |
| The AI-assistance paragraph says "The author is responsible" when there is one author. | `presets/project2paper/scripts/p2p.py` | Single-author course report. |

Tests: `tests/test_project2paper.py` adds three (nothing runs before the plan is approved, and the
`approve` command resumes the run; requested changes reach the planner; the author can stop). All 52
tests pass.

## Role prompts rewritten (`presets/project2paper/roles/`, all 21 files)

The role prompts were restructured after the TISSUE report run; that report was written with the 1.0.0
prompts.

- **One layout for every role:** job in one line, why it matters, you read, you write (and nothing
  else), steps, output format, quality bar, never, and done when.
- **"Done when" spells out the check:** it names the `./p2p` check and what that check actually enforces,
  such as word minimums, citation floors and required fields.
- **Lessons from the TISSUE runs became rules:**
  - code outranks stale documentation, and labels are derived from the parameters actually run (the
    67%/77% error);
  - every LaTeX command needs a real backslash (the "Table eftab:abc" error);
  - never edit another assignment's files (the run 1 integrity failure);
  - what `succeeded`, `failed` and `blocked` mean.
- **More fully defined roles:**
  - the discussion writer: what goes in interpretation, limitations and future work, with proportions;
  - the fact checker and peer reviewer: severity definitions and score calibration;
  - the typesetter: a table of common errors and their fixes.
- **Unchanged:** every JSON output format, file path and `./p2p` command, checked mechanically against
  1.0.0.

## Native Windows support (1.0.0 required WSL)

| Change | Files |
|---|---|
| `bash_path()` finds Git Bash and never uses WSL's `System32\bash.exe`; `PROJECT2PAPER_BASH` overrides it. | `project2paper/bash.py` (new); used by `engine.py`, `gates.py`, `tools.py` |
| `shell_env()`: shell steps see the running interpreter as `python` and `python3`, using a small shim when no `python3.exe` exists, and run with `PYTHONUTF8=1`. It does nothing on POSIX. | `project2paper/bash.py`; used by `engine.py`, `gates.py`, `tools.py` |
| Virtual-env executables folder `${venv_bin}`: `Scripts` on Windows, `bin` elsewhere. | `project2paper/config.py`, `workflows/paper2mcp.yaml`, `presets/project2paper/scripts/p2p.py` |
| The `stem` filter accepts backslash paths. | `project2paper/config.py` |
| All text file I/O names `encoding="utf-8"`. Before, it used the cp1252 code page on Windows and failed on characters such as `✓` and `→`. | `project2paper/*.py`, `presets/helpers/*.py`, `presets/project2paper/scripts/p2p.py`, `tests/*.py` |
| Process-group kill falls back to `proc.kill()` where `killpg` does not exist. | `project2paper/tools.py` |
| Saving the ledger retries briefly when Windows refuses to replace `agent-runs.json` because another process has it open for a moment. | `project2paper/ledger.py` |
| `setup.ps1` (setup) and `p2p.ps1` (launcher). `p2p.ps1` also sets `ENABLE_CLAUDEAI_MCP_SERVERS=false`, so agent sessions do not load claude.ai connectors; this cut one checker job from $0.72 to $0.009. | new files |

## Vendored Paper2Agent files

The upstream files in `presets/paper2mcp`, `presets/paper2skill` and `presets/paper2agent-paper` are unchanged,
with one exception. Five lines in `presets/paper2skill/scripts/reading_package.py` (4) and `pdf_to_skill.py` (1)
change `str(p.relative_to(x))` to `p.relative_to(x).as_posix()`. Without this, the package check compares
`assets\figure` with `assets/figure` on Windows and rejects every package. On POSIX the behaviour is identical.

## Tests

| File | Change |
|---|---|
| `tests/test_ownership.py` (new, 2 tests) | Ownership enforcement |
| `tests/test_provider_limit.py` (new, 2 tests) | Usage-limit handling |
| `tests/test_escaped_commands.py` (new, 3 tests) | Detection of lost backslashes, with no false alarms on indentation or Windows line ends |
| `test_paper2mcp_mock.py` | Finds `Lib/site-packages` on Windows |
| `test_settings.py` | Sets `USERPROFILE` as well as `HOME`; compares paths in POSIX form |
| `test_providers.py` | Skips the `0o600` file-mode check on Windows, which has no POSIX modes; the file sits in the user profile, protected by its ACL |

Result: **49 passed** on Windows 11, run the way a fresh machine would run it: no `PYTHONUTF8` set, the
venv not on `PATH`, and no `python3.exe`. Before the encoding, shim, path and ledger fixes, 12 of the 46 tests that
existed then failed in that setting.

## Course-project material (new)

| Material | What it is |
|---|---|
| `validation/` | Direct run, three-way comparison, negative control, report-number check, pinned requirements |
| `report/` | `build_report.py` and the final report |
| `REPRODUCE.md`, `PROJECT_SUMMARY.md`, `make_submission.py` | Instructions, summary and packaging |

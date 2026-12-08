# project2paper

**Demo video:** [recorded demo on Google Drive](https://drive.google.com/drive/folders/1V2JnqHVqBzdF90LszNM9l7PO-WVDxUUJ?usp=sharing). It shows project2paper writing a paper
about the split federated learning repository, from `plan` to the finished PDF.

## Quick start after cloning (sign in with your own Claude account)

You need Python 3.10+, Git (on Windows: Git for Windows) and a Claude account (Pro, Max, Team or
Enterprise).

1. **Install project2paper.**
   ```powershell
   git clone https://github.com/shayanejaz007/project2paper.git
   cd project2paper
   powershell -ExecutionPolicy Bypass -File setup.ps1 -NoTests   # Windows; also fetches Tectonic for PDFs
   ```
   On macOS or Linux: `./setup.sh --no-tests && source .venv/bin/activate`, then use `project2paper`
   wherever this guide writes `.\p2p.ps1`.
2. **Install Claude Code and sign in with your Claude account.** Install it from
   https://claude.com/claude-code (Windows: `irm https://claude.ai/install.ps1 | iex`), run `claude` once,
   and sign in with your Claude account when it asks (or type `/login`). Then quit it with `/exit`.
3. **Connect project2paper to that sign-in and check it works.**
   ```powershell
   .\p2p.ps1 login claude-code --default
   .\p2p.ps1 doctor --live        # one tiny real call
   ```
   project2paper never sees your password: it runs agents through the Claude Code on your machine, which
   uses your own sign-in and your own plan's usage limits. Each person signs in with their own account.
   (An Anthropic API key or OpenRouter works too: see [Connect a model](#connect-a-model).)
4. **Write a paper.** The settings in `examples\sfl-demo.yaml` point at the split federated learning
   repository (3 short experiments, at most $8):
   ```powershell
   .\p2p.ps1 plan --config examples\sfl-demo.yaml     # what will run, and the estimate
   .\p2p.ps1 run --config examples\sfl-demo.yaml      # run it
   ```
   The run stops twice and asks you: first to approve the experiment plan (nothing runs before that),
   then to approve the results (before any section is written). Press `Ctrl+C` to stop at any time; the
   same command resumes. The paper ends up in `runs/demo-sfl/paper/main.pdf`. To use your own repository,
   copy the settings file and change `project:`; more examples are in
   [submission/sample_repos.txt](submission/sample_repos.txt).

### Everyday commands

```powershell
.\p2p.ps1 status -p runs/sfl-paper                 # the ledger: every agent attempt and its cost
.\p2p.ps1 results -p runs/sfl-paper                # the experiments' results and findings
.\p2p.ps1 check -p runs/sfl-paper                  # re-check every number and citation in the paper
.\p2p.ps1 approve -p runs/demo-sfl                 # what a run is waiting for you to approve
.venv\Scripts\python validation\sfl_rerun.py       # re-run the training, compare with the saved log
```

`runs/sfl-paper` is the finished split federated learning run (11 experiments, paper in
`submission/03_split_federated_learning_paper.pdf`).

A team of AI agents writes a research paper about your project: they study the code, find and read the
related literature, run the experiments, write each section, review each other's work, and build the
PDF. A program, not a model, checks that every citation is a real paper in the library and that every
number in the text was measured.

```bash
./setup.sh && source .venv/bin/activate
project2paper login                                   # connect Claude, OpenRouter, OpenAI, Gemini, ...
project2paper config init                             # optional: model, limits and inputs in project2paper.yaml
project2paper run -p runs/my-paper --set project=../my-project
```

One agent per job: a scout, literature researchers (one per topic, in parallel), an experiment planner
and runners, an analyst, an editor, a writer for each section, the abstract written last, then an
independent fact-checker and peer reviewer who wrote nothing, revisers, a style editor and a final
checker. Before a run it shows an estimate of time and cost; at the end, what it actually took.

It is built on the **Paper2Agent** architecture (Miao, Davis, Zhang, Pritchard & Zou, *Nature* 2026,
doi:10.1038/s41586-026-11044-y; code: https://github.com/jmiao24/Paper2Agent): a deterministic
coordinator, a fresh agent session per assignment, stages as barriers, exclusive file ownership,
independent verifiers and a hash ledger. The engine is generic, so the same tool also runs the
Paper2Agent replication workflows (`paper2mcp`, `paper2skill`, `paper2agent`, using the upstream prompts
and checkers unchanged) and any workflow you write in YAML.

## Install

```bash
./setup.sh                   # creates .venv, installs, runs the tests and `project2paper doctor`
source .venv/bin/activate
```

On Windows (native, no WSL needed), in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1   # then use .\p2p.ps1 in place of `project2paper`
```

Needs Python 3.10+, git and bash (macOS, Linux, or Windows with Git for Windows, whose Git Bash is found
automatically). LaTeX is optional: without
it project2paper still writes `main.tex` but cannot build the PDF.

## Connect a model

```bash
project2paper login             # interactive menu
project2paper doctor --live     # one tiny real call to confirm it works
```

| Option | Command | Notes |
|---|---|---|
| OpenRouter account | `project2paper login openrouter` | Opens your browser, you approve, done. One account reaches Claude, GPT, Gemini and many others. `--no-browser` lets you paste a code instead. |
| Anthropic API key | `project2paper login anthropic` | Key from the Claude Console. |
| OpenAI API key | `project2paper login openai` | |
| Google Gemini API key | `project2paper login google` | Uses Google's OpenAI-compatible endpoint. |
| Claude Code login | `project2paper login claude-code` | Uses the Claude sign-in already on this machine. For your own use only: Anthropic does not allow third-party tools to offer Claude.ai login to their users. |
| Any other endpoint | `project2paper login custom --name ollama --base-url http://localhost:11434/v1` | Anything OpenAI-compatible (Ollama, vLLM, Groq, Together), or `--api anthropic`. |

- Keys are typed at a hidden prompt, checked against the provider, and stored only on your machine in
  `~/.project2paper/credentials.json` (readable only by you). Environment variables and `.env`
  (`OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`) also work and take
  precedence.
- `project2paper auth` shows what is connected. `project2paper models [provider] -f text` lists models.
  `project2paper login PROVIDER --model ID` sets the default model. `project2paper login --default NAME`
  switches the default provider. `project2paper logout PROVIDER` removes a key.
- Models are written `provider:model`. Use `--set model=...` (or `model:` in the
  [settings file](#settings-file)) for every agent, or give different agents different models: `--model peer_reviewer=openai:MODEL --model results_writer=anthropic:MODEL`.
- **Spending caps:** `--max-usd N` stops a run when spend reaches N dollars; `--max-tokens N` caps
  total tokens. Spend is what the provider reports (OpenRouter, Claude Code) or, for the others, tokens
  times the model's list price.

## Settings file

Put the model, limits and workflow inputs in a file instead of typing flags every time:

```bash
project2paper config init                    # writes ./project2paper.yaml, every option commented
project2paper config show      # what applies, where it came from, and each agent's model
```

```yaml
model: openrouter:anthropic/claude-sonnet-5-5     # every agent
models:                                            # particular agents
  peer_reviewer: openai:gpt-5
max_usd: 15
max_parallel: 4
workflows:
  project2paper:                                   # this workflow only
    output_dir: runs/my-paper                      # so -p can be left out
    set:
      project: ../my-project
      venue: "a 4-page workshop paper"
      lit_search: on
```

Then `project2paper run` uses it. Two files are read: `~/.project2paper/config.yaml` for your
defaults everywhere (`project2paper config init --global`), then `./project2paper.yaml` in the folder you run
from (or `--config FILE`). The later file wins, a `workflows:` block wins over the top level, and
command-line flags win over everything. Unknown setting names are an error, so typos do not pass silently.

## Time and cost

```bash
project2paper estimate -p runs/my-paper --set project=/path/to/project   # nothing is run
project2paper prices                                   # the prices used for your default models
project2paper prices --set anthropic:MODEL 3 15        # set one yourself, dollars per million tokens
```

- **Before a run** (`estimate`, `plan`, and the first lines of `run`): a time range and a cost range
  for the work still to do, built from measured per-task profiles, the number of assignments, the
  parallelism and each model's price. After you complete runs, your own median time and cost for the
  same workflow and models are shown beside it.
- **During a run:** each stage header shows time elapsed and spend so far; each finished assignment
  shows its turns, cost and model.
- **After a run:** total time, cost and tokens are printed, and for project2paper they are also written
  into `reports/paper-report.md` next to the estimate made before the run.
- **Prices** are not built in. They are read from OpenRouter's public model list (list prices, cached
  for a week) or from the ones you set. Cached input tokens are counted at their discounted rate. If a
  model's price is unknown, you see token counts and a one-line command to set the price.
- The estimate is a guide, not a quote: large projects, online literature search, long experiments and
  slower, larger models land toward the high end. With a Claude subscription, Claude Code usage counts
  against your plan limits instead of being billed per token.

## Write a paper about a project

```bash
project2paper plan -p runs/my-paper --set project=/path/to/project      # who does what; free
project2paper run -p runs/my-paper --set project=/path/to/project \
    --set notes="what I think the contribution is" \
    --set venue="NeurIPS workshop, 4 pages" --set authors="Your Name" --max-usd 15
```

Try it first on the bundled sample, which needs no web search:

```bash
project2paper run -p runs/sample --set project=examples/sample-project \
    --set bib=examples/sample-project/refs.bib --set lit_search=off --max-usd 5
```

`examples/sample-output/` holds the paper and report that this command produced in a real run.

What happens:

```
intake         the project is copied in  ->  scout studies it and writes the project brief
research       literature_researcher x N topics (parallel)  ||  experiment_planner  ->  library + refs.bib
               >> you approve the experiment plan; nothing is run before that
experiments    experiment_runner x M (parallel; failures are recorded as "not run")  ->  analyst: evidence file
               >> you approve the results and findings before the paper is written from them
outline        editor: thesis, contributions, terminology, a plan for every section
draft_core     related_work_writer || method_writer || results_writer
draft_frame    introduction_writer || discussion_writer
draft_summary  conclusion_writer -> abstract_writer        (abstract and final title are written last)
review         fact_checker || peer_reviewer   (independent: neither wrote anything)
revise         reviser x sections that have issues
polish         style_editor reads the whole paper: one voice, no repetition, no defensive hedging
final_check    final_checker (fresh)           citations and numbers must pass the program checks
assemble       typesetter builds main.tex and the PDF  ->  report + zip
```

**Your approval.** The run stops twice and waits for you in the terminal:

1. **Experiment plan**, after it is written and before anything runs. You see every experiment (question,
   procedure, command, metric, time limit) and what was left out as not feasible.
2. **Results and findings**, after the experiments and the analysis, before any section is written. You
   see each experiment's status and main metrics, the findings summary, and the claims the results do
   not support.

Answer `y` to approve, `c` to request changes (type what to change; the planner or the analyst redoes
its work with your words, and you are asked again), or `n` to stop. Decisions are saved in
`approvals/` with the hashes of what you approved, listed in `reports/paper-report.md`, and not asked
again on resume unless those files changed. Without a terminal the run stops at the checkpoint; decide
with `project2paper approve -p RUN experiment_plan` (or `results`, or `--changes "..."`) and run the
same command again. `--set approve=auto` skips both stops for unattended runs.

What a program enforces, whatever the model says:

- **Citations.** Only papers that OpenAlex or arXiv actually returned, or that are in your own `.bib`,
  can be cited. Each gets a fixed key; a citation to anything else fails the section. Researchers
  search with several queries and follow the citation graph (what a key paper cites and what cites it),
  and the related-work and introduction sections must draw on enough distinct papers.
- **Numbers.** Every decimal, percentage and count of 100 or more in the paper must match a recorded
  experiment result, a sourced project fact, or a derivation the final checker verified. Numbers
  attributed to other papers must sit in the sentence with their citation.
- **Experiments.** A result counts only with its command, raw log and metrics on disk.
- **Sections.** LaTeX lint, no placeholder text, minimum substance, figures exist, labels resolve.
- **Writing.** No sentence about how the paper was produced, no pile-up of defensive disclaimers
  outside the limitations, no sentence that starts with a bare citation number.
- **Independence.** The fact checker, peer reviewer and final checker are different agents and
  sessions from every writer; assigning a writer to a checking task is rejected.

Output in the run folder: `paper/main.tex`, `paper/sections/*.tex`, `paper/refs.bib`, `paper/main.pdf`
(when LaTeX is installed), `dist/<name>-paper.zip`, and `reports/paper-report.md`, which lists what was
verified, what could not be run, the referee's scores, and what to check before you submit.

Useful settings (`--set name=value`):

| Setting | Meaning |
|---|---|
| `experiments` | `run` (default): agents run experiments using the project's own code. `existing`: only use results you already have (`results_dir=...`). `none`: no empirical claims. |
| `experiment_minutes`, `max_experiments` | Limits per experiment and on their number (defaults 20 and 6). |
| `approve` | `ask` (default): stop for your approval of the experiment plan and of the results. `auto`: no stops. |
| `bib` | Your own `.bib`; its entries are always citable. |
| `lit_search` | `on` (default) searches OpenAlex and arXiv; `off` cites only from your `.bib`. |
| `sources` | Outputs of earlier `paper2skill` / `paper2mcp` / `paper2agent` runs: paper skills become reference material, tested tool servers can serve as baselines. |
| `template` | Your venue's LaTeX template (see `presets/project2paper/template.tex` for the placeholders). |
| `venue`, `authors`, `notes`, `ai_disclosure` | Target venue and length, author line, your guidance, and whether to include the short AI-assistance paragraph. |

Things to know:

- With `experiments=run`, agents execute code from the project on your machine, but only after you
  approve the experiment plan. Use it on projects you trust, or choose `existing` / `none`.
- The result is a checked draft, not a finished submission. You are the author: read it, re-run the key
  experiments, open the cited papers, and follow your venue's policy on AI assistance.
- Agents running through an API key can only write the files their task owns; agents running through
  Claude Code are told the same rule but it is not enforced by the tool.

## Paper2Agent workflows

```bash
project2paper run paper2mcp -p runs/TISSUE_Agent --set repo_url=https://github.com/sunericd/TISSUE -v
project2paper run paper2mcp -p runs/Scanpy_Agent --set repo_url=https://github.com/scverse/scanpy \
  --set tutorial_filter="Preprocessing and clustering"
project2paper run paper2skill -p runs/tissue-skill --set paper=~/papers/tissue.pdf --set skill_name=tissue
project2paper run paper2agent -p runs/tissue --set paper=~/papers/tissue.pdf --set skill_name=tissue \
  --set repo_url=https://github.com/sunericd/TISSUE
```

| Workflow | What it does | Upstream source |
|---|---|---|
| `paper2mcp` | Research code repo → tested MCP server ZIP (Python, R and CLI routes) | `skills/paper2agent/paper2mcp` |
| `paper2skill` | Paper PDF + supplements → reviewed, verified paper skill folder | `skills/paper2agent/paper2skill` |
| `paper2agent` | Both at once, combined into `dist/<project>-agent/{skill,mcp}` | `skills/paper2agent/SKILL.md` |
| `codebase_audit` | Non-science example: per-module reviews → patches → independent QA | — |
| `smoke` | Two real agents (writer + independent checker) to prove a setup | — |

Upstream role prompts, stage prompts and checker scripts are vendored unchanged in `presets/`
(MIT, © 2025 Jiacheng Miao). The paper reports about 45 minutes and $13–14 per repository for
Paper2MCP. To run the original skill directly inside Claude Code instead, use
`./setup.sh --install-skill`, then `/paper2agent`.

| Paper2Agent concept | project2paper |
|---|---|
| Orchestrator | `Engine` (deterministic Python) plus a coordinator agent for judgement-heavy stages |
| Sub-agent = fresh session, role prompt, tool list | `agents:`; one new session per attempt |
| Steps in order, parallel within a step | `stages:` are barriers; tasks inside run concurrently |
| One executor per tutorial, one verifier per module | `foreach:` fan-out over a list an earlier step wrote |
| Verifier must differ from every implementer | `independent_from:` (different agent and session) and `pairs_with:` |
| Exclusive file ownership | `owns:`; overlaps inside a stage are rejected before launch |
| Bounded retries | `retries:`, with the rejection reason fed back |
| Blocked work is not retried; failures become exclusions | handoff `status: blocked`; `on_failure: exclude` |
| Run ledger with hashes | `reports/agent-runs.json` (upstream schema 1) |
| Phase gates | stage `gates:` call the upstream `verify_workflow.py` and `paper_bundle.py verify --strict` |
| Python / R / CLI routes | stage 0 exports `${route}`; specialists reload with that route's role files |
| Resume | finished work is skipped while its recorded file hashes still match |

## Build your own workflow

Copy `workflows/_template.yaml`; it documents every field.

```yaml
agents:
  security_reviewer: {role: reviewer, system_prompt: "...", tools: [Read, Grep, Glob], model: "openai:MODEL"}
  qa_verifier:       {role: verifier, system_prompt: "..."}

stages:
  - id: review
    tasks:
      - id: security_review
        agent: security_reviewer                         # who
        foreach: {file: reports/modules.json, path: modules, key: id}   # one assignment per module
        owns: ["reviews/${key}/security.json"]           # what it may write
        expects: ["reviews/${key}/security.json"]        # what must exist afterwards
        checks: [{json: "reviews/${key}/security.json", where: findings}]
        prompt: |
          Review module ${key} (${item.paths|json}) ...
```

- **Estimates:** give a task `estimate: {minutes, input_tokens, output_tokens, cached, fanout}` (typical
  values for one assignment) and the workflow `estimate: {scale: {time: [lo, hi], tokens: [lo, hi]}}` to
  get time and cost ranges for your own workflows.
- **Run options:** `--set k=v`, `--assign TASK=AGENT`, `--model AGENT=provider:model`, `--provider NAME`,
  `--max-usd`, `--max-tokens`, `--max-parallel N`, `-v`, `--from-stage`, `--only-stage`,
  `--retry-excluded`, `--no-resume`, `--backend mock` (no model calls: it exercises the wiring of your
  own workflow, and stops at the first content check in workflows such as project2paper; use
  `project2paper plan` to preview those). Running the same command again resumes. If a provider's usage or
  rate limit is reached mid-run, the run pauses with a message and continues from there next time. `project2paper status -p DIR` summarises the ledger.
- **Task fields:** `agent`, `prompt` or `run`, `foreach`, `depends_on`, `owns`, `report`, `expects`,
  `checks`, `retries`, `on_failure` (stop | exclude | continue), `independent_from`, `pairs_with`.
- **Stage fields:** `gates`, `marker`, `max_parallel`, `exports`, `write_completion`.
- **Check kinds:** `exists`, `json` (`where` with `equals` / `in` / `nonempty`), `cmd`.
- **Agent fields:** `role`, `kind` (llm | shell), `system_prompt`, `system_prompt_file` (path or list),
  `tools`, `model`, `max_turns`, `max_budget_usd`, `mcp_servers`, `env`.
- **Templates:** `${var}`, nested `${a.${b}}`, filters `|stem |basename |slug |lower |upper |json`,
  builtins `${project_root} ${workflow_dir} ${invocation_dir} ${python} ${key} ${item.*}`. Shell steps,
  checks and agents' shell commands also see every variable as `$P2P_<name>`.
- **Tools.** On API providers agents get `Read`, `Write`, `Edit`, `Bash`, `Glob`, `Grep` and `WebFetch`,
  executed locally, plus `Finish` for the handoff. `WebSearch` and `mcp_servers` are available on the
  Claude Code provider only.

## Tests

```bash
pytest -q        # no model calls, no network
```

Agents are simulated; everything else is real: scheduling, fan-out, ownership, retries, exclusions,
independence, resume, the upstream Paper2Agent checkers, the provider wire formats and login flows
(against a local stand-in server), and project2paper's citation, number and LaTeX checks including a
real PDF build when LaTeX is installed.

## Limits

- OpenAI, Gemini, OpenRouter and Anthropic-key runs were tested against a local stand-in for each API
  format, not against the live services. The Claude Code provider was tested live. Run
  `project2paper doctor --live` after connecting a provider.
- Literature search needs this machine to reach `api.openalex.org` and `export.arxiv.org`.
- Extended thinking / reasoning-effort settings are not passed to API providers.
- Windows runs natively through Git Bash (set `PROJECT2PAPER_BASH` to choose another bash). The test suite
  passes on Windows 11; long agent runs there were tested with the Claude Code provider only.

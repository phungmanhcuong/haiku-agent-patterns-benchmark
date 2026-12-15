# Glossary

Terms as they are used in this repository. Where a term has a wider meaning elsewhere, the definition here is the one
the numbers refer to.

## The setups (arms)

| Term | Definition |
|---|---|
| **Arm** | One of the five setups compared. Every arm uses the same model, sandbox, time limit and hidden tests; only the way the work is organised differs. |
| **Single agent** (`agent`) | One Claude Code session (`claude -p`) with all tools (read, edit, shell). It plans, edits and tests by itself in one conversation. |
| **Workflow** (`workflow`) | A fixed pipeline where **code**, not the model, decides every step. The model has no tools: it names the files it wants, the code pastes them into the prompt, the model returns edits, the code applies them and runs one check, then up to 3 (L0) or 6 (L3) fix rounds. |
| **Orchestrator** (`orchestrator`) | A **lead** that cannot edit files hands self-contained subtasks to **workers**, checks each result itself and sends fix requests. It may run workers one after another or in parallel, as it judges. |
| **Parallel workers** (`parallel`) | A stricter orchestrator: the lead splits the change into 2–4 parts with **disjoint file ownership**, starts all workers **in one message** so they run at the same time, then integrates, runs the tests and sends at most 2 **fix waves**. |
| **Step runner** (`steps`) | Plan first, then execute: a **planner** writes a fixed list of 3–8 steps; a **runner** executes each step as a fresh model call that sees only its step, and keeps the step only if its checks pass and a **reviewer** approves. |

## Roles inside a setup

| Term | Definition |
|---|---|
| **Lead** | The top-level session in the orchestrator and parallel arms. Edit and Write tools are disabled for it; it reads code, plans, delegates, and runs the tests. |
| **Worker** | A subagent that receives one subtask from the lead, edits only the files it is given, runs the checks it is given, and reports back. Defined in `worker.md`. |
| **Subagent** | A separate Claude session started from inside another one through Claude Code's Agent tool. It starts with no context and returns only its final reply to the caller. |
| **Subagent type** | The name of a subagent definition (for example `worker`). A subagent started without a type uses Claude Code's general-purpose subagent, which may use a different model. |
| **`model: inherit`** | A setting in a subagent definition that makes it use the same model as the session that started it. |
| **Disjoint file ownership** | No two workers may edit the same file. Each worker's brief lists the files it owns. This prevents conflicting edits when workers run at the same time. |
| **Fix wave / fix round** | One more round of work after the tests show something is broken. Parallel: up to 2 waves, each started in one message. Workflow: up to 3 or 6 rounds. |
| **Planner** | In the step runner, the model call that writes the plan (steps, allowed files, check commands). It may read and run commands but not edit. |
| **Reviewer** | In the step runner, a read-only model call that approves or rejects each step's diff. |

## Tasks and runs

| Term | Definition |
|---|---|
| **Ladder** | A set of tasks of similar size. L0: 15 small task types. L1 (multi-file fixes) and L2 (very long tasks) were planned but never ran. L3: 15 long features in large repositories. |
| **Task / rung** | One problem on a ladder. On L3 a task is one real upstream pull request, named by an id such as D2 (Django) or P1 (mypy); see `results/l3_tasks.json`. |
| **Spec (TASK.md)** | The written task given to the model: the required behaviour and the public names the tests use, not the implementation. |
| **Base commit** | The repository state the model starts from: the commit just before the upstream pull request. |
| **Run** | One attempt by one arm at one effort on one task, in a fresh workspace. Each task was attempted up to 3 times per arm and effort on L3 (runs 1–3) and up to 5 times on L0. |
| **Hidden tests** | The upstream tests of the pull request. The model never sees them; they are added to its finished repository only for scoring. |
| **F2P (fail-to-pass) tests** | Hidden tests that fail on the base commit and pass with the upstream fix: they check the new behaviour. |
| **P2P (pass-to-pass) tests** | Existing tests of the touched modules that already pass on the base commit: they check nothing old was broken. |
| **Controls** | Checks run on every task before any model run: the base commit must fail the hidden tests, the upstream fix must pass them. A task that fails its controls is replaced. |
| **Time limit** | The wall-clock cap per run: 2 hours on L3. |

## Scores

| Term | Definition |
|---|---|
| **PASS** | Every hidden test (all F2P and all P2P) passes. |
| **FAIL** | The run finished and at least one hidden test fails. |
| **Pass rate** | PASS runs divided by scored runs in a cell. |
| **Partial credit** | The share of F2P tests a run passes (0–100%), averaged over runs. Shows how close failed runs came. |
| **Near miss** | A failed run that passed at least 75% of the F2P tests. |
| **Broke existing tests** | A failed run with at least one P2P test failing. |
| **Tasks solved** | The number of distinct tasks with at least one PASS run in a cell, out of the tasks that cell reached. |
| **No result** | A run that ended without a score (rate limit, server error, empty reply, scorer error, stopped by the operator). Not counted as FAIL; rerun or left out. |
| **Excluded run** | A scored run left out of all tables. Here: any run in which at least one model call was answered by a model other than Haiku 5.5 (`excluded=non-haiku-call` in `runs.csv`). |
| **95% CI (Wilson interval)** | The range the true pass rate lies in with 95% confidence, given the number of runs. When two cells' intervals overlap, their difference may be noise. |
| **Cell** | One combination of ladder, arm and effort, such as "L3 · parallel · low". |
| **Partial cell** | A cell with fewer runs than planned because its effort was stopped early (high, xhigh, max). |

## Effort, tokens and cost

| Term | Definition |
|---|---|
| **Effort** | How much the model is asked to think before answering: low, medium, high, xhigh, max. Higher effort means more output and reasoning tokens per call. Set per run by the recording proxy. |
| **Model call / request** | One request to the model API. A run makes many: every turn of an agent and every subagent turn is a call. |
| **Prompt size** | Input tokens of one call, including cached tokens: system prompt, conversation so far, tool results. |
| **100K line / long-prompt rate** | Calls whose prompt exceeds 100,000 tokens are billed at 5× the normal per-token price in this cost model. "Calls >100K tok" is the share of calls above that line. |
| **Cache read / cache write** | Prompt tokens served from or written to the prompt cache. Reads cost 0.1× and writes 1.25× the normal input price. |
| **List-price equivalent** | Cost computed from recorded token counts and published per-token prices ($0.10 input, $0.50 output per 1M tokens for Haiku 5.5, with the multipliers above). Not an invoice. |
| **Cost per pass** | Total cost of all runs in a cell divided by the number of PASS runs. The price of one solved task, including the failed attempts. |
| **Median time** | Middle value of run wall-clock time in a cell, from start to the end of the agent's work (scoring not included). |
| **Asked vs answered model** | The model named in a request, and the model the API reports in its reply. They are checked per call; any mismatch excludes the run. |

## Harness and safety

| Term | Definition |
|---|---|
| **Recording proxy** | A local pass-through HTTP proxy between Claude Code and the API (`harness/recproxy.py`). It forwards every request unchanged, sets the effort, and logs only metadata: run tag, asked and answered model, tokens, status, timings. |
| **Sandbox** | The isolated environment of each run: an unprivileged user in a systemd unit with a read-only system, only the workspace writable, private /tmp, no new privileges, and memory, CPU and time limits. |
| **Gate** | The admission check before a run starts: fewer than N active runs, enough free memory, random start delay. |
| **Bypass mode** | `--dangerously-skip-permissions`: Claude Code runs tools without asking. Used here only inside the sandbox. |
| **Deny rule** | An entry in `permissions.deny` in `.claude/settings.json` that blocks a tool use, such as `Read(./secrets.json)`. It applies in bypass mode too. |
| **Ask rule** | An entry in `permissions.ask` that makes Claude Code ask before a tool use, such as `Bash(git push*)`. |
| **Hook** | A command Claude Code runs at a fixed point (before a tool call, when Claude wants to stop, and others), configured in `settings.json`. |
| **Stop hook** | A hook that runs when Claude wants to end its turn. `templates/.claude/hooks/stop-gate.sh` runs the tests and returns exit code 2 while they fail, which sends the output back and keeps Claude working; the second attempt in a row may stop. |
| **PreToolUse guard** | A hook that inspects each tool call before it runs and blocks destructive commands. A safety belt, not a complete defence. |
| **Full check** | In the step runner, a test command that passes before any change and must keep passing after every step. |
| **Step check (`verify_cmd`)** | In the step runner, the command that proves one step is done. It must fail before the step and pass after it. |
| **Headless run** | Claude Code started non-interactively with `claude -p "<task>"`, usually with JSON output and caps (`--max-turns`, `--max-budget-usd`). |

# Agent patterns benchmark: single agent vs workflow vs orchestrator vs parallel workers vs step runner

Five ways to run the same model (Claude Haiku 5.5, via the Claude Code CLI) on real coding tasks, compared on pass
rate, tokens, time and cost. 887 scored runs, December 2026.

**Short answer**

- **Small fixes:** one agent at low effort. It is the cheapest per pass, and more effort did not buy more passes.
- **Long, multi-file features in large repos:** a lead that cannot edit, plus workers. Parallel workers and an
  orchestrator solved as many tasks as a single agent (49% at low effort) for about a third of the cost per pass
  ($0.12 vs $0.34), because each call carries a small prompt instead of the whole conversation.
- **Effort:** keep it low. On the long tasks, max effort cost about 6× more per pass than low, with a pass rate inside
  low's 95% interval.
- **Avoid on large codebases:** a fixed code-driven workflow that pastes files into every prompt (81% of its calls went
  over 100K tokens), and a plan-then-execute step runner (11–20% pass; one wrong plan step blocks the rest).

**Practical guide:** [BEST-PRACTICES.md](BEST-PRACTICES.md) (which setup for which task, context, effort, quality gates,
safety, model pinning, running many sessions) and ready-to-copy files in [`templates/`](templates/). Terms are defined in
[GLOSSARY.md](GLOSSARY.md).

This is an incomplete study: the runs were stopped early (see [Limits](#limits)). Treat the numbers as evidence for
these patterns on this model and these tasks, not as a general ranking.

## The five setups

All use the same model, the same sandbox, the same time limit and the same hidden tests.

| Setup | What it is | Files |
|---|---|---|
| **agent** | One `claude -p` session with all tools. | (command only, see `harness/run_one.sh`) |
| **workflow** | Code decides every step; the model has no tools. Plan which files to read → code pastes them → model writes edits → code applies them and runs one check → up to 3 (L0) or 6 (L3) fix rounds. | `arms/workflow/workflow.py` |
| **orchestrator** | A lead with no edit tools hands self-contained subtasks to `worker` subagents, checks each result, sends fix requests. | `arms/orchestrator/` |
| **parallel** | Like the orchestrator, but the lead splits the change into 2–4 parts that own **disjoint files** and starts **all workers in one message**, then integrates, runs the tests, and sends at most 2 fix waves. | `arms/parallel/` |
| **steps** | A planner call writes a JSON plan of 3–8 steps, each with a goal, allowed files and a check command; a runner does one step per fresh model call (no shell) and keeps a step only if its check, all earlier checks and a full test command pass, plus a reviewer approval. | `arms/steps/` (the runner itself, `run.py`, is not included) |

## Tasks

- **L0 – small tasks:** 15 short task types (codebase Q&A, bug fix, small feature, writing tests, debugging, code
  review, refactor, build repair, docs, a mini project, a race condition, an OSS issue, and others).
- **L3 – long features in large repos:** 15 real pull requests merged upstream after mid-October 2026, each touching ≥3
  source files or ≥150 lines, in Django (534K lines of Python), SymPy (819K), mypy (192K), pylint (139K), pytest
  (119K) and Werkzeug (38K). The model gets the repository at the commit before the PR and a written spec (behaviour
  and public names, not the implementation). The upstream tests are hidden and added only for scoring: **PASS** = all
  hidden tests pass; **partial credit** = share of the new (fail-to-pass) tests that pass. Time limit 2 hours.
  Every task passed its controls first (base commit fails, upstream fix passes). List: `results/l3_tasks.json`.
- L1 and L2 ladders were planned but never ran.

## Results

### L3: long features in large repos

| Arm · effort | Runs | Pass | 95% CI | Partial credit | Tasks solved | Cost / pass | Median time | Calls >100K tok |
|---|---|---|---|---|---|---|---|---|
| agent · low | 45 | 49% | 35%–63% | 83% | 8/15 | $0.337 | 8.3 min | 30% |
| agent · high | 35 | 46% | 30%–62% | 79% | 7/15 | $0.965 | 12.5 min | 51% |
| agent · max | 36 | 47% | 32%–63% | 83% | 8/15 | $2.06 | 25.9 min | 55% |
| orchestrator · low | 37 | 49% | 33%–64% | 80% | 7/15 | $0.122 | 5.2 min | 4% |
| orchestrator · high | 20 | 50% | 30%–70% | 86% | 7/12 | $0.517 | 12.8 min | 15% |
| orchestrator · max | 16 | 56% | 33%–77% | 83% | 6/10 | $2.93 | 30.9 min | 36% |
| parallel · low | 43 | 49% | 35%–63% | 79% | 8/15 | $0.117 | 4.0 min | 1% |
| parallel · high | 32 | 50% | 34%–66% | 83% | 7/15 | $0.436 | 9.0 min | 10% |
| parallel · max | 31 | 45% | 29%–62% | 84% | 9/15 | $3.77 | 39.6 min | 37% |
| workflow · low | 45 | 33% | 21%–48% | 60% | 6/15 | $2.38 | 2.8 min | 81% |
| workflow · high | 44 | 39% | 26%–53% | 58% | 6/15 | $3.19 | 8.0 min | 77% |
| workflow · max | 8 | 12% | 2%–47% | 12% | 1/8 | $47.29 | 119.5 min | 84% |
| steps · low | 45 | 11% | 5%–23% | 25% | 4/15 | $0.471 | 4.5 min | 0% |
| steps · high | 42 | 17% | 8%–31% | 36% | 4/15 | $1.05 | 16.1 min | 3% |
| steps · max | 10 | 20% | 6%–51% | 21% | 2/10 | $4.21 | 35.3 min | 21% |

*Partial credit* is the mean share of the new hidden tests passed. *Tasks solved*: tasks with at least one passing run
out of the tasks the cell reached. *Calls >100K tok*: share of model calls with a prompt over 100K tokens, which are
billed at the long-prompt rate.

### L0: small tasks

| Arm · effort | Runs | Pass | 95% CI | Cost / pass | Median time |
|---|---|---|---|---|---|
| agent · low | 63 | 94% | 85%–98% | $0.024 | 1.8 min |
| agent · medium | 38 | 97% | 87%–100% | $0.057 | 2.5 min |
| agent · high | 25 | 100% | 87%–100% | $0.093 | 3.7 min |
| agent · xhigh | 7 | 100% | 65%–100% | $0.118 | 7.1 min |
| agent · max | 3 | 100% | 44%–100% | $0.296 | 9.1 min |
| orchestrator · low | 59 | 95% | 86%–98% | $0.048 | 2.4 min |
| orchestrator · medium | 36 | 100% | 90%–100% | $0.118 | 4.2 min |
| orchestrator · high | 23 | 96% | 79%–99% | $0.319 | 3.9 min |
| orchestrator · xhigh | 7 | 86% | 49%–97% | $0.182 | 10.2 min |
| orchestrator · max | 3 | 100% | 44%–100% | $0.378 | 14.8 min |
| workflow · low | 61 | 87% | 76%–93% | $0.150 | 1.8 min |
| workflow · medium | 38 | 84% | 70%–93% | $0.153 | 2.2 min |
| workflow · high | 24 | 88% | 69%–96% | $0.213 | 4.0 min |
| workflow · xhigh | 7 | 100% | 65%–100% | $0.143 | 8.5 min |
| workflow · max | 4 | 50% | 15%–85% | $1.65 | 44.5 min |

### By effort

| Ladder · effort | Runs | Pass rate | Cost / pass | Median time | Total cost |
|---|---|---|---|---|---|
| L0 · low | 183 | 92% | $0.072 | 1.8 min | $12 |
| L0 · medium | 112 | 94% | $0.107 | 2.5 min | $11 |
| L0 · high | 72 | 94% | $0.203 | 3.7 min | $14 |
| L0 · xhigh | 21 | 95% | $0.146 | 8.5 min | $3 |
| L0 · max | 10 | 80% | $0.666 | 20.4 min | $5 |
| L3 · low | 215 | 38% | $0.618 | 4.5 min | $50 |
| L3 · high | 173 | 38% | $1.35 | 11.5 min | $89 |
| L3 · max | 101 | 43% | $3.95 | 33.0 min | $170 |

Rows with few runs (xhigh, max, and high on some cells) are partial: those efforts were stopped early.

## Why the teams are cheaper on large repos

Median prompt size per model call on L3 at low effort: steps 18K tokens, parallel 26K, orchestrator 34K, single agent
77K, workflow 147K. A single agent carries everything it has read and run in one conversation; the team lead keeps only
the plan and test results, and each worker sees only its own files. Same pass rate, far smaller prompts.

## How to use the parallel-workers pattern

1. Put `arms/parallel/worker.md` in `.claude/agents/worker.md` (repo) or `~/.claude/agents/worker.md`.
2. Start the lead with the prompt added and edits turned off:
   ```bash
   claude --append-system-prompt "$(cat arms/parallel/lead.md)" --disallowedTools Edit Write NotebookEdit
   ```
3. Use low effort (`/effort low`) and give it the task.

Keep `model: inherit` in `worker.md` and tell the lead to call the `worker` agent type. In this study, a subagent
started without naming the type ran as the general-purpose subagent, which asked for a different model (Sonnet 5.5);
runs with any such call are excluded.

Use the orchestrator instead when the parts depend on each other or must be done in order.

## Method

- Every model call went through a local recording proxy (`harness/recproxy.py`) that forwards requests unchanged and
  logs only metadata: tag, asked and answered model, effort, token usage, status, timing. It sets the effort level per
  run. No prompts, outputs or credentials are logged.
- Each run is a fresh workspace and home directory in a systemd sandbox (`harness/run_one.sh`): read-only system,
  only the workspace writable, CPU, memory and time limits. Scoring runs in a separate sandbox (`harness/ladder_L3.sh`).
- A host-wide gate (`harness/gate.sh`) caps concurrent runs.
- Cost is a **list-price equivalent** computed from recorded token use: $0.10 / $0.50 per 1M input / output tokens,
  ×5 for prompts over 100K tokens, cache writes ×1.25, cache reads ×0.1. Not an invoice. Total for the included runs:
  about $355.
- 95% intervals are Wilson score intervals. No paired per-task tests were run.

## Limits

- Stopped early: L1 and L2 never ran; L0 reached 183/225 runs at low and 112/225 at medium effort; high, xhigh and max
  were stopped part-way, so those cells are partial.
- One model (Haiku 5.5), 15 long tasks, about 45 runs per L3 cell: pass-rate gaps of a few points are noise. The cost
  gaps are large and consistent.
- 16 runs that made any call to a model other than Haiku 5.5 are excluded (listed in `runs.csv` with
  `excluded=non-haiku-call`). Runs cut off without a result are not counted. Step-runner runs planned with a first,
  faulty planner prompt (tests before implementation) were set aside.
- The harness scripts document exactly what ran; they are not a turnkey package (they expect the task repositories,
  their Python environments, systemd and the Claude Code CLI). Host-specific paths are replaced by variables such as
  `$WVA_ROOT`, `$WVA_L3`, `$DATA`, `$RUN_USER`.

## Files

| Path | Contents |
|---|---|
| `results/runs.csv` | One row per scored run: ladder, effort, arm, task, run, status, partial credit, time, requests, tokens, cost, tool calls, models answered, exclusion. |
| `results/summary.json` | The aggregated tables above. |
| `results/report.html` | The same results as a single-page report. |
| `results/l3_tasks.json` | The 15 L3 tasks: upstream repo, PR number and title, base and merge commits, files changed, hidden test files. |
| `arms/` | Prompts and code of each setup. |
| `harness/` | Run sandbox, recording proxy, scoring, result recording, concurrency gate. |
| `analysis/` | Scripts that produced `summary.json` and `runs.csv`. |
| `GLOSSARY.md` | Definitions of every term used (arms, roles, scores, cost terms, harness). |
| `BEST-PRACTICES.md` | How to apply the results, with the numbers behind each rule. |
| `templates/` | `.claude/settings.json` (deny rules + Stop hook), `hooks/stop-gate.sh`, `agents/worker.md`, both lead prompts, `run-headless.sh`. |

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) has the setup and the checks. Security: [SECURITY.md](SECURITY.md).

## License

Code and prompts: MIT (see `LICENSE`). Task metadata refers to public upstream pull requests of the projects named
above, under their own licenses.

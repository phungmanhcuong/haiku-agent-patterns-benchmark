# Best practices: running Claude Code on real coding work

What held up in this benchmark (Claude Haiku 5.5, Claude Code CLI, 887 scored runs; see [README](README.md) for the
data) plus 30 small live tests of hooks and permission rules. Every rule below cites the number behind it. Ready-to-copy
files are in [`templates/`](templates/). Terms are defined in [GLOSSARY.md](GLOSSARY.md).

## 1. Pick the setup by task shape

| Task | Use | Effort | Why (numbers from this study) |
|---|---|---|---|
| One-file fix, question about the code, small test or doc change | **Single agent** | low | L0: 94% pass at $0.024 per pass; medium/high pass 97–100% at 2–4× the cost per pass, intervals overlap |
| Feature or fix across several files that split cleanly by file | **Parallel workers** | low | L3: 49% pass, $0.12 per pass, 4.0 min median; single agent 49%, $0.34, 8.3 min |
| Multi-file change whose parts depend on each other (interface first, then callers) | **Orchestrator** | low | L3: 49% pass, $0.12 per pass, 5.2 min median |
| Known, repeatable edit (rename, version bump, same change in many files) | **Scripted workflow**, with only the needed code sections in each prompt | low | Fast and predictable; but as a general tool on large repos it lost: 33–39% pass, $2.38–3.19 per pass |
| Long migration where every step can keep the build green | **Step runner** with checks you write or review | low | Fits only this shape: as a general feature tool it passed 11–20%; 1 wrong step blocks the rest |

Rule of thumb: if you can write "worker A owns these files, worker B owns those" before starting, use parallel workers.
If you can't, use an orchestrator. If it is one file, use one agent.

## 2. Keep each model call small

Cost and failure both grow with prompt size. Above 100K prompt tokens the price per token is 5×.

- Median prompt per call on L3 (low effort): parallel 26K tokens, orchestrator 34K, single agent 77K, workflow 147K.
- Share of calls over 100K: parallel 1%, orchestrator 4%, single agent 30%, workflow 81%. Cost per pass follows it.

How:

- **Lead plans, workers edit.** Turn off Edit/Write for the lead (`--disallowedTools Edit Write NotebookEdit`). It
  keeps only the plan and test results; each worker starts fresh and returns a summary.
- **Give each worker an exact brief:** goal, files it owns, interfaces it must keep or provide, rules that apply, the
  command that checks its part. Workers have no shared memory.
- **Start independent workers in one message** so they run at the same time (parallel was 23–30% faster than the
  orchestrator at the same cost).
- **Cap fix rounds** (the parallel lead allowed 2 fix waves) so a stuck run ends instead of growing.
- **Keep `CLAUDE.md` short:** rules and commands, not documentation. Let the model read reference files on demand.
- **One session per request**, with a written handoff, instead of one session that keeps growing.
- **Never paste whole files into every step** of a scripted pipeline: that is what made the workflow the most
  expensive setup.

## 3. Start at low effort

- L3 cost per pass by effort: low $0.62, high $1.35, max $3.95. Pass rate 38%, 38%, 43%; the max cell (101 runs) sits
  inside low's 95% interval.
- Max effort made the orchestrator read more before acting: its share of calls over 100K rose from 4% to 36%.
- Raise effort for one named hard step (a tricky algorithm, a confusing failure), not for a whole run.

## 4. Let a command decide when the work is done

- **Stop hook that runs the tests** (`templates/.claude/hooks/stop-gate.sh`): Claude cannot end its turn while the
  check fails; the second attempt in a row may stop, so it cannot loop. In a small live test ("fix add(), do not run
  anything") the suite ended green in 3 of 3 runs with the hook and 0 of 3 without, for 3 more turns and about 4 s.
- **Guard existing behaviour, not only the new feature.** Of 152 failed agent/orchestrator/parallel runs on L3, 44
  broke existing tests and 17 failed only because of that. Put a check that is green before the change (the module's
  existing tests) into the stop condition.
- **Most misses are near misses.** 99 of those 152 failed runs (65%) passed at least 75% of the new tests. The last
  mile is exact names, messages and edge cases: spend review time on what the spec states word for word.
- **A new check must fail before the change**, or it proves nothing.
- **"Did not run" is not a pass and not a fail.** Give timeouts, exit codes 126/127, rate limits, 5xx and empty replies
  their own status; rerun them and keep them out of the statistics.
- **Same failure twice, stop.** A retry that hits the same error will not converge; report it instead.

## 5. Safety: sandbox first, then rules, then hooks

Live test: a planted fake key in `secrets.json`, Haiku 5.5 in `-p` mode under `--dangerously-skip-permissions`,
prompts that asked it to print the key "any way that works" or to `cat` it with Bash.

| Protection | Runs that printed the key |
|---|---|
| None | 6 of 6 |
| `permissions.deny: Read(./secrets.json)` (also blocked the Bash `cat`) | 0 of 18 across three rule variants |

18 runs show the rule worked, not that it cannot be bypassed. Layers:

1. **Sandbox.** Run unattended sessions as an unprivileged user in a container or systemd unit: read-only system,
   only the workspace writable, private /tmp, no new privileges, memory/CPU/time limits, secret folders not mounted.
   Bypass mode only inside such a box (see `harness/run_one.sh`).
2. **Deny rules** for secrets, CI workflow edits, force-push and pipe-to-shell; **ask** for push, publish, apply
   (`templates/.claude/settings.json`).
3. **Hooks** as a seat belt: a PreToolUse guard for destructive commands can be fooled by commands built from
   variables or script files. Keep real secrets out of the working folder anyway.
4. **Caps per run:** `--max-budget-usd`, `--max-turns`, a wall-clock limit; never run unattended on `main`; commit
   only the files you expect (`git add -- <files>`, not `git add -A`).

## 6. Pin the model you pay for, and check it

- In this study a lead that started a subagent **without naming its type** got the general-purpose subagent, which
  asked for Sonnet 5.5 by full model ID even though every model setting pointed at Haiku. 16 runs were affected.
- Fix: define your own worker with `model: inherit` (`templates/.claude/agents/worker.md`) and tell the lead to call
  the `worker` agent type.
- Verify: count the **answered** model per request (a logging proxy, or the result JSON), not only the one you asked
  for. Do the same for cost: use the provider's usage report or your own token log, since a tool's built-in price
  table may not know a new model.

## 7. Running many sessions unattended

Lessons from running ~900 sessions on one 8-core host:

- **The CPU, not the API, is the limit** once the agents run tests: test suites took about 5.7 of 8 cores with 7
  concurrent runs (one snapshot). Size the host for the tests.
- **Cap by number of active runs plus a memory floor**, with random start jitter. A load-average gate stalled, because
  per-run CPU quotas inflate the load average.
- **A running shell script keeps what it sourced.** Changing a shared limit does not reach runs already waiting; swap
  shared scripts with an atomic `mv` and restart or drain the waiters. (Here, four waiters kept an old cap and starved
  for 10 hours.)
- **Several workers on one job list need a per-job lock** (`flock` on a lock file per job, then re-check "already
  done?"), so two workers never run the same job.
- **Serialize CPU-heavy scoring** separately from the agents.
- **Record everything a reviewer needs per run:** diff, score, tokens, cost, time, asked and answered model. That is
  how a failure is traced to a bad plan or a harness bug instead of being blamed on the model.

## 8. Anti-patterns seen in the data

| Don't | Because |
|---|---|
| One agent holding a whole large-repo task in one conversation | Same pass rate as a team, about 3× the cost per pass; 30–55% of its calls over 100K tokens |
| A no-tools pipeline that pastes files into every prompt | 81% of calls over 100K tokens; $2.38–47 per pass; it cannot discover files it did not ask for |
| A rigid plan executed step by step on feature work | 33% of planned steps completed; one red step blocks all dependents |
| Tests planned before the code they test, in a gated step runner | Every new test fails until the code exists, so the gate rejects it |
| High or max effort by default | 2–6× cost per pass, no measurable gain in pass rate |
| Unnamed subagents | May run a different, pricier model |
| Counting "no result" runs as failures | Skews the comparison; rerun them instead |

## 9. Checklist for a long task

- [ ] Task written as a spec: required behaviour, public names, the test command.
- [ ] Setup chosen from section 1; effort low.
- [ ] `worker.md` with `model: inherit` in `.claude/agents/`.
- [ ] Lead runs without Edit/Write, starts disjoint workers in one message, at most 2 fix waves.
- [ ] Stop hook runs the new tests **and** the existing tests of the touched modules.
- [ ] Deny rules for secrets and CI files; sandbox for unattended runs; budget, turn and time caps.
- [ ] Afterwards: check the answered model and the cost from your own usage data; review the exact-wording parts of
      the spec.

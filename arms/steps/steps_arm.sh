#!/bin/bash
# steps arm (L3): the long-task kit v2 runner (run.py, unchanged) driven by a planner call.
# Runs inside the run sandbox as $RUN_USER, cwd = workspace. Usage: steps_arm.sh <rung-folder>
# 1. planner: claude -p (Read/Grep/Glob/Bash, no edits) -> .harness/steps.json   2. python3 run.py --review --keep-going
# 3. clean-up so the delivered repo holds the final files as an uncommitted change against the base commit.
# Logs: $HOME/planner.json, $HOME/harness/ (state, evidence, report, lessons, steps, runner log).
set -u
F=$1; A=$(cd "$(dirname "$0")" && pwd); WS=$PWD; REPO=$WS/$F/repo; T0=$(date +%s); LIM=${WVA_LIMIT:-7200}
mkdir -p $HOME/harness
log(){ echo "$(date +%s) $*" >> $HOME/harness/arm.log; }
git config --global user.email wva@localhost; git config --global user.name wva; git config --global init.defaultBranch main
cd $REPO || exit 3
BASE=$(git rev-parse HEAD); git switch -q -c harness/run; log "base $BASE"; log "planner_md $(sha256sum $A/planner.md | cut -c1-12)"
SCHEMA='{"type":"object","required":["full_check","steps"],"properties":{"full_check":{"type":"string"},"steps":{"type":"array","minItems":1,"items":{"type":"object","required":["id","goal","target","allow","verify_cmd","needs"],"properties":{"id":{"type":"string"},"goal":{"type":"string"},"target":{"type":"string"},"allow":{"type":"array","items":{"type":"string"}},"verify_cmd":{"type":"string"},"needs":{"type":"array","items":{"type":"string"}}}}}}}'
PP="$(cat $HOME/prompt.txt)

The repository root for the plan is $REPO (your current directory). TASK.md: $WS/$F/TASK.md

$(cat $A/planner.md)"
timeout 1500 /usr/bin/claude -p "$PP" --model claude-haiku-5-5 --output-format json --json-schema "$SCHEMA" \
  --setting-sources user --strict-mcp-config --dangerously-skip-permissions \
  --tools Read Grep Glob Bash --allowedTools Read Grep Glob Bash > $HOME/planner.json 2> $HOME/planner.err
log "planner rc=$?"
git reset -q --hard $BASE; git clean -q -fdx -e .harness   # the planner must not change files: undo anything it did
mkdir -p .harness
python3 - "$HOME/planner.json" .harness/steps.json <<'PY' || { log "no plan"; exit 4; }
import json, sys
env = json.load(open(sys.argv[1])); plan = env.get("structured_output")
if not isinstance(plan, dict) or not plan.get("steps"): sys.exit("planner gave no plan: " + str(env.get("result"))[:300])
json.dump(plan, open(sys.argv[2], "w"), indent=1)
PY
cp .harness/steps.json $HOME/harness/steps.json
LEFT=$(( (LIM - ($(date +%s) - T0) - 420) / 60 ))   # keep 7 min for the clean-up and the time limit's margin
log "runner start, minutes=$LEFT"
HARNESS_MODEL=claude-haiku-5-5 HARNESS_RUN_MINUTES=$LEFT CLAUDE_BIN=/usr/bin/claude \
  timeout $(( LEFT * 60 + 300 )) /usr/bin/python3 -u $A/run.py --review --keep-going > $HOME/harness/runner.log 2>&1
RC=$?; log "runner rc=$RC"
if [ $RC -eq 2 ] && grep -q 'full check does not pass before the run' $HOME/harness/runner.log; then
  python3 -c "import json;p=json.load(open('.harness/steps.json'));p['full_check']='';json.dump(p,open('.harness/steps.json','w'),indent=1)"
  log "full check red at base: dropped, runner again"
  LEFT=$(( (LIM - ($(date +%s) - T0) - 420) / 60 ))
  HARNESS_MODEL=claude-haiku-5-5 HARNESS_RUN_MINUTES=$LEFT CLAUDE_BIN=/usr/bin/claude \
    timeout $(( LEFT * 60 + 300 )) /usr/bin/python3 -u $A/run.py --review --keep-going >> $HOME/harness/runner.log 2>&1
  RC=$?; log "runner rc=$RC (second)"
fi
cp -r .harness/state.json .harness/report.md .harness/lessons.jsonl .harness/evidence $HOME/harness/ 2>/dev/null
# delivered result: the final files as an uncommitted change against the base commit, no runner files left
git worktree prune; rm -rf .harness/worktrees
git reset -q --soft $BASE; git rm -r -q --cached --ignore-unmatch .harness; rm -rf .harness
log "done, files changed: $(git diff --cached --name-only | wc -l)"
exit $RC

#!/bin/bash
# run_one.sh <effort> <ladder> <rung-folder> <arm> <k>   (as root)  [L3 copy: arms agent|workflow|orchestrator|parallel|steps]
# One run: fresh workspace + HOME, the arm inside a systemd sandbox on Haiku 5.5 (effort set by the proxy from the tag),
# then scoring (serialized by flock), result.json, workspace removed. Re-running a finished run is a no-op.
set -u
E=$1; L=$2; F=$3; A=$4; K=$5; R=${F%%-*}
B=$WVA_L3; T=$B/tools
RD=$B/effort-$E/arm-$A/$R/run$K; W=$RD/ws; HM=$RD/home
grep -qE '"status": "(PASS|FAIL)"' $RD/result.json 2>/dev/null && exit 0
case $E in low) PORT=8821;; high) PORT=8822;; max) PORT=8823;; esac
source $T/ladder_$L.sh          # defines: SRC (pristine root), LIM (seconds for rung), PYBIN, RO_EXTRA, setup_ws
LIM=$(lim_for $R)
source $T/gate.sh; gate   # wait for room on the host before starting
rm -rf $RD; mkdir -p $W $HM/.claude
setup_ws "$F" "$W"
cp $B/arms/settings.json $HM/.claude/settings.json
TAG=$E.$L-$R-$A-$K
PROMPT=$(prompt_for "$F" "$W")
printf '%s\n' "$PROMPT" > $HM/prompt.txt
[ $A = orchestrator -o $A = parallel ] && { mkdir -p $HM/.claude/agents; cp $B/arms/orchestrator/worker.md $HM/.claude/agents/; }
chown -R $RUN_USER:$RUN_USER $RD
case $A in
  agent)        CMD='exec /usr/bin/claude -p "$(cat $HOME/prompt.txt)" --model claude-haiku-5-5 --output-format stream-json --verbose --setting-sources user --strict-mcp-config --dangerously-skip-permissions --disallowedTools Task Agent WebSearch WebFetch';;
  orchestrator) CMD='exec /usr/bin/claude -p "$(cat $HOME/prompt.txt)" --model claude-haiku-5-5 --output-format stream-json --verbose --setting-sources user --strict-mcp-config --dangerously-skip-permissions --append-system-prompt "$(cat '$B'/arms/orchestrator/lead.md)" --disallowedTools Edit Write NotebookEdit WebSearch WebFetch';;
  parallel)     CMD='exec /usr/bin/claude -p "$(cat $HOME/prompt.txt)" --model claude-haiku-5-5 --output-format stream-json --verbose --setting-sources user --strict-mcp-config --dangerously-skip-permissions --append-system-prompt "$(cat '$B'/arms/parallel/lead.md)" --disallowedTools Edit Write NotebookEdit WebSearch WebFetch';;
  workflow)     CMD='exec /usr/bin/python3 -u '$B'/arms/workflow/workflow.py "$HOME/prompt.txt" "$PWD" '$L;;
  steps)        CMD='exec /bin/bash '$B'/arms/steps/steps_arm.sh '$F;;
esac
date +%s > $RD/start.ts
systemd-run --wait --quiet --collect --unit=wva3-$E-$R-$A-$K --uid=$RUN_USER --gid=$RUN_USER \
  -p Nice=10 -p CPUQuota=200% -p RuntimeMaxSec=$LIM -p MemoryMax=6G -p NoNewPrivileges=yes -p ProtectSystem=strict -p ProtectHome=tmpfs \
  -p ProtectProc=invisible -p PrivateTmp=yes -p TemporaryFileSystem=$DATA:ro -p BindPaths="$W $HM${RW_EXTRA:+ $RW_EXTRA}" \
  -p BindReadOnlyPaths="$B/arms $RO_EXTRA $HOME/.local/share/uv/python $HOME/.local/bin" \
  -p InaccessiblePaths="$HIDDEN_PATHS" \
  -p EnvironmentFile=$CLAUDE_ENV_FILE \
  -p StandardOutput=file:$RD/session.jsonl -p StandardError=file:$RD/stderr.txt \
  --working-directory=$W \
  --setenv=HOME=$HM --setenv=PATH=$PYBIN:/usr/local/bin:/usr/bin:/bin \
  --setenv=ANTHROPIC_BASE_URL=http://127.0.0.1:$PORT/t/$TAG \
  --setenv=ANTHROPIC_MODEL=claude-haiku-5-5 --setenv=ANTHROPIC_SMALL_FAST_MODEL=claude-haiku-5-5 \
  --setenv=ANTHROPIC_DEFAULT_HAIKU_MODEL=claude-haiku-5-5 --setenv=ANTHROPIC_DEFAULT_SONNET_MODEL=claude-haiku-5-5 \
  --setenv=ANTHROPIC_DEFAULT_OPUS_MODEL=claude-haiku-5-5 --setenv=CLAUDE_CODE_SUBAGENT_MODEL=claude-haiku-5-5 \
  --setenv=CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 --setenv=DISABLE_AUTOUPDATER=1 --setenv=API_TIMEOUT_MS=3000000 \
  --setenv=CLAUDE_CODE_MAX_OUTPUT_TOKENS=64000 --setenv=WVA_TAG=$TAG --setenv=WVA_LIMIT=$LIM \
  /bin/bash -c "$CMD"
rc=$?
date +%s > $RD/end.ts; echo $rc > $RD/rc
# scoring: one at a time across all units (CPU-bound)
( flock 9; score_run "$F" "$W" "$RD" ) 9>$B/score.lock.$(( RANDOM % 2 ))
python3 $T/record.py "$RD" "$E" "$L" "$R" "$A" "$K" "$TAG" "$B/effort-$E/proxy/requests.jsonl"
grep -qE '"status": "(PASS|FAIL)"' $RD/result.json 2>/dev/null && rm -rf $W
echo "$(TZ=Asia/Singapore date '+%F %T') $TAG rc=$rc secs=$(( $(cat $RD/end.ts) - $(cat $RD/start.ts) )) $(python3 -c "import json;d=json.load(open('$RD/result.json'));print(d['status'])" 2>/dev/null)"

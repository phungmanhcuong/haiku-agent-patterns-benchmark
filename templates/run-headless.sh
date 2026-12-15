#!/usr/bin/env bash
# Unattended run of the parallel-workers pattern with caps and machine-readable output.
# Usage: run-headless.sh task.md   (run inside a sandbox or a throwaway worktree, never on main)
set -euo pipefail
TASK="${1:?usage: run-headless.sh task.md}"
HERE="$(cd "$(dirname "$0")" && pwd)"
claude -p "$(cat "$TASK")" \
  --model claude-haiku-5-5 --output-format json \
  --append-system-prompt "$(cat "$HERE/prompts/lead-parallel.md")" \
  --disallowedTools Edit Write NotebookEdit WebSearch WebFetch \
  --max-turns 200 --max-budget-usd 5 \
  --setting-sources user,project > result.json
# Decide on .is_error and the exit code, not on the text of the reply.
python3 -c "import json;d=json.load(open('result.json'));print('error' if d.get('is_error') else 'ok', 'cost', d.get('total_cost_usd'), 'turns', d.get('num_turns'))"

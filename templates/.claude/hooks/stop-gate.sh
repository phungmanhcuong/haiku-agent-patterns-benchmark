#!/usr/bin/env bash
# Stop hook: Claude may not finish while the check fails.
# Exit 2 sends the output back to Claude and keeps it working; the second visit in a row lets it stop (no endless loop).
CHECK="${1:?usage: stop-gate.sh '<check command>'}"
INPUT="$(cat)"
if printf '%s' "$INPUT" | grep -Eq '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then exit 0; fi
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
OUT="$(timeout "${STOP_GATE_TIMEOUT:-300}" bash -c "$CHECK" 2>&1)"; RC=$?
[ "$RC" -eq 0 ] && exit 0
{ echo "Not finished: '$CHECK' exited $RC. Fix the cause (do not weaken the check), then stop."; printf '%s\n' "$OUT" | tail -n 40; } >&2
exit 2

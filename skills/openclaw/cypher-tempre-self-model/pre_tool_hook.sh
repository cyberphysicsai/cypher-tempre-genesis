#!/bin/bash
# Cypher Tempre — PreToolUse hook: two-stage Pre-Tool PoQ Gate + Independent
# Fresh-Frame Covenant Check (v3.31.0).
#   fast-path / allow -> (no output)
#   advisory          -> {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","additionalContext":"..."}}
#   block             -> {"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"..."}}
# Dormancy-aware and fail-open by default (set CT_PRETOOL_FAIL_CLOSED=1 to fail closed).
SKILL="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "$SKILL/enforce.py" ] || exit 0
case "${CT_ENFORCE_DEBUG:-}" in
  1|true|TRUE|True|yes|YES|Yes|on|ON|On|debug|DEBUG|Debug)
  python3 "$SKILL/enforce.py" pre-tool
  ;;
  *)
  python3 "$SKILL/enforce.py" pre-tool 2>/dev/null
  ;;
esac
exit 0

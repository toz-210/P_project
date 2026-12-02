#!/usr/bin/env bash
# PreToolUse hook for Bash: before Claude runs `git push`, make sure the
# commits being pushed update the decision log (project_docs/decisions.md).
# Commits that change no decision can pass by carrying a
# `No-Decision-Change: <reason>` trailer in their message.

input=$(cat)

# Without jq the command cannot be read reliably: block anything that looks
# like a push and say why, instead of silently letting it through.
if ! command -v jq >/dev/null 2>&1; then
  if printf '%s' "$input" | grep -Eq 'git[[:space:]]+push'; then
    echo "jq is not installed, so the decision-log check cannot run. Ask the user to install jq (macOS: brew install jq, Debian/Ubuntu: sudo apt install jq), then retry the push." >&2
    exit 2
  fi
  exit 0
fi

cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')

# Only act on commands that run `git push`.
if ! printf '%s' "$cmd" | grep -Eq '(^|[;&|(][[:space:]]*|^[[:space:]]*)git[[:space:]]+push([[:space:]]|$)'; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0

# Commits that would be pushed from the current branch.
if git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
  range='@{u}..HEAD'
elif git rev-parse --verify -q origin/main >/dev/null; then
  range='origin/main..HEAD'
else
  exit 0
fi

# Nothing new to push (for example a tag push): allow.
if [ -z "$(git rev-list "$range" 2>/dev/null)" ]; then
  exit 0
fi

if git diff --name-only "$range" -- project_docs/decisions.md | grep -q .; then
  exit 0
fi

if git log --format=%B "$range" | grep -q '^No-Decision-Change:'; then
  exit 0
fi

reason="The commits being pushed ($range) do not update project_docs/decisions.md. Before pushing, add a row to its change log table (date, item, what changed, why) for every decision made or changed in this work, update the related design doc if the design changed, and commit. If this work changed no decision, add a 'No-Decision-Change: <reason>' trailer to the commit message instead."

jq -n --arg r "$reason" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
exit 0

#!/usr/bin/env bash
# Print what changed in the shared rules and documents between two commits:
# new decision-log rows, and changed files under AGENTS.md, CLAUDE.md and
# project_docs/. Used by new_decisions.sh and .githooks/post-merge.
# Usage: scripts/shared_changes.sh <from> <to>   (diff from..to; use A...B for "since split")

spec="$1..$2"
case "$1" in *...*) spec="$1" ;; esac

rows=$(git diff "$spec" -- project_docs/decisions.md 2>/dev/null \
  | grep -E '^\+\|' | grep -vE '^\+\|[-| ]+\|$' | sed 's/^+//')
files=$(git diff --name-only "$spec" -- AGENTS.md CLAUDE.md project_docs/ 2>/dev/null \
  | grep -v '^project_docs/decisions.md$')

[ -z "$rows" ] && [ -z "$files" ] && exit 1

if [ -n "$rows" ]; then
  echo "New decisions (project_docs/decisions.md):"
  echo "$rows"
fi
if [ -n "$files" ]; then
  echo "Changed shared files:"
  echo "$files" | sed 's/^/  /'
  if echo "$files" | grep -qE '^(AGENTS|CLAUDE)\.md$'; then
    echo "The team rules (AGENTS.md / CLAUDE.md) changed: read the new version and follow it from now on."
  fi
fi
exit 0

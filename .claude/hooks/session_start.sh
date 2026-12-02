#!/usr/bin/env bash
# SessionStart hook: tell Claude about decisions a teammate pushed to main
# that this checkout does not have yet, and about missing tools the other
# hooks need. Whatever this script prints is added to Claude's context.
# It never blocks the session.

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0

if ! command -v jq >/dev/null 2>&1; then
  echo "WARNING: jq is not installed, so the pre-push decision-log check cannot read commands. Ask the user to install jq (macOS: brew install jq, Debian/Ubuntu: sudo apt install jq)."
fi

git rev-parse --git-dir >/dev/null 2>&1 || exit 0

# Never wait for a password prompt; the hook timeout in settings.json bounds the rest.
GIT_TERMINAL_PROMPT=0 git fetch --quiet origin main >/dev/null 2>&1 || {
  echo "Note: could not fetch origin/main, so new teammate decisions were not checked."
  exit 0
}

git rev-parse --verify -q origin/main >/dev/null || exit 0

# Rows added to the decision log on main since this branch split from it.
new_rows=$(git diff HEAD...origin/main -- project_docs/decisions.md 2>/dev/null \
  | grep -E '^\+\|' | grep -vE '^\+\|[-| ]+\|$' | sed 's/^+//')
behind=$(git rev-list --count HEAD..origin/main 2>/dev/null || echo 0)

if [ -n "$new_rows" ]; then
  echo "Teammates recorded these decisions on origin/main that this branch does not have yet (project_docs/decisions.md). Read them before working, follow them, and tell the user about them in your first reply:"
  echo "$new_rows"
  echo "To bring them in, the user can merge or rebase onto origin/main."
elif [ "${behind:-0}" -gt 0 ]; then
  echo "origin/main has $behind commit(s) this branch does not have, with no new rows in the decision log."
fi
exit 0

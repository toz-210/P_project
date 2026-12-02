#!/usr/bin/env bash
# Show decisions and shared documents teammates changed on origin/main that
# this branch does not have yet, and warn when the shared git hooks are not turned on.
# Run it before starting work. Claude Code runs it at session start; AGENTS.md
# tells other coding agents to run it. It never fails.

cd "$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0

if [ "$(git config core.hooksPath)" != ".githooks" ]; then
  echo "WARNING: the shared git hooks are off in this clone. Run scripts/setup.sh once (it turns on the decision-log check before push)."
fi

# Never wait for a password prompt.
if ! GIT_TERMINAL_PROMPT=0 git fetch --quiet origin main >/dev/null 2>&1; then
  echo "Note: could not fetch origin/main, so new teammate decisions were not checked."
  exit 0
fi
git rev-parse --verify -q origin/main >/dev/null || exit 0

behind=$(git rev-list --count HEAD..origin/main 2>/dev/null || echo 0)

# Shared rules and documents changed on main since this branch split from it.
if changes=$(scripts/shared_changes.sh HEAD...origin/main); then
  echo "Teammates changed shared decisions or documents on origin/main that this branch does not have yet."
  echo "Before working, read the changed files (git show origin/main:<path>), follow the new decisions, and tell the user about them."
  echo "$changes"
  echo "To bring them in, merge or rebase onto origin/main."
elif [ "${behind:-0}" -gt 0 ]; then
  echo "origin/main has $behind commit(s) this branch does not have, with no changes to shared rules or documents."
fi
exit 0

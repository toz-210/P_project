#!/usr/bin/env bash
# One-time setup after cloning: turn on the shared git hooks in .githooks/.
set -e
cd "$(git rev-parse --show-toplevel)"
git config core.hooksPath .githooks
chmod +x .githooks/* scripts/*.sh
echo "Shared git hooks are on (core.hooksPath = .githooks):"
echo "  pre-push   checks the decision log before every push"
echo "  post-merge, post-rewrite  show decisions and shared documents that arrived with a pull"
echo "Before starting work, run scripts/new_decisions.sh (Claude Code runs it for you)."

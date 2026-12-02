#!/usr/bin/env bash
# Check that the commits in a range record their decisions.
# Usage: scripts/check_decision_log.sh <base>..<head>
#
# Passes when the range changes project_docs/decisions.md, or when a commit
# message in the range carries a `No-Decision-Change: <reason>` trailer.
# Used by .githooks/pre-push and by the GitHub Actions check, so the rule is
# the same whatever tool (Claude Code, Codex, a plain terminal) does the push.

range="$1"
if [ -z "$range" ]; then
  echo "usage: $0 <base>..<head>" >&2
  exit 2
fi

# Nothing in the range: nothing to check.
if [ -z "$(git rev-list "$range" 2>/dev/null)" ]; then
  exit 0
fi

if git diff --name-only "$range" -- project_docs/decisions.md | grep -q .; then
  exit 0
fi

if git log --format=%B "$range" | grep -q '^No-Decision-Change:'; then
  exit 0
fi

cat >&2 <<MSG
Decision log check failed for $range:
the commits do not update project_docs/decisions.md.

- If this work made or changed a decision, add a row to the change log table
  in project_docs/decisions.md (date, author, item, what changed, why),
  update the related design doc, and commit.
- If it changed no decision, add this trailer to a commit message:
    No-Decision-Change: <reason>
MSG
exit 1

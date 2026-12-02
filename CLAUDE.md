# CLAUDE.md

@AGENTS.md

@project_docs/STATUS.md

## Claude Code only

- The project rules are in `AGENTS.md` (imported above), shared with teammates who use other coding agents. Change rules there, not here.
- `.claude/settings.json` runs `scripts/new_decisions.sh` at session start. When it lists new decisions, follow them and mention them to the user in your first reply. When it warns that the shared git hooks are off, suggest running `scripts/setup.sh`.
- Personal settings go in `.claude/settings.local.json` (not committed).

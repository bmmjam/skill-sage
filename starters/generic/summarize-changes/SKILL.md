---
name: summarize-changes
description: Summarize what changed recently — uncommitted diffs and recent commits. Use when the user asks "what did I do", "where was I", or "summarize today".
---

# Summarize Changes

Fires when the user wants a human-readable summary of what changed recently in the repo.

## What to do

1. Run `git diff --stat` and `git diff` to see unstaged changes.
2. Run `git diff --stat --cached` to see staged changes.
3. Run `git log --oneline -n 10` for recent commits.
4. Produce a summary with three sections:
   - **Uncommitted** — what's in the working tree that isn't saved yet (grouped by feature, not by file)
   - **Staged** — what's ready to commit
   - **Recent commits** — the last few, paraphrased (not raw log lines)
5. If there are no changes, say so in one sentence — don't pad.

## Inputs

- `$ARGUMENTS` — optional timeframe ("today", "this week"). If given, adjust `git log` with `--since`.

## See also

- `gotchas.md`

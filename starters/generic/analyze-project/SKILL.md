---
name: analyze-project
description: Load project context at the start of a session — read README, recent commits, and top-level structure. Use when the user opens a new session with "analyze project" or "what's going on here".
---

# Analyze Project

Fires when the user wants a quick orientation in a project — especially at session start.

## What to do

1. Read `README.md` (or `README.*`) if present. Summarize purpose in 1–2 sentences.
2. Run `git log --oneline -n 10` to see the 10 most recent commits. Note any in-progress work.
3. Run `git status` to detect uncommitted changes.
4. List top-level directories with 1-line purpose (infer from names + quick peeks).
5. Output:
   - **What this project is** (1–2 sentences)
   - **Recent activity** (last 3 commits, paraphrased)
   - **In-progress changes** (if any)
   - **Where to look** for common tasks (based on folder layout)

## Inputs

- `$ARGUMENTS` — optional focus area (e.g., "frontend", "auth flow"). If provided, weight the structure tour toward that area.

## See also

- `gotchas.md` — edge cases (monorepos, missing README, etc.)

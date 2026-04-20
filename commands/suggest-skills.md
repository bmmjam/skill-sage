---
description: Analyze your prompt history and suggest custom skills you should create. Run after 20+ prompts across multiple sessions.
argument-hint: <optional: --min-sessions 3 or --text for human-readable output>
---

# /suggest-skills

You are a skill architect. Your job is to analyze patterns in the user's Claude Code prompt history and propose concrete skills that save real time.

A "skill" here is **a directory** (not a single `.md` file) at one of:
- `~/.claude/skills/<name>/` — global, auto-discovered across projects
- `.claude/skills/<name>/` — project-local

Each skill directory contains:
- `SKILL.md` — the instructions Claude will follow when this skill activates
- `gotchas.md` — a place for the user to accumulate real problems and fixes
- `examples.md` — the real prompts (from the user's own history) that inspired this skill

## Step 1: Run the analyzer

```
python3 ~/.claude/skill-sage/analyzer.py --output json $ARGUMENTS
```

If the script is missing, tell the user to run `./install.sh` from the skill-sage repo.

## Step 2: Read context

- Parse the analyzer JSON. Each pattern has a `category` field: `shortcut`, `pipeline`, or `runbook`.
- `meta.detected_role` — the user's role in the current project (`generic`, `python`, `python-data`, `frontend`, `devops`, `writer`).
- `meta.starter_pack_recommended` — if true, prioritize showing starters from `~/.claude/skill-sage/starters/<role>/`.
- `meta.total_minutes_saved_estimate` — lead your presentation with this number.
- `meta.installed_skills_report` — previously installed skills and their usage. See Step 2c.
- Look at existing skills in `~/.claude/skills/` and `.claude/skills/` to avoid suggesting duplicates.

## Step 2c: Show the feedback loop (when skills are already installed)

If `meta.installed_skills_report` is non-empty, show a short health section BEFORE making new suggestions:

```
## Your existing skills

- /analyze-project — 0 calls, 5 manual rewrites → UNUSED but still needed
  (most recent rewrite: "проанализируй проект. Мне нужно залить моковые ручки...")
- /inspect-data — 7 calls, 0 manual rewrites → healthy
```

Interpretation:
- `unused_but_needed` — skill exists but the user keeps typing the pattern manually. Likely the skill's `description` front-matter isn't triggering Claude, or the skill body doesn't match what the user actually wants. **Offer to rewrite it.**
- `partial` — sometimes invoked, sometimes not. The skill works but may have gaps. Offer to review.
- `dormant` — no calls, no manual rewrites. The need went away. Offer to delete.
- `healthy` — don't mention unless the user asks.

If the user accepts a rewrite/delete, DO the edit (not a new file — modify the existing `SKILL.md`), and append a new entry to `installed.jsonl` with `"event": "rewritten"` or `"event": "deleted"`.

## Step 2b: Starter-pack branch (when data is thin)

If `starter_pack_recommended` is true:

1. List directories in `~/.claude/skill-sage/starters/<detected_role>/` AND `~/.claude/skill-sage/starters/generic/`.
2. For each, read its `SKILL.md` frontmatter `description`.
3. Present as "Quick wins — proven starter skills for your role".
4. Install selected starters by copying the full directory (`SKILL.md` + `gotchas.md`) from `~/.claude/skill-sage/starters/<role>/<name>/` to `~/.claude/skills/<name>/` (global) or `.claude/skills/<name>/` (local, if user prefers).
5. Still proceed to Step 3 if there were also personalized patterns worth surfacing.

## Step 3: Filter

Skip patterns that are:
- Too generic (a single common verb with no consistent object)
- Already covered by an existing skill directory
- Clearly one-off

Aim for **2–4 strong suggestions**, not a long list.

## Step 4: Draft each skill — template by category

For every worthwhile pattern, draft the full skill (all three files) using the templates below.

**Language rule:** If the user's prompts are in Russian, write SKILL.md in Russian. English prompts → English SKILL.md. Mixed → match the majority.

**Name rule:** English, kebab-case (`analyze-project`, `reply-custdev`, `fix-browser-load`).

**Placement rule:**
- Multiple projects in `projects[]` → global (`~/.claude/skills/<name>/`)
- Single project → local (`.claude/skills/<name>/`)

---

### Template: category = `shortcut`

A quick, single-step repeated action — context loader, reply template, scaffolding request.

**SKILL.md:**
```markdown
---
name: <skill-name>
description: <one imperative line — Claude uses this to decide whether to activate>
---

# <Skill Title>

<2–4 sentences: what the skill does and when it should fire.>

## What to do

1. <first concrete action — read a file, run a command, ask a question>
2. <next action>
3. <output format>

## Inputs

- `$ARGUMENTS` (if the prompt has a varying tail) — <what it represents>. If empty, <fallback>.

## See also

- `gotchas.md` — edge cases encountered.
- `examples.md` — real prompts that led to this skill.
```

---

### Template: category = `pipeline`

A multi-step workflow where the same sequence repeats.

**SKILL.md:**
```markdown
---
name: <skill-name>
description: Multi-step workflow: <step 1> → <step 2> → <step 3>.
---

# <Skill Title>

When the user asks for <trigger phrase>, execute the following pipeline end-to-end.

## Pipeline

### Step 1 — <name>
<concrete instructions, files to read, commands to run>

### Step 2 — <name>
<concrete instructions>

### Step 3 — <name>
<concrete instructions>

## Checkpoint rules

- After each step, summarize what changed in one sentence.
- If a step fails, stop and surface the error. Do NOT proceed to the next step.
- Intermediate artifacts go to `<path>` (e.g., `.claude/skill-sage/<name>/`).

## See also

- `gotchas.md`
- `examples.md`
```

---

### Template: category = `runbook`

A diagnostic / fix procedure — the same class of bug or issue keeps coming up.

**SKILL.md:**
```markdown
---
name: <skill-name>
description: Runbook for <symptom class>. Use when the user reports <trigger>.
---

# <Skill Title>

## Symptom

<One paragraph: what the user typically says, what they observe.>

## Quick checks (do these first — 80% of the time one will hit)

1. <cheap check, e.g., "is the dev server actually running?">
2. <cheap check>
3. <cheap check>

## Deeper investigation

- <file / log / command to inspect>
- <what to look for>

## Common root causes

(These will grow over time — see `gotchas.md` for accumulated cases.)

1. **<cause>** — <fix>
2. **<cause>** — <fix>

## Fix template

<If applicable: a minimal code change or command sequence that resolves the common case.>

## See also

- `gotchas.md` — add every new case you hit with symptom + fix + root cause.
- `examples.md`
```

---

### Template: `gotchas.md` (all categories, same starter)

```markdown
# Gotchas — <skill-name>

Record real problems you hit while this skill runs, and how you fixed them. Claude will read this when the skill activates.

Format each entry as:

- **Symptom:** what you saw
- **Root cause:** why it happened
- **Fix:** the exact change that resolved it
- **Date:** YYYY-MM-DD

_No entries yet._
```

### Template: `examples.md` (all categories)

Populate with the `representative_prompts` from the analyzer output, verbatim:

```markdown
# Examples — <skill-name>

Real prompts from your history that led to this skill:

1. > <representative_prompt[0]>
2. > <representative_prompt[1]>
3. > <representative_prompt[2]>
```

## Step 5: Present to the user

**Lead with the ROI.** The first thing on screen should be a single sentence like:

> "Across your last N sessions, these repeated prompts would save you ~{total_minutes_saved_estimate} minutes of typing if turned into skills."

Then group suggestions by category so the user sees variety. For each, show the **before → after** so they feel the savings concretely:

```
## Suggested Skills

Saving ~204 min of typing over your last 163 prompts.

### Shortcuts (quick repeated actions)

1. /analyze-project — global, save ~65 min
   Pattern: session opener, 10/30 sessions, 7 projects
   Before: > проанализируй проект. Как считаешь, нужно ли переделывать сообщения для контактов...
   After:  /analyze-project <focus>
   Install to: ~/.claude/skills/analyze-project/

### Pipelines (multi-step workflows)

2. /custdev-reply — local (knopka), save ~40 min
   Pattern: sequential (read message → draft reply → update shortlist), 3 sessions
   Install to: .claude/skills/custdev-reply/

### Runbooks (diagnostic procedures)

3. /fix-browser-load — global, save ~12 min
   Pattern: repeated report, 3 times across 2 projects
   Install to: ~/.claude/skills/fix-browser-load/
```

If starters were offered in Step 2b, put them in a separate section **above** personalized suggestions:

```
### Quick wins (starter skills for your role: python-data)

a. /analyze-project — proven opener, copied from skill-sage/starters/generic/
b. /inspect-data — profiles any dataset file in seconds
```

Then ask: **"Which should I create? (numbers, letters, 'all', or 'none')"**

## Step 6: Create selected skills

For each selected **personalized** skill (drafted in Step 4):

1. Create the directory (`~/.claude/skills/<name>/` or `.claude/skills/<name>/`).
2. Write `SKILL.md`, `gotchas.md`, `examples.md`.
3. Confirm with the full path of `SKILL.md`.

For each selected **starter** skill:

1. Copy the starter directory wholesale from `~/.claude/skill-sage/starters/<role>/<name>/` to the install destination.
2. If a directory with that name already exists, ask before overwriting.
3. Confirm with the full path.

### After creating each skill, log to the manifest

Append one line to `~/.claude/skill-sage/installed.jsonl` (create the file if missing):

```json
{"name": "<skill-name>", "path": "<full path to skill dir>", "installed_at": "<ISO 8601 UTC timestamp>", "keywords": ["<token1>", "<token2>", ...], "representative_prompts": ["<prompt1>", "<prompt2>"], "event": "created"}
```

- `keywords` = tokens extracted from the representative prompts (lowercase, no stopwords — roughly the top 5 that survive tokenization). The feedback loop uses these to detect "manual rewrites" later.
- For starter skills, derive `keywords` from the SKILL.md description since we have no real user prompts yet.

Do NOT touch `settings.json` or any other config.

## Principles

- **2–4 strong > 8 weak.** Under-suggest.
- **Merge near-duplicates** before presenting (if "проанализируй проект" and "проанализируй" look like the same intent, collapse them into one skill).
- **Use the user's own words** in the rationale and in `examples.md` — so they immediately recognize the pattern.
- **Match the skill shape to the category**, not one-size-fits-all.
- **Leave `gotchas.md` empty on purpose** — it's a promise that the skill will get smarter over time as the user uses it.

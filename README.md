# skill-sage

Turn your Claude Code prompt history into skills you'd actually use.

skill-sage quietly logs your prompts, finds the ones you repeat, and drafts ready-to-install skill directories — `SKILL.md` + `gotchas.md` + `examples.md`, pre-filled from your own history.

- Local only. No telemetry, no cloud round-trips.
- Pure stdlib Python. Optional Claude API for semantic clustering.
- Works on day one (starter pack) and keeps getting smarter.

## Demo

```
$ /suggest-skills

Saving ~204 min of typing over your last 163 prompts.

Shortcuts
  1. /analyze-project  — global,   10/31 sessions,  saves ~65 min
     before: "проанализируй проект. Как считаешь, нужно ли переделывать..."
     after:  /analyze-project

Pipelines
  2. /knopka-custdev   — local,    3 sessions,      saves ~40 min

Runbooks
  3. /fix-browser-load — global,   3 reports across 2 projects

Which should I create?  (numbers / all / none)
```

## Install

```bash
git clone https://github.com/bmmjam/skill-sage.git
cd skill-sage
./install.sh
```

Requires Python 3.10+ and Claude Code. The installer:

- Drops `log-prompt.py` and `check-nudge.py` into `~/.claude/`
- Copies the analyzer and starter-pack into `~/.claude/skill-sage/`
- Registers the hooks in `~/.claude/settings.json` (backs up anything it touches)
- Adds one line to `~/.claude/CLAUDE.md` so Claude offers `/suggest-skills` when it spots you repeating yourself

Uninstall is four files and a hook entry — see the end.

## Use it

Run `/suggest-skills` whenever. There are three modes of value, depending on how much you've used Claude Code:

- **Day one.** You get a starter pack matched to your project's role — detected from `package.json`, `pyproject.toml`, `Dockerfile`, etc. React repo? You get `/add-component` and `/debug-render`. Python + notebooks? `/inspect-data` and `/run-tests`. No history required.
- **After ~20 prompts.** The analyzer finds patterns in your real history and drafts personalized skills, sorted by estimated minutes saved. Each suggestion shows **before / after** so the payoff is concrete, and a **category** (`shortcut` / `pipeline` / `runbook`) so the shape of the skill matches the shape of the work.
- **After you install something.** Next run cross-references usage. If you installed `/analyze-project` but kept typing "проанализируй проект" by hand, the report flags it as `unused_but_needed` and offers to rewrite the description so Claude actually triggers it.

## What it detects

| Pattern | What it catches |
|---|---|
| Session openers | The same prompt starts most of your sessions |
| Repeated prompts | Near-duplicate phrasing across sessions |
| Sequential chains | Step A is always followed by step B (transcribe → analyze → sync) |
| Cross-project habits | The same workflow in multiple repos — good candidate for a global skill |
| Long manual chains | 10+ prompts driving a single goal — a pipeline waiting to happen |

Default clustering is token-overlap (Jaccard), runs in milliseconds, zero network. For rewordings that token overlap misses ("fix auth bug" ≡ "debug login error"), opt into semantic mode:

```bash
python3 ~/.claude/skill-sage/analyzer.py --semantic
```

This lazy-imports the `anthropic` SDK and uses Haiku to cluster by intent. Requires `ANTHROPIC_API_KEY` — note this is separate from your Claude Code subscription.

## How it fits together

```
  UserPromptSubmit hook
      │
      ├── log-prompt.py  ─►  ~/.claude/prompt-log.jsonl   (append-only, async, never blocks)
      │
      └── check-nudge.py ─►  reminds you every 50 prompts

  /suggest-skills
      │
      ├── python3 analyzer.py --output json
      │       patterns + ROI + role + skill-usage report
      │
      └── Claude drafts skill directories and writes them to
          ~/.claude/skills/<name>/  (global)  or
          .claude/skills/<name>/    (project)
```

Each skill is a directory:

```
~/.claude/skills/analyze-project/
├── SKILL.md       # instructions Claude follows when it triggers
├── gotchas.md     # you grow this over time — real edge cases, fixes, dates
└── examples.md    # your own past prompts, for reference
```

`gotchas.md` is intentionally empty at install time. It's a promise: the skill gets smarter the more you use it.

## CLI reference

```
analyzer.py [--log PATH] [--output {json,text}] [--min-sessions N]
            [--cwd PATH] [--semantic]
```

| Flag | Default | Description |
|---|---|---|
| `--log` | `~/.claude/prompt-log.jsonl` | Path to the prompt log |
| `--output` | `json` | `json` (for piping) or `text` (for humans) |
| `--min-sessions` | `2` | Require patterns to recur across at least N sessions |
| `--cwd` | `$PWD` | Directory used for role detection |
| `--semantic` | off | Semantic clustering via the Claude API |

## Privacy

Everything is local. `prompt-log.jsonl` lives in `~/.claude/`. Nothing is sent anywhere unless you explicitly run with `--semantic`, and even then only prompt text is sent — no file paths, no git metadata.

If you ever want to drop the log: `rm ~/.claude/prompt-log.jsonl`.

## Uninstall

```bash
rm ~/.claude/log-prompt.py ~/.claude/check-nudge.py
rm -rf ~/.claude/skill-sage/
rm ~/.claude/commands/suggest-skills.md
```

Then:
1. Remove the two `UserPromptSubmit` hook entries referencing `log-prompt.py` and `check-nudge.py` from `~/.claude/settings.json`.
2. Delete the `<!-- skill-sage -->` block from `~/.claude/CLAUDE.md`.

## License

MIT.

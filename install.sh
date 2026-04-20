#!/usr/bin/env bash
set -euo pipefail

# skill-sage installer
# Copies the hook, analyzer, and skill into ~/.claude/
# Merges the prompt-logging hook into settings.json without overwriting existing hooks

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_DIR="$HOME/.claude"

echo "skill-sage installer"
echo "===================="
echo ""

# --- 1. Copy log-prompt.py hook ---
HOOK_SRC="$SCRIPT_DIR/log-prompt.py"
HOOK_DST="$CLAUDE_DIR/log-prompt.py"

if [ -f "$HOOK_DST" ]; then
    if ! diff -q "$HOOK_SRC" "$HOOK_DST" > /dev/null 2>&1; then
        echo "[hook] ~/.claude/log-prompt.py exists and differs — backing up to log-prompt.py.bak"
        cp "$HOOK_DST" "$HOOK_DST.bak"
        cp "$HOOK_SRC" "$HOOK_DST"
    else
        echo "[hook] ~/.claude/log-prompt.py already up to date"
    fi
else
    cp "$HOOK_SRC" "$HOOK_DST"
    echo "[hook] Installed ~/.claude/log-prompt.py"
fi

# --- 1b. Copy check-nudge.py hook ---
NUDGE_SRC="$SCRIPT_DIR/check-nudge.py"
NUDGE_DST="$CLAUDE_DIR/check-nudge.py"
cp "$NUDGE_SRC" "$NUDGE_DST"
echo "[hook] Installed ~/.claude/check-nudge.py"

# --- 2. Copy analyzer ---
mkdir -p "$CLAUDE_DIR/skill-sage"
cp "$SCRIPT_DIR/analyzer.py" "$CLAUDE_DIR/skill-sage/analyzer.py"
echo "[analyzer] Installed ~/.claude/skill-sage/analyzer.py"

# --- 2b. Copy starters ---
if [ -d "$SCRIPT_DIR/starters" ]; then
    rm -rf "$CLAUDE_DIR/skill-sage/starters"
    cp -r "$SCRIPT_DIR/starters" "$CLAUDE_DIR/skill-sage/starters"
    echo "[starters] Installed ~/.claude/skill-sage/starters/ (role-based presets)"
fi

# --- 3. Copy skill ---
mkdir -p "$CLAUDE_DIR/commands"
cp "$SCRIPT_DIR/commands/suggest-skills.md" "$CLAUDE_DIR/commands/suggest-skills.md"
echo "[skill] Installed ~/.claude/commands/suggest-skills.md"

# --- 4. Merge hook into settings.json ---
SETTINGS="$CLAUDE_DIR/settings.json"

python3 - "$SETTINGS" << 'PYEOF'
import json
import sys
from pathlib import Path

settings_path = Path(sys.argv[1])
LOG_HOOK = "python3 ~/.claude/log-prompt.py 2>/dev/null || true"
NUDGE_HOOK = "python3 ~/.claude/check-nudge.py 2>/dev/null || true"

# Load or create settings
if settings_path.exists():
    with open(settings_path, encoding="utf-8") as f:
        settings = json.load(f)
else:
    settings = {}

hooks = settings.setdefault("hooks", {})
usp = hooks.setdefault("UserPromptSubmit", [])

def has_hook(keyword):
    for entry in usp:
        for h in entry.get("hooks", []):
            if keyword in h.get("command", ""):
                return True
    return False

changed = False

if has_hook("log-prompt.py"):
    print("[settings] log-prompt hook already configured")
else:
    usp.append({"hooks": [{"type": "command", "command": LOG_HOOK, "async": True}]})
    changed = True
    print("[settings] Added log-prompt hook (async)")

if has_hook("check-nudge.py"):
    print("[settings] check-nudge hook already configured")
else:
    usp.append({"hooks": [{"type": "command", "command": NUDGE_HOOK}]})
    changed = True
    print("[settings] Added check-nudge hook (sync)")

if changed:
    if settings_path.exists():
        backup = settings_path.with_suffix(".json.bak")
        settings_path.rename(backup)
        print(f"[settings] Backed up {settings_path} -> {backup.name}")
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")

PYEOF

# --- 5. Add instruction to global CLAUDE.md ---
CLAUDE_MD="$CLAUDE_DIR/CLAUDE.md"
MARKER="<!-- skill-sage -->"

if [ -f "$CLAUDE_MD" ] && grep -qF "$MARKER" "$CLAUDE_MD"; then
    echo "[claude.md] skill-sage instruction already present"
else
    cat >> "$CLAUDE_MD" << 'MDEOF'

<!-- skill-sage -->
## skill-sage

If you notice the user repeating similar prompts across sessions (e.g., always starting with "analyze project", doing the same multi-step workflow, or copy-pasting similar instructions), proactively suggest: "You seem to repeat this pattern — want me to run `/suggest-skills` to turn it into a reusable skill?" Only suggest this once per session, and only when the pattern is clear.
MDEOF
    echo "[claude.md] Added skill-sage instruction to ~/.claude/CLAUDE.md"
fi

echo ""
echo "Done! skill-sage is installed."
echo ""
echo "  Hook:     ~/.claude/log-prompt.py"
echo "            (logs every prompt to ~/.claude/prompt-log.jsonl)"
echo "  Analyzer: ~/.claude/skill-sage/analyzer.py"
echo "  Skill:    /suggest-skills (available globally in Claude Code)"
echo ""
echo "Start using Claude Code normally. After 20+ prompts across 2+ sessions,"
echo "run /suggest-skills to see what skills you should create."
echo ""
echo "To test the analyzer directly:"
echo "  python3 ~/.claude/skill-sage/analyzer.py --output text"

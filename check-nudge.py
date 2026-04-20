#!/usr/bin/env python3
"""Sync hook: check if it's time to suggest /suggest-skills.

Runs on every UserPromptSubmit (sync, fast). Reads the prompt count
written by log-prompt.py, and if it crosses a 50-prompt milestone,
outputs a one-time reminder for Claude to relay to the user.

Designed to be near-instant (<5ms) — only reads two small files.
"""
import json
import pathlib
import sys

NUDGE_INTERVAL = 50
MIN_PROMPTS = 30

def main() -> None:
    state_dir = pathlib.Path.home() / ".claude" / "skill-sage"
    count_file = state_dir / "prompt-count.txt"
    nudged_file = state_dir / "last-nudge.txt"

    if not count_file.exists():
        return

    count = int(count_file.read_text().strip())
    if count < MIN_PROMPTS:
        return

    # What was the last count when we nudged?
    last_nudge = 0
    if nudged_file.exists():
        try:
            last_nudge = int(nudged_file.read_text().strip())
        except (ValueError, OSError):
            pass

    # Nudge every NUDGE_INTERVAL prompts
    if count - last_nudge < NUDGE_INTERVAL:
        return

    # Write the nudge
    nudged_file.write_text(str(count))

    # Output message that Claude will see as hook context
    message = (
        f"[skill-sage] You have {count} prompts logged. "
        f"Patterns may have emerged — consider running /suggest-skills "
        f"to discover repetitive workflows that could become custom skills."
    )
    # Hook protocol: print to stdout for Claude to see
    print(message)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass

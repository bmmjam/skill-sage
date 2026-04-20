#!/usr/bin/env python3
"""UserPromptSubmit hook: append each prompt to ~/.claude/prompt-log.jsonl.

Purely observational — never blocks, never modifies the prompt, never fails the
hook. Any error is swallowed so a logging bug can't interrupt the session.
"""
import datetime
import json
import pathlib
import subprocess
import sys


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return

    cwd = data.get("cwd") or "."
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=2,
        ).stdout.strip() or None
    except Exception:
        head = None

    entry = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cwd": data.get("cwd"),
        "git_head": head,
        "session_id": data.get("session_id"),
        "prompt": data.get("prompt"),
    }

    log_path = pathlib.Path.home() / ".claude" / "prompt-log.jsonl"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        return

    # Update prompt count for the nudge hook
    try:
        count = sum(1 for _ in log_path.open(encoding="utf-8"))
        state_dir = pathlib.Path.home() / ".claude" / "skill-sage"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "prompt-count.txt").write_text(str(count))
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass

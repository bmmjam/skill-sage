# Starter skills

Preset skills offered to new users who haven't built up enough prompt history yet. The `/suggest-skills` command shows them when:
- The user has fewer than 20 prompts logged, OR
- The analyzer found fewer than 2 strong personalized patterns.

Each subdirectory is a role. The role is auto-detected by `analyzer.py` from the current project's files (e.g., `package.json` + React deps → `frontend`).

Available roles:

| Role | Triggers on | Starter skills |
|------|-------------|----------------|
| `generic` | always (fallback) | `analyze-project`, `explain-error`, `summarize-changes` |
| `python` | `pyproject.toml` / `requirements.txt` | `run-tests` |
| `python-data` | python + `notebooks/` or `.ipynb` files | `inspect-data` |
| `frontend` | `package.json` with React/Vue/Next/Svelte deps | `add-component`, `debug-render` |
| `devops` | `Dockerfile`, `.github/`, `terraform/`, `k8s/` | `explain-ci-failure` |
| `writer` | mostly `.md` files, little code | `outline-article` |

## Adding a starter

1. Create `starters/<role>/<skill-name>/SKILL.md` with proper frontmatter.
2. Create `starters/<role>/<skill-name>/gotchas.md` with the standard starter comment.
3. Update the table above and re-run `./install.sh` to copy to `~/.claude/skill-sage/starters/`.

Starters are templates — on install by the user, they get copied to `~/.claude/skills/<skill-name>/` (global) or `.claude/skills/<skill-name>/` (project-local) at the user's choice.

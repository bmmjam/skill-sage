---
name: explain-ci-failure
description: Read the most recent CI failure and explain what broke. Use when the user says "CI red", "pipeline failed", "что с CI", or pastes a CI log.
---

# Explain CI Failure

Runbook for CI pipeline failures.

## Symptom

A CI job just failed. User wants to know "is it my change or infra flakes?"

## Quick checks (80% of cases)

1. Fetch the latest failed run: `gh run list --limit 5 --status failure` then `gh run view <id> --log-failed` (if `gh` is available).
2. Skim for the first `FAIL`/`error`/`exit code` line in the failed step.
3. Classify:
   - **Test failure** → which test, is it in the user's diff scope?
   - **Lint / typecheck** → which rule, which file?
   - **Build / install** → dependency / network / cache issue?
   - **Timeout / OOM** → infrastructure, not logic.
4. Check if main branch is also red — if yes, not the user's fault.

## Deeper investigation

- Diff between the last green commit and the failing commit in the job's scope.
- If flaky: re-run once. If fails again, treat as real.
- For install/cache: check lockfile changes in the failing commit.

## Common root causes

(See `gotchas.md`.)

1. **Test depends on fixture that was renamed** — update both sides.
2. **Env var missing in CI but present locally** — add to CI config.
3. **Version drift** between `package.json` and `package-lock.json`.

## Fix template

Say explicitly: "this is a real failure, fix it" OR "this is an infra flake, retry safe". Never both.

## See also

- `gotchas.md`

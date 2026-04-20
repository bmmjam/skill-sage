---
name: run-tests
description: Run the Python test suite and interpret failures. Use when the user says "run tests", "запусти тесты", "check if it passes", or edits code that likely has tests.
---

# Run Tests

Fires when the user wants to run the test suite.

## What to do

1. Detect the test runner:
   - `pytest.ini`, `pyproject.toml [tool.pytest]`, or `tests/` → `pytest`
   - `tox.ini` → `tox`
   - Else try `python -m unittest discover`
2. Run the detected command. If the user gave a path or test name in `$ARGUMENTS`, pass it through.
3. If everything passes, output a one-line summary with count + time.
4. If something fails:
   - Show the **first** failure's short traceback (not all of them — triage one at a time).
   - Identify if it's assertion, error, or timeout.
   - Propose a **hypothesis** for the cause (look at the diff in HEAD if there are unpushed changes).
   - Do NOT fix automatically — ask the user whether to attempt a fix.

## Inputs

- `$ARGUMENTS` — optional. Can be a path, test name, or `-k` expression.

## See also

- `gotchas.md` — flaky tests, env requirements, fixtures.

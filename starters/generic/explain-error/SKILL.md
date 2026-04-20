---
name: explain-error
description: Diagnose an error the user just pasted — stack trace, build failure, or red CLI output. Use whenever the user shares an error and asks "что это" / "what is this" / "why" / "why broken".
---

# Explain Error

Fires when the user pastes error text and wants a diagnosis.

## What to do

1. Identify the **error type** (compile, runtime, dependency, network, permission, ...).
2. Extract the **most specific line** of the trace — the one closest to user code.
3. Map the symptom to a likely **root cause** (1–2 candidates, ranked).
4. Propose a **minimal reproduction** or a **next diagnostic command** if root cause is ambiguous.
5. Propose a **fix**, concretely — file + line where possible.

Keep the response in this exact structure:
- **Type:** <one line>
- **Where:** <file:line or component>
- **Why:** <root cause, 1–2 sentences>
- **Fix:** <concrete change or command>
- **If that doesn't work:** <next probe>

## Inputs

- `$ARGUMENTS` — optional. If the user paired the paste with a question ("why only in prod?", "started happening yesterday"), factor that in.

## See also

- `gotchas.md` — add any new error class you resolve here.

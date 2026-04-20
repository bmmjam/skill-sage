---
name: debug-render
description: Investigate unexpected re-renders, stale state, or "why isn't this updating" issues in React. Use when the user reports UI not updating as expected or performance complaints.
---

# Debug Render

Runbook for React render/update issues.

## Symptom

User reports: "it doesn't update", "re-renders too much", "stale state", "hooks behaving weird", "page freezes after a few interactions".

## Quick checks (80% of cases)

1. **Missing key prop** on a list — keys tied to index? rendered items stale?
2. **Object/array re-created each render** passed as prop or dep — triggers diff even when "same".
3. **Stale closure in useEffect/useCallback** — deps list missing a referenced value.
4. **State mutation** — `array.push(x); setState(array)` — React sees same reference.

## Deeper investigation

- Ask user to enable React DevTools Profiler and describe what flashes.
- Look at the component's `useEffect`/`useMemo`/`useCallback` dependency arrays.
- Check if the parent re-renders the child with a new inline function/object each time.

## Common root causes

(Accumulate in `gotchas.md`.)

1. **Inline object identity** — `<Child options={{...}} />` — memoize or lift out.
2. **useEffect with empty deps but references props** — stale closure bug.
3. **Context value identity** — provider `value={{ ... }}` re-creates each render.

## Fix template

When in doubt: add `console.log` at the top of the component with a counter, confirm it renders more/less than expected, then bisect props and state.

## See also

- `gotchas.md` — add the specific fixes that worked in your codebase.

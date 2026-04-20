---
name: add-component
description: Scaffold a new React/Vue component following this project's conventions. Use when the user says "add component", "создай компонент", or "make a new <X> page".
---

# Add Component

Fires when the user wants to scaffold a new UI component.

## What to do

1. Look at existing components (1–2 files in `src/components/` or `components/`) to learn the project's style:
   - Functional vs class? Named vs default export?
   - TS types? PropTypes? Or neither?
   - Test file convention? Storybook file convention?
   - Styling: CSS modules, styled-components, Tailwind, plain CSS?
2. Create the new component file matching the observed style.
3. Create sibling files that are idiomatic for this repo (test, story, index re-export, etc.) — only the ones this repo actually uses.
4. Do NOT wire it into any router or parent unless the user asked.
5. Print the path of each created file.

## Inputs

- `$ARGUMENTS` — component name (PascalCase). Required. Optionally followed by a 1-line purpose.

## See also

- `gotchas.md` — project-specific conventions Claude should remember.

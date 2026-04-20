---
name: outline-article
description: Draft an outline for an article or document from a topic and a few notes. Use when the user says "outline", "структура статьи", or shares rough notes and asks for structure.
---

# Outline Article

Fires when the user wants structure for a written piece.

## What to do

1. Ask the user (if not obvious from input):
   - Audience level (beginner / intermediate / expert)
   - Length target (short post / medium / longform)
   - Tone (technical / casual / formal)
2. Produce an outline with:
   - **Hook** (1 line — the opening that earns the next sentence)
   - **Problem / motivation** (why the reader should care)
   - **Main sections** (3–6, each with a 1-line purpose)
   - **Conclusion / takeaway** (what the reader should do differently)
3. For each main section, suggest 1–2 concrete examples or data points to include.
4. Keep the outline under 40 lines — it's a scaffold, not a draft.

## Inputs

- `$ARGUMENTS` — the topic + any rough notes the user pasted.

## See also

- `gotchas.md`

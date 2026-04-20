---
name: inspect-data
description: Profile a dataset file quickly — shape, dtypes, nulls, sample rows, obvious outliers. Use when the user drops a path to a csv/parquet/json and asks "what's in this" / "что там".
---

# Inspect Data

Fires when the user wants a first-look at a dataset file.

## What to do

1. Detect the file format by extension (.csv, .parquet, .json, .jsonl, .xlsx).
2. Load the data with pandas (or polars if it's large). Suggest `.sample()` if >1M rows.
3. Report:
   - **Shape**: rows × columns
   - **Dtypes**: grouped (numeric / categorical / datetime / object)
   - **Null rate per column** (only columns with >0% nulls)
   - **Cardinality** for categorical columns (top 5 values + count)
   - **Sample** — 3 random rows, not `head()`
4. Flag anything weird: all-null column, constant column, IDs that look like floats, suspicious date ranges.
5. Suggest a **next step** (e.g., "plot `<col>` distribution" or "dedupe on `<col>`").

## Inputs

- `$ARGUMENTS` — path to the file. Required. If missing, ask.

## See also

- `gotchas.md` — dataset-specific quirks (encodings, broken delimiters).

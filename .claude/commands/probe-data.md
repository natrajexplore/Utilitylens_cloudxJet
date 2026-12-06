---
description: Learn the GRID schema for one or more series without leaking data
argument-hint: <series_id> [series_id ...]
---
For each series id in: $ARGUMENTS

1. Run `python scripts/probe_schema.py <id>` (prints key paths and types, never values).
2. Compare the output with docs/ASSUMPTIONS.md. For each row you can resolve, set
   Status to `verified` or `wrong` and write the real field path in Finding.
   Add new rows for anything surprising (new event types, missing fields).
3. Never paste values (names, ids, coordinates, timestamps) into any file.
4. Summarise for me: which assumptions changed, which code `# VERIFY:` lines now need
   updating, and any differences between low-rate (VCT Americas 2025), Masters and
   Game Changers series.

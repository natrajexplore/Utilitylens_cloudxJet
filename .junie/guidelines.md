# Junie guidelines — UtilityLens

Follow `AGENTS.md` in the repo root. It is the single source of truth for data rules,
Riot/IP rules and engineering rules. Short version:

1. GRID data stays outside the repo (`$STL_DATA_DIR`). Never commit data or anything
   derived from it. Never `git add -A`.
2. Synthetic fixtures only in tests.
3. Stream `.jsonl.zst` files; never decompress the corpus.
4. No Riot art, no player ratings, no betting.
5. `make test` must pass. Log your session in `AI_SHOWCASE.md` → Session log.

Typical Junie tasks on this project: write/extend unit tests, refactor analytics
modules, review a diff for data leaks, tidy types and docstrings.

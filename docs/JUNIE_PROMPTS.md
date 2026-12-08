# Junie prompts: tasks 1.3, 2.6 and 3.6

One new Junie session per prompt, in this order. Paste the whole block.

**Before the first one**
- Open the repo folder in PyCharm and set the interpreter to `.venv/Scripts/python.exe`.
- Check the git hooks are installed (`sh scripts/install_git_hooks.sh` in Git Bash). The
  Claude hooks don't apply to Junie, so the git hooks are its safety net.
- Keep command approval on. Decline anything that reads `.env`, `.cache/` or the GRID data folder.

**After each one**
1. Read the diff. Ask Junie to fix what you don't like, and note it: that is your
   "Human correction" text for `AI_SHOWCASE.md`.
2. Run the tests in PyCharm and take a screenshot of the Junie panel plus green tests,
   saved under the name in the prompt. No match data, `.env` or email in the picture.
3. Commit with explicit paths, after checking `git diff --cached --name-only`.

---

## Task 1.3: tests for gridio.py (start here, smallest)

```text
Read AGENTS.md and .junie/guidelines.md first and follow them.

Task 1.3 from docs/BUILD_PLAN.md: extend tests/test_gridio.py with tests for feed
sessions and rollbacks in src/utilitylens/gridio.py.

Already covered, don't repeat: everything in tests/test_gridio.py, and the bad-JSON and
oversized-line tests in tests/test_security.py.

Add tests for:
1. iter_sessions: no envelopes; a first envelope without grid-started-feed; three sessions;
   grid-started-feed as the second event inside an envelope.
2. rolled_back_game_ids: the same game ID rolled back in session 0 but not in session 1;
   two rollbacks in one session; a numeric ID returned as a string; a rollback event with a
   missing or null target (ignored, no crash).
3. rolled_back_game_ids_in_file must give the same result as
   rolled_back_game_ids(read_jsonl_zst(path)) for: every case above, a file with blank lines
   (first, middle and last line), and a marker string that only appears inside another
   field's text.
4. last_full_state: two sessions each keep their own last snapshot; a later partial state
   (includesFullState false) doesn't replace a full one.

Rules:
- Synthetic envelopes only, with invented IDs like "g-1". Use write_zst_jsonl from
  tests/conftest.py and tmp_path; compress raw text yourself only for the blank-line cases.
- Don't read .env, .cache/ or the GRID data folder. No new dependencies.
- If a test exposes a bug in gridio.py, show me the failing test first, then make the
  smallest fix. Never weaken a test to make it pass.

Done when these pass:
  .venv/Scripts/python -m pytest -q
  .venv/Scripts/python -m ruff check src tests scripts
Then tick 1.3 in docs/BUILD_PLAN.md and append one entry to the end of AI_SHOWCASE.md in the
shape given in .claude/commands/log-ai-session.md (agent: Junie, IDE: PyCharm, screenshot
docs/showcase/junie-1.3.png). Leave "Human correction" and "Time saved" as "(fill in)".
Don't commit. Finish with a short summary of tests added and bugs found.
```

## Task 2.6: data-safety review

```text
Read AGENTS.md, .junie/guidelines.md and SECURITY.md first and follow them.

Task 2.6 from docs/BUILD_PLAN.md: review the repo for any way the licensed GRID data, or
anything derived from it, could be written outside .cache/, committed, or sent off the
machine. Report first. Don't change code in this step.

Check:
1. Every place src/utilitylens and scripts write, create, rename or delete a file or
   directory, or open DuckDB. For each: which path, who controls it, what stops it leaving
   .cache/. Include config.py, ingest.py, and the PUT zones route in api.py.
2. Anything that prints or logs event content, including error messages and tracebacks.
3. Any network access from the Python code or web/src other than the local API.
4. .gitignore and scripts/guard_no_data.py: file types or folders that could hold derived
   data but would slip through (for example an exported PDF, PNG or JSON in docs/).
5. tests/: every fixture is synthetic, and no test reads STL_DATA_DIR or the real .cache/.

Rules: don't open .env, .cache/ or the GRID data folder. Don't run ingest, probe or tuning
scripts. You may run the tests.

Output a table: severity (high/medium/low), file:line, what could happen, suggested fix.
Include only problems you can point to in the code. If an area is clean, say so in one line.
Then stop and wait for me to choose which fixes to make.
```

When you've picked the fixes, paste this in the same session:

```text
Fix findings <numbers>. Smallest change for each, with a synthetic test that fails without
the fix. Don't loosen any guard.
Done when these pass:
  .venv/Scripts/python -m pytest -q
  .venv/Scripts/python -m ruff check src tests scripts
Then tick 2.6 in docs/BUILD_PLAN.md and append one entry to the end of AI_SHOWCASE.md in the
shape given in .claude/commands/log-ai-session.md (agent: Junie, IDE: PyCharm, screenshot
docs/showcase/junie-2.6.png). List the findings I chose not to fix too. Leave "Human
correction" and "Time saved" as "(fill in)". Don't commit.
```

If there's nothing to fix, replace the first paragraph with "No fixes needed."

## Task 3.6: property-style tests for setups and drift

```text
Read AGENTS.md and .junie/guidelines.md first and follow them.

Task 3.6 from docs/BUILD_PLAN.md: create tests/test_properties.py with property-style tests
for src/utilitylens/setups.py and src/utilitylens/drift.py. Look at tests/test_setups.py and
tests/test_analytics.py first and don't repeat them.

Generate random synthetic rounds with random.Random(seed) and pytest parametrize over about
50 seeds: 0 to 40 rounds, 0 to 4 casts each, a few kinds and zones, times from -20 to 44 s,
won in True/False/None. Use build_round and Cast. Don't add hypothesis or any dependency.

Properties of fingerprint():
- sum of setup n + n_rare_rounds + n_no_utility == n_rounds
- no round is in two setups, and no setup has n < 3
- a round with no casts is never in a setup
- every tell has support >= 3 and 2 <= hits <= support
- p and win_rate lie inside their interval (allow 1e-9 for float rounding)
- the same input gives the same output twice

Properties of drift():
- recent_n + baseline_n == number of rounds
- for each setup, recent + baseline == that setup's n
- anything labelled "new" has recent >= 3

Explicit edge cases: 0, 1 and 2 rounds; all rounds without utility; three identical rounds;
no recent series; and every series recent, so the baseline is empty.

For the empty baseline, first tell me what drift() labels "new" and whether the app can
reach that case (see how src/utilitylens/scout.py calls it). Suggest whether to change it and
wait for my answer before editing src/.

Don't assert that shuffling the rounds gives the same setups: tied distances in average
linkage can legitimately merge differently.

Rules: synthetic data only. Don't read .env, .cache/ or the GRID data folder. Never weaken a
property to make it pass; report it instead. Keep the new file under about 10 seconds.

Done when these pass:
  .venv/Scripts/python -m pytest -q
  .venv/Scripts/python -m ruff check src tests scripts
Then tick 3.6 in docs/BUILD_PLAN.md and append one entry to the end of AI_SHOWCASE.md in the
shape given in .claude/commands/log-ai-session.md (agent: Junie, IDE: PyCharm, screenshot
docs/showcase/junie-3.6.png). Leave "Human correction" and "Time saved" as "(fill in)".
Don't commit.
```

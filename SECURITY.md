# Security & data-protection model

UtilityLens is a local tool that reads **licensed** GRID esports data. The main risk
isn't a classic breach. It's the licensed data, or something derived from it, leaving
the laptop: through git, a public server, or an AI agent's transcript. Every control
below exists to stop one of these paths, and each one is covered by a test in
`tests/test_security.py` or `tests/test_guards.py`.

## Threat model

| # | Threat | Control | Where |
|---|---|---|---|
| T1 | GRID data or a derived extract gets committed | Path rules (feeds, caches, CSV/parquet/pickle…), content signatures, size cap. Runs as a pre-commit hook, a Claude Bash hook on `git commit`, and in CI on every tracked file | `scripts/guard_no_data.py` |
| T2 | Data reaches git history some other way (amend, rebase, a pushed branch) | `--history` scan of every path on every ref, in the **pre-push** hook and in CI with `fetch-depth: 0` | `install_git_hooks.sh`, `.github/workflows/ci.yml` |
| T3 | An AI agent bypasses the guard | Claude hooks block `git add -A/./*/:/`, `commit -a`, `--no-verify`, `commit -n`, `core.hooksPath` overrides and force pushes. A Write/Edit hook blocks data-like files inside the repo | `scripts/claude_bash_guard.py`, `scripts/claude_write_guard.py` |
| T4 | A guard silently doesn't run (fail-open) | Hooks **fail closed**: a bad payload or no Python means blocked. `pyrun.sh` avoids the Windows `python3` Store stub, which used to make the hook exit 49 without running | `scripts/pyrun.sh` |
| T5 | Secrets committed (API keys, tokens, private keys) | Secret patterns (AWS, GitHub, Anthropic, OpenAI-style, Slack, Google, PEM keys). The `SYNTHETIC FIXTURE` marker never excuses a secret. `.env*` blocked except `.env.example`; agents denied `Read(.env)` | `guard_no_data.py`, `.claude/settings.json` |
| T6 | Derived data served beyond the laptop (licence) | API refuses to bind any non-loopback host. The one exception is the hackathon demo: static files for at most 3 teams × 3 maps, uploaded by hand. Its exporter stops on any field not on its reviewed list or any GRID id, rounds positions to 0.5 m and caps the size | `utilitylens.api.serve`, `utilitylens/demo.py`, `tests/test_demo.py` |
| T7 | A malicious web page reads the local API (DNS rebinding / CORS) | `TrustedHostMiddleware` allow-list (`127.0.0.1`, `localhost`, `[::1]`). CORS only for the local Vite origin, no credentials. Reads are GET; the one write (PUT `/api/zones/{map}`, coach polygons into gitignored `.cache/zones.json`) also checks Origin, requires JSON and validates names, sizes and coordinates. The cache is opened read-only | `utilitylens/api.py` |
| T8 | Clickjacking / content sniffing on API responses | `X-Frame-Options: DENY`, `CSP default-src 'none'; frame-ancestors 'none'`, `nosniff`, `no-referrer`, `Cache-Control: no-store`, no server banner | `utilitylens/api.py` |
| T9 | Path traversal via a series ID (`../../…`) | Strict series-ID allow-list before any path is built | `config.validate_series_id` |
| T10 | Data or cache dir misconfigured into the repo (incl. case or symlink tricks on Windows) | Resolved, case-normalised containment checks. Cache must be outside the repo or under the gitignored `.cache/`; do not point `UTILITYLENS_CACHE_DIR` at a cloud-synced or network folder | `config.data_dir`, `config.cache_dir` |
| T11 | Corrupt or hostile feed lines (huge lines, bad JSON) | Line-length cap, typed `FeedFormatError` with line number and **no line content** (nothing leaks into logs or agent transcripts) | `utilitylens/gridio.py` |
| T12 | Code execution via YAML | `yaml.safe_load` only, plus strict schema validation of the ability catalogue | `utilitylens/catalogue.py` |
| T13 | Data sent to an external LLM | By design there are no LLM calls on the data. Insights are computed, not generated (`docs/PRODUCT_SPEC.md` → Won't) | product decision |
| T14 | Vulnerable dependencies / over-privileged CI | `pip-audit` in CI. Workflow `permissions: contents: read`, `persist-credentials: false`, no secrets | `.github/workflows/ci.yml` |

## Verify it yourself
```bash
make check                 # lint + tests + guard over tracked files and full history
python scripts/guard_no_data.py --history
```

## Known limits (stated honestly)
- Pattern-based guards can't catch every derived form, for example a screenshot of a
  table. Human review of every diff is still part of the workflow (`AGENTS.md`).
- `git commit --no-verify` typed by a human bypasses local hooks. CI's history scan
  is the backstop.
- Actions are pinned to major tags, not commit SHAs. Pin SHAs if the repo outlives
  the hackathon.

## Reporting
This is a hackathon project. If you spot a problem, open a GitHub issue **without**
pasting any GRID data, or contact the maintainer listed in `LICENSE`.

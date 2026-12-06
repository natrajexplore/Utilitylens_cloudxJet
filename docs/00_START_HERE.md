# Start here — first 90 minutes

## 1. Folder layout on your computer
```
hackathon/
├── stl-hackathon-2026-grid-starter/   ← data clone (never inside the repo)
└── utilitylens/                       ← this kit = your public GitHub repo
```

## 2. One-time setup
1. Devpost: cloud9.devpost.com → Join Hackathon → claim the All Products Pack and
   AI Ultimate codes (limited supply, so do this today).
2. JetBrains Toolbox → install **PyCharm**, **WebStorm**, **DataGrip**.
3. In PyCharm: Settings → Plugins → install **JetBrains Air** → connect **Claude
   Agent** (your Claude subscription) and enable **Junie**.
4. Clone the data (sparse, VALORANT only, ~a few hundred MB instead of 1.4 GB):
   ```bash
   git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
   cd stl-hackathon-2026-grid-starter
   git sparse-checkout set val val-ability-supplements meta
   ```
5. Unzip this kit into `hackathon/utilitylens`, then:
   ```bash
   cd utilitylens && git init && git branch -M main
   make setup && make test          # 39 tests should pass
   git add AGENTS.md CLAUDE.md README.md LICENSE .gitignore .env.example pyproject.toml Makefile \
           AI_SHOWCASE.md docs src tests scripts web .claude .junie
   git commit -m "Initial UtilityLens kit"
   ```
6. GitHub → new **public** repo `utilitylens` → push → check the About sidebar shows
   "MIT license". Set the description and topics (valorant, esports, jetbrains, grid).
7. Open the folder in PyCharm (so `.idea/` gets created) and commit the shareable
   `.idea` files later (see .gitignore notes).
8. Post `docs/DISCORD_QUESTIONS.md` on the Cloud9 Discord.

## 3. First agent session (in PyCharm → Air → Claude Agent)
Paste this:
> Read CLAUDE.md, AGENTS.md, docs/PRODUCT_SPEC.md, docs/ARCHITECTURE.md and
> docs/BUILD_PLAN.md. Then run /probe-data on three VALORANT series that include
> Cloud9 or a Game Changers team: pick them from val/series.csv (one VCT Americas 2025,
> one 2026 event, one Game Changers). Update docs/ASSUMPTIONS.md and tell me which
> `# VERIFY:` lines in src/ are now confirmed or wrong. Don't write ingest code yet.

Then take a screenshot of the Air session for `AI_SHOWCASE.md`.

## 4. Daily rhythm (works with a day job)
- Weekday evenings (1.5–2 h): one BUILD_PLAN task per session → tests → `/log-ai-session`.
- Weekends: one phase milestone + screenshots.
- Every Sunday: `/compliance-audit`.
- Give at least one task per phase to Junie (marked [Junie]).

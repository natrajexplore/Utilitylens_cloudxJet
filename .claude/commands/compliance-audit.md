---
description: Audit the repo against the hackathon rules, data licence and Riot policies
---
Go through docs/COMPLIANCE_CHECKLIST.md section by section and check the repo itself:

- Run `git ls-files | python scripts/guard_no_data.py --stdin` and
  `git log --all --name-only --pretty=format: | sort -u | python scripts/guard_no_data.py --stdin`.
- LICENSE exists at the root and is MIT; README has the Riot disclaimer; the web footer
  and /health endpoint show it.
- No Riot art in `web/` or docs (search for image files and check where each came from).
- No ratings/rankings/betting language in UI strings.
- README run instructions work from a fresh clone (walk through them literally).
- `.idea/` shareable files, `.junie/`, `.air/` are tracked; local IDE files are ignored.
- AI_SHOWCASE.md has a session log and screenshots for each phase.
- docs/METHODOLOGY.md and docs/DEVPOST_SUBMISSION.md are filled, English, consistent
  with what the app actually does.

Report a table: item | pass/fail | evidence | fix. Don't change files until I approve the fixes.

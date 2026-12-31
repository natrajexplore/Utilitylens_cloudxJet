# Compliance checklist — every mandatory rule, mapped to an action

Source: Official Rules (Cloud9 x JetBrains: Sky's The Limit 2026), the GRID starter
repo README/AGENTS.md/LICENSE, and Riot's developer policies. Tick each box before
you submit. "Owner" is you unless noted.

## A. Dates (all Pacific Time; IST conversions added)
| Milestone | Official time | Your time (IST) |
|---|---|---|
| Submission deadline | Jan 12 2027, 11:00 am PT | **Jan 13 2027, 00:30 am IST** |
| Judging | Jan 27 – Feb 3 2027 | — |
| Winners announced | ~Feb 8 2027, 12:00 pm PT | ~Feb 9, 01:30 am IST |

- [ ] Internal deadline: submit by **Jan 11 2027, 21:00 IST** (one day of buffer).
- [ ] Nothing can be edited after the deadline → the submitted repo commit, video and
      demo must already be final. Keep the build working through Feb 3 (judging ends).

## B. Eligibility & registration
- [ ] Age of majority in India (18+). India is not on the excluded list.
- [ ] Not employed by / family of Cloud9, Devpost, JetBrains, GRID or a judge's employer.
      (Cognizant is not a Promotion Entity — fine.)
- [ ] Registered on cloud9.devpost.com ("Join Hackathon").
- [ ] Claimed the All Products Pack code + AI Ultimate code (while supplies last).
      AI Ultimate needs an IDE/All Products licence, trial or EAP to activate; student
      licences don't count.
- [ ] If entering as a team: one Representative submits; all members eligible.

## C. Project requirements
- [ ] Category 1 (VAL/GC) theme: scouting + tactical intelligence for pro VALORANT and
      Game Changers coaches. Covers both blueprints (utility engine + Operator profiler).
- [ ] Built with at least one JetBrains tool. Plan: PyCharm + WebStorm + DataGrip +
      JetBrains Air (Claude Agent) + Junie. Evidence: committed `.idea/` (shared
      parts), `.junie/`, `.air/` if created, screenshots in `AI_SHOWCASE.md`.
- [ ] Newly created during the Submission Period (repo created after Nov 17 2026). ✅
- [ ] Installs and runs consistently; works exactly as shown in the video.
- [ ] Third-party data: GRID data used under the hackathon licence only; Riot
      developer policies followed (section F).

## D. Submission form (Devpost "Enter a Submission")
- [ ] Public GitHub repo URL. All source, assets and run instructions present.
- [ ] Open-source licence file (MIT) **visible in the GitHub About sidebar** — check on
      github.com after pushing, the sidebar must say "MIT license".
- [ ] `.idea/` (shareable files), `.junie/` and `.air/` committed as evidence.
- [ ] Text description: features + functionality + how JetBrains tools were used
      (name them: PyCharm, WebStorm, DataGrip, Air, Junie). GRID data optional — we use it.
- [ ] Judge-accessible build: repo + one-command run instructions (see `docs/DISCORD_QUESTIONS.md`
      Q1). Hosted demo: allowed and preferred by the organisers; `make demo-export`.
- [ ] Hosted demo: exported, reviewed locally, uploaded, link tested in a private window;
      take it down when winners are announced, or sooner if Cloud9 or GRID asks in writing.
- [ ] Demo video: **under 3:00**, public on YouTube, shows the app running on desktop,
      no copyrighted music, no third-party trademarks/art beyond plain-text names.
- [ ] Methodology write-up (`docs/METHODOLOGY.md`, also pasted into the form).
- [ ] Bonus prize link: `AI_SHOWCASE.md` in the public repo (direct URL).
- [ ] Everything in English.
- [ ] Testing access free and unrestricted until Feb 3 2027.

## E. Data licence (GRID starter repo)
- [ ] No data files, decompressed copies, caches, DuckDB files or derived extracts in
      git history — ever. Run `make guard` before each push. If one slips in: stop,
      do not push, rewrite history (see `docs/ARCHITECTURE.md` → "If data gets committed").
- [ ] No hosted backend or database. Only the static demo's finished results are online.
- [ ] No training of models that outlive the hackathon. No commercial or betting use.
- [ ] Stop using the data after the hackathon ends.
- [ ] Small excerpts only to demonstrate to judges (video/screenshots are fine).

## F. Riot Games developer policies
- [ ] Disclaimer in README + app footer (wording in README).
- [ ] No Riot art/assets (no portraits, icons, minimap images, logos, audio).
- [ ] No ELO/MMR-style ratings or player rankings.
- [ ] No betting/gambling, no crypto, no monetisation.
- [ ] Doesn't de-anonymise anyone (pro players are public; don't add personal data).

## G. Intellectual property
- [ ] Original work; any open-source libraries comply with their licences.
- [ ] No copyrighted music in the video (use silence, your voice, or self-made audio).
- [ ] Cloud9 name used only descriptively ("built for the Cloud9 x JetBrains
      hackathon"); no Cloud9 logo unless the organisers provide it for this use.

## H. Judging-criteria readiness (equal weight)
- [ ] Technological implementation: non-trivial pipeline + tests + visible JetBrains use.
- [ ] Design: complete coach workflow (pick opponent → map → setups → dossier), not a PoC.
- [ ] Potential impact: name the user (analyst/coach), the problem (hours of VOD
      review), and show the time saved in the video.
- [ ] Quality of idea: landing-point estimation + setup fingerprints + data-drawn maps.
- [ ] Presentation: problem → who → demo end-to-end → why it matters, in < 3 min.

## I. Prize admin (only if you win)
- [ ] Return affidavit/forms within 10 business days. W-8BEN as an India resident.
- [ ] You pay wire/FX fees and Indian tax. GDC trip: you arrange a US visa in time
      (GDC is normally held in March in San Francisco — check the 2027 dates and start the
      visa process early; US visa wait times from India can be long).

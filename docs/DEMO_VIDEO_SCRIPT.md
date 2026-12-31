# Demo video script: hard limit 3:00 (aim for 2:45)

Every click below was rehearsed in the app on Dec 7 2026, from a fresh GitHub clone.
Numbers are left as `[blanks]` on purpose: read them off your own screen on recording
day, so the voice-over always matches the picture (and no derived data sits in git).

**The story in one line:** their most common attack setup this season is gone from their
last three series, and UtilityLens shows what replaced it.

## Before you record
1. Build the demo cache (Git Bash, about 90 s). Stop the app first: it holds the cache open.
   ```bash
   .venv/Scripts/python -m utilitylens.ingest --team 53638 --since 2026-01-01
   .venv/Scripts/python -m utilitylens.api
   ```
   Team 53638 is Made In Brazil (Game Changers). Why this team: normal-rate data,
   many rounds on Haven, repeated Operator holds and a clear change in recent series.
   Avoid Cloud9 for the demo: its VCT Americas 2025 series are ~1 Hz, so the app
   (correctly) shows low-confidence warnings.
2. Don't draw zones on Haven before recording. Zones change the clustering, so the setups
   and numbers would differ from the rehearsed ones.
3. Open http://127.0.0.1:8000 at 1920×1080, browser zoom 110%. Hide bookmarks, other tabs
   and notifications. Click through once to warm up the screens.
4. Fill in the blanks, read the script aloud once with a timer.

## Script

| Time | Screen and clicks | Voice-over |
|---|---|---|
| 0:00–0:14 | Title card: "UtilityLens: see the opponent's utility before they throw it" | "Before a VALORANT match, coaches study hours of video to learn where the opponent throws utility. UtilityLens turns official match data into that scouting report, for VCT and Game Changers teams." |
| 0:14–0:27 | Tick **Game Changers only**. Pick **Made In Brazil**, **haven**, **Attack** | "Pick an opponent, a map and a side. This is a Game Changers team's 2026 season: [series] series of GRID data, ingested on my laptop in about ninety seconds." |
| 0:27–0:58 | **Utility Atlas**: untick all but smoke and molly, click **0:00–0:20**, then drag the sliders | "Here are their early smokes and mollies. There's no game art: the map is drawn from where players walked. Solid dots are estimated landing points, and bigger halos mean less certainty. When the data can't tell us where something landed, we draw a dashed ring at the caster instead of guessing." |
| 0:58–1:30 | **Setups & tells**: point at the first card, click the second, scroll to **Early tells** | "Similar rounds are grouped into setups. This is their most common one: [n] of [rounds] attack rounds, with the win rate and its confidence interval. Below are the early cues that go with each setup. They describe past rounds; they're not predictions, so a coach knows what to check on video." |
| 1:30–1:55 | **What changed**, "Last 3 series": point at the top **DROPPED** row, then the top **NEW** row | "Now the question every coach asks: what changed? That most common setup? Zero of their last [recent rounds] rounds. This one replaced it: [k] recent rounds, against [b] before. Prepare for the season average, and you prepare for the wrong team." |
| 1:55–2:10 | **Operator**: point at discs 1 and 2 and their lines | "The Operator view shows who buys it, on which side, and the spots they've got repeat kills from, with the angles." |
| 2:10–2:28 | **Counter plan** for 5 s, then **Dossier** → **Print / Save as PDF** | "Rules, not a chatbot, turn these patterns into counter-plan prompts, each with its evidence. And it all prints as a dossier, one page per map." |
| 2:28–2:43 | Montage: your real JetBrains tools (see below) | "I built it with [tools you really used], with AI agents under one shared rulebook and guards that keep the licensed data out of git." |
| 2:43–2:50 | End card: repo URL + "UtilityLens isn't endorsed by Riot Games" | "UtilityLens. Scouting that shows its work." |

### Where each blank is on screen
| Blank | Read it from |
|---|---|
| [series] | Opponent picker, in brackets after the team name |
| [n], [rounds] | Setups: the `n=` badge on the first card; the `rounds=` badge next to "Attack" |
| [recent rounds] | What changed: the "Recent: last 3 series (… rounds)" line |
| [k], [b] | What changed: first **NEW** row, "recent k/…" and "before b/…" |

Check that the top **DROPPED** row has the same name as the first setup card. If it
doesn't (different cache), reword the 1:30 line to what your screen shows.

### JetBrains montage (15 s, must be real)
The rules require a JetBrains tool, so this shot matters. Only name and show tools you
have really used on this project, for example PyCharm with the tests green, Claude Agent
in Air, a Junie task, or DataGrip showing the cache **schema** (not rows of match data).

## Don't say
- "Predicts" or "78% chance they go B". Tells are descriptive and in-sample.
- "Exact landing spot". Landing points are estimates.
- "A, B or C site". The app infers sites and names them by compass direction.
- "Saves X hours", unless you timed it yourself.
- "Best player" or any ranking.

## If you run over 2:50
Cut in this order: the slider drag in the Atlas, the Counter plan shot, the Operator line
about angles. Never cut "What changed" or the JetBrains montage.

## Checklist before upload
- [ ] Under 3:00, public on YouTube, English captions checked by hand
- [ ] Every number spoken matches the number on screen
- [ ] No music you don't own, no Riot art, no game footage, no team logos
- [ ] No `.env`, terminal paths, email or personal tabs visible
- [x] Discord Q4 (showing GRID-derived visuals in the video) answered: yes

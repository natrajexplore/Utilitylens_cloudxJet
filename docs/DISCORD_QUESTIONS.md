# Questions to ask the organisers (Cloud9 Discord / support@devpost.com)

Rule 11: if a term may be ambiguous you must ask in writing before the deadline.
Post these early (in the hackathon help channel), screenshot the answers, and keep
them in this file.

**Q1 — Hosted demo vs data licence.**
"The rules ask for a working demo link for websites, but the GRID data licence says
not to publish data or derived datasets outside our machine. For a web app built on
the GRID data, is a public repo with one-command local setup (judges clone the
starter repo and point our app at it) acceptable as the judge-accessible build? Or may
we host a demo that shows only aggregated views for a few series?"
Answer: **Yes to both; a hosted demo is preferred.** Not asked again: the pinned messages
say the licence answers apply to every participant. Paraphrased from the organiser (C9 Julien C.):
- A public demo that serves derived results is allowed. Limiting it to judges is optional.
  Do not re-host the starter files as provided. ([11 Dec, pinned](https://discord.com/channels/142123758709112832/1553469353612017764/1580830601999683725),
  [10 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1580303654706094303))
- An app where the user supplies the data is eligible but not recommended; it is the
  fallback when hosting is not possible. ([10 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1580301557956743219))
- An app that does nothing without a local file may be a poor user experience.
  ([21 Nov](https://discord.com/channels/142123758709112832/1553469353612017764/1573644334618910743))

**Q2 — Claude Agent via JetBrains Air.**
"Does building primarily with Claude Agent running inside JetBrains Air in PyCharm and
WebStorm (plus Junie for tests) satisfy 'at least one JetBrains tool' and qualify for
the Best AI-Powered Workflow Story bonus?"
Answer: **Waiting for a reply.** Posted 31 Dec 2026, 18:03 IST, reworded to match the tools
really used (Junie in PyCharm, DataGrip, Claude Code in a terminal):
[our message](https://discord.com/channels/142123758709112832/1553469353612017764/1588173163412463738). Related answers to other entrants:
- A prototype made in PyCharm with the final version written by an outside AI tool meets the
  requirement, if all of it is declared in the form. ([29 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1587195425092407358))
- Required: build with a JetBrains tool, and explain which ones were used and what each did.
  Committing `.idea`, `.junie` or `.air` is encouraged. ([14 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1582025692818964591))
- Not covered yet: whether our workflow qualifies for the bonus prize.

**Q3 — Agent/ability/map names.**
"For a Category 1 scouting tool, is showing VALORANT agent, ability and map names as
plain text (no Riot art, maps drawn from GRID position data) acceptable?"
Answer: **Yes, by a broader answer.** Not asked again: map and agent art is allowed if the
project follows Riot's developer policies ([22 Nov](https://discord.com/channels/142123758709112832/1553469353612017764/1573775264012435599)), and plain-text
team names are fine ([24 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1585515714985590926)). We use less than that: names as text,
no art. Riot compliance stays our responsibility.

**Q4 — Small excerpts in the video.**
"Can the demo video show visualisations computed from GRID data (team names,
positions on our own map rendering)?"
Answer: **Yes.** Not asked again: results, statistics and charts derived from the data may be
shown in demos ([11 Dec, pinned](https://discord.com/channels/142123758709112832/1553469353612017764/1580830601999683725)), heatmaps and match summaries may
stay public after the hackathon ([18 Dec, pinned](https://discord.com/channels/142123758709112832/1553469353612017764/1583194728843837582)), and a public video
may show a real series with team names ([10 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1580301557956743219)).

**Also found: MIT and fitted numbers (29 Dec).**
The organiser told another entrant that an MIT licence covers only their own code. Numbers
fitted from the data should be computed at runtime, or marked as not covered by MIT and
provided for the hackathon demonstration only. ([29 Dec](https://discord.com/channels/142123758709112832/1553469353612017764/1587520300004802693))
Done 31 Dec: `NOTICE.md` and the README carve out our fitted distances and tuned settings.

---
description: Work on the next unchecked task of a build phase from docs/BUILD_PLAN.md
argument-hint: <phase number, e.g. 2>
---
Read AGENTS.md, docs/BUILD_PLAN.md, docs/ASSUMPTIONS.md and the files the task touches.

1. Find the first unchecked task in Phase $ARGUMENTS of docs/BUILD_PLAN.md. If it is
   marked [Junie], stop and tell me to run it in Junie instead.
2. Restate the task, the files you will change and the tests you will add. Wait for my
   "go" if the task changes the data model or an API contract; otherwise continue.
3. Implement it in small steps. Any data field you have not verified gets a
   `# VERIFY:` comment and a row in docs/ASSUMPTIONS.md. Probe first when possible.
4. Run `make test` (and `make lint`). Fix until green.
5. Tick the box in docs/BUILD_PLAN.md, then run the /log-ai-session steps.
6. Stage explicit paths only, show me `git diff --cached --name-only`, and propose a
   commit message. Don't commit until I confirm.

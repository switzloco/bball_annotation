# Backlog

One Markdown file per task: `T-xxxx-short-slug.md`. The producer agent (or you) adds tasks;
engineer agents claim and finish them.

## Task file format

```markdown
---
id: T-0101
title: Momentum locomotion
status: todo            # todo | in_progress | review | done | blocked
milestone: M1
area: gameplay          # gameplay | animation | render | perf | audio | ai | rules | qa | infra
priority: P0            # P0 (next) | P1 | P2
owner: hoops_gameplay_engineer
depends_on: []
quality_bar: [Q2]
qa_scenarios: [drive_right_layup, cross_combo]
branch: ""              # filled when claimed, e.g. studio/T-0101-momentum
preview_tag: ""         # filled after CI, e.g. t-0101
---

## Problem
What is wrong today, with file/line references.

## Change
What to build. Keep it to one reviewable change (aim for < 600 lines diff).

## Acceptance
- Measurable checks (unit tests, telemetry thresholds, critique dimension targets).

## Notes / log
- Dated entries from agents: what was tried, CI build IDs, critique scores.
```

## Lifecycle
1. `todo` → an iteration claims it: sets `status: in_progress`, `branch`, creates the branch.
2. Work + local checks → push branch → `scripts/ci.ps1 -Tag t-xxxx`.
3. CI green + critique read → `status: review`; QA critic agent reviews.
4. Pass → merge into `game-dev`, `status: done`, log entry. Fail → back to `in_progress` with findings.
5. `blocked` needs a human (credentials, assets, decisions). Write exactly what is needed.

## Picking order
Highest priority first, then lowest id, skipping tasks whose `depends_on` are not `done`.

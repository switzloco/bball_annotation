---
id: T-0001
title: Studio infrastructure (QA harness, CI, preview, critique, agents)
status: done
milestone: M0
area: infra
priority: P0
owner: hoops_producer
depends_on: []
quality_bar: []
qa_scenarios: [idle_sizeup, drive_right_layup, hesi_blowby, cross_combo, stepback_three, defense_slide]
branch: game-dev
preview_tag: dev
---

## Problem
No version control (fixed in `ab1ec43`), no way to see the game run while remote, no backlog, no repeatable pipeline.

## Change
- `src/qa/` QA driver + scenarios + `window.__HOOPS_QA__` contract.
- `qa/capture.mjs`, `qa/critique.py`, `cloudbuild.ci.yaml`, `scripts/*.ps1`.
- Studio docs, backlog, agents, skills, rule, sprint workflow.

## Acceptance
- One command (`scripts/ci.ps1 -Tag dev`) produces: green CI, preview URL, one mp4 per scenario in GCS, `critique.md`.

## Notes / log
- 2026-12-26: Code committed to git and pushed (`ab1ec43`). Infra in progress.
- 2026-12-26: Infra committed on `game-dev` (`fc617ca`). First CI attempt (e0034c06) failed: `python3` missing in cloud-sdk:slim (preview deploy itself worked with 0% traffic). Fixed.
- 2026-12-26: CI build `7bafdb4f-fa4c-4cb9-be67-59507229b7ff` SUCCESS in 9m08s. 7/7 scenarios captured, 0 runtime errors, critique by `gemini-4-hydrogen`. Baseline scores recorded in `QUALITY_BAR.md`. Preview: https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app. Live traffic stayed 100% on revision 00007-4f8.

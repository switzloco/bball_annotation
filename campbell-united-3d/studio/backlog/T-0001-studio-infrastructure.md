---
id: T-0001
title: Studio infrastructure (QA harness, CI, preview, critique, agents)
status: in_progress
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

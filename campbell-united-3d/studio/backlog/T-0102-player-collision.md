---
id: T-0102
title: Player body collision and contact
status: in_progress
milestone: M1
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0101]
quality_bar: [Q5]
qa_scenarios: [drive_right_layup, defense_slide]
branch: "studio/T-0102-player-collision"
preview_tag: "t-0102"
---

## Problem
There is no collision between players (search for collide/separat in `game3d.ts` returns nothing). The only contact is a `resist = 0.56` speed multiplier when a defender is in front.

## Change
- Capsule-vs-capsule separation for all 10 players every step (radius from build type, ~0.9–1.15 ft), mass-weighted push.
- Body-up on drives: when the ball handler hits a set defender, transfer momentum, short stumble state, and a small ball-control penalty.
- Expose `minPlayerDistanceFt` in QA telemetry.

## Acceptance
- Unit test: two players driven into each other never get closer than the sum of radii minus 0.05 ft.
- QA telemetry: `minPlayerDistanceFt` ≥ 1.6 ft across all scenarios.

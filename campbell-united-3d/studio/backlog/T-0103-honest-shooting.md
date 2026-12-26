---
id: T-0103
title: Honest shooting (remove pre-decided makes)
status: todo
milestone: M1
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0001]
quality_bar: [Q6]
qa_scenarios: [stepback_three, drive_right_layup]
branch: ""
preview_tag: ""
---

## Problem
`launchShot` in `src/engine3d/game3d.ts` decides `shouldMake` with a dice roll before the ball flies, then aims the ball to make or miss. Green releases always go in; dunks always go in.

## Change
- Compute the ideal launch vector, then add an error cone whose size comes from timing quality, contest, distance, fatigue and shooter attributes. Let `stepBallPhysics3D` decide the outcome.
- Green = very small error cone (not zero). Dunks can be blocked or rim out on contest.
- Calibrate the cone so open-shot make rates by distance match the roster attributes (write the table in the task log).

## Acceptance
- No code path sets the outcome before flight (grep for `shouldMake` returns nothing).
- Monte Carlo test (2,000 seeded shots per bucket): open 3PT make% for an 85 shooter between 38–46%, contested between 25–34%, layups 55–72%.

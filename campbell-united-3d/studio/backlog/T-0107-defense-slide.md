---
id: T-0107
title: User defense input direction and defensive slide footwork
status: todo
milestone: M1
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0001]
quality_bar: [Q2, Q7]
qa_scenarios: [defense_slide]
branch: ""
preview_tag: ""
---

## Problem (from QA build 7bafdb4f, scenario `defense_slide`)
- [blocker 00:00.3] User defender moves away from the ball handler; telemetry reports `home_0` in `idle` the whole time.
- [blocker 00:00.5–00:04.8] Defender translates laterally in a locked crouch with zero stepping ("foot skating").
- Defensive stance only triggers from `team === 'defense'` checks in `MotionClips3D.ts`; locomotion stride phase barely advances for the user defender.

## Change
- Verify court-space input mapping for the user defender (QA scenarios feed court-space `moveX`; on phone the camera transform applies) and fix any sign issue.
- Give defenders a real lateral shuffle: stride phase from distance, slide pose with alternating push-off, no crossing feet.
- Set `moveType` to a defensive locomotion state so telemetry and animation agree.

## Acceptance
- `defense_slide` critique: no "skating" blockers; locomotion_feet ≥ 5.
- Unit test: user defender with `moveX = +0.8` moves +x in court space.

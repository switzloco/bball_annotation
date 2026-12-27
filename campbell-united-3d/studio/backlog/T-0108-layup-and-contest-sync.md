---
id: T-0108
title: Layup plays as a two-hand jumper; off-ball defenders all raise arms on every shot
status: todo
milestone: M1
area: animation
priority: P0
owner: hoops_animation_engineer
depends_on: [T-0001]
quality_bar: [Q4, Q7]
qa_scenarios: [drive_right_layup, stepback_three, cpu_possession]
branch: ""
preview_tag: ""
---

## Problem (from QA build 7bafdb4f)
- `drive_right_layup` [blocker 00:01.7]: telemetry says `layup`, but the video shows the player stopping on two feet and shooting a vertical two-handed overhead shot. Confirmed in the frame strip.
- [major 00:02.0] At release nearly every player on the court raises both arms straight up in the same stiff pose and holds it until 00:03.3. Cause: `stepAIDefenders` makes every defender within 5.5 ft of his man jump into `contest` on any shot.

## Change
- Make the layup pose actually read as a one-foot layup (inside-foot takeoff, high knee, one-hand finish) and confirm the evaluation order in `evaluateBasketballPose` does not fall through to the jumper.
- Only the closest defender (and a help big near the rim) contests; others turn and box out / watch the ball.

## Acceptance
- `drive_right_layup` critique: expectation_met = true; no "two-handed jumper" defect.
- No scenario has more than 2 players in `contest` at the same time (telemetry check).

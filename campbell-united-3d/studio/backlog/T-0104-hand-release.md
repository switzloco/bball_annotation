---
id: T-0104
title: Release the ball from the hand bone
status: todo
milestone: M1
area: animation
priority: P0
owner: hoops_animation_engineer
depends_on: [T-0103]
quality_bar: [Q3]
qa_scenarios: [stepback_three, drive_right_layup]
branch: ""
preview_tag: ""
---

## Problem
The ball is drawn locked to the hand (`ThreeCourtStage.ts`), but `launchShot` starts flight from an engine estimate, so the ball can pop at release. Simulation and render disagree about where the ball is.

## Change
- Add a pure-math hand position solver usable by the simulation (forward kinematics of the 17-bone pose without Three.js scene graph), or have the simulation own a "release point" curve that the animation is authored to match.
- Shot, pass and layup releases start at that point. Render no longer overrides the ball position once it is in flight.
- Add `ballToHandFt` to QA telemetry while the ball is held.

## Acceptance
- QA telemetry: render-vs-sim ball position at release differs by < 0.15 ft.
- Critique reports no "ball pops/teleports at release" defects.

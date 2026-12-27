---
id: T-0101
title: Momentum locomotion and distance-driven strides
status: in_progress
milestone: M1
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0001]
quality_bar: [Q2]
qa_scenarios: [drive_right_layup, cross_combo, idle_sizeup]
branch: "studio/T-0101-momentum-locomotion"
preview_tag: "t-0101"
---

## Problem
- Stick input sets velocity instantly (`active.vel.x = nx * speedFt * sprintMult * resist` in `src/engine3d/game3d.ts`). No acceleration, no deceleration, no cost to cutting.
- `stridePhase` advances at fixed rates in ~12 places (`stridePhase += dt * 10`), not from distance travelled, so legs don't match ground speed and feet slide.

## Change
- Add a per-player locomotion model in `engine3d/`: acceleration and deceleration curves scaled by `speed` attribute; a turn-rate limit with a short plant penalty for cuts over ~100°; sprint burst with stamina cost.
- Drive `stridePhase` from distance moved: `stridePhase += distance / strideLengthFt * PI` (stride length from height).
- Keep root-motion moves (crossover, hesi, stepback) using the same integrator.

## Acceptance
- Unit tests: 0→top speed takes 0.35–0.6 s; a 180° reversal takes ≥ 0.25 s; `stridePhase` change per frame is proportional to distance moved (±5%).
- Critique "foot sliding" defects drop vs the previous `dev` report on `drive_right_layup`.

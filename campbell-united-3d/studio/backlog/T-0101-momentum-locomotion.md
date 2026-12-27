---
id: T-0101
title: Momentum locomotion and distance-driven strides
status: done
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

## Verification (2026-12-26)
- **Local checks (`ff5446e`):** `npm run typecheck`, `npx vitest run` (**23/23 passed**, including 4 tests in `locomotion.test.ts` with full `-topSpeed * 0.95` reversal check), `npm run build` (**0 errors**).
- **Cloud Build Run 1:** `963ffba7-f542-4963-9cd2-9e94cd1fdb4e` (`377b3ae`, 3 scenarios) — `hoops_qa_critic` returned `FAIL` (`post_away_christian` retimed but not run, 4 decel `else` branches missed `pos`/`stridePhase`, root-motion bypassed `stepPlayerVelocity`, `baseDecel` unscaled). Fixed all in `ff5446e`.
- **Cloud Build Run 2:** `9af46dcf-eb3e-41f4-b03c-d640f53da5d6` (`ff5446e`, 4 scenarios: `drive_right_layup,cross_combo,idle_sizeup,post_away_christian`) — `STATUS: SUCCESS`, `gatesOk=True`, `0` errors, CI draw calls flat vs `dev` (`1006 / 1027 / 761 / 1020`).
  - `drive_right_layup`: `posture 4`, `locomotion_feet 4` (**+1 vs T-0108 & Run 1**), `ball_hand 4` (`-1` pre-existing `T-0104` release pop), `move_readability 4`, `contact 3`, `camera 5`. Defender backward-skating defect dropped out; one `[major]` Josh foot-sliding remark (`00:00.7–00:01.3`) remains.
  - `cross_combo`: every metric improved vs Run 1 (`minPlayerDist 0.35 → 1.57 ft`, `locomotion_feet 2 → 3`, `ball_hand 2 → 4`, `camera 5 → 6`).
  - `post_away_christian`: `PLAY: POST AWAY!` → `#44 POST OPEN! Post Away Seal` → dunk (`z = 1.73 → 3.34 ft`) → `CHAIN 1PT! 1.6 ft • DIME Evan`, `score: [1, 0]` held through `f=330` (`minPlayerDist=0.90 ft`).
  - **4-scenario avg:** `posture 3.5 | locomotion_feet 3.0 | ball_hand 3.8 | move_readability 3.2 | contact 2.5 | camera 5.5` (note: scenario subset differs from `T-0202`). Foot sliding is **improved, not eliminated**; `T-0102` collision is next.
- **QA Critic verdict (`hoops_qa_critic`):** `PASS`.

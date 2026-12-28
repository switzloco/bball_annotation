---
id: T-0204
title: Post-shot hoop-facing / gaze lock, dunk rim-clearance fix, and T-0203 follow-up polish
status: in_progress
milestone: M2
area: gameplay + animation
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0203]
quality_bar: [Q1, Q4, Q5, Q8]
qa_scenarios: [stepback_three, drive_right_layup, post_away_christian, cpu_possession, idle_sizeup]
branch: "studio/T-0204-post-shot-gaze-and-dunk-polish"
preview_tag: "t-0204"
---

## Verbatim User Feedback (2026-12-28)
> "Sometimes the players look away from the hoop after shooting, hella awk"

## Root Causes Found
1. **CPU shooters never squared `bodyFacing` to the hoop on pull-ups (`game3d.ts`):** `stepUserDefense` set `holder.bodyFacing = atan2(vel.x, vel.y)` during lateral movement, then skipped the CPU offense block while `ball.inFlight` was true — leaving shooters frozen 90°–135° sideways/away from the rim.
2. **`launchShot()` never squared `shooter.facing` / `shooter.bodyFacing` to the rim** before releasing or computing the hand release offset.
3. **User stick/WASD input immediately rotated the shooter away post-release (`stepUserOffense`):** As soon as `shotMeter.active` became `false`, holding stick/WASD spun `bodyFacing` toward `moveYaw` mid-air or during gooseneck `followThroughTimer`.
4. **`stepResetTransition()` immediately turned shooters 180° toward midcourt** after a made basket crossed the rim plane, even while `followThroughTimer > 0`.
5. **Missing rim/ball facing updates in `stepLooseRebound()`, `stepOffBallOffense()`, and `stepAIDefenders()` / `stepUserDefense()` during live shots**, plus double-filter yaw lag in `PlayerRig3D.ts`.

## Scope
1. Add safe `getRimYaw(p)` helper (preserving `p.bodyFacing` within `0.65 ft` of rim center to prevent 180° flips under the cylinder).
2. Square shooter immediately in `launchShot()` prior to calculating release hand offset; clamp `dunk` spawn radius within `<= 0.10 ft` of `(HOOP_X, HOOP_Y)` to fix pre-existing rim-clank misses on `SLAM!` dunks.
3. Lock user shooter facing/decel during airborne shot and `followThroughTimer > 0` in `stepUserOffense()` (with `minFinishY` front-of-cylinder guard and faster `shotMeter.active` gather yaw rate).
4. Add `else` deceleration/rim-facing branch for CPU shooter while `ball.inFlight` in `stepUserDefense()`, and watch the shot in `stepOffBallOffense()`, `stepAIDefenders()`, `stepUserDefense()`, and `stepLooseRebound()`.
5. Delay midcourt turn-away in `stepResetTransition()` until `jumpZ <= 0.05 && followThroughTimer <= 0`, and prefer settled players for `freeBallGrabber`.
6. Boost `PlayerRig3D.ts` yaw blend rate during active shot/follow-through poses (`26` vs `14`).
7. Fold in 3 surgical `T-0203` critic follow-ups: restore `offBallCooldown` in `skipCheckBall()`, clear `CHECK BALL` callouts immediately on pass-in, and surface `controlledQuirkBadge` on mobile / route `preset_park_bruisers` to Campbell Park in `App.tsx`.

## Acceptance Criteria
- User jump-shot / pull-up shooters stay within `< 0.20 rad` of `rimYaw` (`facing < 0.10 rad`) across all `followThroughTimer > 0` frames even with lateral/away stick input held (on both misses -> `loose_rebound` and makes -> `resetting`).
- CPU lateral pull-up shooters immediately square to `rimYaw` (`< 0.10 rad`) on release and remain squared during flight/follow-through.
- Dunks launched from `6.8 ft` score cleanly with `hasHitRim === false`.
- All unit tests & all 9 QA scenarios pass `minPlayerDistanceFt >= 1.6` and `maxSingleFrameStepFt <= 1.0`.
- Cloud Build CI (`t-0204`) passes gates with zero console errors; `hoops_qa_critic` returns PASS.

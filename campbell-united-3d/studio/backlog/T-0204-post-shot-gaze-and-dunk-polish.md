---
id: T-0204
title: Post-shot hoop-facing / gaze lock, dunk rim-clearance fix, and T-0203 follow-up polish
status: done
milestone: M2
area: gameplay + animation
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0203]
quality_bar: [Q1, Q4, Q5, Q8]
qa_scenarios: [idle_sizeup, drive_right_layup, hesi_blowby, cross_combo, stepback_three, defense_slide, cpu_possession, post_away_christian, check_up_and_fouls]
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
2. Square shooter immediately in `launchShot()` prior to calculating release hand offset; clamp `dunk` spawn radius within `<= 0.10 ft` of `(HOOP_X, HOOP_Y)` to fix pre-existing rim-clank misses on `SLAM!` dunks; downgrade instant CPU `dunk` beyond `3.4 ft` to `layup` (tightened `wantsDrive` target to `±1.35 ft`) to eliminate 5.73 ft ball teleport.
3. Lock user shooter facing/decel during airborne shot and `followThroughTimer > 0` in `stepUserOffense()` (with consistent front-of-cylinder `minFinishY` guard and faster `shotMeter.active` gather yaw rate).
4. Resolve `holder` to `shooterAtRelease` during `ball.flightType === 'shot'` in `stepUserDefense()` (zero double-integration!), and watch the shot in `stepOffBallOffense()`, `stepAIDefenders()`, `stepUserDefense()`, and `stepLooseRebound()` (`followThroughTimer > 0.25` prompt rebound unlock).
5. Delay midcourt turn-away in `stepResetTransition()` until `jumpZ <= 0.05 && followThroughTimer <= 0`, and prefer settled players for `freeBallGrabber`.
6. Boost `PlayerRig3D.ts` yaw blend rate during active shot/follow-through poses (`26` vs `14`).
7. Fold in 3 surgical `T-0203` critic follow-ups: restore `offBallCooldown = 1.65` in `skipCheckBall()`, clear `CHECK BALL` callouts immediately on pass-in, show compact emoji-only `controlledQuirkBadge` on mobile (`md:inline` full badge) with readable `controlledName`, and route `preset_park_bruisers` to Campbell Park in `App.tsx`.
8. Add `look` (`facing`) and `ft` (`followThroughTimer`) fields to `QaPlayerSample` in `src/qa/driver.ts` (`version: 1` preserved).

## Acceptance Criteria
- User jump-shot / pull-up shooters stay within `< 0.20 rad` of `rimYaw` (`facing < 0.10 rad`) across all `followThroughTimer > 0` frames even with lateral/away stick input held (on both misses -> `loose_rebound` for `ft > 0.25` and makes -> `resetting`).
- CPU lateral pull-up shooters immediately square to `rimYaw` (`< 0.10 rad`) on release via real AI path (`off[1]`) and remain squared during flight/follow-through with zero double-integration (`<= 0.25 ft/step`).
- Instant CPU dunks beyond `3.4 ft` downgrade to `layup` (`< 1.6 ft` ball-to-player release gap); close dunks (`<= 3.2 ft`) score cleanly with `hasHitRim === false`.
- All unit tests & all 9 QA scenarios pass `minPlayerDistanceFt >= 1.6` and `maxSingleFrameStepFt <= 1.0` locally (`qa.test.ts`).
- Cloud Build CI (`t-0204`) passes all 9 scenarios with zero console errors; `hoops_qa_critic` returns PASS.

## Verification (2026-12-28)
- **Local checks (`85cb4c1`, `repo_checks.txt` 43 lines):** `npm run typecheck` (exit 0), `npx vitest run` (**37/37 passed**, 5/5 files, incl. real-AI-path `off[1]` CPU pull-up, 6.7 ft layup downgrade, close dunk rim clearance, and all 9 QA scenarios passing `minPlayerDistanceFt >= 1.6` & `maxSingleFrameStepFt <= 1.0`), `npm run build` (exit 0, `1,079.87 kB`). `Math.random` hits: 1 (pre-existing `sfx3d.ts:292` noise buffer); 0 banned imports.
- **Cloud Build Run 1 (`658a3be8-cb64-4da9-87e7-770597ed7c53`, `6c9a1a2`, 5 scen):** `gatesOk=True`, `0` errors; `hoops_qa_critic` returned **FAIL** catching mobile HUD quirk badge clipping/name starvation, `shooterAtRelease` double-integration, 5.73 ft CPU dunk ball-teleport, and missing 4/9 scenarios + raw check log. All resolved in `85cb4c1`.
- **Cloud Build Run 2 (`33843e11-57ba-4bd8-9841-a57f1594d7c5`, `85cb4c1`, all 9 scen):** `gatesOk=True`, `0` errors, `minPlayerDistanceFt` `1.80–2.12 ft`, `drawCalls` 0.0% delta on all 4 overlapping scenarios (`1035–1084`). `hoops_qa_critic` returned **PASS**.
  - Gaze telemetry (`face` / `look` vs `rimYaw`): `0.00–0.01 rad` err on `cpu_possession`, `stepback_three`, `post_away_christian`, and `defense_slide`; `<= 0.10 rad` on `drive_right_layup`.
  - `cpu_possession`: Rock downgrades to `layup` at `6.75 ft` (`1.23 ft` gap, zero teleport), monotone decel (`<= 0.15 ft/f`); scores jumped `4/4/3/4/4/5 → 5/4/4/5/6/6`.
  - `post_away_christian`: `Expectation met: True` (`PARK 1 | OGS 0`).
  - `check_up_and_fouls`: `CHECK BALL!` clears immediately on pass-in; 2nd check-up toss + pass-in execute cleanly.
  - 4-scen overlapping avg vs `dev` (`3443e95b`): `posture 4.50→4.50 | loco 4.00→3.75 | ball_hand 4.00→4.00 | move_read 3.75→4.50 (+0.75) | contact 4.00→4.25 (+0.25) | camera 6.25→6.00`.
  - 9-scen Run 2 avg: `posture 4.0 | locomotion_feet 3.6 | ball_hand 4.1 | move_readability 3.4 | contact 3.6 | camera 5.9`.
- **Minor non-blocking nits noted:** `CHECK — PASS IN` badge slightly trims (`CHECK — PAS`) on portrait panel 6 (pre-existing `T-0203` string length — shorten to `PASS IN`); `maxSingleFrameStepFt` is asserted in `qa.test.ts` but not yet emitted in CI `summary.json`; `T-0103` still open (close dunks pre-decided make).

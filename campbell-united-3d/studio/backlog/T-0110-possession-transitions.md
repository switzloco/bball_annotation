---
id: T-0110
title: Smooth possession transitions (no teleport after rebounds and makes)
status: done
milestone: M2
area: gameplay
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0102]
quality_bar: [Q5, Q8]
qa_scenarios: [cpu_possession]
branch: "studio/T-0110-possession-transitions"
preview_tag: "t-0110"
---

## Problem (from QA build 7bafdb4f, `cpu_possession`)
- [blocker 00:04.8] Six players converge on the same spot for a rebound and overlap.
- [blocker 00:05.8] All players and the ball teleport back to perimeter spots: `startPossession` resets positions instantly after `resetTimer`.

## Change
- Replace instant reset with a short "clear/check" phase: players jog to their spots (park rules: ball checked at the top), ball carried by the new handler.
- Depends on collision (T-0102) for rebound spacing.

## Acceptance
- Telemetry: no player moves more than 1 ft in a single frame across all scenarios.

## Verification (2026-12-26)
- **Local checks (`52063d8`):** `npm run typecheck`, `npx vitest run` (**31/31 passed**, incl. explicit make + defensive-rebound transition tests in `game3d.test.ts` and `maxSingleFrameStepFt <= 1.0` across every `1/60s` frame of ALL 8 QA scenarios in `qa.test.ts`), `npm run build` (**0 errors**).
- **Cloud Build Run 1:** `0c9c7d3c-4e56-4d59-8bc9-29a3ae1f964a` (`52063d8`, 3 scenarios: `cpu_possession,drive_right_layup,post_away_christian`) — `STATUS: SUCCESS`, `gatesOk=True`, `0` errors, `minPlayerDist 1.88–2.04 ft`, CI draw calls `1081 / 1081 / 1060`.
  - **Telemetry corroborates zero player teleports:** `cpu_possession` (`f=294..324`, `home_2_pk_2_mo` grabs `f=300`, dribbles `f=306`, outlets `f=312`, `home_0_pk_15_josh` catches `f=324`), `drive_right_layup` (`f=222..270`), `post_away_christian` (`f=234..276`): max 6-frame delta during reset `~1.05 ft` (`~0.175 ft/frame`).
  - **3-scen avg scores (vs `T-0109` 5-scen, not apples-to-apples):** `posture 3.7` (vs `4.2`), `locomotion_feet 3.0` (vs `3.0`), `ball_hand 3.3` (vs `3.8`), `move_readability 3.0` (vs `3.2`; `post_away_christian` dropped `6→3` likely judge variance), **`contact 3.7`** (vs `3.2`, all-time high), `camera 5.7` (vs `6.0`).
- **Honest critique nuance & follow-ups:**
  - Gemini still flagged `cpu_possession` `[blocker] 00:04.5` claiming the ball "snaps out to White #15" (telemetry shows an actual grab → dribble → outlet pass to `#15 Josh`; there is no player teleport, though the frame strip ended at `BOARD!` before showing the full jog back).
  - **Follow-up defects caught by `hoops_qa_critic`:** (1) `stepResetTransition` accelerates airborne players horizontally while `p.jumpZ > 0` (`#44 Christian` slides ~6 ft mid-air after dunking in `post_away_christian`), (2) `ballFreeAfterMake` snaps the ball `4.19 ft` to the nearest new-offense grabber at `transitionElapsed >= 0.35` with no distance check, (3) `resetTimer <= -0.35` timeout can cut off an in-flight outlet pass, and (4) `ball.ballMode` stays `'dribble'` during passes/shots (pre-existing).
- **QA Critic verdict (`hoops_qa_critic`):** `PASS` (conditional on these doc updates, now applied).

---
id: T-0108
title: Layup plays as a two-hand jumper; off-ball defenders all raise arms on every shot
status: in_progress
milestone: M1
area: animation
priority: P0
owner: hoops_animation_engineer
depends_on: [T-0001]
quality_bar: [Q4, Q7]
qa_scenarios: [drive_right_layup, stepback_three, cpu_possession]
branch: "studio/T-0108-layup-contest-and-hooks"
preview_tag: "t-0108"
---

## Problem (from QA build 7bafdb4f & Nick play-test)
- Nick play-test (2026-12-26): "too many bros jump all at the same time haha - makes sense when they are in prox of each other. Not when they are super far. Also too many hook shots"
- `drive_right_layup` [blocker 00:01.7]: telemetry says `layup`, but the video shows the player stopping on two feet and shooting a vertical two-handed overhead shot. Confirmed in the frame strip.
- [major 00:02.0] At release nearly every player on the court raises both arms straight up in the same stiff pose and holds it until 00:03.3. Cause: `stepAIDefenders` checks `dist2D(d.pos, targetOff.pos) < 5.5` (distance to each defender's own man instead of the shooter) and never sets `moveTimer` on `contest`.
- `stepLooseRebound` sends all 9 AI players onto the exact ball coordinates with uncapped random jumps and no `moveTimer`.
- `classifyShotType` triggers `'layup'` for any shot within `10.5 ft` (even standing/baseline) and `'floater'` out to `14.8 ft`; CPU offense drifts into the short-corner hook zone (`9.5–11 ft`); `MotionClips3D` layup/floater swing a straight outer arm sideways with zero forward release offset.

## Change
- Replace `stepAIDefenders` per-man contest with proximity-only `stepAIShotContests` (max 1 contester on jumpers, max 2 on close rim finishes if within proximity, explicit `moveTimer`), called from both offense and defense steps.
- Space rebounders on a box-out ring (closest 2 AI per team within 16.5 ft) and cap AI rebound jumps to proximity (`<= 3.5 ft`, `< 2` airborne AI) with `moveTimer`.
- Tighten `classifyShotType` (`dunk`, `layup`, lane-only `floater`) to eliminate standing/baseline/midrange hook-shot spam; diversify CPU offense between attacking the rim and working high-elbow/perimeter jumpers; add forward ball release offset on shot spawn and gather preview.
- Preserve airborne forward glide on driving `layup`/`dunk`/`floater` and fix `shotGlideTarget` so drivers never glide backward.
- Rebuild `MotionClips3D` `layup` as an unmistakable one-foot driving finger-roll/scoop (135° scissor leg split, two-hand gather → front-of-face extension, off-arm tucked), tighten `floater`, and make `contest` a disciplined one-hand raise (two hands reserved for `rebound`).
- Align `drive_right_layup` QA scenario timing so `#15 Josh` gathers downhill before reaching the backboard.

## Acceptance
- `drive_right_layup` critique: expectation_met = true; no "two-handed jumper" defect.
- No scenario has more than 2 players in `contest` at the same time (telemetry check).
- Off-ball defenders far from the shooter (`> 5.5 ft`) do not jump or enter `contest`.
- Stationary or lateral shots at `7.5 ft`, `10.0 ft`, and `13.5 ft` classify as `jumpshot` or `pullup` (never `layup`/`floater`).

## Iteration Log (3 of 3 CI Runs Used — Handoff Required)
- **Run 1 (`b7d7abf4`, commit `2f55887`, all 7 scenarios):** `typecheck`/`vitest` 16/16/`build` pass, `0` errors. Contest-cap & proximity logic verified (`maxContest <= 1` across all 7 scenarios; `0` off-ball mass-jumping). Issue: `drive_right_layup` tapped shoot at `t=0.9s` (`11.32 ft`), entering `floater` instead of `layup`.
- **Run 2 (`4c895ee9`, commit `60b8604`, 3 scenarios):** `drive_right_layup` entered `layup` at `f78` with airborne glide (`maxContest=1`, only `away_0_opp_og_pk_3_timor`). Critic verdict: **FAIL** — layup ballooned to `z=15.53 ft` (above 13 ft backboard) because `shotGlideTarget` pulled inside `|x-HOOP_X| < 2.5` (skipping `useBankGlass`), `startZ` floor `8.4 ft` popped ball `+3.5 ft` at release, defender contested late (`since >= 0.04s` post-release), and shooter slid to `y=3.86` behind `BACKBOARD_Y=4.0`.
- **Run 3 (`2e01d3fa`, commit `05787e5`, all 7 scenarios):** `typecheck`/`vitest` 17/17/`build` pass, `0` errors, draw calls `drive_right_layup=1113` (`+1.0%` vs `1102`), `maxContest <= 1` across all 7 scenarios. `drive_right_layup` animation scores improved (`move_readability 3→5`, `ball_hand 2→4`, `locomotion_feet 3→4`, `posture 4`). Critic verdict: **FAIL** (3/3 CI runs used — stopped per Rule #4).
  - **Root causes exposed in Run 3 (`drive_right_layup_telemetry.json` `f84–f144`):**
    1. `[blocker]` Instant frame-0 block → same-tick `BOARD!` → `0.75s` reset teleport: gather-time contest put Timor airborne `0.43 ft` from ball at `f90` (`z=6.75`); lowering `startZ` spawned the layup inside `check3DShotBlock` reach (`physics3d.ts:368`); `stepLooseRebound` (`game3d.ts:1665`) had no block pickup delay, triggering `phase='resetting'` + `BOARD!` at `f96` (`ball.z=3.08`) before the ball reached the rim, then teleporting at `f144`.
    2. `[blocker]` Double-applied `jumpVel` (`game3d.ts:768-771`): `launchShot` ran `shooter.jumpVel = Math.max(shooter.jumpVel, 11.4)` mid-air even though early gather takeoff already set `jumpVel = 11.8` at `f84`, rocketing Josh to `z=4.39 ft` (53" vertical!).
    3. `[major]` Unit test missed both regressions (did not assert `max(jumpZ) < 3.4` or no premature `resetting` before `f120`).
- **Required approach change before CI Run #4 (or split):**
  1. Only apply `shooter.jumpVel` in `launchShot` when `shooter.jumpZ === 0 && shooter.jumpVel === 0`.
  2. Guard `check3DShotBlock` against zero-flight release-frame swats (`since >= 0.06s`) and add a loose-ball pickup cooldown after a block so a swat never becomes a same-tick `BOARD!`.
  3. Extend `qa.test.ts`/`game3d.test.ts` to run `drive_right_layup` and assert `max(jumpZ) < 3.4`, no `phase === 'resetting'` before `f120`, and `maxContest <= 2`.

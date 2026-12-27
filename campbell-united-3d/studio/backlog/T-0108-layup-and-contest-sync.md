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

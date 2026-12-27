---
id: T-0202
title: Live off-ball motion offense, Post Away Screen for #44 Christian & vertical catch-and-boom dunk
status: in_progress
milestone: M2
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0108]
quality_bar: [Q4, Q7]
qa_scenarios: [post_away_christian, cpu_possession, drive_right_layup]
branch: "studio/T-0202-post-away-and-offball-ai"
preview_tag: "t-0202"
---

## Problem
- Nick play-test (2026-12-26): "The offball AIs are VERY stagnant... is that by design? One play we love is the basic away screen in the post to get Christian the ball downlow (despite his lack of size, he can explode to the rim vertically)...he just needs alittle space."
- `stepUserOffense` parked off-ball teammates on fixed `OFFENSE_SPOTS` coordinates and stopped them dead once within `1.2 ft`.
- `stepUserDefense` only applied `±2.5 ft` stationary sin/cos wobbles on CPU off-ball players.
- `callScreenPressed` teleported `off[4]` onto the handler in 1 frame with zero physical defender impedance.
- `classifyShotType` required a `> 6–7 ft/s` sprint runway to dunk, preventing undersized elite vertical finishers like `#44 Christian` (`6'2"`, `driveFinish = 90`) from catching with space in the low post and exploding straight up to dunk.

## Change
- Add shared `stepOffBallOffense` used on both user and CPU offense: continuous perimeter reaction drift + automatic cycle of coordinated off-ball actions (`post_away`, `backdoor_45`, `pindown_flare`), pausing new lane cuts while the ball-handler drives downhill into the paint.
- Signature **`post_away`** play: frontcourt screener sprints across the paint (no teleport) to set a physical low-post cross-screen on `#44 Christian`'s defender (or the top off-ball slasher), pinning the defender while Christian flashes across to the ball-side block (`~4.6 ft` from hoop) wide open with an emerald target ring (`#34d399`), `#44 POST OPEN!` callout, and smart-pass priority.
- Add `applyScreenImpedance` on AI defenders (physical pick push + `0.18x` speed slow + `1.35s` post-seal recovery grace after entry pass).
- Replace 1-frame `callScreenPressed` teleport with a real sprinting `ball_screen` + roll action.
- Add `PLAY` button in `MobileTouchControls3D.tsx` (`KeyP` on desktop) and `activePlayLabel`/`playTargetId` telemetry.
- Allow undersized elite vertical finishers (`driveFinish >= 88`) who catch/gather inside `7.8 ft` with `>= 3.3 ft` defender space to explode off two feet (`jumpVel = 15.2`) into a dunk.
- Add `post_away_christian` Cloud QA scenario (`broadcast_3d` camera) and unit tests.

## Acceptance
- On both user and CPU offense with no input (`3.5s`), at least 2 off-ball players move `>= 5.5 ft` from their starting spots (zero 1-frame teleports on `PLAY`/`SCREEN`).
- `post_away_christian` shows `#16 Chris` setting a screen, `#44 Christian` cutting across the paint (`x < 20` → `x > 27`, `y < 10`) with space, catching the entry pass, exploding vertically (`jumpZ >= 2.7 ft`) into a `dunk`, and scoring.
- Existing QA scenarios (`drive_right_layup`, `hesi_blowby`, `stepback_three`, etc.) still pass all assertions.

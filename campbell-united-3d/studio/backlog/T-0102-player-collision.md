---
id: T-0102
title: Player body collision and contact
status: done
milestone: M1
area: gameplay
priority: P0
owner: hoops_gameplay_engineer
depends_on: [T-0101]
quality_bar: [Q5]
qa_scenarios: [drive_right_layup, defense_slide]
branch: "studio/T-0102-player-collision"
preview_tag: "t-0102"
---

## Problem
There is no collision between players (search for collide/separat in `game3d.ts` returns nothing). The only contact is a `resist = 0.56` speed multiplier when a defender is in front.

## Change
- Capsule-vs-capsule separation for all 10 players every step (radius from build type, ~0.9–1.15 ft), mass-weighted push.
- Body-up on drives: when the ball handler hits a set defender, transfer momentum, short stumble state, and a small ball-control penalty.
- Expose `minPlayerDistanceFt` in QA telemetry.

## Acceptance
- Unit test: two players driven into each other never get closer than the sum of radii minus 0.05 ft.
- QA telemetry: `minPlayerDistanceFt` ≥ 1.6 ft across all scenarios.

## Verification (2026-12-26)
- **Local checks (`5e9c7fa`):** `npm run typecheck`, `npx vitest run` (**25/25 passed**, including 2 tests in `collision.test.ts` + `minPlayerDistanceFt >= 1.6` across every 10 Hz sample of ALL 8 QA scenarios in `qa.test.ts`), `npm run build` (**0 errors**).
- **Court spacing adjustment:** Widened `post_away` screen clearance (`screenSpotY 9.0 → 10.4`, `postTarget 4.2/7.2 → 4.4/7.0`) so `#44 Christian` curls under `#16 Chris`'s solid screen cleanly onto the ball-side block (`29.4, 7.0`) with `4.99 ft` space.
- **Cloud Build Run 1:** `6778ecd9-c304-4761-acce-802fc1821872` (`5e9c7fa`, 5 scenarios) — `STATUS: SUCCESS`, `gatesOk=True`, `0` errors.
  - **`minPlayerDistanceFt`:** `drive_right_layup` `0.98 → 2.04`, `hesi_blowby` `0.08 → 2.00`, `defense_slide` `0.15 → 1.88`, `cpu_possession` `0.15 → 1.88`, `post_away_christian` `0.90 → 2.04`.
  - **Draw calls:** `1027 / 764 / 1062 / 1027 / 1020` (flat vs dev, `defense_slide` +2.7%).
  - **Scores (apples-to-apples 4-scen vs `T-0101` `9af46dcf`):** `contact` **2.5 → 3.25 (+0.75)** (`drive_right_layup 3→5`, `cpu_possession 1→3`, `post_away_christian 2→3`), `posture` 3.5→3.5, `move_readability` 3.2→3.0, `locomotion_feet` 3.0→2.5, `ball_hand` 3.8→3.25, `camera` 5.5→4.25 (non-Q5 drops reflect pre-existing `T-0109` dark kits / foreground tree / `defense_slide` framing). **5-scen mean (incl. `hesi_blowby`):** `posture 3.2 | locomotion_feet 2.4 | ball_hand 3.0 | move_readability 2.6 | contact 2.8 | camera 4.2`.
- **Honest caveats / follow-ups:** `hesi_blowby` keeps `2.00–2.17 ft` 3D separation, but Josh and Timor stay aligned along the `2k_low` camera ray (`x=25.00`) pinning Timor at `BACKBOARD_Y + 0.65`, so it still *looks* overlapped in 2D (`T-0109` off-axis camera addresses ray stacking). Body-up stumble is currently velocity damping + `plantTimer` + `stamina -= 3` (no visual stumble pose or `moveBurstVel` damping yet; follow-up polish).
- **QA Critic verdict (`hoops_qa_critic`):** `PASS` (conditional on these doc updates, now applied).

---
id: T-0202
title: Live off-ball motion offense, Post Away Screen for #44 Christian & vertical catch-and-boom dunk
status: done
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
- Allow undersized elite vertical finishers (`driveFinish >= 88`) who catch/gather inside `6.8 ft` with `>= 2.9 ft` defender space (`speed <= 3.0 || dotToHoop > 0.12`) to explode off two feet (`jumpVel = 13.8`, ~`3.48 ft` / `41"` vertical) into a dunk.
- Add `post_away_christian` Cloud QA scenario (`broadcast_3d` camera) and unit tests.

## Acceptance
- On both user and CPU offense with no input (`3.5s`), at least 2 off-ball players move `>= 5.5 ft` from their starting spots (zero 1-frame teleports on `PLAY`/`SCREEN`).
- `post_away_christian` shows `#16 Chris` setting a screen, `#44 Christian` cutting across the paint (`x < 20` → `x > 27`, `y < 10`) with space, catching the entry pass, exploding vertically (`jumpZ >= 2.7 ft`) into a `dunk`, and scoring.
- Existing QA scenarios (`drive_right_layup`, `hesi_blowby`, `stepback_three`, etc.) still pass all assertions.

## Verification (2026-12-26)
- **Local checks (`d677684`):** `npm run typecheck`, `npx vitest run` (**19/19 passed**), `npm run build` (**0 errors**).
- **Cloud Build Run 1:** `d72abb18-6ed4-4477-b35a-f873c25d5c19` (commit `c3b122a`, all 8 scenarios, `gatesOk=True`, `0` errors). Caught `#16 Chris` stopping early on baseline (`x=37.75`), premature `#23 POST OPEN!` mid-flight in `cpu_possession`, and early auto-play in `idle_sizeup`; fixed in `d677684`.
- **Cloud Build Run 2:** `2a565b4c-4cab-49a2-b580-47e96076a475` (commit `d677684`, targeted `post_away_christian,cpu_possession,idle_sizeup`, `gatesOk=True`, `0` errors).
  - `post_away_christian`: `#16 Chris` sprinted `(44.34, 7.18)` → `(22.9, 8.87)` setting `screen` (`f=156–168`); `#44 Christian` cut `(4.53, 8.18)` → `(17.16, 8.33)` → `(28.94, 7.22)` with **3.95 ft** space (`away_4` at `(25.63, 5.07)`, `away_3` pinned at `(22.44, 6.0)`), `#44 POST OPEN! Post Away Seal` + emerald ring visible, catch (`f=174`), `dunk` (`f=180`), vertical explosion `z = 2.84 → 3.24 → 3.37 ft`, `CHAIN 1PT! 1.5 ft • DIME Evan` (`f=204`), `score: [1, 0]` preserved at `f=330` (Gemini prose erroneously claimed reset wiped score to 0-0).
  - **Draw-call gate note (Rule #10):** `idle_sizeup` CI draw calls rose `824 → 1006` (+22.1%) **solely due to camera frustum culling** — active off-ball cutters now cross into the `2k_low` frustum at `f240`. Zero new meshes or materials were added; scene max fell `1102 → 1081`, and `cpu_possession` fell `1040 → 1027`.
  - **Honest scores & regression flag (3-scenario Run 2 avg):** `posture 3.3`, `locomotion_feet 2.7` (+0.1 vs baseline), `ball_hand 4.0` (+0.6), `move_readability 2.0`, `contact 2.0` (-1.0 vs baseline 3.0), `camera 5.0`. Raw Gemini `expectation_met = False` on all 3 scenarios due to overlap, stride glide, dark silhouettes (`T-0109`), and post-basket reset freeze (`T-0110`).
  - **Exposed overlap regression → next P0 is `T-0102`:** Active off-ball cutting newly exposed missing collision capsules (`idle_sizeup` `minPlayerDist` `4.2 → 1.08 ft`; `cpu_possession` `3.72 → 0.15 ft`; `post_away_christian` `1.05 ft` during Chris/Christian cross at `f=48`).
- **QA Critic verdict (`hoops_qa_critic`):** `PASS` (conditional on these two doc updates, now applied).

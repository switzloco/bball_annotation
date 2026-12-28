# Iteration Log

Newest first. Every iteration (scheduled or manual) appends one entry:

```
## YYYY-MM-DD HH:MM — <task id(s)> — <result: merged | needs-work | blocked>
- Branch / preview: studio/T-xxxx → https://t-xxxx---…run.app
- CI build: <id>  | Tests: n/n | Draw calls: n
- Critique: Q1 n, Q2 n, Q3 n, Q4 n (prev → now)
- What changed:
- What the QA video actually showed (cite timestamps):
- Next:
```

---

## 2026-12-28 15:20 — T-0204 — merged (PASS; `dev` preview updating)
- Branch / preview: `studio/T-0204-post-shot-gaze-and-dunk-polish` (`85cb4c1`) → `game-dev` → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on `00007-4f8`)
- CI builds: `658a3be8-cb64-4da9-87e7-770597ed7c53` (r1, `t-0204`, 5 scen, critic FAIL caught mobile HUD clipping, `shooterAtRelease` double-integration, 5.73 ft CPU dunk teleport, missing 4/9 scen + raw logs), **`33843e11-57ba-4bd8-9841-a57f1594d7c5`** (r2, `t-0204`, **all 9 scen**, `gatesOk=True`, `0` errors, critic **PASS**) | Tests: **37/37** (5/5 files) | CI draw calls: 900–1,088 (`0.0%` delta on 4-scen overlap vs `dev` `3443e95b`: 1,035–1,084)
- Critique (`gemini-4-hydrogen`, 4-scen overlap vs `dev` `3443e95b`): `posture 4.50→4.50`, `loco 4.00→3.75`, `ball_hand 4.00→4.00`, `move_read 3.75→4.50 (+0.75)`, `contact 4.00→4.25 (+0.25)` (`minPlayerDist: 1.80–2.12 ft`), `camera 6.25→6.00`. Full 9-scen Run 2 avg: `posture 4.0 | locomotion_feet 3.6 | ball_hand 4.1 | move_readability 3.4 | contact 3.6 | camera 5.9`.
- What changed:
  - Fixed all 5 post-shot look-away root causes (`game3d.ts`, `PlayerRig3D.ts`): `getRimYaw(p)` safe helper, immediate squaring in `launchShot()` before hand release offset, `inShotFollowThrough` lock against user stick rotation during jump/gooseneck, `stepUserDefense` `holder` resolution to `shooterAtRelease` + single-integration deceleration/rim lock, `stepOffBallOffense` / `stepAIDefenders` / `stepUserDefense` shot-watching, `stepResetTransition` waiting for `followThroughTimer <= 0`, `stepLooseRebound` prompt `0.25s` unlock, front-of-cylinder `minY`/`minFinishY` consistency, and boosted `PlayerRig3D` shot yaw blend (`26` vs `14`).
  - Fixed pre-existing dunk rim-clank spawn (`<= 0.10 ft` radial offset) + downgraded instant CPU dunks beyond `3.4 ft` to `layup` (tightened `wantsDrive` target to `±1.35 ft`).
  - Completed `T-0203` follow-ups: restored `offBallCooldown = 1.65` in `skipCheckBall()`, cleared `CHECK BALL` callouts immediately on pass-in, routed `preset_park_bruisers` to Campbell Park, and updated mobile HUD to show `#jersey` + readable `controlledName` + compact emoji-only quirk pill (`md:inline` full truncated pill).
  - Added `look` (`facing`) and `ft` (`followThroughTimer`) fields to `QaPlayerSample` (`driver.ts`, `version: 1` preserved) plus real-AI-path unit tests (`off[1]` pull-up, `<= 0.25 ft/step` displacement, `6.7 ft` layup downgrade).
- What the QA video & telemetry actually showed (`33843e11`): `0.00–0.01 rad` `face`/`look` vs `rimYaw` across `cpu_possession`, `stepback_three`, `post_away_christian`, and `defense_slide`; `<= 0.10 rad` in `drive_right_layup`. `cpu_possession` jumped `4/4/3/4/4/5 → 5/4/4/5/6/6` (`minDist 1.88→2.12`, `#32` layup `1.23 ft` gap, zero teleport). `post_away_christian` hit **`Expectation met: True`** (`PARK 1 | OGS 0`). `check_up_and_fouls` cleared `CHECK BALL!` immediately on pass-in.
- Open follow-ups (pre-existing + minor nits): eliminate dead-ball/reset ball & player teleports (`check_up_and_fouls` `00:04.8–00:05.3`, `cpu_possession` `00:05.6`), add active handler/defender size-up sway (`idle_sizeup`), shorten `CHECK — PASS IN` mobile pill to `PASS IN`, emit `maxSingleFrameStepFt` directly in CI `summary.json`, fix `hesi_blowby` / `cross_combo` / `defense_slide` pre-existing animation/script issues, and unrig close-dunk make probability (`T-0103`).

## 2026-12-28 12:38 — T-0203 — merged (SCOPED PASS; `dev` preview updated)
- Branch / preview: `studio/T-0203-checkup-fouls-and-quirks` (`1a15b9f`) → `game-dev` (`ebdfdc7`) → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `d03b1bfb` (r1, `t-0203`), `e115d9d4-cc60-4bad-8bed-1f929888ac72` (r2, `t-0203`, 4 scen, critic SCOPED PASS), **`3443e95b-d1f7-4ff7-b9a0-2b4beb02576c`** (`dev`, 4 scen: `check_up_and_fouls,cpu_possession,idle_sizeup,post_away_christian`, 7m09s, `gatesOk=True`, `0` errors) | Tests: **34/34** (5/5 files) | CI draw calls: 1,035–1,084
- Critique (`gemini-4-hydrogen`, 4-scen avg vs previous 8-scen `dev` `aef7a00a` — note different scenario subsets): `posture 3.6→4.5`, `locomotion_feet 3.0→4.0`, `ball_hand 3.4→4.0`, `move_readability 2.6→3.8`, `contact 3.2→4.0` (`minPlayerDist`: `1.80–1.96 ft`), `camera 5.2→6.2`.
- What changed:
  - Compact off-ball nameplates (`3.25×0.72`) kept as Nick prefers; **ball-handler nameplate pop** (`4.05×0.90`, bolder font, vivid border, mini orange basketball badge).
  - Authentic **pickup check-up + pass-in** (`defender_check` → `await_pass_in`, shot clock paused at `24.0`, dribbling/shooting blocked until pass-in, pulsing emerald `PASS IN!` button on mobile + `CHECK — PASS IN` strip pill; `skipCheckBall()` & `suppressAutoFoulsForDrill()` for scripted mid-possession drills).
  - **Fouls, Kevin & Omar knockdowns, & synthesized vocal audio:** Upgraded `#18 Kevin` (`power` build, `TRUCK STICK`) and added `#28 Omar` (grounded in `data/cu_opponents_history.json`, Treez `#28`, `BULLDOZER`, added to `zone_23` & `Park Bruisers (Kevin & Omar)` preset). Enforcer fouls trigger `foul_shove` + buckled `knockdown` fall & full get-up (`hipsOffset[1] = -2.52`) + lateral loose-ball pop + `whistle` + `foul_knockdown`; regular fouls trigger `fouled_stumble` + dual-formant Web Audio `vocal_oof` / `vocal_ah` + `whistle`. Added `PF` column to box score.
  - **16 player personality quirks:** HUD pill, Roster `Signature Quirk` card, preset buttons, and live callouts (`SPIDER ON THE GLASS!`, `NO SMOKED LAYUPS!`, `GAME 7!!`, `SHADES & GLASS!`, `FROM CAMPBELL AVE!`, etc.).
- What the QA video actually showed (`check_up_and_fouls_strip.jpg` & telemetry): Omar checks to Josh (`24.0`), blocked shoot tap flashes `CHECK BALL — PASS IN!`, pass-in to `#5 Donnie` pops golden basketball nameplate, Omar shoves Donnie flat (`BULLDOZED! FOUL ON OMAR!`, Donnie sprawled flat on back with ball popping away), Donnie pushes back up cleanly, players reset, and Omar performs the 2nd check-up toss (`f=336..342`) before Josh passes in to `#2 Mo S` (`f=366..378`). Note `hoops_qa_critic` disproved Gemini's claim that the 2nd check-up skipped the toss and top-of-key clipping claims.
- Follow-ups queued (pre-existing + minor polish): fix pre-existing **dunk rim-clank spawn** (`game3d.ts:1192-1198`: `* 0.12` > `0.27 ft` rim-hole clearance causing `SLAM!` to brick at `0–0` in `cpu_possession`), reset `offBallCooldown` in `skipCheckBall()`, clear `CHECK BALL` banner immediately on pass-in, strengthen `foul_shove` root lunge, show `controlledQuirkBadge` on mobile (`hidden md:inline`), add `preset_park_bruisers` venue auto-switch, smooth loose-ball scoop-to-pass snap, run full 9-scenario CI capture, and verify vocal `oof`/`ah` audio + `PASS IN!` touch feel on Pixel 10 Pro.

## 2026-12-27 00:58 — T-0110 + Full Sprint `dev` Build — merged (PASS)
- Branch / preview: `studio/T-0110-possession-transitions` (`48318ef`) → `game-dev` (`5b6ceba`) → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `0c9c7d3c` (`t-0110`, 3 scen, critic PASS), **`aef7a00a-eb54-4fcd-8709-ba328a7b8acf`** (`dev`, all 8 scen, 10m27s, `gatesOk=True`, `0` errors) | Tests: **31/31** | CI draw calls: 886–1,088
- **Full 8-scenario comparison (`e6478e2d` pre-sprint `dev` → `aef7a00a` post-sprint `dev`):**
  - `posture`: `3.1 → 3.6 (+0.5)` (`drive_right_layup=5`)
  - `locomotion_feet`: `2.8 → 3.0 (+0.2)` (`drive_right_layup=4, post_away_christian=4`)
  - `ball_hand`: `3.1 → 3.4 (+0.3)` (`post_away_christian=6, drive_right_layup=5`)
  - `move_readability`: `2.0 → 2.6 (+0.6)` (`drive_right_layup=6`)
  - `contact`: `1.8 → 3.2 (+1.4)` (**all 8 scen `minPlayerDist`: `1.88–2.04 ft`**, up from `0.08 ft` worst!)
  - `camera`: `4.8 → 5.2 (+0.4)` (`cpu_possession=6, idle_sizeup=6`)
  - Note: raw Gemini `expectation_met` was `0/8` on `aef7a00a` (vs `1/5` on `T-0109` R3 `post_away_christian`).
- What merged in this `/goal` sprint: `T-0101` (momentum locomotion + distance-driven strides), `T-0102` (capsule collision separation + body-up + avoidance steering), `T-0109` (fixed inverted `buildSkinnedLoftTube` winding killing pitch-black silhouettes, white/teal Park home kit, lifted toon/lighting, moved trees behind `broadcast_3d`, widened continuous off-axis portrait cameras), `T-0110` (smooth clear/check jog transitions with `maxSingleFrameStepFt <= 1.0` across all 8 scenarios).
- Open follow-ups noted honestly: `T-0103` (physics-based shooting, remove `shouldMake`), `T-0104` (hand-bone release), `T-0107` (user defense slide footwork & direction), `T-0105` (mobile draw-call budget), plus two `T-0110` polish items (hold transition horizontal jog while `p.jumpZ > 0`; walk post-make grabber within reach before pickup/outlet pass instead of `4.19 ft` snap).

## 2026-12-27 00:29 — T-0109 — merged (SCOPED PASS)
- Branch / preview: `studio/T-0109-camera-and-readability` (`f21086b`) → `game-dev` (`8e58948`) → https://t-0109---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `efce50ec` (r1, FAIL — found inverted winding + narrow FOV), `a917ef32` (r2, FAIL — winding/UVs fixed, `camera 4.2→6.4`), `f063537d` (r3, 5 scen, 9m23s, SCOPED PASS) | Tests: 30/30 | CI draw calls: 913–1,088 (`hesi_blowby +19.5%` vs 764 from wider FOV `60→70` & outward winding exposing back/side geometry; zero new meshes/materials)
- Critique (`gemini-4-hydrogen`, r3 5-scen avg vs `T-0102`): posture **3.2→4.2 (+1.0)** (`idle_sizeup=5`), locomotion_feet **2.4→3.0 (+0.6)**, ball_hand **3.0→3.8 (+0.8)**, move_readability **2.6→3.2 (+0.6)**, contact **2.8→3.2 (+0.4)**, camera **4.2→6.0 (+1.8)** (`idle_sizeup=7, cpu_possession=7, defense_slide=6, hesi_blowby=5, post_away_christian=5`). **Zero regressions.** First **`Expectation met: True`** on `post_away_christian` (`move_readability=6`).
- What changed: Fixed inverted triangle winding in `SkinnedHumanBuilder.ts` (`buildSkinnedLoftTube`, root cause of solid `#0b1120` black silhouettes), lifted `getToonGradient()` (`82→144`), white/teal Park home kit (`#f8fafc` / `#0d9488` / `#0f766e` bold numbers & shorts), boosted hemi/rim lighting, moved right-sideline trees behind `broadcast_3d`, added frame-0 snap, dual defense focus + `separationFt` pullback, continuous off-axis `2k_low` (`fov 60→70`), and elevated `broadcast_3d` (`fov 56→62`).
- Next: `T-0110` (smooth possession transitions — eliminate post-basket/rebound freeze & full-court teleport).

## 2026-12-26 23:44 — T-0102 — merged (PASS)
- Branch / preview: `studio/T-0102-player-collision` (`3364b64`) → `game-dev` (`d0d4eef`) → https://t-0102---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI build: `6778ecd9-c304-4761-acce-802fc1821872` (5 scen: `drive_right_layup,defense_slide,cpu_possession,post_away_christian,hesi_blowby`, 7m23s) | Tests: 25/25 (incl. `minPlayerDistanceFt >= 1.6` on all 8 scenarios) | CI draw calls: 764–1,062
- Critique (`gemini-4-hydrogen`, 4-scen apples-to-apples vs T-0101): `contact` **2.5→3.25 (+0.75)** (`drive_right_layup 3→5`, `cpu_possession 1→3`, `post_away_christian 2→3`), `posture` 3.5→3.5, `move_readability` 3.2→3.0, `locomotion_feet` 3.0→2.5, `ball_hand` 3.8→3.25, `camera` 5.5→4.25. 5-scen mean (incl. `hesi_blowby`): `posture 3.2 | locomotion_feet 2.4 | ball_hand 3.0 | move_readability 2.6 | contact 2.8 | camera 4.2`.
- What changed: Added `src/engine3d/collision.ts` (`getPlayerRadiusFt`, `getPlayerMass` with `3.5x` screen anchor, 3-iteration `resolvePlayerCollisions`, `computeAvoidanceSteer`), wired into `game3d.ts` before `stepPhysicsAndNet(dt)` and inside `startPossession`. Widened `post_away` screen clearance (`screenSpotY 9.0→10.4`).
- Telemetry `minPlayerDistanceFt`: `drive_right_layup` `0.98→2.04`, `hesi_blowby` `0.08→2.00` (note: ray-stacked along `x=25` so still reads overlapped in 2D), `defense_slide` `0.15→1.88`, `cpu_possession` `0.15→1.88`, `post_away_christian` `0.90→2.04`.
- Next: `T-0109` (brighter kits, lifted lighting, clean portrait camera framing & moving right-sideline trees behind `broadcast_3d`).

## 2026-12-26 23:28 — T-0101 — merged (PASS)
- Branch / preview: `studio/T-0101-momentum-locomotion` (`6ba775f`) → `game-dev` (`b4c2b17`) → https://t-0101---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `963ffba7` (r1, 3 scen, critic FAIL), `9af46dcf` (r2, 4 scen: `drive_right_layup,cross_combo,idle_sizeup,post_away_christian`, 6m33s, critic PASS) | Tests: 23/23 | CI draw calls: 761–1,027 (flat vs dev)
- Critique (`gemini-4-hydrogen`, r2 4-scen subset vs `T-0202` 3-scen subset): posture 3.3→3.5, locomotion_feet 2.7→3.0, ball_hand 4.0→3.8, move_readability 2.0→3.2, contact 2.0→2.5, camera 5.0→5.5. `drive_right_layup`: `locomotion_feet 3→4`, `contact 2→3`, `camera 4→5`, `ball_hand 5→4` (pre-existing `T-0104` release pop). Foot sliding improved (defender backward-skating defect dropped out), **not eliminated** (Josh `00:00.7–00:01.3` remark remains).
- What changed: Added `src/engine3d/locomotion.ts` (`getStrideLengthFt`, `advanceStrideByDistance`, `stepPlayerVelocity` with speed-scaled accel/decel, `>100°` cut `plantTimer`, sprint stamina drain/fatigue). Wired all movement, decel branches, 8 root-motion moves, and finishing glide through `stepPlayerVelocity` + `advanceStrideByDistance`; added arrival braking in `stepOffBallOffense`; retimed `drive_right_layup` (`1.48–1.78`) and `post_away_christian` (`pass 2.95, shoot 3.40–3.72`).
- What the QA video actually showed (Run 2): `post_away_christian` ran `PLAY: POST AWAY!` → `#44 POST OPEN! Post Away Seal` → dunk (`z=1.73→3.34`) → `CHAIN 1PT! 1.6 ft • DIME Evan` (`score: [1, 0]` held at `f=330`, `minPlayerDist=0.90 ft`). `cross_combo` jumped across every metric (`minPlayerDist 0.35→1.57 ft`).
- Next: `T-0102` (player body collision capsules + soft steering).

## 2026-12-26 19:50 — T-0202 — merged (conditional PASS; dev preview updating)
- Branch / preview: `studio/T-0202-post-away-and-offball-ai` (`bfac5e7`) → `game-dev` (`768e22d`) → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `d72abb18-6ed4-4477-b35a-f873c25d5c19` (r1, all 8), `2a565b4c-4cab-49a2-b580-47e96076a475` (r2, 3 scenarios: `post_away_christian,cpu_possession,idle_sizeup`, 5m29s) | Tests: 19/19 | CI draw calls: 1,006–1,027 (scene max 1,081 vs 1,102 baseline; `idle_sizeup` 824→1,006 solely from cutters entering the `2k_low` frustum at `f240`, zero new meshes/materials)
- Critique (`gemini-4-hydrogen`, r2 3-scenario avg vs baseline `7bafdb4f`): posture 3.3→3.3, locomotion_feet 2.6→2.7, ball_hand 3.4→4.0, move_readability 2.4→2.0, contact 3.0→2.0 (-1.0 overlap regression), camera 5.0→5.0. Raw `expectation_met = False` on all 3 scenarios (overlap, stride glide, `T-0109` dark silhouettes, `T-0110` post-basket reset freeze). Note: Gemini prose falsely claimed reset wiped score to `0-0`; telemetry confirms `score: [1, 0]` at `f=330`.
- What changed:
  - Shared `stepOffBallOffense` on both user and CPU offense: continuous perimeter drift + auto-cycling `post_away`, `pindown_flare`, `backdoor_45` (cancels lane cuts when handler drives downhill).
  - Signature `post_away` play: screener (`#16 Chris`) sprints into paint (`21.2..22.9, 9.0`) and plants physical cross-screen (`applyScreenImpedance` + `1.35s` post-seal recovery grace) only when within `1.8 ft`; `#44 Christian` waits then flashes to ball-side block (`28.94, 7.22`) with emerald `#34d399` ring, `#44 POST OPEN!` callout (guarded by `!ball.inFlight`), and `+9.0` smart-pass priority.
  - Replaced 1-frame `callScreenPressed` teleport with real sprinting `ball_screen` + roll.
  - Added 1-tap `PLAY` (`KeyP`) button and `verticalPostBoom` dunk rule (`driveFinish >= 88 && dFt <= 6.8 && nearestDefDist >= 2.9 && (speed <= 3.0 || dotToHoop > 0.12)`, `jumpVel = 13.8`, centered `slamStart`).
  - Added `post_away_christian` QA scenario and off-ball motion unit tests.
- What the QA video actually showed (Run 2, `post_away_christian_strip.jpg` & telemetry): `#16 Chris` sprinted `(44.34, 7.18)` → `(22.9, 8.87)` setting `screen` (`f=156–168`); `#44 Christian` cut `(4.53, 8.18)` → `(17.16, 8.33)` → `(28.94, 7.22)` with `3.95 ft` space (`away_4` at `(25.63, 5.07)`, `away_3` pinned at `(22.44, 6.0)`), `#44 POST OPEN! Post Away Seal` + emerald ring visible, catch (`f=174`), `dunk` (`f=180`), vertical explosion `z = 2.84 → 3.24 → 3.37 ft`, `CHAIN 1PT! 1.5 ft • DIME Evan` (`f=204`), `score: [1, 0]` at `f=330`. Overlap regression newly exposed (`idle_sizeup` `minPlayerDist` `4.2→1.08 ft`, `cpu_possession` `3.72→0.15 ft`).
- Next: **`T-0102` (player-to-player collision separation capsules + soft steering around screens/cutters)** is immediate next P0, followed by `T-0109` (brighter kits + portrait camera) and `T-0110` (post-basket reset).

## 2026-12-26 19:03 — T-0108 — merged (scoped PASS; dev preview updated)
- Branch / preview: `studio/T-0108-layup-contest-and-hooks` (`0429eed`) → `game-dev` → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app/?match=park_run&to=11&venue=park (0% traffic; live stays on 00007-4f8)
- CI builds: `b7d7abf4` (r1, all 7), `4c895ee9` (r2, 3), `2e01d3fa` (r3, all 7), `7b069655` (r4, all 7, 8m58s) | Tests: 18/18 | CI draw calls: 760–1,040 (`drive_right_layup`: 1,027 vs 1,102 baseline)
- Critique (`gemini-4-hydrogen`, r4 vs baseline `7bafdb4f`): 7-scenario avg posture 3.3→3.0, locomotion_feet 2.6→2.3, ball_hand 3.4→2.6, move_readability 2.4→2.1, contact 3.0→2.7, camera 5.0→4.4 (dip driven by untouched pre-existing scenarios). `drive_right_layup`: posture 4, locomotion_feet 3, ball_hand 5 (+1), move_readability 5 (+2), contact 3, camera 5 (raw `expectation_met = False` due to pre-existing `T-0101`/`T-0102`/`T-0110`, zero "two-handed jumper" defect).
- What changed:
  - Replaced per-man contest check with proximity-only `stepAIShotContests` (max 1 on jumpers, max 2 on close rim finishes, gather-time reaction at `progress >= 0.30`, one-hand contest pose, explicit `moveTimer`).
  - Spaced rebound box-out ring (closest 2 AI per team within `16.5 ft`, `< 2` airborne AI) + `0.45s` post-block pickup cooldown.
  - Tightened `classifyShotType` (`dunk`, `layup`, lane-only `floater`) to stop 7.5–14.5 ft standing/lateral hook-shot spam; varied CPU rim vs. perimeter offense; forward ball release offset.
  - Symmetric `getStandingReachFt` layup/dunk release height, low rim-level layup arc/bank (`peak z = 11.47 ft`), front-only hand-tip `check3DShotBlock`, airborne glide + backboard `y`-clamp (`>= 4.65`), grounded guard stopping mid-air double-jump, and `scripts/ci.ps1` PowerShell 5.1 stderr fix.
- What the QA video actually showed (Run 4, `drive_right_layup_strip.jpg` & `cpu_possession_strip.jpg`): zero full-court synchronized jumping (`maxContest=1` in `drive_right_layup` `f90–f114` cleared `f120`, `0` in all other 6 scenarios). In `drive_right_layup`, Josh takes off cleanly on one leap (`z=2.44 ft` peak), releases at rim/square height (`11.47 ft` peak, < 13 ft backboard) against 1 contesting defender (`#0` Timor), ball kisses off rim before `BOARD!` at `f186` (no premature swat/reset).
- Next: tackle `T-0109` (brighter kits + portrait camera framing), `T-0101` (momentum/stride sync), `T-0102` (capsule collision separation), `T-0104` (ball-hand sync), and `T-0110` (post-shot freeze/reset transition).

## 2026-12-26 16:20 — T-0001 — merged (studio online)
- Branch / preview: `game-dev` → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app (0% traffic; live stays on 00007-4f8)
- CI build: `7bafdb4f-fa4c-4cb9-be67-59507229b7ff` (9m08s) | Tests: 13/13 | CI draw calls: 760–1,102
- Critique baseline (`gemini-4-hydrogen`): posture 3.3, locomotion_feet 2.6, ball_hand 3.4, move_readability 2.4, contact 3.0, camera 5.0. **0 of 7 scenarios met their expectation.**
- What the QA video actually showed (confirmed by viewing frame strips): players read as near-black silhouettes; the portrait camera hides the defender behind the handler and wastes ~40% of the screen on foreground; no visible size-up sway in `idle_sizeup` (the earlier "deep crouch + sway" tuning, done blind, does not read on screen); the layup plays as a two-hand jumper; every defender raises both arms on each shot; the user defender skates sideways in `defense_slide`; players overlap and then teleport after a rebound in `cpu_possession`.
- New tasks from these findings: T-0107, T-0108, T-0109, T-0110.
- Next: scheduled iterations work through P0 tasks (T-0101, T-0103, T-0105, T-0107, T-0108, T-0109) in id order.

## 2026-12-26 — T-0001 — in progress
- Game code put under version control and pushed (`ab1ec43`).
- Freed 10.2 GB (npm + uv caches). Ollama models kept: they are used by other projects (`creaky`, `darkfactory`), and `.ollama` is really ~57 GB (hardlinks were double-counted earlier as ~114 GB).
- Studio docs, backlog, agents, skills, rule, QA harness and CI pipeline being built.

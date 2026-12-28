---
id: T-0203
title: Check-up & pass-in, fouls, Kevin & Omar knockdowns, vocal oof/ah SFX, ball-handler nameplate pop, and player quirks
status: done
milestone: M2
area: gameplay
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0110]
quality_bar: [Q5, Q7, Q8]
qa_scenarios: [check_up_and_fouls, cpu_possession, idle_sizeup, drive_right_layup]
branch: "studio/T-0203-checkup-fouls-and-quirks"
preview_tag: "t-0203"
---

## Verbatim User Feedback (2026-12-28)
> "The names have gotten a little small, especially for the person with the ball, but I kind of like them that way.
>
> The ball should start with you always checking up actually, you don't dribble in. So, check up and then pass in on court mode.
>
> And then also we should add some fouls. Kevin is super strong, and when Kevin fouls people, they should fall over. Other fouls should just do like, 'oof, ah.' I think it would be cool if they made noises. If there's an Omar character, you should also knock people over. I think highlighting more differences between players would be funny."

## Scope
1. **Ball-handler nameplate pop (`PlayerRig3D.ts`):** Keep off-ball nameplates compact (`3.25 × 0.72`); scale up only `hasBall` (`4.05 × 0.90`, bolder font, mini orange basketball badge, vivid border).
2. **Pickup Check-Up + Pass-In (`game3d.ts`, `MobileTouchControls3D.tsx`, `App.tsx`):** Every Court Mode possession (and after fouls) starts with a top-of-key defender check toss (`defender_check`) into a stationary triple-threat hold (`await_pass_in` — shot clock paused at 24.0, no dribble-in or shot allowed). Offense must pass in to make play live.
3. **Fouls, Kevin & Omar Knockdowns, Vocal `"Oof!" / "Ah!"` Audio (`roster.ts`, `game3d.ts`, `MotionClips3D.ts`, `sfx3d.ts`):**
   - Upgrade `#18 Kevin` (`pk_18_kevin`) to `'power'` build / super-strong enforcer (`knockdownFouls: true`).
   - Add `#28 Omar` (`pk_28_omar`, grounded in `data/cu_opponents_history.json`: Treez `#28`, 30.0 PPG / 10.5 RPG vs CU) as heavyweight `'power'` enforcer (`knockdownFouls: true`), add him to `Treez` (`zone_23`) and add `'Park Bruisers (Kevin & Omar)'` preset.
   - Kevin & Omar fouls knock the victim onto their back on the court (`knockdown` 17-bone fall + get-up pose, `foul_knockdown` heavy thud + deep groan + `whistle`).
   - Regular fouls trigger `fouled_stumble` + synthesized dual-formant vocal `'vocal_oof'` / `'vocal_ah'` + `whistle`.
   - Track personal fouls (`pf`) in `PlayerMatchStat` and display in box score modal.
4. **Funny Player Differences / Quirks (`roster.ts`, `game3d.ts`, `App.tsx`, `RosterPanel3D.tsx`):**
   - Add signature `quirk` pills, summaries, and on-court callouts across the Campbell Park & CU crews (`TRUCK STICK`, `BULLDOZER`, `GAME 7 MO`, `NO SMOKED LAYUPS`, `GOGGLES ENGLISH`, `GREEN-LIGHT LEFTY`, `PARKING LOT RANGE`, `POCKET ELEVATOR`, etc.).
5. **T-0110 Transition Polish (`game3d.ts`):** Don't accelerate airborne players horizontally during `stepResetTransition`; route post-make/rebound/foul check balls cleanly to `newDef[0]` when `requireCheckUp` is enabled.

## Acceptance Criteria
- Check-up blocks dribbling/shooting until pass-in and pauses shot clock at `24.0`.
- Kevin & Omar fouls trigger `knockdown` pose (`hipsOffset[1] < -2.0` at mid-fall) + `foul_knockdown` + `whistle`; non-enforcer fouls trigger `fouled_stumble` + `vocal_oof` / `vocal_ah` + `whistle`.
- Ball-handler `nameSprite.scale.x > 3.9` while off-ball remains `3.25`.
- All unit tests & all 9 QA scenarios pass `minPlayerDistanceFt >= 1.6` and `maxSingleFrameStepFt <= 1.0`.
- Cloud Build CI (`t-0203`) passes gates with zero console errors; `hoops_qa_critic` returns PASS.

## Verification (2026-12-28)
- **Local checks (`1a15b9f`):** `npm run typecheck` (exit 0), `npx vitest run` (**34/34 passed**, 5/5 files, incl. check-up pass-in block/unlock, Kevin & Omar knockdown pose & sounds, non-enforcer stumble + oof/ah sounds, nameplate scale test, and all 9 QA scenarios passing `minPlayerDistanceFt >= 1.6` & `maxSingleFrameStepFt <= 1.0`), `npm run build` (exit 0, `1,075.56 kB`).
- **Cloud Build Run 1 (`d03b1bfb`, `27a12f3`, `t-0203`):** `STATUS: SUCCESS`, `gatesOk=True`, `0` errors; caught 4 polish defects (stale `'CHECK BALL!'` on `skipCheckBall()`, static `'screen'` on fouler, premature `1.10s < 1.35s` knockdown end, premature `0.78s` reset grab snap + missing 2nd pass-in in `check_up_and_fouls`), all fixed in `1a15b9f`.
- **Cloud Build Run 2 (`e115d9d4-cc60-4bad-8bed-1f929888ac72`, `1a15b9f`, `t-0203`, 4 scen):** `STATUS: SUCCESS` (`7m11s`), `gatesOk=True`, `0` errors, `minPlayerDist 1.80–2.04 ft`, CI draw calls `1035–1084`.
  - **4-scen avg (`t-0203` vs `d03b1bfb`):** `posture 4.0→4.5`, `locomotion_feet 3.0→3.8`, `ball_hand 3.8→4.2`, `move_readability 3.8→4.5`, `contact 4.0→3.5`, `camera 5.8→6.2`.
- **Independent `hoops_qa_critic` verdict:** **`SCOPED PASS`** (merged to `game-dev` @ `ebdfdc7`).
  - Refuted Gemini Run 2's claim that the 2nd check-up skipped the toss (`check_up_and_fouls_telemetry.json` confirms `f=318..330` Omar holds -> `f=336..342` toss -> `f=348..360` Josh `await_pass_in` -> `f=366..378` pass to Mo S).
  - Refuted Gemini's top-of-key clipping (`3.00 ft` apart) & exaggerated basket clipping (`2.43–3.67 ft` apart).
- **Merged `dev` Preview Build (`3443e95b-d1f7-4ff7-b9a0-2b4beb02576c`, `ebdfdc7`, 4 scen):** `STATUS: SUCCESS` (`7m09s`), `gatesOk=True`, `0` errors, `minPlayerDist 1.80–1.96 ft`, CI draw calls `1035–1084`.
  - **4-scen avg:** `posture 4.5 | locomotion_feet 4.0 | ball_hand 4.0 | move_readability 3.8 | contact 4.0 | camera 6.2` (0% live traffic touched; live stays on `00007-4f8`).
- **Queued Follow-Ups (not blocking `T-0203`, do NOT promote to live yet):**
  1. **Pre-existing dunk rim-clank bug** (`game3d.ts:1192-1198`): dunk ball spawn (`* 0.12` from shooter XY) lands at `0.323 ft` > `0.27 ft` rim-hole inner clearance, causing `SLAM!` dunks from `> 2.25 ft` to clank out at `0–0` (`cpu_possession` `f=180..186`).
  2. Reset `offBallCooldown` inside `skipCheckBall()` (fixes `idle_sizeup` early `post_away` cut crowding `1.96→1.80 ft`).
  3. Clear `CHECK BALL!` / `CHECK BALL — PASS IN!` callout immediately on pass-in.
  4. Amplify `foul_shove` root lunge (`0.26 ft` is too subtle at `broadcast_3d` zoom), smooth loose-ball scoop-to-pass snap in `stepResetTransition`, align non-enforcer `foulReactionTimer >= moveDuration`, add `preset_park_bruisers` to `handleLoadPreset` park venue switch, show `controlledQuirkBadge` on mobile (`hidden md:inline` hides it on Pixel 10 Pro), hook remaining roster quirk callouts, and verify vocal `'oof'`/`'ah'` audio + touch `PASS IN!` + `PF` column on Nick's phone.

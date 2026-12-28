---
id: T-0203
title: Check-up & pass-in, fouls, Kevin & Omar knockdowns, vocal oof/ah SFX, ball-handler nameplate pop, and player quirks
status: in_progress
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

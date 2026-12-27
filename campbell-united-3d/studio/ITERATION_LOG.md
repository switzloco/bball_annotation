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

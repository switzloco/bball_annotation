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

## 2026-12-26 18:42 — T-0108 — needs-work (3/3 CI runs used; handoff)
- Branch / preview: `studio/T-0108-layup-contest-and-hooks` (`05787e5`) → https://t-0108---campbell-united-3d-lkvqnsmcma-uc.a.run.app (0% traffic; live stays on 00007-4f8)
- CI builds: `b7d7abf4` (r1, all 7), `4c895ee9` (r2, 3), `2e01d3fa` (r3, all 7, 9m37s) | Tests: 17/17 | CI draw calls: 760–1,113
- Critique (`gemini-4-hydrogen`, r3 vs baseline `7bafdb4f`): avg posture 3.3→2.6, locomotion_feet 2.6→2.3, ball_hand 3.4→2.3, move_readability 2.4→2.1, contact 3.0→3.0, camera 5.0→4.3. `drive_right_layup` improved vs r2 (move_readability 3→5, ball_hand 2→4, locomotion_feet 3→4, posture 4), but `expectation_met = False`.
- What worked (verified in strips & telemetry): `maxContest <= 1` across all 7 scenarios (zero full-court synchronized jumping; `cpu_possession_strip.jpg` panel 3 shows only the nearby defender reacting), tighter `classifyShotType` eliminating 7.5–14.5 ft standing/lateral hook-shot spam, spaced rebound box-out ring, `scripts/ci.ps1` stderr fix.
- What the QA video actually showed (Run 3, `drive_right_layup_telemetry.json` & strip): at `f84–f90` Timor jumps early during gather (`0.43 ft` horizontally from ball at `z=6.75`); lowering `startZ` let `check3DShotBlock` swat the layup right at release and `stepLooseRebound` grabbed it on the same/next tick (`f96`: `phase='resetting'`, `BOARD!` at `ball.z=3.08` alongside `GOOD`), then full-court teleport at `f144`. `launchShot` also double-applied `jumpVel`, launching Josh to `z=4.39 ft`.
- Next: awaiting plan decision on 3-line surgical fix (`launchShot` grounded check + release block grace & pickup cooldown + `runScenario` regression test) before any CI #4, or splitting off the proven contest/hook-shot fixes.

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

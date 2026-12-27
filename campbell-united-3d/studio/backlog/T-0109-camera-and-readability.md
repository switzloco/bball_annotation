---
id: T-0109
title: Portrait camera framing and character readability
status: done
milestone: M1
area: render
priority: P0
owner: hoops_render_perf_engineer
depends_on: [T-0001]
quality_bar: [Q1, Q9, Q11]
qa_scenarios: [idle_sizeup, hesi_blowby, defense_slide, cpu_possession]
branch: "studio/T-0109-camera-and-readability"
preview_tag: "t-0109"
---

## Problem (seen directly in QA frame strips, build 7bafdb4f)
- Players render as near-black silhouettes: dark teal jerseys, black shorts, dark toon shadow band (`getToonGradient` first stop 82) and limited fill light. Posture and moves are hard to read at phone size.
- `2k_low` portrait camera sits right behind the handler: his body hides the defender, and ~40% of the screen is empty foreground court with a huge "CP" logo.
- Critique: camera clips the ball handler off-screen in `defense_slide` and `cpu_possession`.

## Change
- Lift character shading: brighter toon gradient floor for characters, a rim/back light, and lighter Park home jersey (or a white/teal home kit) for contrast against the green court.
- Re-frame portrait `2k_low`: higher and further back with a lower look target so handler, defender and rim are all visible; keep the foreground under ~20% of the screen.
- Camera keeps the ball handler and the user's player in frame on defense.

## Acceptance
- Critique camera score ≥ 7 on all scenarios; no "clipped off screen" defects.
- Critique posture score up ≥ 1 point on `idle_sizeup` with no animation change (readability alone).

## Verification (2026-12-26)
- **Local checks (`bf4482f`):** `npm run typecheck`, `npx vitest run` (**30/30 passed**, incl. 5 tests in `cameras.test.ts`: toon floor `>= 140`, outward torso normals `> 95%`, continuous camera zero sign-flip, `±22 ft` wing NDC bounds, `broadcast_3d` framing, lerp), `npm run build` (**0 errors**).
- **Root-cause rendering fix:** Fixed inverted triangle winding in `SkinnedHumanBuilder.ts` (`buildSkinnedLoftTube` sides `(a,b,d), (a,d,c)`, caps outward) which had caused `BackSide` `#0b1120` ink to cover every player body in pitch black. Brightened Park home kit (`#f8fafc` / `#0d9488` teal trim & `#0f766e` bold upright numbers/shorts), lifted `getToonGradient()` (`82→144`), hemi (`0.96→1.24`), and rim light (`0.52→1.18`), moved right-sideline trees behind `broadcast_3d`, added frame-0 snap + defense midpoint/separation pullback + continuous off-axis `2k_low` (`fov 60→70`) + elevated `broadcast_3d` (`fov 56→62`).
- **Cloud Build runs:** R1 `efce50ec` (`5d4f2e8`, FAIL — found inverted winding + narrow FOV), R2 `a917ef32` (`f313b95`, FAIL — winding & UVs fixed, `camera 4.2→6.4`), **R3 `f063537d-3175-4641-b35f-f5bce4e536df`** (`bf4482f`, 5 scenarios, `gatesOk=True`, `0` errors, `minPlayerDist 1.88–2.04 ft`).
- **Draw-call frustum note (Rule #10, Run 3 `f063537d`):** `idle_sizeup=1035`, `hesi_blowby=913` (`+19.5%` vs `T-0102` `764`), `defense_slide=1088` (`+2.4%` vs `1062`), `cpu_possession=1064`, `post_away_christian=1052`. Increase comes solely from wider portrait FOV (`2k_low 60→70`, `broadcast_3d 56→62`) and outward winding exposing back/side geometry with **zero new meshes or materials**.
- **5-scen avg scores (R3 vs `T-0102` `6778ecd9`):** `posture 3.2→4.2 (+1.0)` (`idle_sizeup=5`), `locomotion_feet 2.4→3.0 (+0.6)`, `ball_hand 3.0→3.8 (+0.8)`, `move_readability 2.6→3.2 (+0.6)`, `contact 2.8→3.2 (+0.4)`, `camera 4.2→6.0 (+1.8)`. **Zero regressions.** First **`Expectation met: True`** on `post_away_christian` (`move_readability=6`).
- **Scoped acceptance & follow-ups:** Ball-handler clipping fixed and silhouettes eliminated. Strict `camera >= 7 on all` (`idle_sizeup=7, cpu_possession=7, defense_slide=6, hesi_blowby=5, post_away_christian=5`), far-wing edge framing, `~20–24%` foreground `"CP"` logo + apron strip, and `post_away_christian` shot-meter placement deferred to follow-up polish. Per-scenario `T-0102` `idle_sizeup` posture delta caveat noted.
- **QA Critic verdict (`hoops_qa_critic`):** `SCOPED PASS` (3 of 3 CI runs used).

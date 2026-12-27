---
id: T-0109
title: Portrait camera framing and character readability
status: in_progress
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

## Notes
- **Draw-call frustum note (Rule #10):** Fixing the inverted lofted-mesh winding (`SkinnedHumanBuilder.ts`) and widening portrait FOV (`2k_low` `48→66`, `broadcast_3d` `52→62`) keeps more players/props inside the view frustum, raising CI draw calls `+6.3%` to `+7.3%` vs `dev` (`1009 / 820 / 1069 / 1092 / 1072` in Run 2 `a917ef32`) with zero new meshes or materials added.

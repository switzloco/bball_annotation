---
id: T-0301
title: Clip-based animation system and first captured clips
status: todo
milestone: M3
area: animation
priority: P1
owner: hoops_animation_engineer
depends_on: [T-0101, T-0104]
quality_bar: [Q1, Q2, Q4]
qa_scenarios: [idle_sizeup, hesi_blowby, cross_combo, stepback_three]
branch: ""
preview_tag: ""
---

## Problem
All moves are hand-typed Euler poses in `src/scene3d/MotionClips3D.ts`. That is the main reason the players read as robotic.

## Change
- Clip format (`.json`: per-bone quaternion keys at 30 fps + root motion + foot-contact flags) and a player that blends clips with transition and cancel windows.
- Foot IK to lock planted feet using the contact flags.
- First clips from either: (a) `tools/mocap_pipeline/campbell_film_to_unity_mocap.ipynb` run in Colab on crew film, or (b) licensed animation packs. **Needs Nick's choice of source and license approval.**

## Acceptance
- At least idle, dribble-walk, dribble-run, crossover, jumper, layup driven by clips.
- Critique Q1/Q2/Q4 scores up ≥ 2 points vs procedural baseline on the same scenarios.

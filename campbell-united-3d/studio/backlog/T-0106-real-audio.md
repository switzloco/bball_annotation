---
id: T-0106
title: Real audio pack
status: todo
milestone: M1
area: audio
priority: P1
owner: hoops_render_perf_engineer
depends_on: [T-0001]
quality_bar: [Q10]
qa_scenarios: []
branch: ""
preview_tag: ""
---

## Problem
`src/engine3d/sfx3d.ts` synthesizes every sound with oscillators (a "bounce" is a 142 Hz sine sweep). It sounds like a toy.

## Change
- Add short recorded samples (CC0 or generated): outdoor ball bounce (2–3 variants), chain-net swish, rim clank, backboard, sneaker squeak, pass slap, light park ambience loop. Total < 500 KB (OGG/MP3).
- Sample playback with pitch/volume variation; ambience loop in Campbell Park only.
- Record each asset's source and license in `public/audio/LICENSES.md`.

## Acceptance
- Every `SoundEvent3D` type maps to a sample; no oscillator code left for those events.
- License file lists every asset.

## Notes
- Needs a decision from Nick if no CC0 source is good enough (generated audio via Gemini API is an option).

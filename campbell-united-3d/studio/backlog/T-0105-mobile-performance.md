---
id: T-0105
title: Mobile performance pass
status: todo
milestone: M1
area: perf
priority: P0
owner: hoops_render_perf_engineer
depends_on: [T-0001]
quality_bar: [Q12]
qa_scenarios: [idle_sizeup, drive_right_layup]
branch: ""
preview_tag: ""
---

## Problem
Estimated 600–1,000+ draw calls: each `PlayerRig3D` creates ~55 meshes plus outline copies and ~28 unshared materials. Bloom runs at pixel ratio 2, plus a 2048 soft shadow map. `getHandWorldPositions()` allocates vectors and forces a matrix update every frame.

## Change
- Share materials across rigs (cache by color); merge static head/hair/shoe parts per player with `BufferGeometryUtils.mergeGeometries`.
- Mobile profile: pixel ratio cap 1.5, bloom off, shadow map 1024, fewer tree outline meshes (instance trees).
- Reuse vectors in hand-position queries.
- `?fps=1` overlay with fps, draw calls, triangles.

## Acceptance
- CI telemetry draw calls reduced ≥ 50% vs the first `dev` report.
- Nick's phone: `?fps=1` holds ≥ 55 fps for 3 minutes (manual check, recorded in the log).

---
id: T-0201
title: Help defense, rotations, closeouts and box-outs
status: todo
milestone: M2
area: ai
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0102]
quality_bar: [Q7]
qa_scenarios: [drive_right_layup, cpu_possession]
branch: ""
preview_tag: ""
---

## Problem
`stepAIDefenders` places each defender a fixed gap toward the rim from his man. No help, rotation, closeout or box-out. Rebounds go to the best distance score.

## Change
- Help defender steps in when a driver beats his man inside 15 ft; next defender rotates; closeout with short choppy steps on the kick-out.
- Box-out on shot release: nearest defender seals his man; rebound contest uses positions, not just a score.

## Acceptance
- Scenario `drive_right_layup`: a help defender is within 6 ft of the driver before the shot in ≥ 80% of seeded runs.
- Offensive rebound rate in a 500-possession seeded sim between 18–30%.

---
id: T-0110
title: Smooth possession transitions (no teleport after rebounds and makes)
status: in_progress
milestone: M2
area: gameplay
priority: P1
owner: hoops_gameplay_engineer
depends_on: [T-0102]
quality_bar: [Q5, Q8]
qa_scenarios: [cpu_possession]
branch: "studio/T-0110-possession-transitions"
preview_tag: "t-0110"
---

## Problem (from QA build 7bafdb4f, `cpu_possession`)
- [blocker 00:04.8] Six players converge on the same spot for a rebound and overlap.
- [blocker 00:05.8] All players and the ball teleport back to perimeter spots: `startPossession` resets positions instantly after `resetTimer`.

## Change
- Replace instant reset with a short "clear/check" phase: players jog to their spots (park rules: ball checked at the top), ball carried by the new handler.
- Depends on collision (T-0102) for rebound spacing.

## Acceptance
- Telemetry: no player moves more than 1 ft in a single frame across all scenarios.

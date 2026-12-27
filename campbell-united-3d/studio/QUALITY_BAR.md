# Quality Bar — "Feels great on a phone"

Every task must move at least one line in this file, and must not push any other line backwards.
Scores come from the QA pipeline (Gemini critique + telemetry) and from Nick's play-tests.
**Nick's play-test always outranks automated scores.**

Scale: 0 = broken, 5 = acceptable indie, 8 = feels like a polished mobile sports game, 10 = 2K-level.

| # | Dimension | What "8" looks like | Measured by | Baseline (QA build 7bafdb4f, 2026-12-26) | Latest (T-0109 build f063537d, 5-scen) |
|---|---|---|---|---|---|
| Q1 | Posture & silhouette | Low athletic crouch, readable basketball stance, no stiff verticals | Critique (posture) | 3.3 | 4.2 (`idle_sizeup=5`, +1.0 vs T-0102) |
| Q2 | Locomotion & feet | Accel/decel with weight, plant-and-cut, **no foot sliding** | Critique (foot slide) + telemetry stride vs speed | 2.6 | 3.0 (+0.6 vs T-0102) |
| Q3 | Ball-hand contact | Ball never floats or pops; dribble hand meets the ball; release from the hand | Critique + telemetry ball-to-hand distance | 3.4 | 3.8 (+0.8 vs T-0102) |
| Q4 | Move readability | Hesi, crossover, euro, stepback recognizable in 1 viewing | Critique (move id) | 2.4 | 3.2 (`post_away_christian=6`, **first `Expectation met: True`**) |
| Q5 | Contact & bodies | Players never pass through each other; body-ups on drives | Telemetry min player distance + critique | 3.0 (min distance 0.08 ft in `hesi_blowby`) | 3.2 (`minPlayerDist 1.88–2.04 ft`, +0.4 vs T-0102) |
| Q6 | Shooting honesty & feel | Outcome from physics; timing + contest set the error; distinct jumpers | Code review + make% tables | 2 (est., rigged) | 2 (est., rigged; T-0103 pending) |
| Q7 | AI basketball IQ | Help defense, rotations, closeouts, box-outs; offense runs actions | Scenario outcomes + critique | 2 (est.) | 4 (est., continuous off-ball motion + `post_away` cross-screen & seal) |
| Q8 | Rules & flow | Fouls, out of bounds, check-ball, make-it-take-it option | Unit tests | 1 (est.) | 1 (est. → **T-0110 next**) |
| Q9 | Camera & presentation | Framing follows play; dunk/green moments land (slow-mo, shake) | Critique | 5.0 | 6.0 (`idle_sizeup=7, cpu_possession=7`, +1.8 vs T-0102) |
| Q10 | Audio | Recorded ball/net/sneaker/park sounds, mixed | Manual | 1 (est.) | 1 (est.) |
| Q11 | Characters & likeness | Real rigged models, faces recognizable as the crew | Nick + crew | 2 (est.) | 3 (est., outward winding + white/teal kit fixed black silhouettes) |
| Q12 | Performance (Pixel 10 Pro) | Locked 60 fps for 10 minutes, no thermal drop | Nick's phone, `?fps=1` overlay | unknown (CI draw calls 760–1,102) | unknown (CI draw calls 913–1,088; frustum reason in T-0109) |

## Hard gates (a change that breaks one of these is rejected)
- `npm run typecheck`, `npx vitest run`, `npm run build` all pass.
- No new `Math.random()` in `src/engine3d/`.
- No pre-decided make/miss once `T-0103` lands.
- QA scenarios all reach `done` with zero `errors`.
- CI draw calls do not increase by more than 10% without a written reason in the task file.

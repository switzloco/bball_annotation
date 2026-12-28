# Quality Bar — "Feels great on a phone"

Every task must move at least one line in this file, and must not push any other line backwards.
Scores come from the QA pipeline (Gemini critique + telemetry) and from Nick's play-tests.
**Nick's play-test always outranks automated scores.**

Scale: 0 = broken, 5 = acceptable indie, 8 = feels like a polished mobile sports game, 10 = 2K-level.

| # | Dimension | What "8" looks like | Measured by | Baseline (QA build 7bafdb4f, 2026-12-26) | Latest (t-0204 build 33843e11, 9 scen; 4-scen overlap vs dev 3443e95b) |
|---|---|---|---|---|---|
| Q1 | Posture & silhouette | Low athletic crouch, readable basketball stance, no stiff verticals | Critique (posture) | 3.3 | 4.0 (9-scen; 4-scen overlap 4.50 vs 4.50) |
| Q2 | Locomotion & feet | Accel/decel with weight, plant-and-cut, **no foot sliding** | Critique (foot slide) + telemetry stride vs speed | 2.6 | 3.6 (9-scen; 4-scen overlap 3.75 vs 4.00) |
| Q3 | Ball-hand contact | Ball never floats or pops; dribble hand meets the ball; release from the hand | Critique + telemetry ball-to-hand distance | 3.4 | 4.1 (9-scen; 4-scen overlap 4.00 vs 4.00) |
| Q4 | Move readability | Hesi, crossover, euro, stepback recognizable in 1 viewing | Critique (move id) | 2.4 | 3.4 (9-scen; 4-scen overlap 4.50 vs 3.75; post-shot gaze 0.00–0.10 rad) |
| Q5 | Contact & bodies | Players never pass through each other; body-ups on drives | Telemetry min player distance + critique | 3.0 (min distance 0.08 ft in `hesi_blowby`) | 3.6 (9-scen minDist ≥ 1.80 ft; 4-scen overlap 4.25 vs 4.00) |
| Q6 | Shooting honesty & feel | Outcome from physics; timing + contest set the error; distinct jumpers | Code review + make% tables | 2 (est., rigged) | 2 (est., rigged; T-0204 fixed dunk rim-clank + CPU 5.7 ft dunk teleport; T-0103 still open) |
| Q7 | AI basketball IQ | Help defense, rotations, closeouts, box-outs; offense runs actions | Scenario outcomes + critique | 2 (est.) | 4 (est., `post_away_christian` Expectation met: True; `cpu_possession` 5/4/4/5/6/6) |
| Q8 | Rules & flow | Fouls, out of bounds, check-ball, make-it-take-it option | Unit tests | 1 (est.) | 5 (est., top check-up + pass-in + banner clear + Kevin/Omar knockdowns + oof/ah fouls) |
| Q9 | Camera & presentation | Framing follows play; dunk/green moments land (slow-mo, shake) | Critique | 5.0 | 5.9 (9-scen; 4-scen overlap 6.00 vs 6.25; crisp mobile emoji quirk badge + full player name) |
| Q10 | Audio | Recorded ball/net/sneaker/park sounds, mixed | Manual | 1 (est.) | 2 (est., synth pea-whistle, dual-formant oof/ah & knockdown thud; needs phone ear check) |
| Q11 | Characters & likeness | Real rigged models, faces recognizable as the crew | Nick + crew | 2 (est.) | 4 (est., added #28 Omar, power-build Kevin, 16 player quirks/badges, `preset_park_bruisers` Park routing) |
| Q12 | Performance (Pixel 10 Pro) | Locked 60 fps for 10 minutes, no thermal drop | Nick's phone, `?fps=1` overlay | unknown (CI draw calls 760–1,102) | unknown (CI draw calls 900–1,088 on 9 scen; 0.0% delta on 4-scen overlap) |

## Hard gates (a change that breaks one of these is rejected)
- `npm run typecheck`, `npx vitest run`, `npm run build` all pass.
- No new `Math.random()` in `src/engine3d/`.
- No pre-decided make/miss once `T-0103` lands.
- QA scenarios all reach `done` with zero `errors`.
- CI draw calls do not increase by more than 10% without a written reason in the task file.

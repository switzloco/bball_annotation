# Roadmap

Milestones are ordered. Each has **exit criteria** tied to [`QUALITY_BAR.md`](./QUALITY_BAR.md).
Tasks live in [`backlog/`](./backlog/) and reference their milestone.

| Milestone | Goal | Exit criteria |
|---|---|---|
| **M0 — Studio online** | Agents can change the game safely and *see* the result | CI + preview + QA video + critique run end-to-end on one command; backlog, agents, skills, rule in place |
| **M1 — Honest physics & feel** | Fix what makes it feel fake | Q2 ≥ 5, Q3 ≥ 6, Q5 ≥ 6, Q6 ≥ 6; perf pass done; real audio pack |
| **M2 — Basketball IQ** | Defense and offense behave like hoopers | Q7 ≥ 6, Q8 ≥ 6; playbook from the 2.5D Sim running in 3D |
| **M3 — Captured motion** | Replace hand-typed poses with real motion | Clip system + blend tree + foot IK; ≥ 20 clips from film/licensed packs; Q1, Q2, Q4 ≥ 7 |
| **M4 — Characters** | Real rigged models and likeness | GLB character pipeline; Q11 ≥ 6 |
| **M5 — Presentation** | Moments land | Camera director, replays, slow-mo, crowd/park ambience; Q9, Q10 ≥ 7 |
| **M6 — Unity port (optional)** | Native build if web hits a ceiling | C# core parity tests pass; Unity scene playable |

## Sequencing notes
- M1 before M3: captured animation won't look right on a body that slides, clips, and teleports.
- Perf work is continuous: every milestone must keep Q12 from regressing.
- The 2.5D Sim (`campbell-united-sim`) stays as the tactics lab; its playbook feeds M2.

# Iteration Log

Newest first. Every iteration (scheduled or manual) appends one entry:

```
## YYYY-MM-DD HH:MM — <task id(s)> — <result: merged | needs-work | blocked>
- Branch / preview: studio/T-xxxx → https://t-xxxx---…run.app
- CI build: <id>  | Tests: n/n | Draw calls: n
- Critique: Q1 n, Q2 n, Q3 n, Q4 n (prev → now)
- What changed:
- What the QA video actually showed (cite timestamps):
- Next:
```

---

## 2026-12-26 16:20 — T-0001 — merged (studio online)
- Branch / preview: `game-dev` → https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app (0% traffic; live stays on 00007-4f8)
- CI build: `7bafdb4f-fa4c-4cb9-be67-59507229b7ff` (9m08s) | Tests: 13/13 | CI draw calls: 760–1,102
- Critique baseline (`gemini-4-hydrogen`): posture 3.3, locomotion_feet 2.6, ball_hand 3.4, move_readability 2.4, contact 3.0, camera 5.0. **0 of 7 scenarios met their expectation.**
- What the QA video actually showed (confirmed by viewing frame strips): players read as near-black silhouettes; the portrait camera hides the defender behind the handler and wastes ~40% of the screen on foreground; no visible size-up sway in `idle_sizeup` (the earlier "deep crouch + sway" tuning, done blind, does not read on screen); the layup plays as a two-hand jumper; every defender raises both arms on each shot; the user defender skates sideways in `defense_slide`; players overlap and then teleport after a rebound in `cpu_possession`.
- New tasks from these findings: T-0107, T-0108, T-0109, T-0110.
- Next: scheduled iterations work through P0 tasks (T-0101, T-0103, T-0105, T-0107, T-0108, T-0109) in id order.

## 2026-12-26 — T-0001 — in progress
- Game code put under version control and pushed (`ab1ec43`).
- Freed 10.2 GB (npm + uv caches). Ollama models kept: they are used by other projects (`creaky`, `darkfactory`), and `.ollama` is really ~57 GB (hardlinks were double-counted earlier as ~114 GB).
- Studio docs, backlog, agents, skills, rule, QA harness and CI pipeline being built.

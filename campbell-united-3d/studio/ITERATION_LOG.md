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

## 2026-12-26 — T-0001 — in progress
- Game code put under version control and pushed (`ab1ec43`).
- Freed 10.2 GB (npm + uv caches). Ollama models kept: they are used by other projects (`creaky`, `darkfactory`), and `.ollama` is really ~57 GB (hardlinks were double-counted earlier as ~114 GB).
- Studio docs, backlog, agents, skills, rule, QA harness and CI pipeline being built.

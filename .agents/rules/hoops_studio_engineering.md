# Campbell Hoops Studio — Engineering Rules

Applies to any work in `campbell-united-3d/` (and its studio docs, CI, QA harness).
Read `campbell-united-3d/studio/ARCHITECTURE.md` before changing code there.

## Safety: production and money
1. **Never move live traffic.** Do not run `scripts/promote.ps1`, `gcloud run services update-traffic`,
   or `gcloud run deploy` without `--no-traffic` on `campbell-united-3d` unless Nick asked for it **in the
   current conversation**. Previews go out as tagged revisions with 0% traffic via `scripts/ci.ps1`.
2. Never push to `main`. Agents push `studio/T-xxxx-*` branches and merge into `game-dev` only after
   CI is green and the QA critic passed the change.
3. Always pass `--project basketball-annotater --region us-central1` to `gcloud`.
4. Keep CI runs purposeful: at most one CI run per task attempt; don't loop CI more than 3 times on one
   task without changing approach and writing why in the task log.

## Engineering
5. Respect the layer rules in `studio/ARCHITECTURE.md`: `src/engine3d/` never imports `three`, React,
   `scene3d/` or `qa/`, and never uses `Math.random()` (use the engine's seeded `rand()`).
6. No rigged outcomes: the simulation must not decide a make/miss, steal or rebound winner before the
   physical event happens (once `T-0103` lands, this is a hard gate).
7. Every change ships with tests: `npm run typecheck`, `npx vitest run`, `npm run build` must pass
   locally before pushing. Add or update a unit test for the behavior you changed.
8. Keep the `window.__HOOPS_QA__` contract (`src/qa/`) and `qa/capture.mjs` in sync; bump `version`
   when the contract changes.
9. One task = one reviewable change (aim for < 600 changed lines). Split bigger work into new backlog tasks.
10. Don't raise CI draw calls by more than 10% without a reason written in the task file.

## Honest reporting (anti-sycophancy)
11. Report what the QA video and telemetry **showed**, with timestamps, not what the code was intended
    to do. If you could not see it (pipeline failed, no video), say so plainly.
12. Never call something "2K quality", "10x", "perfect" or "fixed" without a QA report that shows it.
    Use the `QUALITY_BAR.md` dimension scores.
13. Nick's play-test feedback outranks Gemini critique and unit tests. Log it verbatim in the task file.

## Machine hygiene
14. This PC is shared and disk is tight. Don't install global tools or download browsers/models locally;
    heavy work runs in Cloud Build. Kill any dev server you start when you're done.
15. PowerShell 5.1: chain with `;` and check `$LASTEXITCODE`; never `&&` or `||`.

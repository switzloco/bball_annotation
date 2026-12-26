---
name: hoops-qa-pipeline
description: How to run the Campbell Park 3D cloud QA pipeline (Cloud Build CI, tagged preview deploy, headless scenario video capture, Vertex AI Gemini critique), read QA reports, add QA scenarios, and promote a preview to live on request. Use when verifying any change to campbell-united-3d.
---

# Campbell Park 3D — QA pipeline

Everything heavy runs in Google Cloud Build (project `basketball-annotater`, region `us-central1`),
so it costs no PC disk. Run commands from `c:\dev\bball_annotation\campbell-united-3d`.

## Run CI + preview + capture + critique
```powershell
powershell -File scripts/ci.ps1 -Tag t-0101            # one task
powershell -File scripts/ci.ps1 -Tag dev               # integration branch
powershell -File scripts/ci.ps1 -Tag t-0101 -Scenarios "drive_right_layup,hesi_blowby"
```
- `-Tag` must be lowercase letters, digits and hyphens (Cloud Run tag rules).
- Steps: `npm ci` → typecheck → tests → build → Docker image → `gcloud run deploy --no-traffic --tag <tag>`
  → Playwright captures each scenario frame-by-frame into an mp4 → Gemini critique → artifacts to
  `gs://basketball-highlights-store/hoops-qa/<tag>/<BUILD_ID>/` and `.../<tag>/latest.json`.
- A failed critique step does not fail the build (it's marked `allowFailure`); a failed test does.
- Takes roughly 10–20 minutes. Run it as a background command and wait for the notification.

## Read the result
```powershell
powershell -File scripts/qa-report.ps1 -Tag t-0101
```
Prints the preview URL, build id, per-scenario critique scores and defects, and telemetry summary
(errors, draw calls, frames). Videos: `gs://basketball-highlights-store/hoops-qa/<tag>/<BUILD_ID>/<scenario>.mp4`.

How to interpret:
- Critique scores map to `studio/QUALITY_BAR.md` dimensions (0–10). Compare against the previous
  `dev` report, not against nothing.
- Treat critique as an opinion: require a timestamp for each defect you act on. If you need to look
  yourself, download one frame strip: `gcloud storage cp gs://.../<scenario>_strip.jpg .` and view it.
- CI perf numbers are from a software renderer: use them for relative changes only.

## Add a scenario
1. Add an entry to `src/qa/scenarios.ts` (id, description, duration, input timeline, expectations).
2. Add its `expect` text — the critique uses it to judge whether the move happened.
3. It is picked up automatically by `qa/capture.mjs` (all scenarios run unless `-Scenarios` is given).

## Promote a preview to live (ONLY when Nick asks in the current conversation)
```powershell
powershell -File scripts/promote.ps1 -Tag dev
```
Moves 100% of live traffic on `campbell-united-3d` to the revision behind that tag, then verifies
HTTP 200 and the OG image. Then merge `game-dev` into `main` and push.

---
name: hoops-studio-iteration
description: Runbook for one Campbell Hoops Studio iteration on the Campbell Park 3D basketball game (campbell-united-3d). Use when a scheduled run or the user asks to "work on the game", "run a studio iteration", "do the next backlog task", or continue the long-running 2K-feel project.
---

# Campbell Hoops Studio — one iteration

Goal: take the next backlog task from `todo` to `review`/`done` with visual evidence, without ever
touching live traffic. Rules: `.agents/rules/hoops_studio_engineering.md`.

All paths below are relative to `c:\dev\bball_annotation\campbell-united-3d` unless noted.

## 0. Orient (2 minutes)
1. `git -C c:\dev\bball_annotation fetch origin` then check out `game-dev` and pull
   (`git checkout game-dev; git pull --ff-only origin game-dev`). If `game-dev` doesn't exist on the
   remote yet, create it from the current branch and push it.
2. Read `studio/ROADMAP.md`, `studio/QUALITY_BAR.md`, the top 2 entries of `studio/ITERATION_LOG.md`.
3. List tasks: `Get-ChildItem studio/backlog/T-*.md` and read their frontmatter.
4. If any task is `in_progress` with a branch from a previous run, resume it instead of starting a new one.

## 1. Pick
- Highest `priority`, then lowest `id`, with all `depends_on` tasks `done`.
- If nothing is eligible, the producer job is to write the next tasks from `ROADMAP.md` (respecting
  milestone order), commit them to `game-dev`, and stop.
- For parallel work on several independent tasks, use the sprint workflow instead:
  `run_workflow` with `ScriptPath = c:\dev\bball_annotation\.agents\workflows\hoops_sprint.py`
  and `Args = {"max_tasks": 2}`.

## 2. Claim
- Create branch `studio/T-xxxx-<slug>` from `game-dev`.
- In the task file set `status: in_progress`, `branch:`, `preview_tag: t-xxxx`. Commit: `T-xxxx: claim`.

## 3. Build
- Delegate to the matching specialist agent (`hoops_gameplay_engineer`, `hoops_animation_engineer`,
  `hoops_render_perf_engineer`) via `invoke_subagent` with the task file content, or do it yourself
  following that agent's instructions.
- Local checks must pass: `npm run typecheck; if ($LASTEXITCODE -eq 0) { npx vitest run }; if ($LASTEXITCODE -eq 0) { npm run build }`.
- If `node_modules` is missing, run `npm ci` first.

## 4. Verify in the cloud (see skill `hoops-qa-pipeline`)
- Push the branch, then `powershell -File scripts/ci.ps1 -Tag t-xxxx` (takes ~10–20 min; run it as a
  background command with a notification timeout and wait).
- Then `powershell -File scripts/qa-report.ps1 -Tag t-xxxx` to print the critique and telemetry.

## 5. Review
- Invoke `hoops_qa_critic` with: task file, branch, diff summary, CI build id, QA report text.
- `FAIL` → fix (back to step 3). Max 3 CI attempts per task per iteration; then log and stop.
- `PASS` → merge into `game-dev` (`git checkout game-dev; git merge --no-ff studio/T-xxxx-<slug>`),
  push, and run `scripts/ci.ps1 -Tag dev` so the integration preview updates.

## 6. Close out
- Task file: `status: done` (or `review`/`blocked`), log entry with build ids and scores.
- Append an `studio/ITERATION_LOG.md` entry (template at the top of that file). Commit and push `game-dev`.
- Final message to Nick: one paragraph, the preview URL for `dev`, the scores that moved, anything
  `blocked` that needs him. **Never** say the game "is 2K quality" or "fixed" without evidence.

## Never
- Never run `scripts/promote.ps1` or change live traffic unless Nick asked in this conversation.
- Never push to `main`. Never skip the QA critic.

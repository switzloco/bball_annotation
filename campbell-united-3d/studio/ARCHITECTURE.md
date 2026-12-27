# Campbell Hoops Studio — Architecture

This is the system for building **Campbell Park 3D** over many months with autonomous agents.
It has two halves: the **game** (code layers and contracts) and the **studio** (the people, agents,
pipelines and rules that change the game safely).

> North star: a phone basketball game that *feels* great — weighty movement, real contact, honest
> shooting, captured animation, good sound. Measured against [`QUALITY_BAR.md`](./QUALITY_BAR.md),
> not against adjectives.

---

## 1. The game: layers and dependency rules

```mermaid
flowchart TD
  UI["ui/ (React HUD, touch controls)"] --> APP["App.tsx (loop, input routing)"]
  QA["qa/ (scenarios, QA driver, telemetry)"] --> APP
  APP --> SIM["engine3d/ (simulation: rules, physics, AI)"]
  APP --> REND["scene3d/ (Three.js render, rigs, venues)"]
  REND --> ANIM["scene3d/MotionClips3D + PlayerRig3D (animation)"]
  REND -.reads state.-> SIM
  ANIM -.reads state.-> SIM
```

| Layer | Folder | Owns | May import | Must NOT import |
|---|---|---|---|---|
| Simulation | `src/engine3d/` | Rules, scoring, ball physics, player movement, AI, RNG | nothing but its own files | `three`, React, `scene3d/`, `qa/` |
| Animation | `src/scene3d/MotionClips3D.ts`, `SkinnedHumanBuilder.ts`, `PlayerRig3D.ts` | Poses, skeleton, skinning, hand anchors | `engine3d/types`, `three` | React |
| Render | `src/scene3d/` | Scene, venues, camera, post FX, ball visual | `engine3d/` (read-only), `three` | React |
| UI | `src/components/`, `App.tsx` | HUD, controls, menus | everything | — |
| QA | `src/qa/` | Scripted scenarios, deterministic driver, telemetry | `engine3d/` types | `three` (except via stage handle) |

**Hard rules**
1. **Simulation is deterministic.** Same seed + same input timeline = same outcome. All randomness goes
   through the engine's seeded `rand()`. No `Math.random()` in `engine3d/`.
2. **Simulation is the truth; render follows it.** Render may *visually* attach the ball to a hand,
   but anything that affects gameplay (release point, collisions) must come from the simulation.
   (Known violation today: shot release starts from an engine estimate while the drawn ball sits in the
   hand. Tracked as `T-0104`.)
3. **No rigged outcomes.** The simulation must not decide make/miss before the ball flies. (Known
   violation today: `game3d.ts` `shouldMake`. Tracked as `T-0103`.)
4. **Engine portability.** `engine3d/` stays free of browser APIs so it can be mirrored to the Unity
   C# core (`campbell-united-unity/CoreSolution`) later.

### QA contract (`window.__HOOPS_QA__`)
When the page is opened with `?qa=<scenarioId>`, the app:
- ignores touch and keyboard input and plays the scenario's scripted input timeline,
- steps the simulation at a fixed `1/60 s` per frame (deterministic),
- with `&manual=1`, does **not** advance on its own; the capture script calls `advance(n)`,
- exposes:

```ts
interface HoopsQaApi {
  version: 1;
  scenario: string;
  ready: boolean;          // scene built, first frame rendered
  done: boolean;           // scenario timeline finished
  frame: number;           // simulation frames stepped
  durationFrames: number;  // total frames in the scenario
  advance(n: number): void;// manual mode: step n frames and render
  telemetry: QaSample[];   // sampled every 6 frames (10 Hz)
  perf: { fps: number; drawCalls: number; triangles: number; frameMs: number };
  errors: string[];        // window.onerror + console.error captured
}
```

The capture pipeline relies only on this interface. Changing it means bumping `version` and updating
`qa/capture.mjs` in the same change.

---

## 2. The studio: how work flows

```mermaid
flowchart LR
  BL["studio/backlog/*.md"] --> IT["Iteration (scheduled or /goal)"]
  IT --> BR["branch studio/T-xxxx"]
  BR --> CI["Cloud Build CI: typecheck, test, build"]
  CI --> PV["Preview deploy (tagged, 0% traffic)"]
  PV --> CAP["Headless capture: scripted scenarios to video"]
  CAP --> CR["Gemini critique vs QUALITY_BAR"]
  CR --> REV["QA critic agent review"]
  REV -->|pass| DEV["merge into game-dev"]
  REV -->|fail| BR
  DEV --> HUMAN["Nick plays preview on phone"]
  HUMAN -->|"promote"| LIVE["Live link (100% traffic)"]
```

### Branches and environments

| Thing | Name | Who changes it |
|---|---|---|
| Task branch | `studio/T-xxxx-short-slug` | Agents |
| Integration branch | `game-dev` | Agents, after CI + QA critic pass |
| Production branch | `main` | Merged from `game-dev` only on promote |
| Preview URL (per task) | Cloud Run tag `t-xxxx` → `https://t-xxxx---campbell-united-3d-lkvqnsmcma-uc.a.run.app` | Agents (CI) |
| Preview URL (integration) | Cloud Run tag `dev` → `https://dev---campbell-united-3d-lkvqnsmcma-uc.a.run.app` | Agents (CI) |
| Live URL | `https://campbell-united-3d-615717094211.us-central1.run.app` | **Only on Nick's explicit request** (`scripts/promote.ps1`) |

### Pipeline pieces

| Piece | File | Runs where |
|---|---|---|
| CI + preview + QA capture + critique | `cloudbuild.ci.yaml` | Google Cloud Build (no PC disk) |
| Trigger a CI run | `scripts/ci.ps1 -Tag <tag>` | PC (uploads ~1 MB source) |
| Read the latest QA report | `scripts/qa-report.ps1 -Tag <tag>` | PC |
| Move live traffic | `scripts/promote.ps1 -Tag <tag>` | PC, user-requested only |
| Scenarios | `src/qa/scenarios.ts` | In the browser |
| Capture | `qa/capture.mjs` | Playwright container in Cloud Build |
| Critique | `qa/critique.py` | Python container in Cloud Build, Vertex AI Gemini |
| Artifacts | `gs://basketball-highlights-store/hoops-qa/<tag>/<buildId>/` | GCS |

### Agents (in `.agents/agents/` at the repo root)

| Agent | Job | Edits code? |
|---|---|---|
| `hoops_producer` | Picks tasks, splits work, merges, writes the iteration log | Backlog and docs only |
| `hoops_gameplay_engineer` | Simulation: movement, collision, shooting, AI, rules | Yes (`engine3d/`) |
| `hoops_animation_engineer` | Rig, skinning, poses, clips, IK | Yes (`scene3d/` animation files) |
| `hoops_render_perf_engineer` | Rendering, venues, camera, performance, audio | Yes (`scene3d/`, `sfx3d.ts`) |
| `hoops_qa_critic` | Adversarial review of diffs and QA videos against the quality bar | **No** (read-only) |

### Skills (in `.agents/skills/`)
- `hoops-studio-iteration` — the runbook for one iteration (what scheduled runs and `/goal` sessions follow).
- `hoops-qa-pipeline` — how to run CI, read QA reports, interpret critique, and add scenarios.

### Rule (always loaded for this repo)
- `.agents/rules/hoops_studio_engineering.md` — guardrails: never touch live traffic without the user,
  determinism, no rigged outcomes, performance budget, honest reporting, disk hygiene.

### Workflow (parallel sprints)
- `.agents/workflows/hoops_sprint.py` — run with `run_workflow` to fan out several independent tasks to
  specialist agents in parallel workspaces, review each with the QA critic, and merge passing work.

---

## 3. Known limits of this setup (read before trusting it)
- **Headless WebGL is software-rendered (SwiftShader).** QA videos are captured frame-by-frame in game
  time, so motion is correct, but **CI perf numbers are not phone numbers**. Use them only for relative
  regressions; real device FPS needs Nick's phone.
- **Gemini critique is an opinion, not ground truth.** It catches obvious defects (T-poses, clipping,
  floating balls, stiffness). It can also miss things or hallucinate. The QA critic agent must cite
  frames/timestamps, and Nick's play-test outranks both.
- **Scheduled runs need this PC on** with Antigravity running. Cloud Build does the heavy lifting.
- **The game lives inside `bball_annotation`.** If it grows, split it into its own repo with
  `git subtree split --prefix=campbell-united-3d`.

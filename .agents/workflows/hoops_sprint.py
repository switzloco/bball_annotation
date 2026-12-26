# Campbell Hoops Studio — parallel sprint workflow.
# Run with run_workflow(ScriptPath=".../.agents/workflows/hoops_sprint.py", Args={"max_tasks": 2}).
#
# Phases: Plan (producer picks independent tasks) -> Build (specialists in parallel, each in its own
# shared workspace, pushing studio/T-xxxx branches and running cloud CI) -> Review (QA critic per task)
# -> Integrate (producer merges passing branches into game-dev, runs CI for the dev preview, logs).

GAME = r"c:\dev\bball_annotation\campbell-united-3d"
try:
    _args = args or {}  # noqa: F821  (provided by run_workflow)
except NameError:
    _args = {}
MAX_TASKS = int(_args.get("max_tasks", 2))

COMMON = f"""
Project: Campbell Hoops Studio. Game code: {GAME}.
Before anything, read {GAME}\\studio\\ARCHITECTURE.md, {GAME}\\studio\\QUALITY_BAR.md and the rule
c:\\dev\\bball_annotation\\.agents\\rules\\hoops_studio_engineering.md. Follow them strictly.
Never move live traffic, never push to main. PowerShell 5.1 only (use ';', never '&&').
"""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "owner": {"type": "string"},
                    "task_file": {"type": "string"},
                },
                "required": ["id", "title", "owner", "task_file"],
            },
        },
        "notes": {"type": "string"},
    },
    "required": ["tasks", "notes"],
}

BUILD_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "branch": {"type": "string"},
        "ci_build_id": {"type": "string"},
        "ci_green": {"type": "boolean"},
        "preview_url": {"type": "string"},
        "tests": {"type": "string"},
        "qa_report_summary": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["id", "branch", "ci_green", "qa_report_summary", "notes"],
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
        "defects": {"type": "array", "items": {"type": "string"}},
        "top_fix": {"type": "string"},
    },
    "required": ["id", "verdict", "defects", "top_fix"],
}

phase("Plan")
plan = await agent(
    COMMON
    + f"""
You are the producer. Sync the repo (git fetch; checkout game-dev; pull --ff-only; create and push
game-dev from the current branch if it does not exist on origin).
Pick up to {MAX_TASKS} eligible backlog tasks from {GAME}\\studio\\backlog that can be built in
parallel WITHOUT touching the same files (e.g. one gameplay + one render/perf task). For each, set
status: in_progress, branch: studio/<id>-<slug>, preview_tag: <id lowercased>, commit 'claim' on
game-dev and push. Return the list. If nothing is eligible, write the next tasks from ROADMAP.md,
commit them, and return an empty list.
""",
    schema=PLAN_SCHEMA,
    role="Producer: plan sprint",
    type_name="hoops_producer",
)
log(f"Planned {len(plan['tasks'])} task(s): {[t['id'] for t in plan['tasks']]} — {plan['notes']}")

if not plan["tasks"]:
    log("Nothing to build this sprint.")
else:
    phase("Build")

    def build(t):
        return agent(
            COMMON
            + f"""
You are building task {t['id']} ({t['title']}). Task file: {t['task_file']}.
You are in your own workspace that shares the repository: find campbell-united-3d in it, run
'npm ci' there if node_modules is missing. Check out game-dev, create the branch named in the task
file, implement the change with tests, run typecheck/vitest/build until green, commit
'{t['id']}: <summary>', push the branch, then run
'powershell -File scripts/ci.ps1 -Tag <preview_tag>' (background command, wait for it), then
'powershell -File scripts/qa-report.ps1 -Tag <preview_tag>'. Update the task file log with facts and
set status: review, commit and push the branch. Report honestly: if CI or capture failed, say so.
""",
            schema=BUILD_SCHEMA,
            role=f"Build {t['id']}",
            type_name=t["owner"] if t["owner"].startswith("hoops_") else "self",
            workspace="share",
        )

    builds = await parallel(plan["tasks"], build)
    for b in builds:
        log(f"{b['id']}: ci_green={b['ci_green']} branch={b['branch']} :: {b['qa_report_summary'][:300]}")

    phase("Review")

    def review(b):
        return agent(
            COMMON
            + f"""
Review task {b['id']} on branch {b['branch']}. Engineer report: {b}.
Fetch the branch, read the task file, diff against origin/game-dev, and run
'powershell -File scripts/qa-report.ps1 -Tag <preview_tag from the task file>' in campbell-united-3d.
Return PASS only if every hard gate and acceptance criterion is met with evidence.
""",
            schema=REVIEW_SCHEMA,
            role=f"QA critic {b['id']}",
            type_name="hoops_qa_critic",
        )

    reviews = await parallel(builds, review)
    for r in reviews:
        log(f"{r['id']}: {r['verdict']} — top fix: {r['top_fix']}")

    phase("Integrate")
    summary = await agent(
        COMMON
        + f"""
You are the producer. Build results: {builds}. QA critic verdicts: {reviews}.
For each PASS: merge its branch into game-dev with --no-ff, set the task status: done, add the log
entry. For each FAIL: set status: in_progress and paste the critic's defects into the task log.
Push game-dev. If anything merged, run 'powershell -File scripts/ci.ps1 -Tag dev' in
campbell-united-3d and wait. Append one ITERATION_LOG.md entry covering this sprint and push.
Return a short factual summary for Nick including the dev preview URL and anything blocked.
""",
        schema={"type": "string"},
        role="Producer: integrate",
        type_name="hoops_producer",
    )
    log(summary)
    print(summary)

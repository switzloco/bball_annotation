"""Campbell Park 3D — Gemini QA critique (runs in Cloud Build, uses Vertex AI via ADC).

Reads qa-artifacts/summary.json + per-scenario telemetry, sends each scenario video (already uploaded
to GCS) to Gemini with the quality rubric, and writes critique.json + critique.md into QA_OUT.

Env: GCP_PROJECT, GEMINI_MODEL, GEMINI_LOCATION, QA_GCS_PREFIX (gs://.../<tag>/<build>), QA_OUT,
     QA_TAG, BUILD_ID.
"""
import json
import os
import sys
import time

from google import genai
from google.genai import types

PROJECT = os.environ.get("GCP_PROJECT", "basketball-annotater")
LOCATION = os.environ.get("GEMINI_LOCATION", "global")
PRIMARY_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
FALLBACK_MODELS = [PRIMARY_MODEL, "gemini-4-hydrogen", "gemini-3.5-flash", "gemini-2.5-pro", "gemini-2.5-flash"]
GCS_PREFIX = os.environ["QA_GCS_PREFIX"].rstrip("/")
OUT = os.environ.get("QA_OUT", "qa-artifacts")
TAG = os.environ.get("QA_TAG", "dev")
BUILD_ID = os.environ.get("BUILD_ID", "local")

DIMENSIONS = {
    "posture": "Q1 Posture & silhouette: low athletic basketball crouch, no stiff upright mannequin stance.",
    "locomotion_feet": "Q2 Locomotion & feet: weight, acceleration, legs match ground speed, NO foot sliding/skating.",
    "ball_hand": "Q3 Ball-hand contact: ball stays connected to the hand while dribbling/gathering; no floating or popping.",
    "move_readability": "Q4 Move readability: the described basketball move is clearly recognizable.",
    "contact": "Q5 Contact & bodies: players never pass through each other; contact looks physical.",
    "camera": "Q9 Camera & framing: the action is framed and readable.",
}

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "expectation_met": {"type": "BOOLEAN"},
        "what_happened": {"type": "STRING"},
        "scores": {
            "type": "OBJECT",
            "properties": {k: {"type": "INTEGER"} for k in DIMENSIONS},
            "required": list(DIMENSIONS),
        },
        "defects": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "t": {"type": "STRING"},
                    "severity": {"type": "STRING", "enum": ["blocker", "major", "minor"]},
                    "text": {"type": "STRING"},
                },
                "required": ["t", "severity", "text"],
            },
        },
        "top_fix": {"type": "STRING"},
    },
    "required": ["expectation_met", "what_happened", "scores", "defects", "top_fix"],
}

SYSTEM = (
    "You are a harsh, precise game-animation and gameplay QA reviewer for a mobile 3D basketball game "
    "aiming for the feel of NBA 2K / NBA Street. You review short gameplay clips. Be skeptical and "
    "specific: cite timestamps (mm:ss.s) for every defect. Do not praise. Score 0-10 where 5 = acceptable "
    "indie, 8 = polished mobile sports game, 10 = NBA 2K. Notes: the clip is rendered by a software GPU, so "
    "ignore aliasing and low texture quality; it is game-time accurate at 30 fps. The bar at the top is the "
    "scoreboard UI. The art style is intentionally cel-shaded with black ink outlines."
)


def telemetry_digest(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            t = json.load(f)
    except Exception as e:  # noqa: BLE001
        return f"(telemetry unavailable: {e})"
    samples = t.get("telemetry", [])
    moves = []
    for s in samples:
        for p in s.get("players", []):
            if p["id"].startswith("home_0") or p["id"].startswith("away_0"):
                tag = f"{p['id'][:6]}:{p['mv']}"
                if not moves or moves[-1][1] != tag:
                    moves.append((round(s["f"] / 60, 1), tag))
    min_d = min((s.get("minPlayerDistanceFt", 99) for s in samples), default=None)
    return json.dumps({
        "frames": t.get("frame"),
        "errors": t.get("errors", [])[:5],
        "minPlayerDistanceFt": min_d,
        "moveTypeChanges_sec": moves[:40],
        "perf_software_renderer": t.get("perf"),
    })


def critique_one(client, model, scenario):
    sid = scenario["id"]
    uri = f"{GCS_PREFIX}/{sid}.mp4"
    rubric = "\n".join(f"- {k}: {v}" for k, v in DIMENSIONS.items())
    prompt = (
        f"Scenario `{sid}`. Expected to see: {scenario.get('expect', '')}\n\n"
        f"Score each dimension 0-10:\n{rubric}\n\n"
        f"Engine telemetry digest (ground truth from the simulation): {telemetry_digest(os.path.join(OUT, sid + '_telemetry.json'))}\n\n"
        "Return JSON only. 'what_happened' = 2-3 sentences describing what actually happens in the clip. "
        "List every visible defect (T-pose, clipping, sliding feet, ball detached from hand, teleporting, "
        "stiff/robotic motion, wrong hand, players overlapping, camera losing the action)."
    )
    video = types.Part(
        file_data=types.FileData(file_uri=uri, mime_type="video/mp4"),
        video_metadata=types.VideoMetadata(fps=6),
    )
    resp = client.models.generate_content(
        model=model,
        contents=[types.Content(role="user", parts=[video, types.Part(text=prompt)])],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=SCHEMA,
        ),
    )
    return json.loads(resp.text)


def main():
    with open(os.path.join(OUT, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    client = genai.Client(vertexai=True, project=PROJECT, location=LOCATION)

    model_used = None
    results = []
    for sc in summary["scenarios"]:
        if not sc.get("ok"):
            results.append({"id": sc["id"], "error": "scenario did not complete", "capture_errors": sc.get("errors", [])})
            continue
        last_err = None
        for model in ([model_used] if model_used else []) + [m for m in FALLBACK_MODELS if m != model_used]:
            try:
                r = critique_one(client, model, sc)
                model_used = model
                r["id"] = sc["id"]
                r["capture_errors"] = sc.get("errors", [])
                r["drawCalls"] = (sc.get("perf") or {}).get("drawCalls")
                results.append(r)
                last_err = None
                break
            except Exception as e:  # noqa: BLE001
                last_err = f"{model}: {e}"
                print(f"[critique] {sc['id']} failed on {model}: {str(e)[:300]}", file=sys.stderr)
                time.sleep(1)
        if last_err:
            results.append({"id": sc["id"], "error": last_err})

    scored = [r for r in results if "scores" in r]
    avg = {k: round(sum(r["scores"][k] for r in scored) / len(scored), 1) for k in DIMENSIONS} if scored else {}
    report = {
        "tag": TAG,
        "build_id": BUILD_ID,
        "model": model_used,
        "gates_ok": summary.get("gatesOk"),
        "average_scores": avg,
        "scenarios": results,
    }
    with open(os.path.join(OUT, "critique.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    lines = [
        f"# QA critique — tag `{TAG}`, build `{BUILD_ID}`",
        f"Model: `{model_used}` · Capture gates OK: **{summary.get('gatesOk')}**",
        "",
        "## Average scores (0–10)",
        " | ".join(f"{k} **{v}**" for k, v in avg.items()) or "(none)",
        "",
    ]
    for r in results:
        lines.append(f"## {r['id']}")
        if "error" in r:
            lines.append(f"**ERROR:** {r['error']}")
            lines.append("")
            continue
        lines.append(f"Expectation met: **{r['expectation_met']}** · draw calls (CI): {r.get('drawCalls')}")
        lines.append(f"What happened: {r['what_happened']}")
        lines.append("Scores: " + ", ".join(f"{k} {v}" for k, v in r["scores"].items()))
        for d in r["defects"]:
            lines.append(f"- [{d['severity']}] {d['t']} — {d['text']}")
        lines.append(f"Top fix: {r['top_fix']}")
        if r.get("capture_errors"):
            lines.append(f"Runtime errors: {r['capture_errors'][:3]}")
        lines.append("")
    with open(os.path.join(OUT, "critique.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines[:8]))


if __name__ == "__main__":
    main()

"""
Stage 3 (`pbp_v2/vlm_contact_verifier.py`):
Zoomed 1080p 2x3 Contact-Sheet Crop Builder + Roster/Gear-Grounded Multimodal VLM
Prompt & Parser.

Follows:
- `VIDEO_REEL_QA_LEARNINGS.md` Rule 3 & Rule 5.4:
  - Overlays a zoomed physical LED scoreboard inset on every candidate contact-sheet tile.
  - Uses strict 7-bit ASCII in `cv2.putText` (`-`, `x`, `|`).
  - Uses `cv2.INTER_LANCZOS4` for crisp player/rim/LED upscaling.
- `.agents/rules/anti_sycophancy_principal_alignment.md` (`D1` & `D5`):
  - Orders roster gear/biometric priors deterministically (by games played when available,
    then jersey number ascending) with zero hardcoded personal fallbacks.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


DEFAULT_OFFSETS_SEC = (-2.0, -1.0, -0.3, 0.2, 1.2, 2.8)


def _jersey_sort_key(entry: Dict[str, Any]) -> Tuple[int, int, str]:
    gp = int(entry.get("gp") or 0)
    j_raw = str(entry.get("cu_jersey") or entry.get("primary_jersey") or "999").lstrip("#").strip()
    try:
        j_num = int(j_raw.split("/")[0].strip())
    except Exception:
        j_num = 999
    return (-gp, j_num, str(entry.get("name", "")))


def load_grounded_roster_anchors(
    roster_path: str = "crew_master_roster.json",
    active_jerseys: Optional[List[str]] = None,
    team_filter: str = "Campbell United",
) -> List[Dict[str, Any]]:
    """
    Loads biometric & gear anchors from `crew_master_roster.json` and orders them
    deterministically (Anti-Sycophancy Rule D1).
    """
    if not os.path.exists(roster_path):
        return []
    with open(roster_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    norm_active = None
    if active_jerseys:
        norm_active = {str(j).lstrip("#").strip() for j in active_jerseys if j is not None}

    items: List[Dict[str, Any]] = []
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        cu_team = str(val.get("cu_team") or "")
        if team_filter and team_filter.lower() not in cu_team.lower():
            continue
        jersey = str(val.get("cu_jersey") or "").strip()
        j_clean = jersey.lstrip("#").strip()
        if norm_active is not None and j_clean and j_clean not in norm_active:
            continue
        anchors = val.get("biometric_anchors") or {}
        outfit_hist = val.get("outfit_history") or {}
        items.append(
            {
                "name": str(val.get("name") or key),
                "cu_jersey": jersey,
                "gp": len(outfit_hist),
                "height_build": str(anchors.get("height_build") or ""),
                "hair_and_face": str(anchors.get("hair_and_face") or ""),
                "footwear_and_gear": str(anchors.get("footwear_and_gear") or ""),
                "court_signature": str(anchors.get("court_signature") or ""),
            }
        )

    items.sort(key=_jersey_sort_key)
    return items


def _ascii_clean(text: str) -> str:
    """Strict 7-bit ASCII sanitizer for OpenCV Hershey fonts."""
    rep = (
        text.replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2022", "|")
        .replace("\u00d7", "x")
    )
    return "".join(ch if 32 <= ord(ch) <= 126 else "" for ch in rep)


def compute_action_crop_box(
    frame_w: int,
    frame_h: int,
    hoop_side: Optional[str] = None,
    hoop_roi: Optional[Tuple[int, int, int, int]] = None,
    is_panning_cam: bool = False,
) -> Tuple[int, int, int, int]:
    """
    Computes an aspect-locked 16:9 zoomed half-court crop centered on the active hoop
    and paint/perimeter shooting zone so jersey numbers, shoes, knee sleeves, and rim
    splashes are crisp at 1080p.
    """
    crop_w = int(round(frame_w * (0.72 if is_panning_cam else 0.56)))
    crop_h = int(round(crop_w * 9.0 / 16.0))
    crop_h = min(frame_h, crop_h)
    crop_w = min(frame_w, int(round(crop_h * 16.0 / 9.0)))

    if hoop_roi is not None and not is_panning_cam:
        hx = (hoop_roi[0] + hoop_roi[2]) // 2
        hy = (hoop_roi[1] + hoop_roi[3]) // 2
        # Shift center slightly inward toward the court key/3pt arc
        inward = int(0.11 * frame_w) if hx < frame_w // 2 else -int(0.11 * frame_w)
        cx = hx + inward
        cy = hy + int(0.14 * frame_h)
    elif hoop_side == "left":
        cx = int(0.32 * frame_w) if not is_panning_cam else int(0.44 * frame_w)
        cy = int(0.46 * frame_h)
    elif hoop_side == "right":
        cx = int(0.68 * frame_w) if not is_panning_cam else int(0.56 * frame_w)
        cy = int(0.48 * frame_h)
    else:
        cx = frame_w // 2
        cy = int(0.48 * frame_h)

    x1 = max(0, min(frame_w - crop_w, cx - crop_w // 2))
    y1 = max(0, min(frame_h - crop_h, cy - crop_h // 2))
    return (x1, y1, x1 + crop_w, y1 + crop_h)


def build_play_contact_sheet(
    video_path: str,
    center_s: float,
    out_path: str,
    play_label: str = "",
    hoop_side: Optional[str] = None,
    hoop_roi: Optional[Tuple[int, int, int, int]] = None,
    scoreboard_roi: Optional[Tuple[int, int, int, int]] = None,
    is_panning_cam: bool = False,
    offsets_sec: Tuple[float, ...] = DEFAULT_OFFSETS_SEC,
    tile_size: Tuple[int, int] = (480, 270),
    jpeg_quality: int = 86,
    cap: Optional[cv2.VideoCapture] = None,
) -> Dict[str, Any]:
    """
    Generates a zoomed 2x3 (6-panel) 1080p-sourced contact sheet around `center_s`,
    embedding a zoomed physical LED scoreboard inset and rim highlight box on every tile.
    """
    own_cap = False
    if cap is None:
        cap = cv2.VideoCapture(video_path)
        own_cap = True

    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps) if fps > 0 else 3600.0

    cx1, cy1, cx2, cy2 = compute_action_crop_box(
        fw, fh, hoop_side=hoop_side, hoop_roi=hoop_roi, is_panning_cam=is_panning_cam
    )
    tw, th = tile_size
    tiles: List[np.ndarray] = []
    sampled_times: List[float] = []

    for idx, off in enumerate(offsets_sec[:6]):
        t_sec = max(0.2, min(max(1.0, dur - 0.3), float(center_s) + float(off)))
        sampled_times.append(round(t_sec, 2))
        cap.set(cv2.CAP_PROP_POS_MSEC, t_sec * 1000.0)
        ok, frame = cap.read()
        if not ok or frame is None:
            tile = np.zeros((th, tw, 3), dtype=np.uint8)
        else:
            # Draw subtle rim indicator inside full frame before cropping if static hoop_roi known
            work = frame.copy()
            if hoop_roi is not None and not is_panning_cam:
                hx1, hy1, hx2, hy2 = hoop_roi
                cv2.rectangle(work, (hx1, hy1), (hx2, hy2), (60, 235, 90), 2)

            sub = work[cy1:cy2, cx1:cx2]
            tile = cv2.resize(sub, (tw, th), interpolation=cv2.INTER_LANCZOS4)

            # Embed 2.2x zoomed physical LED scoreboard inset in top-right of tile
            if scoreboard_roi is not None:
                sx1, sy1, sx2, sy2 = scoreboard_roi
                sx1, sy1 = max(0, sx1), max(0, sy1)
                sx2, sy2 = min(fw, sx2), min(fh, sy2)
                if sx2 - sx1 >= 12 and sy2 - sy1 >= 10:
                    sb_crop = frame[sy1:sy2, sx1:sx2]
                    iw = min(168, max(108, int((sx2 - sx1) * 1.9)))
                    ih = min(104, max(64, int(iw * (sy2 - sy1) / max(1, sx2 - sx1))))
                    sb_ins = cv2.resize(sb_crop, (iw, ih), interpolation=cv2.INTER_LANCZOS4)
                    ix1 = 8 if hoop_side == "right" else (tw - iw - 8)
                    iy1 = 30
                    cv2.rectangle(tile, (ix1 - 2, iy1 - 2), (ix1 + iw + 2, iy1 + ih + 2), (35, 215, 255), 2)
                    tile[iy1 : iy1 + ih, ix1 : ix1 + iw] = sb_ins
                    cv2.rectangle(tile, (ix1 - 2, iy1 - 16), (ix1 + 78, iy1), (12, 16, 24), -1)
                    cv2.putText(
                        tile,
                        "LED BOARD",
                        (ix1 + 3, iy1 - 4),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.36,
                        (80, 230, 255),
                        1,
                        cv2.LINE_AA,
                    )

        # Top timestamp ribbon per tile
        cv2.rectangle(tile, (0, 0), (tw, 26), (14, 18, 28), -1)
        mm, ss = divmod(int(t_sec), 60)
        sign = "+" if off >= 0 else ""
        lbl = _ascii_clean(f"F{idx+1} | t={t_sec:.1f}s ({mm:02d}:{ss:02d}) | dt={sign}{off:.1f}s")
        col = (80, 245, 130) if abs(off) <= 0.4 else (235, 240, 248)
        cv2.putText(tile, lbl, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.46, col, 1, cv2.LINE_AA)
        tiles.append(tile)

    if own_cap:
        cap.release()

    while len(tiles) < 6:
        tiles.append(np.zeros((th, tw, 3), dtype=np.uint8))

    row1 = np.hstack(tiles[0:3])
    row2 = np.hstack(tiles[3:6])
    grid = np.vstack([row1, row2])

    # Top banner with play context
    banner_h = 42
    banner = np.full((banner_h, grid.shape[1], 3), (10, 14, 24), dtype=np.uint8)
    cv2.line(banner, (0, banner_h - 2), (grid.shape[1], banner_h - 2), (45, 195, 255), 2)
    header_txt = _ascii_clean(
        play_label or f"PBP v2 Stage-3 Contact Sheet | center={center_s:.1f}s | hoop={hoop_side or 'auto'}"
    )
    cv2.putText(
        banner,
        header_txt[:135],
        (12, 27),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.60,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    sheet = np.vstack([banner, grid])

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cv2.imwrite(out_path, sheet, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
    return {
        "out_path": out_path,
        "center_s": round(float(center_s), 2),
        "sampled_times": sampled_times,
        "crop_box": [cx1, cy1, cx2, cy2],
        "sheet_shape": [int(sheet.shape[1]), int(sheet.shape[0])],
    }


def build_vlm_verification_prompt(
    candidate_event: Dict[str, Any],
    roster_anchors: List[Dict[str, Any]],
    team_name: str = "Campbell United",
    team_jerseys_desc: str = "",
) -> str:
    """
    Builds a roster-and-gear grounded multimodal verification prompt with strictly
    neutral, deterministic roster ordering (Anti-Sycophancy Rules D1 & D5).
    """
    roster_lines = []
    for r in roster_anchors:
        parts = [f"- {r['name']} ({r['cu_jersey']})"]
        if r.get("height_build"):
            parts.append(r["height_build"])
        if r.get("hair_and_face"):
            parts.append(r["hair_and_face"])
        if r.get("footwear_and_gear"):
            parts.append(f"Gear: {r['footwear_and_gear']}")
        roster_lines.append(" | ".join(parts))

    roster_block = "\n".join(roster_lines) if roster_lines else "- Use visible jersey numbers on court."
    ev_summary = (
        f"Expected Event: {candidate_event.get('action', 'Play')} | "
        f"Logged Player: {candidate_event.get('player', 'Unassigned (Team)')} | "
        f"Expected Running Score: {candidate_event.get('score_str', 'N/A')} | "
        f"Candidate Splash Time: {candidate_event.get('splash_s', candidate_event.get('s', 0.0))}s"
    )

    return (
        f"You are auditing a 2x3 (F1..F6) zoomed 1080p basketball contact sheet for {team_name}.\n"
        f"{f'Team Jerseys: {team_jerseys_desc}' if team_jerseys_desc else ''}\n"
        f"{ev_summary}\n\n"
        f"Deterministic Roster & Visual Gear Anchors ({team_name}):\n"
        f"{roster_block}\n\n"
        "Inspect tiles F1..F6 (including the zoomed LED BOARD inset if present) and return ONLY valid JSON:\n"
        "{\n"
        '  "splash_confirmed": true or false,\n'
        '  "best_tile": "F1".."F6" or null,\n'
        '  "refined_splash_offset_s": float offset from center_s,\n'
        '  "led_clock_read": "MM:SS" or null,\n'
        '  "led_home_score": int or null,\n'
        '  "led_guest_score": int or null,\n'
        '  "verified_shooter": "Jersey & Name or Unassigned (Team)",\n'
        '  "verified_passer": "Jersey & Name or null",\n'
        '  "visual_evidence": "concise factual description of ball/net/jersey/gear/LED",\n'
        '  "confidence": 0.0 to 1.0\n'
        "}"
    )


def parse_vlm_verification_response(raw_text: str) -> Dict[str, Any]:
    """Parses JSON returned by Gemini VLM (stripping markdown fences if present)."""
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
        if brace:
            cleaned = brace.group(1)

    data = json.loads(cleaned)
    return {
        "splash_confirmed": bool(data.get("splash_confirmed", False)),
        "best_tile": data.get("best_tile"),
        "refined_splash_offset_s": float(data.get("refined_splash_offset_s") or 0.0),
        "led_clock_read": data.get("led_clock_read"),
        "led_home_score": data.get("led_home_score"),
        "led_guest_score": data.get("led_guest_score"),
        "verified_shooter": str(data.get("verified_shooter") or "Unassigned (Team)"),
        "verified_passer": data.get("verified_passer"),
        "visual_evidence": str(data.get("visual_evidence") or ""),
        "confidence": float(data.get("confidence") or 0.0),
    }


def verify_contact_sheet_via_gemini(
    sheet_path: str,
    candidate_event: Dict[str, Any],
    roster_anchors: List[Dict[str, Any]],
    team_name: str = "Campbell United",
    team_jerseys_desc: str = "",
    model_name: str = "gemini-2.5-flash",
) -> Optional[Dict[str, Any]]:
    """
    Calls Gemini Multimodal VLM API on `sheet_path` when `GEMINI_API_KEY` or
    `GOOGLE_API_KEY` is configured in the environment. Returns `None` cleanly if
    no API credentials are present.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        return None
    try:
        from google import genai
        from PIL import Image

        client = genai.Client(api_key=api_key)
        prompt = build_vlm_verification_prompt(
            candidate_event=candidate_event,
            roster_anchors=roster_anchors,
            team_name=team_name,
            team_jerseys_desc=team_jerseys_desc,
        )
        with Image.open(sheet_path) as img:
            resp = client.models.generate_content(model=model_name, contents=[img, prompt])
        return parse_vlm_verification_response(resp.text or "{}")
    except Exception as exc:
        return {"splash_confirmed": False, "error": str(exc), "confidence": 0.0}

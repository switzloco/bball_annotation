#!/usr/bin/env python3
"""
pbp_v2/highlight_splash_refiner.py

Global Highlight Splash Refinement, Causal Timestamp Repair & Objective Excitement
Ranking across ALL 107 games in `majestic_games_bundle.json`.

Capabilities:
  1. Repairs `2026-11-01_CU_vs_Misfits2_G3`'s +688.0s `splash_s` offset desyncs (246 events)
     and populates missing `splash_s` / `idx` across all games.
  2. Reorders Wave-3 `is_cv_recovered_miss` (`pts_added=0`) events against `splash_s`
     (instead of pre-rolled `s`) and resolves zero-point `Timeout` tap-order inversions
     while keeping running scores 100% invariant.
  3. Runs fast 16 kHz multi-band audio (`500-3200 Hz` rim/net, `2500-5500 Hz` swish,
     `2800-4300 Hz` whistle) + coalesced-window 4 Hz hoop-zone optical-flow peak locking
     inside causal neighbor & wall-clock/LED bounds across all 20 local 1080p `.mp4` games.
  4. Enforces strict per-video-part (`yt_part2_id` aware) causal monotonicity on BOTH
     `splash_s` and tight `s` (`0 <= splash_s - s <= 1.5s`) across all 107 bundle games.
  5. Computes `is_and1` (bool), optional `reel_end_s` (float, 1 decimal on fast-break
     Steal/Block -> Make sequences within <= 8.0s), and strictly player-neutral (`D1-D5`)
     `highlight_score` to populate excitement-ranked `cu_highlight_events` (up to 15) and
     `top5_team_events` (up to 5) on ALL 107 games (both CU and non-CU primary teams).
  6. Persists deterministic `.mp4` refinement cache & before/after diagnostics to
     `data/highlight_sync_audit.json` so `reconstruct_all_cu_pbp.py` is fast & idempotent.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import butter, sosfiltfilt

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_ROOT = os.path.dirname(SCRIPT_DIR)
MAIN_REPO_ROOT = r"c:\dev\bball_annotation"

VIDEO_SUBDIRS = (
    "majestic_games",
    "majestic_oct2026",
    "majestic_wtn",
    "majestic_crew7",
)

SPECIAL_TOP_KEYS = {
    "scouting_report_nov8_ricecookers",
    "season_analytics",
    "scouting_report_nov15_latto_talent",
}

# Games where timestamps were manually frame-tagged directly on a short reel / pickup cut
MANUAL_FRAME_TAGGED_SLUGS = {
    "2026-10-15_Pickup_G1",
    "2026-01-11_C7_vs_OutOfShape_W1",
}


def fmt_mmss(sec: float) -> str:
    sec_i = max(0, int(round(sec)))
    m, s = divmod(sec_i, 60)
    return f"{m}:{s:02d}"


def parse_clock_sec(clk: Any) -> Optional[float]:
    if not clk:
        return None
    s = str(clk).strip()
    if s.upper().startswith("LED"):
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?:\.(\d+))?$", s)
    if not m:
        return None
    val = int(m.group(1)) * 60 + int(m.group(2))
    if m.group(3):
        val += float("0." + m.group(3))
    return float(val)


def parse_wall_clock_to_sec(wc: Any) -> Optional[float]:
    if not wc:
        return None
    s = str(wc).strip()
    m_led = re.match(r"^LED@(\d{1,3}):(\d{2})(?:\.(\d+))?$", s, flags=re.IGNORECASE)
    if m_led:
        val = int(m_led.group(1)) * 60 + int(m_led.group(2))
        if m_led.group(3):
            val += float("0." + m_led.group(3))
        return float(val)
    m_ampm = re.match(r"^(\d{1,2}):(\d{2}):(\d{2})\s*(AM|PM)$", s, flags=re.IGNORECASE)
    if m_ampm:
        hh = int(m_ampm.group(1)) % 12
        if m_ampm.group(4).upper() == "PM":
            hh += 12
        mm = int(m_ampm.group(2))
        ss = int(m_ampm.group(3))
        return float(hh * 3600 + mm * 60 + ss)
    return None


def is_miss_event(ev: Dict[str, Any]) -> bool:
    if ev.get("is_cv_recovered_miss"):
        return True
    if str(ev.get("type") or "").upper() == "MISS":
        return True
    tags = ev.get("tags") or []
    if "FG_MISS" in tags or "MISS" in tags or "FT_MISS" in tags:
        return True
    act_low = str(ev.get("action") or "").lower()
    return "missed" in act_low or act_low.startswith("miss ")


def is_ft_event(ev: Dict[str, Any]) -> bool:
    act_low = str(ev.get("action") or "").lower()
    tags = ev.get("tags") or []
    if "FT" in tags or "FT_MADE" in tags or "FT_MISS" in tags:
        return True
    return ("ft " in act_low or act_low.startswith("ft") or "free throw" in act_low)


def shot_points(ev: Dict[str, Any]) -> int:
    if is_miss_event(ev):
        return 0
    pts = int(ev.get("pts_added") or 0)
    if pts > 0:
        return pts
    act_low = str(ev.get("action") or "").lower()
    tags = ev.get("tags") or []
    if is_ft_event(ev):
        return 1 if "made" in act_low else 0
    if "3pt" in act_low or "3-pt" in act_low or "3PT" in tags:
        if any(k in act_low for k in ("made", "jump", "shot", " splash", "winner", "buzzer")) or "MAKE" in tags:
            return 3
    if any(k in act_low for k in ("2pt", "2-pt", "layup", "dunk", "runner", "jumper", "jump shot", "finger-roll", "game-winner", "putback")):
        return 2
    return 0


def is_fg_make(ev: Dict[str, Any]) -> bool:
    if is_miss_event(ev) or is_ft_event(ev):
        return False
    return shot_points(ev) >= 2


def is_highlight_eligible(ev: Dict[str, Any]) -> bool:
    if is_miss_event(ev):
        return False
    if is_fg_make(ev):
        return True
    act_low = str(ev.get("action") or "").lower()
    return ("charge" in act_low) or ("block" in act_low) or ("steal" in act_low)


def event_period_norm(ev: Dict[str, Any]) -> str:
    p = str(ev.get("period") or ev.get("period_label") or "1st Half").strip()
    pu = p.upper()
    if pu in ("1", "H1", "1ST HALF", "P1"):
        return "1st Half"
    if pu in ("3", "OT", "OVERTIME", "1OT", "2OT"):
        return "Overtime"
    if pu in ("2", "H2", "2ND HALF", "P2"):
        return "2nd Half"
    return p


def event_video_part(ev: Dict[str, Any], cfg: Dict[str, Any]) -> int:
    yt_p2 = str(cfg.get("yt_part2_id") or "").strip()
    if not yt_p2:
        return 1
    if ev.get("yt_part") == 2:
        return 2
    pnorm = event_period_norm(ev)
    return 2 if pnorm != "1st Half" else 1


def discover_local_mp4s(valid_slugs: Optional[set] = None) -> Dict[str, str]:
    """Maps bundle game_slug -> absolute path of local 1080p `.mp4` across workspace and main repo."""
    slug_to_mp4: Dict[str, str] = {}
    roots = [WORKSPACE_ROOT]
    if os.path.isdir(MAIN_REPO_ROOT) and os.path.normcase(MAIN_REPO_ROOT) != os.path.normcase(WORKSPACE_ROOT):
        roots.append(MAIN_REPO_ROOT)

    for root in roots:
        for sub in VIDEO_SUBDIRS:
            dpath = os.path.join(root, sub)
            if not os.path.isdir(dpath):
                continue
            for fn in sorted(os.listdir(dpath)):
                if not fn.lower().endswith(".mp4"):
                    continue
                stem = fn[:-4]
                if stem.endswith("_Reel") or stem.endswith("_Win_Reel"):
                    continue
                if valid_slugs is not None and stem not in valid_slugs:
                    continue
                slug_to_mp4.setdefault(stem, os.path.join(dpath, fn))
    return slug_to_mp4


def load_human_gold_calibrations() -> Dict[str, Dict[str, Any]]:
    """Loads any human Gold timestamp calibrations from feedback.json / training_feedback.json."""
    merged: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for root in (MAIN_REPO_ROOT, WORKSPACE_ROOT):
        for fn in ("feedback.json", "training_feedback.json"):
            p = os.path.join(root, fn)
            if not os.path.isfile(p):
                continue
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    cals = data.get("collab_calibrations") or {}
                    if isinstance(cals, dict):
                        for slug, items in cals.items():
                            if isinstance(items, dict):
                                merged[slug].update(items)
            except Exception:
                pass
    return dict(merged)


def audit_bundle_state(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Computes concise, reproducible sync & monotonicity metrics across all 107 games."""
    games_count = 0
    cu_games_count = 0
    s_inversions_total = 0
    splash_inversions_total = 0
    desync_gt_1_5_total = 0
    desync_gt_8_0_total = 0
    missing_splash_total = 0
    score_mismatch_games = []
    per_game_inversions: Dict[str, Dict[str, int]] = {}

    for slug, g in sorted(bundle.items()):
        if slug in SPECIAL_TOP_KEYS or not isinstance(g, dict) or "events" not in g:
            continue
        games_count += 1
        cfg = g.get("config") or {}
        if cfg.get("is_campbell_franchise") is True:
            cu_games_count += 1

        evs = g.get("events") or []
        s_inv = 0
        sp_inv = 0
        desync_15 = 0
        desync_80 = 0
        miss_sp = 0

        prev_s_by_part: Dict[int, float] = {}
        prev_sp_by_part: Dict[int, float] = {}

        run_cu = 0
        run_opp = 0
        has_score_fields = any(e.get("cu_score") is not None for e in evs)
        bad_score = False

        for e in evs:
            part = event_video_part(e, cfg)
            s_val = float(e.get("s") or 0.0)
            sp_raw = e.get("splash_s")
            if sp_raw is None:
                miss_sp += 1
                sp_val = s_val
            else:
                sp_val = float(sp_raw)
                diff = abs(sp_val - s_val)
                if diff > 1.5001:
                    desync_15 += 1
                if diff > 8.0001:
                    desync_80 += 1

            if part in prev_s_by_part and s_val < prev_s_by_part[part] - 1e-6:
                s_inv += 1
            prev_s_by_part[part] = s_val

            if sp_raw is not None:
                if part in prev_sp_by_part and sp_val < prev_sp_by_part[part] - 1e-6:
                    sp_inv += 1
                prev_sp_by_part[part] = sp_val

            pts_a = int(e.get("pts_added") or 0)
            if pts_a > 0:
                if e.get("is_cu"):
                    run_cu += pts_a
                else:
                    run_opp += pts_a
            if (
                cfg.get("is_campbell_franchise") is True
                and has_score_fields
                and e.get("cu_score") is not None
                and e.get("opp_score") is not None
            ):
                if int(e["cu_score"]) != run_cu or int(e["opp_score"]) != run_opp:
                    bad_score = True

        if cfg.get("is_campbell_franchise") is True:
            f_cu = g.get("final_cu_score")
            f_op = g.get("final_opp_score")
            if f_cu is not None and f_op is not None and (run_cu != int(f_cu) or run_opp != int(f_op)):
                bad_score = True
        if bad_score:
            score_mismatch_games.append(slug)

        s_inversions_total += s_inv
        splash_inversions_total += sp_inv
        desync_gt_1_5_total += desync_15
        desync_gt_8_0_total += desync_80
        missing_splash_total += miss_sp
        if s_inv or sp_inv or desync_15 or miss_sp:
            per_game_inversions[slug] = {
                "s_inversions": s_inv,
                "splash_inversions": sp_inv,
                "desync_gt_1_5": desync_15,
                "desync_gt_8_0": desync_80,
                "missing_splash": miss_sp,
            }

    return {
        "games_count": games_count,
        "cu_franchise_games_count": cu_games_count,
        "s_inversions_total": s_inversions_total,
        "splash_inversions_total": splash_inversions_total,
        "desync_gt_1_5_total": desync_gt_1_5_total,
        "desync_gt_8_0_total": desync_gt_8_0_total,
        "missing_splash_total": missing_splash_total,
        "score_mismatch_games_count": len(score_mismatch_games),
        "score_mismatch_games": score_mismatch_games,
        "games_with_issues": per_game_inversions,
    }


def probe_video_duration(mp4_path: str) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                mp4_path,
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return float(out)
    except Exception:
        return 5400.0


def _rolling_mad_z(arr: np.ndarray, half_win: int = 120) -> np.ndarray:
    """Fast local z-score at 10 Hz (`half_win=120` -> +/- 12s local baseline)."""
    n = len(arr)
    if n == 0:
        return arr
    # Downsample by 10 (1 Hz) to compute smooth local median & MAD rapidly
    step = 10
    coarse = arr[::step]
    m = len(coarse)
    hw = max(3, half_win // step)
    med_c = np.empty(m, dtype=np.float32)
    mad_c = np.empty(m, dtype=np.float32)
    for i in range(m):
        lo = max(0, i - hw)
        hi = min(m, i + hw + 1)
        sl = coarse[lo:hi]
        med = float(np.median(sl))
        mad = float(np.median(np.abs(sl - med))) + 1e-5
        med_c[i] = med
        mad_c[i] = mad
    grid_c = np.arange(m, dtype=np.float32) * step
    grid_f = np.arange(n, dtype=np.float32)
    med_f = np.interp(grid_f, grid_c, med_c)
    mad_f = np.interp(grid_f, grid_c, mad_c)
    z = (arr - med_f) / (1.4826 * mad_f + 1e-5)
    return np.clip(z, -3.0, 12.0).astype(np.float32)


def extract_multiband_audio_10hz(mp4_path: str) -> Dict[str, np.ndarray]:
    """
    Extracts mono 16 kHz PCM from `mp4_path` (~1.2s per full game) and computes
    10 Hz (`0.1s` step) z-scored envelopes:
      - `rim_z`: 500-3200 Hz rim/backboard/net-thud envelope
      - `swish_z`: 2400-5600 Hz net-cord swish / high-freq snap
      - `whistle_z`: 2850-4250 Hz referee whistle envelope
    """
    sr = 16000
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        mp4_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sr),
        "-f",
        "s16le",
        "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if len(pcm) < sr:
        z0 = np.zeros(10, dtype=np.float32)
        return {"rim_z": z0, "swish_z": z0, "whistle_z": z0}

    hop = sr // 10  # 1600 samples = 0.1s
    n_frames = len(pcm) // hop
    trimmed = pcm[: n_frames * hop]

    def _band_rms(lo_hz: float, hi_hz: float) -> np.ndarray:
        sos = butter(3, [lo_hz / (sr * 0.5), hi_hz / (sr * 0.5)], btype="bandpass", output="sos")
        filt = sosfiltfilt(sos, trimmed).astype(np.float32)
        frames = filt.reshape(n_frames, hop)
        rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-10)
        return _rolling_mad_z(rms, half_win=120)

    return {
        "rim_z": _band_rms(500.0, 3200.0),
        "swish_z": _band_rms(2400.0, 5600.0),
        "whistle_z": _band_rms(2850.0, 4250.0),
    }


def extract_coalesced_hoop_motion_10hz(
    mp4_path: str,
    windows: List[Tuple[float, float]],
    vid_dur: float,
) -> Dict[str, np.ndarray]:
    """
    Decodes 4 Hz `320x180` grayscale frames ONLY across coalesced `[lo, hi]` search
    windows (~2-4s per game instead of 60s full decode!) and interpolates onto a
    full-game 10 Hz (`0.1s`) grid:
      - `left_z`: Left hoop/paint zone (`x: 0..34%, y: 10..62%`) motion z-score
      - `right_z`: Right hoop/paint zone (`x: 66..100%, y: 10..62%`) motion z-score
      - `center_z`: Full court action energy (`x: 15..85%, y: 18..82%`)
      - `pan_turn_z`: Horizontal camera-pan direction reversal / surge (`t -> t+1.2s`)
    """
    n_10hz = max(20, int(math.ceil(vid_dur * 10.0)) + 20)
    left_10 = np.zeros(n_10hz, dtype=np.float32)
    right_10 = np.zeros(n_10hz, dtype=np.float32)
    center_10 = np.zeros(n_10hz, dtype=np.float32)
    pan_10 = np.zeros(n_10hz, dtype=np.float32)

    if not windows:
        return {"left_z": left_10, "right_z": right_10, "center_z": center_10, "pan_turn_z": pan_10}

    # Pad and coalesce overlapping windows within 8.0s gap so each seek has clean baseline context
    padded = sorted((max(0.0, lo - 3.0), min(vid_dur, hi + 4.0)) for lo, hi in windows if hi > lo)
    merged: List[List[float]] = []
    for lo, hi in padded:
        if not merged or lo > merged[-1][1] + 8.0:
            merged.append([lo, hi])
        else:
            merged[-1][1] = max(merged[-1][1], hi)

    w_px, h_px = 320, 180
    frame_bytes = w_px * h_px
    fps = 4.0

    for seg_lo, seg_hi in merged:
        dur = seg_hi - seg_lo
        if dur < 1.0:
            continue
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-ss",
            f"{seg_lo:.2f}",
            "-t",
            f"{dur:.2f}",
            "-i",
            mp4_path,
            "-vf",
            f"fps={int(fps)},scale={w_px}:{h_px},format=gray",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        try:
            raw = subprocess.check_output(cmd)
        except Exception:
            continue
        nf = len(raw) // frame_bytes
        if nf < 4:
            continue
        frames = np.frombuffer(raw[: nf * frame_bytes], dtype=np.uint8).reshape(nf, h_px, w_px).astype(np.float32)
        diffs = np.abs(np.diff(frames, axis=0))  # (nf-1, H, W)

        y0, y1 = int(h_px * 0.12), int(h_px * 0.46)
        xl0, xl1 = int(w_px * 0.04), int(w_px * 0.28)
        xr0, xr1 = int(w_px * 0.72), int(w_px * 0.96)

        l_en = diffs[:, y0:y1, xl0:xl1].mean(axis=(1, 2))
        r_en = diffs[:, y0:y1, xr0:xr1].mean(axis=(1, 2))
        c_en = diffs[:, int(h_px * 0.18) : int(h_px * 0.82), int(w_px * 0.15) : int(w_px * 0.85)].mean(axis=(1, 2))

        # Panning-camera compensation (BallerCam): subtract global pan frame-diff so midcourt
        # fast camera pans don't masquerade as hoop motion, and reward half-court camera settle!
        l_local = l_en - 0.82 * c_en
        r_local = r_en - 0.82 * c_en

        # Horizontal column-profile shift proxy for fast camera pan / transition reversal
        col_prof = frames[:, int(h_px * 0.20) : int(h_px * 0.75), :].mean(axis=1)  # (nf, W)
        dx_pos = np.mean(np.abs(col_prof[1:, 4:] - col_prof[:-1, :-4]), axis=1)
        dx_neg = np.mean(np.abs(col_prof[1:, :-4] - col_prof[:-1, 4:]), axis=1)
        pan_vel = dx_neg - dx_pos  # signed horizontal pan proxy
        pan_chg = np.abs(pan_vel - np.roll(pan_vel, 3))
        pan_chg[:3] = 0.0

        def _norm_seg(v: np.ndarray) -> np.ndarray:
            med = float(np.median(v))
            mad = float(np.median(np.abs(v - med))) + 1e-4
            return np.clip((v - med) / (1.4826 * mad), -2.5, 10.0).astype(np.float32)

        lz = _norm_seg(l_local)
        rz = _norm_seg(r_local)
        cz = _norm_seg(c_en)
        pz = _norm_seg(pan_chg)

        t_seg = seg_lo + (np.arange(nf - 1, dtype=np.float32) + 0.5) / fps
        i0 = max(0, int(math.floor(seg_lo * 10.0)))
        i1 = min(n_10hz, int(math.ceil(seg_hi * 10.0)))
        if i1 <= i0:
            continue
        t_grid = np.arange(i0, i1, dtype=np.float32) * 0.1
        left_10[i0:i1] = np.interp(t_grid, t_seg, lz)
        right_10[i0:i1] = np.interp(t_grid, t_seg, rz)
        center_10[i0:i1] = np.interp(t_grid, t_seg, cz)
        pan_10[i0:i1] = np.interp(t_grid, t_seg, pz)

    return {"left_z": left_10, "right_z": right_10, "center_z": center_10, "pan_turn_z": pan_10}


def weighted_isotonic_non_decreasing(values: List[float], weights: List[float]) -> List[float]:
    """Pool-Adjacent-Violators (PAV) exact L2 projection onto `x[0] <= x[1] <= ... <= x[n-1]`."""
    blocks: List[List[float]] = []  # [weighted_sum, total_weight, count]
    for v, w in zip(values, weights):
        blocks.append([float(v) * float(w), float(w), 1])
        while len(blocks) >= 2:
            b_prev = blocks[-2]
            b_curr = blocks[-1]
            if (b_prev[0] / b_prev[1]) > (b_curr[0] / b_curr[1]) + 1e-9:
                b_prev[0] += b_curr[0]
                b_prev[1] += b_curr[1]
                b_prev[2] += b_curr[2]
                blocks.pop()
            else:
                break
    out: List[float] = []
    for ws, wt, cnt in blocks:
        val = ws / wt
        out.extend([val] * int(cnt))
    return out


def _recompute_running_scores_and_idx(events: List[Dict[str, Any]], recompute_scores: bool = True) -> None:
    run_cu = 0
    run_opp = 0
    has_scores = recompute_scores and any(e.get("cu_score") is not None for e in events)
    for idx_num, ev in enumerate(events, start=1):
        ev["idx"] = idx_num
        pts = int(ev.get("pts_added") or 0)
        if pts > 0:
            if ev.get("is_cu"):
                run_cu += pts
            else:
                run_opp += pts
        if has_scores:
            ev["cu_score"] = run_cu
            ev["opp_score"] = run_opp
            ev["score_str"] = f"{run_cu} - {run_opp}"


def structural_prerepair_game(slug: str, entry: Dict[str, Any]) -> Dict[str, int]:
    """
    Idempotent pre-refinement repairs on a single game:
      1. `Misfits2_G3` `+688.0s` unshifted `splash_s` repair (246 events).
      2. Populate missing `splash_s` (e.g. `SB_Eugene41`, `SB_Eugene29`) and synthesize
         monotonic per-period wall-clock seconds when `raw_wall_t` is absent.
      3. Swap adjacent `Timeout (pts=0)` + `Make` or `Block (pts=0)` + `Missed (pts=0)`
         tap-order inversions safely while keeping running scores exact.
      4. Re-bucket Wave-3 `is_cv_recovered_miss` (`pts_added=0`) events against `splash_s`
         (instead of pre-rolled `s`) so missed shots sit chronologically before their rebounds.
    """
    cfg = entry.setdefault("config", {})
    events = entry.get("events") or []
    stats = {
        "misfits_offset_fixed": 0,
        "missing_splash_populated": 0,
        "zero_pt_swaps": 0,
        "cv_misses_reordered": 0,
    }
    if not events:
        return stats

    yt_p2 = str(cfg.get("yt_part2_id") or "").strip()

    # 1. Fix +688.0s `splash_s` shift on Misfits2_G3 (and any single-video game with unshifted splash_s)
    if not yt_p2:
        for ev in events:
            if ev.get("splash_s") is not None and ev.get("s") is not None:
                s_f = float(ev["s"])
                sp_f = float(ev["splash_s"])
                if slug == "2026-11-01_CU_vs_Misfits2_G3" and (s_f - sp_f) > 500.0:
                    ev["splash_s"] = round(sp_f + 688.0, 1)
                    stats["misfits_offset_fixed"] += 1

    # 2. Populate missing `splash_s`
    for ev in events:
        if ev.get("splash_s") is None:
            s_f = float(ev.get("s") or 0.0)
            # On Eugene / YT wall-clock makes where s was pre-rolled ~1.0s before splash
            if cfg.get("has_video") or cfg.get("has_youtube"):
                ev["splash_s"] = round(s_f + 0.8, 1)
            else:
                ev["splash_s"] = round(s_f, 1)
            stats["missing_splash_populated"] += 1

    # 3. Re-position `is_cv_recovered_miss` events using Gold events' `splash_s`
    cv_misses = [e for e in events if e.get("is_cv_recovered_miss")]
    if cv_misses:
        gold_evs = [e for e in events if not e.get("is_cv_recovered_miss")]
        buckets_after: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        old_order_keys = [id(e) for e in events]
        for m_ev in sorted(cv_misses, key=lambda x: float(x.get("splash_s") or x.get("video_s") or x.get("s") or 0.0)):
            m_sp = float(m_ev.get("splash_s") or m_ev.get("video_s") or m_ev.get("s") or 0.0)
            m_ev["splash_s"] = round(m_sp, 1)
            m_per = event_period_norm(m_ev)
            ins_after = -1
            for k_idx, ex_ev in enumerate(gold_evs):
                ex_per = event_period_norm(ex_ev)
                ex_sp = float(ex_ev.get("splash_s") or ex_ev.get("s") or 0.0)
                # Keep within period ordering and place miss BEFORE any Gold event whose splash_s > m_sp
                if ex_per == m_per and ex_sp <= m_sp + 1e-6:
                    ins_after = k_idx
                elif ex_per == "1st Half" and m_per != "1st Half":
                    ins_after = max(ins_after, k_idx)
                elif ex_per == "2nd Half" and m_per == "Overtime":
                    ins_after = max(ins_after, k_idx)
            buckets_after[ins_after].append(m_ev)

        merged: List[Dict[str, Any]] = []
        merged.extend(buckets_after.get(-1, []))
        for k_idx, ex_ev in enumerate(gold_evs):
            merged.append(ex_ev)
            merged.extend(buckets_after.get(k_idx, []))

        new_order_keys = [id(e) for e in merged]
        if new_order_keys != old_order_keys:
            stats["cv_misses_reordered"] += sum(1 for a, b in zip(old_order_keys, new_order_keys) if a != b)
        events = merged
        entry["events"] = events

    # 4. Safe adjacent zero-point `Timeout` / `Block+Miss` tap-order swap
    # Example: Ricecookers_G4 idx=291 Timeout (sp=4253.9, pts=0) logged right after #16 Chris OT go-ahead 2PT (sp=4248.8)
    n = len(events)
    for i in range(n - 1):
        a = events[i]
        b = events[i + 1]
        if event_video_part(a, cfg) != event_video_part(b, cfg):
            continue
        if event_period_norm(a) != event_period_norm(b):
            continue
        sp_a = float(a.get("splash_s") or 0.0)
        sp_b = float(b.get("splash_s") or 0.0)
        act_a = str(a.get("action") or "")
        act_b = str(b.get("action") or "")
        # Timeout tapped right after a bucket, or Missed shot + Block on the exact same shot
        if act_a == "Timeout" and int(a.get("pts_added") or 0) == 0 and sp_a > sp_b + 1.5:
            events[i], events[i + 1] = b, a
            stats["zero_pt_swaps"] += 1
        elif (
            act_a == "Block"
            and is_miss_event(b)
            and int(a.get("pts_added") or 0) == 0
            and int(b.get("pts_added") or 0) == 0
            and abs(sp_a - sp_b) <= 5.0
        ):
            # Place missed shot attempt immediately before/at the block so shot -> block -> rebound reads causally
            events[i], events[i + 1] = b, a
            stats["zero_pt_swaps"] += 1

    # Only recompute cumulative scores on full two-team PBPs (never overwrite gym LED scores on partial-player reels like C7_W1..W4 / Pickup_G1)
    is_partial_reel = slug.startswith("2026-01-") or slug.startswith("2026-02-01_C7_") or slug in MANUAL_FRAME_TAGGED_SLUGS
    _recompute_running_scores_and_idx(events, recompute_scores=(not is_partial_reel))
    return stats


def _infer_event_hoop_side(ev: Dict[str, Any], cfg: Dict[str, Any]) -> Optional[str]:
    hs = str(ev.get("hoop_side") or "").strip().lower()
    if hs in ("left", "right"):
        return hs
    h1_cu = str(cfg.get("cu_h1_hoop") or "").strip().lower()
    if h1_cu not in ("left", "right"):
        return None
    h2_cu = str(cfg.get("cu_h2_hoop") or ("right" if h1_cu == "left" else "left")).strip().lower()
    pnorm = event_period_norm(ev)
    is_cu = bool(ev.get("is_cu"))
    if pnorm == "1st Half":
        return h1_cu if is_cu else ("right" if h1_cu == "left" else "left")
    return h2_cu if is_cu else ("right" if h2_cu == "left" else "left")


def _extract_event_wall_sec(ev: Dict[str, Any]) -> Optional[float]:
    if ev.get("led_flip_s") is not None:
        return float(ev["led_flip_s"])
    if ev.get("raw_wall_t") is not None:
        return float(ev["raw_wall_t"])
    wc = parse_wall_clock_to_sec(ev.get("wall_clock"))
    return wc


def _is_led_flip_game(events: List[Dict[str, Any]]) -> bool:
    led_cnt = sum(
        1
        for e in events
        if not e.get("is_cv_recovered_miss")
        and (
            e.get("led_flip_s") is not None
            or str(e.get("wall_clock") or "").startswith("LED@")
            or str(e.get("game_clock") or "").startswith("LED")
        )
    )
    non_cv = max(1, sum(1 for e in events if not e.get("is_cv_recovered_miss")))
    return (led_cnt / non_cv) >= 0.5


def refine_single_mp4_game(
    slug: str,
    entry: Dict[str, Any],
    mp4_path: str,
    human_cals: Dict[str, Any],
    cached_game_map: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Refines `splash_s` across a local 1080p `.mp4` game using:
      - Cached deterministic `.mp4` refinements when `cached_game_map` is supplied & matches event signature, OR
      - Live 16 kHz multi-band audio + coalesced 4 Hz hoop-zone optical flow inside causal possession & wall-clock bounds.
    """
    events = entry.get("events") or []
    cfg = entry.get("config") or {}
    if not events or slug in MANUAL_FRAME_TAGGED_SLUGS:
        return {"slug": slug, "refined_events_count": 0, "flagged_count": 0, "cache_used": False, "changes": []}

    # Build stable event signature for cache lookup
    def _ev_cache_key(i: int, ev: Dict[str, Any]) -> str:
        sid = ev.get("statlog_id")
        act = str(ev.get("action") or "")
        pl = str(ev.get("player") or "")
        per = event_period_norm(ev)
        pts = int(ev.get("pts_added") or 0)
        return f"{i}|{sid}|{per}|{pl}|{act}|{pts}"

    if cached_game_map:
        applied = 0
        changes = []
        all_hit = True
        for i, ev in enumerate(events):
            k = _ev_cache_key(i, ev)
            if k not in cached_game_map:
                all_hit = False
                break
        if all_hit:
            for i, ev in enumerate(events):
                k = _ev_cache_key(i, ev)
                old_sp = float(ev.get("splash_s") or ev.get("s") or 0.0)
                new_sp = round(float(cached_game_map[k]), 1)
                if abs(new_sp - old_sp) >= 0.15:
                    applied += 1
                    changes.append({
                        "idx": ev.get("idx", i + 1),
                        "player": ev.get("player"),
                        "action": ev.get("action"),
                        "old_splash_s": round(old_sp, 1),
                        "new_splash_s": new_sp,
                    })
                ev["splash_s"] = new_sp
            return {
                "slug": slug,
                "refined_events_count": applied,
                "flagged_count": applied,
                "cache_used": True,
                "changes": changes,
                "cache_map": cached_game_map,
            }

    vid_dur = probe_video_duration(mp4_path)
    is_led = _is_led_flip_game(events)

    # Identify curated Top-5 / crunch-time protected anchors (unless causally inverted or LED-violating!)
    top5_sigs = set()
    for t_ev in (entry.get("top5_team_events") or []):
        if isinstance(t_ev, dict):
            t_sp = t_ev.get("splash_s") if t_ev.get("splash_s") is not None else t_ev.get("s")
            if slug == "2026-11-01_CU_vs_Misfits2_G3" and t_sp is not None and float(t_sp) < 600 and float(t_ev.get("s") or 0) > 600:
                t_sp = float(t_sp) + 688.0
            top5_sigs.add((
                str(t_ev.get("player") or ""),
                str(t_ev.get("action") or ""),
                event_period_norm(t_ev),
                round(float(t_sp or 0.0), 1),
            ))

    n = len(events)
    wall_t: List[Optional[float]] = [_extract_event_wall_sec(ev) for ev in events]
    cur_sp: List[float] = [round(float(ev.get("splash_s") or ev.get("s") or 0.0), 1) for ev in events]

    # Unwrap midnight / 12h wall-clock rollovers if wall_clock was used
    for i in range(1, n):
        if wall_t[i] is not None and wall_t[i - 1] is not None and event_period_norm(events[i]) == event_period_norm(events[i - 1]):
            if wall_t[i] < wall_t[i - 1] - 1800.0:
                wall_t[i] = float(wall_t[i]) + 43200.0

    # Compute per-period smooth wall_pred(i) = wall_t(i) + local_median_offset(i)
    # Note: on live iPad games (e.g. Ricecookers_G4), `raw_wall_t` on MAKEs had a ~2s pre-roll
    # relative to Rebounds/Fouls, so compute rolling offset separately for MAKEs vs other plays!
    wall_pred: List[Optional[float]] = [None] * n
    tap_ceil: List[Optional[float]] = [None] * n

    by_per: Dict[str, List[int]] = defaultdict(list)
    for i, ev in enumerate(events):
        if not ev.get("is_cv_recovered_miss") and wall_t[i] is not None:
            by_per[event_period_norm(ev)].append(i)

    for per_name, idxs in by_per.items():
        if not idxs:
            continue
        raw_offs = np.array([cur_sp[i] - float(wall_t[i]) for i in idxs], dtype=np.float64)
        global_med = float(np.median(raw_offs))
        inlier_mask = np.abs(raw_offs - global_med) <= 25.0
        clean_offs = np.where(inlier_mask, raw_offs, global_med)
        p75_off = float(np.percentile(clean_offs, 75))

        make_sub_pos = [p for p, ev_i in enumerate(idxs) if is_fg_make(events[ev_i]) and inlier_mask[p]]
        make_med_delta = 0.0
        if len(make_sub_pos) >= 4:
            make_offs = np.array([cur_sp[idxs[p]] - float(wall_t[idxs[p]]) for p in make_sub_pos], dtype=np.float64)
            non_make_offs = np.array(
                [cur_sp[idxs[p]] - float(wall_t[idxs[p]]) for p in range(len(idxs)) if not is_fg_make(events[idxs[p]]) and inlier_mask[p]],
                dtype=np.float64,
            )
            if len(non_make_offs) >= 4:
                # Use p70 of make_offs so early-snapped make outliers (e.g. G4) don't drag down true make lag (~+2.4s)
                make_med_delta = float(np.clip(np.percentile(make_offs, 70) - np.median(non_make_offs), -1.0, 3.0))

        m = len(idxs)
        for pos, ev_i in enumerate(idxs):
            if is_led:
                wall_pred[ev_i] = float(wall_t[ev_i]) - 2.6
                tap_ceil[ev_i] = float(wall_t[ev_i]) - 1.3
            else:
                lo = max(0, pos - 6)
                hi = min(m, pos + 7)
                loc_med = float(np.median(clean_offs[lo:hi]))
                if is_fg_make(events[ev_i]) and make_med_delta > 0.4:
                    loc_med += make_med_delta
                wall_pred[ev_i] = float(wall_t[ev_i]) + loc_med
                clk_s = parse_clock_sec(events[ev_i].get("game_clock"))
                is_overrun = (
                    bool(events[ev_i].get("is_zero_overrun"))
                    or (clk_s is not None and clk_s <= 2.0)
                    or per_name == "Overtime"
                    or any(
                        kw in str(events[ev_i].get("desc") or "").lower()
                        for kw in ("buzzer", "game-winner", "at the horn", "overtime")
                    )
                )
                if not is_overrun:
                    tap_ceil[ev_i] = float(wall_t[ev_i]) + max(loc_med + 3.2, p75_off + 3.6)

    # Pass 0: Repair gross non-highlight anchor outliers (>5.0s off wall_pred) and clamp
    # late-tapped non-highlights (`Miss`/`Rebound`/`Turnover`) that sit after a valid highlight
    # (e.g. G4 idx=285 Dylan Missed sp=4199.7 before idx=286 #16 Chris OT Block sp=4197.0; WTN_G2 idx=125 Rebound sp=3275).
    working_sp = list(cur_sp)
    for i, ev in enumerate(events):
        if ev.get("is_cv_recovered_miss"):
            continue
        pkey = str(ev.get("play_key") or ev.get("orig_s") or ev.get("s") or "")
        if pkey in human_cals and isinstance(human_cals[pkey], dict) and human_cals[pkey].get("s") is not None:
            working_sp[i] = round(float(human_cals[pkey]["s"]), 1)
            continue
        wp = wall_pred[i]
        if wp is None:
            continue
        if not is_highlight_eligible(ev) and abs(working_sp[i] - wp) > 5.0:
            # Only snap non-highlight anchor outliers when they actually invert causality with a neighbor
            # (fixes WTN_G2 idx=125 Rebound sp=3275 while preserving non-inverted PimpsDown idx=1 FT sp=271.5)
            has_nbr_inv = False
            for nb in range(max(0, i - 2), min(n, i + 4)):
                if nb == i or events[nb].get("is_cv_recovered_miss"):
                    continue
                if event_period_norm(events[nb]) != event_period_norm(ev):
                    continue
                if (nb < i and working_sp[i] < working_sp[nb] - 0.2) or (nb > i and working_sp[i] > working_sp[nb] + 0.2):
                    has_nbr_inv = True
                    break
            if has_nbr_inv:
                working_sp[i] = round(wp, 1)

    for i in range(n - 1):
        ev_a = events[i]
        ev_b = events[i + 1]
        if ev_a.get("is_cv_recovered_miss") or ev_b.get("is_cv_recovered_miss"):
            continue
        if event_period_norm(ev_a) != event_period_norm(ev_b):
            continue
        if not is_highlight_eligible(ev_a) and is_highlight_eligible(ev_b) and working_sp[i] > working_sp[i + 1] - 0.1:
            wp_b = wall_pred[i + 1]
            # Only pull non-highlight `a` back if `b` itself is not a huge backward snap (like G4 idx=16 451.5 vs rw 466.5!)
            if wp_b is None or working_sp[i + 1] >= wp_b - 3.5 or event_period_norm(ev_b) == "Overtime":
                working_sp[i] = round(working_sp[i + 1] - 0.2, 1)

    # Determine which events are protected curated gold anchors vs flagged for refinement
    is_protected = [False] * n
    is_flagged = [False] * n
    was_missing_sp = (slug in ("2026-09-20_SB_vs_Mustangs_Eugene41", "2026-10-18_SB_vs_Tandoori_Eugene29"))

    for i, ev in enumerate(events):
        if ev.get("is_cv_recovered_miss"):
            continue
        sig = (str(ev.get("player") or ""), str(ev.get("action") or ""), event_period_norm(ev), cur_sp[i])
        desc_low = str(ev.get("desc") or "").lower()
        clk_s = parse_clock_sec(ev.get("game_clock"))
        crunch_gold = (
            sig in top5_sigs
            or "game-winner" in desc_low
            or "buzzer" in desc_low
            or (event_period_norm(ev) == "Overtime" and is_highlight_eligible(ev))
            or (event_period_norm(ev) == "2nd Half" and clk_s is not None and clk_s <= 120.0 and is_highlight_eligible(ev))
        )

        # If prev is a Block/Steal whose timestamp is inverted past a valid MAKE `ev`, blame the Block/Steal, NOT the MAKE!
        prev_is_inverted_def = (
            i > 0
            and is_fg_make(ev)
            and events[i - 1].get("action") in ("Block", "Steal")
            and working_sp[i - 1] > working_sp[i] - 0.5
            and (wall_pred[i] is None or abs(working_sp[i] - float(wall_pred[i])) <= 3.5)
        )

        inv_prev = (
            i > 0
            and not prev_is_inverted_def
            and not events[i - 1].get("is_cv_recovered_miss")
            and event_period_norm(events[i - 1]) == event_period_norm(ev)
            and working_sp[i] < working_sp[i - 1] - 0.2
        )
        inv_next = False
        for k in range(i + 1, min(n, i + 5)):
            if events[k].get("is_cv_recovered_miss"):
                continue
            if event_period_norm(events[k]) != event_period_norm(ev):
                break
            if working_sp[i] > working_sp[k] + 0.4 and (
                wall_pred[k] is None or abs(working_sp[k] - float(wall_pred[k])) <= 4.5
            ):
                inv_next = True
                break
        led_bad = bool(is_led and wall_t[i] is not None and (working_sp[i] > float(wall_t[i]) - 1.2 or working_sp[i] < float(wall_t[i]) - 5.2))
        wp = wall_pred[i]
        wall_bad = bool(wp is not None and abs(working_sp[i] - wp) > 3.2)

        # Check fast-transition violation after defensive rebound / opponent make
        dreb_bad = False
        if is_fg_make(ev) and i > 0:
            prev = events[i - 1]
            if event_period_norm(prev) == event_period_norm(ev):
                if prev.get("action") == "Rebound" and prev.get("is_cu") == ev.get("is_cu"):
                    is_oreb = (
                        i >= 2
                        and is_miss_event(events[i - 2])
                        and events[i - 2].get("is_cu") == ev.get("is_cu")
                        and (working_sp[i - 1] - working_sp[i - 2]) <= 4.5
                    )
                    min_gap = 0.9 if is_oreb else 3.4
                    if working_sp[i] < working_sp[i - 1] + min_gap:
                        dreb_bad = True
                    if not is_oreb and wp is not None and (wp - working_sp[i]) > 2.2 and (working_sp[i] - working_sp[i - 1]) < 7.0:
                        dreb_bad = True
                elif is_fg_make(prev) and prev.get("is_cu") != ev.get("is_cu"):
                    if working_sp[i] < working_sp[i - 1] + 3.8:
                        dreb_bad = True
                    elif wp is not None and (wp - working_sp[i]) > 2.5:
                        dreb_bad = True

        if sig in top5_sigs and not (inv_prev or inv_next or led_bad):
            is_protected[i] = True
        elif crunch_gold and not (inv_prev or inv_next or led_bad or dreb_bad):
            if not (wp is not None and abs(working_sp[i] - wp) > 9.5 and clk_s not in (0.0, None) and event_period_norm(ev) != "Overtime"):
                is_protected[i] = True

        if (inv_prev or inv_next or led_bad or wall_bad or dreb_bad or (was_missing_sp and is_highlight_eligible(ev))) and not is_protected[i]:
            is_flagged[i] = True

    # Build causal search windows `[search_lo, search_hi]` across all highlight & flagged plays
    search_windows: Dict[int, Tuple[float, float, float, bool]] = {}
    for i, ev in enumerate(events):
        if ev.get("is_cv_recovered_miss"):
            continue
        pkey = str(ev.get("play_key") or ev.get("orig_s") or ev.get("s") or "")
        if pkey in human_cals:
            continue
        if not (is_flagged[i] or is_highlight_eligible(ev)):
            continue
        if is_protected[i]:
            continue

        wp = wall_pred[i]
        base_c = wp if (is_flagged[i] and wp is not None) else working_sp[i]

        if is_led and wall_t[i] is not None:
            lo = float(wall_t[i]) - 4.6
            hi = float(wall_t[i]) - 1.4
            prior_c = float(wall_t[i]) - 2.6
        elif is_flagged[i]:
            lo = base_c - 3.6
            hi = base_c + 3.8
            if tap_ceil[i] is not None:
                hi = min(hi, float(tap_ceil[i]), base_c + 3.6)
            prior_c = base_c + (1.4 if (not is_led and is_fg_make(ev)) else 0.0)
        else:
            lo = working_sp[i] - 1.0
            hi = working_sp[i] + 1.0
            prior_c = working_sp[i]

        # Causal lower bound from preceding play in same period
        if i > 0 and event_period_norm(events[i - 1]) == event_period_norm(ev):
            prev = events[i - 1]
            prev_t = working_sp[i - 1]
            if is_flagged[i - 1] and wall_pred[i - 1] is not None:
                prev_t = float(wall_pred[i - 1])
            if is_fg_make(ev):
                if prev.get("action") == "Rebound" and prev.get("is_cu") == ev.get("is_cu"):
                    is_oreb = (
                        i >= 2
                        and is_miss_event(events[i - 2])
                        and events[i - 2].get("is_cu") == ev.get("is_cu")
                        and (prev_t - working_sp[i - 2]) <= 4.5
                    )
                    if is_oreb:
                        lo = max(lo, prev_t + 0.9)
                    elif wp is not None and (wp - prev_t) >= 6.5:
                        lo = max(lo, prev_t + (7.5 if ev.get("assist_player") else 5.6))
                    else:
                        lo = max(lo, prev_t + 4.2)
                elif prev.get("action") in ("Steal", "Block") and prev.get("is_cu") == ev.get("is_cu"):
                    lo = max(lo, prev_t + 1.5)
                elif is_fg_make(prev) and prev.get("is_cu") != ev.get("is_cu"):
                    lo = max(lo, prev_t + 4.5)
                else:
                    lo = max(lo, prev_t + 0.3)
            else:
                lo = max(lo, prev_t + 0.2)

        # Causal upper bound from next play in same period
        for j in range(i + 1, min(n, i + 4)):
            nxt = events[j]
            if event_period_norm(nxt) != event_period_norm(ev):
                break
            if nxt.get("is_cv_recovered_miss"):
                continue
            nxt_ref: Optional[float] = None
            if is_protected[j] or not is_flagged[j]:
                nxt_ref = working_sp[j]
            elif wall_pred[j] is not None:
                nxt_ref = float(wall_pred[j])
            if nxt_ref is not None:
                if nxt.get("action") == "Foul" or is_ft_event(nxt):
                    pad = 2.0 if is_ft_event(nxt) else 0.3
                    if nxt_ref - pad >= lo - 0.5:
                        hi = min(hi, nxt_ref - pad)
                elif j == i + 1:
                    if ev.get("action") in ("Block", "Steal") and is_fg_make(nxt) and nxt.get("is_cu") == ev.get("is_cu"):
                        min_after = 1.6
                    elif ev.get("action") == "Rebound" and is_fg_make(nxt) and nxt.get("is_cu") == ev.get("is_cu"):
                        min_after = 3.5
                    else:
                        min_after = 0.4
                    if nxt_ref - min_after >= lo - 0.5:
                        hi = min(hi, nxt_ref - min_after)
                break

        lo = max(1.0, min(vid_dur - 1.5, lo))
        hi = max(lo + 0.4, min(vid_dur - 0.5, hi))
        search_windows[i] = (lo, hi, prior_c, is_flagged[i])

    # Extract 16 kHz multi-band audio + coalesced 4 Hz pan-compensated hoop-zone motion on flagged windows
    coalesce_list = [(w[0], w[1]) for w in search_windows.values() if w[3]]
    if coalesce_list:
        audio_feats = extract_multiband_audio_10hz(mp4_path)
        motion_feats = extract_coalesced_hoop_motion_10hz(mp4_path, coalesce_list, vid_dur)
    else:
        z_empty = np.zeros(20, dtype=np.float32)
        audio_feats = {"rim_z": z_empty, "swish_z": z_empty, "whistle_z": z_empty}
        motion_feats = {"left_z": z_empty, "right_z": z_empty, "center_z": z_empty, "pan_turn_z": z_empty}

    rim_z = audio_feats["rim_z"]
    swish_z = audio_feats["swish_z"]
    whistle_z = audio_feats["whistle_z"]
    left_z = motion_feats["left_z"]
    right_z = motion_feats["right_z"]
    center_z = motion_feats["center_z"]
    pan_turn_z = motion_feats["pan_turn_z"]
    max_idx_10 = min(len(rim_z), len(left_z)) - 1

    # Detect And-1 candidates ahead of time so referee whistle at `[t + 0.2s, t + 1.3s]` locks And-1 finishes pinpoint!
    is_and1_cand = [False] * n
    for i, ev in enumerate(events):
        if is_fg_make(ev):
            pl_i = str(ev.get("player") or "").strip()
            for j in range(i + 1, min(n, i + 4)):
                nxt = events[j]
                if event_period_norm(nxt) != event_period_norm(ev):
                    break
                if is_fg_make(nxt) or nxt.get("action") in ("Steal", "Turnover"):
                    break
                if (nxt.get("action") == "Foul" and nxt.get("is_cu") != ev.get("is_cu")) or (
                    is_ft_event(nxt) and pl_i and str(nxt.get("player") or "").strip() == pl_i
                ):
                    is_and1_cand[i] = True
                    break

    def _score_candidate_10hz(ev_idx: int, ev: Dict[str, Any], idx10: int, prior_c: float, flagged: bool) -> float:
        idx10 = max(0, min(max_idx_10, idx10))
        t = idx10 * 0.1
        act_low = str(ev.get("action") or "").lower()
        hside = _infer_event_hoop_side(ev, cfg)
        if hside == "left":
            hoop_v = float(left_z[idx10])
        elif hside == "right":
            hoop_v = float(right_z[idx10])
        else:
            hoop_v = max(float(left_z[idx10]), float(right_z[idx10]))

        hoop_pos = max(-0.25, hoop_v)
        # Camera-settle physics: on BallerCam, active midcourt camera pan (`center_z > -0.15`) cannot be
        # a half-court rim splash, whereas settled half-court framing (`center_z < -0.3`) strongly confirms it!
        cz_val = float(center_z[idx10])
        if cz_val > -0.15:
            cam_settle = float(np.clip(-2.0 * (cz_val + 0.15), -3.5, 0.0))
        else:
            cam_settle = float(np.clip(-0.85 * cz_val, 0.0, 1.2))
        rim_v = float(rim_z[idx10])
        sw_v = float(swish_z[min(max_idx_10, idx10 + 1)])
        pan_v = float(pan_turn_z[min(max_idx_10, idx10 + 10)])  # pan reversal ~1.0s after splash
        wh_after_slice = whistle_z[min(max_idx_10, idx10 + 4) : min(max_idx_10 + 1, idx10 + 13)]
        wh_after = float(np.max(wh_after_slice)) if len(wh_after_slice) else 0.0
        # Whistle ONSET: reward splash 0.4..1.2s BEFORE whistle starts (never sitting on top of the whistle!)
        wh_onset = max(0.0, wh_after - 0.85 * max(0.0, float(whistle_z[idx10])) - 1.5)

        if "charge" in act_low:
            sig = 0.35 * hoop_pos + 0.30 * cam_settle + 0.80 * wh_onset + 0.25 * rim_v
        elif "steal" in act_low:
            sig = 0.35 * float(center_z[idx10]) + 0.50 * pan_v + 0.25 * sw_v + 0.15 * rim_v
        elif "block" in act_low:
            sig = 0.55 * hoop_pos + 0.45 * cam_settle + 0.45 * rim_v + 0.25 * sw_v + 0.20 * wh_onset
        else:
            wh_w = 0.55 if is_and1_cand[ev_idx] else 0.06
            sig = 0.45 * hoop_pos + 0.65 * cam_settle + 0.52 * rim_v + 0.30 * sw_v + 0.36 * pan_v + wh_w * wh_onset

        sigma = 2.4 if flagged else 0.75
        prior_pen = -0.5 * ((t - prior_c) / sigma) ** 2
        return sig + prior_pen

    changes = []
    refined_cnt = 0
    for i in sorted(search_windows.keys()):
        ev = events[i]
        lo, hi, prior_c, flagged = search_windows[i]
        if not flagged:
            # Keep already causally-valid, wall-consistent VLM/Gold splashes intact (zero drift!)
            continue
        # Update lower bound dynamically if i-1 was just refined in this pass
        if i > 0 and event_period_norm(events[i - 1]) == event_period_norm(ev) and not events[i - 1].get("is_cv_recovered_miss"):
            prev = events[i - 1]
            prev_t = working_sp[i - 1]
            wp = wall_pred[i]
            if is_fg_make(ev) and prev.get("action") == "Rebound" and prev.get("is_cu") == ev.get("is_cu"):
                is_oreb = (
                    i >= 2
                    and is_miss_event(events[i - 2])
                    and events[i - 2].get("is_cu") == ev.get("is_cu")
                    and (prev_t - working_sp[i - 2]) <= 4.5
                )
                if is_oreb:
                    lo = max(lo, prev_t + 0.9)
                elif wp is not None and (wp - prev_t) >= 6.5:
                    lo = max(lo, prev_t + (7.5 if ev.get("assist_player") else 5.6))
                else:
                    lo = max(lo, prev_t + 4.2)
            elif is_fg_make(ev) and prev.get("action") in ("Steal", "Block") and prev.get("is_cu") == ev.get("is_cu"):
                lo = max(lo, prev_t + 1.6)
            else:
                lo = max(lo, prev_t + 0.2)
            hi = max(lo + 0.3, hi)

        k_lo = max(0, min(max_idx_10, int(round(lo * 10.0))))
        k_hi = max(k_lo, min(max_idx_10, int(round(hi * 10.0))))

        best_k = int(round(max(lo, min(hi, prior_c)) * 10.0))
        best_sc = -1e9
        for k in range(k_lo, k_hi + 1):
            sc = _score_candidate_10hz(i, ev, k, prior_c, flagged)
            if sc > best_sc:
                best_sc = sc
                best_k = k

        cand_sp = round(best_k * 0.1, 1)
        old_sp = cur_sp[i]

        working_sp[i] = cand_sp
        if abs(cand_sp - old_sp) >= 0.2:
            refined_cnt += 1
            changes.append({
                "idx": ev.get("idx", i + 1),
                "player": ev.get("player"),
                "action": ev.get("action"),
                "flagged": flagged,
                "old_splash_s": old_sp,
                "new_splash_s": cand_sp,
                "window": [round(lo, 1), round(hi, 1)],
            })

    # Write refined `working_sp` back onto events and build deterministic cache map
    cache_map: Dict[str, float] = {}
    for i, ev in enumerate(events):
        ev["splash_s"] = round(working_sp[i], 1)
        cache_map[_ev_cache_key(i, ev)] = ev["splash_s"]

    return {
        "slug": slug,
        "refined_events_count": refined_cnt,
        "flagged_count": int(sum(is_flagged)),
        "cache_used": False,
        "changes": changes,
        "cache_map": cache_map,
    }


def enforce_monotonicity_and_tight_s(slug: str, entry: Dict[str, Any], is_local_mp4: bool) -> int:
    """
    Enforces strict within-video-part (`yt_part2_id` aware) causal monotonicity on BOTH
    `splash_s` (via anchor-weighted PAV isotonic projection) and `s`, guaranteeing:
      - `0` backward `splash_s` or `s` inversions within any video part
      - `0.0 <= abs(splash_s - s) <= 1.5s` across ALL events in ALL 107 games.
    Returns count of events adjusted during monotonic projection.
    """
    cfg = entry.get("config") or {}
    events = entry.get("events") or []
    if not events:
        return 0

    has_vid = bool(cfg.get("has_video") or cfg.get("has_youtube") or is_local_mp4)
    is_paper_only = not has_vid

    by_part: Dict[int, List[int]] = defaultdict(list)
    for i, ev in enumerate(events):
        part = event_video_part(ev, cfg)
        if part == 2:
            ev["yt_part"] = 2
        elif "yt_part" in ev and not cfg.get("yt_part2_id"):
            ev.pop("yt_part", None)
        by_part[part].append(i)

    adjusted = 0
    for part, idxs in by_part.items():
        if is_paper_only:
            # Paper scorebook games: enforce monotonic integer `s` and exact `splash_s = float(s)`
            last_s = 0
            for i in idxs:
                ev = events[i]
                old_s = int(round(float(ev.get("s") or 0)))
                new_s = max(last_s, old_s)
                if new_s != old_s:
                    ev.setdefault("orig_s", old_s)
                    adjusted += 1
                ev["s"] = new_s
                ev["splash_s"] = round(float(new_s), 1)
                last_s = new_s
            continue

        vals = [float(events[i].get("splash_s") if events[i].get("splash_s") is not None else (events[i].get("s") or 0.0)) for i in idxs]
        weights: List[float] = []
        for i in idxs:
            ev = events[i]
            if ev.get("is_cv_recovered_miss"):
                weights.append(0.5)
            elif is_highlight_eligible(ev):
                # High weight so late rebounds/fouls/turnovers pull back instead of pushing highlights!
                weights.append(80.0)
            else:
                weights.append(1.5)

        mono_vals = weighted_isotonic_non_decreasing(vals, weights)
        last_sp = 0.0
        for i, mv in zip(idxs, mono_vals):
            ev = events[i]
            sp_r = max(last_sp, round(mv, 1))
            old_sp = float(ev.get("splash_s") or 0.0)
            if abs(sp_r - old_sp) >= 0.1:
                adjusted += 1
            ev["splash_s"] = sp_r
            last_sp = sp_r

            old_s = int(round(float(ev.get("s") or 0.0)))
            if slug in MANUAL_FRAME_TAGGED_SLUGS:
                new_s = max(0, int(round(sp_r)))
            else:
                # `floor(sp_r - 0.3)` is strictly non-decreasing whenever `sp_r` is non-decreasing,
                # and guarantees `0.3 <= splash_s - s <= 1.2` (<= 1.5s ALWAYS)!
                new_s = max(0, int(math.floor(sp_r - 0.3 + 1e-9)))
            if new_s != old_s:
                ev.setdefault("orig_s", old_s)
            ev["s"] = new_s
            # Keep `t` in MM:SS video time synced to `s` on video/YT games
            t_cur = str(ev.get("t") or "")
            if not t_cur or re.match(r"^\d{1,3}:\d{2}$", t_cur):
                ev["t"] = fmt_mmss(new_s)

    return adjusted


def score_and_rank_game_highlights(slug: str, entry: Dict[str, Any]) -> Dict[str, Any]:
    """
    Computes `is_and1`, optional `reel_end_s`, and strictly player-neutral (`D1-D5`:
    ZERO player-name or jersey bias) `highlight_score` across all events in `entry`,
    then populates `cu_highlight_events` (up to 15) and `top5_team_events` (up to 5).
    """
    cfg = entry.get("config") or {}
    events = entry.get("events") or []
    n = len(events)
    if n == 0:
        entry["cu_highlight_events"] = []
        entry["top5_team_events"] = []
        return {"top_count": 0, "top5_count": 0}

    pbp_regime = str(cfg.get("pbp_regime") or "")
    is_bulk_regime_d = (
        pbp_regime == "REGIME_D_ZERO_CLOCK_BULK"
        or all(str(e.get("collab_status") or "") in ("paper_scorebook", "needs_video_sync") for e in events[: min(8, n)])
    )

    # Pre-compute pre-play running score (`prev_cu`, `prev_opp`) and identify final winning FG
    prev_scores: List[Tuple[int, int]] = []
    rcu, ropp = 0, 0
    last_fg_make_idx = -1
    for i, ev in enumerate(events):
        prev_scores.append((rcu, ropp))
        pts = int(ev.get("pts_added") or 0)
        if is_fg_make(ev):
            last_fg_make_idx = i
        if pts > 0:
            if ev.get("is_cu"):
                rcu += pts
            else:
                ropp += pts

    # Step 1: Detect `is_and1` and `reel_end_s`
    fastbreak_target_idxs = set()
    for i, ev in enumerate(events):
        ev.pop("reel_end_s", None)
        act_low = str(ev.get("action") or "").lower()
        desc_low = str(ev.get("desc") or "").lower()
        sp_i = float(ev.get("splash_s") or ev.get("s") or 0.0)
        part_i = event_video_part(ev, cfg)
        per_i = event_period_norm(ev)

        # `is_and1` check on made field goals
        and1 = False
        if is_fg_make(ev):
            if "and-1" in act_low or "and-one" in act_low or "and-1" in desc_low or "and-one" in desc_low or "and 1" in desc_low:
                and1 = True
            elif not is_bulk_regime_d:
                clk_i = parse_clock_sec(ev.get("game_clock"))
                pl_i = str(ev.get("player") or "").strip()
                # Scan next 1..4 events before any other FG attempt or turnover
                ft_by_same_player = 0
                foul_soon = False
                for j in range(i + 1, min(n, i + 5)):
                    nxt = events[j]
                    if event_period_norm(nxt) != per_i or event_video_part(nxt, cfg) != part_i:
                        break
                    if is_fg_make(nxt) or (is_miss_event(nxt) and not is_ft_event(nxt)) or nxt.get("action") in ("Steal", "Turnover"):
                        break
                    sp_j = float(nxt.get("splash_s") or nxt.get("s") or 0.0)
                    dt_vid = sp_j - sp_i
                    clk_j = parse_clock_sec(nxt.get("game_clock"))
                    dt_clk = abs(clk_i - clk_j) if (clk_i is not None and clk_j is not None) else None

                    if nxt.get("action") == "Foul" and nxt.get("is_cu") != ev.get("is_cu"):
                        if dt_vid <= 6.5 or (dt_clk is not None and dt_clk <= 3.0):
                            foul_soon = True
                    if is_ft_event(nxt) and pl_i and str(nxt.get("player") or "").strip() == pl_i:
                        if (dt_clk is not None and dt_clk <= 3.0) or dt_vid <= 26.0:
                            ft_by_same_player += 1

                # A 1-shot FT trip by the scorer right after their own bucket (or opponent foul within <=6s) is an And-1!
                if foul_soon or ft_by_same_player == 1:
                    and1 = True

        ev["is_and1"] = bool(and1)

        # `reel_end_s` when a Steal or Block is followed within <= 8.0s by a same-team fast-break MAKE
        if ("steal" in act_low or "block" in act_low) and not is_miss_event(ev):
            for j in range(i + 1, min(n, i + 5)):
                nxt = events[j]
                if event_video_part(nxt, cfg) != part_i or event_period_norm(nxt) != per_i:
                    break
                sp_j = float(nxt.get("splash_s") or nxt.get("s") or 0.0)
                dt_vid = sp_j - sp_i
                if dt_vid > 8.0:
                    break
                if is_fg_make(nxt) and nxt.get("is_cu") == ev.get("is_cu") and dt_vid >= 0.0:
                    ev["reel_end_s"] = round(sp_j + 3.0, 1)
                    fastbreak_target_idxs.add((i, j))
                    break
                if is_fg_make(nxt) and nxt.get("is_cu") != ev.get("is_cu"):
                    break

    # Map fast-break finish target -> preceding steal/block index
    fb_finish_to_def: Dict[int, int] = {j: i for (i, j) in fastbreak_target_idxs}

    # Step 2: Objective Basketball Excitement Score (`D1-D5`: strictly ZERO player/jersey inputs!)
    for i, ev in enumerate(events):
        if not is_highlight_eligible(ev):
            ev["highlight_score"] = 0.0
            continue

        pts = shot_points(ev)
        act_low = str(ev.get("action") or "").lower()
        desc_low = str(ev.get("desc") or "").lower()
        per = event_period_norm(ev)
        is_ot = (per == "Overtime")
        is_h2 = (per == "2nd Half")
        clk_s = None if is_bulk_regime_d else parse_clock_sec(ev.get("game_clock"))
        has_ast = bool(ev.get("assist_player")) or ("AST" in (ev.get("tags") or []))
        and1 = bool(ev.get("is_and1"))

        pcu, popp = prev_scores[i]
        team_prev = pcu if ev.get("is_cu") else popp
        opp_prev = popp if ev.get("is_cu") else pcu
        margin_before = team_prev - opp_prev
        margin_after = (team_prev + pts) - opp_prev
        ties_or_flips = (pts >= 2) and (margin_before <= 0) and (margin_after >= 0)

        is_walkoff_kw = ("game-winner" in desc_low or "game winner" in desc_low or "walk-off" in desc_low or "game-winner" in act_low)
        is_buzzer_kw = ("buzzer" in desc_low or "at the horn" in desc_low or "buzzer" in act_low)
        is_dunk_kw = ("dunk" in desc_low or "dunk" in act_low or "above-the-rim" in desc_low)

        score = 20.0
        if is_fg_make(ev):
            is_final_go_ahead = (
                i == last_fg_make_idx
                and (is_ot or (is_h2 and clk_s is not None and clk_s <= 35.0))
                and margin_before <= 0
                and margin_after > 0
            )
            if is_walkoff_kw or is_final_go_ahead:
                score = 130.0
            elif is_buzzer_kw and (is_ot or is_h2) and abs(margin_before) <= 6:
                score = 122.0 if ties_or_flips else 112.0
            elif is_ot:
                score = 112.0 + (8.0 if ties_or_flips else 0.0) + (5.0 if pts == 3 else 0.0)
            elif is_h2 and clk_s is not None and clk_s <= 90.0 and ties_or_flips:
                score = 108.0 + (6.0 if pts == 3 else 0.0)
            elif is_h2 and clk_s is not None and clk_s <= 90.0 and abs(margin_before) <= 5:
                score = 96.0 + (5.0 if pts == 3 else 0.0)
            elif is_buzzer_kw:
                # Halftime buzzer-beater
                score = 92.0 + (4.0 if pts == 3 else 0.0)
            elif is_h2 and clk_s is not None and clk_s <= 240.0 and abs(margin_before) <= 6 and (pts == 3 or ties_or_flips):
                # Late 2nd-half clutch 3PT / go-ahead bucket (<= 4:00 left, margin <= 6)
                score = 75.0 + (6.0 if (pts == 3 and ties_or_flips) else 0.0)
            elif is_dunk_kw:
                score = 72.0 + (6.0 if has_ast else 0.0)
            elif and1:
                score = 65.0 + (8.0 if pts == 3 else 0.0) + (4.0 if has_ast else 0.0)
            elif pts == 3:
                score = 55.0 if has_ast else 48.0
            elif has_ast:
                score = 36.0 + (4.0 if i in fb_finish_to_def else 0.0)
            else:
                score = 20.0 + (5.0 if i in fb_finish_to_def else 0.0)

            # Additive And-1 bonus when play already qualified for a clutch/dunk tier (> 70)
            if and1 and score >= 72.0:
                score += 9.0
        elif "charge" in act_low:
            score = 85.0
            if is_ot or (is_h2 and clk_s is not None and clk_s <= 150.0 and abs(margin_before) <= 6):
                score += 12.0
        elif "block" in act_low:
            score = 52.0 + (4.0 if ev.get("reel_end_s") else 0.0)
            if is_ot or (is_h2 and clk_s is not None and clk_s <= 120.0 and abs(margin_before) <= 6):
                score += 24.0
        elif "steal" in act_low:
            if ev.get("reel_end_s"):
                score = 52.0
            else:
                score = 32.0
            if is_ot or (is_h2 and clk_s is not None and clk_s <= 120.0 and abs(margin_before) <= 6):
                score += 16.0

        # Small deterministic game-context tie-breaker (period & closeness ONLY — zero player bias)
        ctx_bonus = (0.8 if is_ot else (0.3 if is_h2 else 0.0)) + max(0.0, (6.0 - min(6.0, float(abs(margin_before)))) * 0.08)
        ev["highlight_score"] = round(min(135.0, score + ctx_bonus), 1)

    # Step 3: Select up to 15 `cu_highlight_events` & up to 5 `top5_team_events` for the game's primary team (`is_cu == True`)
    primary_pool = [(i, ev) for i, ev in enumerate(events) if ev.get("is_cu") and is_highlight_eligible(ev)]
    if not primary_pool:
        primary_pool = [(i, ev) for i, ev in enumerate(events) if is_highlight_eligible(ev)]

    def _player_norm_key(ev_obj: Dict[str, Any]) -> str:
        raw = str(ev_obj.get("player") or "").strip()
        if raw.startswith("#") and " " in raw:
            return raw.split(" ", 1)[1].strip().lower()
        return raw.lower()

    selected_indices: List[int] = []
    selected_set = set()
    player_prior_count: Dict[str, int] = defaultdict(int)

    max_reel = min(15, len(primary_pool))
    for _ in range(max_reel):
        best_choice: Optional[Tuple[Tuple[float, float, int, int], int, Dict[str, Any]]] = None
        for i, ev in primary_pool:
            if i in selected_set:
                continue
            pkey = _player_norm_key(ev)
            eff = float(ev["highlight_score"]) - 6.0 * player_prior_count[pkey]
            # Avoid playing the exact same fast-break layup twice if the preceding Steal/Block (with reel_end_s) is already selected
            if i in fb_finish_to_def and fb_finish_to_def[i] in selected_set and float(ev["highlight_score"]) < 70.0:
                eff -= 22.0
            # Conversely, if the fast-break finish was already selected, lightly penalize the raw steal clip
            if ev.get("reel_end_s"):
                for def_i, fin_j in fastbreak_target_idxs:
                    if def_i == i and fin_j in selected_set:
                        eff -= 14.0
            rank_tuple = (round(eff, 3), float(ev["highlight_score"]), shot_points(ev), int(ev.get("idx") or i))
            if best_choice is None or rank_tuple > best_choice[0]:
                best_choice = (rank_tuple, i, ev)

        if best_choice is None:
            break
        _, chosen_i, chosen_ev = best_choice
        selected_indices.append(chosen_i)
        selected_set.add(chosen_i)
        player_prior_count[_player_norm_key(chosen_ev)] += 1

    cu_highlights = [copy.deepcopy(events[i]) for i in selected_indices]

    # Top-5 team events: top excitement with distinct-player pass first (when highlight_score stays competitive),
    # while never dropping a >=100pt walk-off/OT/buzzer-beater!
    top5_indices: List[int] = []
    seen_top5_players = set()
    for i in selected_indices:
        ev = events[i]
        pk = _player_norm_key(ev)
        if pk not in seen_top5_players or float(ev["highlight_score"]) >= 105.0:
            top5_indices.append(i)
            seen_top5_players.add(pk)
            if len(top5_indices) == 5:
                break
    if len(top5_indices) < 5:
        for i in selected_indices:
            if i not in top5_indices:
                top5_indices.append(i)
                if len(top5_indices) == 5:
                    break

    top5_events = [copy.deepcopy(events[i]) for i in top5_indices]
    entry["cu_highlight_events"] = cu_highlights
    entry["top5_team_events"] = top5_events

    return {
        "top_count": len(cu_highlights),
        "top5_count": len(top5_events),
    }


def apply_global_highlight_refinement(
    bundle: Dict[str, Any],
    audit_json_path: Optional[str] = None,
    use_cached_mp4_refinements: bool = True,
    write_audit_json: bool = True,
) -> Dict[str, Any]:
    """
    Canonical entry point invoked both standalone and inside `reconstruct_all_cu_pbp.py`.
    Refines all 107 games in `bundle` in-place and returns the structured audit report.
    """
    if audit_json_path is None:
        audit_json_path = os.path.join(WORKSPACE_ROOT, "data", "highlight_sync_audit.json")

    before_audit = audit_bundle_state(bundle)
    valid_game_slugs = {
        slug for slug, g in bundle.items()
        if slug not in SPECIAL_TOP_KEYS and isinstance(g, dict) and "events" in g
    }
    local_mp4s = discover_local_mp4s(valid_slugs=valid_game_slugs)
    human_cals_by_slug = load_human_gold_calibrations()

    cached_mp4_maps: Dict[str, Dict[str, float]] = {}
    if use_cached_mp4_refinements and os.path.isfile(audit_json_path):
        try:
            with open(audit_json_path, "r", encoding="utf-8") as f:
                prev_audit = json.load(f)
            cached_mp4_maps = prev_audit.get("mp4_refined_splash_cache") or {}
        except Exception:
            cached_mp4_maps = {}

    prerepair_totals = defaultdict(int)
    mp4_reports: Dict[str, Any] = {}
    new_mp4_cache: Dict[str, Dict[str, float]] = {}
    monotonic_adjustments_total = 0
    per_game_top_highlights: Dict[str, List[Dict[str, Any]]] = {}

    game_slugs = [
        slug for slug, g in sorted(bundle.items())
        if slug not in SPECIAL_TOP_KEYS and isinstance(g, dict) and "events" in g
    ]

    for slug in game_slugs:
        entry = bundle[slug]
        st = structural_prerepair_game(slug, entry)
        for k, v in st.items():
            prerepair_totals[k] += v

        mp4_path = local_mp4s.get(slug)
        if mp4_path and os.path.isfile(mp4_path):
            rep = refine_single_mp4_game(
                slug,
                entry,
                mp4_path,
                human_cals_by_slug.get(slug) or {},
                cached_game_map=cached_mp4_maps.get(slug) if use_cached_mp4_refinements else None,
            )
            if rep.get("cache_map"):
                new_mp4_cache[slug] = rep.pop("cache_map")
            mp4_reports[slug] = rep

        mono_adj = enforce_monotonicity_and_tight_s(slug, entry, is_local_mp4=(slug in local_mp4s))
        monotonic_adjustments_total += mono_adj

        score_and_rank_game_highlights(slug, entry)

        top_preview = []
        for rank_i, hev in enumerate((entry.get("cu_highlight_events") or [])[:6], start=1):
            top_preview.append({
                "rank": rank_i,
                "idx": hev.get("idx"),
                "s": hev.get("s"),
                "splash_s": hev.get("splash_s"),
                "reel_end_s": hev.get("reel_end_s"),
                "period": hev.get("period"),
                "game_clock": hev.get("game_clock"),
                "player": hev.get("player"),
                "action": hev.get("action"),
                "pts_added": hev.get("pts_added"),
                "is_and1": hev.get("is_and1"),
                "highlight_score": hev.get("highlight_score"),
            })
        per_game_top_highlights[slug] = top_preview

    after_audit = audit_bundle_state(bundle)

    # Hard invariant assertions
    assert after_audit["s_inversions_total"] == 0, f"Remaining s inversions: {after_audit['games_with_issues']}"
    assert after_audit["splash_inversions_total"] == 0, f"Remaining splash_s inversions: {after_audit['games_with_issues']}"
    assert after_audit["desync_gt_1_5_total"] == 0, f"Remaining >1.5s splash_s/s desyncs: {after_audit['games_with_issues']}"
    assert after_audit["missing_splash_total"] == 0, f"Remaining missing splash_s: {after_audit['games_with_issues']}"
    assert after_audit["score_mismatch_games_count"] == 0, f"Score mismatches: {after_audit['score_mismatch_games']}"

    audit_doc = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "engine": "pbp_v2.highlight_splash_refiner v1.0",
        "local_mp4_games_discovered": len(local_mp4s),
        "local_mp4_slugs": sorted(local_mp4s.keys()),
        "before": before_audit,
        "after": after_audit,
        "structural_repairs": dict(prerepair_totals),
        "monotonic_projection_adjustments": monotonic_adjustments_total,
        "mp4_splash_refinements": {
            slug: {
                "flagged_count": r["flagged_count"],
                "refined_events_count": r["refined_events_count"],
                "cache_used": r["cache_used"],
                "changes": r["changes"],
            }
            for slug, r in sorted(mp4_reports.items())
        },
        "per_game_top_highlights": per_game_top_highlights,
        "mp4_refined_splash_cache": new_mp4_cache,
    }

    if write_audit_json:
        os.makedirs(os.path.dirname(audit_json_path), exist_ok=True)
        with open(audit_json_path, "w", encoding="utf-8") as f:
            json.dump(audit_doc, f, indent=2, ensure_ascii=False)

    return audit_doc


def main() -> None:
    parser = argparse.ArgumentParser(description="Global Highlight Splash Refiner & Excitement Ranker")
    parser.add_argument(
        "--bundle",
        default=os.path.join(WORKSPACE_ROOT, "majestic_games_bundle.json"),
        help="Path to majestic_games_bundle.json",
    )
    parser.add_argument(
        "--audit-out",
        default=os.path.join(WORKSPACE_ROOT, "data", "highlight_sync_audit.json"),
        help="Path to output highlight_sync_audit.json",
    )
    parser.add_argument(
        "--recompute-cv",
        action="store_true",
        help="Force live FFmpeg CV+Audio extraction across all 20 local .mp4 games (refreshing cache)",
    )
    args = parser.parse_args()

    with open(args.bundle, "r", encoding="utf-8") as f:
        bundle = json.load(f)

    audit_doc = apply_global_highlight_refinement(
        bundle,
        audit_json_path=args.audit_out,
        use_cached_mp4_refinements=(not args.recompute_cv),
        write_audit_json=True,
    )

    with open(args.bundle, "w", encoding="utf-8") as f:
        json.dump(bundle, f, separators=(",", ":"), ensure_ascii=False)

    bundle_mb = os.path.getsize(args.bundle) / (1024 * 1024)
    assert bundle_mb < 12.0, f"Bundle exceeded 12 MB gate: {bundle_mb:.2f} MB!"

    cr_bundle = os.path.join(WORKSPACE_ROOT, "cloud_run_deploy", "majestic_games_bundle.json")
    if os.path.isdir(os.path.dirname(cr_bundle)):
        shutil.copy2(args.bundle, cr_bundle)

    b_bef = audit_doc["before"]
    b_aft = audit_doc["after"]
    tot_mp4_ref = sum(v["refined_events_count"] for v in audit_doc["mp4_splash_refinements"].values())
    print("=== Global Highlight Splash Refinement & Excitement Ranking Complete ===")
    print(f"  Games processed       : {b_aft['games_count']} ({b_aft['cu_franchise_games_count']} CU franchise + {b_aft['games_count'] - b_aft['cu_franchise_games_count']} non-CU)")
    print(f"  Local 1080p MP4 games : {audit_doc['local_mp4_games_discovered']} ({tot_mp4_ref} highlight/outlier splashes CV+Audio refined)")
    print(f"  s inversions          : {b_bef['s_inversions_total']} -> {b_aft['s_inversions_total']}")
    print(f"  splash_s inversions   : {b_bef['splash_inversions_total']} -> {b_aft['splash_inversions_total']}")
    print(f"  |splash_s - s| > 1.5s : {b_bef['desync_gt_1_5_total']} -> {b_aft['desync_gt_1_5_total']}")
    print(f"  missing splash_s      : {b_bef['missing_splash_total']} -> {b_aft['missing_splash_total']}")
    print(f"  score mismatch games  : {b_aft['score_mismatch_games_count']}")
    print(f"  Bundle size           : {bundle_mb:.2f} MB (< 12.0 MB gate)")


if __name__ == "__main__":
    main()

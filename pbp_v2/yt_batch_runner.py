#!/usr/bin/env python3
"""
pbp_v2/yt_batch_runner.py — Bounded-Disk Rolling YouTube Cache PBP Video-to-Wallclock
Aligner, Multimodal Highlight Splash Refiner & 3-Stage Miss Recovery Batch Runner.

Capabilities:
  1. Bounded-disk (`<= 600 MB` peak) rolling `yt_dlp` (`--js-runtimes node`) 720p downloader
     supporting single-game uploads and `--download-sections` multi-game livestream slicing,
     with guaranteed `finally:` temp `.mp4` & `.pkl` eviction after every game.
  2. Step A — Video-to-WallClock PBP Alignment & Causal Highlight Splash Refinement:
     Correlates chronological `FG Made`, `Foul`, `FT Made`, and `Rebound/Block` wall-clock
     sequences (`logged_at` / `wall_clock`) against 10 Hz rim/swish/whistle audio, 3 Hz hoop
     optical energy, 2 Hz court/floor occupancy, and 2 Hz physical LED scoreboard flips to
     solve exact per-period video offsets (`delta_h1`, `delta_h2`, `delta_ot`), then refines
     every highlight/scoring `splash_s` & `s` (`0` inversions, `s = floor(splash_s - 0.3)`).
  3. Step B — 3-Stage Miss Recovery (`pbp_v2/miss_recovery_engine.py`):
     Runs Path A1 (rebound-coupled), Path A2 (block-coupled), Path B (OOB non-scoring clangs),
     and Stage M2 (`2PT vs 3PT` + symmetric 5-man stint + HSV gear shooter attribution),
     renders 2 compact `2x3` contact sheets (`jpeg_quality=82`), and maps sliced stream
     timestamps back onto full YouTube stream seconds (`+ slice_start`).
"""

from __future__ import annotations

import argparse
import copy
from collections import defaultdict
from datetime import datetime
import json
import math
import os
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from majestic_hygiene import (
    is_active_box_row,
    parse_clk,
    parse_iso,
    sanitize_majestic_game,
)
from pbp_v2.highlight_splash_refiner import (
    event_period_norm,
    extract_coalesced_hoop_motion_10hz,
    extract_multiband_audio_10hz,
    fmt_mmss,
    is_fg_make,
    is_ft_event,
    is_highlight_eligible,
    is_miss_event,
    parse_clock_sec,
    parse_wall_clock_to_sec,
    probe_video_duration,
    weighted_isotonic_non_decreasing,
)
import pbp_v2.miss_recovery_engine as _mre
from pbp_v2.miss_recovery_engine import (
    _estimate_ft_attempts_from_timeline,
    _event_rim_s,
    _event_video_s,
    _norm_period,
    _pct,
    _sample_1d,
    _window_slice,
    build_roster_resolver,
    format_clock_for_video_s,
    load_or_extract_game_av,
    run_single_game_miss_recovery,
)
from pbp_v2.vlm_contact_verifier import _ascii_clean


SHARD1_GAMES: List[Dict[str, Any]] = [
    {
        "game_id": 120,
        "slug": "2026-03-01_CU_vs_Treez_Playoffs",
        "yt_id": "5r6pXK_nKx8",
        "regime": "REGIME_C_RECLEAGUE_WALLCLOCK",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 1893,
        "slug": "2026-04-12_CU_vs_Misfits",
        "yt_id": "uGVlNqMT4ig",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 1918,
        "slug": "2026-04-19_CU_vs_Berksan",
        "yt_id": "9YXKpzLAQdc",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": True,
        "slice_start": 3300.0,
        "slice_end": 7872.0,
    },
    {
        "game_id": 1931,
        "slug": "2026-04-26_CU_vs_Ricecookers",
        "yt_id": "hGo2E1J4gUc",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": True,
        "slice_start": 3250.0,
        "slice_end": 7200.0,
    },
    {
        "game_id": 2209,
        "slug": "2026-05-03_CU_vs_HalalHoopers",
        "yt_id": "ZIfwXpeXLlw",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 3833,
        "slug": "2026-05-31_CU_vs_Selfless",
        "yt_id": "-mxWg9ZvvEU",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 3897,
        "slug": "2026-06-07_CU_vs_Selfless",
        "yt_id": "OjO7ZFTyTMY",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 3906,
        "slug": "2026-06-14_CU_vs_MambasMarksmen",
        "yt_id": "rKuFb-HSOG0",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 3943,
        "slug": "2026-06-28_CU_vs_ConeWork",
        "yt_id": "NHVUKQSzzz4",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
    {
        "game_id": 3967,
        "slug": "2026-07-12_CU_vs_LattoTalent",
        "yt_id": "1CLp4vg3MMU",
        "regime": "REGIME_B_LIVE_MAKES_ONLY",
        "is_multigame_stream": False,
        "slice_start": 0.0,
        "slice_end": None,
    },
]


# ==============================================================================
# BOUNDED-DISK YOUTUBE FETCHER (`<= 600 MB` PEAK, STRICT TEMP CLEANUP)
# ==============================================================================

def clean_cache_dir(cache_dir: str) -> None:
    if not os.path.isdir(cache_dir):
        return
    for fname in os.listdir(cache_dir):
        fpath = os.path.join(cache_dir, fname)
        if os.path.isfile(fpath) and fname.lower().endswith(
            (".mp4", ".m4a", ".webm", ".mkv", ".part", ".ytdl", ".pkl", ".ts")
        ):
            try:
                os.remove(fpath)
            except OSError:
                pass


def download_youtube_game_mp4(
    yt_id: str,
    gid: int,
    cache_dir: str,
    slice_start: float = 0.0,
    slice_end: Optional[float] = None,
) -> Tuple[str, float]:
    """
    Downloads a single 720p YouTube game (or `--download-sections` multi-game slice)
    into `cache_dir` after evicting any leftover files so peak disk stays `<= 600 MB`.
    """
    os.makedirs(cache_dir, exist_ok=True)
    clean_cache_dir(cache_dir)

    out_mp4 = os.path.join(cache_dir, f"yt_{gid}_{yt_id}.mp4")
    yt_url = f"https://www.youtube.com/watch?v={yt_id}"

    t0 = time.time()
    if slice_end is not None and slice_end > slice_start:
        # On multi-game livestreams, HLS 720p (`232+234`) streams cleanly through `--download-sections`
        # at 12-30x realtime (~300-450 MB output) instead of 1.9x throttled DASH range reads.
        fmt_sel = (
            "232+234/"
            "bestvideo[height<=720][protocol*=m3u8]+bestaudio[protocol*=m3u8]/"
            "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
            "best[height<=720][ext=mp4]/best[height<=720]"
        )
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "yt_dlp",
            "--js-runtimes",
            "node",
            "--no-playlist",
            "-N",
            "16",
            "-f",
            fmt_sel,
            "--merge-output-format",
            "mp4",
            "--download-sections",
            f"*{int(round(slice_start))}-{int(round(slice_end))}",
            "-o",
            out_mp4,
            yt_url,
        ]
    else:
        fmt_sel = (
            "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
            "best[height<=720][ext=mp4]/best[height<=720]"
        )
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "yt_dlp",
            "--js-runtimes",
            "node",
            "--no-playlist",
            "-N",
            "16",
            "--http-chunk-size",
            "10M",
            "-f",
            fmt_sel,
            "--merge-output-format",
            "mp4",
            "-o",
            out_mp4,
            yt_url,
        ]

    subprocess.check_call(cmd)
    dl_s = round(time.time() - t0, 2)
    if not os.path.exists(out_mp4) or os.path.getsize(out_mp4) < 2_000_000:
        raise RuntimeError(f"Failed or truncated YouTube download for {yt_id}: {out_mp4}")
    return out_mp4, dl_s


# ==============================================================================
# STEP A: WALL-CLOCK -> REAL YOUTUBE VIDEO ALIGNMENT & SPLASH REFINEMENT
# ==============================================================================

def _extract_precise_wall_seconds(
    events: List[Dict[str, Any]],
    raw_game_data: Dict[str, Any],
) -> List[float]:
    """
    Extracts continuous real-world wall-clock seconds for every event, preferring sub-second
    ISO `logged_at` timestamps from `raw_game_data['statlog']` when `statlog_id` is present,
    falling back to `ev['wall_clock']` (`HH:MM:SS AM/PM`) with rollover unwrapping.
    """
    id_to_iso: Dict[int, float] = {}
    for row in raw_game_data.get("statlog", []):
        rid = row.get("id")
        ts = parse_iso(row.get("logged_at"))
        if rid is not None and ts is not None:
            id_to_iso[int(rid)] = float(ts)

    # Check if statlog ISO timestamps cover >= 80% of events
    iso_hits = sum(1 for e in events if e.get("statlog_id") is not None and int(e["statlog_id"]) in id_to_iso)
    if iso_hits >= max(10, int(0.80 * len(events))):
        out: List[float] = []
        last_v = 0.0
        for e in events:
            sid = e.get("statlog_id")
            if sid is not None and int(sid) in id_to_iso:
                v = id_to_iso[int(sid)]
            else:
                v = last_v + 1.0
            last_v = v
            out.append(v)
        base0 = out[0]
        rel = [v - base0 for v in out]
        # Ensure non-decreasing within each period for minor paired-assist reordering
        for i in range(1, len(rel)):
            if event_period_norm(events[i]) == event_period_norm(events[i - 1]) and rel[i] < rel[i - 1]:
                rel[i] = rel[i - 1]
        return rel

    # Fallback: parse `wall_clock` ("4:53:07 PM")
    raw_wc: List[float] = []
    for i, e in enumerate(events):
        w = parse_wall_clock_to_sec(e.get("wall_clock"))
        if w is None:
            w = float(e.get("s") or (i * 12))
        if raw_wc and w < raw_wc[-1] - 1800.0:
            w += 43200.0
        raw_wc.append(float(w))
    w0 = raw_wc[0]
    rel_wc = [w - w0 for w in raw_wc]
    for i in range(1, len(rel_wc)):
        if event_period_norm(events[i]) == event_period_norm(events[i - 1]) and rel_wc[i] < rel_wc[i - 1]:
            rel_wc[i] = rel_wc[i - 1]
    return rel_wc


def _robust_period_wall_span(rel_w: List[float], idxs: List[int]) -> Tuple[float, float]:
    """Trims isolated stray period-boundary taps (`> 90s` gap at period tail/head)."""
    if not idxs:
        return (0.0, 0.0)
    vals = [rel_w[i] for i in idxs]
    lo_k, hi_k = 0, len(vals) - 1
    while hi_k > lo_k + 4 and (vals[hi_k] - vals[hi_k - 1]) > 95.0:
        hi_k -= 1
    while lo_k < hi_k - 4 and (vals[lo_k + 1] - vals[lo_k]) > 95.0:
        lo_k += 1
    return (float(vals[lo_k]), float(vals[hi_k]))


def infer_per_half_attacking_hoops(
    non_miss_events: List[Dict[str, Any]],
    calib: Dict[str, Any],
    av: Dict[str, Any],
) -> Tuple[str, str, Dict[str, float]]:
    """
    Infers `(cu_h1_hoop, cu_h2_hoop, hoop_stats)` independently per half when both halves
    have sufficient field goals, supporting BOTH standard halftime hoop swaps AND RecLeague
    games where teams attack the same basket in both halves (e.g. `gid=120` `Treez_Playoffs`).
    """
    vis = av.get("visual", {})
    v_fps = float(vis.get("fps") or 3.0)
    lz = vis.get("left_rim_z", np.zeros(1, dtype=np.float32))
    rz = vis.get("right_rim_z", np.zeros(1, dtype=np.float32))
    hm = vis.get("halfcourt_2hz", {})
    lf_raw = hm.get("left_floor_mot", np.zeros(0, dtype=np.float32))
    rf_raw = hm.get("right_floor_mot", np.zeros(0, dtype=np.float32))
    hm_fps = float(hm.get("fps") or 2.0)
    is_pan = calib.get("camera_mode") == "panning_cam"
    use_floor_polarity = (not is_pan) and lf_raw.size > 10 and rf_raw.size > 10
    if use_floor_polarity:
        lf = lf_raw / max(0.08, float(np.mean(lf_raw)))
        rf = rf_raw / max(0.08, float(np.mean(rf_raw)))
    else:
        lf = lf_raw
        rf = rf_raw

    by_bucket: Dict[Tuple[int, bool], List[float]] = defaultdict(list)
    rim_bucket: Dict[Tuple[int, bool], List[float]] = defaultdict(list)
    for ev in non_miss_events:
        if int(ev.get("pts_added") or 0) < 2:
            continue
        p = 1 if _norm_period(ev.get("period")) == 1 else 2
        sp = _event_rim_s(ev)
        ls = float(np.max(_window_slice(lz, v_fps, sp - 1.5, sp + 1.5)))
        rs = float(np.max(_window_slice(rz, v_fps, sp - 1.5, sp + 1.5)))
        rim_bucket[(p, bool(ev.get("is_cu")))].append(ls - rs)
        if use_floor_polarity:
            lm = float(np.mean(_window_slice(lf, hm_fps, sp - 2.2, sp + 0.4)))
            rm = float(np.mean(_window_slice(rf, hm_fps, sp - 2.2, sp + 0.4)))
            by_bucket[(p, bool(ev.get("is_cu")))].append(lm - rm)
        else:
            by_bucket[(p, bool(ev.get("is_cu")))].append(ls - rs)

    m_p1_cu = float(np.mean(by_bucket[(1, True)])) if by_bucket[(1, True)] else 0.0
    m_p1_op = float(np.mean(by_bucket[(1, False)])) if by_bucket[(1, False)] else 0.0
    m_p2_cu = float(np.mean(by_bucket[(2, True)])) if by_bucket[(2, True)] else 0.0
    m_p2_op = float(np.mean(by_bucket[(2, False)])) if by_bucket[(2, False)] else 0.0

    d_p1 = m_p1_cu - m_p1_op
    d_p2 = m_p2_cu - m_p2_op
    n_p1 = len(by_bucket[(1, True)]) + len(by_bucket[(1, False)])
    n_p2 = len(by_bucket[(2, True)]) + len(by_bucket[(2, False)])

    rm_p1_cu = float(np.mean(rim_bucket[(1, True)])) if rim_bucket[(1, True)] else 0.0
    rm_p1_op = float(np.mean(rim_bucket[(1, False)])) if rim_bucket[(1, False)] else 0.0
    rm_p2_cu = float(np.mean(rim_bucket[(2, True)])) if rim_bucket[(2, True)] else 0.0
    rm_p2_op = float(np.mean(rim_bucket[(2, False)])) if rim_bucket[(2, False)] else 0.0
    rd_p1 = rm_p1_cu - rm_p1_op
    rd_p2 = rm_p2_cu - rm_p2_op

    # Detect RecLeague no-swap games when BOTH halves independently exhibit clear same-sign separation
    same_hoop = (
        n_p1 >= 4
        and n_p2 >= 4
        and (d_p1 * d_p2) > 0.0
        and min(abs(d_p1), abs(d_p2)) >= 0.25 * max(abs(d_p1), abs(d_p2))
        and min(abs(d_p1), abs(d_p2)) >= 0.15
    )
    if same_hoop:
        cu_h1 = "left" if (d_p1 + d_p2) >= 0.0 else "right"
        cu_h2 = cu_h1
        swing = d_p1 + d_p2
        rim_swing = rd_p1 + rd_p2
        rim_matches_floor = (rd_p1 * d_p1) > 0.0 and (rd_p2 * d_p2) > 0.0 and min(abs(rd_p1), abs(rd_p2)) > 0.25
    else:
        swing = d_p1 - d_p2
        cu_h1 = "left" if swing >= 0.0 else "right"
        cu_h2 = "right" if cu_h1 == "left" else "left"
        rim_swing = rd_p1 - rd_p2
        rim_matches_floor = (rim_swing * swing) > 0.0 and (rd_p1 * rd_p2) < -0.25

    w_hoop = (
        float(np.clip(abs(rim_swing) / 10.0, 0.0, 1.0))
        if (rim_matches_floor and not is_pan)
        else (float(np.clip(abs(rim_swing) / 14.0, 0.0, 0.55)) if rim_matches_floor else 0.0)
    )

    hoop_stats = {
        "bias_p1": round(0.5 * (rm_p1_cu + rm_p1_op), 3),
        "bias_p2": round(0.5 * (rm_p2_cu + rm_p2_op), 3),
        "d_p1": round(float(d_p1), 3),
        "d_p2": round(float(d_p2), 3),
        "same_hoop_both_halves": bool(same_hoop),
        "swing": round(float(swing), 3),
        "rim_swing": round(float(rim_swing), 3),
        "w_hoop": round(float(w_hoop), 3),
    }
    return cu_h1, cu_h2, hoop_stats


def align_and_refine_events_on_local_mp4(
    slug: str,
    events: List[Dict[str, Any]],
    raw_game_data: Dict[str, Any],
    mp4_path: str,
    calib: Dict[str, Any],
    av: Dict[str, Any],
    yt_channel: str = "majestichoops",
    is_multigame_stream: bool = False,
) -> Dict[str, Any]:
    """
    Step A:
      1. Correlates wall-clock event sequence against `mp4_path` multimodal audio + hoop +
         court-motion + LED scoreboard tracks to lock exact `delta_h1`, `delta_h2`, `delta_ot`.
      2. Infers `(cu_h1_hoop, cu_h2_hoop)` from aligned field goals.
      3. Refines every highlight & scoring event's `splash_s` on `mp4_path` using 16 kHz
         multi-band audio + 4 Hz coalesced hoop optical flow + LED step gates, enforcing
         strict monotonicity (`0` inversions on `splash_s` and `s = floor(splash_s - 0.3)`).
    """
    local_dur = float(calib.get("duration_s") or av.get("duration_s") or probe_video_duration(mp4_path))
    n = len(events)
    rel_w = _extract_precise_wall_seconds(events, raw_game_data)

    # Build 10 Hz (`0.1s` step) evidence tracks across `[0 .. local_dur]`
    n10 = max(100, int(math.ceil(local_dur * 10.0)) + 20)
    t10 = np.arange(n10, dtype=np.float32) * 0.1

    aud = av.get("audio", {})
    vis = av.get("visual", {})
    led = av.get("led", {})

    def _to_10hz(arr: Optional[np.ndarray], src_hz: float) -> np.ndarray:
        if arr is None or arr.size < 2:
            return np.zeros(n10, dtype=np.float32)
        src_t = np.arange(len(arr), dtype=np.float32) / float(src_hz)
        return np.interp(t10, src_t, arr.astype(np.float32)).astype(np.float32)

    rim_aud_10 = np.clip(_to_10hz(aud.get("rim_audio_z"), 10.0), -2.0, 12.0)
    iron_10 = np.clip(_to_10hz(aud.get("clang_z"), 10.0), -2.0, 12.0)
    swish_10 = np.clip(_to_10hz(aud.get("swish_z"), 10.0), -2.0, 12.0)
    whistle_10 = np.clip(_to_10hz(aud.get("whistle_z"), 10.0), -2.0, 14.0)

    is_panning = bool(vis.get("is_panning")) or (calib.get("camera_mode") == "panning_cam")
    v_fps = float(vis.get("fps") or 3.0)
    l_rim_10 = np.clip(_to_10hz(vis.get("left_rim_z"), v_fps), -2.0, 10.0)
    r_rim_10 = np.clip(_to_10hz(vis.get("right_rim_z"), v_fps), -2.0, 10.0)
    hoop_max_10 = np.maximum(l_rim_10, r_rim_10)
    court_mot_10 = np.clip(_to_10hz(vis.get("court_mot_z"), v_fps), -3.0, 6.0)

    pan_turn_raw_10 = np.zeros(n10, dtype=np.float32)
    if is_panning:
        for trn in vis.get("pan_turnarounds") or []:
            idx_t = int(round(float(trn.get("t", 0.0)) * 10.0))
            if 0 <= idx_t < n10:
                pan_turn_raw_10[idx_t] = max(pan_turn_raw_10[idx_t], min(10.0, float(trn.get("z", 0.0))))
        end_sig_10 = np.clip(_to_10hz(vis.get("pan_pos"), v_fps), -1.0, 1.0)
    else:
        end_sig_10 = np.clip(0.35 * gaussian_filter1d(r_rim_10 - l_rim_10, sigma=8.0), -1.2, 1.2).astype(np.float32)

    # Disable static-ROI LED signals on panning cameras where wall/banner sweeps corrupt fixed crops
    led_avail = bool(led.get("available")) and (not is_panning)
    l_fps = float(led.get("fps") or 2.0)
    led_step_10 = np.clip(_to_10hz(led.get("any_step_z"), l_fps), -2.0, 12.0) if led_avail else np.zeros(n10, dtype=np.float32)
    clk_run_10 = _to_10hz(led.get("clock_running_prob"), l_fps) if led_avail else np.zeros(n10, dtype=np.float32)

    # Shift LED step backward by ~2.2s so an LED score increment at `t_splash + 2.2s` aligns at `t_splash`
    led_at_splash = np.roll(gaussian_filter1d(led_step_10, sigma=10.0), -22)
    led_at_splash[-22:] = 0.0

    # Smooth impulse evidence tracks (`sigma ~ 0.65s`) and subtract 28s rolling baseline
    # so continuous 10-ball warmup shootarounds score ~0 while discrete game impulses spike cleanly!
    def _hp_impulse(raw_trk: np.ndarray) -> np.ndarray:
        return (raw_trk - uniform_filter1d(raw_trk, size=280)).astype(np.float32)

    ev_make_track = _hp_impulse(
        gaussian_filter1d(
            0.55 * rim_aud_10
            + 0.30 * swish_10
            + 0.50 * hoop_max_10
            + (0.65 * pan_turn_raw_10 if is_panning else 0.0)
            + (0.55 * led_at_splash if led_avail else 0.0),
            sigma=6.5,
        )
    )
    ev_foul_track = _hp_impulse(gaussian_filter1d(0.90 * whistle_10, sigma=6.5))
    ev_ft_track = _hp_impulse(
        gaussian_filter1d(
            0.45 * swish_10 + 0.30 * rim_aud_10 + (0.60 * led_at_splash if led_avail else 0.0),
            sigma=6.5,
        )
    )
    ev_reb_track = _hp_impulse(gaussian_filter1d(0.45 * iron_10 + 0.45 * hoop_max_10, sigma=7.0))

    # Macro 1 Hz active-basketball envelope: combines court occupancy, running game clock,
    # referee whistle density, and LED score-change density (zero during 10-ball shootarounds!)
    n1 = max(20, int(math.ceil(local_dur)) + 2)
    court_1hz = court_mot_10[::10][:n1]
    if len(court_1hz) < n1:
        court_1hz = np.pad(court_1hz, (0, n1 - len(court_1hz)))
    clk_1hz = clk_run_10[::10][:n1]
    if len(clk_1hz) < n1:
        clk_1hz = np.pad(clk_1hz, (0, n1 - len(clk_1hz)))
    wh_1hz = np.array([ float(np.max(whistle_10[k*10 : min(n10, (k+1)*10)])) if k*10 < n10 else 0.0 for k in range(n1) ], dtype=np.float32)
    wh_dens = uniform_filter1d((wh_1hz > 3.2).astype(np.float32), size=150)
    wh_z1 = (wh_dens - float(np.mean(wh_dens))) / (float(np.std(wh_dens)) + 1e-4)
    if led_avail:
        ls_1hz = np.array([ float(np.max(led_step_10[k*10 : min(n10, (k+1)*10)])) if k*10 < n10 else 0.0 for k in range(n1) ], dtype=np.float32)
        ls_dens = uniform_filter1d((ls_1hz > 1.8).astype(np.float32), size=160)
        ls_z1 = (ls_dens - float(np.mean(ls_dens))) / (float(np.std(ls_dens)) + 1e-4)
    else:
        ls_z1 = np.zeros(n1, dtype=np.float32)

    live_macro_1hz = uniform_filter1d(
        0.65 * court_1hz
        + 0.65 * np.clip(wh_z1, -1.5, 2.0)
        + (0.65 * np.clip(ls_z1, -1.5, 2.0) if led_avail else 0.0)
        + (0.75 * (clk_1hz - 0.30) if led_avail and float(np.mean(clk_1hz > 0.1)) > 0.15 else 0.0),
        size=25,
    ).astype(np.float32)

    # Categorize events & relative tap-lag offsets (`t_splash ≈ rel_w + delta - rel_lag`)
    # Also detect unlabeled Overtime inside `"2nd Half"` when `game_clock` resets upward (`> +120s`) near regulation end
    p_idxs: Dict[str, List[int]] = defaultdict(list)
    eff_periods: List[str] = []
    ev_specs: List[Tuple[int, str, float, np.ndarray, float]] = []
    pol_specs: List[Tuple[str, float, float]] = []
    in_hidden_ot = False
    prev_h2_cs: Optional[float] = None
    for i, ev in enumerate(events):
        pnorm = event_period_norm(ev)
        if pnorm == "2nd Half":
            cs_cur = parse_clock_sec(ev.get("game_clock"))
            if (not in_hidden_ot) and cs_cur is not None and prev_h2_cs is not None and prev_h2_cs <= 120.0 and cs_cur >= prev_h2_cs + 120.0:
                in_hidden_ot = True
            if cs_cur is not None:
                prev_h2_cs = cs_cur
            if in_hidden_ot:
                pnorm = "Overtime"
        eff_periods.append(pnorm)
        p_idxs[pnorm].append(i)
        act = str(ev.get("action") or "")
        if is_fg_make(ev):
            # FG Made is typically tapped ~2.4s after ball goes through net
            ev_specs.append((i, pnorm, rel_w[i] - 2.4, ev_make_track, 1.00))
            if pnorm in ("1st Half", "2nd Half"):
                cu_sign = 1.0 if bool(ev.get("is_cu")) else -1.0
                pol_specs.append((pnorm, rel_w[i] - 2.4, cu_sign))
        elif "Foul" in act:
            ev_specs.append((i, pnorm, rel_w[i] - 2.0, ev_foul_track, 0.78))
        elif is_ft_event(ev) and int(ev.get("pts_added") or 0) == 1:
            ev_specs.append((i, pnorm, rel_w[i] - 2.0, ev_ft_track, 0.55))
        elif act in ("Block", "Rebound"):
            ev_specs.append((i, pnorm, rel_w[i] - 2.3, ev_reb_track, 0.32))

    h1_w0, h1_w1 = _robust_period_wall_span(rel_w, p_idxs["1st Half"])
    h2_w0, h2_w1 = _robust_period_wall_span(rel_w, p_idxs["2nd Half"])
    total_w_span = max(rel_w[-1] - rel_w[0], h2_w1 - h1_w0, 1200.0)

    # Global coarse search for `delta` (`t_local ≈ rel_w + delta`):
    # Multi-game slices (`is_multigame_stream=True`) already include a pre-tipoff buffer (`delta >= 25s`);
    # single-game uploads may start recording mid-1st-half (`delta` down to -620s, e.g. `gid=3906`).
    if is_multigame_stream:
        min_delta = 25.0 - h1_w0
    else:
        min_delta = -min(620.0, 0.36 * total_w_span) - h1_w0
    max_delta = max(min_delta + 60.0, local_dur - total_w_span + 180.0)

    def _eval_macro(d_h1: float, d_h2: float) -> float:
        s1 = int(np.clip(round(max(0.0, h1_w0 + d_h1)), 0, n1 - 2))
        e1 = int(np.clip(round(h1_w1 + d_h1), s1 + 1, n1 - 1))
        s2 = int(np.clip(round(max(0.0, h2_w0 + d_h2)), 0, n1 - 2))
        e2 = int(np.clip(round(h2_w1 + d_h2), s2 + 1, n1 - 1))
        sc = 1.6 * float(np.mean(live_macro_1hz[s1:e1])) + 1.6 * float(np.mean(live_macro_1hz[s2:e2]))
        # Halftime dead-court valley between e1 and s2 (invariant empty-court / stopped-clock anchor!)
        if s2 - e1 >= 60:
            ht_lo = e1 + 18
            ht_hi = max(ht_lo + 5, s2 - 18)
            if ht_hi <= n1:
                sc -= 2.2 * float(np.mean(live_macro_1hz[ht_lo:ht_hi]))
        # Penalize pushing events past video duration!
        over_h1 = max(0.0, (h1_w1 + d_h1) - (local_dur - 4.0))
        over_h2 = max(0.0, (rel_w[-1] + d_h2) - (local_dur - 4.0))
        sc -= 0.12 * (over_h1 + over_h2)
        return sc

    def _eval_micro_period(per_filter: Optional[str], d_val: float) -> float:
        in_s = 0.0
        in_w = 0.0
        pre_w = 0.0
        post_w = 0.0
        for _, pnorm, rw_adj, trk, wt in ev_specs:
            if per_filter is not None and pnorm != per_filter:
                continue
            t_c = rw_adj + d_val
            if 1.0 <= t_c <= local_dur - 1.0:
                idx10 = int(round(t_c * 10.0))
                if 0 <= idx10 < n10:
                    in_s += wt * float(trk[idx10])
                    in_w += wt
            elif t_c < 1.0:
                pre_w += wt
            else:
                post_w += wt
        all_w = in_w + pre_w + post_w
        if all_w <= 0.0:
            return 0.0
        cov = in_w / all_w
        min_cov = 0.55 if per_filter is None else (0.35 if per_filter == "1st Half" else 0.70)
        if cov < min_cov or in_w < 2.0:
            return -4.0 + cov
        mean_in = in_s / in_w
        return mean_in - 0.06 * (pre_w / all_w) - 2.50 * (post_w / all_w)

    pol_weight = 4.5 if is_panning else 2.2

    def _eval_polarity_barcode(d_h1: float, d_h2: float) -> float:
        if len(pol_specs) < 6:
            return 0.0
        acc_p1 = 0.0
        acc_p2 = 0.0
        cnt = 0
        for pnorm, rw_adj, cu_sign in pol_specs:
            t_c = rw_adj + (d_h1 if pnorm == "1st Half" else d_h2)
            if 1.0 <= t_c <= local_dur - 1.0:
                idx10 = int(round(t_c * 10.0))
                if 0 <= idx10 < n10:
                    if pnorm == "1st Half":
                        acc_p1 += cu_sign * float(end_sig_10[idx10])
                    else:
                        acc_p2 += cu_sign * float(end_sig_10[idx10])
                    cnt += 1
        if cnt < 6:
            return 0.0
        return pol_weight * ((abs(acc_p1) + abs(acc_p2)) / float(cnt))

    coarse_grid = np.arange(min_delta, max_delta + 0.5, 0.5, dtype=np.float64)
    best_global_d = float(coarse_grid[0])
    best_global_sc = -1e9
    coarse_scores = []
    for d in coarse_grid:
        df = float(d)
        sc = 9.0 * _eval_micro_period(None, df) + _eval_macro(df, df) + _eval_polarity_barcode(df, df)
        coarse_scores.append(sc)
        if sc > best_global_sc:
            best_global_sc = sc
            best_global_d = df

    # Refine `delta_h1` at 0.1s resolution around `best_global_d +- 35s`
    h1_lo = max(min_delta, best_global_d - 35.0)
    h1_hi = min(local_dur - (h1_w1 - h1_w0) - 5.0, best_global_d + 35.0)
    best_d_h1 = best_global_d
    best_h1_sc = -1e9
    for d in np.arange(h1_lo, max(h1_lo + 0.2, h1_hi) + 0.05, 0.1):
        df = float(d)
        s1 = int(np.clip(round(max(0.0, h1_w0 + df)), 0, n1 - 2))
        e1 = int(np.clip(round(h1_w1 + df), s1 + 1, n1 - 1))
        macro_1 = 1.2 * float(np.mean(live_macro_1hz[s1:e1]))
        sc1 = (
            9.0 * _eval_micro_period("1st Half", df)
            + macro_1
            + 0.5 * _eval_polarity_barcode(df, best_global_d)
            - 0.002 * ((df - best_global_d) ** 2)
        )
        if sc1 > best_h1_sc:
            best_h1_sc = sc1
            best_d_h1 = df

    # Refine `delta_h2` at 0.1s resolution:
    # Continuous livestreams (`majestichoops`) keep real-time clock across halftime (`+-20s`),
    # while tripod uploads (`eugene`) could potentially trim halftime (`-200s .. +30s`).
    if str(yt_channel).lower() == "eugene":
        h2_lo = max(8.0 - h2_w0, best_d_h1 - 210.0)
        h2_hi = min(local_dur - (h2_w1 - h2_w0) - 3.0, best_d_h1 + 30.0)
        cont_reg = 0.0004
    else:
        h2_lo = max(8.0 - h2_w0, best_d_h1 - 22.0)
        h2_hi = min(local_dur - (h2_w1 - h2_w0) - 3.0, best_d_h1 + 22.0)
        cont_reg = 0.006

    best_d_h2 = best_d_h1
    best_h2_sc = -1e9
    if p_idxs["2nd Half"]:
        for d in np.arange(h2_lo, max(h2_lo + 0.2, h2_hi) + 0.05, 0.1):
            df = float(d)
            if (h2_w0 + df) <= (h1_w1 + best_d_h1 + 15.0):
                continue
            sc2 = (
                9.0 * _eval_micro_period("2nd Half", df)
                + 0.6 * _eval_macro(best_d_h1, df)
                + 0.5 * _eval_polarity_barcode(best_d_h1, df)
                - cont_reg * ((df - best_d_h1) ** 2)
            )
            if sc2 > best_h2_sc:
                best_h2_sc = sc2
                best_d_h2 = df

    best_d_ot = best_d_h2
    if p_idxs["Overtime"]:
        best_ot_sc = -1e9
        for d in np.arange(best_d_h2 - 22.0, best_d_h2 + 22.05, 0.1):
            df = float(d)
            if (rel_w[p_idxs["Overtime"][0]] + df) <= (h2_w1 + best_d_h2 + 5.0):
                continue
            scot = 5.0 * _eval_micro_period("Overtime", df) - 0.008 * ((df - best_d_h2) ** 2)
            if scot > best_ot_sc:
                best_ot_sc = scot
                best_d_ot = df

    delta_by_period = {
        "1st Half": round(best_d_h1, 2),
        "2nd Half": round(best_d_h2, 2),
        "Overtime": round(best_d_ot, 2),
    }

    # Assign initial wall-aligned local timestamps so we can infer attacking hoop polarity first!
    aligned_evs = copy.deepcopy(events)
    prior_sp: List[float] = []
    pre_stream_flags: List[bool] = []
    for i, ev in enumerate(aligned_evs):
        pnorm = eff_periods[i]
        d_p = delta_by_period.get(pnorm, best_d_h2)
        act = str(ev.get("action") or "")
        if is_fg_make(ev):
            lag = 2.4
        elif "Foul" in act or is_ft_event(ev):
            lag = 2.0
        elif act in ("Block", "Steal"):
            lag = 2.3
        else:
            lag = 1.8
        raw_t = rel_w[i] + d_p - lag
        is_pre = raw_t < 1.0
        pre_stream_flags.append(is_pre)
        t_est = float(np.clip(raw_t, 1.4, local_dur - 1.5))
        prior_sp.append(t_est)
        ev["splash_s"] = round(t_est, 1)
        ev["s"] = max(1, int(math.floor(t_est - 0.3)))

    # Fix any stray period-tail inversion (e.g. gid=3897 idx=94 H1 Rebound logged at start of H2)
    for i in range(n - 1):
        if event_period_norm(aligned_evs[i]) == "1st Half" and event_period_norm(aligned_evs[i + 1]) == "2nd Half":
            if prior_sp[i] > prior_sp[i + 1] - 8.0 and i >= 1:
                prior_sp[i] = min(prior_sp[i], prior_sp[i - 1] + 4.0)
                aligned_evs[i]["splash_s"] = round(prior_sp[i], 1)
                aligned_evs[i]["s"] = max(1, int(math.floor(prior_sp[i] - 0.3)))

    non_miss_init = [e for k, e in enumerate(aligned_evs) if not is_miss_event(e) and not pre_stream_flags[k]]
    if len(non_miss_init) < 6:
        non_miss_init = [e for e in aligned_evs if not is_miss_event(e)]
    cu_h1_hoop, cu_h2_hoop, hoop_stats = infer_per_half_attacking_hoops(non_miss_init, calib, av)

    # Extract 16 kHz multi-band audio + coalesced 4 Hz hoop-zone motion across all highlight windows!
    search_windows: Dict[int, Tuple[float, float, float]] = {}
    for i, ev in enumerate(aligned_evs):
        if pre_stream_flags[i]:
            continue
        if is_highlight_eligible(ev) or (is_ft_event(ev) and int(ev.get("pts_added") or 0) == 1) or "Foul" in str(ev.get("action") or ""):
            c0 = prior_sp[i]
            lo = max(1.5, c0 - 4.5)
            hi = min(local_dur - 1.0, c0 + 3.8)
            # Respect neighbor wall-clock causality bounds softly so adjacent fastbreak plays stay separated
            if i > 0 and not pre_stream_flags[i - 1] and event_period_norm(aligned_evs[i - 1]) == event_period_norm(ev):
                lo = max(lo, prior_sp[i - 1] - 1.5)
            if i + 1 < n and event_period_norm(aligned_evs[i + 1]) == event_period_norm(ev):
                hi = min(hi, prior_sp[i + 1] + 2.0)
            if hi <= lo + 0.4:
                hi = min(local_dur - 0.8, lo + 1.2)
            search_windows[i] = (lo, hi, c0)

    coalesce_list = [(w[0], w[1]) for w in search_windows.values()]
    mb_aud = extract_multiband_audio_10hz(mp4_path)
    hoop_mot = extract_coalesced_hoop_motion_10hz(mp4_path, coalesce_list, local_dur)

    rim_z = mb_aud["rim_z"]
    swish_z = mb_aud["swish_z"]
    wh_z = mb_aud["whistle_z"]
    left_z = hoop_mot["left_z"]
    right_z = hoop_mot["right_z"]
    center_z = hoop_mot["center_z"]
    pan_turn_z = hoop_mot["pan_turn_z"]
    max_i10 = min(len(rim_z), len(left_z), n10) - 1

    # Detect And-1 candidates
    is_and1 = [False] * n
    for i, ev in enumerate(aligned_evs):
        if is_fg_make(ev):
            pl_i = str(ev.get("player") or "").strip()
            for j in range(i + 1, min(n, i + 4)):
                nxt = aligned_evs[j]
                if event_period_norm(nxt) != event_period_norm(ev):
                    break
                if is_fg_make(nxt) or nxt.get("action") in ("Steal", "Turnover"):
                    break
                if (nxt.get("action") == "Foul" and nxt.get("is_cu") != ev.get("is_cu")) or (
                    is_ft_event(nxt) and pl_i and str(nxt.get("player") or "").strip() == pl_i
                ):
                    is_and1[i] = True
                    break

    refined_sp = list(prior_sp)
    iso_weights = [1.0] * n

    for i, (lo, hi, c0) in sorted(search_windows.items()):
        ev = aligned_evs[i]
        pnorm = event_period_norm(ev)
        is_cu = bool(ev.get("is_cu"))
        act_low = str(ev.get("action") or "").lower()

        cu_hoop_p = cu_h1_hoop if pnorm == "1st Half" else cu_h2_hoop
        atk_side = cu_hoop_p if is_cu else ("right" if cu_hoop_p == "left" else "left")
        # On Block, action happens at the OPPONENT's attacking hoop (`def_side`)!
        target_side = ("right" if atk_side == "left" else "left") if "block" in act_low else atk_side

        # Update causal lower bound from `i - 1` if in same period
        if i > 0 and event_period_norm(aligned_evs[i - 1]) == pnorm:
            prev = aligned_evs[i - 1]
            prev_t = refined_sp[i - 1]
            if is_fg_make(ev) and is_fg_make(prev) and prev.get("is_cu") != ev.get("is_cu"):
                lo = max(lo, min(hi - 0.4, prev_t + 3.8))
            elif is_fg_make(ev) and prev.get("action") in ("Steal", "Block") and prev.get("is_cu") == ev.get("is_cu"):
                lo = max(lo, min(hi - 0.4, prev_t + 1.4))
            else:
                lo = max(lo, min(hi - 0.3, prev_t + 0.2))

        i0 = max(1, min(max_i10 - 1, int(math.floor(lo * 10.0))))
        i1 = max(i0 + 1, min(max_i10, int(math.ceil(hi * 10.0))))

        best_t = c0
        best_sc = -1e9
        for idx10 in range(i0, i1 + 1):
            t_cand = idx10 * 0.1
            hoop_v = float(left_z[idx10] if target_side == "left" else right_z[idx10])
            hoop_pos = max(-0.25, hoop_v)
            cz_v = float(center_z[idx10])
            cam_settle = float(np.clip(-1.6 * (cz_v + 0.15), -2.5, 0.0)) if cz_v > -0.15 else float(np.clip(-0.75 * cz_v, 0.0, 1.1))
            rv = float(rim_z[idx10])
            sv = float(swish_z[min(max_i10, idx10 + 1)])
            pv = float(pan_turn_z[min(max_i10, idx10 + 10)])
            wh_sl = wh_z[min(max_i10, idx10 + 3) : min(max_i10 + 1, idx10 + 13)]
            wh_after = float(np.max(wh_sl)) if len(wh_sl) else 0.0
            wh_onset = max(0.0, wh_after - 0.80 * max(0.0, float(wh_z[idx10])) - 1.4)
            led_v = float(led_at_splash[idx10]) if led_avail else 0.0

            if "foul" in act_low and "charge" not in act_low:
                sig = 0.85 * float(wh_z[idx10]) + 0.20 * hoop_pos
            elif "charge" in act_low:
                sig = 0.80 * wh_onset + 0.35 * hoop_pos + 0.30 * cam_settle + 0.25 * rv
            elif "steal" in act_low:
                sig = 0.38 * cz_v + 0.52 * pv + 0.20 * rv
            elif "block" in act_low:
                sig = 0.58 * hoop_pos + 0.42 * cam_settle + 0.48 * rv + 0.22 * wh_onset
            elif is_ft_event(ev):
                sig = 0.52 * sv + 0.35 * rv + 0.45 * led_v + 0.25 * hoop_pos
            else:
                wh_w = 0.55 if is_and1[i] else 0.06
                sig = 0.48 * hoop_pos + 0.55 * cam_settle + 0.54 * rv + 0.34 * sv + 0.32 * pv + 0.38 * led_v + wh_w * wh_onset

            prior_pen = -0.5 * ((t_cand - c0) / 2.35) ** 2
            sc = sig + prior_pen
            if sc > best_sc:
                best_sc = sc
                best_t = t_cand

        refined_sp[i] = round(best_t, 1)
        iso_weights[i] = 4.5 if is_highlight_eligible(ev) else 2.2

    # Enforce strict non-decreasing `splash_s` across the entire single-stream game (`0` inversions!)
    mono_sp = weighted_isotonic_non_decreasing(refined_sp, iso_weights)
    prev_sp_val = 1.0
    prev_s_val = 1
    for i, ev in enumerate(aligned_evs):
        sp_i = round(max(prev_sp_val, min(local_dur - 0.6, float(mono_sp[i]))), 1)
        s_i = int(math.floor(sp_i - 0.3))
        s_i = max(prev_s_val, min(int(math.floor(sp_i)), s_i))
        if sp_i - s_i > 1.4:
            s_i = max(prev_s_val, int(math.ceil(sp_i - 1.4)))
        ev["splash_s"] = sp_i
        ev["s"] = s_i
        ev["t"] = fmt_mmss(s_i)
        cu_hoop_ev = cu_h1_hoop if eff_periods[i] == "1st Half" else cu_h2_hoop
        ev["hoop_side"] = cu_hoop_ev if ev.get("is_cu") else ("right" if cu_hoop_ev == "left" else "left")
        prev_sp_val = sp_i
        prev_s_val = s_i

    # Calibrate exact H1 & H2 tipoff seconds on `mp4_path`
    whistles_list = [float(w["t"]) for w in aud.get("whistle_peaks", []) if float(w.get("z", 0)) >= 3.8]

    def _calibrate_half_tipoff(per_name: str, fallback_lead: float = 16.0) -> float:
        idxs_p = p_idxs.get(per_name, [])
        if not idxs_p:
            return 30.0
        if per_name == "1st Half" and (h1_w0 + best_d_h1) < 2.0:
            # Livestream started after 1st-half tipoff
            return 0.0
        first_sp = float(aligned_evs[idxs_p[0]]["splash_s"])
        # Check live game-clock back-projection on first 4 events if clock is between 18:30 and 19:58
        clk_ests: List[float] = []
        for idx_k in idxs_p[:5]:
            if pre_stream_flags[idx_k]:
                continue
            cs = parse_clock_sec(aligned_evs[idx_k].get("game_clock"))
            if cs is not None and 1110.0 <= cs <= 1199.0:
                elapsed = 1200.0 - cs
                clk_ests.append(float(aligned_evs[idx_k]["splash_s"]) - elapsed)
        if clk_ests:
            est = float(np.median(clk_ests))
            return round(max(2.0, min(first_sp - 2.0, est)), 1)
        cand_w = [w for w in whistles_list if (first_sp - 28.0) <= w <= (first_sp - 2.0)]
        if cand_w:
            return round(max(2.0, min(cand_w)), 1)
        return round(max(2.0, first_sp - fallback_lead), 1)

    local_tip_h1 = _calibrate_half_tipoff("1st Half", fallback_lead=16.0)
    local_tip_h2 = _calibrate_half_tipoff("2nd Half", fallback_lead=15.0)

    coarse_arr = np.array(coarse_scores, dtype=np.float64)
    corr_z = float((best_global_sc - np.median(coarse_arr)) / (1.4826 * np.median(np.abs(coarse_arr - np.median(coarse_arr))) + 1e-5))

    return {
        "aligned_events_local": aligned_evs,
        "pre_stream_flags": pre_stream_flags,
        "local_tipoff_sec": local_tip_h1,
        "local_p2_tipoff_sec": local_tip_h2,
        "delta_by_period": delta_by_period,
        "correlation_peak_z": round(corr_z, 2),
        "cu_h1_hoop": cu_h1_hoop,
        "cu_h2_hoop": cu_h2_hoop,
        "hoop_stats": hoop_stats,
    }


# ==============================================================================
# CONTACT SHEET RENDERER (SEEK LOCAL MP4, STAMP FULL-STREAM YOUTUBE TIMESTAMP)
# ==============================================================================

def render_yt_miss_contact_sheet(
    cap: cv2.VideoCapture,
    rim_s_local: float,
    slice_start: float,
    out_path: str,
    banner_title: str,
    hoop_side: str,
    calib: Dict[str, Any],
    tile_size: Tuple[int, int] = (336, 189),
    jpeg_quality: int = 82,
) -> Tuple[str, float]:
    """
    Renders a compact `2x3` (`1008x412`, JPEG quality 82, `< 105 KB/sheet` so 20 sheets `< 2.2 MB`)
    contact sheet around `rim_s_local` on `cap` while stamping full YouTube stream timestamps
    (`t_local + slice_start`) on every tile!
    Returns `(out_path, min_tile_mean_luma)` to guarantee 0 black frames.
    """
    offsets = (-1.65, -1.00, -0.45, 0.05, 0.65, 1.45)
    fw = int(calib.get("frame_width") or cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1280)
    fh = int(calib.get("frame_height") or cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 720)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps) if fps > 0 else 3600.0
    is_pan = calib.get("camera_mode") == "panning_cam"

    roi = calib.get("left_hoop_roi") if hoop_side == "left" else calib.get("right_hoop_roi")
    sb_roi = calib.get("scoreboard_roi")

    crop_w = int(round(fw * (0.76 if is_pan else 0.62)))
    crop_h = min(fh, int(round(crop_w * 9.0 / 16.0)))
    crop_w = min(fw, int(round(crop_h * 16.0 / 9.0)))

    if roi and not is_pan:
        hx = (roi[0] + roi[2]) // 2
        hy = (roi[1] + roi[3]) // 2
        inward = int(0.12 * fw) if hx < fw // 2 else -int(0.12 * fw)
        cx = hx + inward
        cy = hy + int(0.15 * fh)
    elif hoop_side == "left":
        cx = int(0.34 * fw) if not is_pan else int(0.45 * fw)
        cy = int(0.48 * fh)
    else:
        cx = int(0.66 * fw) if not is_pan else int(0.55 * fw)
        cy = int(0.48 * fh)

    cx1 = max(0, min(fw - crop_w, cx - crop_w // 2))
    cy1 = max(0, min(fh - crop_h, cy - crop_h // 2))
    cx2, cy2 = cx1 + crop_w, cy1 + crop_h

    tw, th = tile_size
    tiles: List[np.ndarray] = []
    lumas: List[float] = []
    stage_names = ("RELEASE-2", "RELEASE-1", "FLIGHT", "RIM-IMPACT", "REBOUND", "LED-CHECK")

    for idx, off in enumerate(offsets):
        t_local = max(0.3, min(max(1.0, dur - 0.4), rim_s_local + off))
        t_full = t_local + slice_start
        cap.set(cv2.CAP_PROP_POS_MSEC, t_local * 1000.0)
        ok, frame = cap.read()
        if (not ok or frame is None) and t_local > 1.0:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.2, t_local - 0.25) * 1000.0)
            ok, frame = cap.read()
        if not ok or frame is None:
            tile = np.zeros((th, tw, 3), dtype=np.uint8)
            lumas.append(0.0)
        else:
            lumas.append(float(np.mean(frame)))
            work = frame.copy()
            if roi and not is_pan:
                cv2.rectangle(work, (roi[0], roi[1]), (roi[2], roi[3]), (40, 185, 255), 2)
            sub = work[cy1:cy2, cx1:cx2]
            tile = cv2.resize(sub, (tw, th), interpolation=cv2.INTER_AREA)

            if sb_roi is not None:
                sx1, sy1, sx2, sy2 = [int(v) for v in sb_roi]
                sx1, sy1 = max(0, sx1), max(0, sy1)
                sx2, sy2 = min(fw, sx2), min(fh, sy2)
                if sx2 - sx1 >= 10 and sy2 - sy1 >= 8:
                    sb_crop = frame[sy1:sy2, sx1:sx2]
                    iw = min(116, max(76, int((sx2 - sx1) * 1.45)))
                    ih = min(72, max(42, int(iw * (sy2 - sy1) / max(1, sx2 - sx1))))
                    sb_ins = cv2.resize(sb_crop, (iw, ih), interpolation=cv2.INTER_LANCZOS4)
                    ix1 = 5 if hoop_side == "right" else (tw - iw - 5)
                    iy1 = 22
                    cv2.rectangle(tile, (ix1 - 1, iy1 - 1), (ix1 + iw + 1, iy1 + ih + 1), (35, 215, 255), 1)
                    tile[iy1 : iy1 + ih, ix1 : ix1 + iw] = sb_ins

        cv2.rectangle(tile, (0, 0), (tw, 19), (12, 16, 26), -1)
        mm, ss = divmod(int(round(t_full)), 60)
        lbl = _ascii_clean(f"F{idx+1} {stage_names[idx]} | {t_full:.1f}s ({mm:02d}:{ss:02d})")
        col = (70, 210, 255) if idx == 3 else (232, 238, 248)
        cv2.putText(tile, lbl, (5, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.35, col, 1, cv2.LINE_AA)
        tiles.append(tile)

    grid = np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:6])])
    banner = np.full((32, grid.shape[1], 3), (10, 14, 24), dtype=np.uint8)
    cv2.line(banner, (0, 30), (grid.shape[1], 30), (45, 195, 255), 2)
    cv2.putText(
        banner,
        _ascii_clean(banner_title)[:130],
        (8, 21),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.44,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    sheet = np.vstack([banner, grid])
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cv2.imwrite(out_path, sheet, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
    return out_path, (min(lumas) if lumas else 0.0)


# ==============================================================================
# STEP B: SINGLE-GAME FULL RUNNER (ALIGN -> MISS RECOVERY -> SHEETS -> SCHEMA)
# ==============================================================================

def _measure_live_5v5_floor_motion(
    cap: Optional[cv2.VideoCapture],
    rim_s_local: float,
    is_pan: bool,
) -> Tuple[float, float]:
    """
    Samples 4 pre-shot frames `[rim_s - 2.2s .. rim_s - 0.7s]` on `cap`, compensates for
    camera pan via phase correlation on the upper arena band, and returns
    `(moving_floor_px_frac, mean_pan_shift_px)`.
    Stationary Free-Throw lane lineups have `moving_floor_px_frac < 0.025` and `pan_shift < 3.5`.
    """
    if cap is None or not cap.isOpened():
        return (0.08, 0.0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps) if fps > 0 else 3600.0
    grays: List[np.ndarray] = []
    for off in (-2.20, -1.70, -1.20, -0.70):
        t_s = max(0.3, min(max(1.0, dur - 0.5), rim_s_local + off))
        cap.set(cv2.CAP_PROP_POS_MSEC, t_s * 1000.0)
        ok, fr = cap.read()
        if ok and fr is not None:
            g = cv2.cvtColor(cv2.resize(fr, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            grays.append(g.astype(np.float32))
    if len(grays) < 2:
        return (0.08, 0.0)

    mov_fracs: List[float] = []
    pan_shifts: List[float] = []
    for k in range(1, len(grays)):
        g0, g1 = grays[k - 1], grays[k]
        if is_pan:
            (dx, dy), _ = cv2.phaseCorrelate(g0[10:62, 24:296], g1[10:62, 24:296])
            pan_shifts.append(float(math.hypot(dx, dy)))
            mat = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
            g0_w = cv2.warpAffine(g0, mat, (320, 180), borderMode=cv2.BORDER_REPLICATE)
        else:
            pan_shifts.append(0.0)
            g0_w = g0
        floor_diff = np.abs(g1[72:158, 32:288] - g0_w[72:158, 32:288])
        mov_fracs.append(float(np.mean(floor_diff > 18.0)))
    return (float(np.mean(mov_fracs)), float(np.mean(pan_shifts)))


def postprocess_recovered_misses_yt(
    raw_rec_evs: List[Dict[str, Any]],
    aligned_events_local: List[Dict[str, Any]],
    av: Dict[str, Any],
    calib: Dict[str, Any],
    period_windows: Dict[Any, Any],
    cap: Optional[cv2.VideoCapture] = None,
) -> List[Dict[str, Any]]:
    """
    Post-processes Stage M1+M2 misses on YouTube games to eliminate:
      1. Putback tap-reversal duplicates (`FG Made` logged 1-3s before its own `OREB`).
      2. Running-clock Free-Throw rebounds (`0-for-2` / `1-of-2` FT trips after `Foul` or `FT Made`,
         impossible same-team shots right after committing a `Foul`, and stationary FT lane lineups).
      3. Overhead `24s` LED shot-clock glare & early backcourt transition snaps (`rim_s < prev_backcourt + 4.8s`
         or empty attacking half-court on `halfcourt_2hz`).
    """
    sorted_evs = sorted(aligned_events_local, key=_event_video_s)
    non_miss_evs = [e for e in sorted_evs if not is_miss_event(e)]
    ev_by_idx = {int(e.get("idx", -1)): e for e in sorted_evs}
    same_team_fg_makes = [
        (float(e["splash_s"]), ("cu" if e.get("is_cu") else "opp"))
        for e in sorted_evs
        if is_fg_make(e)
    ]
    make_times = [_event_rim_s(e) for e in sorted_evs if int(e.get("pts_added") or 0) >= 1]

    aud = av.get("audio", {})
    vis = av.get("visual", {})
    clang_z = aud.get("clang_z", np.zeros(1, dtype=np.float32))
    iron_z = aud.get("iron_clang_z", clang_z)
    court_mot = vis.get("court_mot_z", np.zeros(1, dtype=np.float32))
    v_fps = float(vis.get("fps") or 3.0)
    is_pan = calib.get("camera_mode") == "panning_cam"

    hm = vis.get("halfcourt_2hz", {})
    lf_raw = hm.get("left_floor_mot", np.zeros(0, dtype=np.float32))
    rf_raw = hm.get("right_floor_mot", np.zeros(0, dtype=np.float32))
    lk_raw = hm.get("left_key_mot", np.zeros(0, dtype=np.float32))
    rk_raw = hm.get("right_key_mot", np.zeros(0, dtype=np.float32))
    hm_fps = float(hm.get("fps") or 2.0)
    has_floor = (not is_pan) and lf_raw.size > 10 and rf_raw.size > 10
    if has_floor:
        lf_n = lf_raw / max(0.08, float(np.mean(lf_raw)))
        rf_n = rf_raw / max(0.08, float(np.mean(rf_raw)))
        lk_n = lk_raw / max(0.05, float(np.mean(lk_raw)))
        rk_n = rk_raw / max(0.05, float(np.mean(rk_raw)))
    else:
        lf_n = rf_n = lk_n = rk_n = np.zeros(1, dtype=np.float32)

    def _halfcourt_dom(t_lo: float, t_hi: float, hoop_side: str) -> Tuple[float, float]:
        if not has_floor:
            return (1.2, 0.8)
        l_d = 0.60 * float(np.mean(_window_slice(lf_n, hm_fps, t_lo, t_hi))) + 0.40 * float(
            np.mean(_window_slice(lk_n, hm_fps, t_lo, t_hi))
        )
        r_d = 0.60 * float(np.mean(_window_slice(rf_n, hm_fps, t_lo, t_hi))) + 0.40 * float(
            np.mean(_window_slice(rk_n, hm_fps, t_lo, t_hi))
        )
        return (l_d, r_d) if hoop_side == "left" else (r_d, l_d)

    p_wins_int = {int(k): tuple(v) for k, v in (period_windows or {}).items()}
    kept: List[Dict[str, Any]] = []

    for orig_m in raw_rec_evs:
        ev_m = copy.deepcopy(orig_m)
        rim_s = float(ev_m["rim_s"])
        tm_str = str(ev_m["team"])
        tm_cu = tm_str == "cu"
        per = int(ev_m.get("period") or 1)
        src = str(ev_m.get("source_mechanism") or "")
        hoop_side = str(ev_m.get("hoop_side") or "left")

        # 1) Putback tap-reversal deduplication
        if any(tm == tm_str and (m_sp - 1.2) <= rim_s <= (m_sp + 4.2) for m_sp, tm in same_team_fg_makes):
            continue

        # Locate linked rebound/block event if present
        reb_ev: Optional[Dict[str, Any]] = None
        lnk = str(ev_m.get("linked_rebound_play_key") or "")
        if "__ev_" in lnk:
            try:
                eidx = int(lnk.split("__ev_")[1].split("_")[0])
                reb_ev = ev_by_idx.get(eidx)
            except ValueError:
                reb_ev = None
        t_reb = _event_rim_s(reb_ev) if reb_ev is not None else (rim_s + 0.7)

        # 2) Post-Foul & Post-FT Free-Throw rebound rules
        priors = [
            p for p in sorted_evs
            if _norm_period(p.get("period")) == per and 0.25 < (t_reb - _event_rim_s(p)) <= 45.0
        ]
        last_ev = priors[-1] if priors else None
        if src == "rebound_anchored" and last_ev is not None:
            l_act = str(last_ev.get("action") or "")
            l_cu = bool(last_ev.get("is_cu"))
            l_pts = int(last_ev.get("pts_added") or 0)
            dt_last = t_reb - _event_rim_s(last_ev)

            if "Foul" in l_act and "Charge" not in l_act:
                # Foul team never retains ball; <4.5s is fouled shot whistle; 23.5..35s on 24s clock is 0-for-2 FT trip
                if (l_cu == tm_cu and dt_last <= 32.0) or dt_last < 4.5 or (23.5 <= dt_last <= 35.0):
                    continue
                if cap is not None:
                    mov_frac, pan_px = _measure_live_5v5_floor_motion(cap, rim_s, is_pan)
                    if mov_frac < 0.036 and pan_px < 3.8:
                        continue
            elif l_pts == 1 or is_ft_event(last_ev):
                # Same team after FT Made with zero intervening events is a missed subsequent FT
                if (l_cu == tm_cu and dt_last <= 24.0) or dt_last < 4.8:
                    continue
                if cap is not None:
                    mov_frac, pan_px = _measure_live_5v5_floor_motion(cap, rim_s, is_pan)
                    if mov_frac < 0.036 and pan_px < 3.8:
                        continue

        # Also check stationary formation when pre-shot court motion is very quiet
        if cap is not None and court_mot.size > 5:
            cm_sl = _window_slice(court_mot, v_fps, rim_s - 2.8, rim_s - 0.7)
            cm_pre = float(np.mean(cm_sl)) if cm_sl.size > 0 else 0.0
            if cm_pre < -0.15:
                mov_frac, pan_px = _measure_live_5v5_floor_motion(cap, rim_s, is_pan)
                if mov_frac < 0.020 and pan_px < 2.5:
                    continue

        # 3) Backcourt transition floor (`>= +4.6s`) & active attacking half-court occupancy gate
        if src in ("rebound_anchored", "block_anchored"):
            min_rim_s = 2.0
            for ep in priors:
                ep_sp = _event_rim_s(ep)
                dt_ep = t_reb - ep_sp
                if dt_ep > 16.0:
                    continue
                ep_act = str(ep.get("action") or "")
                ep_cu = bool(ep.get("is_cu"))
                ep_pts = int(ep.get("pts_added") or 0)
                if ep_pts >= 1 and ep_cu != tm_cu:
                    min_rim_s = max(min_rim_s, ep_sp + 4.8)
                elif ep_act == "Turnover" and ep_cu != tm_cu:
                    min_rim_s = max(min_rim_s, ep_sp + 4.2)
                elif ep_act == "Steal" and ep_cu == tm_cu:
                    min_rim_s = max(min_rim_s, ep_sp + 3.6)
                elif ep_act == "Rebound":
                    if ep_cu != tm_cu:
                        min_rim_s = max(min_rim_s, ep_sp + 4.2)
                    else:
                        atk_prev, def_prev = _halfcourt_dom(ep_sp - 1.2, ep_sp + 0.8, hoop_side)
                        if dt_ep >= 4.2 or (has_floor and def_prev > 1.15 * atk_prev):
                            min_rim_s = max(min_rim_s, ep_sp + 4.6)
                        else:
                            min_rim_s = max(min_rim_s, ep_sp + 1.4)

            atk_cur, def_cur = _halfcourt_dom(rim_s - 1.4, rim_s + 0.5, hoop_side)
            needs_repin = (rim_s < min_rim_s) or (has_floor and (atk_cur < 0.50 or atk_cur < 0.78 * def_cur))
            if needs_repin:
                lo_g = max(min_rim_s, t_reb - 5.0)
                hi_g = t_reb + 1.0
                if lo_g > hi_g:
                    continue
                grid_c = np.arange(lo_g, hi_g + 0.05, 0.15, dtype=np.float32)
                best_t: Optional[float] = None
                best_sc = -1e9
                for ct in grid_c:
                    ctf = float(ct)
                    if any(abs(ctf - tm_m) <= 2.3 for tm_m in make_times):
                        continue
                    atk_c, def_c = _halfcourt_dom(ctf - 1.3, ctf + 0.5, hoop_side)
                    if has_floor and (atk_c < 0.48 or atk_c < 0.75 * def_c):
                        continue
                    ic_sl = _window_slice(iron_z, 10.0, ctf - 0.15, ctf + 0.15)
                    bc_sl = _window_slice(clang_z, 10.0, ctf - 0.15, ctf + 0.15)
                    ic_v = float(np.max(ic_sl)) if ic_sl.size > 0 else 0.0
                    bc_v = float(np.max(bc_sl)) if bc_sl.size > 0 else 0.0
                    pr_v = -0.16 * (((ctf - (t_reb - 1.2)) / 2.2) ** 2)
                    sc_v = 0.68 * ic_v + 0.38 * bc_v + 0.45 * min(2.5, atk_c) + pr_v
                    if sc_v > best_sc:
                        best_sc = sc_v
                        best_t = ctf
                if best_t is None:
                    continue
                ev_m["rim_s"] = round(best_t, 2)
                ev_m["video_s"] = round(max(2.0, best_t - 0.7), 1)
                if p_wins_int:
                    ev_m["clock"] = format_clock_for_video_s(ev_m["video_s"], per, p_wins_int, non_miss_evs)
        elif has_floor:
            atk_b, def_b = _halfcourt_dom(rim_s - 1.5, rim_s + 0.5, hoop_side)
            if atk_b < 0.58 or atk_b < 0.88 * def_b:
                continue

        kept.append(ev_m)

    # Enforce >= 1.5s physical separation between consecutive misses by the same team
    kept.sort(key=lambda x: float(x["rim_s"]))
    deduped: List[Dict[str, Any]] = []
    for ev_m in kept:
        if deduped and deduped[-1]["team"] == ev_m["team"] and (float(ev_m["rim_s"]) - float(deduped[-1]["rim_s"])) < 1.5:
            lnk = str(ev_m.get("linked_rebound_play_key") or "")
            reb_ev = None
            if "__ev_" in lnk:
                try:
                    reb_ev = ev_by_idx.get(int(lnk.split("__ev_")[1].split("_")[0]))
                except ValueError:
                    reb_ev = None
            t_reb2 = _event_rim_s(reb_ev) if reb_ev is not None else float(ev_m["rim_s"])
            min_r2 = float(deduped[-1]["rim_s"]) + 1.6
            if t_reb2 >= min_r2 - 0.3:
                new_r2 = min(t_reb2 + 0.2, max(min_r2, t_reb2 - 0.5))
                ev_m["rim_s"] = round(new_r2, 2)
                ev_m["video_s"] = round(max(2.0, new_r2 - 0.7), 1)
            else:
                continue
        deduped.append(ev_m)
    return deduped


def select_two_representative_sheets(
    rec_evs: List[Dict[str, Any]],
    av: Optional[Dict[str, Any]] = None,
    aligned_events_local: Optional[List[Dict[str, Any]]] = None,
    calib: Optional[Dict[str, Any]] = None,
    cap: Optional[cv2.VideoCapture] = None,
) -> List[Dict[str, Any]]:
    """
    Selects up to 2 crisp Campbell United missed shot attempts (1 in H1 and 1 in H2
    when available), ranking by LED-immune `halfcourt_2hz` attacking floor occupancy across
    `F1..F6`, clean distance from Foul/FT/backcourt events, and verified 5v5 frame motion!
    """
    cu_recs = [e for e in rec_evs if e["team"] == "cu"]
    pool = cu_recs if len(cu_recs) >= 2 else rec_evs
    if len(pool) <= 2:
        return list(pool)

    aud = (av or {}).get("audio") or {}
    vis = (av or {}).get("visual") or {}
    iron_z = aud.get("iron_clang_z", aud.get("clang_z"))
    is_pan = (calib or {}).get("camera_mode") == "panning_cam"
    hm = vis.get("halfcourt_2hz") or {}
    lf_raw = hm.get("left_floor_mot", np.zeros(0, dtype=np.float32))
    rf_raw = hm.get("right_floor_mot", np.zeros(0, dtype=np.float32))
    lk_raw = hm.get("left_key_mot", np.zeros(0, dtype=np.float32))
    rk_raw = hm.get("right_key_mot", np.zeros(0, dtype=np.float32))
    hm_fps = float(hm.get("fps") or 2.0)
    has_floor = (not is_pan) and lf_raw.size > 10 and rf_raw.size > 10
    if has_floor:
        lf_n = lf_raw / max(0.08, float(np.mean(lf_raw)))
        rf_n = rf_raw / max(0.08, float(np.mean(rf_raw)))
        lk_n = lk_raw / max(0.05, float(np.mean(lk_raw)))
        rk_n = rk_raw / max(0.05, float(np.mean(rk_raw)))
    else:
        lf_n = rf_n = lk_n = rk_n = np.zeros(1, dtype=np.float32)

    sorted_pbp = sorted(aligned_events_local or [], key=_event_video_s)

    def _tile_floor_stats(e: Dict[str, Any]) -> Tuple[int, float]:
        if not has_floor:
            return (1, 1.2)
        rs = float(e["rim_s"])
        side = str(e.get("hoop_side") or "left")
        l_early = 0.60 * float(np.mean(_window_slice(lf_n, hm_fps, rs - 1.8, rs - 0.3))) + 0.40 * float(
            np.mean(_window_slice(lk_n, hm_fps, rs - 1.8, rs - 0.3))
        )
        r_early = 0.60 * float(np.mean(_window_slice(rf_n, hm_fps, rs - 1.8, rs - 0.3))) + 0.40 * float(
            np.mean(_window_slice(rk_n, hm_fps, rs - 1.8, rs - 0.3))
        )
        l_late = 0.60 * float(np.mean(_window_slice(lf_n, hm_fps, rs - 0.3, rs + 1.2))) + 0.40 * float(
            np.mean(_window_slice(lk_n, hm_fps, rs - 0.3, rs + 1.2))
        )
        r_late = 0.60 * float(np.mean(_window_slice(rf_n, hm_fps, rs - 0.3, rs + 1.2))) + 0.40 * float(
            np.mean(_window_slice(rk_n, hm_fps, rs - 0.3, rs + 1.2))
        )
        atk_e, def_e = (l_early, r_early) if side == "left" else (r_early, l_early)
        atk_l, def_l = (l_late, r_late) if side == "left" else (r_late, l_late)
        ok = 1 if (atk_e >= 0.85 and atk_l >= 0.85 and atk_e >= 1.25 * def_e and atk_l >= 1.25 * def_l) else 0
        return (ok, 0.55 * min(2.5, atk_e) + 0.45 * min(2.5, atk_l))

    def _pbp_clean_flags(e: Dict[str, Any]) -> Tuple[int, int]:
        rs = float(e["rim_s"])
        per = int(e.get("period") or 1)
        no_foul_ft = 1
        settled = 1
        for p in sorted_pbp:
            if _norm_period(p.get("period")) != per:
                continue
            dt = rs - _event_rim_s(p)
            act = str(p.get("action") or "")
            if -3.0 <= dt <= 36.0 and ("Foul" in act or int(p.get("pts_added") or 0) == 1 or is_ft_event(p)):
                no_foul_ft = 0
            if 0.0 <= dt < 6.4 and (act in ("Rebound", "Steal", "Turnover") or int(p.get("pts_added") or 0) >= 1):
                settled = 0
        return (no_foul_ft, settled)

    def _clang_peak(e: Dict[str, Any]) -> float:
        if iron_z is None or len(iron_z) < 4:
            return 1.0
        sl = _window_slice(iron_z, 10.0, float(e["rim_s"]) - 0.3, float(e["rim_s"]) + 0.3)
        return float(np.max(sl)) if sl.size > 0 else 1.0

    h1 = [e for e in pool if int(e.get("period") or 1) == 1]
    h2 = [e for e in pool if int(e.get("period") or 1) >= 2]

    def _pick_best(cands: List[Dict[str, Any]], prefer_collab: bool = False) -> Dict[str, Any]:
        mid = cands[1:-1] if len(cands) >= 4 else cands

        def _sc(e: Dict[str, Any]) -> Tuple[int, int, int, int, int, float]:
            is_cu_flag = 1 if e["team"] == "cu" else 0
            has_reb = 1 if e.get("linked_rebound_play_key") else 0
            no_foul_ft, settled = _pbp_clean_flags(e)
            fl_ok, fl_val = _tile_floor_stats(e)
            collab_b = 0.15 if (prefer_collab and e.get("attribution_tier") == "NEEDS_COLLAB_VERIFY") else 0.0
            tie = fl_val + 0.20 * min(3.5, max(0.0, _clang_peak(e))) + float(e.get("confidence") or 0.4) + collab_b
            return (is_cu_flag, no_foul_ft, fl_ok, settled, has_reb, tie)

        ranked = sorted(mid, key=_sc, reverse=True)
        if cap is not None and cap.isOpened():
            for cand in ranked:
                mov_f, pan_px = _measure_live_5v5_floor_motion(cap, float(cand["rim_s"]), is_pan)
                if mov_f >= 0.040 or (is_pan and pan_px >= 4.2):
                    return cand
        return ranked[0]

    if h1 and h2:
        return [_pick_best(h1, prefer_collab=True), _pick_best(h2, prefer_collab=False)]

    return [pool[len(pool) // 3], pool[(2 * len(pool)) // 3]]


def build_miss_recovery_game_entry(
    slug: str,
    gid: int,
    season_short: str,
    opponent: str,
    regime: str,
    aligned_events_local: List[Dict[str, Any]],
    raw_game_data: Dict[str, Any],
    resolver: Dict[str, Any],
    miss_res: Dict[str, Any],
    av: Dict[str, Any],
    slice_start: float,
    sheets_dir: str,
    sheet_prefix: str,
    mp4_path: str,
) -> Dict[str, Any]:
    """
    Converts `run_single_game_miss_recovery` output into the exact schema of
    `pbp_v2_miss_recovery_10g.json["games"][slug]` (plus full-stream YouTube timestamps
    and `miss_yt1_*.jpg` contact sheets).
    """
    short_slug = slug.split("_CU_vs_")[-1].lower().replace("'", "").replace(" ", "_")

    # Evict any prior sheets for this exact `(sheet_prefix, gid)` so re-runs stay strictly <= 2 sheets/game
    os.makedirs(sheets_dir, exist_ok=True)
    stale_prefix = f"{sheet_prefix}_g{gid}_"
    for existing_f in os.listdir(sheets_dir):
        if existing_f.startswith(stale_prefix) and existing_f.lower().endswith(".jpg"):
            try:
                os.remove(os.path.join(sheets_dir, existing_f))
            except OSError:
                pass

    cap = cv2.VideoCapture(mp4_path)
    try:
        rec_evs = postprocess_recovered_misses_yt(
            raw_rec_evs=miss_res["recovered_events"],
            aligned_events_local=aligned_events_local,
            av=av,
            calib=miss_res["calib"],
            period_windows=miss_res.get("period_windows") or {},
            cap=cap,
        )
        # Render 2 contact sheets from `mp4_path` using LOCAL `rim_s` BEFORE shifting timestamps!
        sheet_targets = select_two_representative_sheets(
            rec_evs,
            av=av,
            aligned_events_local=aligned_events_local,
            calib=miss_res["calib"],
            cap=cap,
        )
        target_keys = {e["play_key"] for e in sheet_targets}

        for ev_m in rec_evs:
            if ev_m["play_key"] not in target_keys:
                continue
            full_vs = round(float(ev_m["video_s"]) + slice_start, 1)
            fname = f"{sheet_prefix}_g{gid}_{short_slug}_p{ev_m['period']}_t{int(round(full_vs))}s_{ev_m['team']}.jpg"
            out_jpg = os.path.join(sheets_dir, fname)
            banner = (
                f"{slug} | P{ev_m['period']} {ev_m['clock']} (YT t={full_vs:.1f}s) | "
                f"{ev_m['player']} {ev_m['shot_value']}PT MISS [{ev_m['attribution_tier']}]"
            )
            _, min_luma = render_yt_miss_contact_sheet(
                cap=cap,
                rim_s_local=float(ev_m["rim_s"]),
                slice_start=slice_start,
                out_path=out_jpg,
                banner_title=banner,
                hoop_side=ev_m["hoop_side"],
                calib=miss_res["calib"],
                jpeg_quality=82,
            )
            if min_luma < 5.0:
                raise RuntimeError(f"Black frame detected in contact sheet {out_jpg} (min_luma={min_luma:.2f})!")
            ev_m["contact_sheet"] = f"data/vlm_miss_sheets/{fname}"
    finally:
        cap.release()

    # Apply `+ slice_start` to ALL recovered miss timestamps (`video_s`, `rim_s`, `s`, `splash_s`, `t`, `play_key`, `linked_rebound_play_key`)!
    clean_rec_list: List[Dict[str, Any]] = []
    for seq_k, ev_m in enumerate(rec_evs, start=1):
        full_vs = round(float(ev_m["video_s"]) + slice_start, 1)
        full_rim_s = round(float(ev_m["rim_s"]) + slice_start, 2)
        s_int = max(1, int(round(full_vs)))
        play_key = f"{slug}__cv_miss_{seq_k:03d}_{int(round(full_vs * 10))}"

        linked_key = ev_m.get("linked_rebound_play_key")
        if linked_key and slice_start > 0 and "__ev_" in linked_key:
            parts = linked_key.rsplit("_", 1)
            if len(parts) == 2 and parts[1].isdigit():
                linked_key = f"{parts[0]}_{int(round(int(parts[1]) + slice_start))}"

        clean_rec_list.append(
            {
                "play_key": play_key,
                "team": ev_m["team"],
                "player": ev_m["player"],
                "canonical_player": ev_m["canonical_player"],
                "candidate_players": ev_m["candidate_players"],
                "attribution_tier": ev_m["attribution_tier"],
                "confidence": ev_m["confidence"],
                "shot_value": ev_m["shot_value"],
                "period": ev_m["period"],
                "clock": ev_m["clock"],
                "video_s": full_vs,
                "rim_s": full_rim_s,
                "s": s_int,
                "splash_s": full_vs,
                "t": fmt_mmss(s_int),
                "hoop_side": ev_m["hoop_side"],
                "linked_rebound_play_key": linked_key,
                "source_mechanism": ev_m.get("source_mechanism"),
                "desc": ev_m["desc"],
                "contact_sheet": ev_m["contact_sheet"],
            }
        )

    # Compute exact team & per-player shooting totals (`FGM <= FGA`, `3PM <= 3PA`, `FG% <= 100%`)
    bx = raw_game_data.get("boxscore", [])
    cu_rows = [b for b in bx if "campbell" in str(b.get("team_name", "")).lower() and is_active_box_row(b)]
    op_rows = [b for b in bx if "campbell" not in str(b.get("team_name", "")).lower() and is_active_box_row(b)]

    cu_fta_est, opp_fta_est, player_fta_map = _estimate_ft_attempts_from_timeline(
        aligned_events_local, bx, regime, resolver
    )

    cu_recs = [e for e in clean_rec_list if e["team"] == "cu"]
    op_recs = [e for e in clean_rec_list if e["team"] == "opp"]

    rec_by_player: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev_m in cu_recs:
        if ev_m["canonical_player"]:
            rec_by_player[ev_m["canonical_player"]].append(ev_m)

    player_shooting: Dict[str, Any] = {}
    g_cu_fgm = 0
    g_cu_2pm = 0
    g_cu_3pm = 0
    g_cu_ftm = 0

    for b in cu_rows:
        stat_tot = (
            int(b.get("points") or 0)
            + int(b.get("rebounds") or 0)
            + int(b.get("assists") or 0)
            + int(b.get("steals") or 0)
            + int(b.get("blocks") or 0)
            + int(b.get("turnovers") or 0)
            + int(b.get("fouls") or 0)
            + int(b.get("fga") or 0)
            + int(b.get("seconds_played") or 0)
        )
        if stat_tot == 0:
            continue
        canon, _ = resolver["to_canonical"](b.get("player_id"), b.get("jersey_number"), b.get("name"))
        if not canon:
            continue

        pts = int(b.get("points") or 0)
        fgm = int(b.get("fgm") or 0)
        threepm = int(b.get("three_pm") or 0)
        twopm = max(0, fgm - threepm)
        ftm = int(b.get("ftm") or 0)
        fta = max(ftm, int(player_fta_map.get(canon, ftm)))

        p_recs = rec_by_player.get(canon, [])
        cv_m_3 = sum(1 for x in p_recs if int(x["shot_value"]) == 3)
        cv_m_2 = sum(1 for x in p_recs if int(x["shot_value"]) == 2)

        twopa = twopm + cv_m_2
        threepa = threepm + cv_m_3
        fga = twopa + threepa
        cv_m = cv_m_2 + cv_m_3

        ts_den = 2.0 * (fga + 0.44 * fta)
        player_shooting[canon] = {
            "gp": 1,
            "pts": pts,
            "fgm": fgm,
            "fga": fga,
            "twopm": twopm,
            "twopa": twopa,
            "threepm": threepm,
            "threepa": threepa,
            "ftm": ftm,
            "fta": fta,
            "fg_pct": _pct(fgm, fga),
            "three_pct": _pct(threepm, threepa),
            "efg_pct": _pct(fgm + 0.5 * threepm, fga),
            "ts_pct": round(100.0 * pts / ts_den, 1) if ts_den > 0 else None,
            "logged_misses": 0,
            "cv_recovered_misses": cv_m,
        }

        g_cu_fgm += fgm
        g_cu_2pm += twopm
        g_cu_3pm += threepm
        g_cu_ftm += ftm

    g_cu_cv_m3 = sum(1 for x in cu_recs if int(x["shot_value"]) == 3)
    g_cu_3pa = g_cu_3pm + g_cu_cv_m3
    g_cu_fga = g_cu_fgm + len(cu_recs)
    g_cu_2pa = max(g_cu_2pm, g_cu_fga - g_cu_3pa)
    g_cu_pts = g_cu_2pm * 2 + g_cu_3pm * 3 + g_cu_ftm
    cu_ts_den = 2.0 * (g_cu_fga + 0.44 * cu_fta_est)

    g_op_fgm = sum(int(b.get("fgm") or 0) for b in op_rows)
    g_op_3pm = sum(int(b.get("three_pm") or 0) for b in op_rows)
    g_op_ftm = sum(int(b.get("ftm") or 0) for b in op_rows)
    g_op_cv_m3 = sum(1 for x in op_recs if int(x["shot_value"]) == 3)
    g_op_fga = g_op_fgm + len(op_recs)
    g_op_3pa = g_op_3pm + g_op_cv_m3
    g_op_pts = (g_op_fgm - g_op_3pm) * 2 + g_op_3pm * 3 + g_op_ftm
    op_ts_den = 2.0 * (g_op_fga + 0.44 * opp_fta_est)

    shifted_period_windows = {
        str(k): [round(float(v[0]) + slice_start, 1), round(float(v[1]) + slice_start, 1)]
        for k, v in (miss_res.get("period_windows") or {}).items()
    }

    return {
        "game_id": gid,
        "season_short": season_short,
        "opponent": opponent,
        "regime": regime,
        "cu_h1_hoop": miss_res.get("cu_h1_hoop"),
        "cu_h2_hoop": miss_res.get("cu_h2_hoop"),
        "hoop_stats": miss_res.get("hoop_stats"),
        "period_windows": shifted_period_windows,
        "extract_runtime_s": miss_res.get("extract_runtime_s"),
        "cu_fgm": g_cu_fgm,
        "cu_fga": g_cu_fga,
        "cu_2pm": g_cu_2pm,
        "cu_2pa": g_cu_2pa,
        "cu_3pm": g_cu_3pm,
        "cu_3pa": g_cu_3pa,
        "cu_ftm": g_cu_ftm,
        "cu_fta_est": cu_fta_est,
        "cu_fg_pct": _pct(g_cu_fgm, g_cu_fga),
        "cu_3pt_pct": _pct(g_cu_3pm, g_cu_3pa),
        "cu_efg_pct": _pct(g_cu_fgm + 0.5 * g_cu_3pm, g_cu_fga),
        "cu_ts_pct": round(100.0 * g_cu_pts / cu_ts_den, 1) if cu_ts_den > 0 else 0.0,
        "opp_fgm": g_op_fgm,
        "opp_fga": g_op_fga,
        "opp_3pm": g_op_3pm,
        "opp_3pa": g_op_3pa,
        "opp_ftm": g_op_ftm,
        "opp_fta_est": opp_fta_est,
        "opp_fg_pct": _pct(g_op_fgm, g_op_fga),
        "opp_3pt_pct": _pct(g_op_3pm, g_op_3pa),
        "opp_efg_pct": _pct(g_op_fgm + 0.5 * g_op_3pm, g_op_fga),
        "opp_ts_pct": round(100.0 * g_op_pts / op_ts_den, 1) if op_ts_den > 0 else 0.0,
        "player_shooting": player_shooting,
        "recovered_miss_events": clean_rec_list,
        "recovered_events": clean_rec_list,
    }


def process_single_yt_game(
    game_cfg: Dict[str, Any],
    bundle: Dict[str, Any],
    manifest_games: Dict[str, Any],
    resolver: Dict[str, Any],
    cache_dir: str,
    sheets_dir: str,
    sheet_prefix: str = "miss_yt1",
    preexisting_mp4: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Downloads 1 YouTube game (or slice), aligns wall-clock PBP, refines highlights, runs
    3-Stage Miss Recovery, renders 2 contact sheets, shifts multi-stream timestamps by
    `+ slice_start`, and ALWAYS deletes temporary `.mp4` and `.pkl` files in `finally:`.
    """
    gid = int(game_cfg["game_id"])
    slug = str(game_cfg["slug"])
    yt_id = str(game_cfg["yt_id"])
    slice_start = float(game_cfg.get("slice_start") or 0.0)
    slice_end = game_cfg.get("slice_end")

    m_row = manifest_games.get(str(gid), {})
    b_entry = bundle[slug]
    cfg = b_entry.get("config", {})
    regime = str(game_cfg.get("regime") or cfg.get("pbp_regime") or "REGIME_B_LIVE_MAKES_ONLY")
    season_short = str(cfg.get("season_short") or m_row.get("season") or "")
    opponent = str(cfg.get("opp_team_name") or m_row.get("opp_team_name") or "Opponent")
    yt_channel = str(m_row.get("yt_channel") or "majestichoops")

    raw_path = os.path.join(REPO_ROOT, "data", "cu_raw_seasons", "games", f"game_{gid}.json")
    with open(raw_path, encoding="utf-8") as f:
        raw_g = json.load(f)

    mp4_path: Optional[str] = None
    try:
        if preexisting_mp4 and os.path.exists(preexisting_mp4):
            mp4_path = preexisting_mp4
            dl_s = 0.0
        else:
            mp4_path, dl_s = download_youtube_game_mp4(
                yt_id=yt_id,
                gid=gid,
                cache_dir=cache_dir,
                slice_start=slice_start,
                slice_end=slice_end,
            )

        mp4_mb = round(os.path.getsize(mp4_path) / (1024 * 1024), 1)
        print(f"[{slug}] Downloaded {mp4_mb} MB in {dl_s:.1f}s (slice_start={slice_start}s)", flush=True)

        # Extract Stage 1+2A AV tracks ONCE into private scratch cache_dir (evicted in finally!)
        calib, av, extract_s = load_or_extract_game_av(slug, mp4_path, av_cache_dir=cache_dir)

        # Step A: Align wall-clock PBP & refine highlight splashes on `mp4_path`
        align_out = align_and_refine_events_on_local_mp4(
            slug=slug,
            events=b_entry["events"],
            raw_game_data=raw_g,
            mp4_path=mp4_path,
            calib=calib,
            av=av,
            yt_channel=yt_channel,
            is_multigame_stream=bool(game_cfg.get("is_multigame_stream")),
        )
        aligned_local = align_out["aligned_events_local"]
        pre_flags = align_out.get("pre_stream_flags") or [False] * len(aligned_local)
        recorded_aligned_local = [e for k, e in enumerate(aligned_local) if not pre_flags[k]]
        if len(recorded_aligned_local) < 10:
            recorded_aligned_local = aligned_local

        # Step B: Run 3-Stage Miss Recovery on `mp4_path` using newly aligned recorded in-video events!
        spec = {
            "slug": slug,
            "game_id": gid,
            "season_short": season_short,
            "opponent": opponent,
            "regime": regime,
            "rel_video": mp4_path,
        }
        orig_infer_hoops = _mre.infer_attacking_hoops_from_makes
        _mre.infer_attacking_hoops_from_makes = infer_per_half_attacking_hoops
        try:
            miss_res = run_single_game_miss_recovery(
                game_spec=spec,
                bundle_events=recorded_aligned_local,
                raw_game_data=raw_g,
                resolver=resolver,
                video_path=mp4_path,
                av_cache_dir=cache_dir,
                blind_holdout=False,
                vlm_sheet_overrides=None,
            )
        finally:
            _mre.infer_attacking_hoops_from_makes = orig_infer_hoops

        # Build `miss_recovery_game_entry` & render 2 `miss_yt1_*.jpg` contact sheets
        miss_entry = build_miss_recovery_game_entry(
            slug=slug,
            gid=gid,
            season_short=season_short,
            opponent=opponent,
            regime=regime,
            aligned_events_local=aligned_local,
            raw_game_data=raw_g,
            resolver=resolver,
            miss_res=miss_res,
            av=av,
            slice_start=slice_start,
            sheets_dir=sheets_dir,
            sheet_prefix=sheet_prefix,
            mp4_path=mp4_path,
        )

        # Build full-stream `aligned_existing_events` (+ slice_start) with 0 inversions!
        aligned_existing_events: List[Dict[str, Any]] = []
        prev_sp_full = 1.0
        prev_s_full = 1
        for ev in aligned_local:
            sp_full = round(max(prev_sp_full, float(ev["splash_s"]) + slice_start), 1)
            s_full = int(math.floor(sp_full - 0.3))
            s_full = max(prev_s_full, min(int(math.floor(sp_full)), s_full))
            if sp_full - s_full > 1.4:
                s_full = max(prev_s_full, int(math.ceil(sp_full - 1.4)))
            aligned_existing_events.append(
                {
                    "idx": int(ev["idx"]),
                    "statlog_id": ev.get("statlog_id"),
                    "s": int(s_full),
                    "splash_s": sp_full,
                }
            )
            prev_sp_full = sp_full
            prev_s_full = s_full

        cal_tip_h1 = round(float(align_out["local_tipoff_sec"]) + slice_start, 1)
        cal_tip_h2 = round(float(align_out["local_p2_tipoff_sec"]) + slice_start, 1)

        print(
            f"[{slug}] Aligned {len(aligned_existing_events)} evs (corr_z={align_out['correlation_peak_z']}, "
            f"tip={cal_tip_h1}s, p2={cal_tip_h2}s, hoops={align_out['cu_h1_hoop']}/{align_out['cu_h2_hoop']}) | "
            f"Recovered {len(miss_entry['recovered_miss_events'])} misses -> "
            f"CU {miss_entry['cu_fgm']}/{miss_entry['cu_fga']} ({miss_entry['cu_fg_pct']}% FG, {miss_entry['cu_ts_pct']}% TS) | "
            f"OPP {miss_entry['opp_fgm']}/{miss_entry['opp_fga']} ({miss_entry['opp_fg_pct']}% FG)",
            flush=True,
        )

        return {
            "game_id": gid,
            "game_slug": slug,
            "yt_id": yt_id,
            "is_multigame_stream": bool(game_cfg.get("is_multigame_stream")),
            "slice_start": slice_start,
            "calibrated_tipoff_sec": cal_tip_h1,
            "calibrated_p2_tipoff_sec": cal_tip_h2,
            "alignment_diagnostics": {
                "delta_by_period_local": align_out["delta_by_period"],
                "correlation_peak_z": align_out["correlation_peak_z"],
                "cu_h1_hoop": align_out["cu_h1_hoop"],
                "cu_h2_hoop": align_out["cu_h2_hoop"],
                "download_mb": mp4_mb,
                "extract_runtime_s": extract_s,
            },
            "aligned_existing_events": aligned_existing_events,
            "miss_recovery_game_entry": miss_entry,
        }
    finally:
        if mp4_path and os.path.exists(mp4_path):
            try:
                os.remove(mp4_path)
            except OSError:
                pass
        clean_cache_dir(cache_dir)


def run_shard_batch(
    games_list: List[Dict[str, Any]],
    out_json_path: str,
    cache_dir: str,
    sheets_dir: str,
    shard_name: str = "shard1",
    sheet_prefix: str = "miss_yt1",
    only_gids: Optional[List[int]] = None,
    resume: bool = True,
    preexisting_map: Optional[Dict[int, str]] = None,
) -> Dict[str, Any]:
    with open(os.path.join(REPO_ROOT, "majestic_games_bundle.json"), encoding="utf-8") as f:
        bundle = json.load(f)
    with open(os.path.join(REPO_ROOT, "data", "cu_youtube_manifest.json"), encoding="utf-8") as f:
        manifest_games = json.load(f).get("matched_games", {})
    with open(os.path.join(REPO_ROOT, "data", "cu_franchise_roster.json"), encoding="utf-8") as f:
        roster_json = json.load(f)

    resolver = build_roster_resolver(roster_json)
    os.makedirs(sheets_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)

    games_out: Dict[str, Any] = {}
    if resume and os.path.exists(out_json_path):
        try:
            with open(out_json_path, encoding="utf-8") as f:
                prev = json.load(f)
            games_out.update(prev.get("games") or {})
        except Exception:
            pass

    for g_cfg in games_list:
        gid = int(g_cfg["game_id"])
        slug = str(g_cfg["slug"])
        if only_gids is not None and gid not in only_gids:
            continue
        if resume and only_gids is None and slug in games_out:
            print(f"[{slug}] Already present in {out_json_path}; skipping (--no-resume to force).", flush=True)
            continue

        pre_mp4 = (preexisting_map or {}).get(gid)
        entry = process_single_yt_game(
            game_cfg=g_cfg,
            bundle=bundle,
            manifest_games=manifest_games,
            resolver=resolver,
            cache_dir=cache_dir,
            sheets_dir=sheets_dir,
            sheet_prefix=sheet_prefix,
            preexisting_mp4=pre_mp4,
        )
        games_out[slug] = entry

        # Persist incremental checkpoint after every game
        ordered_games = {
            g["slug"]: games_out[g["slug"]]
            for g in games_list
            if g["slug"] in games_out
        }
        payload = {
            "shard": shard_name,
            "generated_at": datetime.now().isoformat(),
            "games_count": len(ordered_games),
            "games": ordered_games,
        }
        with open(out_json_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    clean_cache_dir(cache_dir)
    ordered_games = {
        g["slug"]: games_out[g["slug"]]
        for g in games_list
        if g["slug"] in games_out
    }
    final_payload = {
        "shard": shard_name,
        "generated_at": datetime.now().isoformat(),
        "games_count": len(ordered_games),
        "games": ordered_games,
    }
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(final_payload, f, indent=2, ensure_ascii=False)
    return final_payload


def repair_shard_json_offline(
    out_json_path: str,
    sheets_dir: str,
    target_gids: List[int],
    defective_sheets_to_drop: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Zero-network deterministic offline repair for `data/yt_batch1_shard1.json` when YouTube's
    anti-bot gate blocks re-downloading `.mp4` streams:
      - Fixes RecLeague same-hoop-both-halves P2 polarity (`gid=120` `hoops=(right, right)`).
      - Applies post-Foul / post-FT dead-ball Free-Throw rebound suppression (`gid=1931`, `gid=3943`, etc.).
      - Enforces backcourt-to-frontcourt transition floor (`rim_s >= prev_backcourt + 4.6s`, `gid=3833`, etc.)
        and minimum `>= 1.5s` same-team shot separation.
      - Removes un-re-rendered defective `.jpg` sheets and sets their `contact_sheet = None` while
        keeping all Gate-1-verified `miss_yt1_*.jpg` sheets intact.
      - Recomputes exact per-player & team shooting totals (`FGM/FGA`, `FG%`, `3P%`, `eFG%`, `TS%`).
    """
    with open(out_json_path, encoding="utf-8") as f:
        payload = json.load(f)
    with open(os.path.join(REPO_ROOT, "majestic_games_bundle.json"), encoding="utf-8") as f:
        bundle = json.load(f)
    with open(os.path.join(REPO_ROOT, "data", "cu_franchise_roster.json"), encoding="utf-8") as f:
        roster_json = json.load(f)
    resolver = build_roster_resolver(roster_json)

    drop_set = set(defective_sheets_to_drop or [])
    for rel_sh in drop_set:
        fname = os.path.basename(rel_sh)
        fpath = os.path.join(sheets_dir, fname)
        if os.path.exists(fpath):
            os.remove(fpath)

    games_dict = payload.get("games") or {}
    for slug, g_entry in games_dict.items():
        gid = int(g_entry["game_id"])
        if gid not in target_gids:
            continue

        me = g_entry["miss_recovery_game_entry"]
        regime = str(me.get("regime") or "REGIME_B_LIVE_MAKES_ONLY")
        raw_path = os.path.join(REPO_ROOT, "data", "cu_raw_seasons", "games", f"game_{gid}.json")
        with open(raw_path, encoding="utf-8") as f:
            raw_g = json.load(f)

        # Reconstruct full-stream aligned PBP timeline
        b_by_idx = {int(e["idx"]): e for e in bundle[slug]["events"]}
        aligned_full: List[Dict[str, Any]] = []
        for ae in g_entry["aligned_existing_events"]:
            be = copy.deepcopy(b_by_idx.get(int(ae["idx"]), {}))
            be["idx"] = int(ae["idx"])
            be["s"] = int(ae["s"])
            be["splash_s"] = float(ae["splash_s"])
            aligned_full.append(be)

        # Fix RecLeague same-hoop P2 polarity on gid=120
        if gid == 120:
            cu_h1 = str(me.get("cu_h1_hoop") or "right")
            me["cu_h2_hoop"] = cu_h1
            g_entry.setdefault("alignment_diagnostics", {})["cu_h2_hoop"] = cu_h1
            hs = dict(me.get("hoop_stats") or {})
            hs["same_hoop_both_halves"] = True
            me["hoop_stats"] = hs
            for r in me["recovered_events"]:
                if int(r.get("period") or 1) >= 2:
                    r["hoop_side"] = cu_h1 if r["team"] == "cu" else ("right" if cu_h1 == "left" else "left")

        repaired_recs = postprocess_recovered_misses_yt(
            raw_rec_evs=me["recovered_events"],
            aligned_events_local=aligned_full,
            av={},
            calib={"camera_mode": "panning_cam"},
            period_windows=me.get("period_windows") or {},
            cap=None,
        )

        clean_rec_list: List[Dict[str, Any]] = []
        for seq_k, ev_m in enumerate(repaired_recs, start=1):
            full_vs = round(float(ev_m["video_s"]), 1)
            full_rim_s = round(float(ev_m["rim_s"]), 2)
            s_int = max(1, int(round(full_vs)))
            play_key = f"{slug}__cv_miss_{seq_k:03d}_{int(round(full_vs * 10))}"
            cs_path = ev_m.get("contact_sheet")
            if cs_path and (cs_path in drop_set or os.path.basename(cs_path) in drop_set):
                cs_path = None
            if cs_path and not os.path.exists(os.path.join(REPO_ROOT, cs_path.replace("/", os.sep))):
                cs_path = None

            clean_rec_list.append(
                {
                    "play_key": play_key,
                    "team": ev_m["team"],
                    "player": ev_m["player"],
                    "canonical_player": ev_m["canonical_player"],
                    "candidate_players": ev_m["candidate_players"],
                    "attribution_tier": ev_m["attribution_tier"],
                    "confidence": ev_m["confidence"],
                    "shot_value": int(ev_m["shot_value"]),
                    "period": int(ev_m["period"]),
                    "clock": ev_m["clock"],
                    "video_s": full_vs,
                    "rim_s": full_rim_s,
                    "s": s_int,
                    "splash_s": full_vs,
                    "t": fmt_mmss(s_int),
                    "hoop_side": ev_m["hoop_side"],
                    "linked_rebound_play_key": ev_m.get("linked_rebound_play_key"),
                    "source_mechanism": ev_m.get("source_mechanism"),
                    "desc": ev_m["desc"],
                    "contact_sheet": cs_path,
                }
            )

        # Recompute exact boxscore + recovered miss shooting metrics
        bx = raw_g.get("boxscore", [])
        cu_rows = [b for b in bx if "campbell" in str(b.get("team_name", "")).lower() and is_active_box_row(b)]
        op_rows = [b for b in bx if "campbell" not in str(b.get("team_name", "")).lower() and is_active_box_row(b)]
        cu_fta_est = int(me.get("cu_fta_est") or 0)
        opp_fta_est = int(me.get("opp_fta_est") or 0)
        _, _, player_fta_map = _estimate_ft_attempts_from_timeline(aligned_full, bx, regime, resolver)

        cu_recs = [e for e in clean_rec_list if e["team"] == "cu"]
        op_recs = [e for e in clean_rec_list if e["team"] == "opp"]
        rec_by_player: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for ev_m in cu_recs:
            if ev_m["canonical_player"]:
                rec_by_player[ev_m["canonical_player"]].append(ev_m)

        player_shooting: Dict[str, Any] = {}
        g_cu_fgm = g_cu_2pm = g_cu_3pm = g_cu_ftm = 0
        for b in cu_rows:
            stat_tot = (
                int(b.get("points") or 0)
                + int(b.get("rebounds") or 0)
                + int(b.get("assists") or 0)
                + int(b.get("steals") or 0)
                + int(b.get("blocks") or 0)
                + int(b.get("turnovers") or 0)
                + int(b.get("fouls") or 0)
                + int(b.get("fga") or 0)
                + int(b.get("seconds_played") or 0)
            )
            if stat_tot == 0:
                continue
            canon, _ = resolver["to_canonical"](b.get("player_id"), b.get("jersey_number"), b.get("name"))
            if not canon:
                continue
            pts = int(b.get("points") or 0)
            fgm = int(b.get("fgm") or 0)
            threepm = int(b.get("three_pm") or 0)
            twopm = max(0, fgm - threepm)
            ftm = int(b.get("ftm") or 0)
            fta = max(ftm, int(player_fta_map.get(canon, ftm)))
            p_recs = rec_by_player.get(canon, [])
            cv_m_3 = sum(1 for x in p_recs if int(x["shot_value"]) == 3)
            cv_m_2 = sum(1 for x in p_recs if int(x["shot_value"]) == 2)
            twopa = twopm + cv_m_2
            threepa = threepm + cv_m_3
            fga = twopa + threepa
            ts_den = 2.0 * (fga + 0.44 * fta)
            player_shooting[canon] = {
                "gp": 1,
                "pts": pts,
                "fgm": fgm,
                "fga": fga,
                "twopm": twopm,
                "twopa": twopa,
                "threepm": threepm,
                "threepa": threepa,
                "ftm": ftm,
                "fta": fta,
                "fg_pct": _pct(fgm, fga),
                "three_pct": _pct(threepm, threepa),
                "efg_pct": _pct(fgm + 0.5 * threepm, fga),
                "ts_pct": round(100.0 * pts / ts_den, 1) if ts_den > 0 else None,
                "logged_misses": 0,
                "cv_recovered_misses": cv_m_2 + cv_m_3,
            }
            g_cu_fgm += fgm
            g_cu_2pm += twopm
            g_cu_3pm += threepm
            g_cu_ftm += ftm

        g_cu_cv_m3 = sum(1 for x in cu_recs if int(x["shot_value"]) == 3)
        g_cu_3pa = g_cu_3pm + g_cu_cv_m3
        g_cu_fga = g_cu_fgm + len(cu_recs)
        g_cu_2pa = max(g_cu_2pm, g_cu_fga - g_cu_3pa)
        g_cu_pts = g_cu_2pm * 2 + g_cu_3pm * 3 + g_cu_ftm
        cu_ts_den = 2.0 * (g_cu_fga + 0.44 * cu_fta_est)

        g_op_fgm = sum(int(b.get("fgm") or 0) for b in op_rows)
        g_op_3pm = sum(int(b.get("three_pm") or 0) for b in op_rows)
        g_op_ftm = sum(int(b.get("ftm") or 0) for b in op_rows)
        g_op_cv_m3 = sum(1 for x in op_recs if int(x["shot_value"]) == 3)
        g_op_fga = g_op_fgm + len(op_recs)
        g_op_3pa = g_op_3pm + g_op_cv_m3
        g_op_pts = (g_op_fgm - g_op_3pm) * 2 + g_op_3pm * 3 + g_op_ftm
        op_ts_den = 2.0 * (g_op_fga + 0.44 * opp_fta_est)

        me["cu_fgm"] = g_cu_fgm
        me["cu_fga"] = g_cu_fga
        me["cu_2pm"] = g_cu_2pm
        me["cu_2pa"] = g_cu_2pa
        me["cu_3pm"] = g_cu_3pm
        me["cu_3pa"] = g_cu_3pa
        me["cu_ftm"] = g_cu_ftm
        me["cu_fg_pct"] = _pct(g_cu_fgm, g_cu_fga)
        me["cu_3pt_pct"] = _pct(g_cu_3pm, g_cu_3pa)
        me["cu_efg_pct"] = _pct(g_cu_fgm + 0.5 * g_cu_3pm, g_cu_fga)
        me["cu_ts_pct"] = round(100.0 * g_cu_pts / cu_ts_den, 1) if cu_ts_den > 0 else 0.0
        me["opp_fgm"] = g_op_fgm
        me["opp_fga"] = g_op_fga
        me["opp_3pm"] = g_op_3pm
        me["opp_3pa"] = g_op_3pa
        me["opp_ftm"] = g_op_ftm
        me["opp_fg_pct"] = _pct(g_op_fgm, g_op_fga)
        me["opp_3pt_pct"] = _pct(g_op_3pm, g_op_3pa)
        me["opp_efg_pct"] = _pct(g_op_fgm + 0.5 * g_op_3pm, g_op_fga)
        me["opp_ts_pct"] = round(100.0 * g_op_pts / op_ts_den, 1) if op_ts_den > 0 else 0.0
        me["player_shooting"] = player_shooting
        me["recovered_miss_events"] = clean_rec_list
        me["recovered_events"] = clean_rec_list

        print(
            f"[OFFLINE-REPAIR {slug}] hoops={me['cu_h1_hoop']}/{me['cu_h2_hoop']} | "
            f"misses={len(clean_rec_list)} | CU {g_cu_fgm}/{g_cu_fga} ({me['cu_fg_pct']}% FG, {me['cu_ts_pct']}% TS) | "
            f"OPP {g_op_fgm}/{g_op_fga} ({me['opp_fg_pct']}% FG)",
            flush=True,
        )

    payload["generated_at"] = datetime.now().isoformat()
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Bounded-Disk Rolling YouTube CV Alignment + Miss Recovery Runner")
    parser.add_argument("--out-json", default=os.path.join(REPO_ROOT, "data", "yt_batch1_shard1.json"))
    parser.add_argument("--sheets-dir", default=os.path.join(REPO_ROOT, "data", "vlm_miss_sheets"))
    parser.add_argument("--cache-dir", default="", help="Private scratch directory for rolling temp MP4 cache")
    parser.add_argument("--shard", default="shard1")
    parser.add_argument("--sheet-prefix", default="miss_yt1")
    parser.add_argument("--gids", default=None, help="Comma-separated subset of game_ids to run")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--preexisting-gid120", default=None)
    parser.add_argument("--offline-repair", action="store_true", help="Zero-network deterministic offline repair")
    parser.add_argument("--drop-sheets", default="", help="Comma-separated defective sheet basenames to unlink & delete")
    args = parser.parse_args()

    only_gids = [int(x.strip()) for x in args.gids.split(",") if x.strip()] if args.gids else None
    if args.offline_repair:
        target_gids = only_gids or [120, 1931, 3833, 3943]
        drop_list = [x.strip() for x in args.drop_sheets.split(",") if x.strip()]
        out = repair_shard_json_offline(
            out_json_path=args.out_json,
            sheets_dir=args.sheets_dir,
            target_gids=target_gids,
            defective_sheets_to_drop=drop_list,
        )
        print(f"Completed offline repair on {target_gids} -> {args.out_json}", flush=True)
        return

    if not args.cache_dir:
        raise ValueError("--cache-dir is required unless --offline-repair is set")
    pre_map = {120: args.preexisting_gid120} if args.preexisting_gid120 else None

    out = run_shard_batch(
        games_list=SHARD1_GAMES,
        out_json_path=args.out_json,
        cache_dir=args.cache_dir,
        sheets_dir=args.sheets_dir,
        shard_name=args.shard,
        sheet_prefix=args.sheet_prefix,
        only_gids=only_gids,
        resume=(not args.no_resume),
        preexisting_map=pre_map,
    )
    print(f"Completed {out['shard']}: {out['games_count']} games written to {args.out_json}", flush=True)


if __name__ == "__main__":
    main()

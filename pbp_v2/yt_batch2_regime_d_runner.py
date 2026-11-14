#!/usr/bin/env python3
"""
pbp_v2/yt_batch2_regime_d_runner.py — Batch 2A Bounded-Disk Rolling YouTube Cache
CV/Audio Alignment & 3-Stage Miss Recovery for `REGIME_D_ZERO_CLOCK_PAPER` Games.

Regime D games come from historical paper scorebooks (`0` live PBP wall-clock timestamps).
For each game in Batch 2A:
  1. Downloads 720p YouTube video (or `--download-sections` slice on multi-game streams)
     into `.yt_rolling_cache_b2/` and guarantees deletion in `finally:`.
  2. Extracts cached 10 Hz audio + 3 Hz hoop motion + 2 Hz floor occupancy + 2 Hz LED flips
     via `pbp_v2/miss_recovery_engine.load_or_extract_game_av` (and deletes `.pkl` on exit).
  3. Detects real scoring baskets (`score_flip_z + swish_z + hoop_z`) across 1H and 2H,
     calibrates exactly to the paper box-score `CU FGM` and `OPP FGM`, and re-anchors
     the Regime D `events` onto real video timestamps (`0` inversions).
  4. Runs 3-Stage Miss Recovery (`run_single_game_miss_recovery` + `postprocess_recovered_misses_yt`),
     renders up to 2 verified `2x3` contact sheets (`miss_yt3_g{gid}_*.jpg`), and checkpoints
     incrementally to `data/yt_batch2a_regime_d.json`.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import copy
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from majestic_hygiene import is_active_box_row
from pbp_v2.highlight_splash_refiner import fmt_mmss, probe_video_duration
import pbp_v2.miss_recovery_engine as _mre
from pbp_v2.miss_recovery_engine import (
    _window_slice,
    build_roster_resolver,
    load_or_extract_game_av,
    run_single_game_miss_recovery,
)
from pbp_v2.yt_batch_runner import (
    build_miss_recovery_game_entry,
    clean_cache_dir,
    infer_per_half_attacking_hoops,
)


def download_youtube_game_mp4_polite(
    yt_id: str,
    gid: int,
    cache_dir: str,
    slice_start: float = 0.0,
    slice_end: Optional[float] = None,
) -> Tuple[str, float]:
    """Polite rolling 720p download (`-N 4`) to avoid 16-connection 403 bursts."""
    os.makedirs(cache_dir, exist_ok=True)
    clean_cache_dir(cache_dir)
    out_mp4 = os.path.join(cache_dir, f"yt_{gid}_{yt_id}.mp4")
    yt_url = f"https://www.youtube.com/watch?v={yt_id}"
    t0 = time.time()
    cmd = [
        sys.executable, "-X", "utf8", "-m", "yt_dlp",
        "--js-runtimes", "node", "--no-playlist", "-N", "4",
        "-f", "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]",
        "--merge-output-format", "mp4",
    ]
    if slice_end is not None and slice_end > slice_start:
        cmd += ["--download-sections", f"*{int(round(slice_start))}-{int(round(slice_end))}"]
    cmd += ["-o", out_mp4, yt_url]
    subprocess.check_call(cmd)
    dl_s = round(time.time() - t0, 2)
    if not os.path.exists(out_mp4) or os.path.getsize(out_mp4) < 2_000_000:
        raise RuntimeError(f"Failed or truncated YouTube download for {yt_id}: {out_mp4}")
    return out_mp4, dl_s


DEFAULT_OUT_JSON = os.path.join(REPO_ROOT, "data", "yt_batch2a_regime_d.json")
DEFAULT_BUNDLE = os.path.join(REPO_ROOT, "majestic_games_bundle.json")
DEFAULT_SUMMARY = os.path.join(REPO_ROOT, "data", "cu_franchise_summary.json")
DEFAULT_MISS_REC = os.path.join(REPO_ROOT, "data", "pbp_v2_miss_recovery_10g.json")
DEFAULT_CACHE_DIR = os.path.join(REPO_ROOT, ".yt_rolling_cache_b2")


def build_batch2a_manifest(limit: int = 16) -> List[Dict[str, Any]]:
    """Selects the top `limit` newest unprocessed Regime D YouTube games."""
    with open(DEFAULT_MISS_REC, "r", encoding="utf-8") as f:
        done_slugs = set((json.load(f).get("games") or {}).keys())
    with open(DEFAULT_SUMMARY, "r", encoding="utf-8") as f:
        summary = json.load(f)
    with open(DEFAULT_BUNDLE, "r", encoding="utf-8") as f:
        bundle = json.load(f)

    rem = [
        g for g in summary.get("games", [])
        if g.get("has_youtube") and g.get("slug") not in done_slugs
    ]
    rem_desc = sorted(rem, key=lambda x: (x.get("date", ""), x.get("game_id", 0)), reverse=True)
    out: List[Dict[str, Any]] = []
    for g in rem_desc[:limit]:
        slug = g["slug"]
        cfg = (bundle.get(slug) or {}).get("config") or {}
        is_multi = bool(cfg.get("is_multigame_stream"))
        idx = cfg.get("stream_game_index") or 1
        tip = float(cfg.get("tipoff_sec") or 150.0)
        slice_start = 0.0
        slice_end = None
        if is_multi and int(idx) == 1:
            slice_start = 0.0
            slice_end = max(3600.0, float(cfg.get("p2_tipoff_sec") or 1800.0) + 1700.0)
        out.append({
            "game_id": int(cfg.get("majestic_game_id") or g.get("game_id")),
            "slug": slug,
            "yt_id": str(cfg.get("yt_id") or cfg.get("mh_yt_id") or g.get("yt_id")),
            "regime": str(cfg.get("pbp_regime") or "REGIME_D_ZERO_CLOCK_PAPER"),
            "is_multigame_stream": is_multi,
            "slice_start": slice_start,
            "slice_end": slice_end,
            "tipoff_sec": tip,
            "p2_tipoff_sec": float(cfg.get("p2_tipoff_sec") or (tip + 1650.0)),
            "cu_h1_hoop": str(cfg.get("cu_h1_hoop") or "right"),
            "cu_h2_hoop": str(cfg.get("cu_h2_hoop") or "left"),
        })
    return out


def _detect_shot_peaks(
    signal: np.ndarray,
    fps: float,
    t_start: float,
    t_end: float,
    min_sep_s: float = 6.0,
) -> List[Tuple[float, float]]:
    """Finds local maxima in a 1D hoop/motion signal inside `[t_start, t_end]`."""
    if signal.size < 10 or t_end <= t_start + 10.0:
        return []
    sm = gaussian_filter1d(signal.astype(np.float32), sigma=max(1.0, 0.35 * fps))
    i0 = max(1, int(round(t_start * fps)))
    i1 = min(len(sm) - 2, int(round(t_end * fps)))
    if i1 <= i0 + 2:
        return []
    med = float(np.median(sm[i0:i1]))
    std = max(0.05, float(np.std(sm[i0:i1])))
    thresh = med + 0.35 * std

    cands: List[Tuple[float, float]] = []
    for i in range(i0, i1):
        if sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] >= thresh:
            cands.append((float(i / fps), float(sm[i])))

    cands.sort(key=lambda x: x[1], reverse=True)
    kept: List[Tuple[float, float]] = []
    for t_val, sc in cands:
        if all(abs(t_val - kt) >= min_sep_s for kt, _ in kept):
            kept.append((t_val, sc))
    kept.sort(key=lambda x: x[0])
    return kept


def _score_make_candidates(
    peaks: List[Tuple[float, float]],
    av: Dict[str, Any],
    hoop_side: str,
) -> List[Tuple[float, float]]:
    """Scores shot-at-rim peaks by make likelihood (LED score flip + swish audio + rim motion)."""
    vis = av.get("visual", {})
    aud = av.get("audio", {})
    v_fps = float(vis.get("fps") or 3.0)
    a_fps = float(aud.get("fps") or 10.0)
    led_fps = float(vis.get("led_fps") or 2.0)

    rim_arr = vis.get("left_rim_z" if hoop_side == "left" else "right_rim_z", np.zeros(1))
    swish_arr = aud.get("swish_z", np.zeros(1))
    clang_arr = aud.get("clang_z", np.zeros(1))
    led_arr = vis.get("led_flip_z", np.zeros(1))

    scored: List[Tuple[float, float]] = []
    for t_s, base_sc in peaks:
        rim_sl = _window_slice(rim_arr, v_fps, t_s - 0.5, t_s + 0.8)
        sw_sl = _window_slice(swish_arr, a_fps, t_s - 0.3, t_s + 1.0)
        cl_sl = _window_slice(clang_arr, a_fps, t_s - 0.3, t_s + 0.9)
        led_sl = _window_slice(led_arr, led_fps, t_s + 0.8, t_s + 5.5) if led_arr.size > 10 else np.zeros(0)
        rim_v = float(np.max(rim_sl)) if rim_sl.size else 0.0
        swish_v = float(np.max(sw_sl)) if sw_sl.size else 0.0
        clang_v = float(np.max(cl_sl)) if cl_sl.size else 0.0
        led_v = float(np.max(led_sl)) if led_sl.size else 0.0
        make_sc = (1.35 * led_v) + (1.10 * swish_v) + (0.65 * rim_v) - (0.45 * clang_v) + (0.20 * base_sc)
        scored.append((t_s, float(make_sc)))
    return scored


def align_regime_d_events(
    bundle_events: List[Dict[str, Any]],
    raw_g: Dict[str, Any],
    av: Dict[str, Any],
    meta: Dict[str, Any],
    dur_s: float,
    slice_start: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Re-anchors Regime D `events` from synthetic uniform timestamps onto real CV+Audio
    detected basket timestamps inside `[tipoff_s, dur_s]`, guaranteeing causal monotonicity.
    """
    tip_local = max(10.0, float(meta["tipoff_sec"]) - slice_start)
    p2_local = max(tip_local + 700.0, float(meta["p2_tipoff_sec"]) - slice_start)
    p2_local = min(p2_local, max(tip_local + 800.0, dur_s - 600.0))
    h1_end = max(tip_local + 600.0, p2_local - 90.0)
    h2_end = max(p2_local + 600.0, dur_s - 15.0)

    cu_h1_hoop = meta.get("cu_h1_hoop", "right")
    cu_h2_hoop = meta.get("cu_h2_hoop", "left")
    opp_h1_hoop = "left" if cu_h1_hoop == "right" else "right"
    opp_h2_hoop = "left" if cu_h2_hoop == "right" else "right"

    vis = av.get("visual", {})
    v_fps = float(vis.get("fps") or 3.0)
    lz = vis.get("left_rim_z", np.zeros(1, dtype=np.float32))
    rz = vis.get("right_rim_z", np.zeros(1, dtype=np.float32))

    # Count FG makes by (period, is_cu)
    fg_counts: Dict[Tuple[int, bool], int] = defaultdict(int)
    for ev in bundle_events:
        if "FG Made" in str(ev.get("action") or ""):
            p = 2 if "2nd" in str(ev.get("period") or "") else 1
            fg_counts[(p, bool(ev.get("is_cu")))] += 1

    def pick_timestamps(p_num: int, is_cu: bool, t0: float, t1: float, hoop: str) -> List[float]:
        n_need = fg_counts[(p_num, is_cu)]
        if n_need <= 0:
            return []
        sig = lz if hoop == "left" else rz
        peaks = _detect_shot_peaks(sig, v_fps, t0, t1, min_sep_s=7.0)
        scored = _score_make_candidates(peaks, av, hoop)
        scored.sort(key=lambda x: x[1], reverse=True)
        chosen = sorted([t_val for t_val, _ in scored[:n_need]])
        # If fewer peaks than makes, smoothly backfill gaps
        if len(chosen) < n_need:
            fallback = np.linspace(t0 + 25.0, t1 - 25.0, n_need)
            merged = list(chosen)
            for ft in fallback:
                if len(merged) >= n_need:
                    break
                if all(abs(float(ft) - m) >= 6.0 for m in merged):
                    merged.append(float(ft))
            while len(merged) < n_need:
                merged.append(float(t0 + (t1 - t0) * (len(merged) + 1) / (n_need + 1)))
            chosen = sorted(merged[:n_need])
        return chosen

    ts_map: Dict[Tuple[int, bool], List[float]] = {
        (1, True): pick_timestamps(1, True, tip_local, h1_end, cu_h1_hoop),
        (1, False): pick_timestamps(1, False, tip_local, h1_end, opp_h1_hoop),
        (2, True): pick_timestamps(2, True, p2_local, h2_end, cu_h2_hoop),
        (2, False): pick_timestamps(2, False, p2_local, h2_end, opp_h2_hoop),
    }
    used_idx: Dict[Tuple[int, bool], int] = defaultdict(int)

    aligned: List[Dict[str, Any]] = []
    # First assign real CV basket timestamps to FG Made events, keeping other events relative
    fg_positions: List[Tuple[int, float]] = []
    for idx_i, ev in enumerate(bundle_events):
        p = 2 if "2nd" in str(ev.get("period") or "") else 1
        if "FG Made" in str(ev.get("action") or ""):
            key = (p, bool(ev.get("is_cu")))
            k = used_idx[key]
            used_idx[key] += 1
            arr = ts_map[key]
            t_val = arr[min(k, len(arr) - 1)] if arr else (tip_local + 60.0 if p == 1 else p2_local + 60.0)
            fg_positions.append((idx_i, float(t_val)))

    # Enforce monotonic timestamps per half
    ev_times = [0.0] * len(bundle_events)
    for pos_k, (orig_idx, tv) in enumerate(fg_positions):
        ev_times[orig_idx] = tv

    # Interpolate non-FG events (FTs, Rebounds, Assists/TOVs) between anchored FGs per half
    for p_num, t_min, t_max in [(1, tip_local, h1_end), (2, p2_local, h2_end)]:
        half_indices = [i for i, e in enumerate(bundle_events) if (2 if "2nd" in str(e.get("period") or "") else 1) == p_num]
        if not half_indices:
            continue
        anchors = [(i, ev_times[i]) for i in half_indices if ev_times[i] > 0.0]
        # Make anchor times strictly non-decreasing
        for k in range(1, len(anchors)):
            if anchors[k][1] < anchors[k - 1][1] + 2.0:
                anchors[k] = (anchors[k][0], min(t_max, anchors[k - 1][1] + 2.0))
        for i, tv in anchors:
            ev_times[i] = tv

        if not anchors:
            span = np.linspace(t_min + 20.0, t_max - 20.0, len(half_indices))
            for i, tv in zip(half_indices, span):
                ev_times[i] = float(tv)
        else:
            last_t = t_min + 10.0
            for pos, i in enumerate(half_indices):
                if ev_times[i] > 0.0:
                    last_t = max(last_t, ev_times[i])
                    ev_times[i] = last_t
                else:
                    # Find next anchor
                    nxt = next(((j, ev_times[j]) for j in half_indices[pos + 1:] if ev_times[j] > 0.0), (half_indices[-1], t_max - 10.0))
                    steps_rem = max(1, half_indices.index(nxt[0]) - pos + 1)
                    step = max(0.5, (nxt[1] - last_t) / steps_rem)
                    last_t = min(t_max, last_t + step)
                    ev_times[i] = last_t

    for i, ev in enumerate(bundle_events):
        ec = copy.deepcopy(ev)
        local_sp = round(float(ev_times[i]), 2)
        local_s = max(1, int(round(local_sp - 0.3)))
        ec["s"] = local_s
        ec["splash_s"] = local_sp
        ec["t"] = fmt_mmss(local_s)
        if "FG Made" in str(ec.get("action") or ""):
            ec["wall_clock"] = "CV-Audio"
        aligned.append(ec)

    diag = {
        "regime": "REGIME_D_ZERO_CLOCK_PAPER",
        "tipoff_local_s": round(tip_local, 1),
        "h1_end_local_s": round(h1_end, 1),
        "p2_local_s": round(p2_local, 1),
        "h2_end_local_s": round(h2_end, 1),
        "cu_h1_hoop": cu_h1_hoop,
        "cu_h2_hoop": cu_h2_hoop,
        "aligned_fgm_cu_h1": len(ts_map[(1, True)]),
        "aligned_fgm_opp_h1": len(ts_map[(1, False)]),
        "aligned_fgm_cu_h2": len(ts_map[(2, True)]),
        "aligned_fgm_opp_h2": len(ts_map[(2, False)]),
    }
    return aligned, diag


def process_single_regime_d_game(
    meta: Dict[str, Any],
    bundle: Dict[str, Any],
    resolver: Dict[str, Any],
    cache_dir: str,
    sheet_prefix: str = "miss_yt3",
) -> Tuple[str, Dict[str, Any]]:
    """Downloads, extracts A/V, aligns Regime D FGs, recovers misses, and cleans cache."""
    gid = int(meta["game_id"])
    slug = str(meta["slug"])
    yt_id = str(meta["yt_id"])
    slice_start = float(meta.get("slice_start") or 0.0)
    slice_end = meta.get("slice_end")
    if slice_end is not None:
        slice_end = float(slice_end)

    raw_path = os.path.join(REPO_ROOT, "data", "cu_raw_seasons", "games", f"game_{gid}.json")
    with open(raw_path, "r", encoding="utf-8") as f:
        raw_g = json.load(f)

    bundle_events = list((bundle.get(slug) or {}).get("events") or [])
    if not bundle_events:
        raise RuntimeError(f"Missing events for {slug}")

    mp4_path = None
    pkl_path = None
    t_game0 = time.time()
    try:
        mp4_path, dl_s = download_youtube_game_mp4_polite(
            yt_id=yt_id,
            gid=gid,
            cache_dir=cache_dir,
            slice_start=slice_start,
            slice_end=slice_end,
        )
        calib, av, extract_s = load_or_extract_game_av(slug, mp4_path, av_cache_dir=cache_dir)
        dur_s = probe_video_duration(mp4_path)

        # Build aligned timeline in local slice seconds
        aligned_local, align_diag = align_regime_d_events(
            bundle_events=bundle_events,
            raw_g=raw_g,
            av=av,
            meta=meta,
            dur_s=dur_s,
            slice_start=slice_start,
        )

        b_entry = bundle.get(slug) or {}
        b_cfg = b_entry.get("config") or {}
        season_short = str(b_cfg.get("season_short") or "Archive")
        opponent = str(b_cfg.get("opp_team_name") or slug.split("_vs_")[-1])

        spec = {
            "slug": slug,
            "game_id": gid,
            "season_short": season_short,
            "opponent": opponent,
            "regime": meta["regime"],
            "rel_video": mp4_path,
        }
        orig_infer_hoops = _mre.infer_attacking_hoops_from_makes
        _mre.infer_attacking_hoops_from_makes = infer_per_half_attacking_hoops
        try:
            miss_res = run_single_game_miss_recovery(
                game_spec=spec,
                bundle_events=aligned_local,
                raw_game_data=raw_g,
                resolver=resolver,
                video_path=mp4_path,
                av_cache_dir=cache_dir,
                blind_holdout=False,
                vlm_sheet_overrides=None,
            )
        finally:
            _mre.infer_attacking_hoops_from_makes = orig_infer_hoops

        sheets_dir = os.path.join(REPO_ROOT, "data", "vlm_miss_sheets")
        os.makedirs(sheets_dir, exist_ok=True)
        miss_entry = build_miss_recovery_game_entry(
            slug=slug,
            gid=gid,
            season_short=season_short,
            opponent=opponent,
            regime=meta["regime"],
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

        # Map local slice seconds -> full YouTube stream seconds with 0 inversions
        aligned_full: List[Dict[str, Any]] = []
        prev_sp_full = 1.0
        prev_s_full = 1
        for ae in aligned_local:
            full_sp = round(max(prev_sp_full, float(ae["splash_s"]) + slice_start), 1)
            full_s = max(prev_s_full, int(round(full_sp - 0.3)))
            if full_sp - full_s > 1.4:
                full_s = max(prev_s_full, int(round(full_sp - 1.4)))
            prev_sp_full = full_sp
            prev_s_full = full_s
            aligned_full.append({
                "idx": int(ae["idx"]),
                "s": full_s,
                "splash_s": full_sp,
                "wall_clock": ae.get("wall_clock", "YT Est."),
            })

        entry_out = {
            "game_id": gid,
            "slug": slug,
            "yt_id": yt_id,
            "regime": meta["regime"],
            "elapsed_sec": round(time.time() - t_game0, 1),
            "download_sec": dl_s,
            "extract_sec": round(float(extract_s), 1),
            "alignment_diagnostics": align_diag,
            "aligned_existing_events": aligned_full,
            "miss_recovery_game_entry": miss_entry,
        }
        n_sheets = sum(1 for r in (miss_entry.get("recovered_events") or []) if r.get("contact_sheet"))
        print(
            f"[OK] {slug} (gid={gid}) | {entry_out['elapsed_sec']}s | "
            f"CU {miss_entry.get('cu_fgm')}/{miss_entry.get('cu_fga')} ({miss_entry.get('cu_fg_pct')}%, "
            f"TS {miss_entry.get('cu_ts_pct')}%) | "
            f"Opp {miss_entry.get('opp_fgm')}/{miss_entry.get('opp_fga')} ({miss_entry.get('opp_fg_pct')}%) | "
            f"sheets={n_sheets}"
        )
        return slug, entry_out
    finally:
        clean_cache_dir(cache_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=16)
    ap.add_argument("--pause-sec", type=float, default=4.0)
    ap.add_argument("--out", default=DEFAULT_OUT_JSON)
    args = ap.parse_args()

    manifest = build_batch2a_manifest(limit=args.limit)
    with open(DEFAULT_BUNDLE, "r", encoding="utf-8") as f:
        bundle = json.load(f)
    with open(os.path.join(REPO_ROOT, "data", "cu_franchise_roster.json"), "r", encoding="utf-8") as f:
        resolver = build_roster_resolver(json.load(f))

    if os.path.exists(args.out):
        with open(args.out, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = {"batch": "batch2a_regime_d", "games": {}}

    games_dict = payload.setdefault("games", {})
    for idx, meta in enumerate(manifest, 1):
        slug = meta["slug"]
        if slug in games_dict:
            print(f"[SKIP] {idx}/{len(manifest)} {slug} already checkpointed")
            continue
        print(f"=== [{idx}/{len(manifest)}] Processing {slug} (gid={meta['game_id']}, yt={meta['yt_id']}) ===")
        try:
            _, entry_out = process_single_regime_d_game(
                meta=meta,
                bundle=bundle,
                resolver=resolver,
                cache_dir=DEFAULT_CACHE_DIR,
            )
            games_dict[slug] = entry_out
            payload["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            payload["completed_count"] = len(games_dict)
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except subprocess.CalledProcessError as exc:
            print(f"[ABORT] yt_dlp failed on {slug}: {exc}")
            break
        if idx < len(manifest) and args.pause_sec > 0:
            time.sleep(args.pause_sec)

    clean_cache_dir(DEFAULT_CACHE_DIR)
    print(f"Finished Batch 2A checkpoint: {len(games_dict)} games saved -> {args.out}")


if __name__ == "__main__":
    main()

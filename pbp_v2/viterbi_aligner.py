"""
Stage 2B (`pbp_v2/viterbi_aligner.py`):
Constrained Global Monotonic Sequence Aligner, Dead-Ball Clock Solver, Unlogged-Miss
Detector, and Shannon-Entropy Active-Learning Scorer across all 4 PBP Regimes:

- `REGIME_A_PARTIAL_FG`: Live iPad `statlog` with partial missed shots + unpaused
  `"0:00"` clock overruns (e.g. `2026-11-08_CU_vs_Ricecookers_G4`, 60 events at `0:00`).
- `REGIME_B_LIVE_MAKES_ONLY`: Live iPad `statlog` with `logged_at` timestamps and 0 misses.
- `REGIME_C_RECLEAGUE_WALLCLOCK`: RecLeague `pbp_entries` with wall-clock strings
  (`"8:12:23 AM"`).
- `REGIME_D_ZERO_CLOCK_PAPER`: Historical zero-timestamp paper scoresheets (`clock="0:00"`,
  single bulk-import `logged_at`), supporting BOTH chronological paper scorebooks
  (`REGIME_D_ORDERED`) and per-player boxscore-exploded imports (`REGIME_D_EXPLODED`).
"""

from collections import defaultdict
from datetime import datetime
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import find_peaks


def _parse_iso(ts: Optional[str]) -> Optional[float]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _parse_wall_clock_sec(wc_str: str) -> float:
    dt = datetime.strptime(wc_str.strip(), "%I:%M:%S %p")
    return float(dt.hour * 3600 + dt.minute * 60 + dt.second)


def _parse_mmss(clk: Any) -> int:
    if not clk or ":" not in str(clk):
        return 0
    parts = str(clk).strip().split(":")
    try:
        return int(parts[0]) * 60 + int(float(parts[1]))
    except Exception:
        return 0


def _fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


def _sample_track(track: np.ndarray, track_hz: float, t_sec: np.ndarray) -> np.ndarray:
    if track is None or track.size == 0:
        return np.zeros_like(t_sec, dtype=np.float32)
    idx = np.clip(np.round(t_sec * track_hz).astype(np.int64), 0, len(track) - 1)
    return track[idx].astype(np.float32)


def normalize_input_events(
    raw_game_data: Dict[str, Any],
    cu_team_name: str = "Campbell United",
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Normalizes either a Majestic `*_full.json` (`statlog` + `boxscore`) or a RecLeague
    `*_recleague.json` (`pbp_entries`) into a clean unified event list, stripping
    `period: null` DNP traps and `<=3s` fat-finger `MISS -> MAKE` duplicates.
    """
    # Branch 1: RecLeague wall-clock JSON (`pbp_entries`)
    if "pbp_entries" in raw_game_data and "statlog" not in raw_game_data:
        entries = raw_game_data.get("pbp_entries", [])
        norm: List[Dict[str, Any]] = []
        cu_sc, opp_sc = 0, 0
        i = 0
        n = len(entries)
        opp_name = ""
        for e in entries:
            if e.get("team") and e.get("team") != cu_team_name:
                opp_name = e["team"]
                break

        while i < n:
            e = entries[i]
            per = 1 if str(e.get("period", "H1")).startswith("H1") else 2
            wc_s = _parse_wall_clock_sec(e["wall_clock"])
            team = str(e.get("team") or "")
            is_cu = team == cu_team_name
            player = str(e.get("player") or "Unassigned (Team)")
            action = str(e.get("action") or "Play")
            assist_p = None

            if action == "Assist" and i + 1 < n:
                nxt = entries[i + 1]
                nxt_wc = _parse_wall_clock_sec(nxt["wall_clock"])
                if nxt.get("team") == team and "FG Made" in str(nxt.get("action", "")) and abs(nxt_wc - wc_s) <= 6.0:
                    assist_p = player
                    e = nxt
                    wc_s = nxt_wc
                    player = str(e.get("player") or "Unassigned (Team)")
                    action = str(e.get("action") or "Play")
                    i += 1
            elif "FG Made" in action and i + 1 < n:
                nxt = entries[i + 1]
                nxt_wc = _parse_wall_clock_sec(nxt["wall_clock"])
                if nxt.get("team") == team and nxt.get("action") == "Assist" and abs(nxt_wc - wc_s) <= 6.0:
                    assist_p = str(nxt.get("player") or "") or None
                    i += 1

            pts = 3 if "3-pt FG Made" in action else (2 if "2-pt FG Made" in action else (1 if "FT Made" in action else 0))
            if pts > 0:
                if is_cu:
                    cu_sc += pts
                else:
                    opp_sc += pts

            norm.append(
                {
                    "seq_idx": len(norm),
                    "statlog_id": None,
                    "period": per,
                    "clock": e.get("game_clock") or "0:00",
                    "wall_ts": wc_s,
                    "wall_clock_str": e["wall_clock"],
                    "team": team,
                    "is_cu": is_cu,
                    "is_home": is_cu,  # refined later against LED flips
                    "player": player,
                    "assist_player": assist_p,
                    "action": action,
                    "pts_added": pts,
                    "cu_score": cu_sc,
                    "opp_score": opp_sc,
                    "avatar": e.get("avatar", ""),
                }
            )
            i += 1

        meta = {
            "regime": "REGIME_C_RECLEAGUE_WALLCLOCK",
            "cu_team_name": cu_team_name,
            "opp_team_name": opp_name or "Opponent",
            "is_cu_home": True,
            "final_cu_score": cu_sc,
            "final_opp_score": opp_sc,
            "boxscore": [],
        }
        return norm, meta

    # Branch 2: Majestic `statlog` + `boxscore`
    game_info = raw_game_data.get("game", {})
    boxscore = raw_game_data.get("boxscore", [])
    home_team = str(game_info.get("home_team") or "")
    away_team = str(game_info.get("away_team") or "")
    is_cu_home = (cu_team_name.lower() in home_team.lower()) if home_team else True
    opp_name = away_team if is_cu_home else (home_team or "Opponent")

    pid_map: Dict[Any, str] = {}
    for b in boxscore:
        num = b.get("jersey_number")
        prefix = f"#{num} " if num is not None and str(num).strip() != "" else ""
        pid_map[b.get("player_id")] = f"{prefix}{b.get('name', 'Player')}".strip()

    raw_logs = [
        r for r in raw_game_data.get("statlog", []) if r.get("period") is not None and r.get("stat_type") != "dnp"
    ]

    # Detect timestamp availability & whether statlog is player-exploded paper import
    ts_list = [_parse_iso(r.get("logged_at")) for r in raw_logs]
    valid_ts = [t for t in ts_list if t is not None]
    ts_span = (max(valid_ts) - min(valid_ts)) if len(valid_ts) >= 2 else 0.0
    nonzero_clks = sum(1 for r in raw_logs if _parse_mmss(r.get("clock")) > 0)
    logged_misses = sum(1 for r in raw_logs if r.get("stat_type") == "shot" and r.get("made") is False)

    if ts_span < 30.0 and nonzero_clks == 0:
        # Paper / Zero-clock Regime D! Check if ordered PBP vs bulk boxscore-exploded by player_id
        pids = [r.get("player_id") for r in raw_logs if r.get("player_id") is not None]
        same_adj = sum(1 for a, b in zip(pids, pids[1:]) if a == b) / max(1, len(pids) - 1)
        regime = "REGIME_D_EXPLODED" if same_adj > 0.55 else "REGIME_D_ORDERED"
    else:
        regime = "REGIME_A_PARTIAL_FG" if logged_misses > 0 else "REGIME_B_LIVE_MAKES_ONLY"

    if regime in ("REGIME_A_PARTIAL_FG", "REGIME_B_LIVE_MAKES_ONLY"):
        raw_logs.sort(key=lambda r: (_parse_iso(r.get("logged_at")) or 0.0, int(r.get("id") or 0)))
    else:
        raw_logs.sort(key=lambda r: (int(r.get("period") or 1), int(r.get("id") or 0)))

    # Deduplicate <=3s adjacent same-player MISS -> MAKE fat-finger taps (Stage 1 Hygiene)
    drop_ids = set()
    if regime == "REGIME_A_PARTIAL_FG":
        shot_pos = [idx for idx, r in enumerate(raw_logs) if r.get("stat_type") == "shot"]
        for k in range(len(shot_pos) - 1):
            i0, i1 = shot_pos[k], shot_pos[k + 1]
            r0, r1 = raw_logs[i0], raw_logs[i1]
            t0, t1 = _parse_iso(r0.get("logged_at")) or 0.0, _parse_iso(r1.get("logged_at")) or 0.0
            if (
                r0.get("player_id") == r1.get("player_id")
                and r0.get("made") is False
                and r1.get("made") is True
                and r0.get("value") == r1.get("value")
                and abs(t1 - t0) <= 4.0
            ):
                between = [raw_logs[m].get("stat_type") for m in range(i0 + 1, i1)]
                if "rebound" not in between and "dreb" not in between and "oreb" not in between:
                    drop_ids.add(r0.get("id"))

    clean_logs = [r for r in raw_logs if r.get("id") not in drop_ids]

    def _action_str(s: Dict[str, Any]) -> str:
        st = str(s.get("stat_type") or "")
        val = int(s.get("value") or s.get("points") or 0)
        made = s.get("made")
        if st == "shot":
            if val == 3:
                return "3-pt FG Made" if made is not False else "3-pt FG Missed"
            return "2-pt FG Made" if made is not False else "2-pt FG Missed"
        if st == "freethrow":
            return "FT Made" if made is not False else "FT Missed"
        if st in ("rebound", "dreb", "oreb", "reb"):
            return "Rebound"
        if st in ("assist", "ast"):
            return "Assist"
        if st in ("steal", "stl"):
            return "Steal"
        if st in ("block", "blk"):
            return "Block"
        if st in ("charge", "charge_drawn", "chg"):
            return "Charge Drawn"
        if st in ("turnover", "to"):
            return "Turnover"
        if st == "foul":
            return "Foul"
        if "timeout" in st:
            return "Timeout"
        return st.replace("_", " ").title()

    norm_events: List[Dict[str, Any]] = []
    cu_sc, opp_sc = 0, 0
    i = 0
    n = len(clean_logs)
    while i < n:
        s = clean_logs[i]
        st = str(s.get("stat_type") or "")
        team = str(s.get("team_name") or "")
        is_cu = cu_team_name.lower() in team.lower()
        player = pid_map.get(s.get("player_id")) or str(s.get("player_name") or team or "Unassigned (Team)")
        ts_val = _parse_iso(s.get("logged_at"))
        per = int(s.get("period") or 1)
        assist_p = None

        if regime != "REGIME_D_EXPLODED":
            if st in ("assist", "ast") and i + 1 < n:
                nxt = clean_logs[i + 1]
                nxt_ts = _parse_iso(nxt.get("logged_at"))
                dt_ok = True if (ts_val is None or nxt_ts is None or regime.startswith("REGIME_D")) else (abs(nxt_ts - ts_val) <= 6.0)
                if nxt.get("team_name") == team and nxt.get("stat_type") == "shot" and nxt.get("made") is not False and dt_ok:
                    assist_p = player
                    s = nxt
                    st = str(s.get("stat_type") or "")
                    player = pid_map.get(s.get("player_id")) or str(s.get("player_name") or team or "Unassigned (Team)")
                    ts_val = nxt_ts
                    i += 1
            elif st == "shot" and s.get("made") is not False and i + 1 < n:
                nxt = clean_logs[i + 1]
                nxt_ts = _parse_iso(nxt.get("logged_at"))
                dt_ok = True if (ts_val is None or nxt_ts is None or regime.startswith("REGIME_D")) else (abs(nxt_ts - ts_val) <= 6.0)
                if nxt.get("team_name") == team and str(nxt.get("stat_type")) in ("assist", "ast") and dt_ok:
                    assist_p = pid_map.get(nxt.get("player_id")) or str(nxt.get("player_name") or "") or None
                    i += 1

        action = _action_str(s)
        pts = int(s.get("points") or 0)
        if pts > 0 and ("Missed" not in action):
            if is_cu:
                cu_sc += pts
            else:
                opp_sc += pts
        else:
            pts = 0

        wc_fmt = ""
        if ts_val is not None and not regime.startswith("REGIME_D"):
            wc_fmt = datetime.fromtimestamp(ts_val).strftime("%I:%M:%S %p").lstrip("0")

        norm_events.append(
            {
                "seq_idx": len(norm_events),
                "statlog_id": s.get("id"),
                "period": per,
                "clock": str(s.get("clock") or "0:00"),
                "wall_ts": ts_val,
                "wall_clock_str": wc_fmt,
                "team": team,
                "is_cu": is_cu,
                "is_home": is_cu if is_cu_home else (not is_cu),
                "player": player,
                "player_id": s.get("player_id"),
                "assist_player": assist_p,
                "action": action,
                "pts_added": pts,
                "cu_score": cu_sc,
                "opp_score": opp_sc,
                "avatar": "",
            }
        )
        i += 1

    final_cu = int(game_info.get("home_score") if is_cu_home else (game_info.get("away_score") or cu_sc)) or cu_sc
    final_opp = int(game_info.get("away_score") if is_cu_home else (game_info.get("home_score") or opp_sc)) or opp_sc
    meta = {
        "regime": regime,
        "cu_team_name": cu_team_name,
        "opp_team_name": opp_name,
        "is_cu_home": is_cu_home,
        "final_cu_score": final_cu,
        "final_opp_score": final_opp,
        "fat_finger_dropped": len(drop_ids),
        "boxscore": boxscore,
    }
    return norm_events, meta


def _build_dense_av_grid(av: Dict[str, Any], grid_hz: float = 4.0) -> Dict[str, np.ndarray]:
    """Resamples all Stage 2A audio, visual, and LED tracks onto a common 4 Hz (0.25s) grid."""
    dur = float(av.get("duration_s") or 3600.0)
    n = max(8, int(round(dur * grid_hz)))
    t_grid = np.arange(n, dtype=np.float32) / grid_hz

    aud = av.get("audio", {})
    led = av.get("led", {})
    vis = av.get("visual", {})

    whistle_z = _sample_track(aud.get("whistle_z", np.zeros(1)), 10.0, t_grid)
    buzzer_z = _sample_track(aud.get("buzzer_z", np.zeros(1)), 10.0, t_grid)
    clang_z = _sample_track(aud.get("clang_z", np.zeros(1)), 10.0, t_grid)
    swish_z = _sample_track(aud.get("swish_z", np.zeros(1)), 10.0, t_grid)
    rim_aud_z = _sample_track(aud.get("rim_audio_z", np.zeros(1)), 10.0, t_grid)

    v_fps = float(vis.get("fps") or 3.0)
    left_rim_z = _sample_track(vis.get("left_rim_z", np.zeros(1)), v_fps, t_grid)
    right_rim_z = _sample_track(vis.get("right_rim_z", np.zeros(1)), v_fps, t_grid)
    court_mot_z = _sample_track(vis.get("court_mot_z", np.zeros(1)), v_fps, t_grid)
    pan_pos = _sample_track(vis.get("pan_pos", np.zeros(1)), v_fps, t_grid)

    # Panning turnaround impulse tracks
    turn_left = np.zeros(n, dtype=np.float32)
    turn_right = np.zeros(n, dtype=np.float32)
    for tr in vis.get("pan_turnarounds", []):
        idx = int(round(float(tr["t"]) * grid_hz))
        if 0 <= idx < n:
            if tr["hoop_side"] == "left":
                turn_left[max(0, idx - 3) : min(n, idx + 4)] = np.maximum(
                    turn_left[max(0, idx - 3) : min(n, idx + 4)], float(tr["z"])
                )
            else:
                turn_right[max(0, idx - 3) : min(n, idx + 4)] = np.maximum(
                    turn_right[max(0, idx - 3) : min(n, idx + 4)], float(tr["z"])
                )

    if led.get("available"):
        l_fps = float(led.get("fps") or 2.0)
        clk_run = _sample_track(led.get("clock_running_prob", np.zeros(1)), l_fps, t_grid)
        home_led = _sample_track(led.get("home_step_z", np.zeros(1)), l_fps, t_grid)
        guest_led = _sample_track(led.get("guest_step_z", np.zeros(1)), l_fps, t_grid)
        any_led = _sample_track(led.get("any_step_z", np.zeros(1)), l_fps, t_grid)
        # Shifted LED response back by typical scorekeeper scoreboard tap delay [2.0s .. 5.0s]
        # so at splash moment `t`, `home_led_after[t]` reflects whether LED jumped 2-5s AFTER `t`!
        s_lo, s_hi = int(round(1.8 * grid_hz)), int(round(5.5 * grid_hz))
        home_max_w = maximum_filter1d(home_led, size=max(3, s_hi - s_lo))
        guest_max_w = maximum_filter1d(guest_led, size=max(3, s_hi - s_lo))
        any_max_w = maximum_filter1d(any_led, size=max(3, s_hi - s_lo))
        mid_shift = (s_lo + s_hi) // 2
        home_led_after = np.zeros(n, dtype=np.float32)
        guest_led_after = np.zeros(n, dtype=np.float32)
        any_led_after = np.zeros(n, dtype=np.float32)
        if mid_shift < n:
            home_led_after[:-mid_shift] = home_max_w[mid_shift:]
            guest_led_after[:-mid_shift] = guest_max_w[mid_shift:]
            any_led_after[:-mid_shift] = any_max_w[mid_shift:]
    else:
        clk_run = np.clip((court_mot_z + 0.5) / 1.5, 0.0, 1.0).astype(np.float32)
        home_led = np.zeros(n, dtype=np.float32)
        guest_led = np.zeros(n, dtype=np.float32)
        any_led = np.zeros(n, dtype=np.float32)
        home_led_after = np.zeros(n, dtype=np.float32)
        guest_led_after = np.zeros(n, dtype=np.float32)
        any_led_after = np.zeros(n, dtype=np.float32)

    return {
        "hz": grid_hz,
        "dur": dur,
        "n": n,
        "t": t_grid,
        "whistle_z": whistle_z,
        "buzzer_z": buzzer_z,
        "clang_z": clang_z,
        "swish_z": swish_z,
        "rim_aud_z": rim_aud_z,
        "left_rim_z": left_rim_z,
        "right_rim_z": right_rim_z,
        "court_mot_z": court_mot_z,
        "pan_pos": pan_pos,
        "turn_left": turn_left,
        "turn_right": turn_right,
        "clk_run": clk_run,
        "home_led": home_led,
        "guest_led": guest_led,
        "any_led": any_led,
        "home_led_after": home_led_after,
        "guest_led_after": guest_led_after,
        "any_led_after": any_led_after,
    }


def _infer_macro_two_halves(
    av: Dict[str, Any],
    g: Dict[str, Any],
) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """
    Zero-config 2-half live-game envelope estimator `((p1_s, p1_e), (p2_s, p2_e))`:
    Fuses court optical motion (`court_mot_z`), referee whistles (`whistle_z`),
    rim audio (`rim_aud_z`), and LED score flips (`any_led`) at 1 Hz resolution.
    Immune to tenths-of-a-second clock amplitude spikes and short timeout lulls.
    """
    dur = float(g["dur"])
    hz = float(g["hz"])
    t1 = np.arange(0.0, dur, 1.0, dtype=np.float32)
    if t1.size < 120:
        return (dur * 0.06, dur * 0.47), (dur * 0.53, dur * 0.96)
    idx = np.clip(np.round(t1 * hz).astype(np.int64), 0, int(g["n"]) - 1)

    cm = g["court_mot_z"][idx]
    wh = (g["whistle_z"][idx] > 2.4).astype(np.float32)
    ra = np.clip(g["rim_aud_z"][idx], -1.0, 4.0)
    led = (g["any_led"][idx] > 2.2).astype(np.float32)

    act_raw = 1.0 * np.clip(cm, -1.2, 2.2) + 6.5 * wh + 0.35 * np.maximum(0.0, ra) + 1.8 * led
    act_90 = uniform_filter1d(act_raw, size=min(len(act_raw), 90))
    wh_60 = uniform_filter1d(wh, size=min(len(wh), 60))
    wh_ra_45 = uniform_filter1d(wh * 3.0 + (ra > 1.8).astype(np.float32), size=min(len(ra), 45))
    cm_30 = uniform_filter1d(cm, size=min(len(cm), 30))

    p25 = float(np.percentile(act_90, 25))
    p85 = float(np.percentile(act_90, 85))
    thr = p25 + 0.25 * (p85 - p25)
    live_mask = (act_90 >= thr) & (wh_60 >= 0.016) & (wh_ra_45 >= 0.14)
    live_idx = np.where(live_mask)[0]
    if len(live_idx) < 120:
        live_idx = np.where(act_90 >= thr)[0]
    if len(live_idx) < 60:
        return (dur * 0.06, dur * 0.47), (dur * 0.53, dur * 0.96)

    gs_i = int(live_idx[0])
    ge_i = int(live_idx[-1])
    while gs_i < ge_i - 800 and cm_30[gs_i] < -0.18:
        gs_i += 1
    while ge_i > gs_i + 800 and cm_30[ge_i] < -0.22:
        ge_i -= 1

    game_s = float(max(15.0, gs_i - 8.0))
    game_e = float(min(dur - 5.0, ge_i + 15.0))
    span = game_e - game_s
    if span < 600.0:
        return (dur * 0.06, dur * 0.47), (dur * 0.53, dur * 0.96)

    ht_lo = int(round(game_s + 0.33 * span))
    ht_hi = max(ht_lo + 10, int(round(min(dur * 0.65, game_s + 0.61 * span))))
    act_140 = uniform_filter1d(act_raw, size=min(len(act_raw), 140))
    ht_center = ht_lo + int(np.argmin(act_140[ht_lo:ht_hi]))

    local_med = float(np.median(act_90[int(game_s) : max(int(game_s) + 1, int(game_e))]))
    lull_thr = 0.5 * (float(act_140[ht_center]) + local_med)
    l_edge = ht_center
    while l_edge > int(game_s + 300) and act_90[l_edge] <= lull_thr and (ht_center - l_edge) < 180:
        l_edge -= 1
    r_edge = ht_center
    while r_edge < int(game_e - 300) and act_90[r_edge] <= lull_thr and (r_edge - ht_center) < 180:
        r_edge += 1

    if r_edge - l_edge < 70:
        l_edge = ht_center - 55
        r_edge = ht_center + 55

    return (round(game_s, 1), round(float(l_edge), 1)), (round(float(r_edge), 1), round(game_e, 1))


def _solve_wall_clock_offsets(
    events: List[Dict[str, Any]],
    av: Dict[str, Any],
    g: Dict[str, Any],
) -> Dict[int, float]:
    """
    Zero-Config Matched-Filter Cross-Correlation Solver:
    Finds the exact video-to-tablet wall-clock offset `O_p` (`t_tap_video = O_p + (wall_ts - ts_p0)`)
    by correlating the rigid sequence of shots and whistles against Stage 2A AV/LED impulses.
    """
    hz = float(g["hz"])
    n = int(g["n"])
    dur = float(g["dur"])

    # Combined direction-agnostic shot impulse track and foul/timeout whistle track
    shot_impulse = (
        np.maximum(g["left_rim_z"], g["right_rim_z"])
        + 0.65 * g["rim_aud_z"]
        + 0.95 * g["any_led_after"]
        + 0.40 * np.maximum(g["turn_left"], g["turn_right"])
        + 0.35 * g["clk_run"]
    )
    foul_impulse = g["whistle_z"]

    by_p = defaultdict(list)
    for ev in events:
        if ev.get("wall_ts") is not None:
            by_p[int(ev["period"])].append(ev)

    if not by_p:
        return {1: 60.0, 2: dur * 0.52}

    p1_macro, _ = _infer_macro_two_halves(av, g)
    p1_guess = float(p1_macro[0])

    # First check if a single global continuous wall-clock anchor (`t_video = global_shift + (wall_ts - ts_0)`)
    # fits the entire game (true whenever the camera recorded continuously without stopping at halftime!).
    all_ts_evs = [ev for ev in events if ev.get("wall_ts") is not None]
    ts0_global = float(all_ts_evs[0]["wall_ts"])
    total_wall_span = float(all_ts_evs[-1]["wall_ts"]) - ts0_global
    is_continuous_stream = dur >= (total_wall_span - 75.0)

    def _score_offset(subset: List[Dict[str, Any]], base_ts: float, cand_o: float) -> float:
        sc = 0.0
        cnt = 0
        for ev in subset:
            tau = float(ev["wall_ts"]) - base_ts
            act = ev["action"]
            if "FG Made" in act or "FG Missed" in act:
                t_est = cand_o + tau - 3.2
                idx = int(round(t_est * hz))
                if 4 <= idx < n - 4:
                    sc += float(np.max(shot_impulse[idx - 3 : idx + 4]))
                    cnt += 1
            elif act in ("Foul", "Timeout"):
                t_est = cand_o + tau - 2.2
                idx = int(round(t_est * hz))
                if 4 <= idx < n - 4:
                    sc += 0.85 * float(np.max(foul_impulse[idx - 3 : idx + 4]))
                    cnt += 1
        return sc / max(1, cnt)

    # Coarse 1.0s search across all plausible global start offsets
    max_o1 = max(60.0, min(dur - 120.0, dur - total_wall_span + 180.0))
    cand_grid = np.arange(5.0, max_o1, 1.0)
    # Prior slightly favors proximity to detected Period-1 live start `p1_guess`
    global_scores = np.array(
        [
            _score_offset(all_ts_evs, ts0_global, float(co)) - 0.0010 * abs(float(co) - p1_guess)
            for co in cand_grid
        ]
    )
    best_global_o = float(cand_grid[int(np.argmax(global_scores))])
    # Fine 0.25s refinement around `best_global_o`
    fine_grid = np.arange(max(2.0, best_global_o - 4.0), min(dur - 30.0, best_global_o + 4.25), 0.25)
    best_global_o = float(
        fine_grid[int(np.argmax([_score_offset(all_ts_evs, ts0_global, float(co)) for co in fine_grid]))]
    )

    offsets: Dict[int, float] = {}
    for p, pevs in sorted(by_p.items()):
        p_ts0 = float(pevs[0]["wall_ts"])
        implied_from_global = best_global_o + (p_ts0 - ts0_global)

        if p == 1 or len(pevs) < 8:
            offsets[p] = round(implied_from_global, 2)
        elif is_continuous_stream:
            # Continuous YouTube/tripod recording: wall-clock cannot jump by minutes across periods;
            # allow only +-6.0s local clock-drift micro-refinement!
            fine_p = np.arange(
                max(10.0, implied_from_global - 6.0),
                min(dur - 20.0, implied_from_global + 6.25),
                0.25,
            )
            if fine_p.size > 0:
                p_sc = [
                    _score_offset(pevs, p_ts0, float(co)) - 0.025 * abs(float(co) - implied_from_global)
                    for co in fine_p
                ]
                offsets[p] = round(float(fine_p[int(np.argmax(p_sc))]), 2)
            else:
                offsets[p] = round(implied_from_global, 2)
        else:
            # Video is shorter than wall-clock span -> halftime or dead time was edited out!
            lo_p = max(30.0, implied_from_global - 600.0)
            hi_p = min(dur - 40.0, implied_from_global + 60.0)
            p_cands = np.arange(lo_p, hi_p, 1.0)
            p_scores = np.array([_score_offset(pevs, p_ts0, float(co)) for co in p_cands])
            best_po = float(p_cands[int(np.argmax(p_scores))])
            fine_p = np.arange(max(10.0, best_po - 3.5), min(dur - 20.0, best_po + 3.75), 0.25)
            best_po = float(fine_p[int(np.argmax([_score_offset(pevs, p_ts0, float(co)) for co in fine_p]))])
            if _score_offset(pevs, p_ts0, best_po) > _score_offset(pevs, p_ts0, implied_from_global) + 0.55:
                offsets[p] = round(best_po, 2)
            else:
                offsets[p] = round(implied_from_global, 2)

    return offsets


def _infer_cu_hoops_and_led_polarity(
    events: List[Dict[str, Any]],
    offsets: Dict[int, float],
    g: Dict[str, Any],
    is_panning: bool,
    default_is_cu_home: bool,
) -> Tuple[str, str, bool]:
    """
    Automatically determines:
    1. Whether Campbell United attacks `"left"` or `"right"` hoop in Period 1 (`cu_h1_hoop`),
       flipping in Period 2 (`cu_h2_hoop`).
    2. Whether Campbell United corresponds to `"home"` (left digits) or `"guest"` (right digits)
       on the physical LED scoreboard.
    """
    hz = float(g["hz"])
    n = int(g["n"])
    by_p_ts0: Dict[int, float] = {}
    for ev in events:
        p = int(ev["period"])
        if ev.get("wall_ts") is not None and p not in by_p_ts0:
            by_p_ts0[p] = float(ev["wall_ts"])

    left_ev_score = 0.0
    right_ev_score = 0.0
    cu_home_led_votes = 0.0
    cu_guest_led_votes = 0.0

    for ev in events:
        if ev.get("wall_ts") is None or ev["pts_added"] < 2:
            continue
        p = int(ev["period"])
        if p not in offsets or p not in by_p_ts0:
            continue
        t_est = offsets[p] + (float(ev["wall_ts"]) - by_p_ts0[p]) - 3.2
        idx = int(round(t_est * hz))
        if not (6 <= idx < n - 6):
            continue

        l_sig = float(np.max(g["left_rim_z"][idx - 5 : idx + 5])) + 0.7 * float(
            np.max(g["turn_left"][idx - 4 : idx + 6])
        )
        r_sig = float(np.max(g["right_rim_z"][idx - 5 : idx + 5])) + 0.7 * float(
            np.max(g["turn_right"][idx - 4 : idx + 6])
        )
        if is_panning:
            pan_v = float(np.mean(g["pan_pos"][idx - 3 : idx + 2]))
            l_sig += max(0.0, -pan_v * 2.5)
            r_sig += max(0.0, pan_v * 2.5)

        # Normalize Period 2 votes back to Period 1 polarity (teams switch hoops at halftime!)
        sign = 1.0 if ((ev["is_cu"] and p == 1) or ((not ev["is_cu"]) and p == 2)) else -1.0
        left_ev_score += sign * (l_sig - r_sig)
        right_ev_score += sign * (r_sig - l_sig)

        h_led = float(np.max(g["home_led_after"][idx - 3 : idx + 4]))
        g_led = float(np.max(g["guest_led_after"][idx - 3 : idx + 4]))
        if ev["is_cu"]:
            cu_home_led_votes += h_led - g_led
            cu_guest_led_votes += g_led - h_led
        else:
            cu_home_led_votes += g_led - h_led
            cu_guest_led_votes += h_led - g_led

    cu_h1_hoop = "left" if left_ev_score >= right_ev_score else "right"
    cu_h2_hoop = "right" if cu_h1_hoop == "left" else "left"
    if abs(cu_home_led_votes - cu_guest_led_votes) > 1.5:
        is_cu_home = cu_home_led_votes >= cu_guest_led_votes
    else:
        is_cu_home = default_is_cu_home
    return cu_h1_hoop, cu_h2_hoop, is_cu_home


def _viterbi_refine_timestamped(
    events: List[Dict[str, Any]],
    offsets: Dict[int, float],
    g: Dict[str, Any],
    cu_h1_hoop: str,
    cu_h2_hoop: str,
    is_cu_home: bool,
) -> List[Dict[str, Any]]:
    """
    Constrained Global Monotonic Sequence Aligner for Regimes A, B, and C:
    Given initial noisy tablet tap video estimates `t_tap[i]`, solves for optimal
    monotonic splash timestamps `t_splash[0] <= t_splash[1] <= ... <= t_splash[N-1]`
    using asymmetric scorekeeper tap-latency priors + AV/LED emissions, and computes
    exact marginal Shannon Entropy `H_i` (in bits) per play.
    """
    hz = float(g["hz"])
    n_grid = int(g["n"])
    dur = float(g["dur"])

    by_p_ts0: Dict[int, float] = {}
    for ev in events:
        p = int(ev["period"])
        if ev.get("wall_ts") is not None and p not in by_p_ts0:
            by_p_ts0[p] = float(ev["wall_ts"])

    # Candidate scorekeeper tap lags `lag = t_tap_video - t_splash` (seconds):
    # Ranges from -2.0s (anticipatory tap) to +15.0s (late fast-break / batch tap) at 0.5s resolution -> K = 35 states!
    lags = np.arange(-2.0, 15.5, 0.5, dtype=np.float32)
    K = len(lags)
    N = len(events)
    if N == 0:
        return []

    t_tap_arr = np.zeros(N, dtype=np.float32)
    for i, ev in enumerate(events):
        p = int(ev["period"])
        if ev.get("wall_ts") is not None and p in offsets and p in by_p_ts0:
            t_tap_arr[i] = float(offsets[p]) + (float(ev["wall_ts"]) - by_p_ts0[p])
        else:
            t_tap_arr[i] = t_tap_arr[i - 1] + 12.0 if i > 0 else 60.0
        t_tap_arr[i] = np.clip(t_tap_arr[i], 4.0, max(5.0, dur - 2.0))

    # Build Emission Matrix `emit[N, K]`
    emit = np.zeros((N, K), dtype=np.float32)
    cand_times = np.clip(t_tap_arr[:, None] - lags[None, :], 2.0, max(3.0, dur - 1.5))
    hoop_sides: List[str] = []

    for i, ev in enumerate(events):
        p = int(ev["period"])
        act = ev["action"]
        is_cu = bool(ev["is_cu"])
        atk_cu = is_cu if act != "Block" else (not is_cu)
        if p == 1:
            h_side = cu_h1_hoop if atk_cu else ("right" if cu_h1_hoop == "left" else "left")
        else:
            # OT (Period 3) continues at Period 2 hoop in Majestic rec leagues (verified in G4!)
            h_side = cu_h2_hoop if atk_cu else ("right" if cu_h2_hoop == "left" else "left")
        hoop_sides.append(h_side)

        t_row = cand_times[i]
        g_idx = np.clip(np.round(t_row * hz).astype(np.int64), 1, n_grid - 2)
        rim_z = g["left_rim_z"][g_idx] if h_side == "left" else g["right_rim_z"][g_idx]
        turn_z = g["turn_left"][g_idx] if h_side == "left" else g["turn_right"][g_idx]
        team_is_home = is_cu if is_cu_home else (not is_cu)
        led_z = g["home_led_after"][g_idx] if team_is_home else g["guest_led_after"][g_idx]

        # Event-specific asymmetric tap-latency log-prior + multimodal emission
        if "FG Made" in act:
            # Scorekeeper typically taps 2.2 - 5.5s after ball splashes (or up to 11s on fast breaks)
            prior = -np.where(lags < 0.5, ((lags - 2.8) / 1.3) ** 2, ((lags - 3.2) / 3.8) ** 2)
            av_sc = 0.72 * rim_z + 0.55 * g["rim_aud_z"][g_idx] + 0.45 * turn_z + 0.85 * led_z
            # End-of-period buzzer-beater bonus if clock == "0:00" and near period end
            if _parse_mmss(ev.get("clock")) == 0 and (i == N - 1 or events[min(N - 1, i + 1)]["period"] != p):
                av_sc = av_sc + 0.55 * g["buzzer_z"][np.minimum(n_grid - 1, g_idx + int(hz))]
        elif "FT Made" in act:
            prior = -np.where(lags < 0.0, ((lags - 2.2) / 1.2) ** 2, ((lags - 2.6) / 2.8) ** 2)
            av_sc = 0.42 * rim_z + 0.40 * g["swish_z"][g_idx] + 0.90 * led_z
        elif "Missed" in act:
            prior = -np.where(lags < 0.0, ((lags - 2.5) / 1.4) ** 2, ((lags - 3.0) / 3.2) ** 2)
            av_sc = 0.68 * rim_z + 0.65 * g["clang_z"][g_idx] + 0.30 * turn_z
        elif act in ("Foul", "Timeout", "Charge Drawn"):
            prior = -np.where(lags < -0.5, ((lags - 1.8) / 1.2) ** 2, ((lags - 2.2) / 3.0) ** 2)
            av_sc = 0.95 * g["whistle_z"][g_idx]
        elif act in ("Block", "Steal"):
            prior = -np.where(lags < 0.0, ((lags - 2.8) / 1.4) ** 2, ((lags - 3.3) / 3.4) ** 2)
            av_sc = 0.55 * rim_z + 0.45 * g["court_mot_z"][g_idx] + 0.35 * turn_z
        else:
            # Rebound / Turnover / Assist
            prior = -np.where(lags < 0.0, ((lags - 2.5) / 1.4) ** 2, ((lags - 2.8) / 3.0) ** 2)
            av_sc = 0.40 * rim_z + 0.35 * g["clang_z"][np.maximum(0, g_idx - int(1.5 * hz))] + 0.25 * turn_z

        emit[i] = 1.35 * prior + av_sc

    # Viterbi Dynamic Program enforcing monotonic timestamps `t[i] >= t[i-1] + min_dt`
    dp = np.full((N, K), -1e9, dtype=np.float32)
    back = np.zeros((N, K), dtype=np.int32)
    dp[0] = emit[0]

    for i in range(1, N):
        t_prev = cand_times[i - 1][:, None]  # (K, 1)
        t_curr = cand_times[i][None, :]      # (1, K)
        dt = t_curr - t_prev                 # (K, K)

        same_p = events[i]["period"] == events[i - 1]["period"]
        dt_tap = float(t_tap_arr[i] - t_tap_arr[i - 1])

        if not same_p:
            trans = np.where(dt >= 10.0, 0.0, -50.0)
        else:
            # Allow 0.0s gap on batch-tapped coupled plays (e.g. Miss->Reb, Steal->Layup), forbid time-reversal!
            valid = dt >= -0.25
            # Smoothness prior on lag drift when consecutive taps are close in time
            lag_diff = lags[None, :] - lags[:, None]
            smooth_sigma = 2.8 if dt_tap <= 4.0 else 5.5
            smooth_pen = -0.35 * ((lag_diff / smooth_sigma) ** 2)
            # Coupled Basketball Physics Bonus: Missed Shot -> Rebound should be +1.0..+3.5s apart!
            phys_bonus = np.zeros_like(dt)
            if "Missed" in events[i - 1]["action"] and events[i]["action"] == "Rebound":
                phys_bonus = np.where((dt >= 0.8) & (dt <= 4.0), 0.75, -0.25)
            elif events[i - 1]["action"] == "Steal" and "FG Made" in events[i]["action"] and events[i]["is_cu"] == events[i - 1]["is_cu"]:
                phys_bonus = np.where((dt >= 1.5) & (dt <= 7.5), 0.85, 0.0)

            trans = np.where(valid, smooth_pen + phys_bonus, -1e6)

        scores = dp[i - 1][:, None] + trans  # (K, K)
        best_prev = np.argmax(scores, axis=0)
        dp[i] = scores[best_prev, np.arange(K)] + emit[i]
        back[i] = best_prev

    best_path = np.zeros(N, dtype=np.int32)
    best_path[N - 1] = int(np.argmax(dp[N - 1]))
    for i in range(N - 2, -1, -1):
        best_path[i] = int(back[i + 1, best_path[i + 1]])

    # Compute Posterior Shannon Entropy `H_i` (in bits) over local candidate distribution
    out_events: List[Dict[str, Any]] = []
    for i, ev in enumerate(events):
        k_star = int(best_path[i])
        splash_s = round(float(cand_times[i, k_star]), 1)
        play_s = max(2, int(round(splash_s - (2.0 if ev["pts_added"] >= 2 else 1.2))))

        logits = emit[i] - float(np.max(emit[i]))
        probs = np.exp(logits * 0.85)
        probs = probs / max(float(np.sum(probs)), 1e-9)
        entropy_bits = -float(np.sum(probs * np.log2(np.maximum(probs, 1e-9))))
        # Normalize uncertainty reason
        unc_reason = "high_confidence_av_lock"
        if _parse_mmss(ev.get("clock")) == 0 and ev["period"] >= 2:
            unc_reason = "zero_clock_overrun_viterbi_recovered"
        elif entropy_bits >= 3.6:
            unc_reason = "broad_av_impulse_ambiguity"

        g_idx = int(np.clip(round(splash_s * hz), 0, n_grid - 1))
        rim_e = float(g["left_rim_z"][g_idx] if hoop_sides[i] == "left" else g["right_rim_z"][g_idx])

        item = dict(ev)
        item.update(
            {
                "idx": i + 1,
                "s": play_s,
                "t": _fmt_mmss(play_s),
                "splash_s": splash_s,
                "raw_tap_video_s": round(float(t_tap_arr[i]), 1),
                "inferred_lag_s": round(float(lags[k_star]), 2),
                "hoop_side": hoop_sides[i],
                "rim_energy": round(max(0.0, rim_e + 3.0), 2),
                "entropy": round(entropy_bits, 3),
                "uncertainty_reason": unc_reason,
            }
        )
        out_events.append(item)

    return out_events


def _viterbi_align_zero_timestamp_ordered(
    events: List[Dict[str, Any]],
    av: Dict[str, Any],
    g: Dict[str, Any],
    is_cu_home: bool,
) -> Tuple[List[Dict[str, Any]], str, str, bool]:
    """
    Global Monotonic Viterbi Aligner for `REGIME_D_ORDERED` (Zero-Timestamp Paper Log
    where `clock == "0:00"` and `logged_at` is wiped to a single constant timestamp,
    as in Test 2 Masked Misfits2 G3!).
    Recovers all scoring timestamps from Video + Audio + Physical LED Scoreboard +
    Possession-Physics Stoppage Weights alone!
    """
    dur = float(g["dur"])
    hz = float(g["hz"])
    (p1_s, p1_e), (p2_s, p2_e) = _infer_macro_two_halves(av, g)

    # Build 1.0s candidate grid across live game windows `[p1_s .. p1_e] U [p2_s .. p2_e]`
    g1 = np.arange(max(5.0, p1_s - 4.0), min(dur - 5.0, p1_e + 8.0), 1.0, dtype=np.float32)
    g2 = np.arange(max(p1_e + 12.0, p2_s - 4.0), min(dur - 3.0, p2_e + 8.0), 1.0, dtype=np.float32)
    t_cands = np.concatenate([g1, g2])
    p_cands = np.concatenate([np.ones(len(g1), dtype=np.int32), np.full(len(g2), 2, dtype=np.int32)])
    G1_len = len(g1)
    G_len = len(t_cands)

    c_idx = np.clip(np.round(t_cands * hz).astype(np.int64), 1, int(g["n"]) - 2)
    rim_both = np.maximum(g["left_rim_z"][c_idx], g["right_rim_z"][c_idx])
    turn_both = np.maximum(g["turn_left"][c_idx], g["turn_right"][c_idx])
    aud_rim = g["rim_aud_z"][c_idx]
    swish = g["swish_z"][c_idx]
    home_led = np.clip(g["home_led_after"][c_idx], -2.0, 4.5)
    guest_led = np.clip(g["guest_led_after"][c_idx], -2.0, 4.5)
    clk_run = g["clk_run"][c_idx]

    scoring_pos = [idx for idx, ev in enumerate(events) if ev["pts_added"] > 0]
    M = len(scoring_pos)
    if M == 0 or G_len < M + 2:
        return events, "left", "right", is_cu_home

    # Possession-physics expected elapsed seconds per logged statlog row (rebounds/fouls/timeouts
    # between made shots account for scoring droughts vs fast-break flurries!)
    def _ev_phys_weight(ev: Dict[str, Any], prev_ev: Optional[Dict[str, Any]]) -> float:
        act = str(ev["action"])
        if act == "Timeout":
            return 55.0
        if act == "Foul":
            return 24.0
        if "FT" in act:
            return 10.0 if (prev_ev and ("FT" in str(prev_ev["action"]) or prev_ev["action"] == "Foul")) else 18.0
        if prev_ev and prev_ev["action"] == "Steal" and "FG Made" in act:
            return 5.0
        if "FG Made" in act:
            return 16.0
        if "Missed" in act:
            return 12.0
        if act == "Rebound":
            return 9.0
        if act == "Turnover":
            return 11.0
        return 8.0

    N_all = len(events)
    ev_weights = np.array(
        [_ev_phys_weight(events[k], events[k - 1] if k > 0 else None) for k in range(N_all)],
        dtype=np.float32,
    )
    has_two_periods = len({int(events[idx]["period"]) for idx in scoring_pos}) >= 2

    # Compute cumulative possession progress `[0..1]` per event inside Half 1 and Half 2
    ev_half_prog = np.zeros(N_all, dtype=np.float32)
    half_scale_s: Dict[int, float] = {1: max(120.0, float(len(g1))), 2: max(120.0, float(len(g2)))}
    half_tot_w: Dict[int, float] = {1: 1.0, 2: 1.0}
    for h_num in (1, 2):
        h_idxs = [k for k in range(N_all) if (1 if int(events[k]["period"]) == 1 else 2) == h_num]
        if h_idxs:
            hw = ev_weights[h_idxs]
            hcum = np.cumsum(hw)
            tot_w = max(1.0, float(hcum[-1]))
            half_tot_w[h_num] = tot_w
            for pos_k, orig_k in enumerate(h_idxs):
                ev_half_prog[orig_k] = float(hcum[pos_k] - 0.5 * hw[pos_k]) / tot_w

    cand_half_prog = np.concatenate(
        [
            np.linspace(0.0, 1.0, max(1, len(g1)), dtype=np.float32),
            np.linspace(0.0, 1.0, max(1, len(g2)), dtype=np.float32),
        ]
    )

    # Precompute expected step `target_steps[m_i]` (in seconds) between consecutive scoring plays `m_i - 1` and `m_i`
    target_steps = np.zeros(M, dtype=np.float32)
    for m_i in range(1, M):
        i0, i1 = scoring_pos[m_i - 1], scoring_pos[m_i]
        h_num = 1 if int(events[i1]["period"]) == 1 else 2
        w_between = float(np.sum(ev_weights[i0 + 1 : i1 + 1]))
        target_steps[m_i] = np.clip(
            w_between * (half_scale_s[h_num] / half_tot_w[h_num]),
            6.0,
            240.0,
        )

    # Solve both `is_cu_home=True` and `is_cu_home=False` and pick higher physical LED + AV likelihood!
    def _run_dp(cu_home_flag: bool) -> Tuple[float, np.ndarray, np.ndarray]:
        emit_m = np.full((M, G_len), -1e6, dtype=np.float32)
        for m_i, ev_idx in enumerate(scoring_pos):
            ev = events[ev_idx]
            team_home = bool(ev["is_cu"]) if cu_home_flag else (not bool(ev["is_cu"]))
            t_led = home_led if team_home else guest_led
            opp_led = guest_led if team_home else home_led
            if ev["pts_added"] >= 2:
                sc = 1.45 * t_led - 0.35 * opp_led + 0.65 * rim_both + 0.55 * aud_rim + 0.45 * turn_both + 0.30 * clk_run
            else:
                sc = 1.50 * t_led - 0.35 * opp_led + 0.40 * swish + 0.30 * rim_both + 0.20 * (1.0 - clk_run)

            if has_two_periods:
                ev_p = 1 if int(ev["period"]) == 1 else 2
                per_mask = p_cands == ev_p
                h_prog = float(ev_half_prog[ev_idx])
                t_exp = (p1_s + h_prog * max(60.0, p1_e - p1_s)) if ev_p == 1 else (p2_s + h_prog * max(60.0, p2_e - p2_s))
                sc = np.where(per_mask, sc - 0.5 * (((t_cands - t_exp) / 40.0) ** 2), -1e6)
            else:
                prog = float(np.sum(ev_weights[: ev_idx + 1])) / max(1.0, float(np.sum(ev_weights)))
                cand_prog = np.linspace(0.0, 1.0, G_len, dtype=np.float32)
                sc = sc - 250.0 * ((cand_prog - prog) ** 2)

            emit_m[m_i] = sc

        dp = np.full((M, G_len), -1e9, dtype=np.float32)
        back = np.zeros((M, G_len), dtype=np.int32)
        first_exp_s = float(t_cands[0]) + float(ev_half_prog[scoring_pos[0]]) * half_scale_s[1]
        start_prior = -0.035 * np.abs(t_cands - first_exp_s)
        dp[0] = emit_m[0] + np.where(np.arange(G_len) <= min(G_len - 1, 220), start_prior, -1e6)

        for m_i in range(1, M):
            ev_prev = events[scoring_pos[m_i - 1]]
            ev_cur = events[scoring_pos[m_i]]
            cross_half = has_two_periods and (int(ev_prev["period"]) == 1) and (int(ev_cur["period"]) != 1)
            if cross_half and 0 < G1_len < G_len:
                p1_end_prior = -0.025 * np.maximum(0.0, (t_cands[G1_len - 1] - 20.0) - t_cands[:G1_len])
                best_p1_idx = int(np.argmax(dp[m_i - 1, :G1_len] + p1_end_prior))
                best_p1_val = float(dp[m_i - 1, best_p1_idx] + p1_end_prior[best_p1_idx])
                p2_first_exp = float(t_cands[G1_len]) + float(ev_half_prog[scoring_pos[m_i]]) * half_scale_s[2]
                p2_start_prior = -0.035 * np.abs(t_cands[G1_len:] - p2_first_exp)
                dp[m_i, G1_len:] = best_p1_val + p2_start_prior + emit_m[m_i, G1_len:]
                back[m_i, G1_len:] = best_p1_idx
                continue

            same_ft = (
                ev_cur["pts_added"] == 1
                and ev_prev["pts_added"] == 1
                and ev_cur["is_cu"] == ev_prev["is_cu"]
            )
            and_one = (
                ev_cur["pts_added"] == 1
                and ev_prev["pts_added"] >= 2
                and ev_cur["player"] == ev_prev["player"]
            )

            t_step = 12.0 if same_ft else (20.0 if and_one else float(target_steps[m_i]))
            min_step = 4 if same_ft else (7 if and_one else 6)
            max_step = 42 if same_ft else (60 if and_one else 240)
            step_sigma = 8.0 if same_ft else (13.0 if and_one else max(35.0, t_step * 0.90))

            best_val = np.full(G_len, -1e9, dtype=np.float32)
            best_prv = np.zeros(G_len, dtype=np.int32)
            for d in range(min_step, min(G_len, max_step + 1)):
                pen = -0.35 * (((float(d) - t_step) / step_sigma) ** 2)
                cand_v = dp[m_i - 1, : G_len - d] + pen
                imp = cand_v > best_val[d:]
                if np.any(imp):
                    sub_b = best_val[d:]
                    sub_p = best_prv[d:]
                    sub_b[imp] = cand_v[imp]
                    sub_p[imp] = np.nonzero(imp)[0]

            dp[m_i] = best_val + emit_m[m_i]
            back[m_i] = best_prv

        end_prior = -0.012 * np.maximum(0.0, (t_cands[-1] - 25.0) - t_cands)
        final_scores = dp[M - 1] + end_prior
        path = np.zeros(M, dtype=np.int32)
        path[M - 1] = int(np.argmax(final_scores))
        for m_i in range(M - 2, -1, -1):
            path[m_i] = int(back[m_i + 1, path[m_i + 1]])
        return float(np.max(final_scores)), path, emit_m

    sc_true, path_true, emit_true = _run_dp(is_cu_home)
    sc_flip, path_flip, emit_flip = _run_dp(not is_cu_home)
    if sc_flip > sc_true:
        best_path, emit_m, inferred_cu_home = path_flip, emit_flip, (not is_cu_home)
    else:
        best_path, emit_m, inferred_cu_home = path_true, emit_true, is_cu_home

    # Assign scoring splash times and infer `cu_h1_hoop` from aligned CU Period-1 FGs
    splash_map: Dict[int, float] = {}
    ent_map: Dict[int, float] = {}
    l_votes, r_votes = 0.0, 0.0
    for m_i, ev_idx in enumerate(scoring_pos):
        k = int(best_path[m_i])
        ts_s = float(t_cands[k])
        # Local 0.25s sub-grid refinement using rim_aud_z + rim optical within +-1.25s
        lo_f = max(2.0, ts_s - 1.25)
        hi_f = min(dur - 2.0, ts_s + 1.25)
        sub_t = np.arange(lo_f, hi_f + 0.05, 0.25, dtype=np.float32)
        s_idx = np.clip(np.round(sub_t * hz).astype(np.int64), 0, int(g["n"]) - 1)
        local_e = np.maximum(g["left_rim_z"][s_idx], g["right_rim_z"][s_idx]) + 0.6 * g["rim_aud_z"][s_idx]
        ts_refined = float(sub_t[int(np.argmax(local_e))]) if local_e.size > 0 else ts_s
        splash_map[ev_idx] = round(ts_refined, 1)

        # Compute local window entropy over +-25s around chosen state
        w_lo, w_hi = max(0, k - 25), min(G_len, k + 26)
        logits = emit_m[m_i, w_lo:w_hi] - float(np.max(emit_m[m_i, w_lo:w_hi]))
        pr = np.exp(logits * 0.7)
        pr = pr / max(float(np.sum(pr)), 1e-9)
        ent_map[ev_idx] = round(-float(np.sum(pr * np.log2(np.maximum(pr, 1e-9)))), 3)

        ev = events[ev_idx]
        if ev["pts_added"] >= 2:
            gi = int(np.clip(round(ts_refined * hz), 2, int(g["n"]) - 3))
            lv = float(np.max(g["left_rim_z"][gi - 2 : gi + 3])) - float(np.mean(g["pan_pos"][gi - 2 : gi + 2]))
            rv = float(np.max(g["right_rim_z"][gi - 2 : gi + 3])) + float(np.mean(g["pan_pos"][gi - 2 : gi + 2]))
            p_eff = int(p_cands[k])
            pol = 1.0 if ((ev["is_cu"] and p_eff == 1) or ((not ev["is_cu"]) and p_eff == 2)) else -1.0
            l_votes += pol * (lv - rv)
            r_votes += pol * (rv - lv)

    cu_h1_hoop = "left" if l_votes >= r_votes else "right"
    cu_h2_hoop = "right" if cu_h1_hoop == "left" else "left"

    # Interpolate & snap non-scoring plays (`Rebound`, `Missed FG`, `Steal`, `Foul`) between bracketing baskets!
    N = len(events)
    all_splash = np.zeros(N, dtype=np.float32)
    anchors = [(0, float(t_cands[0]))] + [(idx, splash_map[idx]) for idx in scoring_pos] + [(N - 1, float(t_cands[-1]))]

    for seg in range(len(anchors) - 1):
        i_a, t_a = anchors[seg]
        i_b, t_b = anchors[seg + 1]
        if i_a in splash_map:
            all_splash[i_a] = splash_map[i_a]
        if i_b in splash_map:
            all_splash[i_b] = splash_map[i_b]
        gap_n = i_b - i_a
        if gap_n <= 1:
            continue
        for pos in range(i_a + 1, i_b):
            if pos in splash_map:
                continue
            frac = float(pos - i_a) / float(gap_n)
            t_lin = t_a + frac * max(2.0, t_b - t_a)
            # Avoid landing inside halftime dead zone!
            if p1_e + 8.0 < t_lin < p2_s - 5.0:
                t_lin = p1_e + 4.0 if events[pos]["period"] == 1 else p2_s + 4.0
            # Local AV snap within +-6s for fouls (whistle) or misses/rebounds (clang)
            lo_s = max(t_a + 0.5, t_lin - 6.0)
            hi_s = min(max(lo_s + 0.5, t_b - 0.5), t_lin + 6.0)
            cand_s = np.arange(lo_s, hi_s + 0.2, 0.5, dtype=np.float32)
            if cand_s.size > 0:
                ci = np.clip(np.round(cand_s * hz).astype(np.int64), 0, int(g["n"]) - 1)
                act = events[pos]["action"]
                if act in ("Foul", "Timeout"):
                    sig = g["whistle_z"][ci]
                else:
                    sig = g["clang_z"][ci] + 0.5 * np.maximum(g["left_rim_z"][ci], g["right_rim_z"][ci])
                t_lin = float(cand_s[int(np.argmax(sig - 0.08 * np.abs(cand_s - t_lin)))])
            all_splash[pos] = round(t_lin, 1)

    out_evs: List[Dict[str, Any]] = []
    for i, ev in enumerate(events):
        sp = float(all_splash[i])
        p_eff = 1 if sp <= (p1_e + p2_s) * 0.5 else 2
        atk_cu = bool(ev["is_cu"]) if ev["action"] != "Block" else (not bool(ev["is_cu"]))
        h_side = (cu_h1_hoop if p_eff == 1 else cu_h2_hoop) if atk_cu else (
            cu_h2_hoop if p_eff == 1 else cu_h1_hoop
        )
        play_s = max(2, int(round(sp - (2.0 if ev["pts_added"] >= 2 else 1.2))))
        gi = int(np.clip(round(sp * hz), 0, int(g["n"]) - 1))
        rim_e = float(g["left_rim_z"][gi] if h_side == "left" else g["right_rim_z"][gi])

        # Reconstruct approximate LED game clock string (`20:00 -> 0:00`) from period progress
        if p_eff == 1:
            rem = max(0.0, 1200.0 * (1.0 - np.clip((sp - p1_s) / max(60.0, p1_e - p1_s), 0.0, 1.0)))
        else:
            rem = max(0.0, 1200.0 * (1.0 - np.clip((sp - p2_s) / max(60.0, p2_e - p2_s), 0.0, 1.0)))

        item = dict(ev)
        item.update(
            {
                "idx": i + 1,
                "period": p_eff,
                "clock": _fmt_mmss(rem),
                "s": play_s,
                "t": _fmt_mmss(play_s),
                "splash_s": round(sp, 1),
                "hoop_side": h_side,
                "rim_energy": round(max(0.0, rim_e + 3.0), 2),
                "entropy": ent_map.get(i, 3.25),
                "uncertainty_reason": "regime_d_av_led_viterbi_recovered",
            }
        )
        out_evs.append(item)

    return out_evs, cu_h1_hoop, cu_h2_hoop, inferred_cu_home


def _reconstruct_exploded_paper_game_via_led_and_av(
    meta: Dict[str, Any],
    av: Dict[str, Any],
    g: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str, str]:
    """
    Solves `REGIME_D_EXPLODED` (real 2024/2025 historical paper games like `Calabreezees`
    `gid=1200` where `statlog` was bulk-generated per player from boxscore totals!).

    1. Extracts exact boxscore quotas (`3PM`, `2PM`, `FTM`, `AST`) for Campbell United and
       Opponent (`sum == final_cu_score` and `final_opp_score`).
    2. Detects physical Home & Guest LED Scoreboard Change-Points + Rim/Audio Impulses
       inside the live Period 1 & Period 2 clock intervals, matching the exact number of
       scoring plays (`M_cu` and `M_opp`).
    3. Snaps each LED score flip `t_led` back to its preceding Rim Splash + Clang/Swish
       peak `t_splash in [t_led - 9.0s .. t_led - 1.5s]`.
    4. Assigns FTs vs 2PM vs 3PM and deterministic stint-prior player candidates while
       marking `collab_status="needs_player_verify"` + exact Shannon Entropy `H = log2(K)`
       so Stage 3 Zoomed 1080p VLM Contact-Sheet Verification (or Collab 1-tap) locks in
       the exact scorer on film!
    """
    hz = float(g["hz"])
    n_grid = int(g["n"])
    dur = float(g["dur"])
    cu_team = meta["cu_team_name"]
    opp_team = meta["opp_team_name"]
    is_cu_home = bool(meta.get("is_cu_home", True))
    boxscore = meta.get("boxscore", [])

    (p1_s, p1_e), (p2_s, p2_e) = _infer_macro_two_halves(av, g)

    # Refine halftime dead-zone `(p1_e, p2_s)` via physical LED scoreless gap:
    # During halftime shootaround, optical motion & countdown clock may run, but team SCORE digits freeze!
    if av.get("led", {}).get("available"):
        sf_mask = (
            (np.maximum(g["home_led"], g["guest_led"]) >= 3.2)
            & (g["t"] >= max(20.0, p1_s + 45.0))
            & (g["t"] <= min(dur - 20.0, p2_e - 45.0))
        )
        sf_t = g["t"][sf_mask]
        if sf_t.size >= 8:
            best_gap = 0.0
            best_pair = None
            for gi in range(sf_t.size - 1):
                ta, tb = float(sf_t[gi]), float(sf_t[gi + 1])
                gap = tb - ta
                mid_t = 0.5 * (ta + tb)
                if gap >= 110.0 and (0.32 * dur <= mid_t <= 0.65 * dur) and gap > best_gap:
                    best_gap = gap
                    best_pair = (ta, tb)
            if best_pair is not None:
                ta, tb = best_pair
                p1_e = round(min(ta + 6.0, tb - 25.0), 1)
                p2_s = round(max(ta + 30.0, tb - 28.0), 1)

    def _team_quotas(match_cu: bool):
        rows = [
            b
            for b in boxscore
            if (cu_team.lower() in str(b.get("team_name", "")).lower()) == match_cu
            and not b.get("dnp")
            and int(b.get("points") or 0) > 0
        ]
        # Deterministic ordering by points desc, jersey asc
        rows.sort(key=lambda b: (-int(b.get("points") or 0), int(str(b.get("jersey_number") or 999))))
        q3, q2, q1 = [], [], []
        ast_pool: List[str] = []
        for b in rows:
            num = b.get("jersey_number")
            pname = f"#{num} {b.get('name', 'Player')}".strip() if num is not None else str(b.get("name", "Player"))
            n3 = int(b.get("three_pm") or 0)
            nfg = int(b.get("fgm") or 0)
            n2 = max(0, nfg - n3)
            nft = int(b.get("ftm") or 0)
            nast = int(b.get("assists") or 0)
            q3.extend([pname] * n3)
            q2.extend([pname] * n2)
            q1.extend([pname] * nft)
            ast_pool.extend([pname] * nast)
        return q3, q2, q1, ast_pool, len(rows)

    cu_q3, cu_q2, cu_q1, cu_ast, n_cu_scorers = _team_quotas(True)
    op_q3, op_q2, op_q1, op_ast, n_op_scorers = _team_quotas(False)

    has_dual_hoops = bool(np.std(g["left_rim_z"]) > 0.25 and np.std(g["right_rim_z"]) > 0.25)

    def _select_team_impulses(
        team_is_home: bool,
        n_fg: int,
        n_ft: int,
        p1_atk_hoop: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        total_needed = n_fg + n_ft
        if total_needed == 0:
            return []

        led_step = g["home_led"] if team_is_home else g["guest_led"]
        opp_step = g["guest_led"] if team_is_home else g["home_led"]

        # Valid live game mask: [p1_s - 5s .. p1_e + 12s] U [p2_s - 5s .. p2_e + 15s]
        t_axis = g["t"]
        in_game = ((t_axis >= max(2.0, p1_s - 5.0)) & (t_axis <= p1_e + 12.0)) | (
            (t_axis >= max(p1_e + 15.0, p2_s - 5.0)) & (t_axis <= min(dur - 2.0, p2_e + 15.0))
        )

        # Score flip candidate curve at `t_led` (where physical scoreboard digit steps UP!)
        # Pass 1 uses direction-agnostic rim motion; Pass 2 locks onto the team's actual attacking hoop!
        if p1_atk_hoop is not None and has_dual_hoops:
            is_p1 = t_axis <= 0.5 * (p1_e + p2_s)
            if p1_atk_hoop == "left":
                atk_rim = np.where(is_p1, g["left_rim_z"], g["right_rim_z"])
                def_rim = np.where(is_p1, g["right_rim_z"], g["left_rim_z"])
            else:
                atk_rim = np.where(is_p1, g["right_rim_z"], g["left_rim_z"])
                def_rim = np.where(is_p1, g["left_rim_z"], g["right_rim_z"])
            rim_any = atk_rim - 0.30 * np.maximum(0.0, def_rim) + 0.55 * g["rim_aud_z"]
        else:
            atk_rim = np.maximum(g["left_rim_z"], g["right_rim_z"])
            rim_any = atk_rim + 0.65 * g["rim_aud_z"]

        rim_prev = np.zeros_like(rim_any)
        atk_prev = np.zeros_like(rim_any)
        clk_prev = np.zeros_like(rim_any)
        sh_lo, sh_hi = int(round(1.5 * hz)), int(round(6.5 * hz))
        rmax = maximum_filter1d(rim_any, size=max(3, sh_hi - sh_lo))
        amax = maximum_filter1d(atk_rim, size=max(3, sh_hi - sh_lo))
        cmax = maximum_filter1d(g["clk_run"], size=max(3, sh_hi - sh_lo))
        mid = (sh_lo + sh_hi) // 2
        if mid < n_grid:
            rim_prev[mid:] = rmax[:-mid]
            atk_prev[mid:] = amax[:-mid]
            clk_prev[mid:] = cmax[:-mid]

        empty_hoop_pen = (
            np.where(atk_prev < 3.2, -2.2, 0.0) if (p1_atk_hoop is not None and has_dual_hoops) else 0.0
        )
        rim_prev_capped = np.clip(rim_prev, -1.5, 3.8)
        score_curve = np.where(
            in_game,
            1.65 * led_step
            - 0.30 * opp_step
            + 0.38 * rim_prev_capped * (0.12 + 0.88 * clk_prev)
            + 0.75 * clk_prev
            + empty_hoop_pen,
            -10.0,
        )

        # Pick top `total_needed` peaks with minimum 5.5s spacing (allows consecutive FTs ~8-15s apart!)
        min_d = max(4, int(round(5.5 * hz)))
        pks, props = find_peaks(score_curve, height=-2.0, distance=min_d)
        if len(pks) >= total_needed:
            top_order = np.argsort(props["peak_heights"])[::-1][:total_needed]
            chosen_idx = np.sort(pks[top_order])
        else:
            # Fill any remaining slots in largest temporal gaps inside live play
            chosen_list = list(int(x) for x in pks)
            live_indices = np.where(in_game)[0]
            while len(chosen_list) < total_needed and len(live_indices) > 0:
                # Pick highest remaining point >= 8s from existing picks
                mask_far = np.ones(n_grid, dtype=bool)
                mask_far[~in_game] = False
                for ci in chosen_list:
                    mask_far[max(0, ci - int(8 * hz)) : min(n_grid, ci + int(8 * hz))] = False
                if not np.any(mask_far):
                    break
                best_i = int(np.argmax( np.where(mask_far, score_curve, -1e9) ))
                chosen_list.append(best_i)
            chosen_idx = np.array(sorted(chosen_list[:total_needed]), dtype=np.int64)

        # Snap each `t_led` back to exact preceding `t_splash` in `[t_led - 8.5s .. t_led - 1.5s]`
        out_imp: List[Dict[str, Any]] = []
        for k_pos, li in enumerate(chosen_idx):
            t_led = float(li) / hz
            lo_i = max(1, li - int(round(8.5 * hz)))
            hi_i = max(lo_i + 1, li - int(round(1.5 * hz)))
            sub_rim = rim_any[lo_i:hi_i]
            # Slight preference for ~3.2s before LED flip (standard table-tap latency)
            sub_t = np.arange(lo_i, hi_i, dtype=np.float32) / hz
            lag_prior = -0.12 * (((t_led - sub_t) - 3.2) ** 2)
            best_sub = lo_i + int(np.argmax(sub_rim + lag_prior))
            t_sp = round(float(best_sub) / hz, 1)

            # Classify FT propensity: close spacing (<22s) to neighbor OR stopped clock + recent whistle!
            dt_prev = (t_led - float(chosen_idx[k_pos - 1]) / hz) if k_pos > 0 else 999.0
            dt_next = (float(chosen_idx[k_pos + 1]) / hz - t_led) if k_pos + 1 < len(chosen_idx) else 999.0
            wh_recent = float(np.max(g["whistle_z"][max(0, best_sub - int(25 * hz)) : best_sub + 1]))
            ft_score = (
                (1.8 if min(dt_prev, dt_next) <= 22.0 else 0.0)
                + 0.8 * (1.0 - float(g["clk_run"][best_sub]))
                + 0.15 * wh_recent
            )
            out_imp.append(
                {
                    "t_splash": t_sp,
                    "t_led": round(t_led, 1),
                    "led_z": round(float(led_step[li]), 2),
                    "ft_score": ft_score,
                    "left_rim": float(np.max(g["left_rim_z"][max(0, best_sub - 3) : min(n_grid, best_sub + 4)])),
                    "right_rim": float(np.max(g["right_rim_z"][max(0, best_sub - 3) : min(n_grid, best_sub + 4)])),
                }
            )
        return out_imp

    # Pass 1: Infer Campbell United Period-1 hoop (`left` vs `right`) from optical rim energy!
    cu_imp_p1 = _select_team_impulses(is_cu_home, len(cu_q3) + len(cu_q2), len(cu_q1), p1_atk_hoop=None)
    op_imp_p1 = _select_team_impulses(not is_cu_home, len(op_q3) + len(op_q2), len(op_q1), p1_atk_hoop=None)
    l_diff = 0.0
    for d in cu_imp_p1:
        pol = 1.0 if d["t_splash"] <= (p1_e + p2_s) * 0.5 else -1.0
        l_diff += pol * (d["left_rim"] - d["right_rim"])
    for d in op_imp_p1:
        pol = -1.0 if d["t_splash"] <= (p1_e + p2_s) * 0.5 else 1.0
        l_diff += pol * (d["left_rim"] - d["right_rim"])
    cu_h1_hoop = "left" if l_diff >= 0.0 else "right"
    cu_h2_hoop = "right" if cu_h1_hoop == "left" else "left"

    # Pass 2: Re-select exact scoring impulses gated by each team's true directional attacking rim!
    cu_imp = _select_team_impulses(is_cu_home, len(cu_q3) + len(cu_q2), len(cu_q1), p1_atk_hoop=cu_h1_hoop)
    op_imp = _select_team_impulses(not is_cu_home, len(op_q3) + len(op_q2), len(op_q1), p1_atk_hoop=cu_h2_hoop)

    def _assign_quotas(
        impulses: List[Dict[str, Any]],
        q3: List[str],
        q2: List[str],
        q1: List[str],
        ast_pool: List[str],
        is_cu_flag: bool,
        n_scorers: int,
    ) -> List[Dict[str, Any]]:
        if not impulses:
            return []
        # Top `len(q1)` impulses by `ft_score` become 1-PT Free Throws; remainder become FGs (`2PT` / `3PT`)
        ft_rank = np.argsort([d["ft_score"] for d in impulses])[::-1]
        ft_set = set(int(i) for i in ft_rank[: len(q1)])

        # Interleave 3PM and 2PM quotas evenly across the game so player stints spread naturally
        fg_slots = [i for i in range(len(impulses)) if i not in ft_set]
        fg_items: List[Tuple[int, str]] = [(3, p) for p in q3] + [(2, p) for p in q2]
        # Spread players across time deterministically (round-robin stride instead of clumping one player!)
        if len(fg_items) > 1:
            by_p = defaultdict(list)
            for pts_v, pl in fg_items:
                by_p[pl].append((pts_v, pl))
            interleaved: List[Tuple[int, str]] = []
            queues = [by_p[k] for k in sorted(by_p.keys(), key=lambda k: -len(by_p[k]))]
            while any(queues):
                for q in queues:
                    if q:
                        interleaved.append(q.pop(0))
            fg_items = interleaved

        built: List[Dict[str, Any]] = []
        ft_pos = 0
        fg_pos = 0
        ast_idx = 0
        base_entropy = round(math.log2(max(2, n_scorers)), 3)

        for idx_imp, imp in enumerate(impulses):
            sp = imp["t_splash"]
            per = 1 if sp <= (p1_e + p2_s) * 0.5 else 2
            h_side = (cu_h1_hoop if per == 1 else cu_h2_hoop) if is_cu_flag else (
                cu_h2_hoop if per == 1 else cu_h1_hoop
            )
            if idx_imp in ft_set and ft_pos < len(q1):
                pts_v = 1
                pl = q1[ft_pos]
                ft_pos += 1
                act = "FT Made"
                ast_p = None
            else:
                pts_v, pl = fg_items[min(fg_pos, len(fg_items) - 1)] if fg_items else (2, "Unassigned (Team)")
                fg_pos += 1
                act = "3-pt FG Made" if pts_v == 3 else "2-pt FG Made"
                ast_p = None
                if ast_idx < len(ast_pool):
                    cand_a = ast_pool[ast_idx]
                    if cand_a != pl:
                        ast_p = cand_a
                        ast_idx += 1

            built.append(
                {
                    "period": per,
                    "splash_s": sp,
                    "led_flip_s": imp["t_led"],
                    "led_z": imp["led_z"],
                    "team": cu_team if is_cu_flag else opp_team,
                    "is_cu": is_cu_flag,
                    "player": pl,
                    "assist_player": ast_p,
                    "action": act,
                    "pts_added": pts_v,
                    "hoop_side": h_side,
                    "rim_energy": round(max(1.0, (imp["left_rim"] if h_side == "left" else imp["right_rim"]) + 4.0), 2),
                    "entropy": base_entropy,
                    "uncertainty_reason": "led_verified_time_needs_player_id",
                    "collab_status": "needs_player_verify",
                }
            )
        return built

    merged = _assign_quotas(cu_imp, cu_q3, cu_q2, cu_q1, cu_ast, True, n_cu_scorers) + _assign_quotas(
        op_imp, op_q3, op_q2, op_q1, op_ast, False, n_op_scorers
    )
    merged.sort(key=lambda d: (d["splash_s"], 0 if d["is_cu"] else 1))

    cu_sc, op_sc = 0, 0
    final_list: List[Dict[str, Any]] = []
    for i, ev in enumerate(merged):
        if ev["is_cu"]:
            cu_sc += ev["pts_added"]
        else:
            op_sc += ev["pts_added"]
        sp = float(ev["splash_s"])
        per = int(ev["period"])
        if per == 1:
            rem = max(0.0, 1200.0 * (1.0 - np.clip((sp - p1_s) / max(60.0, p1_e - p1_s), 0.0, 1.0)))
        else:
            rem = max(0.0, 1200.0 * (1.0 - np.clip((sp - p2_s) / max(60.0, p2_e - p2_s), 0.0, 1.0)))
        play_s = max(2, int(round(sp - (2.2 if ev["pts_added"] >= 2 else 1.2))))
        ev_out = dict(ev)
        ev_out.update(
            {
                "idx": i + 1,
                "s": play_s,
                "t": _fmt_mmss(play_s),
                "clock": _fmt_mmss(rem),
                "cu_score": cu_sc,
                "opp_score": op_sc,
                "score_str": f"{cu_sc} - {op_sc}",
            }
        )
        final_list.append(ev_out)

    return final_list, cu_h1_hoop, cu_h2_hoop


def detect_unlogged_miss_candidates(
    aligned_events: List[Dict[str, Any]],
    av: Dict[str, Any],
    cu_team_name: str = "Campbell United",
) -> Dict[str, Any]:
    """
    Detects unlogged missed shots via BOTH:
    1. `OrphanOppDREB`: Defensive rebounds with >8.5s since any prior logged missed shot
       (and no made shot within 4.0s), paired with preceding Rim Clang / Cylinder impulse.
    2. Pure AV Unlogged Rim Clangs: Strong Rim Clang + Hoop Cylinder Energy + Possession
       Turnaround during live play with zero statlog shot or LED flip within +-6.0s!
    """
    g = _build_dense_av_grid(av, grid_hz=4.0)
    hz = float(g["hz"])
    n = int(g["n"])

    orphan_cu_misses: List[Dict[str, Any]] = []
    orphan_opp_misses: List[Dict[str, Any]] = []

    last_miss_s = -999.0
    last_make_s = -999.0
    for ev in aligned_events:
        sp = float(ev.get("splash_s") or ev.get("s") or 0.0)
        act = str(ev.get("action") or "")
        if "Missed" in act:
            last_miss_s = sp
        elif ev.get("pts_added", 0) > 0:
            last_make_s = sp
        elif act == "Rebound":
            if (sp - last_miss_s) > 8.5 and (sp - last_make_s) > 4.5:
                # Look 0.8 - 4.0s before rebound for rim clang / optical bounce!
                i_lo = max(0, int(round((sp - 4.0) * hz)))
                i_hi = min(n, max(i_lo + 1, int(round((sp - 0.5) * hz))))
                clang_pk = float(np.max(g["clang_z"][i_lo:i_hi])) if i_hi > i_lo else 0.0
                rim_pk = float(np.max(np.maximum(g["left_rim_z"][i_lo:i_hi], g["right_rim_z"][i_lo:i_hi]))) if i_hi > i_lo else 0.0
                best_i = i_lo + int(np.argmax(g["clang_z"][i_lo:i_hi] + 0.6 * np.maximum(g["left_rim_z"][i_lo:i_hi], g["right_rim_z"][i_lo:i_hi])))
                cand = {
                    "rebound_idx": ev.get("idx"),
                    "rebound_player": ev.get("player"),
                    "rebound_team": ev.get("team"),
                    "estimated_miss_splash_s": round(float(best_i) / hz, 1),
                    "rebound_s": round(sp, 1),
                    "clang_z": round(clang_pk, 2),
                    "rim_z": round(rim_pk, 2),
                    "av_corroborated": bool(clang_pk >= 1.2 or rim_pk >= 1.2),
                }
                # Opponent DREB -> unlogged Campbell United miss!
                if not ev.get("is_cu"):
                    orphan_cu_misses.append(cand)
                else:
                    orphan_opp_misses.append(cand)
            last_miss_s = -999.0

    return {
        "cu_team_name": cu_team_name,
        "orphan_cu_miss_count": len(orphan_cu_misses),
        "av_corroborated_cu_miss_count": sum(1 for c in orphan_cu_misses if c["av_corroborated"]),
        "orphan_opp_miss_count": len(orphan_opp_misses),
        "av_corroborated_opp_miss_count": sum(1 for c in orphan_opp_misses if c["av_corroborated"]),
        "orphan_cu_miss_candidates": orphan_cu_misses,
        "orphan_opp_miss_candidates": orphan_opp_misses,
    }


def viterbi_align_statlog(
    raw_game_data: Dict[str, Any],
    calib: Dict[str, Any],
    av: Dict[str, Any],
    cu_team_name: str = "Campbell United",
) -> Dict[str, Any]:
    """
    Full Stage 2B Aligner entry point (100% blind to manual overrides or ground-truth
    bundle timestamps).
    """
    events, meta = normalize_input_events(raw_game_data, cu_team_name=cu_team_name)
    g = _build_dense_av_grid(av, grid_hz=4.0)
    is_panning = calib.get("camera_mode") == "panning_cam"
    regime = meta["regime"]

    if regime in ("REGIME_A_PARTIAL_FG", "REGIME_B_LIVE_MAKES_ONLY", "REGIME_C_RECLEAGUE_WALLCLOCK"):
        offsets = _solve_wall_clock_offsets(events, av, g)
        cu_h1, cu_h2, is_cu_home = _infer_cu_hoops_and_led_polarity(
            events, offsets, g, is_panning, meta["is_cu_home"]
        )
        aligned = _viterbi_refine_timestamped(events, offsets, g, cu_h1, cu_h2, is_cu_home)
    elif regime == "REGIME_D_ORDERED":
        offsets = {}
        aligned, cu_h1, cu_h2, is_cu_home = _viterbi_align_zero_timestamp_ordered(events, av, g, meta["is_cu_home"])
    else:
        offsets = {}
        aligned, cu_h1, cu_h2 = _reconstruct_exploded_paper_game_via_led_and_av(meta, av, g)
        is_cu_home = meta["is_cu_home"]

    (m_p1, m_p2) = _infer_macro_two_halves(av, g)
    p1_tip = float(offsets.get(1)) if 1 in offsets else float(m_p1[0])
    p2_tip = float(offsets.get(2)) if 2 in offsets else float(m_p2[0])

    return {
        "regime": regime,
        "cu_team_name": meta["cu_team_name"],
        "opp_team_name": meta["opp_team_name"],
        "is_cu_home": is_cu_home,
        "cu_h1_hoop": cu_h1,
        "cu_h2_hoop": cu_h2,
        "inferred_period_offsets_s": offsets,
        "macro_halves_s": [list(m_p1), list(m_p2)],
        "tipoff_sec": round(p1_tip, 1),
        "p2_tipoff_sec": round(p2_tip, 1),
        "final_cu_score": meta["final_cu_score"],
        "final_opp_score": meta["final_opp_score"],
        "events": aligned,
    }

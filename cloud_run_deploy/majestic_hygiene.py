"""
majestic_hygiene.py — System-Level Majestic Statlog Sanitizer, Multi-Regime (A/B/C/D)
PBP Reconstructor, Possession-Imputed True Shooting Estimator, Active-Learning
Shannon Entropy Scorer, Scorer Reliability Gate, and Tier-Weighted Stint Solver (v3.0).

Addresses 5 Systemic Failure Modes discovered on film & raw JSON audits across 96 games:
1. Null-Period DNP Timeline Traps (`period: null` or `stat_type == 'dnp'` mixed into `statlog`).
2. Fat-Finger Double-Tap Phantom Misses (same player `MISS -> MAKE` <=3s with no rebound between).
3. Unpaused-Timer `0:00` Clock Overruns (e.g., 46 events at `0:00` in CU G4 P2, 31 in LT Wk4, 39 in LT Wk2)
   repaired via `logged_at` Dead-Ball-Stripped Active Clock reconstruction, cleanly distinguished
   from Regime D bulk paper-scorebook imports (`nonzero_clock_count == 0` and `logged_span_sec < 300s`).
4. Unlogged Missed Shots (`OrphanOppDREB`: opponent DREBs with >8.5s since any logged miss)
   repaired at the team level via Possession-Imputed True FGA / FG% / eFG% bounds, while strictly
   banning fake `100% FG%` on `MAKES_ONLY` games (emitting `pts_per_fgm` & `three_point_rate_of_fgm`).
5. Inconsistent Turnover & Sub Tracking (`TOV` reliability gate >=10 combined TOVs;
   Tier-2 vs Tier-3 soft-prior event weights + >=3.0m exposure gate in stint solving),
   plus v3.0 Multi-Regime (A/B/C/D) sequence reconstruction and Active-Learning Entropy scoring.
"""

import json
import math
from collections import defaultdict
from datetime import datetime

HYGIENE_VERSION = "3.0"

REBOUND_STAT_TYPES = {"rebound", "dreb", "oreb", "reb"}

REGIME_A = "REGIME_A_PARTIAL_FG"
REGIME_B = "REGIME_B_LIVE_MAKES_ONLY"
REGIME_C = "REGIME_C_RECLEAGUE_WALLCLOCK"
REGIME_D = "REGIME_D_ZERO_CLOCK_PAPER"

REGIME_LABELS = {
    REGIME_A: "Regime A (Live Clock + Partial Misses)",
    REGIME_B: "Regime B (Live Clock, Makes Only)",
    REGIME_C: "Regime C (RecLeague Wall-Clock PBP)",
    REGIME_D: "Regime D (Paper Scorebook Import)",
}


def parse_clk(c):
    if not c or ":" not in str(c):
        return 0
    a, b = str(c).split(":")[:2]
    try:
        return int(a) * 60 + int(float(b))
    except Exception:
        return 0


def fmt_clk_from_elapsed(per, el):
    p = int(per or 1)
    p_start = 0.0 if p == 1 else (1200.0 if p == 2 else 2400.0 + (p - 3) * 120.0)
    p_dur = 1200.0 if p in (1, 2) else 120.0
    rem = max(0, min(int(p_dur), int(round(p_dur - (float(el) - p_start)))))
    return f"{rem // 60}:{rem % 60:02d}"


def raw_elapsed(per, clk):
    p = int(per or 1)
    r = parse_clk(clk)
    if p == 1:
        return max(0, min(1200, 1200 - r))
    if p == 2:
        return 1200 + max(0, min(1200, 1200 - r))
    return 2400 + (p - 3) * 120 + max(0, min(120, 120 - r))


def parse_iso(ts):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def norm_name(jersey, name):
    j = str(jersey or "").strip()
    nm = (name or "").strip()
    first = nm.split()[0] if nm else ""
    return f"#{j} {first}".strip()


def full_display_name(jersey, name):
    j = str(jersey or "").strip()
    nm = (name or "Player").strip()
    if j and not nm.startswith("#"):
        return f"#{j} {nm}".strip()
    return nm


def box_stat_sum(b):
    return (
        int(b.get("points") or 0)
        + int(b.get("rebounds") or 0)
        + int(b.get("assists") or 0)
        + int(b.get("steals") or 0)
        + int(b.get("blocks") or 0)
        + int(b.get("turnovers") or 0)
        + int(b.get("fouls") or 0)
        + int(b.get("techs") or b.get("tech_fouls") or 0)
        + int(b.get("fga") or 0)
        + int(b.get("fgm") or 0)
        + int(b.get("fta") or 0)
        + int(b.get("ftm") or 0)
    )


def is_active_box_row(b):
    return (not b.get("dnp")) or (box_stat_sum(b) > 0)


def classify_pbp_regime(gdata, team_id=None, recleague_data=None):
    """
    Classifies a game into one of the 4 canonical PBP Regimes:
      - REGIME_A_PARTIAL_FG: Live iPad clock + logged_at + tracked missed shots (Holiday '26 G3-G4)
      - REGIME_B_LIVE_MAKES_ONLY: Live iPad clock + logged_at, zero misses logged (Spring '26 - Holiday '26 G2)
      - REGIME_C_RECLEAGUE_WALLCLOCK: RecLeague wall-clock `pbp_entries` timeline (Holiday '25 / Winter '26)
      - REGIME_D_ZERO_CLOCK_PAPER: Bulk paper-scorebook import (`clock == '0:00'` and sub-5m batch `logged_at`)
    """
    raw_statlog = [
        r for r in (gdata or {}).get("statlog", [])
        if r.get("period") is not None and r.get("stat_type") != "dnp"
    ]
    nonzero_clk = sum(1 for r in raw_statlog if parse_clk(r.get("clock")) > 0)
    ts_vals = [parse_iso(r.get("logged_at")) for r in raw_statlog]
    ts_clean = [x for x in ts_vals if x is not None]
    logged_span = (max(ts_clean) - min(ts_clean)) if len(ts_clean) >= 2 else 0.0

    bx = [b for b in (gdata or {}).get("boxscore", []) if not b.get("dnp")]
    fgm_all = sum(int(b.get("fgm") or 0) for b in bx)
    fga_all = sum(int(b.get("fga") or 0) for b in bx)
    sl_misses = sum(
        1 for r in raw_statlog
        if r.get("stat_type") in ("shot", "freethrow") and r.get("made") is False
    )
    miss_logged = max(0, fga_all - fgm_all) + sl_misses

    is_live_ipad = (nonzero_clk > 0) or (logged_span >= 300.0 and len(raw_statlog) >= 15)
    if is_live_ipad:
        return REGIME_A if miss_logged > 0 else REGIME_B

    if recleague_data and recleague_data.get("pbp_entries"):
        return REGIME_C

    return REGIME_D


def sanitize_majestic_game(gdata, team_id, game_label="", recleague_data=None):
    """
    Runs the 5-stage ingestion hygiene pass on a raw Majestic `*_full.json` object (v3.0).
    100% backward-compatible with v2.3 callers while supporting Regimes A, B, C, and D.
    Returns `(clean_logs, hygiene_summary)`.
    """
    raw_statlog = gdata.get("statlog", [])
    null_dnp_dropped = sum(
        1 for r in raw_statlog if r.get("period") is None or r.get("stat_type") == "dnp"
    )
    logs = sorted(
        [
            r for r in raw_statlog
            if r.get("period") is not None and r.get("stat_type") != "dnp"
        ],
        key=lambda r: (int(r.get("period") or 1), int(r.get("id") or 0)),
    )

    nonzero_clock_count = sum(1 for r in logs if parse_clk(r.get("clock")) > 0)
    all_ts = [parse_iso(r.get("logged_at")) for r in logs]
    valid_ts = [x for x in all_ts if x is not None]
    logged_span_sec = round((max(valid_ts) - min(valid_ts)) if len(valid_ts) >= 2 else 0.0, 2)
    pbp_regime = classify_pbp_regime(gdata, team_id=team_id, recleague_data=recleague_data)
    is_paper_import = (pbp_regime in (REGIME_C, REGIME_D)) and nonzero_clock_count == 0 and logged_span_sec < 300.0

    # Stage 1: Deduplicate adjacent same-player MISS -> MAKE fat-finger taps (<=3s, no rebound between)
    drop_ids = set()
    if not is_paper_import:
        shot_indices = [i for i, r in enumerate(logs) if r.get("stat_type") == "shot"]
        for idx_pos in range(len(shot_indices) - 1):
            i0, i1 = shot_indices[idx_pos], shot_indices[idx_pos + 1]
            r0, r1 = logs[i0], logs[i1]
            if (
                r0.get("player_id") == r1.get("player_id")
                and r0.get("made") is False
                and r1.get("made") is True
                and r0.get("value") == r1.get("value")
                and abs(
                    raw_elapsed(r1.get("period"), r1.get("clock"))
                    - raw_elapsed(r0.get("period"), r0.get("clock"))
                )
                <= 3
            ):
                between_types = [logs[k].get("stat_type") for k in range(i0 + 1, i1)]
                if not any(bt in REBOUND_STAT_TYPES for bt in between_types):
                    drop_ids.add(r0["id"])

    clean_logs = [dict(r) for r in logs if r.get("id") not in drop_ids]

    # Stage 1B: Repair Majestic's Paper-Import `home_team_id` Stamp Bug via `boxscore` player->team map
    pid_to_team = {}
    for b in gdata.get("boxscore", []):
        pid = b.get("player_id")
        if pid is not None and b.get("team_id") is not None:
            pid_to_team[pid] = (b.get("team_id"), b.get("team_name") or "")

    team_id_repaired = 0
    for r in clean_logs:
        pid = r.get("player_id")
        if pid in pid_to_team:
            true_tid, true_tname = pid_to_team[pid]
            if r.get("team_id") != true_tid:
                r["team_id"] = true_tid
                if true_tname:
                    r["team_name"] = true_tname
                team_id_repaired += 1

    # Stage 2: Repair Majestic's Unpaused-Clock `0:00` Overrun via `logged_at` Active Clock
    # (Strictly on live-clock Regimes A & B; paper imports get uniform proportional span without false overrun counts)
    by_period = defaultdict(list)
    for r in clean_logs:
        by_period[int(r.get("period") or 1)].append(r)

    frozen_fixed = 0
    overrun_periods = 0
    if is_paper_import:
        n_tot = max(1, len(clean_logs))
        for idx_r, r in enumerate(clean_logs):
            r["_clean_el"] = 2400.0 * (idx_r + 0.5) / n_tot
            r["_is_zero_overrun"] = False
            r["_is_paper_import"] = True
    else:
        for per, plogs in by_period.items():
            p_start = 0.0 if per == 1 else (1200.0 if per == 2 else 2400.0 + (per - 3) * 120.0)
            p_dur = 1200.0 if per in (1, 2) else 120.0
            p_end = p_start + p_dur
            zero_cnt = sum(1 for r in plogs if parse_clk(r.get("clock")) == 0)
            ts_vals = [parse_iso(r.get("logged_at")) for r in plogs]

            if (
                ((per in (1, 2) and zero_cnt >= 10) or (per >= 3 and zero_cnt >= 6))
                and all(x is not None for x in ts_vals)
                and len(plogs) >= 5
            ):
                overrun_periods += 1
                frozen_fixed += zero_cnt
                act = [0.0]
                for i in range(1, len(plogs)):
                    dt = max(0.0, ts_vals[i] - ts_vals[i - 1])
                    st_prev = plogs[i - 1].get("stat_type") or ""
                    dt_play = (
                        min(dt, 4.0)
                        if (st_prev.startswith("timeout") or st_prev in ("foul", "freethrow"))
                        else min(dt, 24.0)
                    )
                    act.append(act[-1] + dt_play)
                tot_act = act[-1] or 1.0
                first_el = raw_elapsed(per, plogs[0].get("clock")) - p_start
                usable_start = p_start + min(30.0, max(0.0, first_el))
                usable_span = (p_end - 1.0) - usable_start
                for r, ac in zip(plogs, act):
                    r["_clean_el"] = usable_start + (ac / tot_act) * usable_span
                    r["_is_zero_overrun"] = (parse_clk(r.get("clock")) == 0)
                    r["_reconstructed_clock"] = fmt_clk_from_elapsed(per, r["_clean_el"])
            else:
                zero_run = []
                last_nonzero_el = p_start
                for r in plogs:
                    el = raw_elapsed(per, r.get("clock"))
                    if parse_clk(r.get("clock")) > 0:
                        last_nonzero_el = max(last_nonzero_el, float(el))
                        r["_clean_el"] = last_nonzero_el
                        r["_is_zero_overrun"] = False
                        zero_run = []
                    else:
                        zero_run.append(r)
                if zero_run:
                    n = len(zero_run)
                    for k, r in enumerate(zero_run):
                        r["_clean_el"] = last_nonzero_el + ((k + 1) / (n + 1)) * max(
                            0.0, (p_end - 0.1) - last_nonzero_el
                        )
                        r["_is_zero_overrun"] = (n >= 2)
                        r["_reconstructed_clock"] = fmt_clk_from_elapsed(per, r["_clean_el"])
                    if n >= 2:
                        frozen_fixed += n

    # Stage 3: Possession-Imputed Orphan Misses & TOV Tracking Reliability Gate
    bx_t = [b for b in gdata.get("boxscore", []) if b.get("team_id") == team_id and is_active_box_row(b)]
    bx_o = [b for b in gdata.get("boxscore", []) if b.get("team_id") != team_id and is_active_box_row(b)]

    fgm_t = sum(int(b.get("fgm") or 0) for b in bx_t)
    raw_fga_t = sum(int(b.get("fga") or 0) for b in bx_t)
    tpm_t = sum(int(b.get("three_pm") or 0) for b in bx_t)
    twopm_t = max(0, fgm_t - tpm_t)
    ftm_t = sum(int(b.get("ftm") or 0) for b in bx_t)
    pts_bx_t = sum(int(b.get("points") or 0) for b in bx_t)

    fgm_o = sum(int(b.get("fgm") or 0) for b in bx_o)
    raw_fga_o = sum(int(b.get("fga") or 0) for b in bx_o)
    miss_logged = (raw_fga_t - fgm_t) + (raw_fga_o - fgm_o)

    tov_t = sum(int(b.get("turnovers") or 0) for b in bx_t)
    tov_o = sum(int(b.get("turnovers") or 0) for b in bx_o)

    orphan_opp_dreb = 0
    orphan_team_dreb = 0
    if not is_paper_import:
        last_miss_el = -999.0
        for r in clean_logs:
            el = r["_clean_el"]
            st = r.get("stat_type")
            if st in ("shot", "freethrow") and r.get("made") is False:
                last_miss_el = el
            elif st in REBOUND_STAT_TYPES:
                if el - last_miss_el > 8.5:
                    if r.get("team_id") != team_id:
                        orphan_opp_dreb += 1
                    else:
                        orphan_team_dreb += 1
                last_miss_el = -999.0

    regime = "PARTIAL_FG" if (miss_logged > 0 and not is_paper_import) else "MAKES_ONLY"
    team_drop = sum(1 for r in logs if r.get("id") in drop_ids and r.get("team_id") == team_id)
    clean_fga_t = raw_fga_t - team_drop
    imputed_fga_t = (clean_fga_t + orphan_opp_dreb) if regime == "PARTIAL_FG" else None
    tov_reliable = (tov_t + tov_o) >= 10

    gi = gdata.get("game", {})
    sched_raw = gi.get("scheduled_at") or ""
    local_date = sched_raw[:10]
    if sched_raw:
        try:
            from zoneinfo import ZoneInfo
            local_date = (
                datetime.fromisoformat(str(sched_raw).replace("Z", "+00:00"))
                .astimezone(ZoneInfo("America/Los_Angeles"))
                .strftime("%Y-%m-%d")
            )
        except Exception:
            local_date = sched_raw[:10]
    is_home = (gi.get("home_team_id") == team_id)
    pts_team = int(gi.get("home_score" if is_home else "away_score") or pts_bx_t or 0)
    pts_opp = int(gi.get("away_score" if is_home else "home_score") or 0)
    fg_pts_t = twopm_t * 2 + tpm_t * 3
    pts_per_fgm = round(fg_pts_t / fgm_t, 2) if fgm_t > 0 else None
    three_rate_fgm = round(100.0 * tpm_t / fgm_t, 1) if fgm_t > 0 else None

    hygiene = {
        "hygiene_version": HYGIENE_VERSION,
        "game_label": game_label,
        "date": local_date,
        "matchup": f"{gi.get('home_team', '')} {gi.get('home_score', '')}-{gi.get('away_score', '')} {gi.get('away_team', '')}".strip(),
        "regime": regime,
        "pbp_regime": pbp_regime,
        "regime_short": REGIME_LABELS.get(pbp_regime, pbp_regime),
        "statlog_count": len(clean_logs),
        "nonzero_clock_count": nonzero_clock_count,
        "logged_span_sec": logged_span_sec,
        "null_dnp_dropped": null_dnp_dropped,
        "statlog_team_ids_repaired": team_id_repaired,
        "fat_finger_misses_removed": len(drop_ids),
        "overrun_periods_reconstructed": overrun_periods,
        "frozen_zero_clock_events_repaired": frozen_fixed,
        "orphan_unlogged_team_misses": orphan_opp_dreb if regime == "PARTIAL_FG" else None,
        "orphan_unlogged_opp_misses": orphan_team_dreb if regime == "PARTIAL_FG" else None,
        "fgm": fgm_t,
        "twopm": twopm_t,
        "threepm": tpm_t,
        "ftm": ftm_t,
        "pts_team": pts_team,
        "pts_opp": pts_opp,
        "pts_per_fgm": pts_per_fgm,
        "three_point_rate_of_fgm": three_rate_fgm,
        # Never expose misleading `FGM/FGM` (fake 100% FG%) as a shot-attempt ratio on MAKES_ONLY games
        "logged_fg": f"{fgm_t}/{raw_fga_t}" if regime == "PARTIAL_FG" else f"{fgm_t} FGM ({tpm_t} 3PM)",
        "logged_fg_pct": round(100.0 * fgm_t / max(1, raw_fga_t), 1) if regime == "PARTIAL_FG" else None,
        "logged_efg_pct": round(100.0 * (fgm_t + 0.5 * tpm_t) / max(1, raw_fga_t), 1) if regime == "PARTIAL_FG" else None,
        "imputed_true_fg": f"~{fgm_t}/{imputed_fga_t}" if imputed_fga_t else None,
        "imputed_true_fg_pct": round(100.0 * fgm_t / imputed_fga_t, 1) if imputed_fga_t else None,
        "imputed_true_efg_pct": round(100.0 * (fgm_t + 0.5 * tpm_t) / imputed_fga_t, 1) if imputed_fga_t else None,
        "logged_tov_team_opp": f"{tov_t}/{tov_o}",
        "tov_tracking_reliable": tov_reliable,
    }
    return clean_logs, hygiene


def solve_tier_weighted_stints(gdata, clean_logs, team_id, step=20):
    """
    Tier-Weighted Soft-Prior Stint Solver (v3.0, backward-compatible with v2.3):
    - Tier 2 (Scoreboard/Ref: Made FG, FT, Foul) -> +120.0 hard anchor
    - Tier 3 (Discretionary Table Tap: Missed FG, REB, AST, STL, BLK, TOV) -> +14.0 soft prior
      (cannot force two 9.0*2=18.0 live-play teleportation subs if a single jersey was mis-tapped!)
    - Zero transition penalty at halftime & OT period boundaries.
    - Gracefully returns empty court sets on Regime D paper boxscores where `seconds_played == 0`.
    """
    max_p = max([int(r.get("period") or 1) for r in clean_logs] + [2])
    total_sec = 2400 + max(0, max_p - 2) * 120
    T = total_sec // step
    halftime_bin = 1200 // step
    ot_bins = {2400 // step + k * (120 // step) for k in range(max(0, max_p - 2))}

    raw_secs = {}
    pmap = {}
    for b in gdata.get("boxscore", []):
        if b.get("team_id") == team_id and is_active_box_row(b) and (b.get("seconds_played") or 0) > 0:
            p = norm_name(b.get("jersey_number"), b.get("name"))
            raw_secs[p] = int(b.get("seconds_played") or 0)
            pmap[b["player_id"]] = p

    players = sorted(raw_secs.keys())
    team_pts_bin = [0] * T
    opp_pts_bin = [0] * T
    if len(players) < 5:
        for r in clean_logs:
            bidx = min(T - 1, max(0, int(r.get("_clean_el") or 0) // step))
            pts = int(r.get("points") or 0)
            if pts > 0 and r.get("made") is True:
                if r.get("team_id") == team_id:
                    team_pts_bin[bidx] += pts
                else:
                    opp_pts_bin[bidx] += pts
        cum_cu, cum_op = 0, 0
        marg = []
        for t in range(T):
            marg.append(cum_cu - cum_op)
            cum_cu += team_pts_bin[t]
            cum_op += opp_pts_bin[t]
        return [set() for _ in range(T)], team_pts_bin, opp_pts_bin, marg, 0

    tot_raw = sum(raw_secs.values())
    scale = (5 * T) / (tot_raw / step) if tot_raw > 0 else 1.0
    floats = {p: min(float(T), (raw_secs[p] / step) * scale) for p in players}
    target_bins = {p: min(T, int(round(floats[p]))) for p in players}
    while sum(target_bins.values()) < 5 * T:
        best_p = max(players, key=lambda p: (floats[p] - target_bins[p]) if target_bins[p] < T else -999)
        target_bins[best_p] += 1
    while sum(target_bins.values()) > 5 * T:
        best_p = min(players, key=lambda p: (floats[p] - target_bins[p]) if target_bins[p] > 0 else 999)
        target_bins[best_p] -= 1

    tier2_bins = [set() for _ in range(T)]
    tier3_bins = [set() for _ in range(T)]
    timeouts_bin = set()

    for r in clean_logs:
        bidx = min(T - 1, max(0, int(r["_clean_el"]) // step))
        st = r.get("stat_type")
        if st and st.startswith("timeout"):
            timeouts_bin.add(bidx)
        pts = int(r.get("points") or 0)
        if pts > 0 and r.get("made") is True:
            if r.get("team_id") == team_id:
                team_pts_bin[bidx] += pts
            else:
                opp_pts_bin[bidx] += pts
        if r.get("team_id") == team_id and r.get("player_id") in pmap:
            p = pmap[r["player_id"]]
            if (st == "shot" and r.get("made") is True) or st in ("freethrow", "foul"):
                if len(tier2_bins[bidx]) < 5:
                    tier2_bins[bidx].add(p)
            elif st in ("shot", "assist", "steal", "block", "turnover") or st in REBOUND_STAT_TYPES:
                tier3_bins[bidx].add(p)

    prox_score = {}
    for p in players:
        ebs = [t for t in range(T) if (p in tier2_bins[t] or p in tier3_bins[t])]
        arr = []
        for t in range(T):
            if not ebs:
                arr.append(-50.0)
            else:
                half_t = 0 if t < halftime_bin else (1 if t < 120 else 2)
                same_h = [e for e in ebs if (0 if e < halftime_bin else (1 if e < 120 else 2)) == half_t]
                d = min(abs(t - e) for e in same_h) if same_h else (min(abs(t - e) for e in ebs) + 35.0)
                arr.append(-float(d))
        prox_score[p] = arr

    on_court = [set() for _ in range(T)]
    rem_cap = dict(target_bins)
    for t in range(T):
        rem_bins = T - t
        chosen = {p for p in players if rem_cap[p] >= rem_bins}
        for p in sorted(tier2_bins[t]):
            if len(chosen) < 5 and rem_cap[p] > 0:
                chosen.add(p)
        for p in sorted(tier3_bins[t]):
            if len(chosen) < 5 and rem_cap[p] > 0:
                chosen.add(p)
        while len(chosen) < 5:
            cands = [p for p in players if p not in chosen and rem_cap[p] > 0]
            best_p = max(
                cands,
                key=lambda p: (1 if rem_cap[p] == rem_bins else 0, prox_score[p][t] + 0.5 * rem_cap[p]),
            )
            chosen.add(best_p)
        on_court[t] = chosen
        for p in chosen:
            rem_cap[p] -= 1

    tr_weight = 9.0
    prox_weight = 0.45

    def bin_ev_bonus(p, t):
        if p in tier2_bins[t]:
            return 120.0
        if p in tier3_bins[t]:
            return 14.0
        return 0.0

    for _ in range(35):
        improved = False
        for lo in range(T):
            for hi in range(lo + 1, T):
                as_ = [p for p in (on_court[lo] - on_court[hi]) if p not in tier2_bins[lo]]
                bs_ = [p for p in (on_court[hi] - on_court[lo]) if p not in tier2_bins[hi]]
                if not as_ or not bs_:
                    continue
                for pa in as_:
                    for pb in bs_:
                        ev_gain = (bin_ev_bonus(pb, lo) + bin_ev_bonus(pa, hi)) - (
                            bin_ev_bonus(pa, lo) + bin_ev_bonus(pb, hi)
                        )
                        prox_gain = (prox_score[pb][lo] + prox_score[pa][hi]) - (
                            prox_score[pa][lo] + prox_score[pb][hi]
                        )
                        s1_new = (on_court[lo] - {pa}) | {pb}
                        s2_new = (on_court[hi] - {pb}) | {pa}

                        def get_s(idx, o=False):
                            if o:
                                return on_court[idx]
                            if idx == lo:
                                return s1_new
                            if idx == hi:
                                return s2_new
                            return on_court[idx]

                        edges = {idx for idx in (lo, lo + 1, hi, hi + 1) if 0 < idx < T}

                        def edge_w(idx):
                            if idx == halftime_bin or idx in ot_bins:
                                return 0.0
                            if idx in timeouts_bin:
                                return 1.5
                            return tr_weight

                        old_tr = sum(edge_w(idx) * len(get_s(idx, True) ^ get_s(idx - 1, True)) for idx in edges)
                        new_tr = sum(edge_w(idx) * len(get_s(idx, False) ^ get_s(idx - 1, False)) for idx in edges)
                        if (ev_gain + prox_gain * prox_weight - (new_tr - old_tr)) > 1e-6:
                            on_court[lo] = s1_new
                            on_court[hi] = s2_new
                            improved = True
                            break
                    if improved:
                        break
        if not improved:
            break

    cum_cu, cum_op = 0, 0
    marg = []
    for t in range(T):
        marg.append(cum_cu - cum_op)
        cum_cu += team_pts_bin[t]
        cum_op += opp_pts_bin[t]

    subs = sum(len(on_court[t] - on_court[t - 1]) for t in range(1, T) if t != halftime_bin and t not in ot_bins)
    return on_court, team_pts_bin, opp_pts_bin, marg, subs


def build_clean_box_tables(boxscore, our_team_id, our_team_name, opp_team_name, our_rec="", opp_rec="", name_resolver=None):
    """
    Builds the canonical 4-element `box_score_tables` structure used by `index.html`:
      ["Player", "Pts", "FTM", "FGM", "2PM", "3PM", "Reb", "Ast", "Stl", "Blk", "Fls", "T-Fls", "TOs", "PPR"]
    Contains zero fake FG% columns (honoring Majestic Skepticism Rule on makes-only seasons).
    Deterministic sort within each team: (Pts DESC, Reb DESC, Ast DESC, Name ASC).
    """
    header = ["Player", "Pts", "FTM", "FGM", "2PM", "3PM", "Reb", "Ast", "Stl", "Blk", "Fls", "T-Fls", "TOs", "PPR"]

    def render_side(is_our):
        rows = [header]
        players = [
            b for b in boxscore
            if ((b.get("team_id") == our_team_id) if is_our else (b.get("team_id") != our_team_id))
            and is_active_box_row(b)
        ]
        players.sort(
            key=lambda x: (
                -int(x.get("points") or 0),
                -int(x.get("rebounds") or 0),
                -int(x.get("assists") or 0),
                str(x.get("name") or ""),
            )
        )
        tot = [0] * 12
        for p in players:
            pts = int(p.get("points") or 0)
            ftm = int(p.get("ftm") or 0)
            fgm = int(p.get("fgm") or 0)
            threepm = int(p.get("three_pm") or 0)
            twopm = max(0, fgm - threepm)
            reb = int(p.get("rebounds") or 0)
            ast = int(p.get("assists") or 0)
            stl = int(p.get("steals") or 0)
            blk = int(p.get("blocks") or 0)
            chg = int(p.get("charges_drawn") or p.get("charges") or 0)
            fls = int(p.get("fouls") or 0)
            tfls = int(p.get("techs") or p.get("tech_fouls") or 0)
            tos = int(p.get("turnovers") or 0)
            secs = int(p.get("seconds_played") or 0)

            # Skip 0-across-the-board inactive bench entries on paper imports
            if (
                pts == 0 and ftm == 0 and fgm == 0 and reb == 0 and ast == 0
                and stl == 0 and blk == 0 and fls == 0 and tos == 0
                and int(p.get("fga") or 0) == 0 and secs == 0
            ):
                continue

            if name_resolver and is_our:
                pname = name_resolver(p.get("player_id"), p.get("jersey_number"), p.get("name"))
            else:
                pname = full_display_name(p.get("jersey_number"), p.get("name"))

            ppr = round(
                pts + reb * 1.2 + ast * 1.5 + stl * 2.0 + blk * 2.0 + chg * 2.5 - tos * 1.0 - fls * 0.5,
                1,
            )
            vals = [pts, ftm, fgm, twopm, threepm, reb, ast, stl, blk, fls, tfls, tos]
            for idx_v, v in enumerate(vals):
                tot[idx_v] += v
            rows.append([pname] + [str(v) for v in vals] + [str(ppr)])

        tot_ppr = round(
            tot[0] + tot[5] * 1.2 + tot[6] * 1.5 + tot[7] * 2.0 + tot[8] * 2.0 - tot[11] * 1.0 - tot[9] * 0.5,
            1,
        )
        rows.append(["Team Totals"] + [str(v) for v in tot] + [str(tot_ppr)])
        return rows

    our_hdr = f"{our_team_name} ({our_rec})" if our_rec else our_team_name
    opp_hdr = f"{opp_team_name} ({opp_rec})" if opp_rec else opp_team_name
    return [
        [[our_hdr]],
        render_side(True),
        [[opp_hdr]],
        render_side(False),
    ]


def score_play_uncertainty_entropy(ev, game_cfg, pbp_regime, calibrated_keys=None):
    """
    Computes principled Active-Learning Shannon Entropy (`entropy_bits` over candidate video/player
    states) and basketball leverage priority (`priority_score`) for Collab Studio queue ranking.
    Strictly player-neutral (Anti-Sycophancy Rules D1-D5): depends solely on regime, clock state,
    video anchor state, score margin, period, and play action type.
    """
    has_watchable_film = bool(game_cfg.get("has_video") or game_cfg.get("has_youtube") or game_cfg.get("yt_id"))
    if not has_watchable_film:
        return {"entropy_bits": 0.0, "leverage_weight": 0.0, "priority_score": 0.0, "reason": "no_video"}

    pkey = str(ev.get("orig_s", ev.get("s", "")))
    if calibrated_keys and pkey in calibrated_keys:
        return {"entropy_bits": 0.05, "leverage_weight": 1.0, "priority_score": 0.05, "reason": "collab_verified"}

    collab_status = ev.get("collab_status") or ""
    is_verified = (ev.get("isMajesticVerified") is True) and ("COLLAB_NEEDS_VERIFY" not in (ev.get("tags") or []))
    if collab_status in ("verified_1080p", "verified_vlm_1080p") or ev.get("vlm_verified") is True:
        return {"entropy_bits": 0.05, "leverage_weight": 1.0, "priority_score": 0.05, "reason": "verified_vlm_1080p"}

    # Base Shannon entropy H_time (bits over discrete 3-second temporal bins around predicted splash)
    reasons = []
    if pbp_regime == REGIME_D:
        h_bits = 2.45
        reasons.append("Paper scorebook on YouTube film (needs tipoff/timestamp sync)")
    elif pbp_regime == REGIME_C:
        h_bits = 1.15 if not is_verified else 0.35
        reasons.append("RecLeague wall-clock lag window (±4.5s)")
    else:
        if ev.get("is_zero_overrun") or ev.get("game_clock") in ("0:00", "00:00"):
            h_bits = 1.72
            reasons.append("Unpaused 0:00 iPad clock overrun reconstructed via logged_at")
        elif not is_verified:
            h_bits = 1.05
            reasons.append("Live iPad scorer tap lag (±3.5s)")
        else:
            h_bits = 0.42

    if game_cfg.get("is_multigame_stream"):
        h_bits += 0.45
        reasons.append("Multi-game stream tipoff window")
    elif game_cfg.get("yt_part2_id") and ev.get("period") != "1st Half":
        h_bits += 0.30
        reasons.append("2nd-Half Part-2 YouTube transition")

    # Attribution / assist / rebound-miss entropy
    pts = int(ev.get("pts_added") or 0)
    action = str(ev.get("action") or "")
    if pts in (2, 3) and not ev.get("assist_player") and ev.get("is_cu"):
        h_bits += 0.28
        reasons.append("Potential unlogged teammate assist")
    if collab_status == "needs_player_verify":
        h_bits += 0.55
        reasons.append("LED-synced bucket awaiting jersey confirmation")

    # Basketball & Calibration Leverage Multiplier
    leverage = 1.0
    if ev.get("is_half_anchor_candidate"):
        if ev.get("period") == "1st Half":
            leverage *= 1.75
            reasons.insert(0, "1st-Half Tipoff Anchor (1-tap locks game timeline into sync)")
        else:
            leverage *= 1.30
            reasons.insert(0, "2nd-Half Opening Anchor (1-tap locks 2nd Half into sync)")

    margin = abs(int(ev.get("cu_score") or 0) - int(ev.get("opp_score") or 0))
    gclk_s = parse_clk(ev.get("game_clock")) if ev.get("game_clock") else 999
    is_crunch = (
        ev.get("period") == "Overtime"
        or (ev.get("period") == "2nd Half" and not ev.get("is_half_anchor_candidate") and (gclk_s <= 240 or int(ev.get("idx") or 0) >= 55))
    )
    if is_crunch and margin <= 6 and pts > 0:
        leverage *= 1.35
        reasons.append(f"Clutch crunch-time possession (margin {margin})")
    if pts == 3 or action in ("Block", "Steal", "Charge Drawn"):
        leverage *= 1.20
    if ev.get("is_cu"):
        leverage *= 1.12

    h_bits = round(min(3.32, h_bits), 3)
    priority = round(h_bits * leverage, 3)
    return {
        "entropy_bits": h_bits,
        "leverage_weight": round(leverage, 3),
        "priority_score": priority,
        "reason": "; ".join(reasons[:2]) if reasons else "Standard play verification",
    }


def summarize_franchise_hygiene(game_hygiene_list):
    """
    Aggregates data-hygiene metrics across all 96 Campbell United franchise games (13 seasons),
    strictly separating `MAKES_ONLY` games (zero fake FG%) from `PARTIAL_FG` tracked games.
    """
    by_regime = defaultdict(int)
    tot_null_dnp = 0
    tot_team_id_rep = 0
    tot_fat_finger = 0
    tot_overrun_per = 0
    tot_frozen_rep = 0
    tot_orphan_team = 0
    tot_orphan_opp = 0
    tov_rel_games = 0

    all_fgm = 0
    all_2pm = 0
    all_3pm = 0
    all_ftm = 0

    partial_games = 0
    partial_fgm = 0
    partial_raw_fga = 0
    partial_3pm = 0
    partial_imp_fga = 0

    for h in game_hygiene_list:
        reg = h.get("pbp_regime") or REGIME_D
        by_regime[reg] += 1
        tot_null_dnp += int(h.get("null_dnp_dropped") or 0)
        tot_team_id_rep += int(h.get("statlog_team_ids_repaired") or 0)
        tot_fat_finger += int(h.get("fat_finger_misses_removed") or 0)
        tot_overrun_per += int(h.get("overrun_periods_reconstructed") or 0)
        tot_frozen_rep += int(h.get("frozen_zero_clock_events_repaired") or 0)
        if h.get("tov_tracking_reliable"):
            tov_rel_games += 1

        fgm = int(h.get("fgm") or 0)
        tpm = int(h.get("threepm") or 0)
        twopm = int(h.get("twopm") or max(0, fgm - tpm))
        ftm = int(h.get("ftm") or 0)
        all_fgm += fgm
        all_2pm += twopm
        all_3pm += tpm
        all_ftm += ftm

        if h.get("regime") == "PARTIAL_FG":
            partial_games += 1
            partial_fgm += fgm
            partial_3pm += tpm
            tot_orphan_team += int(h.get("orphan_unlogged_team_misses") or 0)
            tot_orphan_opp += int(h.get("orphan_unlogged_opp_misses") or 0)
            lf = str(h.get("logged_fg") or "")
            if "/" in lf:
                try:
                    partial_raw_fga += int(lf.split("/")[1])
                except Exception:
                    pass
            imp = str(h.get("imputed_true_fg") or "")
            if "/" in imp:
                try:
                    partial_imp_fga += int(imp.split("/")[1])
                except Exception:
                    pass

    fg_pts = all_2pm * 2 + all_3pm * 3
    return {
        "hygiene_version": HYGIENE_VERSION,
        "total_games_audited": len(game_hygiene_list),
        "regime_counts": {
            REGIME_A: by_regime[REGIME_A],
            REGIME_B: by_regime[REGIME_B],
            REGIME_C: by_regime[REGIME_C],
            REGIME_D: by_regime[REGIME_D],
        },
        "regime_labels": REGIME_LABELS,
        "makes_only_games": len(game_hygiene_list) - partial_games,
        "partial_fg_tracked_games": partial_games,
        "anomalies_repaired": {
            "null_dnp_rows_stripped": tot_null_dnp,
            "paper_import_statlog_team_ids_repaired": tot_team_id_rep,
            "fat_finger_phantom_misses_removed": tot_fat_finger,
            "unpaused_zero_clock_periods_reconstructed": tot_overrun_per,
            "frozen_zero_clock_events_repaired": tot_frozen_rep,
            "orphan_unlogged_team_misses_imputed": tot_orphan_team,
            "orphan_unlogged_opp_misses_imputed": tot_orphan_opp,
            "tov_reliable_games_count": tov_rel_games,
        },
        "franchise_shot_making_honest": {
            "total_fgm": all_fgm,
            "total_2pm": all_2pm,
            "total_3pm": all_3pm,
            "total_ftm": all_ftm,
            "pts_per_fgm": round(fg_pts / all_fgm, 2) if all_fgm > 0 else None,
            "three_point_rate_of_fgm_pct": round(100.0 * all_3pm / all_fgm, 1) if all_fgm > 0 else None,
            "makes_only_fg_pct_suppressed": True,
            "tracked_regime_a_games": partial_games,
            "tracked_logged_fg": f"{partial_fgm}/{partial_raw_fga}" if partial_raw_fga > 0 else None,
            "tracked_logged_fg_pct": round(100.0 * partial_fgm / partial_raw_fga, 1) if partial_raw_fga > 0 else None,
            "tracked_imputed_true_fg": f"~{partial_fgm}/{partial_imp_fga}" if partial_imp_fga > 0 else None,
            "tracked_imputed_true_fg_pct": round(100.0 * partial_fgm / partial_imp_fga, 1) if partial_imp_fga > 0 else None,
            "tracked_imputed_true_efg_pct": round(
                100.0 * (partial_fgm + 0.5 * partial_3pm) / partial_imp_fga, 1
            ) if partial_imp_fga > 0 else None,
        },
    }

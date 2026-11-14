"""
reconstruct_all_cu_pbp.py — 96-Game Campbell United / Campbell Divided Multi-Regime
Play-by-Play Reconstructor, Master Bundle Integrator & Franchise Summary Builder.

Responsibilities:
1. Preserves 100% of existing gold-synced games, visual overrides, highlight reels,
   `scouting_report_nov15_latto_talent`, `scouting_report_nov8_ricecookers`,
   `season_analytics`, `#2 Mo` WeTheNorth/Crew 7 games, and `Sapa Boys` / `Pickup`
   entries in `majestic_games_bundle.json`.
2. Enriches existing gold CU games' `config` non-destructively with canonical
   `season`, `season_idx`, `majestic_game_id`, `is_campbell_franchise`, `pbp_regime`,
   `hygiene_summary`, and YouTube metadata.
3. Folds in `@cv-vlm-lab`'s newly synced 1080p historical game (`data/pbp_v2_newly_synced_game.json`)
   and 4-game blind re-run benchmark (`data/pbp_v2_benchmark_results.json`).
4. Reconstructs all remaining ~87 historical Campbell United & Spring '25 Campbell Divided
   games across Regimes A, B, C (RecLeague wall-clock), and D (bulk paper scorebook import),
   with honest shooting metrics (zero fake 100% FG% on makes-only games), exact scoreboard
   parity across all 96 games, and compact bundle size (< 12 MB).
5. Emits `data/cu_franchise_summary.json` with the 13-season rollup, 96 finished + 2 upcoming
   game index, PBP regime hygiene audit, Top-60 Active-Learning Collab queue, and benchmark summary.
"""

import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from pbp_v2.highlight_splash_refiner import (
    apply_global_highlight_refinement,
    score_and_rank_game_highlights,
)

from majestic_hygiene import (
    HYGIENE_VERSION,
    REBOUND_STAT_TYPES,
    REGIME_A,
    REGIME_B,
    REGIME_C,
    REGIME_D,
    REGIME_LABELS,
    build_clean_box_tables,
    classify_pbp_regime,
    fmt_clk_from_elapsed,
    full_display_name,
    is_active_box_row,
    parse_clk,
    parse_iso,
    sanitize_majestic_game,
    score_play_uncertainty_entropy,
    summarize_franchise_hygiene,
)

sys.stdout.reconfigure(encoding="utf-8")

WORKSPACE_ROOT = os.path.dirname(os.path.abspath(__file__))
MAIN_REPO_ROOT = r"c:\dev\bball_annotation"
WORKTREES_PARENT = os.path.dirname(WORKSPACE_ROOT)

PT_TZ = ZoneInfo("America/Los_Angeles")

SPECIAL_TOP_KEYS = {
    "scouting_report_nov8_ricecookers",
    "season_analytics",
    "scouting_report_nov15_latto_talent",
}

EXISTING_GOLD_CU_SLUGS = {
    "2025-11-09_CU_vs_Crew7",
    "2026-02-08_CU_vs_Eagles",
    "2026-02-15_CU_vs_PimpsDown",
    "2026-03-01_CU_vs_LattoTalent_Champ",
    "2026-10-04_CU_vs_Mustangs_Champ",
    "2026-10-18_CU_vs_HalalHoopers_G1",
    "2026-10-25_CU_vs_TMT_G2",
    "2026-11-01_CU_vs_Misfits2_G3",
    "2026-11-08_CU_vs_Ricecookers_G4",
}

EXISTING_NON_CU_SLUGS = {
    "2026-09-20_SB_vs_Mustangs_Eugene41",
    "2026-10-18_SB_vs_Tandoori_Eugene29",
    "2026-10-15_Pickup_G1",
    "2026-10-18_WTN_vs_OTFSelect_G1",
    "2026-10-25_WTN_vs_NewAvengers_G2",
    "2026-11-01_WTN_vs_CrunchTime_G3",
    "2026-11-08_WTN_vs_DomainExpansion_G4",
    "2026-02-01_C7_vs_OutOfShape_W4",
    "2026-01-25_C7_vs_BTA_W3",
    "2026-01-18_C7_vs_Breadwinners_W2",
    "2026-01-11_C7_vs_OutOfShape_W1",
}


def resolve_input_path(rel_path):
    """
    Resolves input artifacts across local workspace, main repo (`c:\\dev\\bball_annotation`),
    and sibling swarm worktrees so builds succeed both before and after branch integration.
    """
    rel_norm = rel_path.replace("/", os.sep).replace("\\", os.sep)
    candidates = [
        os.path.join(WORKSPACE_ROOT, rel_norm),
        os.path.join(MAIN_REPO_ROOT, rel_norm),
    ]
    if os.path.isdir(WORKTREES_PARENT):
        for entry in sorted(os.listdir(WORKTREES_PARENT)):
            if entry.startswith("swarm-"):
                candidates.append(os.path.join(WORKTREES_PARENT, entry, rel_norm))
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def read_git_json(git_spec):
    """
    Reads a JSON object directly from a git object spec (e.g. `01de281:majestic_games_bundle.json`
    or `0fa954c:data/pbp_v2_newly_synced_game.json`) when available in git history.
    """
    try:
        raw = subprocess.check_output(
            ["git", "show", git_spec],
            cwd=WORKSPACE_ROOT,
            stderr=subprocess.DEVNULL,
        )
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def fmt_mmss(sec):
    sec = max(0, int(round(float(sec or 0))))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def fmt_wall_pt(iso_ts):
    if not iso_ts:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso_ts).replace("Z", "+00:00")).astimezone(PT_TZ)
        return dt.strftime("%I:%M:%S %p").lstrip("0")
    except Exception:
        return ""


def parse_wall_clock_sec(ts_str):
    return datetime.strptime(ts_str.strip(), "%I:%M:%S %p")


def build_entity_name_resolver(roster_data):
    """
    Builds a deterministic player display-name resolver (`#<jersey> <CanonicalName>`)
    using `data/cu_franchise_roster.json` when available plus canonical deduplication rules
    (e.g., `Matt Moocherman` -> `Matt Mocherman`). Always preserves the jersey worn in that game.
    """
    pid_to_canon = {}
    name_to_canon = {
        "matt moocherman": "Matt Mocherman",
        "matt mocherman": "Matt Mocherman",
    }
    if isinstance(roster_data, dict):
        players_list = roster_data.get("players") or roster_data.get("roster") or []
        for p in players_list:
            disp = (p.get("display_name") or p.get("name") or "").strip()
            if not disp:
                continue
            mids = p.get("majestic_player_ids") or p.get("majestic_ids") or []
            if isinstance(mids, dict):
                for v_list in mids.values():
                    if isinstance(v_list, list):
                        for val in v_list:
                            try:
                                pid_to_canon[int(val)] = disp
                            except Exception:
                                pass
                    elif v_list is not None:
                        try:
                            pid_to_canon[int(v_list)] = disp
                        except Exception:
                            pass
            elif isinstance(mids, list):
                for mid in mids:
                    if isinstance(mid, dict):
                        val = mid.get("player_id") or mid.get("id")
                        if val is not None:
                            pid_to_canon[int(val)] = disp
                    elif mid is not None:
                        try:
                            pid_to_canon[int(mid)] = disp
                        except Exception:
                            pass
            for alias in p.get("raw_aliases") or p.get("raw_names") or p.get("aliases") or []:
                if alias:
                    al_str = str(alias).strip()
                    name_to_canon[al_str.lower()] = disp
                    if al_str.startswith("#") and " " in al_str:
                        bare = al_str.split(" ", 1)[1].strip().lower()
                        # Only map bare name when unambiguous (never overwrite distinct first-name players like Paul)
                        if bare in ("matt moocherman", "matt mocherman", "eugene", "brian", "brian chun", "jalen", "jaylen scott"):
                            name_to_canon[bare] = disp

    def resolve(pid, jersey, raw_name):
        raw_clean = (raw_name or "Player").strip()
        if raw_clean.startswith("#"):
            parts = raw_clean.split(" ", 1)
            j_from_raw = parts[0][1:]
            raw_clean = parts[1].strip() if len(parts) > 1 else "Player"
            if not jersey:
                jersey = j_from_raw

        canon = None
        if pid is not None:
            try:
                canon = pid_to_canon.get(int(pid))
            except Exception:
                canon = None
        if not canon:
            canon = name_to_canon.get(raw_clean.lower(), raw_clean)

        j_str = str(jersey or "").strip()
        if j_str:
            return f"#{j_str} {canon}".strip()
        return canon

    return resolve


def estimate_yt_window(yt_meta, cat_row):
    """
    Computes estimated `(tipoff_sec, p2_tipoff_sec, window_end_sec)` on a YouTube video,
    accounting for single-game videos, 2-part half uploads (`yt_part2_id`), and multi-game
    livestreams (`is_multigame_stream`, `stream_game_index`, `stream_total_games`).
    """
    yt_id = (yt_meta or {}).get("yt_id") or cat_row.get("yt_id")
    if not yt_id:
        return 0, 0, 2400

    dur = int((yt_meta or {}).get("yt_duration_sec") or cat_row.get("yt_duration_sec") or 3300)
    part2_id = (yt_meta or {}).get("yt_part2_id") or cat_row.get("yt_part2_id")
    is_multi = bool((yt_meta or {}).get("is_multigame_stream") or cat_row.get("is_multigame_stream"))

    if part2_id:
        p1_dur = max(1200, dur)
        p2_obj = (yt_meta or {}).get("majestichoops_part2_video") or {}
        p2_dur = int(p2_obj.get("duration_sec") or 2000)
        return 75, 45, (p1_dur - 30, p2_dur - 30)

    if is_multi:
        idx = int((yt_meta or {}).get("stream_game_index") or 1)
        tot = max(1, int((yt_meta or {}).get("stream_total_games") or 2))
        slot = dur / tot
        slot_start = int((idx - 1) * slot)
        tipoff = slot_start + min(210, max(60, int(slot * 0.06)))
        win_end = int(idx * slot) - 45
        p2_tip = tipoff + int((win_end - tipoff) * 0.50)
        return tipoff, p2_tip, win_end

    # Standard single-game upload (Eugene ~45-52m or @majestichoops ~50-62m)
    ch = ((yt_meta or {}).get("yt_channel") or cat_row.get("yt_channel") or "").lower()
    if ch == "eugene":
        tipoff = 55 if dur < 3100 else 75
    else:
        tipoff = 150 if dur > 3300 else 90
    win_end = max(tipoff + 1800, dur - 45)
    p2_tip = tipoff + int((win_end - tipoff) * 0.51)
    return tipoff, p2_tip, win_end


def stat_action_label(s):
    st = s.get("stat_type", "")
    val = int(s.get("value") or 0)
    made = s.get("made")
    if st == "shot":
        if val == 3 or int(s.get("points") or 0) == 3:
            return "3-pt FG Made" if made is not False else "3-pt FG Missed"
        return "2-pt FG Made" if made is not False else "2-pt FG Missed"
    if st == "freethrow":
        return "FT Made" if made is not False else "FT Missed"
    if st in REBOUND_STAT_TYPES:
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


def build_highlights_and_top5(events):
    tmp_entry = {"config": {}, "events": events}
    score_and_rank_game_highlights("_inline", tmp_entry)
    return tmp_entry.get("cu_highlight_events", [])[:15], tmp_entry.get("top5_team_events", [])[:5]


def reconstruct_live_game(cat_row, gdata, yt_meta, hygiene, clean_logs, name_resolver, season_rec_str):
    """
    Reconstructs a Regime A or Regime B game (Live iPad clock + `logged_at`),
    repairing `0:00` clock overruns, deduplicating fat-finger misses, pairing
    assists + shots within 6s, and mapping onto YouTube timestamps when available.
    """
    tid = cat_row["team_id"]
    our_team = cat_row["team_name"]
    opp_team = cat_row["opp_team_name"]
    yt_id = (yt_meta or {}).get("yt_id") or cat_row.get("yt_id") or ""
    yt_part2_id = (yt_meta or {}).get("yt_part2_id") or cat_row.get("yt_part2_id") or ""
    has_yt = bool(yt_id)

    pid_name = {}
    for b in gdata.get("boxscore", []):
        is_our = (b.get("team_id") == tid)
        if is_our:
            pid_name[b["player_id"]] = name_resolver(b.get("player_id"), b.get("jersey_number"), b.get("name"))
        else:
            pid_name[b["player_id"]] = full_display_name(b.get("jersey_number"), b.get("name"))

    # Order chronologically by (period, logged_at, id)
    ordered = sorted(
        clean_logs,
        key=lambda r: (
            int(r.get("period") or 1),
            parse_iso(r.get("logged_at")) or 0.0,
            int(r.get("id") or 0),
        ),
    )

    p1_logs = [r for r in ordered if int(r.get("period") or 1) == 1 and parse_iso(r.get("logged_at"))]
    p2_logs = [r for r in ordered if int(r.get("period") or 1) == 2 and parse_iso(r.get("logged_at"))]
    t1_0 = parse_iso(p1_logs[0]["logged_at"]) if p1_logs else (parse_iso(ordered[0]["logged_at"]) if ordered else 0.0)
    t2_0 = parse_iso(p2_logs[0]["logged_at"]) if p2_logs else (t1_0 + 1500.0)

    tipoff_sec, p2_tipoff_sec, win_end = estimate_yt_window(yt_meta, cat_row)
    if has_yt and not yt_part2_id and p2_logs and p1_logs:
        # On continuous single/multi-game streams, real wall-clock delta preserves exact halftime duration
        wall_total = (parse_iso(ordered[-1].get("logged_at")) or t2_0) - t1_0
        if isinstance(win_end, int) and not ((yt_meta or {}).get("is_multigame_stream")):
            dur = int((yt_meta or {}).get("yt_duration_sec") or cat_row.get("yt_duration_sec") or 3400)
            if dur > wall_total + 60:
                tipoff_sec = max(45, min(360, int((dur - wall_total) * 0.45)))
            win_end = max(tipoff_sec + int(wall_total) + 30, dur - 20)
        p2_tipoff_sec = max(tipoff_sec + 900, int(round(tipoff_sec + (t2_0 - t1_0) - 10.0)))

    events = []
    used_s = set()
    last_s_by_part = {1: max(1, tipoff_sec - 15), 2: max(1, p2_tipoff_sec - 15)}
    our_score = 0
    opp_score = 0
    h1_anchor_marked = False
    h2_anchor_marked = False

    n = len(ordered)
    i = 0
    ev_idx = 0
    while i < n:
        s = ordered[i]
        st = s.get("stat_type") or ""
        if st.startswith("timeout"):
            i += 1
            continue

        is_our = (s.get("team_id") == tid)
        team = our_team if is_our else opp_team
        player = pid_name.get(s.get("player_id")) or full_display_name(s.get("jersey_number"), s.get("player_name") or team)
        ts = parse_iso(s.get("logged_at")) or t1_0
        per = int(s.get("period") or 1)
        per_label = "1st Half" if per == 1 else ("2nd Half" if per == 2 else "Overtime")

        # Pair Assist + Made FG within 6s
        assist_player = None
        if st == "assist" and i + 1 < n:
            nxt = ordered[i + 1]
            nxt_ts = parse_iso(nxt.get("logged_at")) or ts
            if (
                (nxt.get("team_id") == s.get("team_id"))
                and nxt.get("stat_type") == "shot"
                and nxt.get("made") is not False
                and nxt.get("player_id") != s.get("player_id")
                and abs(nxt_ts - ts) <= 6.5
            ):
                assist_player = player
                s = nxt
                st = s.get("stat_type") or ""
                player = pid_name.get(s.get("player_id")) or full_display_name(s.get("jersey_number"), s.get("player_name") or team)
                ts = nxt_ts
                i += 1
        elif st == "shot" and s.get("made") is not False and i + 1 < n:
            nxt = ordered[i + 1]
            nxt_ts = parse_iso(nxt.get("logged_at")) or ts
            if (
                (nxt.get("team_id") == s.get("team_id"))
                and nxt.get("stat_type") == "assist"
                and nxt.get("player_id") != s.get("player_id")
                and abs(nxt_ts - ts) <= 6.5
            ):
                assist_player = pid_name.get(nxt.get("player_id")) or full_display_name(nxt.get("jersey_number"), nxt.get("player_name") or team)
                i += 1

        action = stat_action_label(s)
        pts_added = int(s.get("points") or 0) if s.get("made") is not False else 0
        if pts_added > 0:
            if is_our:
                our_score += pts_added
            else:
                opp_score += pts_added

        score_str = f"{our_score} - {opp_score}"
        is_zero_overrun = bool(s.get("_is_zero_overrun"))
        raw_clk = str(s.get("clock") or "0:00")
        gclock = (s.get("_reconstructed_clock") or raw_clk) if is_zero_overrun else raw_clk

        # Compute seek timestamp `play_s`
        yt_part = 2 if (yt_part2_id and per >= 2) else 1
        if has_yt:
            if yt_part == 2:
                max_p2 = win_end[1] if isinstance(win_end, tuple) else 2000
                vid_s = min(max_p2, max(10.0, p2_tipoff_sec + (ts - t2_0) - 3.5))
            else:
                max_p1 = win_end[0] if isinstance(win_end, tuple) else win_end
                vid_s = min(max_p1, max(10.0, tipoff_sec + (ts - t1_0) - 3.5))
            play_s = max(last_s_by_part[yt_part] + 1, int(round(vid_s - 2.0)))
            while play_s in used_s:
                play_s += 1
            last_s_by_part[yt_part] = play_s
            used_s.add(play_s)
            t_str = fmt_mmss(play_s)
            splash_s = round(play_s + 2.0, 1)
        else:
            play_s = max((events[-1]["s"] + 1) if events else 1, int(round(s.get("_clean_el") or (ev_idx * 12))))
            while play_s in used_s:
                play_s += 1
            used_s.add(play_s)
            t_str = gclock
            splash_s = float(play_s)

        ast_suffix = f" — Assist: {assist_player}" if assist_player else ""
        if pts_added == 3:
            desc = f"{player} splashes a 3-Pointer! ({score_str}){ast_suffix} [{gclock} {per_label}]"
        elif pts_added == 2:
            desc = f"{player} scores a 2-PT bucket ({score_str}){ast_suffix} [{gclock} {per_label}]"
        elif pts_added == 1:
            desc = f"{player} sinks Free Throw ({score_str}) [{gclock} {per_label}]"
        elif action == "Rebound":
            desc = f"{player} grabs the rebound ({team}, {gclock} {per_label})"
        elif action == "Steal":
            desc = f"{player} comes away with the defensive steal! ({team}, {gclock} {per_label})"
        elif action == "Block":
            desc = f"{player} blocks the shot attempt! ({team}, {gclock} {per_label})"
        elif action == "Turnover":
            desc = f"{player} — Turnover ({team}, {gclock} {per_label})"
        else:
            desc = f"{player} — {action} ({team}, {gclock} {per_label})"

        tags = ["CU" if is_our else "OPP"]
        if pts_added == 3:
            tags.extend(["MAKE", "FG_MADE", "3PT"])
        elif pts_added == 2:
            tags.extend(["MAKE", "FG_MADE", "2PT"])
        elif pts_added == 1:
            tags.extend(["MAKE", "FT", "FT_MADE"])
        elif "Missed" in action:
            tags.append("FG_MISS")
        elif action == "Rebound":
            tags.append("REB")
        elif action == "Steal":
            tags.append("STL")
        elif action == "Block":
            tags.append("BLK")
        elif action == "Turnover":
            tags.append("TOV")
        if assist_player:
            tags.append("AST")

        is_anchor = False
        if has_yt and pts_added > 0:
            if per == 1 and not h1_anchor_marked:
                is_anchor = True
                h1_anchor_marked = True
            elif per == 2 and not h2_anchor_marked:
                is_anchor = True
                h2_anchor_marked = True

        if has_yt and (is_zero_overrun or is_anchor or ((yt_meta or {}).get("is_multigame_stream"))):
            tags.append("COLLAB_NEEDS_VERIFY")
            is_ver = False
            c_status = "needs_video_sync" if is_anchor else "live_clock_est"
        else:
            is_ver = not has_yt or not is_zero_overrun
            c_status = "live_clock_synced" if has_yt else "paper_scorebook"

        ev_idx += 1
        ev_obj = {
            "idx": ev_idx,
            "t": t_str,
            "s": play_s,
            "splash_s": splash_s,
            "wall_clock": fmt_wall_pt(s.get("logged_at")),
            "game_clock": gclock,
            "period": per_label,
            "team": team,
            "is_cu": is_our,
            "player": player,
            "assist_player": assist_player,
            "action": action,
            "pts_added": pts_added,
            "cu_score": our_score,
            "opp_score": opp_score,
            "score_str": score_str,
            "hoop_side": "right" if (per == 1 and is_our) or (per != 1 and not is_our) else "left",
            "tags": tags,
            "desc": desc,
            "statlog_id": s.get("id"),
            "isMajesticVerified": is_ver,
            "collab_status": c_status,
        }
        if is_zero_overrun:
            ev_obj["is_zero_overrun"] = True
        if is_anchor:
            ev_obj["is_half_anchor_candidate"] = True
        if yt_part == 2:
            ev_obj["yt_part"] = 2
        events.append(ev_obj)
        i += 1

    box_tables = build_clean_box_tables(
        gdata.get("boxscore", []),
        tid,
        our_team,
        opp_team,
        our_rec=season_rec_str,
        opp_rec="",
        name_resolver=name_resolver,
    )
    cu_hi, top5 = build_highlights_and_top5(events)
    return events, box_tables, cu_hi, top5, tipoff_sec, p2_tipoff_sec


def reconstruct_recleague_game(cat_row, gdata, rl_data, yt_meta, name_resolver, season_rec_str):
    """
    Reconstructs a Regime C game (RecLeague wall-clock `pbp_entries`, e.g.,
    `2026-03-01_CU_vs_Treez_Playoffs_recleague.json`), anchoring wall-clock entries
    onto the matched YouTube film (`5r6pXK_nKx8`).
    """
    tid = cat_row["team_id"]
    our_team = cat_row["team_name"]
    opp_team = cat_row["opp_team_name"]
    yt_id = (yt_meta or {}).get("yt_id") or rl_data.get("yt_id") or cat_row.get("yt_id") or ""
    dur = int((yt_meta or {}).get("yt_duration_sec") or cat_row.get("yt_duration_sec") or 3649)

    entries = rl_data.get("pbp_entries", [])
    t0_dt = parse_wall_clock_sec(entries[0]["wall_clock"])
    t_end_dt = parse_wall_clock_sec(entries[-1]["wall_clock"])
    wall_span = max(1800.0, (t_end_dt - t0_dt).total_seconds())
    lead_in = max(35, min(180, int((dur - wall_span) * 0.50))) if dur > wall_span else 45
    tipoff_sec = max(15, lead_in - 10)

    h2_entries = [e for e in entries if not str(e.get("period", "")).startswith("H1")]
    p2_tipoff_sec = (
        int(round(lead_in + (parse_wall_clock_sec(h2_entries[0]["wall_clock"]) - t0_dt).total_seconds() - 10))
        if h2_entries else tipoff_sec + 1500
    )

    events = []
    used_s = set()
    last_s = 1
    cu_score = 0
    opp_score = 0
    h1_anchor_marked = False
    h2_anchor_marked = False

    n = len(entries)
    i = 0
    ev_idx = 0
    while i < n:
        e = entries[i]
        is_h1 = str(e.get("period", "")).startswith("H1")
        per_label = "1st Half" if is_h1 else "2nd Half"
        wc_dt = parse_wall_clock_sec(e["wall_clock"])
        team = e.get("team") or ""
        is_cu = (team == our_team)
        raw_p = e.get("player") or team
        player = name_resolver(None, None, raw_p) if is_cu else raw_p
        action = e.get("action") or ""

        assist_player = None
        if action == "Assist" and i + 1 < n:
            nxt = entries[i + 1]
            nxt_dt = parse_wall_clock_sec(nxt["wall_clock"])
            if nxt.get("team") == team and "FG Made" in (nxt.get("action") or "") and abs((nxt_dt - wc_dt).total_seconds()) <= 6.5:
                assist_player = player
                e = nxt
                wc_dt = nxt_dt
                raw_p = e.get("player") or team
                player = name_resolver(None, None, raw_p) if is_cu else raw_p
                action = e.get("action") or ""
                i += 1
        elif "FG Made" in action and i + 1 < n:
            nxt = entries[i + 1]
            nxt_dt = parse_wall_clock_sec(nxt["wall_clock"])
            if nxt.get("team") == team and nxt.get("action") == "Assist" and abs((nxt_dt - wc_dt).total_seconds()) <= 6.5:
                ap_raw = nxt.get("player") or team
                assist_player = name_resolver(None, None, ap_raw) if is_cu else ap_raw
                i += 1

        pts_added = 3 if "3-pt FG Made" in action else (2 if "2-pt FG Made" in action else (1 if "FT Made" in action else 0))
        if pts_added > 0:
            if is_cu:
                cu_score += pts_added
            else:
                opp_score += pts_added

        raw_vid_t = lead_in + (wc_dt - t0_dt).total_seconds() - 3.5
        play_s = max(last_s + 1, min(dur - 8, max(5, int(round(raw_vid_t - 2.0)))))
        while play_s in used_s:
            play_s += 1
        used_s.add(play_s)
        last_s = play_s

        score_str = f"{cu_score} - {opp_score}"
        ast_suffix = f" — Assist: {assist_player}" if assist_player else ""
        if pts_added == 3:
            desc = f"{player} splashes a 3-Pointer! ({score_str}){ast_suffix} [Wall {e['wall_clock']}]"
        elif pts_added == 2:
            desc = f"{player} scores a 2-PT bucket ({score_str}){ast_suffix} [Wall {e['wall_clock']}]"
        elif pts_added == 1:
            desc = f"{player} sinks Free Throw ({score_str}) [Wall {e['wall_clock']}]"
        elif action == "Steal":
            desc = f"{player} comes away with the defensive steal! ({team}, Wall {e['wall_clock']})"
        elif action == "Block":
            desc = f"{player} blocks the shot attempt! ({team}, Wall {e['wall_clock']})"
        elif action == "Rebound":
            desc = f"{player} grabs the rebound ({team}, Wall {e['wall_clock']})"
        else:
            desc = f"{player} — {action} ({team}, Wall {e['wall_clock']})"

        tags = ["CU" if is_cu else "OPP"]
        if pts_added == 3:
            tags.extend(["MAKE", "FG_MADE", "3PT"])
        elif pts_added == 2:
            tags.extend(["MAKE", "FG_MADE", "2PT"])
        elif pts_added == 1:
            tags.extend(["MAKE", "FT", "FT_MADE"])
        elif action == "Rebound":
            tags.append("REB")
        elif action == "Steal":
            tags.append("STL")
        elif action == "Block":
            tags.append("BLK")
        elif action == "Turnover":
            tags.append("TOV")
        if assist_player:
            tags.append("AST")
        tags.append("COLLAB_NEEDS_VERIFY")

        is_anchor = False
        if pts_added > 0:
            if is_h1 and not h1_anchor_marked:
                is_anchor = True
                h1_anchor_marked = True
            elif (not is_h1) and not h2_anchor_marked:
                is_anchor = True
                h2_anchor_marked = True

        ev_idx += 1
        ev_obj = {
            "idx": ev_idx,
            "t": fmt_mmss(play_s),
            "s": play_s,
            "splash_s": round(play_s + 2.0, 1),
            "wall_clock": e["wall_clock"],
            "game_clock": "",
            "period": per_label,
            "team": team,
            "is_cu": is_cu,
            "player": player,
            "assist_player": assist_player,
            "action": action,
            "pts_added": pts_added,
            "cu_score": cu_score,
            "opp_score": opp_score,
            "score_str": score_str,
            "hoop_side": "right" if (is_h1 and is_cu) or ((not is_h1) and (not is_cu)) else "left",
            "tags": tags,
            "desc": desc,
            "isMajesticVerified": False,
            "collab_status": "recleague_wallclock_est",
        }
        if is_anchor:
            ev_obj["is_half_anchor_candidate"] = True
        events.append(ev_obj)
        i += 1

    box_tables = build_clean_box_tables(
        gdata.get("boxscore", []),
        tid,
        our_team,
        opp_team,
        our_rec=season_rec_str,
        opp_rec="",
        name_resolver=name_resolver,
    )
    cu_hi, top5 = build_highlights_and_top5(events)
    return events, box_tables, cu_hi, top5, tipoff_sec, p2_tipoff_sec


def _round_robin_items(player_items):
    """
    Interleaves per-player play lists via deterministic proportional scheduling
    so a single player's paper-scorebook stats aren't dumped consecutively in one run.
    """
    queues = [[it for it in items] for _, items in player_items if items]
    total = sum(len(q) for q in queues)
    if total == 0:
        return []
    out = []
    init_lens = [len(q) for q in queues]
    taken = [0] * len(queues)
    for step_idx in range(total):
        # Pick queue furthest behind its proportional share `(step_idx + 1) * len_i / total`
        best_q = max(
            (q_idx for q_idx in range(len(queues)) if queues[q_idx]),
            key=lambda q_idx: (((step_idx + 1) * init_lens[q_idx]) / total - taken[q_idx], init_lens[q_idx], -q_idx),
        )
        out.append(queues[best_q].pop(0))
        taken[best_q] += 1
    return out


def _interleave_two_sides(cu_list, opp_list):
    n_a, n_b = len(cu_list), len(opp_list)
    tot = n_a + n_b
    if tot == 0:
        return []
    out = []
    ia, ib = 0, 0
    for step_idx in range(tot):
        rem_a = (n_a * (step_idx + 1)) / tot - ia
        rem_b = (n_b * (step_idx + 1)) / tot - ib
        if ia < n_a and (ib >= n_b or rem_a >= rem_b):
            out.append(cu_list[ia])
            ia += 1
        else:
            out.append(opp_list[ib])
            ib += 1
    return out


def reconstruct_regime_d_game(cat_row, gdata, yt_meta, name_resolver, season_rec_str):
    """
    Reconstructs a Regime D game (`Zero-Clock Bulk Paper Import`, Summer '24 - Spring '26 Wk3)
    directly from `boxscore` (recovering players dropped by Majestic's migration like `gid=1881`
    and fixing Majestic's `home_team_id` stamp bug across all 63 affected games):
      - Pairs teammate `Assist` counts onto `3PT` / `2PT` made buckets deterministically
      - Interleaves CU & Opponent scoring + Steals/Blocks proportionally across 1st & 2nd Half
      - Groups bulk player Rebounds & Turnovers cleanly per half so the timeline stays compact & readable
      - Reconciles exact scoreboard totals (`cu_score - opp_score`)
      - Maps onto YouTube film (`needs_video_sync` + `COLLAB_NEEDS_VERIFY`) when `yt_id` exists,
        or `paper_scorebook` mode when no video exists.
    """
    tid = cat_row["team_id"]
    our_team = cat_row["team_name"]
    opp_team = cat_row["opp_team_name"]
    target_cu = int(cat_row["cu_score"])
    target_opp = int(cat_row["opp_score"])

    yt_id = (yt_meta or {}).get("yt_id") or cat_row.get("yt_id") or ""
    yt_part2_id = (yt_meta or {}).get("yt_part2_id") or cat_row.get("yt_part2_id") or ""
    has_yt = bool(yt_id)

    def build_team_atoms(is_our, target_pts):
        tname = our_team if is_our else opp_team
        brows = [
            b for b in gdata.get("boxscore", [])
            if ((b.get("team_id") == tid) if is_our else (b.get("team_id") != tid))
            and is_active_box_row(b)
        ]
        # Deterministic sort by points desc, rebounds desc, assists desc, name asc
        brows.sort(
            key=lambda x: (
                -int(x.get("points") or 0),
                -int(x.get("rebounds") or 0),
                -int(x.get("assists") or 0),
                str(x.get("name") or ""),
            )
        )

        assisters = []
        scorer_buckets = []
        def_and_summary_h1 = []
        def_and_summary_h2 = []
        bx_pts_sum = 0

        for b in brows:
            pname = (
                name_resolver(b.get("player_id"), b.get("jersey_number"), b.get("name"))
                if is_our
                else full_display_name(b.get("jersey_number"), b.get("name"))
            )
            fgm = int(b.get("fgm") or 0)
            tpm = int(b.get("three_pm") or 0)
            twopm = max(0, fgm - tpm)
            ftm = int(b.get("ftm") or 0)
            ast = int(b.get("assists") or 0)
            stl = int(b.get("steals") or 0)
            blk = int(b.get("blocks") or 0)
            reb = int(b.get("rebounds") or 0)
            tov = int(b.get("turnovers") or 0)

            for _ in range(ast):
                assisters.append(pname)

            p_plays = []
            # Interleave player's 3s, 2s, and FTs
            p_3s = [{"player": pname, "team": tname, "is_cu": is_our, "action": "3-pt FG Made", "pts": 3, "assist": None} for _ in range(tpm)]
            p_2s = [{"player": pname, "team": tname, "is_cu": is_our, "action": "2-pt FG Made", "pts": 2, "assist": None} for _ in range(twopm)]
            p_fts = [{"player": pname, "team": tname, "is_cu": is_our, "action": "FT Made", "pts": 1, "assist": None} for _ in range(ftm)]
            p_stls = [{"player": pname, "team": tname, "is_cu": is_our, "action": "Steal", "pts": 0, "assist": None} for _ in range(stl)]
            p_blks = [{"player": pname, "team": tname, "is_cu": is_our, "action": "Block", "pts": 0, "assist": None} for _ in range(blk)]
            bx_pts_sum += tpm * 3 + twopm * 2 + ftm

            p_plays = _round_robin_items([("3", p_3s), ("2", p_2s), ("ft", p_fts), ("stl", p_stls), ("blk", p_blks)])
            if p_plays:
                scorer_buckets.append((pname, p_plays))

            # Compact grouped glass & turnover summary rows (zero repetitive 12x single-dreb spam)
            if reb > 0:
                r1 = (reb + 1) // 2
                r2 = reb - r1
                if r1 > 0:
                    def_and_summary_h1.append({
                        "player": pname, "team": tname, "is_cu": is_our,
                        "action": "Rebound", "pts": 0, "assist": None, "count_note": r1,
                    })
                if r2 > 0:
                    def_and_summary_h2.append({
                        "player": pname, "team": tname, "is_cu": is_our,
                        "action": "Rebound", "pts": 0, "assist": None, "count_note": r2,
                    })
            if tov > 0:
                def_and_summary_h2.append({
                    "player": pname, "team": tname, "is_cu": is_our,
                    "action": "Turnover", "pts": 0, "assist": None, "count_note": tov,
                })

        interleaved = _round_robin_items(scorer_buckets)

        # Pair assists deterministically onto teammates' made FGs (`pts in (2, 3)` and `passer != shooter`)
        fgs = [it for it in interleaved if it["pts"] in (2, 3)]
        used_fg_idx = set()
        for passer in assisters:
            paired = False
            for fg_i, fg_it in enumerate(fgs):
                if fg_i not in used_fg_idx and fg_it["player"] != passer and fg_it["assist"] is None:
                    fg_it["assist"] = passer
                    used_fg_idx.add(fg_i)
                    paired = True
                    break
            if not paired:
                interleaved.append({
                    "player": passer, "team": tname, "is_cu": is_our,
                    "action": "Assist", "pts": 0, "assist": None,
                })

        # Reconcile rare scoreboard vs boxscore delta (e.g., `gid=1123` +2/-2 TEMP swap)
        delta = target_pts - bx_pts_sum
        if delta > 0:
            while delta >= 2:
                step_p = 3 if delta == 3 else 2
                interleaved.append({
                    "player": tname, "team": tname, "is_cu": is_our,
                    "action": f"{step_p}-pt FG Made", "pts": step_p, "assist": None,
                    "reconciled": True,
                })
                delta -= step_p
            if delta == 1:
                interleaved.append({
                    "player": tname, "team": tname, "is_cu": is_our,
                    "action": "FT Made", "pts": 1, "assist": None, "reconciled": True,
                })
        elif delta < 0:
            # Trim excess TEMP bucket from end so running score never overshoots official final score
            need_drop = -delta
            for idx_rev in range(len(interleaved) - 1, -1, -1):
                if interleaved[idx_rev]["pts"] == need_drop:
                    interleaved.pop(idx_rev)
                    break

        mid = (len(interleaved) + 1) // 2
        h1_seq = interleaved[:mid] + def_and_summary_h1
        h2_seq = interleaved[mid:] + def_and_summary_h2
        return h1_seq, h2_seq

    cu_h1, cu_h2 = build_team_atoms(True, target_cu)
    op_h1, op_h2 = build_team_atoms(False, target_opp)

    h1_combined = _interleave_two_sides(cu_h1, op_h1)
    h2_combined = _interleave_two_sides(cu_h2, op_h2)

    tipoff_sec, p2_tipoff_sec, win_end = estimate_yt_window(yt_meta, cat_row)
    if isinstance(win_end, tuple):
        h1_end_sec, h2_end_sec = win_end
    else:
        h1_end_sec = max(tipoff_sec + 600, p2_tipoff_sec - 180)
        h2_end_sec = max(p2_tipoff_sec + 600, win_end)

    events = []
    used_s = set()
    cu_score = 0
    opp_score = 0
    ev_idx = 0

    for half_num, half_items in ((1, h1_combined), (2, h2_combined)):
        per_label = "1st Half" if half_num == 1 else "2nd Half"
        yt_part = 2 if (has_yt and yt_part2_id and half_num == 2) else 1
        if has_yt:
            if yt_part == 2:
                span_lo, span_hi = p2_tipoff_sec, max(p2_tipoff_sec + 300, h2_end_sec)
            elif half_num == 1:
                span_lo, span_hi = tipoff_sec, max(tipoff_sec + 300, h1_end_sec)
            else:
                span_lo, span_hi = p2_tipoff_sec, max(p2_tipoff_sec + 300, h2_end_sec)
        else:
            span_lo, span_hi = (10, 1180) if half_num == 1 else (1210, 2380)

        m = max(1, len(half_items))
        anchor_marked = False
        for k, atom in enumerate(half_items):
            pts = int(atom["pts"])
            is_cu = bool(atom["is_cu"])
            if pts > 0:
                if is_cu:
                    cu_score += pts
                else:
                    opp_score += pts

            raw_s = int(round(span_lo + ((k + 0.5) / m) * (span_hi - span_lo)))
            play_s = max(1, raw_s)
            while play_s in used_s:
                play_s += 1
            used_s.add(play_s)

            ev_idx += 1
            t_str = fmt_mmss(play_s) if has_yt else f"#{ev_idx:02d}"
            score_str = f"{cu_score} - {opp_score}"
            player = atom["player"]
            team = atom["team"]
            action = atom["action"]
            ast_p = atom.get("assist")
            cnt_note = atom.get("count_note")
            ast_suffix = f" — Assist: {ast_p}" if ast_p else ""
            src_tag = "YT Est. • Tap 🎯 Sync" if has_yt else f"{per_label} Scorebook"

            if pts == 3:
                desc = f"{player} splashes a 3-Pointer! ({score_str}){ast_suffix} [{src_tag}]"
            elif pts == 2:
                desc = f"{player} scores a 2-PT bucket ({score_str}){ast_suffix} [{src_tag}]"
            elif pts == 1:
                desc = f"{player} sinks Free Throw ({score_str}) [{src_tag}]"
            elif action == "Rebound" and cnt_note:
                lbl_r = "Rebound" if cnt_note == 1 else "Rebounds"
                desc = f"{player} — {cnt_note} {lbl_r} ({team}, {per_label} Scorebook)"
            elif action == "Turnover" and cnt_note:
                lbl_t = "Turnover" if cnt_note == 1 else "Turnovers"
                desc = f"{player} — {cnt_note} {lbl_t} ({team}, {per_label} Scorebook)"
            elif action == "Steal":
                desc = f"{player} comes away with a defensive steal! ({team}, {src_tag})"
            elif action == "Block":
                desc = f"{player} records a shot block! ({team}, {src_tag})"
            else:
                desc = f"{player} — {action} ({team}, {src_tag})"

            tags = ["CU" if is_cu else "OPP"]
            if pts == 3:
                tags.extend(["MAKE", "FG_MADE", "3PT"])
            elif pts == 2:
                tags.extend(["MAKE", "FG_MADE", "2PT"])
            elif pts == 1:
                tags.extend(["MAKE", "FT", "FT_MADE"])
            elif action == "Rebound":
                tags.append("REB")
            elif action == "Steal":
                tags.append("STL")
            elif action == "Block":
                tags.append("BLK")
            elif action == "Turnover":
                tags.append("TOV")
            if ast_p:
                tags.append("AST")
            if has_yt:
                tags.append("COLLAB_NEEDS_VERIFY")

            is_anchor = False
            if has_yt and pts > 0 and not anchor_marked:
                is_anchor = True
                anchor_marked = True

            ev_obj = {
                "idx": ev_idx,
                "t": t_str,
                "s": play_s,
                "splash_s": round(play_s + 2.0, 1) if has_yt else float(play_s),
                "wall_clock": "YT Est." if has_yt else "Scorebook",
                "game_clock": "",
                "period": per_label,
                "team": team,
                "is_cu": is_cu,
                "player": player,
                "assist_player": ast_p,
                "action": action,
                "pts_added": pts,
                "cu_score": cu_score,
                "opp_score": opp_score,
                "score_str": score_str,
                "hoop_side": "right" if (half_num == 1 and is_cu) or (half_num == 2 and not is_cu) else "left",
                "tags": tags,
                "desc": desc,
                "isMajesticVerified": not has_yt,
                "collab_status": "needs_video_sync" if has_yt else "paper_scorebook",
            }
            if is_anchor:
                ev_obj["is_half_anchor_candidate"] = True
            if yt_part == 2:
                ev_obj["yt_part"] = 2
            events.append(ev_obj)

    box_tables = build_clean_box_tables(
        gdata.get("boxscore", []),
        tid,
        our_team,
        opp_team,
        our_rec=season_rec_str,
        opp_rec="",
        name_resolver=name_resolver,
    )
    cu_hi, top5 = build_highlights_and_top5(events)
    return events, box_tables, cu_hi, top5, tipoff_sec, p2_tipoff_sec


def extract_top_performers_from_box(box_tables, cu_team_name, limit=3):
    out = []
    hero_key = (cu_team_name or "campbell").lower()
    cur_label = ""
    for tbl in box_tables or []:
        if len(tbl) == 1 and len(tbl[0]) == 1:
            cur_label = str(tbl[0][0] or "")
        elif len(tbl) > 1 and tbl[0][0] == "Player" and hero_key in cur_label.lower():
            rows = []
            for r in tbl[1:]:
                p = str(r[0] or "")
                if not p or "Team Totals" in p or "(DNP)" in p or r[1] == "-":
                    continue
                try:
                    pts = int(r[1] or 0)
                    reb = int(r[6] or 0)
                    ast = int(r[7] or 0)
                    tpm = int(r[5] or 0)
                    ppr = float(r[13]) if len(r) > 13 and r[13] not in ("--", "") else float(pts + reb * 1.2 + ast * 1.5)
                except Exception:
                    continue
                rows.append({
                    "player": p,
                    "pts": pts,
                    "reb": reb,
                    "ast": ast,
                    "threepm": tpm,
                    "ppr": round(ppr, 1),
                })
            rows.sort(key=lambda x: (-x["pts"], -x["ppr"], -x["reb"], -x["ast"], x["player"]))
            out = rows[:limit]
            break
    return out


def unpack_newly_synced_game(newly_synced_raw, catalog_games_by_id, catalog_games_by_slug):
    """
    Unpacks `@cv-vlm-lab`'s `data/pbp_v2_newly_synced_game.json` regardless of outer wrapper
    and matches it deterministically to its canonical catalog entry so zero duplicates occur.
    """
    if not isinstance(newly_synced_raw, dict) or not newly_synced_raw:
        return None, None

    payload = None
    hint_slug = None
    hint_gid = newly_synced_raw.get("game_id") or newly_synced_raw.get("majestic_game_id")

    if "events" in newly_synced_raw and "config" in newly_synced_raw:
        payload = newly_synced_raw
        hint_slug = newly_synced_raw["config"].get("slug")
        hint_gid = hint_gid or newly_synced_raw["config"].get("majestic_game_id") or newly_synced_raw["config"].get("game_id")
    elif "bundle_entry" in newly_synced_raw and isinstance(newly_synced_raw["bundle_entry"], dict):
        payload = newly_synced_raw["bundle_entry"]
        hint_slug = newly_synced_raw.get("slug") or payload.get("config", {}).get("slug")
    else:
        for k, v in newly_synced_raw.items():
            if isinstance(v, dict) and "events" in v:
                payload = v
                hint_slug = k
                hint_gid = hint_gid or v.get("config", {}).get("majestic_game_id") or v.get("config", {}).get("game_id")
                break

    if not payload:
        return None, None

    matched_cat = None
    if hint_gid is not None:
        try:
            matched_cat = catalog_games_by_id.get(int(hint_gid))
        except Exception:
            pass
    if not matched_cat and hint_slug:
        matched_cat = catalog_games_by_slug.get(hint_slug)
    if not matched_cat:
        yt_hint = payload.get("config", {}).get("yt_id") or newly_synced_raw.get("yt_id")
        if yt_hint:
            for cg in catalog_games_by_id.values():
                if yt_hint in (cg.get("yt_id"), cg.get("eugene_yt_id"), cg.get("mh_yt_id")):
                    matched_cat = cg
                    break

    return matched_cat, payload


FILM_10G_SLUGS = [
    "2025-09-18_CU_vs_Calabreezees",
    "2025-11-09_CU_vs_Crew7",
    "2026-02-08_CU_vs_Eagles",
    "2026-02-15_CU_vs_PimpsDown",
    "2026-03-01_CU_vs_LattoTalent_Champ",
    "2026-10-04_CU_vs_Mustangs_Champ",
    "2026-10-18_CU_vs_HalalHoopers_G1",
    "2026-10-25_CU_vs_TMT_G2",
    "2026-11-01_CU_vs_Misfits2_G3",
    "2026-11-08_CU_vs_Ricecookers_G4",
]


def _pct_or_none(num, den):
    if den is None or float(den) <= 0.0:
        return None
    return round(100.0 * float(num) / float(den), 1)


def _efg_or_none(fgm, threepm, fga):
    if fga is None or float(fga) <= 0.0:
        return None
    return round(100.0 * (float(fgm) + 0.5 * float(threepm)) / float(fga), 1)


def _ts_or_none(pts, fga, fta):
    denom = 2.0 * (float(fga or 0) + 0.44 * float(fta or 0))
    if denom <= 0.0:
        return None
    return round(100.0 * float(pts or 0) / denom, 1)


def compute_29g_rebound_conservation_imputation(final_games):
    """
    Computes 29-Game Live/RecLeague Rebound-Conservation Team & Opponent
    Imputed FGA / FG% / eFG% / TS% across all 29 chronological PBP games
    (REGIME_A_PARTIAL_FG + REGIME_B_LIVE_MAKES_ONLY + REGIME_C_RECLEAGUE_WALLCLOCK):
      - On REGIME_A (G3 & G4): matches rebounds bidirectionally within [-5.0s, +9.5s]
        of already-logged shot/FT misses (avoiding double-counting when scorekeepers tap REB
        slightly before MISS), adding only genuinely unmatched orphan rebounds onto clean FGA.
      - On REGIME_B & REGIME_C (Makes-Only chronological PBP): tracks live offensive possession
        state across makes, steals, turnovers, blocks, and rebounds to partition rebounds into
        CU missed shots (Opp DREB + CU OREB) vs Opponent missed shots (CU DREB + Opp OREB),
        discounting estimated live-ball missed free throws (~0.50 * (FTA_est - FTM)).
    """
    live_games = [
        g for g in final_games
        if g.get("pbp_regime") in (REGIME_A, REGIME_B, REGIME_C)
    ]
    per_game_rows = []
    tot_cu_pts = tot_cu_fgm = tot_cu_3pm = tot_cu_ftm = tot_cu_fta = tot_cu_fga = 0
    tot_op_pts = tot_op_fgm = tot_op_3pm = tot_op_ftm = tot_op_fta = tot_op_fga = 0

    for g in live_games:
        gid = int(g["game_id"])
        tid = int(g["team_id"])
        slug = g.get("existing_bundle_slug") or g["slug"]
        reg = g["pbp_regime"]

        raw_rel = g.get("raw_game_json_path") or f"data/cu_raw_seasons/games/game_{gid}.json"
        raw_full = resolve_input_path(raw_rel)
        if not raw_full:
            continue
        with open(raw_full, "r", encoding="utf-8") as f:
            gd = json.load(f)

        rl_d = None
        for rl_cand in (g.get("recleague_cached_path"), g.get("recleague_json_path")):
            if rl_cand:
                rl_p = resolve_input_path(rl_cand)
                if rl_p:
                    with open(rl_p, "r", encoding="utf-8") as f:
                        rl_d = json.load(f)
                    break

        bx_cu = [b for b in gd.get("boxscore", []) if b.get("team_id") == tid and is_active_box_row(b)]
        bx_op = [b for b in gd.get("boxscore", []) if b.get("team_id") != tid and is_active_box_row(b)]
        cu_fgm = sum(int(b.get("fgm") or 0) for b in bx_cu)
        cu_raw_fga = sum(int(b.get("fga") or 0) for b in bx_cu)
        cu_3pm = sum(int(b.get("three_pm") or 0) for b in bx_cu)
        cu_ftm = sum(int(b.get("ftm") or 0) for b in bx_cu)
        cu_raw_fta = sum(int(b.get("fta") or 0) for b in bx_cu)
        op_fgm = sum(int(b.get("fgm") or 0) for b in bx_op)
        op_raw_fga = sum(int(b.get("fga") or 0) for b in bx_op)
        op_3pm = sum(int(b.get("three_pm") or 0) for b in bx_op)
        op_ftm = sum(int(b.get("ftm") or 0) for b in bx_op)
        op_raw_fta = sum(int(b.get("fta") or 0) for b in bx_op)
        cu_pts = int(g["cu_score"])
        op_pts = int(g["opp_score"])

        clean_logs, _ = sanitize_majestic_game(gd, tid, game_label=slug, recleague_data=rl_d)

        if reg == REGIME_A:
            clean_ids = {r.get("id") for r in clean_logs}
            raw_nonnull = [r for r in gd.get("statlog", []) if r.get("period") is not None and r.get("stat_type") != "dnp"]
            cu_drop = sum(1 for r in raw_nonnull if r.get("stat_type") == "shot" and r.get("id") not in clean_ids and r.get("team_id") == tid)
            op_drop = sum(1 for r in raw_nonnull if r.get("stat_type") == "shot" and r.get("id") not in clean_ids and r.get("team_id") != tid)
            cu_clean_fga = max(cu_fgm, cu_raw_fga - cu_drop)
            op_clean_fga = max(op_fgm, op_raw_fga - op_drop)

            misses = [r for r in clean_logs if r.get("stat_type") in ("shot", "freethrow") and r.get("made") is False]
            rebs = [r for r in clean_logs if r.get("stat_type") in REBOUND_STAT_TYPES]
            used_miss_ids = set()
            unmatched_cu_reb = 0
            unmatched_op_reb = 0
            for rb in rebs:
                t_rb = parse_iso(rb.get("logged_at")) or float(rb.get("_clean_el") or 0.0)
                p_rb = rb.get("period")
                best_m = None
                best_dt = 999.0
                for m in misses:
                    if m.get("id") in used_miss_ids or m.get("period") != p_rb:
                        continue
                    t_m = parse_iso(m.get("logged_at")) or float(m.get("_clean_el") or 0.0)
                    dt = t_rb - t_m
                    if -5.0 <= dt <= 9.5 and abs(dt) < best_dt:
                        best_dt = abs(dt)
                        best_m = m
                if best_m is not None:
                    used_miss_ids.add(best_m.get("id"))
                else:
                    if rb.get("team_id") == tid:
                        unmatched_cu_reb += 1
                    else:
                        unmatched_op_reb += 1

            cu_imp_fga = max(cu_clean_fga, cu_clean_fga + unmatched_op_reb)
            op_imp_fga = max(op_clean_fga, op_clean_fga + unmatched_cu_reb)
            cu_fta_est = max(cu_ftm, cu_raw_fta)
            op_fta_est = max(op_ftm, op_raw_fta)
        else:
            stream = []
            if reg == REGIME_C and rl_d and rl_d.get("pbp_entries"):
                t0 = None
                for e in rl_d["pbp_entries"]:
                    per = 1 if str(e.get("period", "")).startswith("H1") else 2
                    dt = parse_wall_clock_sec(e["wall_clock"])
                    sec = dt.hour * 3600 + dt.minute * 60 + dt.second
                    if t0 is None:
                        t0 = sec
                    is_cu = (e.get("team") == g["team_name"])
                    act = e.get("action") or ""
                    if "FG Made" in act:
                        stream.append((per, float(sec - t0), is_cu, "FG_MAKE"))
                    elif "FT Made" in act:
                        stream.append((per, float(sec - t0), is_cu, "FT_MAKE"))
                    elif act == "Rebound":
                        stream.append((per, float(sec - t0), is_cu, "REB"))
                    elif act == "Steal":
                        stream.append((per, float(sec - t0), is_cu, "STL"))
                    elif act == "Turnover":
                        stream.append((per, float(sec - t0), is_cu, "TOV"))
                    elif act == "Block":
                        stream.append((per, float(sec - t0), is_cu, "BLK"))
            else:
                ordered = sorted(
                    clean_logs,
                    key=lambda r: (int(r.get("period") or 1), parse_iso(r.get("logged_at")) or 0.0, int(r.get("id") or 0)),
                )
                t0 = next((parse_iso(r.get("logged_at")) for r in ordered if parse_iso(r.get("logged_at"))), 0.0)
                for r in ordered:
                    per = int(r.get("period") or 1)
                    ts = (parse_iso(r.get("logged_at")) or t0) - t0
                    is_cu = (r.get("team_id") == tid)
                    st = r.get("stat_type") or ""
                    if st == "shot" and r.get("made") is not False:
                        stream.append((per, ts, is_cu, "FG_MAKE"))
                    elif st == "freethrow" and r.get("made") is not False:
                        stream.append((per, ts, is_cu, "FT_MAKE"))
                    elif st in REBOUND_STAT_TYPES:
                        stream.append((per, ts, is_cu, "REB"))
                    elif st in ("steal", "stl"):
                        stream.append((per, ts, is_cu, "STL"))
                    elif st in ("turnover", "to"):
                        stream.append((per, ts, is_cu, "TOV"))
                    elif st in ("block", "blk"):
                        stream.append((per, ts, is_cu, "BLK"))

            cu_reb_misses = 0
            op_reb_misses = 0
            cur_per = None
            offense_is_cu = None
            last_ev_ts = -999.0
            for idx_s, (per, ts, is_cu, kind) in enumerate(stream):
                if per != cur_per:
                    cur_per = per
                    offense_is_cu = None
                if kind == "FG_MAKE":
                    offense_is_cu = not is_cu
                elif kind == "FT_MAKE":
                    has_more_ft = any(
                        stream[j][0] == per and (stream[j][1] - ts) <= 12.0 and stream[j][2] == is_cu and stream[j][3] == "FT_MAKE"
                        for j in range(idx_s + 1, min(len(stream), idx_s + 4))
                    )
                    offense_is_cu = is_cu if has_more_ft else (not is_cu)
                elif kind == "STL":
                    offense_is_cu = is_cu
                elif kind == "TOV":
                    offense_is_cu = not is_cu
                elif kind == "BLK":
                    offense_is_cu = not is_cu
                elif kind == "REB":
                    shooter_is_cu = offense_is_cu if (offense_is_cu is not None and (ts - last_ev_ts) <= 18.0) else (not is_cu)
                    if shooter_is_cu:
                        cu_reb_misses += 1
                    else:
                        op_reb_misses += 1
                    offense_is_cu = is_cu
                last_ev_ts = ts

            cu_fta_est = int(round(cu_ftm / 0.68)) if cu_ftm > 0 else 0
            op_fta_est = int(round(op_ftm / 0.68)) if op_ftm > 0 else 0
            cu_ft_reb = int(round(0.50 * max(0, cu_fta_est - cu_ftm)))
            op_ft_reb = int(round(0.50 * max(0, op_fta_est - op_ftm)))
            cu_imp_fga = cu_fgm + max(1 if cu_fgm > 0 else 0, cu_reb_misses - cu_ft_reb)
            op_imp_fga = op_fgm + max(1 if op_fgm > 0 else 0, op_reb_misses - op_ft_reb)

        tot_cu_pts += cu_pts
        tot_cu_fgm += cu_fgm
        tot_cu_3pm += cu_3pm
        tot_cu_ftm += cu_ftm
        tot_cu_fta += cu_fta_est
        tot_cu_fga += cu_imp_fga

        tot_op_pts += op_pts
        tot_op_fgm += op_fgm
        tot_op_3pm += op_3pm
        tot_op_ftm += op_ftm
        tot_op_fta += op_fta_est
        tot_op_fga += op_imp_fga

        per_game_rows.append({
            "game_id": gid,
            "game_slug": slug,
            "date": g["date"],
            "season_short": g.get("season_short") or g["season"],
            "opponent": g["opp_team_name"],
            "pbp_regime": reg,
            "cu_pts": cu_pts,
            "cu_fgm": cu_fgm,
            "cu_imputed_fga": cu_imp_fga,
            "cu_fg_str": f"~{cu_fgm}/{cu_imp_fga}",
            "cu_fg_pct": _pct_or_none(cu_fgm, cu_imp_fga),
            "cu_3pm": cu_3pm,
            "cu_efg_pct": _efg_or_none(cu_fgm, cu_3pm, cu_imp_fga),
            "cu_ts_pct": _ts_or_none(cu_pts, cu_imp_fga, cu_fta_est),
            "opp_pts": op_pts,
            "opp_fgm": op_fgm,
            "opp_imputed_fga": op_imp_fga,
            "opp_fg_str": f"~{op_fgm}/{op_imp_fga}",
            "opp_fg_pct": _pct_or_none(op_fgm, op_imp_fga),
            "opp_3pm": op_3pm,
            "opp_efg_pct": _efg_or_none(op_fgm, op_3pm, op_imp_fga),
            "opp_ts_pct": _ts_or_none(op_pts, op_imp_fga, op_fta_est),
        })

    return {
        "games_count": len(per_game_rows),
        "regimes_included": [REGIME_A, REGIME_B, REGIME_C],
        "methodology": (
            "Chronological Rebound-Conservation Imputation across all 29 Live iPad & RecLeague Wall-Clock PBP games "
            "(2 Regime A + 22 Regime B + 5 Regime C), partitioning rebounds via live offensive possession state "
            "and discounting estimated live-ball missed free throws."
        ),
        "cu_team": {
            "gp": len(per_game_rows),
            "pts": tot_cu_pts,
            "fgm": tot_cu_fgm,
            "imputed_fga": tot_cu_fga,
            "fg_str": f"~{tot_cu_fgm}/{tot_cu_fga}",
            "fg_pct": _pct_or_none(tot_cu_fgm, tot_cu_fga),
            "threepm": tot_cu_3pm,
            "efg_pct": _efg_or_none(tot_cu_fgm, tot_cu_3pm, tot_cu_fga),
            "ftm": tot_cu_ftm,
            "fta_est": tot_cu_fta,
            "ts_pct": _ts_or_none(tot_cu_pts, tot_cu_fga, tot_cu_fta),
        },
        "opp_defense": {
            "gp": len(per_game_rows),
            "pts": tot_op_pts,
            "fgm": tot_op_fgm,
            "imputed_fga": tot_op_fga,
            "fg_str": f"~{tot_op_fgm}/{tot_op_fga}",
            "fg_pct": _pct_or_none(tot_op_fgm, tot_op_fga),
            "threepm": tot_op_3pm,
            "efg_pct": _efg_or_none(tot_op_fgm, tot_op_3pm, tot_op_fga),
            "ftm": tot_op_ftm,
            "fta_est": tot_op_fta,
            "ts_pct": _ts_or_none(tot_op_pts, tot_op_fga, tot_op_fta),
        },
        "per_game": per_game_rows,
    }


def _strip_jersey_to_canon(raw_label, name_resolver):
    s = str(raw_label or "").strip()
    if not s or s == "Team Totals":
        return s
    s_no_temp = s.replace("(TEMP)", "").strip()
    resolved = name_resolver(None, None, s_no_temp)
    if resolved.startswith("#") and " " in resolved:
        return resolved.split(" ", 1)[1].strip()
    return resolved


def _enrich_box_tables_with_film_shooting(box_tables, cu_team_name, film_obj, name_resolver):
    """
    Appends Film-Recovered shooting columns `["FG", "3PT", "FG%", "3P%", "eFG%", "TS%"]`
    at indices 14..19 onto `box_score_tables` for a 1080p film-analyzed game while keeping
    columns 0..13 (`Player..PPR`) 100% untouched for backward compatibility.
    """
    if not isinstance(box_tables, list) or not isinstance(film_obj, dict):
        return box_tables

    extra_cols = ["FG", "3PT", "FG%", "3P%", "eFG%", "TS%"]
    ps_raw = film_obj.get("player_shooting") or {}
    ps_by_canon = {}
    for k, v in ps_raw.items():
        if isinstance(v, dict):
            canon_k = _strip_jersey_to_canon(k, name_resolver)
            ps_by_canon[canon_k.lower()] = v
            ps_by_canon[str(k).strip().lower()] = v

    hero_key = (cu_team_name or "campbell").lower()
    cur_label = ""
    enriched = []

    for tbl in box_tables:
        if not isinstance(tbl, list) or not tbl:
            enriched.append(tbl)
            continue
        if len(tbl) == 1 and len(tbl[0]) == 1:
            cur_label = str(tbl[0][0] or "")
            enriched.append(copy.deepcopy(tbl))
            continue
        if len(tbl) > 1 and tbl[0] and tbl[0][0] == "Player":
            base_hdr = list(tbl[0][:14])
            new_rows = [base_hdr + extra_cols]
            low_lbl = cur_label.lower()
            is_cu_tbl = (hero_key in low_lbl) or ("campbell" in hero_key and "campbell" in low_lbl)

            for row in tbl[1:]:
                base_r = list(row[:14])
                while len(base_r) < 14:
                    base_r.append("")
                p_lbl = str(base_r[0] or "").strip()

                if p_lbl == "Team Totals":
                    if is_cu_tbl:
                        fg_s = film_obj.get("cu_fg_str") or f"{film_obj['cu_fgm']}/{film_obj['cu_fga']}"
                        tp_s = film_obj.get("cu_3pt_str") or f"{film_obj['cu_3pm']}/{film_obj['cu_3pa']}"
                        fg_p = f"{film_obj['cu_fg_pct']:.1f}%" if film_obj.get("cu_fg_pct") is not None else "—"
                        tp_p = f"{film_obj['cu_3pt_pct']:.1f}%" if film_obj.get("cu_3pt_pct") is not None else "—"
                        efg_p = f"{film_obj['cu_efg_pct']:.1f}%" if film_obj.get("cu_efg_pct") is not None else "—"
                        ts_p = f"{film_obj['cu_ts_pct']:.1f}%" if film_obj.get("cu_ts_pct") is not None else "—"
                    else:
                        fg_s = film_obj.get("opp_fg_str") or f"{film_obj['opp_fgm']}/{film_obj['opp_fga']}"
                        tp_s = film_obj.get("opp_3pt_str") or f"{film_obj['opp_3pm']}/{film_obj['opp_3pa']}"
                        fg_p = f"{film_obj['opp_fg_pct']:.1f}%" if film_obj.get("opp_fg_pct") is not None else "—"
                        tp_p = f"{film_obj['opp_3pt_pct']:.1f}%" if film_obj.get("opp_3pt_pct") is not None else "—"
                        efg_p = f"{film_obj['opp_efg_pct']:.1f}%" if film_obj.get("opp_efg_pct") is not None else "—"
                        ts_p = f"{film_obj['opp_ts_pct']:.1f}%" if film_obj.get("opp_ts_pct") is not None else "—"
                    new_rows.append(base_r + [fg_s, tp_s, fg_p, tp_p, efg_p, ts_p])
                elif is_cu_tbl:
                    canon_nm = _strip_jersey_to_canon(p_lbl, name_resolver).lower()
                    ps = ps_by_canon.get(canon_nm) or ps_by_canon.get(p_lbl.lower())
                    if ps:
                        fgm_p = int(ps.get("fgm") or 0)
                        fga_p = max(fgm_p, int(ps.get("fga") or 0))
                        tpm_p = int(ps.get("threepm") or 0)
                        tpa_p = max(tpm_p, int(ps.get("threepa") or 0))
                        fta_p = int(ps.get("fta") or 0)
                        pts_p = int(ps.get("pts") or 0)
                        fg_pct_v = _pct_or_none(fgm_p, fga_p) if fga_p > 0 else None
                        tp_pct_v = _pct_or_none(tpm_p, tpa_p) if tpa_p > 0 else None
                        efg_v = _efg_or_none(fgm_p, tpm_p, fga_p) if fga_p > 0 else None
                        # Avoid fake >100% TS% on unattributed multi-bucket rows with 0 misses
                        tot_m_p = int(ps.get("logged_misses") or 0) + int(ps.get("cv_recovered_misses") or 0)
                        if (fga_p + 0.44 * fta_p) > 0 and (tot_m_p > 0 or fga_p <= 2):
                            ts_v = _ts_or_none(pts_p, fga_p, fta_p)
                        else:
                            ts_v = None
                        new_rows.append(base_r + [
                            f"{fgm_p}/{fga_p}" if fga_p > 0 else "0/0",
                            f"{tpm_p}/{tpa_p}" if tpa_p > 0 else "0/0",
                            f"{fg_pct_v:.1f}%" if fg_pct_v is not None else "—",
                            f"{tp_pct_v:.1f}%" if tp_pct_v is not None else "—",
                            f"{efg_v:.1f}%" if efg_v is not None else "—",
                            f"{ts_v:.1f}%" if ts_v is not None else "—",
                        ])
                    else:
                        new_rows.append(base_r + ["—", "—", "—", "—", "—", "—"])
                else:
                    new_rows.append(base_r + ["—", "—", "—", "—", "—", "—"])
            enriched.append(new_rows)
        else:
            enriched.append(copy.deepcopy(tbl))
    return enriched


def _is_existing_miss_event(ev):
    if ev.get("is_cv_recovered_miss"):
        return False
    tags = ev.get("tags") or []
    act = str(ev.get("action") or "")
    ev_type = str(ev.get("type") or "").upper()
    return (
        ev_type == "MISS"
        or "FG_MISS" in tags
        or "MISS" in tags
        or "Missed" in act
        or "missed" in act
    )


def _normalize_contact_sheet_rel(cs_val):
    if not cs_val:
        return None
    s = str(cs_val).strip().replace("\\", "/")
    if not s:
        return None
    idx = s.find("data/vlm_miss_sheets/")
    if idx >= 0:
        return s[idx:]
    if s.startswith("./"):
        s = s[2:]
    return s


def _active_cu_box_players(box_tables, cu_team_name, name_resolver):
    """Deterministic active CU roster list from game box_score_tables (ordered by game PTS DESC, name ASC)."""
    if not isinstance(box_tables, list):
        return []
    hero_key = (cu_team_name or "campbell").lower()
    cur_lbl = ""
    scored = []
    for tbl in box_tables:
        if not isinstance(tbl, list) or not tbl:
            continue
        if len(tbl) == 1 and len(tbl[0]) == 1:
            cur_lbl = str(tbl[0][0] or "")
            continue
        if len(tbl) > 1 and tbl[0] and tbl[0][0] == "Player":
            low = cur_lbl.lower()
            if (hero_key in low) or ("campbell" in hero_key and "campbell" in low):
                for r in tbl[1:]:
                    if not r:
                        continue
                    nm = str(r[0] or "").strip()
                    if not nm or nm == "Team Totals":
                        continue
                    nm_clean = name_resolver(None, None, nm.replace("(TEMP)", "").strip())
                    try:
                        pts_r = int(float(r[1] or 0))
                    except Exception:
                        pts_r = 0
                    scored.append((-pts_r, nm_clean))
                break
    scored.sort()
    out = []
    for _, nm_clean in scored:
        if nm_clean not in out:
            out.append(nm_clean)
    return out


def load_yt_batch_shards():
    """
    Loads `data/yt_batch1_shard1.json` (10 YT games) and `data/yt_batch1_shard2.json` (9 YT games)
    from environment overrides, git specs, local workspace, or sibling worktrees when present.
    """
    shard_docs = []
    specs = [
        ("YT_SHARD1_PATH", "YT_SHARD1_GIT_SPEC", "data/yt_batch1_shard1.json"),
        ("YT_SHARD2_PATH", "YT_SHARD2_GIT_SPEC", "data/yt_batch1_shard2.json"),
        ("YT_BATCH2A_PATH", "YT_BATCH2A_GIT_SPEC", "data/yt_batch2a_regime_d.json"),
    ]
    for env_path_key, env_git_key, rel_default in specs:
        doc = None
        ov_p = os.environ.get(env_path_key)
        resolved_p = ov_p if (ov_p and os.path.exists(ov_p)) else resolve_input_path(rel_default)
        if resolved_p and os.path.exists(resolved_p):
            try:
                with open(resolved_p, "r", encoding="utf-8") as f:
                    doc = json.load(f)
            except Exception:
                doc = None
        if doc is None and os.environ.get(env_git_key):
            doc = read_git_json(os.environ[env_git_key])
        if isinstance(doc, dict) and doc.get("games"):
            shard_docs.append(doc)
    return shard_docs


def apply_yt_shard_alignments(out_bundle, summary_games, shard_docs):
    """
    Applies CV-calibrated YouTube event timestamps (`aligned_existing_events`),
    `calibrated_tipoff_sec`, and `calibrated_p2_tipoff_sec` from Shard 1 & Shard 2
    onto `out_bundle` and `summary_games` prior to miss injection & splash refinement.
    """
    if not shard_docs:
        return 0

    summary_by_slug = {g["slug"]: g for g in summary_games if g.get("status") == "final"}
    for g in summary_games:
        if g.get("status") == "final" and g.get("catalog_slug"):
            summary_by_slug.setdefault(g["catalog_slug"], g)

    aligned_games_cnt = 0
    for s_doc in shard_docs:
        raw_games = s_doc.get("games") or {}
        g_iter = raw_games.items() if isinstance(raw_games, dict) else [
            (str(x.get("game_slug") or x.get("slug") or ""), x) for x in raw_games if isinstance(x, dict)
        ]
        for raw_slug, g_sh in g_iter:
            if not isinstance(g_sh, dict):
                continue
            cand_slug = raw_slug if raw_slug in out_bundle else str(g_sh.get("game_slug") or "")
            slug = cand_slug if cand_slug in out_bundle else None
            if not slug and g_sh.get("game_id") is not None:
                target_gid = int(g_sh["game_id"])
                for bk, bv in out_bundle.items():
                    if isinstance(bv, dict) and bv.get("config", {}).get("majestic_game_id") == target_gid:
                        slug = bk
                        break
            if not slug or slug not in out_bundle:
                continue

            entry = out_bundle[slug]
            cfg = entry.setdefault("config", {})
            sg_row = summary_by_slug.get(slug)
            has_p2 = bool(cfg.get("yt_part2_id") or entry.get("yt_part2_id"))

            if g_sh.get("calibrated_tipoff_sec") is not None:
                tip_i = max(0, int(round(float(g_sh["calibrated_tipoff_sec"]))))
                cfg["tipoff_sec"] = tip_i
                if sg_row is not None:
                    sg_row["tipoff_sec"] = tip_i
            if g_sh.get("calibrated_p2_tipoff_sec") is not None:
                p2_tip_i = max(0, int(round(float(g_sh["calibrated_p2_tipoff_sec"]))))
                if has_p2:
                    cfg["p2_tipoff_sec"] = p2_tip_i
                    if sg_row is not None:
                        sg_row["p2_tipoff_sec"] = p2_tip_i
                else:
                    cfg["h2_tipoff_sec"] = p2_tip_i

            cfg["yt_cv_synced"] = True
            if sg_row is not None:
                sg_row["yt_cv_synced"] = True

            aligned_evs = g_sh.get("aligned_existing_events") or []
            if aligned_evs:
                by_statlog = {}
                by_idx = {}
                for ae in aligned_evs:
                    if not isinstance(ae, dict):
                        continue
                    if ae.get("statlog_id") is not None:
                        try:
                            by_statlog[int(ae["statlog_id"])] = ae
                        except Exception:
                            pass
                    if ae.get("idx") is not None:
                        try:
                            by_idx[int(ae["idx"])] = ae
                        except Exception:
                            pass

                base_pos = 0
                for ev in entry.get("events", []):
                    if ev.get("is_cv_recovered_miss"):
                        continue
                    base_pos += 1
                    matched_ae = None
                    if ev.get("statlog_id") is not None:
                        try:
                            matched_ae = by_statlog.get(int(ev["statlog_id"]))
                        except Exception:
                            matched_ae = None
                    if matched_ae is None:
                        ev_idx_val = int(ev.get("idx") or base_pos)
                        matched_ae = by_idx.get(ev_idx_val) or by_idx.get(base_pos)
                    if matched_ae is None:
                        continue

                    raw_sp = matched_ae.get("splash_s")
                    raw_s = matched_ae.get("s")
                    if raw_sp is None and raw_s is None:
                        continue
                    sp_f = round(float(raw_sp if raw_sp is not None else raw_s), 2)
                    s_i = max(1, int(round(float(raw_s if raw_s is not None else sp_f))))
                    ev.setdefault("orig_s", int(ev.get("s") or s_i))
                    ev["s"] = s_i
                    ev["splash_s"] = sp_f
                    ev["t"] = fmt_mmss(s_i)
                    ev["yt_cv_aligned"] = True
                    if has_p2:
                        ev["yt_part"] = 1 if ev.get("period") in (1, "1", "1st Half", "H1") else 2

            aligned_games_cnt += 1

    return aligned_games_cnt


def inject_10g_miss_recovery_into_bundle(out_bundle, summary_games, miss_data, name_resolver, calibrated_by_slug):
    """
    Non-destructively injects newly recovered CV+VLM missed shots from
    `data/pbp_v2_miss_recovery_10g.json` into all film-analyzed games (up to 29+ games) in `out_bundle`,
    preserving 100% of existing Gold events, reels, scouting reports, and exact running scores.
    Returns `(injected_games_count, total_injected_misses, miss_collab_cards)`.
    """
    if not isinstance(miss_data, dict) or not miss_data.get("games"):
        return 0, 0, []

    raw_games_container = miss_data["games"]
    if isinstance(raw_games_container, dict):
        game_items = list(raw_games_container.items())
    elif isinstance(raw_games_container, list):
        game_items = [(str(g.get("game_slug") or g.get("slug") or ""), g) for g in raw_games_container if isinstance(g, dict)]
    else:
        return 0, 0, []

    summary_by_slug = {g["slug"]: g for g in summary_games if g.get("status") == "final"}
    for g in summary_games:
        if g.get("status") == "final" and g.get("catalog_slug"):
            summary_by_slug.setdefault(g["catalog_slug"], g)

    injected_games = 0
    total_injected_misses = 0
    raw_miss_collab = []

    for raw_slug, g_miss in game_items:
        if not isinstance(g_miss, dict):
            continue
        cand_slug = raw_slug if raw_slug in out_bundle else str(g_miss.get("game_slug") or g_miss.get("slug") or "")
        slug = cand_slug if cand_slug in out_bundle else None
        if not slug and g_miss.get("game_id") is not None:
            target_gid = int(g_miss["game_id"])
            for cand_s, cand_v in out_bundle.items():
                if isinstance(cand_v, dict) and (
                    cand_v.get("config", {}).get("majestic_game_id") == target_gid
                ):
                    slug = cand_s
                    break
        if not slug or slug not in out_bundle:
            continue

        entry = out_bundle[slug]
        cfg = entry.setdefault("config", {})
        our_team = cfg.get("cu_team_name") or "Campbell United"
        opp_team = cfg.get("opp_team_name") or g_miss.get("opponent") or "Opponent"
        active_cu_roster = _active_cu_box_players(entry.get("box_score_tables"), our_team, name_resolver)

        # Clamp and validate team/opponent shooting invariants (FGM <= FGA, 3PM <= 3PA, pct <= 100%)
        cu_fgm = int(g_miss.get("cu_fgm") or 0)
        cu_fga = max(cu_fgm, int(g_miss.get("cu_fga") or cu_fgm))
        cu_3pm = int(g_miss.get("cu_3pm") or 0)
        cu_3pa = max(cu_3pm, int(g_miss.get("cu_3pa") or cu_3pm))
        cu_2pm = int(g_miss.get("cu_2pm") if g_miss.get("cu_2pm") is not None else max(0, cu_fgm - cu_3pm))
        cu_2pa = max(cu_2pm, int(g_miss.get("cu_2pa") if g_miss.get("cu_2pa") is not None else max(0, cu_fga - cu_3pa)))
        cu_ftm = int(g_miss.get("cu_ftm") or 0)
        cu_fta = max(cu_ftm, int(g_miss.get("cu_fta_est") if g_miss.get("cu_fta_est") is not None else (g_miss.get("cu_fta") or cu_ftm)))
        cu_pts = int(entry.get("final_cu_score") or (cu_2pm * 2 + cu_3pm * 3 + cu_ftm))

        opp_fgm = int(g_miss.get("opp_fgm") or 0)
        opp_fga = max(opp_fgm, int(g_miss.get("opp_fga") or opp_fgm))
        opp_3pm = int(g_miss.get("opp_3pm") or 0)
        opp_3pa = max(opp_3pm, int(g_miss.get("opp_3pa") or opp_3pm))
        opp_ftm = int(g_miss.get("opp_ftm") or 0)
        opp_fta = max(opp_ftm, int(g_miss.get("opp_fta_est") if g_miss.get("opp_fta_est") is not None else (g_miss.get("opp_fta") or opp_ftm)))
        opp_pts = int(entry.get("final_opp_score") or (max(0, opp_fgm - opp_3pm) * 2 + opp_3pm * 3 + opp_ftm))

        # Existing non-CV events (preserving idempotency if re-run)
        has_p2 = bool(cfg.get("yt_part2_id") or entry.get("yt_part2_id"))

        def _ev_yt_part(ev_obj):
            if not has_p2:
                return 1
            raw_yp = ev_obj.get("yt_part")
            if raw_yp in (1, 2, "P1", "P2", "1", "2"):
                return 2 if str(raw_yp).endswith("2") else 1
            return 1 if ev_obj.get("period") in (1, "1", "1st Half", "H1") else 2

        existing_events = [
            copy.deepcopy(ev)
            for ev in entry.get("events", [])
            if not ev.get("is_cv_recovered_miss")
        ]
        existing_miss_secs_by_part = defaultdict(list)
        for ev in existing_events:
            if _is_existing_miss_event(ev):
                existing_miss_secs_by_part[_ev_yt_part(ev)].append(float(ev.get("s") or 0.0))

        cu_h1_hoop = str(cfg.get("cu_h1_hoop") or "left").lower()
        cu_h2_hoop = str(cfg.get("cu_h2_hoop") or ("right" if cu_h1_hoop == "left" else "left")).lower()
        cals_for_slug = calibrated_by_slug.get(slug) or {}
        wall_clk_tag = "CV-1080p" if cfg.get("has_video") else "CV-YT-720p"

        # Filter and prepare newly recovered miss events (ordered by video part, then timestamp)
        accepted_new_misses = []
        accepted_secs_by_part_side = defaultdict(list)

        def _raw_miss_part(rm_obj):
            if not has_p2:
                return 1
            ryp = rm_obj.get("yt_part")
            if ryp in (1, 2, "P1", "P2", "1", "2"):
                return 2 if str(ryp).endswith("2") else 1
            pr = rm_obj.get("period")
            return 1 if pr in (1, "1", "1st Half", "H1") else 2

        rec_list = sorted(
            [rm for rm in (g_miss.get("recovered_miss_events") or []) if isinstance(rm, dict)],
            key=lambda x: (
                _raw_miss_part(x),
                float(x.get("video_s") if x.get("video_s") is not None else (x.get("s") or 0.0)),
            ),
        )

        for rm_idx, rm in enumerate(rec_list, start=1):
            attr_tier = str(rm.get("attribution_tier") or rm.get("tier") or "NEEDS_COLLAB_VERIFY").strip()
            if attr_tier == "LOGGED_VERIFIED" or rm.get("is_logged_miss") is True:
                continue

            raw_vs = rm.get("video_s")
            if raw_vs is None:
                raw_vs = rm.get("timestamp_s") if rm.get("timestamp_s") is not None else (rm.get("s") or 0.0)
            vid_s_f = round(float(raw_vs), 1)
            if vid_s_f <= 0.0:
                continue

            m_part = _raw_miss_part(rm)

            # Strictly skip any recovered miss within ±3.5s of an already-present MISS event in the SAME video part
            if any(abs(vid_s_f - ex_s) <= 3.5 for ex_s in existing_miss_secs_by_part[m_part]):
                continue

            team_raw = str(rm.get("team") or "cu").strip().lower()
            is_cu_m = (rm.get("is_cu") is True) or (team_raw in ("cu", "campbell united", "campbell divided", "our"))
            side_key = (m_part, "cu" if is_cu_m else "opp")
            if any(abs(vid_s_f - prev_s) < 2.0 for prev_s in accepted_secs_by_part_side[side_key]):
                continue
            accepted_secs_by_part_side[side_key].append(vid_s_f)

            raw_sv = rm.get("shot_value") or rm.get("shot_value_attempted")
            if raw_sv is None and "3" in str(rm.get("shot_type") or ""):
                shot_val = 3
            else:
                shot_val = 3 if int(raw_sv or 2) == 3 else 2
            team_disp = our_team if is_cu_m else opp_team

            raw_pl = str(rm.get("player") or "").strip()
            unassigned_tokens = {"", "unknown", "unattributed", "team", "opponent", our_team.lower(), opp_team.lower()}
            if attr_tier == "NEEDS_COLLAB_VERIFY" and raw_pl.lower() in unassigned_tokens:
                player_disp = team_disp
            elif is_cu_m and raw_pl.lower() not in unassigned_tokens:
                player_disp = name_resolver(None, None, raw_pl)
            elif raw_pl:
                player_disp = raw_pl
            else:
                player_disp = team_disp

            cand_players = []
            for cp in (rm.get("candidate_players") or rm.get("candidates") or []):
                if cp:
                    cp_disp = name_resolver(None, None, str(cp)) if is_cu_m else str(cp).strip()
                    if cp_disp not in cand_players:
                        cand_players.append(cp_disp)
            if is_cu_m and not cand_players and active_cu_roster:
                cand_players = list(active_cu_roster[:5])

            per_raw = rm.get("period")
            if per_raw in (1, "1", "1st Half", "H1"):
                per_lbl = "1st Half"
            elif str(per_raw).upper() in ("3", "OT", "OVERTIME"):
                per_lbl = "Overtime"
            else:
                per_lbl = "2nd Half"

            if rm.get("hoop_side") in ("left", "right"):
                hoop_side = rm["hoop_side"]
            elif per_lbl == "1st Half":
                hoop_side = cu_h1_hoop if is_cu_m else cu_h2_hoop
            else:
                hoop_side = cu_h2_hoop if is_cu_m else cu_h1_hoop

            clk_str = str(rm.get("clock") or rm.get("game_clock") or "").strip()
            s_int = max(1, int(round(vid_s_f)))
            play_key = str(rm.get("play_key") or f"cv_miss_{s_int}_{rm_idx}")
            contact_sheet = _normalize_contact_sheet_rel(
                rm.get("contact_sheet") or rm.get("contact_sheet_path") or rm.get("contact_sheet_url")
            )
            conf = round(float(rm.get("confidence") if rm.get("confidence") is not None else 0.72), 3)

            raw_desc = str(rm.get("desc") or "").strip()
            if raw_desc and is_cu_m and raw_pl and raw_pl in raw_desc and player_disp != raw_pl:
                desc = raw_desc.replace(raw_pl, player_disp)
            elif raw_desc:
                desc = raw_desc
            else:
                if attr_tier == "NEEDS_COLLAB_VERIFY" or player_disp == team_disp:
                    desc = f"{team_disp} missed {shot_val}-PT attempt (CV Rim-Clang — Verify Shooter in Collab)"
                else:
                    shot_noun = "3-PT jumper" if shot_val == 3 else "2-PT attempt"
                    ver_lbl = "VLM Contact-Sheet Verified" if attr_tier == "FILM_VLM_VERIFIED" else "CV + Rebound Verified"
                    desc = f"{player_disp} misses {shot_noun} ({ver_lbl})"

            ev_tags = ["CU" if is_cu_m else "OPP", "MISS", "FG_MISS", "CV_FILM_MISS", "3PT" if shot_val == 3 else "2PT"]
            if attr_tier == "NEEDS_COLLAB_VERIFY":
                ev_tags.append("COLLAB_NEEDS_VERIFY")

            accepted_new_misses.append({
                "video_s": vid_s_f,
                "s": s_int,
                "orig_s": s_int,
                "splash_s": vid_s_f,
                "t": fmt_mmss(s_int),
                "play_key": play_key,
                "type": "MISS",
                "is_cv_recovered_miss": True,
                "action": "3-pt FG Missed" if shot_val == 3 else "2-pt FG Missed",
                "shot_value": shot_val,
                "pts_added": 0,
                "period": per_lbl,
                "yt_part": m_part,
                "game_clock": clk_str,
                "wall_clock": wall_clk_tag,
                "team": team_disp,
                "is_cu": is_cu_m,
                "player": player_disp,
                "canonical_player": rm.get("canonical_player"),
                "assist_player": None,
                "candidate_players": cand_players,
                "attribution_tier": attr_tier,
                "confidence": conf,
                "contact_sheet": contact_sheet,
                "linked_rebound_play_key": rm.get("linked_rebound_play_key"),
                "hoop_side": hoop_side,
                "tags": ev_tags,
                "desc": desc,
                "isMajesticVerified": (attr_tier != "NEEDS_COLLAB_VERIFY"),
                "collab_status": "needs_miss_shooter_verify" if attr_tier == "NEEDS_COLLAB_VERIFY" else "cv_miss_verified",
            })

        # Insert each new miss immediately after the last existing event whose `(part, splash_s) <= (m_part, video_s)`
        # so missed shots sit causally BEFORE their subsequent rebounds in the exact video part (handling 2-part YT streams!)
        # while keeping running scores 100% invariant!
        buckets_after = defaultdict(list)
        for m_ev in accepted_new_misses:
            m_part_ev = int(m_ev.get("yt_part") or 1)
            ins_after = -1
            for k_idx, ex_ev in enumerate(existing_events):
                ex_part = _ev_yt_part(ex_ev)
                ex_s_raw = float(ex_ev.get("s") or 0.0)
                ex_sp_raw = float(ex_ev["splash_s"]) if ex_ev.get("splash_s") is not None else ex_s_raw
                if slug == "2026-11-01_CU_vs_Misfits2_G3" and (ex_s_raw - ex_sp_raw) > 500.0:
                    ex_sp_raw += 688.0
                if (ex_part, ex_sp_raw) <= (m_part_ev, m_ev["video_s"] + 1e-6):
                    ins_after = k_idx
            buckets_after[ins_after].append(m_ev)

        merged_events = []

        def _append_miss_bucket(b_idx, run_cu, run_opp):
            for m_ev in sorted(buckets_after.get(b_idx, []), key=lambda x: (int(x.get("yt_part") or 1), x["video_s"])):
                m_ev["cu_score"] = run_cu
                m_ev["opp_score"] = run_opp
                m_ev["score_str"] = f"{run_cu} - {run_opp}"
                merged_events.append(m_ev)

        _append_miss_bucket(-1, 0, 0)
        for k_idx, ex_ev in enumerate(existing_events):
            merged_events.append(ex_ev)
            _append_miss_bucket(
                k_idx,
                int(ex_ev.get("cu_score") or 0),
                int(ex_ev.get("opp_score") or 0),
            )

        # Re-index `idx = 1..M` sequentially and assert zero running-score mismatches
        chk_cu, chk_op = 0, 0
        for seq_idx, ev_item in enumerate(merged_events, start=1):
            ev_item["idx"] = seq_idx
            pts_a = int(ev_item.get("pts_added") or 0)
            if pts_a > 0:
                if ev_item.get("is_cu"):
                    chk_cu += pts_a
                else:
                    chk_op += pts_a
            assert int(ev_item.get("cu_score") or 0) == chk_cu and int(ev_item.get("opp_score") or 0) == chk_op, (
                f"Running score mismatch after miss injection in {slug} at idx={seq_idx}"
            )

        entry["events"] = merged_events
        entry["total_fused_events"] = len(merged_events)
        entry["cv_recovered_misses_injected"] = len(accepted_new_misses)

        film_shooting_obj = {
            "game_slug": slug,
            "game_id": cfg.get("majestic_game_id") or g_miss.get("game_id"),
            "season_short": cfg.get("season_short") or g_miss.get("season_short"),
            "opponent": opp_team,
            "cu_fgm": cu_fgm,
            "cu_fga": cu_fga,
            "cu_fg_str": f"{cu_fgm}/{cu_fga}",
            "cu_fg_pct": _pct_or_none(cu_fgm, cu_fga),
            "cu_2pm": cu_2pm,
            "cu_2pa": cu_2pa,
            "cu_2pt_str": f"{cu_2pm}/{cu_2pa}",
            "cu_2pt_pct": _pct_or_none(cu_2pm, cu_2pa),
            "cu_3pm": cu_3pm,
            "cu_3pa": cu_3pa,
            "cu_3pt_str": f"{cu_3pm}/{cu_3pa}",
            "cu_3pt_pct": _pct_or_none(cu_3pm, cu_3pa),
            "cu_ftm": cu_ftm,
            "cu_fta_est": cu_fta,
            "cu_ft_str": f"{cu_ftm}/{cu_fta}",
            "cu_efg_pct": _efg_or_none(cu_fgm, cu_3pm, cu_fga),
            "cu_ts_pct": _ts_or_none(cu_pts, cu_fga, cu_fta),
            "opp_fgm": opp_fgm,
            "opp_fga": opp_fga,
            "opp_fg_str": f"{opp_fgm}/{opp_fga}",
            "opp_fg_pct": _pct_or_none(opp_fgm, opp_fga),
            "opp_3pm": opp_3pm,
            "opp_3pa": opp_3pa,
            "opp_3pt_str": f"{opp_3pm}/{opp_3pa}",
            "opp_3pt_pct": _pct_or_none(opp_3pm, opp_3pa),
            "opp_ftm": opp_ftm,
            "opp_fta_est": opp_fta,
            "opp_ft_str": f"{opp_ftm}/{opp_fta}",
            "opp_efg_pct": _efg_or_none(opp_fgm, opp_3pm, opp_fga),
            "opp_ts_pct": _ts_or_none(opp_pts, opp_fga, opp_fta),
            "newly_injected_miss_events_count": len(accepted_new_misses),
            "player_shooting": g_miss.get("player_shooting") or {},
        }
        cfg["film_shooting_1080p"] = film_shooting_obj
        entry["film_shooting_1080p"] = film_shooting_obj
        entry["box_score_tables"] = _enrich_box_tables_with_film_shooting(
            entry.get("box_score_tables") or [],
            our_team,
            film_shooting_obj,
            name_resolver,
        )

        sg_row = summary_by_slug.get(slug)
        if sg_row:
            sg_row["events_count"] = len(merged_events)
            sg_row["film_shooting_1080p"] = {
                k: v for k, v in film_shooting_obj.items() if k != "player_shooting"
            }

        # Collect Collab Shooter/2PT-vs-3PT verification cards for CU misses (prioritizing NEEDS_COLLAB_VERIFY + contact_sheet)
        for m_ev in accepted_new_misses:
            if not m_ev["is_cu"]:
                continue
            pkey = m_ev["play_key"]
            if pkey in cals_for_slug or str(m_ev["orig_s"]) in cals_for_slug:
                continue
            tier = m_ev["attribution_tier"]
            conf_v = float(m_ev.get("confidence") or 0.70)
            has_sheet = bool(m_ev.get("contact_sheet"))
            if tier != "NEEDS_COLLAB_VERIFY" and conf_v >= 0.86 and not has_sheet:
                continue

            base_ent = 2.65 if tier == "NEEDS_COLLAB_VERIFY" else max(1.10, round(2.20 - conf_v, 3))
            prio = round(base_ent * (1.45 if has_sheet else 1.15) * (1.15 if tier == "NEEDS_COLLAB_VERIFY" else 1.0), 3)
            sg_meta = sg_row or {}
            raw_miss_collab.append({
                "item_type": "miss_verify",
                "is_cv_recovered_miss": True,
                "attribution_tier": tier,
                "confidence": conf_v,
                "contact_sheet": m_ev.get("contact_sheet"),
                "candidate_players": m_ev.get("candidate_players") or [],
                "shot_value": m_ev["shot_value"],
                "video_s": m_ev["video_s"],
                "game_slug": slug,
                "game_id": cfg.get("majestic_game_id") or sg_meta.get("game_id") or 0,
                "season": cfg.get("season") or sg_meta.get("season") or "",
                "season_idx": int(cfg.get("season_idx") or sg_meta.get("season_idx") or 0),
                "date": cfg.get("date") or sg_meta.get("date") or "",
                "matchup": f"{our_team} {entry.get('final_cu_score', '')}-{entry.get('final_opp_score', '')} {opp_team}".strip(),
                "pbp_regime": cfg.get("pbp_regime") or sg_meta.get("pbp_regime") or "",
                "play_key": pkey,
                "event_idx": m_ev["idx"],
                "statlog_id": None,
                "s": m_ev["s"],
                "orig_s": m_ev["orig_s"],
                "t": m_ev["t"],
                "period": m_ev["period"],
                "game_clock": m_ev.get("game_clock") or "",
                "player": m_ev["player"],
                "assist_player": None,
                "action": m_ev["action"],
                "pts_added": 0,
                "cu_score": m_ev["cu_score"],
                "opp_score": m_ev["opp_score"],
                "score_str": m_ev["score_str"],
                "desc": m_ev["desc"],
                "yt_id": cfg.get("yt_id") or "",
                "yt_part2_id": cfg.get("yt_part2_id") or "",
                "yt_part": int(m_ev.get("yt_part") or 1),
                "has_video": bool(cfg.get("has_video")),
                "has_youtube": bool(cfg.get("has_youtube")),
                "is_half_anchor_candidate": False,
                "uncertainty_reason": (
                    "CV Rim-Clang + Rebound Miss awaiting 1-tap shooter & 2PT/3PT confirm"
                    if tier == "NEEDS_COLLAB_VERIFY"
                    else "Medium-confidence CV stint miss attribution (confirm shooter on 2x3 sheet)"
                ),
                "entropy": round(base_ent, 3),
                "entropy_bits": round(base_ent, 3),
                "leverage_score": round(prio / max(0.1, base_ent), 3),
                "priority_score": prio,
                "calibrated": False,
            })

        injected_games += 1
        total_injected_misses += len(accepted_new_misses)

    # Deterministically sort miss verify cards (contact_sheet + NEEDS_COLLAB_VERIFY first, player-neutral)
    raw_miss_collab.sort(
        key=lambda c: (
            0 if c["attribution_tier"] == "NEEDS_COLLAB_VERIFY" else 1,
            0 if c.get("contact_sheet") else 1,
            -c["priority_score"],
            -int(str(c["date"] or "0").replace("-", "") or 0),
            int(c["s"] or 0),
        )
    )
    # Stratify across Shard-1 YT (`miss_yt1_*`), Shard-2 YT (`miss_yt2_*`), Batch 2A (`miss_yt3_*`), and local 1080p contact sheets
    miss_collab_cards = []
    per_game_miss_cap = defaultdict(int)
    seen_miss_uids = set()
    yt1_sheet_pool = [c for c in raw_miss_collab if c.get("contact_sheet") and "miss_yt1_" in str(c.get("contact_sheet"))]
    yt2_sheet_pool = [c for c in raw_miss_collab if c.get("contact_sheet") and "miss_yt2_" in str(c.get("contact_sheet"))]
    yt3_sheet_pool = [c for c in raw_miss_collab if c.get("contact_sheet") and "miss_yt3_" in str(c.get("contact_sheet"))]
    local_sheet_pool = [c for c in raw_miss_collab if c.get("contact_sheet") and "miss_yt" not in str(c.get("contact_sheet"))]

    def _take_miss_cards(pool, quota, cap_per_game=2):
        added_m = 0
        for item in pool:
            uid = (item["game_slug"], item["play_key"])
            if uid in seen_miss_uids or per_game_miss_cap[item["game_slug"]] >= cap_per_game:
                continue
            seen_miss_uids.add(uid)
            per_game_miss_cap[item["game_slug"]] += 1
            miss_collab_cards.append(item)
            added_m += 1
            if added_m >= quota or len(miss_collab_cards) >= 24:
                break

    _take_miss_cards(yt3_sheet_pool, 6, cap_per_game=1)
    _take_miss_cards(yt1_sheet_pool, 6, cap_per_game=1)
    _take_miss_cards(yt2_sheet_pool, 6, cap_per_game=1)
    _take_miss_cards(local_sheet_pool, 6, cap_per_game=1)
    if len(miss_collab_cards) < 24:
        _take_miss_cards(raw_miss_collab, 24 - len(miss_collab_cards), cap_per_game=3)

    return injected_games, total_injected_misses, miss_collab_cards


def main():
    cat_path = resolve_input_path("data/cu_games_catalog.json")
    yt_path = resolve_input_path("data/cu_youtube_manifest.json")
    if not cat_path or not yt_path:
        raise FileNotFoundError("Missing data/cu_games_catalog.json or data/cu_youtube_manifest.json from @archivist!")

    with open(cat_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)
    with open(yt_path, "r", encoding="utf-8") as f:
        yt_manifest = json.load(f)

    roster_path = resolve_input_path("data/cu_franchise_roster.json")
    roster_data = None
    if roster_path:
        with open(roster_path, "r", encoding="utf-8") as f:
            roster_data = json.load(f)

    bench_path = resolve_input_path("data/pbp_v2_benchmark_results.json")
    bench_data = None
    if bench_path:
        with open(bench_path, "r", encoding="utf-8") as f:
            bench_data = json.load(f)
    if not bench_data:
        bench_data = read_git_json("0fa954c:data/pbp_v2_benchmark_results.json")

    new_sync_path = resolve_input_path("data/pbp_v2_newly_synced_game.json")
    new_sync_raw = None
    if new_sync_path:
        with open(new_sync_path, "r", encoding="utf-8") as f:
            new_sync_raw = json.load(f)
    if not new_sync_raw:
        new_sync_raw = read_git_json("0fa954c:data/pbp_v2_newly_synced_game.json")

    miss_data = None
    miss_override_path = os.environ.get("MISS_RECOVERY_JSON_PATH")
    miss_path = miss_override_path if (miss_override_path and os.path.exists(miss_override_path)) else resolve_input_path("data/pbp_v2_miss_recovery_10g.json")
    if miss_path:
        with open(miss_path, "r", encoding="utf-8") as f:
            miss_data = json.load(f)
    elif os.environ.get("MISS_RECOVERY_GIT_SPEC"):
        miss_data = read_git_json(os.environ["MISS_RECOVERY_GIT_SPEC"])

    feedback_path = resolve_input_path("training_feedback.json")
    calibrated_by_slug = {}
    if feedback_path:
        try:
            with open(feedback_path, "r", encoding="utf-8") as f:
                fb = json.load(f)
            calibrated_by_slug = fb.get("collab_calibrations") or {}
        except Exception:
            calibrated_by_slug = {}

    bundle_path = os.path.join(WORKSPACE_ROOT, "majestic_games_bundle.json")
    main_bundle_path = os.path.join(MAIN_REPO_ROOT, "majestic_games_bundle.json")
    existing_bundle = read_git_json("01de281:majestic_games_bundle.json")
    if not existing_bundle:
        baseline_src_path = main_bundle_path if os.path.exists(main_bundle_path) else bundle_path
        with open(baseline_src_path, "r", encoding="utf-8") as f:
            existing_bundle = json.load(f)

    # Preserve ONLY the 23 baseline keys when rebuilding idempotently, never losing gold games or special reports
    out_bundle = {}
    for k in list(SPECIAL_TOP_KEYS) + sorted(EXISTING_NON_CU_SLUGS) + sorted(EXISTING_GOLD_CU_SLUGS):
        if k in existing_bundle:
            out_bundle[k] = copy.deepcopy(existing_bundle[k])

    # Mark non-CU games explicitly so UI filters can separate the 96 CU franchise games cleanly
    for slug in EXISTING_NON_CU_SLUGS:
        if slug in out_bundle and isinstance(out_bundle[slug], dict) and "config" in out_bundle[slug]:
            out_bundle[slug]["config"]["is_campbell_franchise"] = False

    # Merge personal CPSN / CCC / Campbell Park YouTube pickup sessions when available
    cpsn_sessions_path = resolve_input_path("data/cpsn_pickup_sessions.json")
    if cpsn_sessions_path and os.path.exists(cpsn_sessions_path):
        with open(cpsn_sessions_path, "r", encoding="utf-8") as f:
            cpsn_sessions = json.load(f)
        for c_slug, c_obj in cpsn_sessions.items():
            if isinstance(c_obj, dict):
                c_copy = copy.deepcopy(c_obj)
                c_copy.setdefault("config", {})["is_campbell_franchise"] = False
                out_bundle[c_slug] = c_copy

    name_resolver = build_entity_name_resolver(roster_data)
    yt_by_gid = yt_manifest.get("matched_games", {})

    cat_games = catalog.get("games", [])
    final_games = [g for g in cat_games if g.get("status") == "final"]
    upcoming_games = [g for g in cat_games if g.get("status") != "final"]

    cat_by_id = {int(g["game_id"]): g for g in final_games}
    cat_by_slug = {g["slug"]: g for g in final_games}
    newly_synced_cat, newly_synced_payload = unpack_newly_synced_game(new_sync_raw, cat_by_id, cat_by_slug)
    newly_synced_gid = int(newly_synced_cat["game_id"]) if newly_synced_cat else None

    # Compute running W-L record within each season for game headers
    season_running_wl = defaultdict(lambda: [0, 0])
    all_hygienes = []
    season_hygienes = defaultdict(list)
    season_player_totals = defaultdict(lambda: defaultdict(lambda: {"pts": 0, "reb": 0, "ast": 0, "gp": 0}))
    summary_games = []
    slug_aliases = {}

    gold_preserved_count = 0
    newly_built_count = 0
    cv_vlm_synced_slug = None

    for g in final_games:
        gid = int(g["game_id"])
        slug = g.get("existing_bundle_slug") or g["slug"]
        if g["slug"] != slug:
            slug_aliases[g["slug"]] = slug

        s_idx = int(g["season_idx"])
        season_name = g["season"]
        season_short = g.get("season_short") or season_name
        tid = int(g["team_id"])
        our_team = g["team_name"]
        opp_team = g["opp_team_name"]
        div = g.get("division") or ""
        won = bool(g["won"])

        w_cur, l_cur = season_running_wl[s_idx]
        if won:
            w_cur += 1
        else:
            l_cur += 1
        season_running_wl[s_idx] = [w_cur, l_cur]
        rec_str = f"{w_cur}-{l_cur} {div}".strip()

        raw_rel = g.get("raw_game_json_path") or f"data/cu_raw_seasons/games/game_{gid}.json"
        raw_full_path = resolve_input_path(raw_rel)
        if not raw_full_path:
            raise FileNotFoundError(f"Missing raw game JSON for game_id={gid}: {raw_rel}")
        with open(raw_full_path, "r", encoding="utf-8") as f:
            gdata = json.load(f)

        rl_data = None
        for rl_cand in (g.get("recleague_cached_path"), g.get("recleague_json_path")):
            if rl_cand:
                rl_p = resolve_input_path(rl_cand)
                if rl_p:
                    with open(rl_p, "r", encoding="utf-8") as f:
                        rl_data = json.load(f)
                    break

        clean_logs, hygiene = sanitize_majestic_game(gdata, tid, game_label=slug, recleague_data=rl_data)
        pbp_regime = g.get("pbp_regime") or hygiene["pbp_regime"]
        hygiene["pbp_regime"] = pbp_regime
        hygiene["regime_short"] = REGIME_LABELS.get(pbp_regime, pbp_regime)
        all_hygienes.append(hygiene)
        season_hygienes[s_idx].append(hygiene)

        # Accumulate per-season top scorer/rebounder/passer from official boxscore
        for b in gdata.get("boxscore", []):
            if b.get("team_id") == tid and is_active_box_row(b):
                pts_b = int(b.get("points") or 0)
                reb_b = int(b.get("rebounds") or 0)
                ast_b = int(b.get("assists") or 0)
                fls_b = int(b.get("fouls") or 0)
                tov_b = int(b.get("turnovers") or 0)
                stl_b = int(b.get("steals") or 0)
                blk_b = int(b.get("blocks") or 0)
                sec_b = int(b.get("seconds_played") or 0)
                if pts_b or reb_b or ast_b or fls_b or tov_b or stl_b or blk_b or sec_b:
                    p_disp = name_resolver(b.get("player_id"), b.get("jersey_number"), b.get("name"))
                    # Strip jersey prefix for clean season leader aggregation when jersey changed mid-season
                    p_clean = p_disp.split(" ", 1)[1] if p_disp.startswith("#") and " " in p_disp else p_disp
                    st_tot = season_player_totals[s_idx][p_clean]
                    st_tot["pts"] += pts_b
                    st_tot["reb"] += reb_b
                    st_tot["ast"] += ast_b
                    st_tot["gp"] += 1

        yt_meta = yt_by_gid.get(str(gid)) or {}
        yt_id = yt_meta.get("yt_id") or g.get("yt_id") or ""
        yt_part2_id = yt_meta.get("yt_part2_id") or g.get("yt_part2_id") or ""
        mh_yt_id = g.get("mh_yt_id") or (yt_meta.get("majestichoops_video") or {}).get("yt_id") or ""
        eugene_yt_id = g.get("eugene_yt_id") or (yt_meta.get("eugene_video") or {}).get("yt_id") or ""
        is_multi = bool(yt_meta.get("is_multigame_stream") or g.get("is_multigame_stream"))

        # Case A: Existing Gold Synced CU Game -> Preserve 100%, enrich `config` non-destructively!
        if slug in EXISTING_GOLD_CU_SLUGS and slug in out_bundle:
            entry = out_bundle[slug]
            cfg = entry.setdefault("config", {})
            cfg["is_campbell_franchise"] = True
            cfg["majestic_game_id"] = gid
            cfg["season"] = season_name
            cfg["season_short"] = season_short
            cfg["season_idx"] = s_idx
            cfg["division"] = div
            cfg["date"] = g["date"]
            cfg["won"] = won
            cfg["cu_team_name"] = cfg.get("cu_team_name") or our_team
            cfg["opp_team_name"] = cfg.get("opp_team_name") or opp_team
            if cfg.get("has_video") is None:
                cfg["has_video"] = True
            if not cfg.get("yt_id") and yt_id:
                cfg["yt_id"] = yt_id
            cfg["has_youtube"] = bool(cfg.get("yt_id"))
            cfg["yt_part2_id"] = cfg.get("yt_part2_id") or yt_part2_id or ""
            cfg["is_multigame_stream"] = is_multi
            if mh_yt_id:
                cfg["mh_yt_id"] = mh_yt_id
            if eugene_yt_id:
                cfg["eugene_yt_id"] = eugene_yt_id
            cfg.setdefault("p2_tipoff_sec", int(cfg.get("p2_first_sec") or (int(cfg.get("tipoff_sec") or 120) + 1500)))
            cfg["archive_mode"] = "mp4_gold"
            cfg["pbp_regime"] = pbp_regime
            cfg["hygiene_summary"] = hygiene
            gold_preserved_count += 1

        # Case B: @cv-vlm-lab's Newly Synced 1080p Historical Game (`Test 4`)!
        elif newly_synced_gid == gid and newly_synced_payload:
            entry = copy.deepcopy(newly_synced_payload)
            cfg = entry.setdefault("config", {})
            cv_hyg = copy.deepcopy(cfg.get("hygiene_summary") or {})
            cfg["id"] = cfg.get("id") or f"majestic_{gid}_{slug.lower()}"
            cfg["slug"] = slug
            cfg["is_campbell_franchise"] = True
            cfg["pbp_v2_synced"] = True
            cfg["majestic_game_id"] = gid
            cfg["season"] = season_name
            cfg["season_short"] = season_short
            cfg["season_idx"] = s_idx
            cfg["division"] = div
            cfg["date"] = g["date"]
            cfg["venue"] = cfg.get("venue") or g.get("venue") or ""
            cfg["won"] = won
            cfg["cu_team_name"] = our_team
            cfg["opp_team_name"] = opp_team
            cfg["cu_record"] = cfg.get("cu_record") or rec_str
            if cfg.get("title"):
                cfg["title"] = str(cfg["title"]).replace("#8 Eugene ", "#8 Eugene Kim ")
            cfg["yt_id"] = cfg.get("yt_id") or yt_id
            cfg["yt_url"] = f"https://www.youtube.com/watch?v={cfg['yt_id']}" if cfg.get("yt_id") else ""
            cfg["yt_part2_id"] = cfg.get("yt_part2_id") or yt_part2_id or ""
            cfg["is_multigame_stream"] = is_multi
            if mh_yt_id:
                cfg["mh_yt_id"] = mh_yt_id
            if eugene_yt_id:
                cfg["eugene_yt_id"] = eugene_yt_id
            cfg["has_youtube"] = bool(cfg.get("yt_id"))
            # Only set `has_video: True` if a public GCS URL is configured; otherwise use YouTube player cleanly (0 MP4 404 console errors)
            has_gcs = bool(cfg.get("video_url") and str(cfg.get("video_url")).startswith("http"))
            cfg["has_video"] = has_gcs
            if not has_gcs:
                cfg["video_url"] = ""
            cfg.setdefault("tipoff_sec", 58)
            cfg["tipoff_mmss"] = fmt_mmss(cfg["tipoff_sec"])
            cfg.setdefault("p2_tipoff_sec", int(cfg["tipoff_sec"]) + 1385)
            cfg["archive_mode"] = "mp4_gold" if has_gcs else (cfg.get("archive_mode") or "pbp_v2_3stage_av_led_vlm_synced")
            cfg["pbp_regime"] = pbp_regime

            merged_hyg = copy.deepcopy(hygiene)
            for hk, hv in cv_hyg.items():
                if hk not in merged_hyg or merged_hyg[hk] is None:
                    merged_hyg[hk] = hv
            cfg["hygiene_summary"] = merged_hyg
            hygiene.update({k: v for k, v in cv_hyg.items() if k not in hygiene})

            # Normalize event schema for 100% compatibility with `index.html` `BASE_PLAYS` & `Collab Studio`
            norm_events = []
            used_cv_s = set()
            for ev_i, raw_ev in enumerate(entry.get("events", []), start=1):
                ev = copy.deepcopy(raw_ev)
                per_raw = ev.get("period_label") or ev.get("period")
                if per_raw in (1, "1", "1st Half", "H1"):
                    per_lbl = "1st Half"
                elif str(per_raw).upper() in ("3", "OT", "OVERTIME"):
                    per_lbl = "Overtime"
                else:
                    per_lbl = "2nd Half"
                ev["period"] = per_lbl
                ev["idx"] = int(ev.get("idx") or ev_i)

                orig_s_val = int(round(float(ev.get("s") or ev_i)))
                s_val = max(1, orig_s_val)
                while s_val in used_cv_s:
                    s_val += 1
                used_cv_s.add(s_val)
                if s_val != orig_s_val:
                    ev["orig_s"] = orig_s_val
                ev["s"] = s_val
                ev["t"] = ev.get("t") or fmt_mmss(s_val)

                gclk_str = str(ev.get("game_clock") or ev.get("clock") or "")
                ev["game_clock"] = gclk_str
                if not ev.get("wall_clock"):
                    ev["wall_clock"] = (
                        f"LED@{fmt_mmss(ev['led_flip_s'])}"
                        if ev.get("led_flip_s") is not None
                        else "VLM-Synced"
                    )

                is_cu_ev = bool(ev.get("is_cu"))
                raw_pl = str(ev.get("player") or "")
                if is_cu_ev and raw_pl:
                    canon_pl = name_resolver(None, None, raw_pl)
                    if ev.get("desc") and raw_pl in ev["desc"] and canon_pl != raw_pl:
                        ev["desc"] = ev["desc"].replace(raw_pl, canon_pl)
                    ev["player"] = canon_pl
                if is_cu_ev and ev.get("assist_player"):
                    ev["assist_player"] = name_resolver(None, None, str(ev["assist_player"]))

                pts_ev = int(ev.get("pts_added") or 0)
                act_ev = str(ev.get("action") or "")
                vlm_ver = bool(ev.get("vlm_verified"))
                ev["isMajesticVerified"] = vlm_ver

                base_tags = ["CU" if is_cu_ev else "OPP"]
                if pts_ev == 3 or "3-pt" in act_ev:
                    base_tags.extend(["MAKE", "FG_MADE", "3PT"])
                elif pts_ev == 2 or "2-pt" in act_ev:
                    base_tags.extend(["MAKE", "FG_MADE", "2PT"])
                elif pts_ev == 1 or "FT" in act_ev:
                    base_tags.extend(["MAKE", "FT", "FT_MADE"])
                elif "Rebound" in act_ev:
                    base_tags.append("REB")
                elif "Steal" in act_ev:
                    base_tags.append("STL")
                elif "Block" in act_ev:
                    base_tags.append("BLK")
                elif "Turnover" in act_ev:
                    base_tags.append("TOV")
                if ev.get("assist_player"):
                    base_tags.append("AST")
                if vlm_ver:
                    base_tags.append("VLM_VERIFIED")
                else:
                    base_tags.append("COLLAB_NEEDS_VERIFY")
                for old_t in (ev.get("tags") or []):
                    if old_t not in base_tags:
                        base_tags.append(old_t)
                ev["tags"] = base_tags
                norm_events.append(ev)

            entry["events"] = norm_events
            entry["box_score_tables"] = build_clean_box_tables(
                gdata.get("boxscore", []),
                tid,
                our_team,
                opp_team,
                our_rec=cfg.get("cu_record") or rec_str,
                opp_rec=cfg.get("opp_record") or "",
                name_resolver=name_resolver,
            )
            entry["final_cu_score"] = int(g["cu_score"])
            entry["final_opp_score"] = int(g["opp_score"])
            entry["total_fused_events"] = len(norm_events)
            cu_hi, top5 = build_highlights_and_top5(norm_events)
            # Prioritize VLM-verified CU buckets in `top5_team_events` for immediate 1080p verified showcase
            vlm_cu = [e for e in norm_events if e.get("is_cu") and e.get("vlm_verified") and int(e.get("pts_added") or 0) >= 2]
            merged_top5 = []
            for cand in (vlm_cu + top5):
                if cand not in merged_top5:
                    merged_top5.append(cand)
                if len(merged_top5) == 5:
                    break
            entry["cu_highlight_events"] = cu_hi
            entry["top5_team_events"] = merged_top5
            out_bundle[slug] = entry
            cv_vlm_synced_slug = slug
            newly_built_count += 1

        # Case C: Reconstruct Remaining Historical Game (Regime A, B, C, or D)!
        else:
            if pbp_regime == REGIME_C and rl_data:
                events, box_tables, cu_hi, top5, tip_s, p2_tip_s = reconstruct_recleague_game(
                    g, gdata, rl_data, yt_meta, name_resolver, rec_str
                )
            elif pbp_regime in (REGIME_A, REGIME_B):
                events, box_tables, cu_hi, top5, tip_s, p2_tip_s = reconstruct_live_game(
                    g, gdata, yt_meta, hygiene, clean_logs, name_resolver, rec_str
                )
            else:
                events, box_tables, cu_hi, top5, tip_s, p2_tip_s = reconstruct_regime_d_game(
                    g, gdata, yt_meta, name_resolver, rec_str
                )

            has_yt = bool(yt_id)
            archive_mode = "youtube_film" if has_yt else "paper_scorebook"
            team_abbr = "CD" if our_team == "Campbell Divided" else "CU"
            res_tag = "W" if won else "L"
            playoff_badge = f" [{g['playoff_round'].title()}]" if g.get("playoff_round") else ""
            short_title = f"{season_short}: {team_abbr} {g['cu_score']}, {opp_team} {g['opp_score']} ({res_tag}){playoff_badge}"
            full_title = f"{our_team} {g['cu_score']}, {opp_team} {g['opp_score']}{playoff_badge} — {season_name} ({g['date']})"

            cfg = {
                "id": f"majestic_{gid}",
                "slug": slug,
                "majestic_game_id": gid,
                "is_campbell_franchise": True,
                "short_title": short_title,
                "title": full_title,
                "season": season_name,
                "season_short": season_short,
                "season_idx": s_idx,
                "division": div,
                "date": g["date"],
                "venue": g.get("venue") or "",
                "won": won,
                "cu_team_name": our_team,
                "opp_team_name": opp_team,
                "cu_record": rec_str,
                "opp_record": "",
                "cu_jerseys": our_team,
                "opp_jerseys": opp_team,
                "cu_h1_hoop": "right",
                "cu_h2_hoop": "left",
                "has_video": False,
                "video_url": "",
                "has_youtube": has_yt,
                "yt_id": yt_id,
                "yt_url": f"https://www.youtube.com/watch?v={yt_id}" if has_yt else "",
                "yt_part2_id": yt_part2_id,
                "is_multigame_stream": is_multi,
                "stream_game_index": yt_meta.get("stream_game_index"),
                "stream_total_games": yt_meta.get("stream_total_games"),
                "mh_yt_id": mh_yt_id,
                "eugene_yt_id": eugene_yt_id,
                "tipoff_sec": tip_s,
                "tipoff_mmss": fmt_mmss(tip_s),
                "p2_tipoff_sec": p2_tip_s,
                "archive_mode": archive_mode,
                "pbp_regime": pbp_regime,
                "hygiene_summary": hygiene,
            }
            out_bundle[slug] = {
                "config": cfg,
                "box_score_tables": box_tables,
                "final_cu_score": int(g["cu_score"]),
                "final_opp_score": int(g["opp_score"]),
                "total_fused_events": len(events),
                "reconstructed_missed_shots_before_rebounds": sum(1 for e in events if "FG_MISS" in (e.get("tags") or [])),
                "top5_team_events": top5,
                "cu_highlight_events": cu_hi,
                "events": events,
            }
            newly_built_count += 1

        entry_ref = out_bundle[slug]
        cfg_ref = entry_ref["config"]
        top_perfs = extract_top_performers_from_box(entry_ref.get("box_score_tables"), our_team, limit=3)

        summary_games.append({
            "game_id": gid,
            "majestic_game_id": gid,
            "slug": slug,
            "catalog_slug": g["slug"],
            "status": "final",
            "season": season_name,
            "season_short": season_short,
            "season_idx": s_idx,
            "season_game_num": g.get("season_game_num"),
            "playoff_round": g.get("playoff_round"),
            "team_id": tid,
            "team_name": our_team,
            "cu_team_name": our_team,
            "division": div,
            "date": g["date"],
            "tipoff_pt": g.get("tipoff_pt") or "",
            "venue": g.get("venue") or "",
            "opp_team_name": opp_team,
            "cu_score": int(g["cu_score"]),
            "opp_score": int(g["opp_score"]),
            "score_str": f"{g['cu_score']}-{g['opp_score']}",
            "won": won,
            "pbp_regime": pbp_regime,
            "regime_short": REGIME_LABELS.get(pbp_regime, pbp_regime),
            "archive_mode": cfg_ref.get("archive_mode"),
            "has_video": bool(cfg_ref.get("has_video")),
            "has_youtube": bool(cfg_ref.get("has_youtube")),
            "yt_id": cfg_ref.get("yt_id") or "",
            "yt_part2_id": cfg_ref.get("yt_part2_id") or "",
            "mh_yt_id": cfg_ref.get("mh_yt_id") or "",
            "eugene_yt_id": cfg_ref.get("eugene_yt_id") or "",
            "is_multigame_stream": bool(cfg_ref.get("is_multigame_stream")),
            "tipoff_sec": int(cfg_ref.get("tipoff_sec") or 0),
            "p2_tipoff_sec": int(cfg_ref.get("p2_tipoff_sec") or 0),
            "events_count": len(entry_ref.get("events", [])),
            "top_performers": top_perfs,
            "hygiene_summary": {
                "pbp_regime": pbp_regime,
                "regime": hygiene["regime"],
                "logged_fg": hygiene["logged_fg"],
                "imputed_true_fg": hygiene["imputed_true_fg"],
                "imputed_true_fg_pct": hygiene["imputed_true_fg_pct"],
                "pts_per_fgm": hygiene["pts_per_fgm"],
                "frozen_zero_clock_events_repaired": hygiene["frozen_zero_clock_events_repaired"],
                "tov_tracking_reliable": hygiene["tov_tracking_reliable"],
            },
        })

    # Append the 2 upcoming Holiday 2026 games cleanly into `summary_games` & `upcoming_summary`
    upcoming_summary = []
    for ug in upcoming_games:
        u_obj = {
            "game_id": int(ug["game_id"]),
            "majestic_game_id": int(ug["game_id"]),
            "slug": ug["slug"],
            "catalog_slug": ug["slug"],
            "status": "upcoming",
            "is_upcoming": True,
            "season": ug["season"],
            "season_short": ug.get("season_short") or ug["season"],
            "season_idx": int(ug["season_idx"]),
            "season_game_num": ug.get("season_game_num"),
            "team_id": int(ug["team_id"]),
            "team_name": ug["team_name"],
            "cu_team_name": ug["team_name"],
            "division": ug.get("division") or "",
            "date": ug["date"],
            "tipoff_pt": ug.get("tipoff_pt") or "",
            "venue": ug.get("venue") or "",
            "opp_team_name": ug["opp_team_name"],
            "cu_score": None,
            "opp_score": None,
            "score_str": "Upcoming",
            "won": None,
            "pbp_regime": "UPCOMING",
            "regime_short": "Upcoming Scheduled Game",
            "archive_mode": "upcoming",
            "has_video": False,
            "has_youtube": False,
            "yt_id": "",
            "yt_part2_id": "",
            "events_count": 0,
            "scouting_link": "/?game=scouting_nov15" if "Latto" in (ug.get("opp_team_name") or "") else "",
        }
        upcoming_summary.append(u_obj)
        summary_games.append(u_obj)

    # Compute 29-Game Chronological PBP Rebound-Conservation Team & Opponent Imputed Shooting
    live_pbp_29g = compute_29g_rebound_conservation_imputation(final_games)
    live_29g_by_gid = {int(r["game_id"]): r for r in live_pbp_29g.get("per_game", [])}
    for sg_item in summary_games:
        if sg_item.get("status") == "final":
            imp_row = live_29g_by_gid.get(int(sg_item["game_id"]))
            if imp_row:
                sg_item["live_pbp_rebound_imputed"] = imp_row
                b_ent = out_bundle.get(sg_item["slug"])
                if isinstance(b_ent, dict):
                    b_ent.setdefault("config", {})["live_pbp_rebound_imputed"] = imp_row

    # Apply CV-calibrated YouTube Shard 1 (10 games) & Shard 2 (9 games) existing-event alignments & tipoffs when present
    yt_shard_docs = load_yt_batch_shards()
    yt_shards_aligned_cnt = apply_yt_shard_alignments(out_bundle, summary_games, yt_shard_docs)

    # Inject newly recovered CV+VLM missed shots across all film-analyzed games (10 Local 1080p + 19 Rolling-YT 720p = 29 games)
    injected_games_cnt, injected_misses_cnt, miss_collab_cards = inject_10g_miss_recovery_into_bundle(
        out_bundle, summary_games, miss_data, name_resolver, calibrated_by_slug
    )

    # Apply global Wave-4 highlight splash refinement, per-video-part causal monotonicity,
    # tight `s` sync (`|splash_s - s| <= 1.5s`), and player-neutral excitement ranking across ALL 107 games
    highlight_audit_doc = apply_global_highlight_refinement(
        out_bundle,
        audit_json_path=os.path.join(WORKSPACE_ROOT, "data", "highlight_sync_audit.json"),
        use_cached_mp4_refinements=True,
        write_audit_json=True,
    )
    # Refresh miss_collab_cards `s` / `t` / `event_idx` from refined bundle events
    for mc in miss_collab_cards:
        b_ent = out_bundle.get(mc.get("game_slug"))
        if isinstance(b_ent, dict):
            for ev_m in b_ent.get("events", []):
                if ev_m.get("play_key") == mc.get("play_key"):
                    mc["s"] = ev_m.get("s", mc["s"])
                    mc["t"] = ev_m.get("t", mc["t"])
                    mc["event_idx"] = ev_m.get("idx", mc["event_idx"])
                    break

    # Build Active-Learning Top-60 Uncertain Plays Queue across watchable Campbell United games
    # Enforce max 3 plays per single game so the Top-60 spans ~25-35 distinct games across the franchise!
    raw_candidates = []
    total_uncertain_pool = 0
    for g_row in summary_games:
        if g_row["status"] != "final":
            continue
        slug = g_row["slug"]
        entry = out_bundle.get(slug)
        if not entry:
            continue
        cfg = entry.get("config", {})
        if not (cfg.get("has_video") or cfg.get("has_youtube")):
            continue
        cals = calibrated_by_slug.get(slug) or {}
        reg = g_row["pbp_regime"]
        for ev in entry.get("events", []):
            # Focus Collab active learning on scoring buckets + defensive highlights + half anchors
            if int(ev.get("pts_added") or 0) == 0 and ev.get("action") not in ("Steal", "Block", "Charge Drawn"):
                continue
            sc = score_play_uncertainty_entropy(ev, cfg, reg, calibrated_keys=cals)
            if sc["entropy_bits"] < 0.75:
                continue
            total_uncertain_pool += 1
            pkey = str(ev.get("orig_s", ev.get("s")))
            raw_candidates.append({
                "item_type": "timestamp_verify",
                "game_slug": slug,
                "game_id": g_row["game_id"],
                "season": g_row["season"],
                "season_idx": g_row["season_idx"],
                "date": g_row["date"],
                "matchup": f"{g_row['cu_team_name']} {g_row['cu_score']}-{g_row['opp_score']} {g_row['opp_team_name']}",
                "pbp_regime": reg,
                "play_key": pkey,
                "event_idx": ev.get("idx"),
                "statlog_id": ev.get("statlog_id"),
                "s": ev.get("s"),
                "orig_s": ev.get("orig_s", ev.get("s")),
                "t": ev.get("t"),
                "period": ev.get("period"),
                "game_clock": ev.get("game_clock") or "",
                "player": ev.get("player"),
                "assist_player": ev.get("assist_player"),
                "action": ev.get("action"),
                "pts_added": int(ev.get("pts_added") or 0),
                "cu_score": ev.get("cu_score"),
                "opp_score": ev.get("opp_score"),
                "score_str": ev.get("score_str"),
                "desc": ev.get("desc"),
                "yt_id": cfg.get("yt_id") or "",
                "yt_part2_id": cfg.get("yt_part2_id") or "",
                "yt_part": ev.get("yt_part", 1),
                "has_video": bool(cfg.get("has_video")),
                "has_youtube": bool(cfg.get("has_youtube")),
                "is_half_anchor_candidate": bool(ev.get("is_half_anchor_candidate")),
                "uncertainty_reason": sc["reason"],
                "entropy": sc["entropy_bits"],
                "entropy_bits": sc["entropy_bits"],
                "leverage_score": sc["leverage_weight"],
                "priority_score": sc["priority_score"],
                "calibrated": False,
            })

    # Deterministic player-neutral sort: `(priority_score DESC, entropy DESC, date DESC, game_id DESC, event_idx ASC)`
    def _cand_sort_key(x):
        return (
            -x["priority_score"],
            -x["entropy_bits"],
            -int(x["date"].replace("-", "")),
            -int(x["game_id"]),
            int(x["event_idx"] or 0),
        )

    raw_candidates.sort(key=_cand_sort_key)

    # Stratify Top-60 across Regimes (A/B live clock overruns & multi-streams, C wall-clock, D YT tipoff anchors)
    # so Collab Studio immediately surfaces recent 2026 crunch-time plays AND historical YouTube tipoff anchors!
    pool_ab = [c for c in raw_candidates if c["pbp_regime"] in (REGIME_A, REGIME_B)]
    pool_c = [c for c in raw_candidates if c["pbp_regime"] == REGIME_C]
    pool_d = [c for c in raw_candidates if c["pbp_regime"] == REGIME_D]

    collab_top60 = []
    per_game_cap = defaultdict(int)
    seen_cands = set()

    def _take_from_pool(pool, quota, max_per_game=2):
        added = 0
        for item in pool:
            uid = (item["game_slug"], item["play_key"])
            if uid in seen_cands or per_game_cap[item["game_slug"]] >= max_per_game:
                continue
            seen_cands.add(uid)
            per_game_cap[item["game_slug"]] += 1
            collab_top60.append(item)
            added += 1
            if added >= quota or len(collab_top60) >= 60:
                break

    _take_from_pool(pool_ab, 26, max_per_game=2)
    _take_from_pool(pool_c, 8, max_per_game=3)
    _take_from_pool(pool_d, 26, max_per_game=1)
    if len(collab_top60) < 60:
        _take_from_pool(raw_candidates, 60 - len(collab_top60), max_per_game=3)

    # Prepend top CV-recovered miss verification cards (`NEEDS_COLLAB_VERIFY` / medium-confidence with contact sheets)
    # ahead of timestamp verification plays for immediate 1-tap human shooter + 2PT/3PT labeling!
    collab_final_queue = miss_collab_cards + collab_top60[: max(38, 60 - len(miss_collab_cards))]

    # Build enriched 13-Season Rollup
    seasons_out = []
    for s_meta in catalog.get("seasons", []):
        s_idx = int(s_meta["season_idx"])
        s_games = [g for g in summary_games if g["season_idx"] == s_idx and g["status"] == "final"]
        s_up = [g for g in summary_games if g["season_idx"] == s_idx and g["status"] != "final"]
        p_tots = season_player_totals[s_idx]

        def pick_leader(stat_key):
            if not p_tots:
                return None
            best_name, best_d = max(
                p_tots.items(),
                key=lambda kv: (kv[1][stat_key], kv[1]["pts"], kv[1]["gp"], kv[0]),
            )
            if best_d[stat_key] <= 0:
                return None
            gp_p = max(1, best_d["gp"])
            return {
                "player": best_name,
                "total": best_d[stat_key],
                "per_game": round(best_d[stat_key] / gp_p, 1),
                "gp": gp_p,
            }

        reg_counts_s = defaultdict(int)
        for sg in s_games:
            reg_counts_s[sg["pbp_regime"]] += 1
        dom_reg = max(reg_counts_s.items(), key=lambda kv: kv[1])[0] if reg_counts_s else REGIME_D

        gp_s = int(s_meta["finished_games"])
        pf_s = int(s_meta["points_for"])
        pa_s = int(s_meta["points_against"])
        w_s = int(s_meta["wins"])
        l_s = int(s_meta["losses"])

        seasons_out.append({
            "season_idx": s_idx,
            "season": s_meta["season"],
            "season_short": s_meta.get("season_short") or s_meta["season"],
            "team_id": int(s_meta["team_id"]),
            "team_name": s_meta["team_name"],
            "division": s_meta["division"],
            "gp": gp_s,
            "finished_games": gp_s,
            "upcoming_games": len(s_up),
            "wins": w_s,
            "losses": l_s,
            "record": s_meta["record"],
            "win_pct": round(100.0 * w_s / max(1, gp_s), 1),
            "points_for": pf_s,
            "points_against": pa_s,
            "ppg_for": round(pf_s / max(1, gp_s), 1),
            "ppg_against": round(pa_s / max(1, gp_s), 1),
            "point_diff": int(s_meta["point_diff"]),
            "won_championship": bool(s_meta.get("won_championship")),
            "championship_game_id": s_meta.get("championship_game_id"),
            "pbp_regime": dom_reg,
            "regime_short": REGIME_LABELS.get(dom_reg, dom_reg),
            "pbp_regime_counts": dict(reg_counts_s),
            "youtube_games_count": sum(1 for sg in s_games if sg["has_youtube"]),
            "gold_mp4_games_count": sum(1 for sg in s_games if sg["has_video"]),
            "paper_scorebook_games_count": sum(1 for sg in s_games if not sg["has_video"] and not sg["has_youtube"]),
            "top_scorer": pick_leader("pts"),
            "top_rebounder": pick_leader("reb"),
            "top_passer": pick_leader("ast"),
            "game_slugs": [sg["slug"] for sg in s_games],
            "upcoming_game_slugs": [ug["slug"] for ug in s_up],
        })

    franchise_hygiene = summarize_franchise_hygiene(all_hygienes)
    tot_pf = sum(s["points_for"] for s in seasons_out)
    tot_pa = sum(s["points_against"] for s in seasons_out)
    tot_w = sum(s["wins"] for s in seasons_out)
    tot_l = sum(s["losses"] for s in seasons_out)
    gold_mp4_cnt = sum(1 for g in summary_games if g["status"] == "final" and g["has_video"])
    yt_film_cnt = sum(1 for g in summary_games if g["status"] == "final" and g["has_youtube"])
    paper_only_cnt = sum(1 for g in summary_games if g["status"] == "final" and not g["has_video"] and not g["has_youtube"])

    if bench_data and isinstance(bench_data, dict):
        benchmark_summary = copy.deepcopy(bench_data)
        dt = benchmark_summary.get("detailed_tests") or {}
        test_meta_by_num = {
            1: (
                ((dt.get("test_1_ricecookers_g4") or {}).get("subsets") or {})
                .get("zero_clock_overrun_plays", {})
                .get("v2_pbp_v2_pipeline", {})
                .get("n_evaluated"),
                (dt.get("test_1_ricecookers_g4") or {}).get("regime"),
            ),
            2: (
                ((dt.get("test_2_masked_misfits_g3") or {}).get("scoring_events_68") or {})
                .get("v2_pbp_v2_pipeline", {})
                .get("n_evaluated"),
                (dt.get("test_2_masked_misfits_g3") or {}).get("regime"),
            ),
            3: (
                ((dt.get("test_3_zero_config_eagles_pimpsdown") or {}).get("combined_scoring_events") or {})
                .get("v2_zero_config_pbp_v2", {})
                .get("n_evaluated"),
                (dt.get("test_3_zero_config_eagles_pimpsdown") or {}).get("regime"),
            ),
            4: (
                ((dt.get("test_4_calabreezees_1080p") or {}).get("boxscore_parity") or {}).get("total_scoring_events"),
                (dt.get("test_4_calabreezees_1080p") or {}).get("regime"),
            ),
        }
        for g_bm in benchmark_summary.get("games") or []:
            tnum = g_bm.get("test_num")
            if tnum in test_meta_by_num:
                n_ev, reg_bm = test_meta_by_num[tnum]
                if n_ev and g_bm.get("plays_evaluated") is None:
                    g_bm["plays_evaluated"] = n_ev
                if reg_bm and not g_bm.get("regime"):
                    g_bm["regime"] = reg_bm
    else:
        benchmark_summary = {
            "status": "pending_cv_vlm_lab",
            "note": "Populated automatically when data/pbp_v2_benchmark_results.json is present.",
            "games": [],
        }

    if miss_data and isinstance(miss_data, dict):
        miss_recovery_benchmark = {
            "generated_at": miss_data.get("generated_at"),
            "engine_version": miss_data.get("engine_version"),
            "summary": copy.deepcopy(miss_data.get("summary") or {}),
            "holdout_benchmark": copy.deepcopy(miss_data.get("holdout_benchmark") or {}),
            "lessons_learned": copy.deepcopy(miss_data.get("lessons_learned") or []),
            "all_in_readiness": copy.deepcopy(miss_data.get("all_in_readiness") or {}),
            "film_games_enriched": injected_games_cnt,
            "newly_injected_bundle_misses": injected_misses_cnt,
        }
    else:
        miss_recovery_benchmark = {
            "status": "pending_miss_cv_engine",
            "note": "Populated automatically when data/pbp_v2_miss_recovery_10g.json is present.",
            "summary": {},
            "holdout_benchmark": {},
            "lessons_learned": [],
            "all_in_readiness": {},
        }

    franchise_summary_doc = {
        "generated_at": datetime.now(PT_TZ).isoformat(),
        "schema_version": "3.1",
        "summary": {
            "franchise_name": "Campbell United",
            "included_team_names": ["Campbell United", "Campbell Divided"],
            "seasons_count": len(seasons_out),
            "finished_games_count": len(final_games),
            "upcoming_games_count": len(upcoming_summary),
            "total_catalog_games": len(summary_games),
            "wins": tot_w,
            "losses": tot_l,
            "record": f"{tot_w}-{tot_l}",
            "win_pct": round(100.0 * tot_w / max(1, len(final_games)), 1),
            "championships_won": sum(1 for s in seasons_out if s["won_championship"]),
            "championship_seasons": [s["season"] for s in seasons_out if s["won_championship"]],
            "points_for": tot_pf,
            "points_against": tot_pa,
            "point_diff": tot_pf - tot_pa,
            "ppg_for": round(tot_pf / max(1, len(final_games)), 1),
            "ppg_against": round(tot_pa / max(1, len(final_games)), 1),
            "gold_mp4_games_count": gold_mp4_cnt,
            "youtube_filmed_games_count": yt_film_cnt,
            "paper_scorebook_only_games_count": paper_only_cnt,
            "cv_vlm_newly_synced_game_slug": cv_vlm_synced_slug,
            "film_10g_miss_recovery_games_count": injected_games_cnt,
            "film_10g_newly_injected_misses": injected_misses_cnt,
            "pbp_regime_counts": franchise_hygiene["regime_counts"],
            "hygiene_rollup": franchise_hygiene,
            "live_pbp_29g_rebound_imputed": {
                "games_count": live_pbp_29g["games_count"],
                "cu_team": live_pbp_29g["cu_team"],
                "opp_defense": live_pbp_29g["opp_defense"],
            },
            "collab_uncertain_pool_count": total_uncertain_pool + len(miss_collab_cards),
            "collab_miss_verify_cards_count": len(miss_collab_cards),
            "collab_top_queue_count": len(collab_final_queue),
        },
        "seasons": seasons_out,
        "games": summary_games,
        "upcoming_games": upcoming_summary,
        "slug_aliases": slug_aliases,
        "pbp_regimes": franchise_hygiene,
        "live_pbp_29g_rebound_imputed": live_pbp_29g,
        "miss_recovery_benchmark": miss_recovery_benchmark,
        "collab_queue": collab_final_queue,
        "benchmark": benchmark_summary,
    }

    os.makedirs(os.path.join(WORKSPACE_ROOT, "data"), exist_ok=True)
    summary_out_path = os.path.join(WORKSPACE_ROOT, "data", "cu_franchise_summary.json")
    with open(summary_out_path, "w", encoding="utf-8") as f:
        json.dump(franchise_summary_doc, f, indent=2, ensure_ascii=False)

    # Write `majestic_games_bundle.json` compactly (`separators=(",", ":")`) so 110 entries stay ~6-8 MB (< 12 MB gate!)
    with open(bundle_path, "w", encoding="utf-8") as f:
        json.dump(out_bundle, f, separators=(",", ":"), ensure_ascii=False)

    bundle_mb = os.path.getsize(bundle_path) / (1024 * 1024)
    assert bundle_mb < 12.5, f"majestic_games_bundle.json exceeded 12.5 MB limit: {bundle_mb:.2f} MB!"
    summary_kb = os.path.getsize(summary_out_path) / 1024

    # Sync Cloud Run deploy mirrors automatically
    cr_dir = os.path.join(WORKSPACE_ROOT, "cloud_run_deploy")
    if os.path.isdir(cr_dir):
        os.makedirs(os.path.join(cr_dir, "data"), exist_ok=True)
        shutil.copy2(bundle_path, os.path.join(cr_dir, "majestic_games_bundle.json"))
        shutil.copy2(summary_out_path, os.path.join(cr_dir, "data", "cu_franchise_summary.json"))

    cu_in_bundle = [
        k for k, v in out_bundle.items()
        if isinstance(v, dict) and v.get("config", {}).get("is_campbell_franchise") is True
    ]

    print(f"=== Campbell United 96-Game PBP Reconstruction Complete (Hygiene v{HYGIENE_VERSION}) ===")
    print(f"  Seasons processed          : {len(seasons_out)} (Record: {tot_w}-{tot_l}, PF {tot_pf} / PA {tot_pa})")
    print(f"  CU Franchise games in bundle: {len(cu_in_bundle)} (Gold preserved: {gold_preserved_count}, Newly built: {newly_built_count}, YT CV aligned: {yt_shards_aligned_cnt})")
    print(f"  CV+VLM Film Miss-Recovery  : {injected_games_cnt} games enriched, {injected_misses_cnt} newly recovered misses injected")
    print(f"  29-Game Rebound Imputation : CU {live_pbp_29g['cu_team']['fg_str']} ({live_pbp_29g['cu_team']['fg_pct']}% FG, {live_pbp_29g['cu_team']['ts_pct']}% TS) | OPP {live_pbp_29g['opp_defense']['fg_str']} ({live_pbp_29g['opp_defense']['fg_pct']}% FG)")
    print(f"  Total bundle top-level keys: {len(out_bundle)} ({bundle_mb:.2f} MB -> majestic_games_bundle.json)")
    print(f"  Franchise summary JSON     : {summary_kb:.1f} KB -> data/cu_franchise_summary.json")
    print(f"  Collab queue built         : {len(collab_final_queue)} items ({len(miss_collab_cards)} miss_verify + {len(collab_final_queue) - len(miss_collab_cards)} timestamp_verify)")


if __name__ == "__main__":
    main()

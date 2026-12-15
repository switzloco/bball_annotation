#!/usr/bin/env python3
"""
audit_cpsn_platform.py — Permanent Automated Platform & Data-Quality Auditor
============================================================================
Enforces 8 strict quality, attribution, highlight, timeline, box-score, roster,
syntax, and local API contract invariants across the CPSN / Campbell United Hub.

Exit codes:
  0 = 100% PASS
  1 = One or more audit gates failed
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from threading import Thread

sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLE_PATH = os.path.join(ROOT_DIR, "majestic_games_bundle.json")
ROSTER_PATH = os.path.join(ROOT_DIR, "crew_master_roster.json")

CANON_ALIASES = {
    "timo": "Timor",
    "teemo": "Timor",
    "timor": "Timor",
    "damian": "Damien",
    "damien": "Damien",
    "nick": "#7 Nick Switzer",
    "spider": "Spider",
    "donnie": "Donnie",
    "brian": "Brian",
    "josh": "Josh",
    "kenny": "Kenny",
    "rock": "Rock",
    "john": "John",
    "jacob": "Jacob",
    "kevin": "Kevin",
    "carl": "Carl",
    "vacarl": "Vacarl",
    "graham": "Graham",
    "will": "Coach Will",
    "coach will": "Coach Will",
    "pastor will": "Pastor Will",
    "jeremy": "Jeremy",
    "darlin": "Darlin",
}

SPECIAL_TOP_KEYS = {"_league_meta", "_metadata", "franchise_stats"}


def _norm_player(raw: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s#-]+", " ", str(raw or "")).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return CANON_ALIASES.get(s, str(raw or "").strip())


def run_audit() -> int:
    failures: list[str] = []

    if not os.path.exists(BUNDLE_PATH):
        print(f"FAIL: Missing bundle {BUNDLE_PATH}")
        return 1
    with open(BUNDLE_PATH, "r", encoding="utf-8") as f:
        bundle = json.load(f)

    if not os.path.exists(ROSTER_PATH):
        print(f"FAIL: Missing roster {ROSTER_PATH}")
        return 1
    with open(ROSTER_PATH, "r", encoding="utf-8") as f:
        roster = json.load(f)

    games = {
        slug: g
        for slug, g in bundle.items()
        if slug not in SPECIAL_TOP_KEYS and isinstance(g, dict) and isinstance(g.get("events"), list)
    }

    # ── Gate 1: Zero Self-Assists & Zero Assists on Non-Makes across ALL games ──
    g1_errs = []
    for slug, g in games.items():
        for idx, ev in enumerate(g["events"], start=1):
            p = str(ev.get("player") or "").strip()
            ast = str(ev.get("assist_player") or "").strip()
            tags = ev.get("tags") or []
            act = str(ev.get("action") or "")
            if ast and p and ast == p:
                g1_errs.append(f"{slug} #{idx}: self-assist {p}")
            if ast and "MAKE" not in tags and "Assist" not in act:
                g1_errs.append(f"{slug} #{idx} ({act}): assist '{ast}' on non-make")
    if g1_errs:
        failures.append(f"[Gate 1 Self/Non-Make Assists] {len(g1_errs)} error(s): " + "; ".join(g1_errs[:5]))
    else:
        print(f"PASS Gate 1: Zero self-assists & zero assists on non-makes across {len(games)} games")

    # ── Gate 2: Zero Scorer/Rebounder Attribution Contradictions + Audited Summer Heat Plays ──
    g2_errs = []
    contradiction_patterns = [
        (r"finish by ([A-Za-z]+)", "scorer"),
        (r"\brebound by ([A-Za-z]+)", "rebounder"),
        (r"\b([A-Za-z]+)\s+(?:snares|tracks) the rebound", "rebounder"),
        (r"\b([A-Za-z]+)\s+pulls down the board", "rebounder"),
        (r"\b([A-Za-z]+)\s+rebounds\b", "rebounder"),
        (r"\b([A-Za-z]+)\s+(?:times the carom,\s*rises over everyone,\s*and\s*)?drops in the put-?back", "putback"),
        (r"ends with ([A-Za-z]+) stripping it", "stealer"),
    ]
    for slug, g in games.items():
        cfg = g.get("config") or {}
        if not (cfg.get("is_pickup_run") or cfg.get("is_cpsn_personal")):
            continue
        for idx, ev in enumerate(g["events"], start=1):
            desc = str(ev.get("desc") or "")
            headline_part = re.sub(r"^\[[^\]]+\]\s*", "", desc).split(" — ")[0]
            p = str(ev.get("player") or "").strip()
            for pat, kind in contradiction_patterns:
                target_str = headline_part if pat == r"\b([A-Za-z]+)\s+rebounds\b" else desc
                m = re.search(pat, target_str, re.I)
                if m:
                    expected = _norm_player(m.group(1))
                    if expected and p != expected:
                        g2_errs.append(f"{slug} #{idx} ({kind}): expected '{expected}', got '{p}' in '{desc[:80]}'")

    sh = games.get("2025-06-01_CP_Summer_Heat")
    if not sh:
        g2_errs.append("Missing 2025-06-01_CP_Summer_Heat in bundle")
    else:
        evs = sh["events"]
        sh_checks = [
            (4, "P1", "01:40", "Jeremy", None, "3-pt FG Made"),
            (5, "P1", "03:33", "Donnie", None, "3-pt FG Made"),
            (13, "P1", "06:46", "John", "Spider", "2-pt FG Made"),
            (20, "P1", "09:34", "Vacarl", None, "2-pt FG Made"),
            (29, "P2", "00:24", "Spider", "John", "2-pt FG Made"),
            (30, "P2", "00:26", "Damien", None, "Rebound"),
            (35, "P2", "02:28", "Jacob", None, "Steal"),
            (39, "P2", "03:07", "Donnie", None, "Rebound"),
            (51, "P3", "02:27", "Spider", None, "Rebound"),
            (56, "P3", "05:08", "Timor", None, "Rebound & Full-Court Assist"),
            (72, "P4", "00:03", "#7 Nick Switzer", None, "Steal"),
            (73, "P4", "00:10", "Spider", "#7 Nick Switzer", "2-pt FG Made"),
            (74, "P4", "00:26", "Donnie", None, "Rebound"),
            (75, "P4", "00:56", "#7 Nick Switzer", None, "Missed FG"),
            (76, "P4", "00:58", "Spider", "#7 Nick Switzer", "2-pt FG Made"),
            (77, "P4", "01:15", "Pastor Will", None, "2-pt FG Made"),
            (79, "P4", "02:04", "Spider", None, "Rebound"),
            (81, "P4", "02:49", "Spider", None, "2-pt FG Made"),
        ]
        for idx1, part, mmss, exp_p, exp_ast, exp_act in sh_checks:
            if idx1 > len(evs):
                g2_errs.append(f"Summer Heat missing play #{idx1}")
                continue
            ev = evs[idx1 - 1]
            if (ev.get("yt_part"), ev.get("t"), ev.get("player"), ev.get("assist_player"), ev.get("action")) != (part, mmss, exp_p, exp_ast, exp_act):
                g2_errs.append(
                    f"Summer Heat #{idx1}: expected ({part}, {mmss}, {exp_p}, {exp_ast}, {exp_act}), "
                    f"got ({ev.get('yt_part')}, {ev.get('t')}, {ev.get('player')}, {ev.get('assist_player')}, {ev.get('action')})"
                )
    if g2_errs:
        failures.append(f"[Gate 2 Attribution] {len(g2_errs)} error(s): " + "; ".join(g2_errs[:6]))
    else:
        print("PASS Gate 2: Zero pickup attribution contradictions & all 17 Summer Heat audited plays exact")

    # ── Gate 3: Zero Make/Miss Contradictions in pickup runs ──
    g3_errs = []
    miss_kw_re = re.compile(r"\bno good\b|\bairball\b|\bclanks out\b|\brims out\b|\bdoesn['’]t fall\b|\bcan['’]t convert\b", re.I)
    make_kw_re = re.compile(r"\bdrills the deep shot\b|\bputs it back\b|\bdrops in the put-back\b|\bfinishes the lay-in\b|\bsilky make\b|\bcomposed midrange jumper\b", re.I)
    for slug, g in games.items():
        cfg = g.get("config") or {}
        if not (cfg.get("is_pickup_run") or cfg.get("is_cpsn_personal")):
            continue
        for idx, ev in enumerate(g["events"], start=1):
            desc = str(ev.get("desc") or "")
            pts = int(ev.get("pts_added") or 0)
            act = str(ev.get("action") or "")
            if pts > 0 and miss_kw_re.search(desc) and not make_kw_re.search(desc):
                g3_errs.append(f"{slug} #{idx}: pts={pts} despite miss text '{desc[:70]}'")
            if act == "Missed FG" and make_kw_re.search(desc):
                g3_errs.append(f"{slug} #{idx}: Missed FG despite make text '{desc[:70]}'")
    if g3_errs:
        failures.append(f"[Gate 3 Make/Miss] {len(g3_errs)} error(s): " + "; ".join(g3_errs[:5]))
    else:
        print("PASS Gate 3: Zero make/miss contradictions across all pickup runs")

    # ── Gate 4: Highlight Quality Gate ──
    g4_errs = []
    slop_re = re.compile(r"\boff his leg\b|\bblocked at the rim\b|\bgets denied\b", re.I)
    for slug, g in games.items():
        for idx, ev in enumerate(g["events"], start=1):
            act = str(ev.get("action") or "")
            hs = float(ev.get("highlight_score") or 0.0)
            if act in ("2-pt FG Made", "3-pt FG Made") and hs <= 0.0:
                g4_errs.append(f"{slug} #{idx}: {act} has highlight_score={hs}")
        for bucket_name in ("cu_highlight_events", "top5_team_events"):
            for hev in (g.get(bucket_name) or []):
                desc = str(hev.get("desc") or "")
                if slop_re.search(desc):
                    g4_errs.append(f"{slug} {bucket_name}: slop phrase in '{desc[:70]}'")
    if g4_errs:
        failures.append(f"[Gate 4 Highlight Quality] {len(g4_errs)} error(s): " + "; ".join(g4_errs[:5]))
    else:
        print("PASS Gate 4: Zero zero-scored FG Makes & zero slop in highlights across all games")

    # ── Gate 5: Multi-Part Timeline & Bounds Integrity ──
    g5_errs = []
    for slug, g in games.items():
        cfg = g.get("config") or {}
        yt_parts = cfg.get("yt_parts") or []
        if not yt_parts:
            continue
        part_map = {str(p.get("key")): p for p in yt_parts if p.get("key")}
        prev_part_s: dict[str, float] = {}
        for idx, ev in enumerate(g["events"], start=1):
            yp = str(ev.get("yt_part") or "")
            if yp not in part_map:
                g5_errs.append(f"{slug} #{idx}: invalid yt_part '{yp}'")
                continue
            pinfo = part_map[yp]
            off = int(pinfo.get("offset_sec") or 0)
            dur = int(pinfo.get("duration_sec") or 0)
            ps = ev.get("part_s")
            sp_val = ev.get("splash_s") if ev.get("splash_s") is not None else ev.get("s")
            if ps is None:
                continue
            ps_num = float(ps)
            if ps_num < 0 or (dur > 0 and ps_num > dur + 5):
                g5_errs.append(f"{slug} #{idx} ({yp}): part_s={ps_num} out of bounds [0, {dur}]")
            if sp_val is not None and abs(float(sp_val) - (off + ps_num)) > 1.0:
                g5_errs.append(f"{slug} #{idx} ({yp}): splash_s={sp_val} != offset({off}) + part_s({ps_num})")
            if yp in prev_part_s and ps_num < prev_part_s[yp] - 1.0:
                g5_errs.append(f"{slug} #{idx} ({yp}): non-monotonic part_s {ps_num} < {prev_part_s[yp]}")
            prev_part_s[yp] = ps_num
    if g5_errs:
        failures.append(f"[Gate 5 Multi-Part Bounds] {len(g5_errs)} error(s): " + "; ".join(g5_errs[:5]))
    else:
        print("PASS Gate 5: Multi-part yt_part keys, durations, offsets & monotonicity verified")

    # ── Gate 6: Box Score Parity on Summer Heat ──
    g6_errs = []
    if sh:
        evs = sh["events"]
        exp_cu = sum(int(e.get("pts_added") or 0) for e in evs if e.get("is_cu"))
        exp_opp = sum(int(e.get("pts_added") or 0) for e in evs if not e.get("is_cu"))
        if int(sh.get("final_cu_score") or 0) != exp_cu or int(sh.get("final_opp_score") or 0) != exp_opp:
            g6_errs.append(f"Final score {sh.get('final_cu_score')}-{sh.get('final_opp_score')} != PBP sum {exp_cu}-{exp_opp}")
        box_pts = 0
        box_ast = 0
        box_reb = 0
        for tbl in (sh.get("box_score_tables") or []):
            if not tbl or tbl[0][0] != "Player":
                continue
            for row in tbl[1:]:
                box_pts += int(row[1])
                box_reb += int(row[6])
                box_ast += int(row[7])
        pbp_pts = sum(int(e.get("pts_added") or 0) for e in evs if e.get("player") not in ("Pickup Crew", ""))
        pbp_ast = sum(
            1 for e in evs
            if e.get("assist_player") or ("AST" in (e.get("tags") or []) and not e.get("assist_player"))
        )
        pbp_reb = sum(1 for e in evs if "REB" in (e.get("tags") or []) and e.get("player") != "Pickup Crew")
        if box_pts != pbp_pts:
            g6_errs.append(f"Box PTS {box_pts} != PBP PTS {pbp_pts}")
        if box_ast != pbp_ast:
            g6_errs.append(f"Box AST {box_ast} != PBP AST {pbp_ast}")
        if box_reb != pbp_reb:
            g6_errs.append(f"Box REB {box_reb} != PBP REB {pbp_reb}")
    if g6_errs:
        failures.append(f"[Gate 6 Box Parity] {len(g6_errs)} error(s): " + "; ".join(g6_errs))
    else:
        print("PASS Gate 6: Summer Heat box_score_tables PTS/REB/AST & final score match PBP 100%")

    # ── Gate 7: Roster Hygiene ──
    g7_errs = []
    if "#20 Shane Hoffman (White Pinnie / Black Sleeves)" in roster:
        g7_errs.append("Duplicate '#20 Shane Hoffman (White Pinnie / Black Sleeves)' still present in roster")
    for uk in ("White Pinnie / Grey Sleeves (Nike Shorts)", "#23 White Tank (Top-Knot)", "Grey Warriors Tank (L-Leg Sleeve)"):
        if uk in roster and roster[uk].get("name_status") != "unknown":
            g7_errs.append(f"'{uk}' name_status is '{roster[uk].get('name_status')}' (expected 'unknown')")
        if uk in roster and "campbell-park" in (roster[uk].get("home_locations") or []):
            g7_errs.append(f"'{uk}' unexpectedly in campbell-park home_locations")
    expected_cp_regulars = {
        "Brian", "Coach Will", "Damien", "Donnie", "Graham", "Jacob", "Jeremy",
        "John", "Josh", "Kenny", "Kevin", "Pastor Will", "Rock", "Spider", "Timor", "Vacarl",
    }
    expected_cp_sometimes = {"#11 Hursh", "#30 Wes", "#7 Nick Switzer"}
    actual_cp_regulars = set()
    actual_cp_sometimes = set()
    for name, rec in roster.items():
        if not isinstance(rec, dict):
            continue
        if "campbell-park" in (rec.get("home_locations") or []):
            freq = (rec.get("court_frequency") or {}).get("campbell-park", "")
            if freq == "sometimes":
                actual_cp_sometimes.add(name)
            else:
                actual_cp_regulars.add(name)
    if actual_cp_regulars != expected_cp_regulars:
        g7_errs.append(
            f"Campbell Park regulars mismatch: missing={sorted(expected_cp_regulars - actual_cp_regulars)}, "
            f"extra={sorted(actual_cp_regulars - expected_cp_regulars)}"
        )
    if actual_cp_sometimes != expected_cp_sometimes:
        g7_errs.append(
            f"Campbell Park sometimes mismatch: missing={sorted(expected_cp_sometimes - actual_cp_sometimes)}, "
            f"extra={sorted(actual_cp_sometimes - expected_cp_sometimes)}"
        )
    if "#14 Paul" in roster:
        g7_errs.append("Legacy '#14 Paul' still present (should be unified under 'Paul Kim')")
    expected_ccc_players = {
        "#44 Christian Raslowsky", "#8 Eugene Kim", "Paul Kim", "#7 Nick Switzer",
        "#24 George", "Talha Khan", "Alexian Lin",
    }
    actual_ccc = {
        name for name, rec in roster.items()
        if isinstance(rec, dict) and "ccc-aux-gym" in (rec.get("home_locations") or [])
    }
    missing_ccc = expected_ccc_players - actual_ccc
    if missing_ccc:
        g7_errs.append(f"CCC Aux Gym missing confirmed players: {sorted(missing_ccc)}")
    expected_ccc_1113_players = {"#7 Nick Switzer", "Thomas", "Lefty John", "Josh", "Ty"}
    missing_ccc_1113 = expected_ccc_1113_players - actual_ccc
    if missing_ccc_1113:
        g7_errs.append(f"CCC Aux Gym missing 11-13 players in home_locations: {sorted(missing_ccc_1113)}")
    ccc_game = games.get("2024-11-22_CCC_Aux_Gym")
    ccc_roster = set(((ccc_game or {}).get("config") or {}).get("active_roster") or [])
    if not expected_ccc_players.issubset(ccc_roster):
        g7_errs.append(f"2024-11-22_CCC_Aux_Gym active_roster missing: {sorted(expected_ccc_players - ccc_roster)}")
    ccc_1113_game = games.get("2024-11-13_CCC_Hoops")
    ccc_1113_roster = set(((ccc_1113_game or {}).get("config") or {}).get("active_roster") or [])
    if not expected_ccc_1113_players.issubset(ccc_1113_roster):
        g7_errs.append(f"2024-11-13_CCC_Hoops active_roster missing: {sorted(expected_ccc_1113_players - ccc_1113_roster)}")
    # Close-basket PBP & non-stub checks for CCC Aux Gym sessions
    for slug_chk, forbid_bucket_prefix in (("2024-11-13_CCC_Hoops", True), ("2024-11-22_CCC_Aux_Gym", False)):
        g_chk = games.get(slug_chk) or {}
        evs_chk = g_chk.get("events") or []
        if len(evs_chk) < 25:
            g7_errs.append(f"{slug_chk}: expected >= 25 close-basket events, found {len(evs_chk)}")
        r_cnt = sum(1 for e in evs_chk if e.get("hoop_side") == "right")
        if r_cnt:
            g7_errs.append(f"{slug_chk}: found {r_cnt} right-hoop events (must be close basket only)")
        stub_cnt = sum(
            1 for e in evs_chk
            if "swish z=" in (e.get("desc") or "")
            or "clang z=" in (e.get("desc") or "")
            or (forbid_bucket_prefix and "Bucket at " in (e.get("desc") or ""))
        )
        if stub_cnt:
            g7_errs.append(f"{slug_chk}: found {stub_cnt} raw/generic description stubs")
    eug = roster.get("#8 Eugene Kim") or {}
    eug_hb_phys = str((eug.get("physical_attributes") or {}).get("height_build") or "")
    eug_hb_bio = str((eug.get("biometric_anchors") or {}).get("height_build") or "")
    if "6'3" not in eug_hb_phys or "6'3" not in eug_hb_bio or any(bad in (eug_hb_phys + " " + eug_hb_bio) for bad in ("5'11", "6'0")):
        g7_errs.append(f"#8 Eugene Kim height_build mismatch: phys='{eug_hb_phys}', bio='{eug_hb_bio}'")
    nck = roster.get("#7 Nick Switzer") or {}
    nck_phys = nck.get("physical_attributes") or {}
    nck_blob = json.dumps(nck).lower()
    if "5'9" not in str(nck_phys.get("height_build") or "") or "reddish" not in str(nck_phys.get("hair_face") or "").lower():
        g7_errs.append(f"#7 Nick Switzer physical_attributes mismatch: {nck_phys}")
    for forbidden_tok in ("slender", "top-knot", "top knot", "man-bun", "man bun"):
        if forbidden_tok in nck_blob:
            g7_errs.append(f"#7 Nick Switzer still contains forbidden trait '{forbidden_tok}'")
    if g7_errs:
        failures.append(f"[Gate 7 Roster Hygiene] {len(g7_errs)} error(s): " + "; ".join(g7_errs))
    else:
        print("PASS Gate 7: Roster hygiene & CCC close-basket quality verified (CP + CCC 11-13/11-22, 0 duplicates)")

    # ── Gate 8: Syntax Checks & Ephemeral Local API Contract Smoke Tests ──
    g8_errs = []
    py_files = [
        "server.py",
        "pickup_hub.py",
        "sports_triage_scorer.py",
        "ingest_cpsn_youtube.py",
        "run_cpsn_pickup_cv_pipeline.py",
        "reid_pickup_video_gemini.py",
        os.path.join("pbp_v2", "highlight_splash_refiner.py"),
        "audit_cpsn_platform.py",
    ]
    for pf in py_files:
        try:
            py_compile.compile(os.path.join(ROOT_DIR, pf), doraise=True)
        except py_compile.PyCompileError as exc:
            g8_errs.append(f"py_compile {pf}: {exc}")

    node_bin = shutil.which("node")
    if node_bin:
        for js_rel in ("pickup_hub_ui.js", "d1_graph_lab_ui.js"):
            p = subprocess.run([node_bin, "--check", os.path.join(ROOT_DIR, js_rel)], capture_output=True, text=True)
            if p.returncode != 0:
                g8_errs.append(f"node --check {js_rel} failed: {p.stderr.strip()}")

    # Ephemeral local server smoke tests (bypass Windows proxy; clean up in finally)
    prev_cwd = os.getcwd()
    httpd = None
    srv_thread = None
    try:
        os.chdir(ROOT_DIR)
        if ROOT_DIR not in sys.path:
            sys.path.insert(0, ROOT_DIR)
        import server as app_server
        import pickup_hub

        # Exercise reconcile_orphaned_media safely inside a temporary directory
        tmp_media_dir = tempfile.mkdtemp(prefix="cpsn_audit_media_")
        tmp_sess_file = os.path.join(tmp_media_dir, "sessions.json")
        orig_media_dir = pickup_hub.PICKUP_MEDIA_DIR
        orig_sess_file = pickup_hub.PICKUP_SESSIONS_FILE
        try:
            test_sess_dir = os.path.join(tmp_media_dir, "campbell-park", "2024-09-25_campbell-park_test")
            os.makedirs(test_sess_dir, exist_ok=True)
            with open(os.path.join(test_sess_dir, "01_PXL_20240925_194101185.mp4"), "wb") as tf:
                tf.write(b"\x00\x00\x00\x18ftypmp42")
            with open(os.path.join(test_sess_dir, "01_thumb.jpg"), "wb") as tf:
                tf.write(b"\xff\xd8\xff\xd9")
            pickup_hub.PICKUP_MEDIA_DIR = tmp_media_dir
            pickup_hub.PICKUP_SESSIONS_FILE = tmp_sess_file
            rec_res = pickup_hub.reconcile_orphaned_media(deep_score=False)
            if rec_res.get("recovered_clips") != 1:
                g8_errs.append(f"reconcile_orphaned_media unit test expected 1 clip, got {rec_res}")
            rec_sessions = json.load(open(tmp_sess_file, "r", encoding="utf-8"))
            m_it = rec_sessions["2024-09-25_campbell-park_test"]["media_items"][0]
            if not str(m_it.get("create_time", "")).startswith("2024-09-25T19:41:01Z") or not m_it.get("thumb_url"):
                g8_errs.append(f"reconcile_orphaned_media parsed unexpected metadata: {m_it}")
        finally:
            pickup_hub.PICKUP_MEDIA_DIR = orig_media_dir
            pickup_hub.PICKUP_SESSIONS_FILE = orig_sess_file
            shutil.rmtree(tmp_media_dir, ignore_errors=True)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app_server.RangeAndFeedbackHandler)
        port = httpd.server_address[1]
        srv_thread = Thread(target=httpd.serve_forever, daemon=True)
        srv_thread.start()

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"

        for ep in (
            "/api/pickup/locations",
            "/api/pickup/sessions?location=campbell-park",
            "/api/pickup/players?location=campbell-park",
            "/api/pickup/players?location=ccc-aux-gym",
            "/api/pickup/reid_gallery?location=ccc-aux-gym&session_id=2024-11-22_CCC_Aux_Gym",
            "/api/pickup/decade_audit",
            "/api/pickup/reconcile_status",
            "/api/majestic?game=2025-06-01_CP_Summer_Heat",
            "/api/d1_graph_lab",
        ):
            with opener.open(base + ep, timeout=10) as resp:
                if resp.status != 200:
                    g8_errs.append(f"GET {ep} returned {resp.status}")
                payload = json.loads(resp.read().decode("utf-8"))
                if ep.startswith("/api/pickup/players?location=campbell-park"):
                    names = {p.get("name") for p in (payload.get("players") or [])}
                    if "#20 Shane Hoffman (White Pinnie / Black Sleeves)" in names or "White Pinnie / Grey Sleeves (Nike Shorts)" in names:
                        g8_errs.append(f"GET {ep} leaked sanitized/non-CP players")
                elif ep.startswith("/api/pickup/reid_gallery"):
                    gp = payload.get("players") or []
                    if len(gp) < 7 or not payload.get("vlm_prompt_block"):
                        g8_errs.append(f"reid_gallery incomplete: {len(gp)} players")
                    for item in gp:
                        if not item.get("short_visual_clue"):
                            g8_errs.append(f"reid_gallery missing short_visual_clue for {item.get('display_name')}")

        # Verify pickup feedback allow-list helper & live POST /api/pickup/reconcile_media
        if not app_server._is_pickup_feedback_target("2025-06-01_CP_Summer_Heat"):
            g8_errs.append("_is_pickup_feedback_target returned False for 2025-06-01_CP_Summer_Heat")
        if app_server._is_pickup_feedback_target("2026-10-18_CU_vs_HalalHoopers_G1"):
            g8_errs.append("_is_pickup_feedback_target returned True for league game")

        req = urllib.request.Request(
            base + "/api/pickup/reconcile_media",
            data=json.dumps({"deep_score": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=5) as rresp:
            rpayload = json.loads(rresp.read().decode("utf-8"))
            if rresp.status != 200 or not rpayload.get("ok"):
                g8_errs.append(f"POST /api/pickup/reconcile_media failed: {rpayload}")
    except Exception as exc:
        g8_errs.append(f"Local API smoke test exception: {exc}")
    finally:
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
        os.chdir(prev_cwd)

    if g8_errs:
        failures.append(f"[Gate 8 Syntax & API Contract] {len(g8_errs)} error(s): " + "; ".join(g8_errs))
    else:
        print("PASS Gate 8: py_compile, node --check, reconcile unit test & local HTTP API contract tests passed")

    print("-" * 72)
    if failures:
        print("AUDIT FAILED:")
        for fl in failures:
            print(" -", fl)
        return 1
    print("ALL 8 AUDIT GATES PASSED (100%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_audit())

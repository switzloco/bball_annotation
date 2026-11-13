#!/usr/bin/env python3
"""
ingest_all_cu_seasons.py — Historical Franchise & YouTube Discovery Pipeline
for Campbell United / Campbell Divided across all 13 Majestic Hoops seasons
(Summer 2024 through Holiday 2026).

Deliverables produced:
  1. data/cu_raw_seasons/teams/tid_{tid}.json       (all 13 season team bootstrap JSONs)
  2. data/cu_raw_seasons/games/game_{gid}.json      (all 96 finished full game JSONs)
  3. data/cu_raw_seasons/recleague/*.json           (cached RecLeague wall-clock PBP JSONs)
  4. data/cu_raw_seasons/upcoming_games.json        (upcoming scheduled games metadata)
  5. data/cu_raw_seasons/seasons_meta.json          (Majestic /api/games/seasons list)
  6. data/cu_raw_seasons/yt_raw/*.json              (@majestichoops + Eugene channel playlists)
  7. data/cu_youtube_manifest.json                  (complete YouTube -> Majestic game_id manifest)
  8. data/cu_games_catalog.json                     (chronological 96 finished + 2 upcoming catalog)
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.stdout.reconfigure(encoding="utf-8")

BASE_API = "https://mh.majesticstats.com"
PT_TZ = ZoneInfo("America/Los_Angeles")
MAIN_REPO_FALLBACK = r"c:\dev\bball_annotation"

# Canonical 13 Campbell United / Campbell Divided franchise seasons in chronological order
FRANCHISE_SEASONS = [
    {"season_idx": 1, "season": "Summer 2024", "short": "Summer '24", "tid": 291},
    {"season_idx": 2, "season": "Fall 2024", "short": "Fall '24", "tid": 559},
    {"season_idx": 3, "season": "Holiday 2024", "short": "Holiday '24", "tid": 532},
    {"season_idx": 4, "season": "Winter 2025", "short": "Winter '25", "tid": 510},
    {"season_idx": 5, "season": "Spring 2025", "short": "Spring '25", "tid": 478},
    {"season_idx": 6, "season": "Summer 2025", "short": "Summer '25", "tid": 442},
    {"season_idx": 7, "season": "Fall 2025", "short": "Fall '25", "tid": 409},
    {"season_idx": 8, "season": "Holiday 2025", "short": "Holiday '25", "tid": 375},
    {"season_idx": 9, "season": "Winter 2026", "short": "Winter '26", "tid": 13},
    {"season_idx": 10, "season": "Spring 2026", "short": "Spring '26", "tid": 58},
    {"season_idx": 11, "season": "Summer 2026", "short": "Summer '26", "tid": 1539},
    {"season_idx": 12, "season": "Fall 2026", "short": "Fall '26", "tid": 1767},
    {"season_idx": 13, "season": "Holiday 2026", "short": "Holiday '26", "tid": 2348},
]

# @majestichoops opponent abbreviation dictionary -> canonical substring matchers (lowercase)
MH_OPP_ABBREVS = {
    "HH": ["halal hoopers"],
    "MIS": ["misfits"],
    "MIS2": ["misfits 2", "misfits"],
    "LT": ["latto talent"],
    "RIC": ["ricecookers", "rice cookers"],
    "SEL": ["selfless"],
    "CW": ["cone work"],
    "MAM": ["mamba's marksmen", "mambas marksmen"],
    "BRK": ["berksan"],
    "CAL": ["calabreezees", "calabreezes", "calabrezees"],
    "MUS": ["mustangs"],
    "SS": ["super strokers"],
    "SB": ["sapa boys", "summer bootcamp"],
    "HM": ["hoop ministry"],
    "TMT": ["tmt"],
    "SVKB": ["svkb"],
    "7T": ["treez", "7 trees"],
    "PIM": ["pimps down"],
    "EAG": ["eagles"],
    "YAY": ["yay area's finest (justus)", "yay area's finest", "yay areas finest"],
    "YAR": ["yay area's finest (rich)", "yay area's finest"],
    "C7": ["crew 7"],
    "RM": ["red morton"],
    "BTA": ["bta university"],
    "OOS": ["out of shape"],
    "FLT": ["fleetwork"],
    "SOL": ["soldiers"],
    "RD": ["red dot"],
    "UNT": ["untouchaballs"],
    "BBZ": ["bay breeze"],
    "BAS": ["bay area snipers"],
    "WP": ["san jose wolfpack", "wolfpack"],
    "NLU": ["not like us"],
    "NFZ": ["no fly zone"],
    "GTBB": ["gtbb"],
    "IOB": ["it's our ball ain't it"],
}


def fetch_json(path: str, timeout: int = 25) -> object:
    url = BASE_API + path
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (CU-Archivist/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def clean_opp_for_slug(opp_name: str) -> str:
    s = opp_name.strip()
    # Clean parenthetical suffixes cleanly, e.g. "Yay Area's Finest (Justus)" -> "YayAreasFinestJustus"
    s = re.sub(r"['’`.,]", "", s)
    s = re.sub(r"[^A-Za-z0-9]+", " ", s).strip()
    return "".join(w[0].upper() + w[1:] for w in s.split() if w)


def utc_to_pt(iso_str: str) -> datetime:
    return datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(PT_TZ)


def parse_clk_nonzero(clk: object) -> bool:
    if clk is None:
        return False
    s = str(clk).strip()
    if not s or ":" not in s:
        return False
    parts = s.split(":")
    try:
        return (int(parts[0]) * 60 + float(parts[1])) > 0.0
    except Exception:
        return False


def scrape_youtube_channel(url: str, max_items: int = 1500) -> list[dict]:
    entries: list[dict] = []
    batch = 1000
    start = 1
    while start <= max_items:
        end = min(max_items, start + batch - 1)
        cmd = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--flat-playlist",
            "--dump-single-json",
            "--playlist-start",
            str(start),
            "--playlist-end",
            str(end),
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not proc.stdout.strip():
            break
        data = json.loads(proc.stdout)
        chunk = data.get("entries", [])
        if not chunk:
            break
        entries.extend(chunk)
        if len(chunk) < (end - start + 1):
            break
        start += batch
    return entries


def parse_eugene_video(entry: dict) -> dict | None:
    title = (entry.get("title") or "").strip()
    tl = title.lower()
    if "campbell" not in tl:
        return None
    team_tag = "Campbell Divided" if "divided" in tl else "Campbell United"
    # Extract opponent and date from e.g.:
    #   "Campbell United vs Treez - 26 Oct 2024"
    #   "Sapa Boys vs Campbell United - 23 Aug 2026"
    #   "Campbell United vs Latto Talent - 01 Mar 2026 [Championship]"
    clean_t = re.sub(r"\[.*?\]|\(.*?\)", "", title).strip()
    m = re.match(r"^(?P<t1>.+?)\s+vs\.?\s+(?P<t2>.+?)\s*-\s*(?P<dt>\d{1,2}\s+[A-Za-z]+\s+\d{4})\s*$", clean_t, re.I)
    opp_raw = ""
    dt_iso = None
    if m:
        t1, t2, dt_str = m.group("t1").strip(), m.group("t2").strip(), m.group("dt").strip()
        opp_raw = t2 if "campbell" in t1.lower() else t1
        dt_norm = re.sub(r"\bSept\b", "Sep", dt_str, flags=re.I)
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                dt_iso = datetime.strptime(dt_norm, fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                pass
    return {
        "yt_id": entry.get("id"),
        "channel": "eugene",
        "channel_url": "https://www.youtube.com/channel/UCI8v9R91lAVPvl4eWEQHksw",
        "title": title,
        "duration_sec": entry.get("duration"),
        "team_name_in_title": team_tag,
        "opp_in_title": opp_raw,
        "parsed_date": dt_iso,
        "is_playoff_tag": bool(re.search(r"playoff|champ|semi|final", title, re.I)),
    }


def parse_mh_video(entry: dict) -> dict | None:
    title = (entry.get("title") or "").strip()
    # Normalize curly apostrophes
    norm = title.replace("’", "'").replace("‘", "'")
    if not re.search(r"\b(CU|CD)\b", norm):
        return None

    # Check if multi-game stream (comma-separated matchups before Week/Season)
    # e.g. "SLD v. EX3, RIC v. CU, LT v. MIS Week 6 Spring '26"
    # or "MIS v. CU, YAY v. YAY, Week 1 Winter '26"
    matchup_pairs = re.findall(r"([A-Za-z0-9]+)\s+v\.?\s+([A-Za-z0-9]+)", norm)
    cu_pair = None
    game_idx_in_stream = 1
    for idx, (a, b) in enumerate(matchup_pairs, start=1):
        if a.upper() in ("CU", "CD"):
            cu_pair = (a.upper(), b.upper())
            game_idx_in_stream = idx
            break
        if b.upper() in ("CU", "CD"):
            cu_pair = (b.upper(), a.upper())
            game_idx_in_stream = idx
            break
    if not cu_pair:
        return None

    cu_code, opp_code = cu_pair
    is_multigame = len(matchup_pairs) > 1

    # Season parsing
    season_full = None
    sm = re.search(r"(Summer|Fall|Holiday|Winter|Spring)\s+'?(\d{2,4})", norm, re.I)
    if sm:
        yr = sm.group(2)
        yr_full = f"20{yr}" if len(yr) == 2 else yr
        season_full = f"{sm.group(1).capitalize()} {yr_full}"
    elif "12/8/2024" in norm or ("GTBB" in norm and "Championship" in norm):
        season_full = "Holiday 2024"

    # Explicit date if present (e.g. 12/8/2024)
    explicit_date = None
    dm = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", norm)
    if dm:
        explicit_date = f"{int(dm.group(3)):04d}-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}"

    # Week number if present
    wm = re.search(r"Week\s+(\d+(?:\.\d+)?)", norm, re.I)
    week_num = float(wm.group(1)) if wm else None

    # Half / part indicator
    part = None
    if re.search(r"\b(1st\s+Half|pt\.?\s*1|Part\s*1)\b", norm, re.I):
        part = 1
    elif re.search(r"\b(2nd\s+Half|pt\.?\s*2|Part\s*2)\b", norm, re.I):
        part = 2

    is_chip = bool(re.search(r"\b(Championship|Chip)\b", norm, re.I))
    is_semi = bool(re.search(r"\b(Semis?|Semi-final)\b", norm, re.I))
    is_thurs = bool(re.search(r"\bTh\.?\b", norm))

    return {
        "yt_id": entry.get("id"),
        "channel": "majestichoops",
        "channel_url": "https://www.youtube.com/@majestichoops",
        "title": title,
        "duration_sec": entry.get("duration"),
        "cu_code": cu_code,
        "opp_code": opp_code,
        "season": season_full,
        "week_num": week_num,
        "explicit_date": explicit_date,
        "part": part,
        "is_multigame_stream": is_multigame,
        "game_index_in_stream": game_idx_in_stream if is_multigame else 1,
        "total_games_in_stream": len(matchup_pairs),
        "is_championship": is_chip,
        "is_semifinal": is_semi,
        "is_thursday": is_thurs,
    }


def opp_matches_abbrev(opp_team_name: str, opp_code: str) -> bool:
    ol = opp_team_name.lower().strip()
    targets = MH_OPP_ABBREVS.get(opp_code.upper(), [])
    for t in targets:
        if t == ol or t in ol:
            # Disambiguate YAY (Justus) vs YAR (Rich) in Winter 2026
            if opp_code.upper() == "YAR" and "justus" in ol:
                return False
            if opp_code.upper() == "YAY" and "rich" in ol:
                return False
            return True
    return False


def norm_words(s: str) -> str:
    s = s.lower()
    s = s.replace("calabreezes", "calabreezees").replace("calabrezees", "calabreezees")
    s = s.replace("rice cookers", "ricecookers")
    s = s.replace("yay areas finest", "yay area's finest")
    return re.sub(r"[^a-z0-9]+", "", s)


def find_local_mp4(slug: str, existing_cfg: dict | None) -> str | None:
    candidates = []
    if existing_cfg and existing_cfg.get("video_path"):
        vp = existing_cfg["video_path"]
        rel = vp.replace("c:\\dev\\bball_annotation\\", "").replace("C:\\dev\\bball_annotation\\", "").replace("\\", "/")
        candidates.append(rel)
    candidates.extend([
        f"majestic_oct2026/{slug}.mp4",
        f"majestic_games/{slug}.mp4",
    ])
    for rel in candidates:
        if os.path.exists(rel) or os.path.exists(os.path.join(MAIN_REPO_FALLBACK, rel)):
            return rel
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest all 13 Campbell United seasons & YouTube manifest")
    parser.add_argument("--refresh-api", action="store_true", help="Force re-download from MajesticStats API")
    parser.add_argument("--refresh-yt", action="store_true", help="Force re-scrape YouTube playlists with yt-dlp")
    args = parser.parse_args()

    raw_root = "data/cu_raw_seasons"
    teams_dir = os.path.join(raw_root, "teams")
    games_dir = os.path.join(raw_root, "games")
    recleague_dir = os.path.join(raw_root, "recleague")
    yt_raw_dir = os.path.join(raw_root, "yt_raw")
    for d in (teams_dir, games_dir, recleague_dir, yt_raw_dir):
        os.makedirs(d, exist_ok=True)

    # 1. Seasons metadata & search verification
    seasons_meta_path = os.path.join(raw_root, "seasons_meta.json")
    if args.refresh_api or not os.path.exists(seasons_meta_path):
        seasons_meta = fetch_json("/api/games/seasons")
        with open(seasons_meta_path, "w", encoding="utf-8") as f:
            json.dump(seasons_meta, f, indent=2)
    else:
        with open(seasons_meta_path, "r", encoding="utf-8") as f:
            seasons_meta = json.load(f)

    # 2. Fetch all 13 season team bootstrap JSONs
    finished_stubs: list[tuple[dict, dict, dict]] = []
    seen_finished_gids: set[int] = set()

    for s_info in FRANCHISE_SEASONS:
        tid = s_info["tid"]
        t_path = os.path.join(teams_dir, f"tid_{tid}.json")
        if args.refresh_api or not os.path.exists(t_path):
            tdata = fetch_json(f"/api/teams/{tid}?bootstrap=1")
            with open(t_path, "w", encoding="utf-8") as f:
                json.dump(tdata, f, indent=2)
        else:
            with open(t_path, "r", encoding="utf-8") as f:
                tdata = json.load(f)

        team_obj = tdata.get("team", {})
        for g in tdata.get("games", []):
            gid = int(g["id"])
            st = g.get("status")
            hs, as_ = g.get("home_score"), g.get("away_score")
            if st == "final" or (hs is not None and as_ is not None and (int(hs or 0) > 0 or int(as_ or 0) > 0)):
                if gid not in seen_finished_gids:
                    seen_finished_gids.add(gid)
                    finished_stubs.append((s_info, team_obj, g))

    # 3. Check /api/games?season=... across active/all seasons for upcoming or extra playoff games
    upcoming_path = os.path.join(raw_root, "upcoming_games.json")
    if args.refresh_api or not os.path.exists(upcoming_path):
        upcoming_list = []
        for s_info in FRANCHISE_SEASONS:
            sname = s_info["season"]
            qs = urllib.parse.urlencode({"season": sname, "type": "all"})
            s_games = fetch_json(f"/api/games?{qs}")
            if isinstance(s_games, dict):
                s_games = s_games.get("games", [])
            for g in s_games:
                ht = str(g.get("home_team") or "")
                at = str(g.get("away_team") or "")
                if g.get("home_team_id") == s_info["tid"] or g.get("away_team_id") == s_info["tid"] or "campbell" in ht.lower() or "campbell" in at.lower():
                    gid = int(g["id"])
                    if gid not in seen_finished_gids:
                        if g.get("status") == "final" and (int(g.get("home_score") or 0) > 0 or int(g.get("away_score") or 0) > 0):
                            seen_finished_gids.add(gid)
                            with open(os.path.join(teams_dir, f"tid_{s_info['tid']}.json"), "r", encoding="utf-8") as tf:
                                tobj = json.load(tf).get("team", {})
                            finished_stubs.append((s_info, tobj, g))
                        else:
                            upcoming_list.append({"season_idx": s_info["season_idx"], "tid": s_info["tid"], "game": g})
        upcoming_list.sort(key=lambda x: x["game"].get("scheduled_at") or "")
        with open(upcoming_path, "w", encoding="utf-8") as f:
            json.dump(upcoming_list, f, indent=2)
    else:
        with open(upcoming_path, "r", encoding="utf-8") as f:
            upcoming_list = json.load(f)

    # 4. Download / verify all finished /api/games/{gid}/full JSONs
    def ensure_full_game(gid: int) -> tuple[int, dict]:
        gpath = os.path.join(games_dir, f"game_{gid}.json")
        if not args.refresh_api and os.path.exists(gpath) and os.path.getsize(gpath) > 200:
            with open(gpath, "r", encoding="utf-8") as f:
                return gid, json.load(f)
        gdata = fetch_json(f"/api/games/{gid}/full")
        with open(gpath, "w", encoding="utf-8") as f:
            json.dump(gdata, f, indent=2)
        return gid, gdata

    with ThreadPoolExecutor(max_workers=8) as pool:
        fetched_pairs = list(pool.map(ensure_full_game, sorted(seen_finished_gids)))
    full_games_by_id: dict[int, dict] = dict(fetched_pairs)

    # Verify zero missing boxscores
    missing_boxscores = [gid for gid, gd in full_games_by_id.items() if not gd.get("boxscore")]
    if missing_boxscores:
        raise RuntimeError(f"CRITICAL: Games with empty boxscores detected: {missing_boxscores}")

    # 5. Discover & cache existing RecLeague wall-clock PBP JSONs + existing bundle slugs
    recleague_by_date_opp: dict[tuple[str, str], dict] = {}
    for rf in sorted(glob.glob("majestic_games/*_recleague.json")):
        with open(rf, "r", encoding="utf-8") as f:
            rdata = json.load(f)
        slug_r = rdata.get("slug", os.path.basename(rf).replace("_recleague.json", ""))
        date_r = slug_r[:10]
        # Copy into data/cu_raw_seasons/recleague/ for clean archival ownership
        dst_rf = os.path.join(recleague_dir, os.path.basename(rf))
        if os.path.abspath(rf) != os.path.abspath(dst_rf):
            shutil.copyfile(rf, dst_rf)
        rdata["_repo_path"] = rf.replace("\\", "/")
        rdata["_cached_path"] = dst_rf.replace("\\", "/")
        recleague_by_date_opp[(date_r, slug_r.lower())] = rdata

    bundle_path = "majestic_games_bundle.json"
    existing_bundle_by_date_opp: list[tuple[str, str, dict]] = []
    if os.path.exists(bundle_path):
        with open(bundle_path, "r", encoding="utf-8") as f:
            bundle_data = json.load(f)
        for b_slug, b_val in bundle_data.items():
            if not isinstance(b_val, dict) or "config" not in b_val:
                continue
            cfg = b_val["config"]
            if "_CU_vs_" in b_slug or "campbell" in str(cfg.get("cu_team_name", "")).lower():
                existing_bundle_by_date_opp.append((b_slug[:10], b_slug, cfg))

    # 6. Scrape / load YouTube channels (@majestichoops + Eugene)
    mh_raw_path = os.path.join(yt_raw_dir, "mh_videos.json")
    eug_raw_path = os.path.join(yt_raw_dir, "eugene_videos.json")

    if args.refresh_yt or not os.path.exists(mh_raw_path):
        mh_entries = scrape_youtube_channel("https://www.youtube.com/@majestichoops/videos", max_items=1500)
        with open(mh_raw_path, "w", encoding="utf-8") as f:
            json.dump(mh_entries, f, indent=2)
    else:
        with open(mh_raw_path, "r", encoding="utf-8") as f:
            mh_entries = json.load(f)

    if args.refresh_yt or not os.path.exists(eug_raw_path):
        eug_entries = scrape_youtube_channel("https://www.youtube.com/channel/UCI8v9R91lAVPvl4eWEQHksw/videos", max_items=500)
        with open(eug_raw_path, "w", encoding="utf-8") as f:
            json.dump(eug_entries, f, indent=2)
    else:
        with open(eug_raw_path, "r", encoding="utf-8") as f:
            eug_entries = json.load(f)

    parsed_mh = [x for x in (parse_mh_video(e) for e in mh_entries) if x is not None]
    parsed_eug = [x for x in (parse_eugene_video(e) for e in eug_entries) if x is not None]

    # 7. Build canonical chronological list of finished games
    finished_stubs.sort(key=lambda item: item[2].get("scheduled_at") or "")

    catalog_games: list[dict] = []
    games_by_season: dict[str, list[dict]] = defaultdict(list)

    for s_info, team_obj, stub in finished_stubs:
        gid = int(stub["id"])
        gfull = full_games_by_id[gid]
        gi = gfull["game"]
        tid = s_info["tid"]
        team_name = team_obj.get("name") or ("Campbell Divided" if tid == 478 else "Campbell United")
        division = gi.get("division") or team_obj.get("division") or ""

        sched_utc = gi.get("scheduled_at") or stub.get("scheduled_at")
        dt_pt = utc_to_pt(sched_utc)
        local_date = dt_pt.strftime("%Y-%m-%d")
        local_time_str = dt_pt.strftime("%I:%M %p")

        is_home = int(gi["home_team_id"]) == tid
        cu_score = int(gi["home_score"] if is_home else gi["away_score"])
        opp_score = int(gi["away_score"] if is_home else gi["home_score"])
        opp_team_name = str(gi["away_team"] if is_home else gi["home_team"]).strip()
        opp_team_id = int(gi["away_team_id"] if is_home else gi["home_team_id"])
        won = cu_score > opp_score

        # Check existing bundle match first so canonical slug preserves gold bundle keys
        existing_bundle_slug = None
        existing_cfg = None
        for b_date, b_slug, b_cfg in existing_bundle_by_date_opp:
            if b_date == local_date and norm_words(str(b_cfg.get("opp_team_name", ""))) in norm_words(opp_team_name) or (
                b_date == local_date and norm_words(opp_team_name) in norm_words(str(b_cfg.get("opp_team_name", "")))
            ):
                existing_bundle_slug = b_slug
                existing_cfg = b_cfg
                break

        # Check RecLeague wall-clock PBP JSON match
        recleague_obj = None
        for (r_date, r_slug_low), rdata in recleague_by_date_opp.items():
            if r_date == local_date:
                opp_clean_low = clean_opp_for_slug(opp_team_name).lower()
                if opp_clean_low[:5] in r_slug_low:
                    recleague_obj = rdata
                    break

        prefix = "CD" if team_name == "Campbell Divided" else "CU"
        if existing_bundle_slug:
            slug = existing_bundle_slug
        elif recleague_obj and recleague_obj.get("slug"):
            slug = recleague_obj["slug"]
        else:
            slug = f"{local_date}_{prefix}_vs_{clean_opp_for_slug(opp_team_name)}"

        # Statlog & boxscore inspection for PBP Regime classification
        raw_statlog = gfull.get("statlog", [])
        valid_logs = [r for r in raw_statlog if r.get("period") is not None]
        null_period_count = len(raw_statlog) - len(valid_logs)
        nonzero_clock_count = sum(1 for r in valid_logs if parse_clk_nonzero(r.get("clock")))

        active_bx = [b for b in gfull.get("boxscore", []) if not b.get("dnp")]
        logged_misses_bx = sum(max(0, int(b.get("fga") or 0) - int(b.get("fgm") or 0)) for b in active_bx)
        logged_misses_sl = sum(1 for r in valid_logs if r.get("stat_type") == "shot" and r.get("made") is False)
        logged_misses_count = max(logged_misses_bx, logged_misses_sl)

        if logged_misses_count > 0 and nonzero_clock_count > 0:
            pbp_regime = "REGIME_A_PARTIAL_FG"
        elif nonzero_clock_count > 0:
            pbp_regime = "REGIME_B_LIVE_MAKES_ONLY"
        elif recleague_obj is not None:
            pbp_regime = "REGIME_C_RECLEAGUE_WALLCLOCK"
        else:
            pbp_regime = "REGIME_D_ZERO_CLOCK_PAPER"

        entry = {
            "game_id": gid,
            "slug": slug,
            "status": "final",
            "season": s_info["season"],
            "season_short": s_info["short"],
            "season_idx": s_info["season_idx"],
            "team_id": tid,
            "team_name": team_name,
            "division": division,
            "date": local_date,
            "scheduled_at_utc": sched_utc,
            "tipoff_pt": local_time_str,
            "venue": gi.get("venue"),
            "is_home": is_home,
            "opp_team_id": opp_team_id,
            "opp_team_name": opp_team_name,
            "cu_score": cu_score,
            "opp_score": opp_score,
            "won": won,
            "pbp_regime": pbp_regime,
            "statlog_count": len(valid_logs),
            "null_period_dnp_count": null_period_count,
            "nonzero_clock_count": nonzero_clock_count,
            "logged_misses_count": logged_misses_count,
            "recleague_json_path": recleague_obj["_repo_path"] if recleague_obj else None,
            "recleague_cached_path": recleague_obj["_cached_path"] if recleague_obj else None,
            "recleague_pbp_count": recleague_obj.get("pbp_count") if recleague_obj else None,
            "raw_game_json_path": f"data/cu_raw_seasons/games/game_{gid}.json",
            "existing_bundle_slug": existing_bundle_slug,
            "local_mp4_path": find_local_mp4(slug, existing_cfg),
            "gcs_video_url": existing_cfg.get("video_url") if existing_cfg else None,
            "_existing_yt_id": (
                (existing_cfg.get("yt_id") if existing_cfg else None)
                or (recleague_obj.get("yt_id") if recleague_obj else None)
            ),
        }
        catalog_games.append(entry)
        games_by_season[s_info["season"]].append(entry)

    # Assign season_game_num (1..N) inside each season
    for sname, sgames in games_by_season.items():
        for idx, g in enumerate(sgames, start=1):
            g["season_game_num"] = idx

    # 8. Match YouTube videos from BOTH channels to exact Majestic game_ids
    mh_matches_by_gid: dict[int, list[dict]] = defaultdict(list)
    unmatched_mh: list[dict] = []

    for mv in parsed_mh:
        sname = mv["season"]
        candidates = [
            g for g in games_by_season.get(sname or "", [])
            if opp_matches_abbrev(g["opp_team_name"], mv["opp_code"])
        ]
        chosen = None
        if len(candidates) == 1:
            chosen = candidates[0]
        elif len(candidates) > 1:
            # Disambiguate repeated seasonal opponents cleanly by explicit date, playoff/chip, Thursday, or week order!
            if mv["explicit_date"]:
                exact = [c for c in candidates if c["date"] == mv["explicit_date"]]
                if exact:
                    chosen = exact[0]
            if not chosen and mv["is_championship"]:
                chosen = candidates[-1]
            if not chosen and mv["is_semifinal"]:
                chosen = candidates[-1]
            if not chosen and mv["is_thursday"]:
                thurs = [
                    c for c in candidates
                    if datetime.strptime(c["date"], "%Y-%m-%d").weekday() == 3
                ]
                if thurs:
                    chosen = thurs[0]
            if not chosen and mv["week_num"] is not None:
                # Compare week_num against season_game_num or chronological rank among same-opponent matchups
                season_total_games = len(games_by_season[sname])
                # Map week_num to closest season_game_num (accounting for occasional bye weeks where week_num >= season_game_num)
                best = min(
                    candidates,
                    key=lambda c: (
                        abs(c["season_game_num"] - mv["week_num"])
                        + (0.0 if mv["week_num"] >= c["season_game_num"] else 1.5)
                    ),
                )
                chosen = best
            if not chosen:
                chosen = candidates[0]

        if chosen is not None:
            mh_matches_by_gid[chosen["game_id"]].append(mv)
        else:
            unmatched_mh.append({
                **mv,
                "reason": (
                    "2025-06-29 Week 4 Summer '25 forfeit-fill exhibition vs It's Our Ball Ain't It (not in official MajesticStats standings)"
                    if mv["opp_code"] == "IOB"
                    else "No matching MajesticStats game found"
                ),
            })

    eug_matches_by_gid: dict[int, list[dict]] = defaultdict(list)
    unmatched_eug: list[dict] = []

    for ev in parsed_eug:
        if not ev["parsed_date"]:
            unmatched_eug.append({**ev, "reason": "No date in title"})
            continue
        ev_dt = datetime.strptime(ev["parsed_date"], "%Y-%m-%d").date()
        ev_opp_norm = norm_words(ev["opp_in_title"])
        best_g = None
        for g in catalog_games:
            g_dt = datetime.strptime(g["date"], "%Y-%m-%d").date()
            if abs((g_dt - ev_dt).days) <= 1:
                g_opp_norm = norm_words(g["opp_team_name"])
                if ev_opp_norm in g_opp_norm or g_opp_norm in ev_opp_norm:
                    best_g = g
                    break
        if best_g is not None:
            eug_matches_by_gid[best_g["game_id"]].append(ev)
        else:
            unmatched_eug.append({
                **ev,
                "reason": (
                    "2025-06-29 Week 4 Summer '25 forfeit-fill exhibition vs It's Our Ball Ain't It (not in official MajesticStats standings)"
                    if "ourball" in ev_opp_norm
                    else "No matching MajesticStats game within +-1 day"
                ),
            })

    # 9. Consolidate primary yt_id, yt_part2_id, is_multigame_stream, and dual-channel manifest per game
    matched_manifest: dict[str, dict] = {}
    games_with_yt = 0
    games_with_mh_yt = 0
    games_with_eug_yt = 0
    games_with_both_yt = 0

    for g in catalog_games:
        gid = g["game_id"]
        mh_list = mh_matches_by_gid.get(gid, [])
        eug_list = eug_matches_by_gid.get(gid, [])

        # Deduplicate exact re-uploads on @majestichoops while separating Part 1 and Part 2
        mh_part1 = None
        mh_part2 = None
        mh_duplicates: list[str] = []

        if mh_list:
            # Sort so Part 1 comes before Part 2, and earlier index (more recent upload) comes first
            p1_cands = [m for m in mh_list if m["part"] in (None, 1)]
            p2_cands = [m for m in mh_list if m["part"] == 2]
            # Special case: Fall '25 Week 5 vs SB had "pt.1" (2883s) and untagged 2nd part (808s)
            if any(m["part"] == 1 for m in mh_list) and not p2_cands and len(mh_list) >= 2:
                p1_cands = [m for m in mh_list if m["part"] == 1]
                p2_cands = [m for m in mh_list if m["part"] is None]

            if p1_cands:
                mh_part1 = p1_cands[0]
                for extra in p1_cands[1:]:
                    mh_duplicates.append(extra["yt_id"])
            if p2_cands:
                mh_part2 = p2_cands[0]
                for extra in p2_cands[1:]:
                    mh_duplicates.append(extra["yt_id"])

        eug_primary = eug_list[0] if eug_list else None

        # Infer playoff round metadata from YouTube titles when Majestic API leaves game_type="regular"
        playoff_round = None
        if (mh_part1 and mh_part1["is_championship"]) or (eug_primary and "champ" in eug_primary["title"].lower()) or "Champ" in g["slug"]:
            playoff_round = "Championship"
        elif (mh_part1 and mh_part1["is_semifinal"]) or (eug_primary and ("playoff" in eug_primary["title"].lower() or "semi" in eug_primary["title"].lower())) or "Semi" in g["slug"] or "Playoffs" in g["slug"]:
            playoff_round = "Semifinal"
        g["playoff_round"] = playoff_round

        # Choose primary yt_id with strict priority:
        # 1. Existing gold bundle / RecLeague yt_id (100% backward compatibility!)
        # 2. Uninterrupted single-game full-length upload over multi-game stream or 2-part split or truncated clip
        existing_yt = g.pop("_existing_yt_id")
        primary_yt_id = None
        primary_part2_id = None
        primary_channel = None
        primary_title = None
        primary_duration_sec = None
        is_multigame_stream = False
        stream_game_index = None
        stream_total_games = None

        if existing_yt:
            primary_yt_id = existing_yt
            if eug_primary and eug_primary["yt_id"] == existing_yt:
                primary_channel = "eugene"
                primary_title = eug_primary["title"]
                primary_duration_sec = eug_primary["duration_sec"]
            elif mh_part1 and mh_part1["yt_id"] == existing_yt:
                primary_channel = "majestichoops"
                primary_title = mh_part1["title"]
                primary_duration_sec = mh_part1["duration_sec"]
                is_multigame_stream = mh_part1["is_multigame_stream"]
                if mh_part2:
                    primary_part2_id = mh_part2["yt_id"]
            else:
                primary_channel = "existing_bundle"
        elif mh_part1 and eug_primary:
            eug_dur = int(eug_primary.get("duration_sec") or 0)
            mh_dur = int(mh_part1.get("duration_sec") or 0)
            # Prefer Eugene's dedicated single-game full upload if MH is a multi-game stream or 2-part split
            if (mh_part1["is_multigame_stream"] or mh_part2 is not None) and eug_dur >= 2400:
                primary_yt_id = eug_primary["yt_id"]
                primary_channel = "eugene"
                primary_title = eug_primary["title"]
                primary_duration_sec = eug_dur
            # Prefer MH if Eugene's upload is truncated (<2200s) and MH is full-length
            elif eug_dur < 2200 and mh_dur >= 2400:
                primary_yt_id = mh_part1["yt_id"]
                primary_channel = "majestichoops"
                primary_title = mh_part1["title"]
                primary_duration_sec = mh_dur
                is_multigame_stream = mh_part1["is_multigame_stream"]
                if mh_part2:
                    primary_part2_id = mh_part2["yt_id"]
            else:
                # Both are clean single-game full uploads: use @majestichoops as primary and preserve Eugene in eugene_yt_id
                primary_yt_id = mh_part1["yt_id"]
                primary_channel = "majestichoops"
                primary_title = mh_part1["title"]
                primary_duration_sec = mh_dur
                is_multigame_stream = mh_part1["is_multigame_stream"]
        elif mh_part1:
            primary_yt_id = mh_part1["yt_id"]
            primary_channel = "majestichoops"
            primary_title = mh_part1["title"]
            primary_duration_sec = mh_part1["duration_sec"]
            is_multigame_stream = mh_part1["is_multigame_stream"]
            if is_multigame_stream:
                stream_game_index = mh_part1["game_index_in_stream"]
                stream_total_games = mh_part1["total_games_in_stream"]
            if mh_part2:
                primary_part2_id = mh_part2["yt_id"]
        elif eug_primary:
            primary_yt_id = eug_primary["yt_id"]
            primary_channel = "eugene"
            primary_title = eug_primary["title"]
            primary_duration_sec = eug_primary["duration_sec"]

        alt_yt_ids = []
        for cand_id in [
            mh_part1["yt_id"] if mh_part1 else None,
            eug_primary["yt_id"] if eug_primary else None,
        ]:
            if cand_id and cand_id != primary_yt_id and cand_id not in alt_yt_ids:
                alt_yt_ids.append(cand_id)

        g["yt_id"] = primary_yt_id
        g["yt_part2_id"] = primary_part2_id
        g["is_multigame_stream"] = is_multigame_stream
        if is_multigame_stream:
            g["stream_game_index"] = stream_game_index
            g["stream_total_games"] = stream_total_games
        g["yt_channel"] = primary_channel
        g["yt_title"] = primary_title
        g["yt_duration_sec"] = primary_duration_sec
        g["mh_yt_id"] = mh_part1["yt_id"] if mh_part1 else None
        g["mh_yt_part2_id"] = mh_part2["yt_id"] if mh_part2 else None
        g["eugene_yt_id"] = eug_primary["yt_id"] if eug_primary else None
        g["alt_yt_ids"] = alt_yt_ids

        if primary_yt_id:
            games_with_yt += 1
        if mh_part1:
            games_with_mh_yt += 1
        if eug_primary:
            games_with_eug_yt += 1
        if mh_part1 and eug_primary:
            games_with_both_yt += 1

        if primary_yt_id:
            matched_manifest[str(gid)] = {
                "game_id": gid,
                "slug": g["slug"],
                "season": g["season"],
                "season_idx": g["season_idx"],
                "date": g["date"],
                "team_name": g["team_name"],
                "opp_team_name": g["opp_team_name"],
                "score": f"{g['cu_score']}-{g['opp_score']}",
                "won": g["won"],
                "yt_id": primary_yt_id,
                "yt_url": f"https://www.youtube.com/watch?v={primary_yt_id}",
                "yt_part2_id": primary_part2_id,
                "yt_part2_url": f"https://www.youtube.com/watch?v={primary_part2_id}" if primary_part2_id else None,
                "yt_channel": primary_channel,
                "yt_title": primary_title,
                "yt_duration_sec": primary_duration_sec,
                "is_multigame_stream": is_multigame_stream,
                "stream_game_index": stream_game_index,
                "stream_total_games": stream_total_games,
                "majestichoops_video": mh_part1,
                "majestichoops_part2_video": mh_part2,
                "majestichoops_duplicate_ids": mh_duplicates,
                "eugene_video": eug_primary,
                "local_mp4_path": g["local_mp4_path"],
                "gcs_video_url": g["gcs_video_url"],
                "existing_bundle_slug": g["existing_bundle_slug"],
            }

    # 10. Append the 2 upcoming Holiday 2026 scheduled games in chronological order
    upcoming_catalog_entries: list[dict] = []
    for idx_up, item in enumerate(upcoming_list, start=1):
        ug = item["game"]
        gid = int(ug["id"])
        tid = int(item["tid"])
        s_info = next(s for s in FRANCHISE_SEASONS if s["tid"] == tid)
        sched_utc = ug.get("scheduled_at")
        dt_pt = utc_to_pt(sched_utc)
        local_date = dt_pt.strftime("%Y-%m-%d")
        local_time_str = dt_pt.strftime("%I:%M %p")
        is_home = int(ug["home_team_id"]) == tid
        opp_team_name = str(ug["away_team"] if is_home else ug["home_team"]).strip()
        opp_team_id = int(ug["away_team_id"] if is_home else ug["home_team_id"])
        slug = f"{local_date}_CU_vs_{clean_opp_for_slug(opp_team_name)}"

        upcoming_catalog_entries.append({
            "game_id": gid,
            "slug": slug,
            "status": ug.get("status", "scheduled"),
            "season": s_info["season"],
            "season_short": s_info["short"],
            "season_idx": s_info["season_idx"],
            "season_game_num": len(games_by_season[s_info["season"]]) + idx_up,
            "team_id": tid,
            "team_name": "Campbell United",
            "division": ug.get("division") or "D2",
            "date": local_date,
            "scheduled_at_utc": sched_utc,
            "tipoff_pt": local_time_str,
            "venue": ug.get("venue"),
            "is_home": is_home,
            "opp_team_id": opp_team_id,
            "opp_team_name": opp_team_name,
            "cu_score": None,
            "opp_score": None,
            "won": None,
            "playoff_round": ug.get("playoff_round"),
            "pbp_regime": "UPCOMING",
            "statlog_count": 0,
            "null_period_dnp_count": 0,
            "nonzero_clock_count": 0,
            "logged_misses_count": 0,
            "recleague_json_path": None,
            "recleague_cached_path": None,
            "recleague_pbp_count": None,
            "raw_game_json_path": None,
            "existing_bundle_slug": None,
            "local_mp4_path": None,
            "gcs_video_url": None,
            "yt_id": None,
            "yt_part2_id": None,
            "is_multigame_stream": False,
            "yt_channel": None,
            "yt_title": None,
            "yt_duration_sec": None,
            "mh_yt_id": None,
            "mh_yt_part2_id": None,
            "eugene_yt_id": None,
            "alt_yt_ids": [],
        })

    all_catalog_games = catalog_games + upcoming_catalog_entries

    # Strict uniqueness & integrity assertions
    slugs = [g["slug"] for g in all_catalog_games]
    if len(slugs) != len(set(slugs)):
        dups = [s for s in slugs if slugs.count(s) > 1]
        raise RuntimeError(f"Duplicate slugs detected: {set(dups)}")

    gids = [g["game_id"] for g in all_catalog_games]
    if len(gids) != len(set(gids)):
        raise RuntimeError("Duplicate game_ids detected!")

    # Season rollups for catalog header
    season_summaries = []
    for s_info in FRANCHISE_SEASONS:
        sg = games_by_season[s_info["season"]]
        w_cnt = sum(1 for g in sg if g["won"])
        l_cnt = len(sg) - w_cnt
        pf = sum(g["cu_score"] for g in sg)
        pa = sum(g["opp_score"] for g in sg)
        yt_cnt = sum(1 for g in sg if g["yt_id"])
        champ_game = next((g for g in sg if g.get("playoff_round") == "Championship"), None)
        won_title = bool(champ_game and champ_game["won"])
        season_summaries.append({
            "season_idx": s_info["season_idx"],
            "season": s_info["season"],
            "season_short": s_info["short"],
            "team_id": s_info["tid"],
            "team_name": sg[0]["team_name"] if sg else "Campbell United",
            "division": sg[0]["division"] if sg else "",
            "finished_games": len(sg),
            "upcoming_games": sum(1 for u in upcoming_catalog_entries if u["season"] == s_info["season"]),
            "wins": w_cnt,
            "losses": l_cnt,
            "record": f"{w_cnt}-{l_cnt}",
            "points_for": pf,
            "points_against": pa,
            "point_diff": pf - pa,
            "youtube_games_count": yt_cnt,
            "won_championship": won_title,
            "championship_game_id": champ_game["game_id"] if champ_game else None,
        })

    regime_counts: dict[str, int] = defaultdict(int)
    for g in catalog_games:
        regime_counts[g["pbp_regime"]] += 1

    total_wins = sum(1 for g in catalog_games if g["won"])
    total_losses = len(catalog_games) - total_wins

    # 11. Save data/cu_youtube_manifest.json
    yt_manifest_payload = {
        "generated_at": datetime.now(PT_TZ).isoformat(),
        "summary": {
            "majestichoops_videos_scanned": len(mh_entries),
            "eugene_videos_scanned": len(eug_entries),
            "majestichoops_cu_videos_found": len(parsed_mh),
            "eugene_cu_videos_found": len(parsed_eug),
            "finished_games_total": len(catalog_games),
            "finished_games_with_youtube": games_with_yt,
            "finished_games_with_majestichoops_yt": games_with_mh_yt,
            "finished_games_with_eugene_yt": games_with_eug_yt,
            "finished_games_with_dual_angles": games_with_both_yt,
            "finished_games_without_youtube": len(catalog_games) - games_with_yt,
            "finished_games_with_local_mp4": sum(1 for g in catalog_games if g["local_mp4_path"]),
            "finished_games_with_gcs_video": sum(1 for g in catalog_games if g["gcs_video_url"]),
            "two_part_youtube_games_count": sum(1 for g in catalog_games if g["yt_part2_id"]),
            "multigame_stream_primary_count": sum(1 for g in catalog_games if g["is_multigame_stream"]),
            "unmatched_exhibition_videos_count": len(unmatched_mh) + len(unmatched_eug),
        },
        "abbreviation_legend": {k: v[0] for k, v in MH_OPP_ABBREVS.items()},
        "matched_games": matched_manifest,
        "unmatched_exhibition_videos": unmatched_mh + unmatched_eug,
    }
    os.makedirs("data", exist_ok=True)
    with open("data/cu_youtube_manifest.json", "w", encoding="utf-8") as f:
        json.dump(yt_manifest_payload, f, indent=2)

    # 12. Save data/cu_games_catalog.json
    catalog_payload = {
        "generated_at": datetime.now(PT_TZ).isoformat(),
        "summary": {
            "seasons_count": len(FRANCHISE_SEASONS),
            "finished_games_count": len(catalog_games),
            "upcoming_games_count": len(upcoming_catalog_entries),
            "total_catalog_entries": len(all_catalog_games),
            "franchise_record": f"{total_wins}-{total_losses}",
            "wins": total_wins,
            "losses": total_losses,
            "championships_won": sum(1 for s in season_summaries if s["won_championship"]),
            "missing_boxscores_count": len(missing_boxscores),
            "pbp_regime_counts": dict(regime_counts),
            "youtube_matched_games": games_with_yt,
            "local_mp4_games": sum(1 for g in catalog_games if g["local_mp4_path"]),
            "existing_bundle_games": sum(1 for g in catalog_games if g["existing_bundle_slug"]),
        },
        "seasons": season_summaries,
        "games": all_catalog_games,
    }
    with open("data/cu_games_catalog.json", "w", encoding="utf-8") as f:
        json.dump(catalog_payload, f, indent=2)

    print("=== CAMPBELL UNITED ARCHIVIST INGESTION COMPLETE ===")
    print(json.dumps(catalog_payload["summary"], indent=2))
    print("\n=== YOUTUBE MANIFEST SUMMARY ===")
    print(json.dumps(yt_manifest_payload["summary"], indent=2))
    print("\n=== SEASON BY SEASON SUMMARY ===")
    for s in season_summaries:
        chip = " [CHAMPIONS]" if s["won_championship"] else ""
        print(
            f"  S{s['season_idx']:02d} {s['season']:14s} | TID {s['team_id']:4d} | {s['team_name']:17s} | "
            f"{s['record']:4s} | PF {s['points_for']:3d} PA {s['points_against']:3d} | YT {s['youtube_games_count']}/{s['finished_games']}{chip}"
        )
    if unmatched_mh or unmatched_eug:
        print("\n=== UNMATCHED EXHIBITION / NON-STANDINGS VIDEOS ===")
        for u in unmatched_mh + unmatched_eug:
            print(f"  [{u['channel']}] {u['yt_id']} | {u['title']} -> {u['reason']}")


if __name__ == "__main__":
    main()

import gzip
import hashlib
import html as html_lib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from urllib.parse import parse_qs, urlencode, urlparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pickup_hub

GCS_ROOT_DIR = "/mnt/gcs"
GCS_MOUNT_DIR = "/mnt/gcs/runs/2026-10-31"
IS_CLOUD_RUN = os.path.exists(GCS_ROOT_DIR)

DEFAULT_CREW_MASTER_ROSTER = {
    "Josh": {
        "name": "Josh",
        "permanent_traits": "Curly brown hair, stocky build, high-volume 3PT shooter & primary ball-handler",
        "default_team_role": "Far Hoop Squad Captain",
        "outfit_history": {"2026-10-31": "White \"Luigi's\" Tee"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Damien": {
        "name": "Damien",
        "permanent_traits": "Stocky/tall build, bald head, beard, dominant rebounder & interior shot-blocker",
        "default_team_role": "Near Hoop Anchor",
        "outfit_history": {"2026-10-31": "Maroon Tee"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Kenny": {
        "name": "Kenny",
        "permanent_traits": "Tall, lean wing, wears black track pants & bright teal shoes, clutch wing 3PT shooter",
        "default_team_role": "Wing Sharpshooter",
        "outfit_history": {"2026-10-31": "Black Tee / Black Pants (Teal Shoes)"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Brian": {
        "name": "Brian",
        "permanent_traits": "Blonde hair, athletic wing, left-wing slasher & high-arc runner finisher",
        "default_team_role": "Slasher / Wing",
        "outfit_history": {"2026-10-31": "Black Tee (Blonde Hair)"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Donnie": {
        "name": "Donnie",
        "permanent_traits": "Wears glasses, crafty baseline driver & reverse layup finisher",
        "default_team_role": "Guard / Wing",
        "outfit_history": {"2026-10-31": "Dark Blue \"Warriors\" Tee"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Timor": {
        "name": "Timor",
        "permanent_traits": "Quick two-way guard, smooth mid-range pull-up jumper & active on-ball steals",
        "default_team_role": "Two-Way Guard",
        "outfit_history": {"2026-10-31": "Black Tee / Mint Green Shorts"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Rock": {
        "name": "Rock",
        "permanent_traits": "Bald, stocky build, strong interior defender, active hands & clutch passer",
        "default_team_role": "Point Forward / Defender",
        "outfit_history": {"2026-10-31": "Black Tee (Bald, Stocky) / Neon Yellow"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
    "Spider": {
        "name": "Spider",
        "permanent_traits": "Lean, high-motor rebounder, white shoes, relentless offensive glass putback specialist",
        "default_team_role": "Glass Cleaner / Forward",
        "outfit_history": {"2026-10-31": "Grey Sleeveless Tank"},
        "updated_at": "2026-10-31T23:55:00Z",
    },
}

if IS_CLOUD_RUN:
    os.makedirs(GCS_MOUNT_DIR, exist_ok=True)
    FEEDBACK_FILE = os.path.join(GCS_MOUNT_DIR, "training_feedback.json")
    JSONL_LOG_FILE = os.path.join(GCS_MOUNT_DIR, "training_corrections.jsonl")
    CREW_MASTER_FILE = os.path.join(GCS_ROOT_DIR, "crew_master_roster.json")
    VIDEO_FILE = os.path.join(GCS_MOUNT_DIR, "20261031_full_game.mp4")
    if not os.path.exists(FEEDBACK_FILE) and os.path.exists("training_feedback.json"):
        shutil.copyfile("training_feedback.json", FEEDBACK_FILE)
    if not os.path.exists(JSONL_LOG_FILE) and os.path.exists("training_corrections.jsonl"):
        shutil.copyfile("training_corrections.jsonl", JSONL_LOG_FILE)
else:
    FEEDBACK_FILE = "training_feedback.json"
    JSONL_LOG_FILE = "training_corrections.jsonl"
    CREW_MASTER_FILE = "crew_master_roster.json"
    VIDEO_FILE = (
        "20261031_full_game_web.mp4"
        if os.path.exists("20261031_full_game_web.mp4")
        else "20261031_full_game.mp4"
    )

PUBLIC_GCS_VIDEO_URL = "https://storage.googleapis.com/basketball-highlights-store/runs/2026-10-31/20261031_full_game.mp4"
MAX_RANGE_CHUNK = 8 * 1024 * 1024
TEAM_PASSCODE = os.environ.get("FILM_ROOM_PASSCODE", "cu2026").strip().lower()
AUTH_COOKIE_HEADER = f"cpsn_auth={TEAM_PASSCODE}; Max-Age=7776000; Path=/; SameSite=Lax"


_UNRESOLVED_PICKUP_OUTFIT_KEYS = (
    "White Pinnie / Grey Sleeves (Nike Shorts)",
    "#23 White Tank (Top-Knot)",
    "Grey Warriors Tank (L-Leg Sleeve)",
)


def _sanitize_crew_roster(roster):
    if not isinstance(roster, dict):
        return roster
    if "#20 Shane Hoffman" in roster and "#20 Shane Hoffman (White Pinnie / Black Sleeves)" in roster:
        roster.pop("#20 Shane Hoffman (White Pinnie / Black Sleeves)", None)
    for uk in _UNRESOLVED_PICKUP_OUTFIT_KEYS:
        rec = roster.get(uk)
        if isinstance(rec, dict):
            if not rec.get("name_status") or rec.get("name_status") == "confirmed":
                rec["name_status"] = "unknown"
            locs = list(rec.get("home_locations") or [])
            if "campbell-park" in locs:
                rec["home_locations"] = [x for x in locs if x != "campbell-park"]
    cw = roster.get("Coach Will")
    if isinstance(cw, dict):
        cw_aliases = [a for a in (cw.get("aliases") or []) if str(a).strip().lower() != "pastor will"]
        cw["aliases"] = cw_aliases
        if "lefty runner" in str(cw.get("permanent_traits") or "").lower():
            cw["permanent_traits"] = "Black guy, Campbell Park regular; physical forward/playmaker & 2-3 zone organizer"
    if "Paul Kim" in roster and "#14 Paul" in roster:
        old_paul = roster.pop("#14 Paul", None)
        if isinstance(old_paul, dict) and isinstance(roster.get("Paul Kim"), dict):
            merged_outfits = dict(roster["Paul Kim"].get("outfit_history") or {})
            for ok, ov in (old_paul.get("outfit_history") or {}).items():
                merged_outfits.setdefault(ok, ov)
            roster["Paul Kim"]["outfit_history"] = merged_outfits
    return roster


def load_crew_master_roster():
    roster = dict(DEFAULT_CREW_MASTER_ROSTER)
    # First merge bundled local crew_master_roster.json if present
    if os.path.exists("crew_master_roster.json"):
        try:
            with open("crew_master_roster.json", "r", encoding="utf-8") as f:
                bundled = json.load(f)
                if isinstance(bundled, dict):
                    roster.update(bundled)
        except Exception:
            pass
    # Then merge persistent GCS / local CREW_MASTER_FILE
    if os.path.exists(CREW_MASTER_FILE):
        try:
            with open(CREW_MASTER_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    for k, v in saved.items():
                        if k in roster and isinstance(roster[k], dict) and isinstance(v, dict):
                            b_rec = roster[k]
                            b_ts = str(b_rec.get("updated_at") or "")
                            v_ts = str(v.get("updated_at") or "")
                            # Respect newer ground-truth roster updates shipped in bundled JSON over stale GCS entries
                            bundled_newer = bool(b_ts and b_ts > v_ts)
                            if bundled_newer:
                                merged = dict(v)
                                merged.update(b_rec)
                                if v.get("clarification_log") and not b_rec.get("clarification_log"):
                                    merged["clarification_log"] = v["clarification_log"]
                                if v.get("reid_gallery"):
                                    merged["reid_gallery"] = b_rec.get("reid_gallery") or v["reid_gallery"]
                                if v.get("aliases"):
                                    merged["aliases"] = list(dict.fromkeys([*(b_rec.get("aliases") or []), *v["aliases"]]))
                            else:
                                merged = dict(b_rec)
                                merged.update(v)
                                if "biometric_anchors" in b_rec and "biometric_anchors" not in v:
                                    merged["biometric_anchors"] = b_rec["biometric_anchors"]
                            # Union bundled & saved court assignments so newly linked courts aren't lost
                            b_locs = list(b_rec.get("home_locations") or [])
                            v_locs = list(v.get("home_locations") or [])
                            merged["home_locations"] = list(dict.fromkeys([*b_locs, *v_locs]))
                            b_freq = dict(b_rec.get("court_frequency") or {})
                            v_freq = dict(v.get("court_frequency") or {})
                            merged["court_frequency"] = {**b_freq, **v_freq}
                            b_phys = dict(b_rec.get("physical_attributes") or {})
                            v_phys = dict(v.get("physical_attributes") or {})
                            if b_phys or v_phys:
                                merged["physical_attributes"] = (
                                    {**v_phys, **{pk: pv for pk, pv in b_phys.items() if pv}}
                                    if bundled_newer
                                    else {**b_phys, **{pk: pv for pk, pv in v_phys.items() if pv}}
                                )
                            b_style = dict(b_rec.get("play_style") or {})
                            v_style = dict(v.get("play_style") or {})
                            if b_style or v_style:
                                merged["play_style"] = (
                                    {**v_style, **{sk: sv for sk, sv in b_style.items() if sv}}
                                    if bundled_newer
                                    else {**b_style, **{sk: sv for sk, sv in v_style.items() if sv}}
                                )
                            b_out = dict(b_rec.get("outfit_history") or {})
                            v_out = dict(v.get("outfit_history") or {})
                            if b_out or v_out:
                                merged["outfit_history"] = {**v_out, **b_out} if bundled_newer else {**b_out, **v_out}
                            roster[k] = merged
                        else:
                            roster[k] = v
        except Exception:
            pass
    return _sanitize_crew_roster(roster)


_FEEDBACK_LOCK = threading.Lock()
_CACHE_LOCK = threading.Lock()


def _write_json_atomic(target_path, obj):
    target_dir = os.path.dirname(os.path.abspath(target_path)) or "."
    os.makedirs(target_dir, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_dir,
            prefix=".tmp_",
            suffix=".json",
            delete=False,
        ) as tf:
            tmp_path = tf.name
            json.dump(obj, tf, indent=2)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def save_crew_master_roster(roster):
    try:
        _write_json_atomic(CREW_MASTER_FILE, roster)
    except Exception:
        pass


def load_feedback():
    default_data = {
        "plays": {},
        "crew_roster_map": {},
        "crew_master_roster": load_crew_master_roster(),
        "custom_plays": [],
        "segment_corrections": [],
        "collab_calibrations": {},
        "collab_live_tags": {},
        "collab_game_anchors": {},
    }
    target = FEEDBACK_FILE if os.path.exists(FEEDBACK_FILE) else "training_feedback.json"
    if not os.path.exists(target):
        return default_data
    try:
        with open(target, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            for k, v in default_data.items():
                if k not in loaded:
                    loaded[k] = v
            # Merge global persistent crew_master_roster so bundled/GCS roster updates are NEVER
            # overwritten by stale shallow entries inside training_feedback.json
            master = load_crew_master_roster()
            fb_roster = loaded.get("crew_master_roster")
            if isinstance(fb_roster, dict):
                for k, v in fb_roster.items():
                    if k not in master and isinstance(v, dict):
                        master[k] = v
                    elif k in master and isinstance(master[k], dict) and isinstance(v, dict):
                        # Preserve any runtime outfit_history additions without clobbering bundled fields
                        fb_outfits = v.get("outfit_history")
                        if isinstance(fb_outfits, dict) and fb_outfits:
                            merged_outfits = dict(master[k].get("outfit_history") or {})
                            for ok, ov in fb_outfits.items():
                                merged_outfits.setdefault(ok, ov)
                            master[k]["outfit_history"] = merged_outfits
            loaded["crew_master_roster"] = _sanitize_crew_roster(master)
            return loaded
    except Exception:
        return default_data


def save_feedback(data, log_entry=None):
    if "crew_master_roster" in data and isinstance(data["crew_master_roster"], dict):
        save_crew_master_roster(data["crew_master_roster"])
    _write_json_atomic(FEEDBACK_FILE, data)
    if log_entry:
        log_dir = os.path.dirname(os.path.abspath(JSONL_LOG_FILE)) or "."
        os.makedirs(log_dir, exist_ok=True)
        with open(JSONL_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry) + "\n")


_JSON_MTIME_CACHE = {}
SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,127}$")
ALLOWED_VIDEO_DIRS = (
    "majestic_oct2026",
    "majestic_games",
    os.path.join("majestic_games", "reels"),
    "majestic_wtn",
    "majestic_crew7",
)


def load_cached_json(rel_path, default_val=None):
    """Fast mtime-keyed JSON loader so repeated API calls avoid re-parsing large bundles."""
    if default_val is None:
        default_val = {}
    if not os.path.isfile(rel_path):
        return default_val
    abs_path = os.path.abspath(rel_path)
    try:
        st = os.stat(abs_path)
        sig = (st.st_mtime_ns, st.st_size)
        with _CACHE_LOCK:
            cached = _JSON_MTIME_CACHE.get(abs_path)
            if cached and cached[0] == sig:
                return cached[1]
        with open(abs_path, "r", encoding="utf-8") as f:
            parsed = json.load(f)
        with _CACHE_LOCK:
            _JSON_MTIME_CACHE[abs_path] = (sig, parsed)
        return parsed
    except Exception:
        return default_val


def _is_path_within_allowed_dirs(candidate_path):
    cand_real = os.path.realpath(candidate_path)
    for d in ALLOWED_VIDEO_DIRS:
        base_real = os.path.realpath(d)
        try:
            if os.path.commonpath([base_real, cand_real]) == base_real:
                return True
        except ValueError:
            continue
    return False


def resolve_safe_game_video(game_slug):
    """Resolve a game slug to a local MP4 path or public GCS URL with strict path-traversal sanitization."""
    raw = (game_slug or "").strip()
    if not raw or raw in ("pickup", "2026-10-31"):
        return VIDEO_FILE if os.path.isfile(VIDEO_FILE) else PUBLIC_GCS_VIDEO_URL

    if "\x00" in raw or "/" in raw or "\\" in raw or ".." in raw:
        raise ValueError("Invalid game slug")

    slug = raw[:-4] if raw.lower().endswith(".mp4") else raw
    if not SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid game slug")

    if IS_CLOUD_RUN:
        mnt_base = os.path.realpath(os.path.join(GCS_ROOT_DIR, "majestic"))
        mnt_cand = os.path.realpath(os.path.join(mnt_base, f"{slug}.mp4"))
        try:
            within_mnt = os.path.commonpath([mnt_base, mnt_cand]) == mnt_base
        except ValueError:
            within_mnt = False
        if within_mnt and os.path.isfile(mnt_cand):
            return mnt_cand

    if not IS_CLOUD_RUN:
        for d in ALLOWED_VIDEO_DIRS:
            base_real = os.path.realpath(d)
            cand_real = os.path.realpath(os.path.join(d, f"{slug}.mp4"))
            try:
                within = os.path.commonpath([base_real, cand_real]) == base_real
            except ValueError:
                within = False
            if within and os.path.isfile(cand_real):
                return cand_real

        # Check catalog local_mp4_path if mapped under a canonical game_id/slug
        catalog = load_cached_json(os.path.join("data", "cu_games_catalog.json"), default_val=[])
        cat_rows = catalog.get("games", []) if isinstance(catalog, dict) else (catalog if isinstance(catalog, list) else [])
        for row in cat_rows:
            if isinstance(row, dict) and str(row.get("slug") or "") == slug:
                lpath = str(row.get("local_mp4_path") or "").strip()
                if lpath and _is_path_within_allowed_dirs(lpath) and os.path.isfile(os.path.realpath(lpath)):
                    return os.path.realpath(lpath)

    legacy_gcs_mp4_slugs = {
        "2026-02-08_CU_vs_Eagles",
        "2025-11-09_CU_vs_Crew7",
        "2026-03-01_CU_vs_LattoTalent_Champ",
    }
    bundle = load_cached_json("majestic_games_bundle.json", default_val={})
    if isinstance(bundle, dict) and slug in bundle:
        g_obj = bundle.get(slug) or {}
        cfg = g_obj.get("config") if isinstance(g_obj, dict) else {}
        if isinstance(cfg, dict):
            v_url = str(cfg.get("video_url") or "").strip()
            if v_url.startswith("https://storage.googleapis.com/"):
                return v_url
            if IS_CLOUD_RUN and (cfg.get("has_video") is True or slug in legacy_gcs_mp4_slugs):
                return f"https://storage.googleapis.com/basketball-highlights-store/majestic/{slug}.mp4"
            if cfg.get("has_video") is False and not v_url:
                raise FileNotFoundError(f"Game '{slug}' is streamed via YouTube only (no raw MP4 archived in GCS for server-side clip slicing).")

    if IS_CLOUD_RUN and slug in legacy_gcs_mp4_slugs:
        return f"https://storage.googleapis.com/basketball-highlights-store/majestic/{slug}.mp4"

    raise FileNotFoundError(f"No MP4 video found for game slug '{slug}'")


def compute_collab_stats(feedback_data):
    cals = feedback_data.get("collab_calibrations") or {}
    verified_cals = 0
    verified_misses = 0
    if isinstance(cals, dict):
        for g_map in cals.values():
            if isinstance(g_map, dict):
                for item in g_map.values():
                    if isinstance(item, dict) and item.get("status", "verified") not in ("pending", "unverified"):
                        verified_cals += 1
                        if str(item.get("verified_shot_result") or "").upper() == "MISS":
                            verified_misses += 1
    anchors = feedback_data.get("collab_game_anchors") or {}
    anchored_cnt = len(anchors) if isinstance(anchors, dict) else 0
    live_tags = feedback_data.get("collab_live_tags") or {}
    live_cnt = sum(len(v) for v in live_tags.values() if isinstance(v, list)) if isinstance(live_tags, dict) else 0
    plays_fb = feedback_data.get("plays") or {}
    notes_cnt = 0
    verified_votes = 0
    if isinstance(plays_fb, dict):
        for p_info in plays_fb.values():
            if isinstance(p_info, dict):
                notes_cnt += len(p_info.get("notes") or [])
                if int(p_info.get("accurate_votes") or 0) > 0:
                    verified_votes += 1
    return {
        "verified_calibrations_count": verified_cals,
        "verified_misses_count": verified_misses,
        "anchored_games_count": anchored_cnt,
        "live_tags_count": live_cnt,
        "peer_notes_count": notes_cnt,
        "verified_play_votes_count": verified_votes,
        "total_gold_labels": verified_cals + anchored_cnt + live_cnt + notes_cnt + verified_votes,
    }


def _event_play_key(ev, fallback_idx=0):
    if not isinstance(ev, dict):
        return f"idx_{fallback_idx}"
    for k in ("play_key", "statlog_id", "id", "idx"):
        val = ev.get(k)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return f"s_{int(round(float(ev.get('s') or 0)))}_{fallback_idx}"


def _is_play_calibrated(feedback_data, game_slug, play_key):
    cals = (feedback_data.get("collab_calibrations") or {}).get(game_slug) or {}
    if isinstance(cals, dict) and play_key in cals:
        st = str((cals[play_key] or {}).get("status") or "verified").lower()
        if st in ("verified", "calibrated", "confirmed", "skip", "dismissed", "gold"):
            return True
    plays_fb = feedback_data.get("plays") or {}
    for candidate_key in (f"{game_slug}:{play_key}", play_key):
        p_obj = plays_fb.get(candidate_key)
        if isinstance(p_obj, dict):
            if int(p_obj.get("accurate_votes") or 0) > 0:
                return True
            for n in (p_obj.get("notes") or []):
                if isinstance(n, dict) and int(n.get("facts_votes") or 0) > 0:
                    return True
    return False


def _apply_anchor_to_sec(orig_s, period_str, anchor_obj):
    if orig_s is None or not isinstance(anchor_obj, dict):
        return orig_s, False, 0.0
    p_str = str(period_str or "").lower()
    is_p2 = ("2nd" in p_str) or (p_str in ("2", "p2", "h2", "ot"))
    if is_p2 and anchor_obj.get("p2_delta_s") is not None:
        delta = float(anchor_obj.get("p2_delta_s") or 0.0)
    else:
        delta = float(anchor_obj.get("delta_s") or 0.0)
    return max(0.0, round(float(orig_s) + delta, 1)), True, round(delta, 2)


def build_collab_queue(feedback_data, limit=60, game_filter="", include_verified=False):
    summary = load_cached_json(os.path.join("data", "cu_franchise_summary.json"), default_val={})
    bundle = load_cached_json("majestic_games_bundle.json", default_val={})
    anchors = feedback_data.get("collab_game_anchors") or {}

    seen = set()
    candidates = []
    calibrated_skipped = 0

    # 1. Pull precomputed active-learning queue from cu_franchise_summary.json if present
    summary_queues = []
    if isinstance(summary, dict):
        for qk in ("collab_queue", "active_learning_queue", "uncertain_plays", "top_uncertain_plays"):
            qval = summary.get(qk)
            if isinstance(qval, list):
                summary_queues.extend(qval)

    for raw_item in summary_queues:
        if not isinstance(raw_item, dict):
            continue
        g_slug = str(raw_item.get("game_slug") or raw_item.get("slug") or raw_item.get("session_id") or "").strip()
        if not g_slug or (game_filter and g_slug != game_filter):
            continue
        pkey = _event_play_key(raw_item, len(candidates) + 1)
        dedup_id = (g_slug, pkey)
        if dedup_id in seen:
            continue
        seen.add(dedup_id)
        is_cal = _is_play_calibrated(feedback_data, g_slug, pkey)
        if is_cal and not include_verified:
            calibrated_skipped += 1
            continue

        orig_s = raw_item.get("orig_s", raw_item.get("s"))
        try:
            orig_s_f = round(float(orig_s), 1) if orig_s is not None else None
        except Exception:
            orig_s_f = None
        adj_s, is_anchored, anchor_delta = _apply_anchor_to_sec(
            orig_s_f, raw_item.get("period"), anchors.get(g_slug)
        )
        entropy = float(raw_item.get("entropy") or raw_item.get("uncertainty_score") or 1.25)
        stratified_sheet_bonus = 135.0 if raw_item.get("contact_sheet") else 0.0
        base_lev = float(raw_item.get("leverage_score") or (entropy * 40.0 + (25.0 if raw_item.get("has_video") or raw_item.get("has_youtube") or raw_item.get("yt_id") else 0.0)))
        lev = base_lev + stratified_sheet_bonus
        mm = int(adj_s or 0) // 60
        ss = int(adj_s or 0) % 60
        candidates.append({
            **raw_item,
            "game_slug": g_slug,
            "game_id": raw_item.get("game_id") or raw_item.get("majestic_game_id"),
            "season": raw_item.get("season", ""),
            "date": raw_item.get("date", ""),
            "matchup": raw_item.get("matchup") or raw_item.get("short_title") or g_slug,
            "pbp_regime": raw_item.get("pbp_regime", ""),
            "play_key": pkey,
            "event_idx": raw_item.get("event_idx", raw_item.get("idx", 0)),
            "statlog_id": raw_item.get("statlog_id"),
            "s": adj_s,
            "orig_s": orig_s_f,
            "t": f"{mm:02d}:{ss:02d}" if adj_s is not None else str(raw_item.get("t") or "00:00"),
            "period": raw_item.get("period", "1st Half"),
            "game_clock": raw_item.get("game_clock") or raw_item.get("clock") or "0:00",
            "player": raw_item.get("player") or "Unassigned (Team)",
            "assist_player": raw_item.get("assist_player"),
            "action": raw_item.get("action") or "Play",
            "pts_added": int(raw_item.get("pts_added") or 0),
            "score_str": raw_item.get("score_str", ""),
            "desc": raw_item.get("desc", ""),
            "yt_id": raw_item.get("yt_id") or "",
            "yt_part2_id": raw_item.get("yt_part2_id"),
            "has_video": bool(raw_item.get("has_video")),
            "has_youtube": bool(raw_item.get("has_youtube") or raw_item.get("yt_id")),
            "uncertainty_reason": raw_item.get("uncertainty_reason") or raw_item.get("collab_status") or "high_entropy_alignment",
            "entropy": round(entropy, 3),
            "leverage_score": round(lev, 2),
            "calibrated": is_cal,
            "game_anchored": is_anchored,
            "anchor_delta_s": anchor_delta,
        })

    # 2. Scan majestic_games_bundle.json for uncertain / zero-clock / needs_video_sync events
    if isinstance(bundle, dict):
        for g_slug, g_obj in bundle.items():
            if not isinstance(g_obj, dict) or "events" not in g_obj:
                continue
            if game_filter and g_slug != game_filter:
                continue
            cfg = g_obj.get("config") or {}
            if str(cfg.get("pbp_regime") or "") == "UPCOMING" or str(cfg.get("status") or "").lower() in ("upcoming", "scheduled"):
                continue
            is_cu_game = bool(
                cfg.get("is_campbell_franchise")
                or str(cfg.get("cu_team_name") or "") in ("Campbell United", "Campbell Divided")
                or "_CU_vs_" in g_slug
                or "_CD_vs_" in g_slug
            )
            if not is_cu_game and not game_filter:
                continue

            yt_id = str(cfg.get("yt_id") or "").strip()
            v_path = str(cfg.get("video_path") or "").strip()
            has_local_vid = bool(cfg.get("has_video")) or (
                bool(v_path) and os.path.isfile(os.path.join("majestic_oct2026", f"{g_slug}.mp4"))
            ) or os.path.isfile(os.path.join("majestic_games", f"{g_slug}.mp4"))
            has_yt = bool(cfg.get("has_youtube") or yt_id)
            if not (has_local_vid or has_yt) and cfg.get("archive_mode") == "paper_scorebook":
                continue

            regime = str(cfg.get("pbp_regime") or (cfg.get("hygiene_summary") or {}).get("regime") or "")
            events = g_obj.get("events") or []
            for idx_e, ev in enumerate(events):
                if not isinstance(ev, dict):
                    continue
                if not ev.get("is_cu", True) and int(ev.get("pts_added") or 0) == 0:
                    continue
                pkey = _event_play_key(ev, idx_e + 1)
                dedup_id = (g_slug, pkey)
                if dedup_id in seen:
                    continue

                c_status = str(ev.get("collab_status") or "")
                attr_tier = str(ev.get("attribution_tier") or "")
                is_cv_miss = bool(ev.get("is_cv_recovered_miss"))
                tags = ev.get("tags") or []
                g_clk = str(ev.get("game_clock") or "").strip()
                ev_entropy = ev.get("entropy", ev.get("uncertainty_score"))
                rim_e = float(ev.get("rim_energy") or 0.0)

                reason = None
                base_entropy = 0.0
                if is_cv_miss and attr_tier == "NEEDS_COLLAB_VERIFY":
                    reason = "NEEDS_COLLAB_VERIFY"
                    base_entropy = float(ev_entropy) if ev_entropy is not None else 1.85
                elif c_status in ("needs_video_sync", "COLLAB_NEEDS_VERIFY", "NEEDS_COLLAB_VERIFY", "uncertain", "unverified", "pending") or "COLLAB_NEEDS_VERIFY" in tags:
                    reason = c_status or "needs_video_sync"
                    base_entropy = float(ev_entropy) if ev_entropy is not None else 1.65
                elif ev_entropy is not None and float(ev_entropy) >= 0.75:
                    reason = "high_viterbi_entropy"
                    base_entropy = float(ev_entropy)
                elif g_clk in ("0:00", "00:00") and c_status not in ("verified_1080p", "verified") and not is_cv_miss:
                    reason = "zero_clock_overrun_or_paper"
                    base_entropy = 1.35 if "REGIME_D" in regime else 1.15
                elif int(ev.get("pts_added") or 0) > 0 and rim_e < 2.0 and not ev.get("isMajesticVerified"):
                    reason = "low_rim_energy_peak"
                    base_entropy = 0.95

                if not reason:
                    continue

                seen.add(dedup_id)
                is_cal = _is_play_calibrated(feedback_data, g_slug, pkey)
                if is_cal and not include_verified:
                    calibrated_skipped += 1
                    continue

                orig_s = ev.get("orig_s", ev.get("s"))
                try:
                    orig_s_f = round(float(orig_s), 1) if orig_s is not None else None
                except Exception:
                    orig_s_f = None
                adj_s, is_anchored, anchor_delta = _apply_anchor_to_sec(
                    orig_s_f, ev.get("period"), anchors.get(g_slug)
                )

                pts_added = int(ev.get("pts_added") or 0)
                cu_sc = int(ev.get("cu_score") or 0)
                op_sc = int(ev.get("opp_score") or 0)
                margin_bonus = max(0.0, 12.0 - abs(cu_sc - op_sc)) * 1.2 if (cu_sc + op_sc) > 0 else 4.0
                play_bonus = (pts_added * 5.5) + (6.0 if ev.get("assist_player") else 0.0) + (14.0 if is_cv_miss else 0.0)
                film_bonus = 30.0 if has_local_vid else (22.0 if has_yt else 0.0)
                anchor_discount = -10.0 if is_anchored and reason == "needs_video_sync" else 0.0
                lev = base_entropy * 35.0 + film_bonus + play_bonus + margin_bonus + anchor_discount

                mm = int(adj_s or 0) // 60
                ss = int(adj_s or 0) % 60
                candidates.append({
                    "item_type": "miss_verify" if is_cv_miss else "play_verify",
                    "is_cv_recovered_miss": is_cv_miss,
                    "attribution_tier": attr_tier or None,
                    "candidate_players": ev.get("candidate_players") or [],
                    "shot_value": ev.get("shot_value"),
                    "contact_sheet": ev.get("contact_sheet"),
                    "video_s": ev.get("video_s", orig_s_f),
                    "game_slug": g_slug,
                    "game_id": cfg.get("majestic_game_id") or cfg.get("id"),
                    "season": cfg.get("season", ""),
                    "date": g_slug[:10] if len(g_slug) >= 10 and g_slug[4] == "-" else cfg.get("date", ""),
                    "matchup": cfg.get("short_title") or cfg.get("title") or g_slug,
                    "pbp_regime": regime,
                    "play_key": pkey,
                    "event_idx": ev.get("idx", idx_e + 1),
                    "statlog_id": ev.get("statlog_id"),
                    "s": adj_s,
                    "orig_s": orig_s_f,
                    "t": f"{mm:02d}:{ss:02d}" if adj_s is not None else str(ev.get("t") or "00:00"),
                    "period": ev.get("period", "1st Half"),
                    "game_clock": g_clk or "0:00",
                    "player": ev.get("player") or "Unassigned (Team)",
                    "assist_player": ev.get("assist_player"),
                    "action": ev.get("action") or "Play",
                    "pts_added": pts_added,
                    "score_str": ev.get("score_str", f"{cu_sc} - {op_sc}"),
                    "desc": ev.get("desc", ""),
                    "yt_id": yt_id,
                    "yt_part2_id": cfg.get("yt_part2_id"),
                    "has_video": has_local_vid,
                    "has_youtube": has_yt,
                    "uncertainty_reason": reason,
                    "entropy": round(base_entropy, 3),
                    "leverage_score": round(lev, 2),
                    "calibrated": is_cal,
                    "game_anchored": is_anchored,
                    "anchor_delta_s": anchor_delta,
                })

    candidates.sort(key=lambda x: (-float(x.get("leverage_score") or 0.0), str(x.get("game_slug") or ""), int(x.get("event_idx") or 0)))
    stats = compute_collab_stats(feedback_data)
    return {
        "ok": True,
        "total_candidates": len(candidates),
        "calibrated_excluded_count": calibrated_skipped,
        "collab_stats": stats,
        "collab_game_anchors": anchors,
        "items": candidates[: max(1, min(500, int(limit)))],
    }


OG_THUMB_CACHE_DIR = os.path.join(tempfile.gettempdir(), "cpsn_og_thumbs")
SAFE_YT_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{6,16}$")


def _extract_jpeg_frame_ffmpeg(src_media, target_sec, out_path):
    try:
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{max(0.0, float(target_sec)):.2f}",
            "-i", src_media,
            "-frames:v", "1",
            "-vf", "scale=1200:-2",
            "-q:v", "3",
            out_path,
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12, check=True)
        return os.path.isfile(out_path) and os.path.getsize(out_path) > 2000
    except Exception:
        return False


def _fetch_yt_thumbnail_bytes(yt_id):
    if not yt_id or not SAFE_YT_ID_RE.fullmatch(str(yt_id).strip()):
        return None
    vid = str(yt_id).strip()
    for variant in ("maxresdefault.jpg", "sddefault.jpg", "hqdefault.jpg"):
        url = f"https://i.ytimg.com/vi/{vid}/{variant}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = resp.read()
                if resp.status == 200 and len(data) > 2500:
                    return data
        except Exception:
            continue
    return None


def resolve_og_thumbnail_bytes(game_val=None, play_val=None, reel_val=None):
    os.makedirs(OG_THUMB_CACHE_DIR, exist_ok=True)
    raw_game = str(game_val or "").strip()
    raw_play = str(play_val or "").strip()
    raw_reel = str(reel_val or "").strip()

    try:
        play_sec = float(raw_play) if raw_play else None
    except ValueError:
        play_sec = None

    # Legacy Oct 31 outdoor pickup run without specific timestamp uses og_preview.jpg
    if raw_game in ("2026-10-31", "pickup") and play_sec is None and not raw_reel:
        if os.path.isfile("og_preview.jpg"):
            with open("og_preview.jpg", "rb") as f:
                return f.read()

    cache_slug = re.sub(
        r"[^A-Za-z0-9_\-]+",
        "_",
        f"{raw_game or 'home'}_{int(round(play_sec)) if play_sec is not None else 'cover'}_{raw_reel or 'none'}",
    )[:96]
    cache_path = os.path.join(OG_THUMB_CACHE_DIR, f"{cache_slug}.jpg")
    if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 2000:
        try:
            with open(cache_path, "rb") as f:
                return f.read()
        except Exception:
            pass

    # Scouting report reel frame
    if raw_game in ("scouting_dec6", "scouting_dec6_evan"):
        for tmt_slug, tmt_sec in (("2026-10-25_CU_vs_TMT_G2", 1800.0), ("2026-10-25_CU_vs_TMT_G2", 900.0)):
            try:
                tmt_vid = resolve_safe_game_video(tmt_slug)
                if tmt_vid and _extract_jpeg_frame_ffmpeg(tmt_vid, tmt_sec, cache_path):
                    with open(cache_path, "rb") as f:
                        return f.read()
            except Exception:
                pass
        for tmt_yt in ("G_ALwG-ok70", "Is-R7aywQHk", "u2cF5dwhebc"):
            yt_tmt_bytes = _fetch_yt_thumbnail_bytes(tmt_yt)
            if yt_tmt_bytes:
                try:
                    with open(cache_path, "wb") as f:
                        f.write(yt_tmt_bytes)
                except Exception:
                    pass
                return yt_tmt_bytes

    if raw_game in ("scouting_nov22", "scouting_nov22_evan"):
        bundle_sb = load_cached_json("majestic_games_bundle.json", default_val={})
        sr22 = bundle_sb.get("scouting_report_nov22_sapa_boys") if isinstance(bundle_sb, dict) else None
        if isinstance(sr22, dict):
            tape_url_22 = str(sr22.get("scouting_tape_url") or "").strip()
            if tape_url_22 and _extract_jpeg_frame_ffmpeg(tape_url_22, 2.5, cache_path):
                with open(cache_path, "rb") as f:
                    return f.read()
        for sb_yt in ("y-puIhaCtD8", "WNS5f4-7BEI", "k4T-8IA5Z34"):
            yt_sb_bytes = _fetch_yt_thumbnail_bytes(sb_yt)
            if yt_sb_bytes:
                try:
                    with open(cache_path, "wb") as f:
                        f.write(yt_sb_bytes)
                except Exception:
                    pass
                return yt_sb_bytes
        for sb_slug, sb_sec in (("2026-09-20_SB_vs_Mustangs_Eugene41", 420.0), ("2026-10-18_SB_vs_Tandoori_Eugene29", 420.0)):
            try:
                sb_vid = resolve_safe_game_video(sb_slug)
                if sb_vid and _extract_jpeg_frame_ffmpeg(sb_vid, sb_sec, cache_path):
                    with open(cache_path, "rb") as f:
                        return f.read()
            except Exception:
                pass

    if raw_game in ("scouting_nov15", "scouting_nov15_evan"):
        scouting_srcs = []
        if IS_CLOUD_RUN:
            mnt_s = os.path.join(GCS_ROOT_DIR, "majestic", "scouting", "latto_talent_scouting_tape_1080p.mp4")
            if os.path.isfile(mnt_s):
                scouting_srcs.append(mnt_s)
        else:
            loc_s = os.path.join("majestic_oct2026", "scouting_assets", "latto_talent_scouting_tape_1080p.mp4")
            if os.path.isfile(loc_s):
                scouting_srcs.append(loc_s)
        scouting_srcs.append("https://storage.googleapis.com/basketball-highlights-store/majestic/scouting/latto_talent_scouting_tape_1080p.mp4")
        for s_src in scouting_srcs:
            if _extract_jpeg_frame_ffmpeg(s_src, 2.5, cache_path):
                with open(cache_path, "rb") as f:
                    return f.read()

    if raw_game == "scouting_nov8":
        scouting_srcs_nov8 = []
        if IS_CLOUD_RUN:
            mnt_s8 = os.path.join(GCS_ROOT_DIR, "majestic", "scouting", "ricecookers_scouting_tape_reel.mp4")
            if os.path.isfile(mnt_s8):
                scouting_srcs_nov8.append(mnt_s8)
        else:
            loc_s8 = os.path.join("majestic_oct2026", "scouting_assets", "ricecookers_scouting_tape_reel.mp4")
            if os.path.isfile(loc_s8):
                scouting_srcs_nov8.append(loc_s8)
        scouting_srcs_nov8.append("https://storage.googleapis.com/basketball-highlights-store/majestic/scouting/ricecookers_scouting_tape_reel.mp4")
        for s_src in scouting_srcs_nov8:
            if _extract_jpeg_frame_ffmpeg(s_src, 2.5, cache_path):
                with open(cache_path, "rb") as f:
                    return f.read()
        raw_game = "2026-11-08_CU_vs_Ricecookers_G4"
        play_sec = 2955.0

    # Reel shortcuts
    if raw_reel == "cu_g4":
        raw_game = "2026-11-08_CU_vs_Ricecookers_G4"
        play_sec = 2955.0
    elif raw_reel == "mo":
        raw_game = "2026-11-01_WTN_vs_CrunchTime_G3"
        play_sec = 600.0
    elif raw_reel == "mo_c7":
        raw_game = "2026-02-01_C7_vs_OutOfShape_W4"
        play_sec = 900.0
    elif not raw_game and play_sec is None:
        raw_game = "2026-11-08_CU_vs_Ricecookers_G4"
        play_sec = 2955.0
    elif not raw_game and play_sec is not None:
        raw_game = "2026-10-31"

    bundle = load_cached_json("majestic_games_bundle.json", default_val={})
    g_entry = bundle.get(raw_game) if isinstance(bundle, dict) else None
    cfg = (g_entry.get("config") if isinstance(g_entry, dict) else None) or {}
    tip_sec = float(cfg.get("tipoff_sec") or 120.0) if isinstance(cfg, dict) else 120.0
    target_sec = play_sec if play_sec is not None else (tip_sec + 45.0)

    # 1. Prefer exact video frame extraction when MP4 exists locally or in GCS
    try:
        src_video = resolve_safe_game_video(raw_game)
        if src_video and _extract_jpeg_frame_ffmpeg(src_video, target_sec, cache_path):
            with open(cache_path, "rb") as f:
                return f.read()
    except Exception:
        pass

    # 2. Fallback to exact YouTube video / part high-res court thumbnail
    yt_id = ""
    if isinstance(cfg, dict):
        yt_parts = cfg.get("yt_parts")
        if isinstance(yt_parts, list) and yt_parts:
            chosen = yt_parts[0]
            if play_sec is not None:
                for p_item in reversed(yt_parts):
                    if isinstance(p_item, dict) and play_sec >= float(p_item.get("offset_sec") or 0.0):
                        chosen = p_item
                        break
            if isinstance(chosen, dict):
                yt_id = str(chosen.get("yt_id") or "").strip()
        if not yt_id:
            yt_id = str(cfg.get("yt_id") or cfg.get("mh_yt_id") or cfg.get("eugene_yt_id") or "").strip()
    if not yt_id and isinstance(g_entry, dict):
        yt_id = str(g_entry.get("yt_id") or "").strip()
    if not yt_id:
        catalog = load_cached_json(os.path.join("data", "cu_games_catalog.json"), default_val=[])
        cat_rows = catalog.get("games", []) if isinstance(catalog, dict) else (catalog if isinstance(catalog, list) else [])
        for row in cat_rows:
            if isinstance(row, dict) and str(row.get("slug") or "") == raw_game:
                yt_id = str(row.get("yt_id") or "").strip()
                break

    yt_bytes = _fetch_yt_thumbnail_bytes(yt_id)
    if yt_bytes:
        try:
            with open(cache_path, "wb") as f:
                f.write(yt_bytes)
        except Exception:
            pass
        return yt_bytes

    if os.path.isfile("og_preview.jpg"):
        with open("og_preview.jpg", "rb") as f:
            return f.read()
    return b""


PLAY_OG_METADATA = {
    1385: (
        "🔥 CPSN #1 Play (23:05) — Josh Outlet Pass → Kenny Walk-Off Layup (15–14 Final)",
        "Watch Josh sky for the DREB at 23:00 and fire a full-court outlet pass to Kenny for the walk-off game-winner! Starts with 5s setup pre-roll.",
    ),
    1355: (
        "🏀 CPSN #2 Play (22:35) — Rock Dish → Timor Clutch Right-Wing Jumper (14–14)",
        "Watch Rock find Timor on the right wing at 22:33 to tie the game 14–14! Starts with 5s setup pre-roll.",
    ),
    1297: (
        "🔒 CPSN #3 Play (21:37) — Timor Midcourt Steal → Damien Fast-Break Finish",
        "Two-way transition bucket: Timor strips the ball at midcourt and leads Damien for the fast-break layup!",
    ),
    539: (
        "⚡ CPSN #4 Play (08:54) — Damien Coast-to-Coast Steal & Fast-Break Layup",
        "Damien intercepts the pass at the Far Hoop and goes coast-to-coast on a 2-on-0 break with Timor!",
    ),
    2238: (
        "🎯 CPSN #5 Play (37:18) — Brian Shooter's Touch High-Bounce Runner",
        "Brian slashes down the left lane and floats a high-arc runner that bounces high off the iron and drops in!",
    ),
    378: (
        "🏀 Game 1 Winner (06:18) — Donnie Dish → Game-Winning Cut & Layup (9–12 Final)",
        "Watch the Game 1 walk-off bucket at Campbell Park Sports Network Film Room!",
    ),
    186: (
        "🏀 Highlight (03:06) — Donnie Crafty Baseline Reverse Layup (9–9)",
        "Watch Donnie drive the right baseline and finish a reverse layup off a dish from Timor!",
    ),
}


COMPRESSIBLE_CONTENT_TYPES = (
    "application/json",
    "text/html",
    "application/javascript",
    "text/javascript",
    "text/css",
)
COMPRESSIBLE_EXTENSIONS = (".json", ".html", ".htm", ".js", ".mjs", ".css")
NON_COMPRESSIBLE_EXTENSIONS = (".mp4", ".m4v", ".mov", ".webm", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".gz", ".zip", ".br")
GZIP_MIN_BYTES = 1024
_FILE_BYTES_CACHE = {}
_FILE_BYTES_CACHE_LOCK = threading.Lock()


def _client_accepts_gzip(headers):
    ae = (headers.get("Accept-Encoding") or "").lower()
    if not ae:
        return False
    for part in ae.split(","):
        tokens = [t.strip() for t in part.split(";") if t.strip()]
        if not tokens:
            continue
        if tokens[0] == "gzip":
            q_val = 1.0
            for param in tokens[1:]:
                if param.startswith("q="):
                    try:
                        q_val = float(param[2:])
                    except ValueError:
                        q_val = 1.0
            return q_val > 0.0
    return False


def _is_compressible_type(ctype, path=None):
    if path:
        ext = os.path.splitext(str(path))[1].lower()
        if ext in NON_COMPRESSIBLE_EXTENSIONS:
            return False
    base_ct = str(ctype or "").split(";", 1)[0].strip().lower()
    if base_ct.startswith(("video/", "image/", "audio/")):
        return False
    if base_ct in COMPRESSIBLE_CONTENT_TYPES:
        return True
    if path:
        ext = os.path.splitext(str(path))[1].lower()
        if ext in COMPRESSIBLE_EXTENSIONS:
            return True
    return False


def _etag_matches(if_none_match, current_etag):
    if not if_none_match or not current_etag:
        return False
    norm_cur = current_etag.strip()
    norm_cur_strong = norm_cur[2:] if norm_cur.startswith("W/") else norm_cur
    for item in str(if_none_match).split(","):
        cand = item.strip()
        if not cand:
            continue
        if cand == "*":
            return True
        cand_strong = cand[2:] if cand.startswith("W/") else cand
        if cand == norm_cur or cand_strong == norm_cur_strong:
            return True
    return False


def _get_cached_file_bytes_and_gzip(file_path, st=None, include_raw=True):
    """Mtime-keyed cache returning (sig, raw_bytes_or_none, gz_bytes_or_none, file_len)."""
    abs_path = os.path.realpath(file_path)
    try:
        if st is None:
            st = os.stat(abs_path)
        sig = (st.st_mtime_ns, st.st_size)
        with _FILE_BYTES_CACHE_LOCK:
            cached = _FILE_BYTES_CACHE.get(abs_path)
            if cached and cached[0] == sig and (not include_raw or cached[1] is not None):
                return sig, cached[1], cached[2], cached[3]
        with open(abs_path, "rb") as f:
            raw_bytes = f.read()
        gz_bytes = None
        if len(raw_bytes) > GZIP_MIN_BYTES:
            cand_gz = gzip.compress(raw_bytes, compresslevel=6)
            if len(cand_gz) < len(raw_bytes):
                gz_bytes = cand_gz
        raw_store = raw_bytes if include_raw else None
        with _FILE_BYTES_CACHE_LOCK:
            if len(_FILE_BYTES_CACHE) >= 12 and abs_path not in _FILE_BYTES_CACHE:
                oldest_key = next(iter(_FILE_BYTES_CACHE))
                _FILE_BYTES_CACHE.pop(oldest_key, None)
            _FILE_BYTES_CACHE[abs_path] = (sig, raw_store, gz_bytes, len(raw_bytes))
        return sig, raw_bytes, gz_bytes, len(raw_bytes)
    except Exception:
        return None, None, None, 0


_PICKUP_FEEDBACK_ACTIONS = {
    "vote_play",
    "add_note",
    "vote_note",
    "add_missing_play",
    "map_crew_player",
    "collab_calibrate",
    "collab_calibrate_play",
    "collab_anchor_game",
    "reset_collab_anchor_game",
    "collab_tag_live",
}


def _is_pickup_feedback_target(session_id: str) -> bool:
    s = str(session_id or "").strip().lower()
    if not s:
        return False
    return (
        "_cp_" in s
        or "_ccc_" in s
        or "pickup" in s
        or "campbell-park" in s
        or "ccc-aux" in s
        or "stryker" in s
        or "frisbee" in s
        or "john-mise" in s
        or "ramac" in s
        or s == "2026-10-31"
    )


class RangeAndFeedbackHandler(SimpleHTTPRequestHandler):
    """HTTP handler supporting:
    1. Byte-Range (206 Partial Content) for local playback & direct CDN redirect on Cloud Run.
    2. GET /api/clip?s=<sec>&dur=<sec> for instant lossless 9-second MP4 highlight downloads.
    3. GET/POST /api/feedback for storing RLHF training corrections, day-to-day crew identity mappings, and Cap/Facts votes.
    4. Dynamic OpenGraph meta tags for ?play= and ?reel= deep-links shared in WhatsApp / iMessage / Discord.
    """

    def is_authorized(self, qs=None):
        return True

    def _send_security_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def _send_bytes_response(
        self,
        status_code,
        content_type,
        raw_bytes,
        cache_control="no-cache",
        extra_headers=None,
        allow_gzip=True,
        etag=None,
        precompressed_gzip=None,
    ):
        compressible = allow_gzip and _is_compressible_type(content_type) and len(raw_bytes) > GZIP_MIN_BYTES
        wants_gzip = compressible and _client_accepts_gzip(self.headers)
        base_etag = etag
        if base_etag is None and status_code == 200 and getattr(self, "command", "GET") in ("GET", "HEAD"):
            base_etag = f'W/"{hashlib.sha1(raw_bytes).hexdigest()[:12]}"'
        eff_etag = (f'{base_etag[:-1]}-gz"' if wants_gzip and base_etag and base_etag.endswith('"') else base_etag)

        if status_code == 200 and getattr(self, "command", "GET") in ("GET", "HEAD") and eff_etag:
            if _etag_matches(self.headers.get("If-None-Match"), eff_etag):
                self.send_response(304)
                self.send_header("ETag", eff_etag)
                if cache_control:
                    self.send_header("Cache-Control", cache_control)
                if compressible:
                    self.send_header("Vary", "Accept-Encoding")
                self._send_security_headers()
                self.end_headers()
                return

        payload = raw_bytes
        use_gzip = False
        if wants_gzip:
            gz_bytes = precompressed_gzip if precompressed_gzip is not None else gzip.compress(raw_bytes, compresslevel=6)
            if len(gz_bytes) < len(raw_bytes):
                payload = gz_bytes
                use_gzip = True

        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        if eff_etag:
            self.send_header("ETag", eff_etag)
        if compressible:
            self.send_header("Vary", "Accept-Encoding")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
        self._send_security_headers()
        if extra_headers:
            for hk, hv in extra_headers:
                self.send_header(hk, hv)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if getattr(self, "command", "GET") != "HEAD":
            self.wfile.write(payload)

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        k_val = ((qs.get("k") or qs.get("key") or [""])[0]).strip().lower()
        has_valid_k = (k_val == TEAM_PASSCODE)

        if parsed.path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /\n"
            self._send_bytes_response(200, "text/plain; charset=utf-8", body, cache_control=None, allow_gzip=False)
            return

        if parsed.path == "/api/og-thumb":
            g_q = (qs.get("game") or [None])[0]
            p_q = (qs.get("play") or qs.get("t") or [None])[0]
            r_q = (qs.get("reel") or [None])[0]
            img_bytes = resolve_og_thumbnail_bytes(game_val=g_q, play_val=p_q, reel_val=r_q)
            if img_bytes:
                self._send_bytes_response(200, "image/jpeg", img_bytes, cache_control="public, max-age=3600", allow_gzip=False)
            else:
                self.send_error(404, "Thumbnail not available")
            return

        if parsed.path in ("/", "/index.html"):
            game_val = (qs.get("game") or [None])[0]
            play_val = (qs.get("play") or qs.get("t") or [None])[0]
            reel_val = (qs.get("reel") or [None])[0]
            player_val = (qs.get("player") or [None])[0]
            tab_val = (qs.get("tab") or [None])[0]
            if (game_val or play_val or reel_val or player_val or tab_val or has_valid_k) and os.path.exists("index.html"):
                try:
                    with open("index.html", "r", encoding="utf-8") as f:
                        html = f.read()
                    custom_title = None
                    custom_desc = None
                    game_og_map = {
                        "scouting_nov22": (
                            "📋 Campbell United Scouting Report: vs. Sapa Boys (Sun Nov 22 — Holiday '26 D2)",
                            "Complete Sapa Boys personnel breakdown, common-opponent matchup blueprint, tactical keys to victory & game film for Campbell United (5-0)!",
                        ),
                        "scouting_nov15": (
                            "📋 Archive: Campbell United Scouting Report vs. Latto Talent (Nov 15 — CU Won 68–52!)",
                            "Archived 1080p Scouting Tape & Matchup Plan for CU vs. Latto Talent: #9 Diallo Holmes, #1 Sean Steven, #5 Brandon Nguyen & #2 Troy!",
                        ),
                        "scouting_nov8": (
                            "📋 Archive: Campbell United Scouting Report vs. Ricecookers (Nov 8 — CU Won 66–63 OT!)",
                            "Complete personnel breakdown (#3 Dustin, #22 Sim, #7 Nate, #1 Aaron, #4 Eugene, #12 AJ, #11 Dylan), tactical keys to victory & game film!",
                        ),
                        "2026-12-13_CU_vs_LattoTalent_Champ": (
                            "🏆 Holiday '26 D2 CHAMPIONS: Campbell United 61, Latto Talent 50 (8-0) — Box Score & Play-by-Play",
                            "Campbell United swept to an undefeated 8-0 D2 title with a 61–50 Finals win over Latto Talent behind #44 Christian Raslowsky (19p/10r), #31 Evan Kovarik (11p/8r) & #22 Matt Mocherman (9p).",
                        ),
                        "2026-12-06_CU_vs_TMT_Semi": (
                            "🔥 Holiday '26 D2 Semifinal: Campbell United 63, TMT 51 (7-0) — Film & Highlights Hub",
                            "Campbell United punched its Championship ticket with a 63–51 Semifinal win over TMT! #44 Christian Raslowsky (18p/18r/5a), #4 Adam Fecteau (4/5 3PT) & #9 Aaron (10p).",
                        ),
                        "2026-11-22_CU_vs_SapaBoys_G6": (
                            "🏆 Holiday '26 Game 6: Campbell United 73, Sapa Boys 62 (6-0 D2) — Film & Box Score Hub",
                            "Shorthanded Campbell United stayed unbeaten at 6-0 in Holiday '26 D2 with a 73–62 win over Sapa Boys! Chris Heckert (29p/15r), George (14p/9r), Nick Switzer (11p/7r, 0 TOV) & just 4 team TOVs.",
                        ),
                        "2026-11-15_CU_vs_LattoTalent_G5": (
                            "🏆 Holiday '26 Game 5: Campbell United 68, Latto Talent 52 (5-0 D2) — Film & Box Score Hub",
                            "Campbell United improved to 5-0 in Holiday '26 D2 with a 68–52 win over Latto Talent! Explore the full box score, play-by-play & matchup splits.",
                        ),
                        "2026-10-04_CU_vs_Mustangs_Champ": (
                            "🏆 Fall '26 Championship: Campbell United 76, Mustangs 66 — Interactive Film Room",
                            "Watch every play & highlight from Campbell United's 76–66 Fall '26 Championship win over Mustangs!",
                        ),
                        "2026-10-18_CU_vs_HalalHoopers_G1": (
                            "🏀 Holiday '26 Game 1: Campbell United 69, Halal Hoopers 47 — Interactive Film Room",
                            "Watch synced game film, box score & highlights from Campbell United's 69–47 Season Opener victory!",
                        ),
                        "2026-10-25_CU_vs_TMT_G2": (
                            "🔥 Holiday '26 Game 2: Campbell United 52, TMT 50 — Interactive Film Room",
                            "Watch every play from Campbell United's 52–50 nail-biter win over TMT at The Grove CC!",
                        ),
                        "2026-11-01_CU_vs_Misfits2_G3": (
                            "🚀 Holiday '26 Game 3: Campbell United 83, Misfits 2 66 (3-0 D2) — Film & Stats Hub",
                            "Full play-by-play & box score from Campbell United's 83–66 win over Misfits 2 (11x 3PM, 3-0 in D2)!",
                        ),
                        "2026-02-15_CU_vs_PimpsDown": (
                            "⚡ Winter '26 Wk 6: Campbell United 59, Pimps Down 51 (#30 Wes Spotlight) — Film Room",
                            "Watch #30 Wes's 10 PTS, 3 AST, coast-to-coast steal & clutch late bucket in Campbell United's 59–51 win!",
                        ),
                        "2026-09-20_SB_vs_Mustangs_Eugene41": (
                            "👑 #99 Eugene Kim 41 PTS (11× 3PM): Sapa Boys 78, Mustangs 76 OT — Film Room",
                            "Watch all 11 3-pointers, buzzer-beating block & walk-off OT FTs in Eugene Kim's 41-point explosion!",
                        ),
                        "2026-10-18_SB_vs_Tandoori_Eugene29": (
                            "🔥 #99 Eugene Kim 29 PTS (5× 3PM, 6 AST): Sapa Boys 83, Tandoori Chicken 73 — Film Room",
                            "Watch every bucket & dime from #99 Eugene Kim (29 PTS, 5 REB, 6 AST) & #32 Tianen Chen (30 PTS)!",
                        ),
                        "2026-10-15_Pickup_G1": (
                            "🏀 Pickup Run: Oct 15, 2026 Game 1 — Campbell United × Pickup Crew (9–4) | CPSN Film Room",
                            "Cross-run biometric player ID connecting Campbell United (#16 Chris, #31 Evan, #4 Adam, #20 Shane, #9 Aaron, #24 George) to the Oct 15 pickup run!",
                        ),
                        "2026-11-08_CU_vs_Ricecookers_G4": (
                            "🏆 Holiday '26 Game 4: Campbell United 66, Ricecookers 63 (OT) — 4-0 D2 1080p Film Room",
                            "#44 Christian Raslowsky's 61–61 buzzer 3PT (23 PTS, 14 REB) + #20 Shane Hoffman's OT game-winning 3PT lift Campbell United to 66–63 (4-0 D2)!",
                        ),
                        "2026-09-27_CU_vs_LattoTalent": (
                            "⚔️ Last Matchup vs. Latto Talent: Campbell United 59, Latto Talent 52 (Sep 27) — 1080p Film Room",
                            "Watch all 254 CV-synced plays & shooting splits from Campbell United's 59–52 semifinal win over Latto Talent (#44 Christian 24 PTS, #9 Aaron 14 PTS)!",
                        ),
                        "2026-10-18_WTN_vs_OTFSelect_G1": (
                            "🍁 WeTheNorth (#2 Mo) vs. OTF Select — Holiday '26 Game 1 Film Room",
                            "Watch synced game film, box score & #2 Mo's highlights from WeTheNorth vs. OTF Select!",
                        ),
                        "2026-10-25_WTN_vs_NewAvengers_G2": (
                            "🍁 WeTheNorth (#2 Mo: 7 PTS on 3/3 FG, 7 REB, AST, STL) vs. New Avengers — Game 2 Film Room",
                            "Watch #2 Mo's 100% FG shooting night (7 PTS, 7 REB, 1 AST, 1 STL) in WeTheNorth vs. New Avengers!",
                        ),
                        "2026-11-01_WTN_vs_CrunchTime_G3": (
                            "🔥 #2 Mo 15 PTS (5× 3PM, 5 REB, 1 BLK): WeTheNorth vs. Crunch Time — Game 3 Film Room",
                            "Watch all 5 3-pointers (including 3 straight triples in 52 seconds!) & 1st-half block from #2 Mo!",
                        ),
                        "2026-11-08_WTN_vs_DomainExpansion_G4": (
                            "🏆 WeTheNorth 55, Domain Expansion 53 [WIN!] (#2 Mo Two-Way Showcase) — Game 4 Film Room",
                            "Full box score, play-by-play & #2 Mo Season Highlight Reel from WeTheNorth's 55–53 victory over Domain Expansion!",
                        ),
                        "2026-02-01_C7_vs_OutOfShape_W4": (
                            "🔥 #2 Mohamed 25 PTS (11 FG, 3× 3PM, 9 REB, 1 BLK): Crew 7 vs. Out Of Shape — Winter '26 Film Room",
                            "Watch #2 Mohamed's 25-point eruption on Crew 7 + live Collab Training verification in 1080p HD!",
                        ),
                        "2026-01-25_C7_vs_BTA_W3": (
                            "⚡ #2 Mohamed Double-Double (13 PTS, 11 REB, 5 AST, STL, BLK): Crew 7 vs. BTA — Winter '26 Film Room",
                            "Full 1080p game film & #2 Mohamed's all-around double-double showcase on Crew 7!",
                        ),
                        "2026-01-18_C7_vs_Breadwinners_W2": (
                            "🎯 #2 Mohamed 14 PTS (4× 3PM, 7 REB, 3 STL, 1 BLK): Crew 7 vs. Breadwinners — Winter '26 Film Room",
                            "Watch #2 Mohamed's 4-three sharpshooting & 3-steal defensive clinic for Crew 7!",
                        ),
                        "season_analytics": (
                            "🧠 Campbell United Season Analytics & #4 Adam 3× Dunk Lab — CPSN Film Room",
                            "Watch #4 Adam Fecteau's 3-Dunk 1st Half vs. Misfits 2 + Colab GPU Analytics across Campbell United's 5-0 streak!",
                        ),
                    }
                    view_val = (qs.get("view") or [None])[0]
                    player_thumb_game = None
                    player_thumb_play = None
                    if (game_val == "scouting_dec6_evan" or (game_val == "scouting_dec6" and view_val == "evan")) and not play_val:
                        bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                        sr6 = bundle_og.get("scouting_report_dec6_tmt") if isinstance(bundle_og, dict) else None
                        if isinstance(sr6, dict):
                            date_lbl = str(sr6.get("date_str") or "Sun Dec 6 @ 3:30 PM")
                            custom_title = f"📝 Playoff Semifinal Brief & Lineup Lab: #1 CU (6-0) vs. #4 TMT (2-4) — {date_lbl}"
                            ev_sub = str((sr6.get("evan_view") or {}).get("subtitle") or "").strip()
                            custom_desc = ev_sub or "Two-Halves Blitz, #24 Chris Coker Quick-Hands Counters & Playoff Lineup Lab!"
                        else:
                            custom_title = "📝 Playoff Semifinal Brief: #1 CU (6-0) vs. #4 TMT (2-4) — Sun Dec 6 @ 3:30 PM"
                            custom_desc = "Two-Halves Blitz, #24 Chris Coker Quick-Hands Counters & Playoff Lineup Lab!"
                    elif game_val == "scouting_dec6" and not play_val:
                        bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                        sr6 = bundle_og.get("scouting_report_dec6_tmt") if isinstance(bundle_og, dict) else None
                        if isinstance(sr6, dict) and sr6.get("matchup_title"):
                            date_lbl = str(sr6.get("date_str") or "Sun Dec 6 @ 3:30 PM")
                            custom_title = f"📋 {sr6['matchup_title']} ({date_lbl})"
                            opp_note = str((sr6.get("opp_summary") or {}).get("note") or "").strip()
                            if len(opp_note) > 240:
                                opp_note = opp_note[:237].rstrip() + "..."
                            custom_desc = opp_note or "Campbell United (#1, 6-0) vs. TMT (#4, 2-4) — Playoff Semifinal Scouting Report & #24 Chris Coker Counters!"
                        else:
                            custom_title = "📋 Playoff Semifinal: #1 Campbell United (6-0) vs. #4 TMT (2-4) — Sun Dec 6 @ 3:30 PM"
                            custom_desc = "Neutralize #24 Chris Coker's quick hands, push 6-sec transition & Two-Halves rotation plan!"
                    elif (game_val == "scouting_nov22_evan" or (game_val == "scouting_nov22" and view_val == "evan")) and not play_val:
                        bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                        sr22 = bundle_og.get("scouting_report_nov22_sapa_boys") if isinstance(bundle_og, dict) else None
                        if isinstance(sr22, dict):
                            cu_rec = str((sr22.get("cu_summary") or {}).get("record") or "5-0").split(" (", 1)[0].strip()
                            opp_rec = str((sr22.get("opp_summary") or {}).get("record") or "").split(" (", 1)[0].strip()
                            opp_lbl = f"Sapa Boys ({opp_rec})" if opp_rec else "Sapa Boys"
                            date_lbl = str(sr22.get("date_str") or "Sun Nov 22")
                            custom_title = f"📝 Evan's Coach's Brief & Lineup Lab: CU ({cu_rec}) vs. {opp_lbl} — {date_lbl}"
                            ev_sub = str((sr22.get("evan_view") or {}).get("subtitle") or "").strip()
                            custom_desc = ev_sub or "Opponent Team Report, Expected Player Minutes, CU Self-Scout Improvement Focus & Tracked Lineup +/- Synergy!"
                        else:
                            custom_title = "📝 Evan's Coach's Brief & Lineup Lab: CU (5-0) vs. Sapa Boys — Sun Nov 22"
                            custom_desc = "Opponent Team Report, Expected Player Minutes, CU Self-Scout Improvement Focus & Tracked Lineup +/- Synergy!"
                    elif game_val == "scouting_nov22" and not play_val:
                        bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                        sr22 = bundle_og.get("scouting_report_nov22_sapa_boys") if isinstance(bundle_og, dict) else None
                        if isinstance(sr22, dict) and sr22.get("matchup_title"):
                            cu_rec = str((sr22.get("cu_summary") or {}).get("record") or "5-0").split(" (", 1)[0].strip()
                            opp_rec = str((sr22.get("opp_summary") or {}).get("record") or "").split(" (", 1)[0].strip()
                            date_lbl = str(sr22.get("date_str") or "Sun Nov 22")
                            custom_title = f"📋 {sr22['matchup_title']} ({date_lbl})"
                            opp_note = str((sr22.get("opp_summary") or {}).get("note") or "").strip()
                            if len(opp_note) > 240:
                                opp_note = opp_note[:237].rstrip() + "..."
                            custom_desc = opp_note or f"Campbell United ({cu_rec}) vs. Sapa Boys{(' (' + opp_rec + ')') if opp_rec else ''} — Personnel Breakdown, Tactical Keys & Matchup Film!"
                        else:
                            custom_title, custom_desc = game_og_map["scouting_nov22"]
                    elif (game_val == "scouting_nov15_evan" or (game_val == "scouting_nov15" and view_val == "evan")) and not play_val:
                        custom_title = "📝 Archive — Evan's Coach's Brief & Lineup Lab: CU vs. Latto Talent (Nov 15 — CU Won 68–52!)"
                        custom_desc = "3-Paragraph Latto Talent Scouting Report, Expected Player Minutes (200m), CU Player Improvement Focus & Tracked Lineup +/- Synergy!"
                    elif game_val in game_og_map and not play_val:
                        custom_title, custom_desc = game_og_map[game_val]
                    elif game_val and not play_val:
                        bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                        g_entry = bundle_og.get(game_val) if isinstance(bundle_og, dict) else None
                        if isinstance(g_entry, dict) and isinstance(g_entry.get("config"), dict):
                            g_cfg = g_entry["config"]
                            g_title = g_cfg.get("title") or game_val
                            g_sub = g_cfg.get("subtitle") or "Synced multi-part game film & interactive play-by-play in CPSN Film Room."
                            custom_title = f"🏀 {g_title} | CPSN Film Room"
                            custom_desc = str(g_sub)
                    elif reel_val == "cu_g4":
                        custom_title = "🎬 Campbell United 66, Ricecookers 63 (OT) — 1080p Comeback & Game-Winner Reel (4-0 D2)"
                        custom_desc = "Watch #44 Christian's 61-61 buzzer 3PT, #16 Chris's OT block & lead bucket, and #20 Shane's OT game-winning 3PT in 1080p Full HD!"
                    elif reel_val == "mo":
                        custom_title = "🎬 #2 Mo 1080p Highlight Reel — WeTheNorth & Crew 7 Showcase"
                        custom_desc = "Watch #2 Mohamed's 1080p Full HD highlights across WeTheNorth & Crew 7 with 2.0x ISO CAM zoom!"
                    elif reel_val == "mo_c7":
                        custom_title = "🔥 #2 Mohamed (Crew 7 • Winter '26) 1080p Highlight Reel — 58 PTS, 10× 3PM, 30 REB"
                        custom_desc = "Watch #2 Mohamed's Winter '26 Crew 7 eruption (25 PTS vs OOS, 13/11/5 vs BTA, 4× 3PM vs Breadwinners) in 1080p HD!"
                    elif reel_val == "top5":
                        custom_title = "🎬 CPSN Top 5 Plays Auto-Reel — Campbell United Film Room"
                        custom_desc = "Auto-plays all 5 Top Plays back-to-back with 5s setup pre-roll!"
                    elif player_val:
                        roster_og = load_cached_json(os.path.join("data", "cu_franchise_roster.json"), default_val={})
                        p_list_og = roster_og.get("players", []) if isinstance(roster_og, dict) else []
                        p_key_q = str(player_val).strip().lower()
                        p_key_norm = re.sub(r"[^a-z0-9]+", "", p_key_q)
                        p_match = next(
                            (
                                x for x in p_list_og
                                if str(x.get("player_id") or "").lower() == p_key_q
                                or str(x.get("display_name") or "").lower() == p_key_q
                            ),
                            None,
                        )
                        if not p_match and p_key_norm:
                            p_match = next(
                                (
                                    x for x in p_list_og
                                    if p_key_norm in re.sub(r"[^a-z0-9]+", "", str(x.get("player_id") or "").lower())
                                    or p_key_norm in re.sub(r"[^a-z0-9]+", "", str(x.get("display_name") or "").lower())
                                ),
                                None,
                            )
                        if p_match:
                            rings_n = int(p_match.get("championship_rings_count") or 0)
                            ring_tag = f" • {rings_n}× Champ" if rings_n > 0 else ""
                            custom_title = f"🏀 {p_match['label']} — Campbell United All-Time Profile ({p_match['gp']} GP{ring_tag})"
                            custom_desc = (
                                f"{p_match['pts']} PTS ({p_match['ppg']} PPG), {p_match['reb']} REB ({p_match['rpg']} RPG), "
                                f"{p_match['ast']} AST ({p_match['apg']} APG), {p_match['threepm']} 3PM across {p_match['seasons_played']} seasons."
                            )
                            top_hls = p_match.get("top_highlights")
                            if isinstance(top_hls, list) and top_hls and isinstance(top_hls[0], dict):
                                hl0 = top_hls[0]
                                if hl0.get("game_slug"):
                                    player_thumb_game = str(hl0["game_slug"])
                                    if hl0.get("video_s") is not None:
                                        player_thumb_play = str(int(round(float(hl0["video_s"]))))
                    elif tab_val in ("seasons", "opponents", "roster", "collab", "d1_graphs"):
                        sum_og = (load_cached_json(os.path.join("data", "cu_franchise_summary.json"), default_val={}) or {}).get("summary") or {}
                        opp_og = (load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={}) or {}).get("summary") or {}
                        s_cnt = int(sum_og.get("seasons_count") or 13)
                        g_cnt = int(sum_og.get("finished_games_count") or 97)
                        rec_str = str(sum_og.get("record") or "60-37")
                        pf_tot = int(sum_og.get("points_for") or opp_og.get("cu_pf") or 6403)
                        pa_tot = int(sum_og.get("points_against") or opp_og.get("opp_pa") or 6075)
                        uniq_opps = int(opp_og.get("unique_opponents_count") or 43)
                        p_cnt = int(sum_og.get("active_players_all_time") or 28)
                        if tab_val == "seasons":
                            custom_title = f"🏆 Campbell United Franchise Seasons Hub ({s_cnt} Seasons • {g_cnt} Games • {rec_str})"
                            custom_desc = f"Explore all {s_cnt} Majestic Hoops seasons, {g_cnt} game logs, championship runs, and synced game film ({pf_tot} PF vs {pa_tot} PA)."
                        elif tab_val == "opponents":
                            custom_title = f"⚔️ Campbell United All-Time Opponents & Defensive Ledger ({g_cnt} Games • {rec_str})"
                            custom_desc = f"Head-to-head records vs {uniq_opps} opponent franchises ({pf_tot} PF vs {pa_tot} PA) and top opposing scorers."
                        elif tab_val == "roster":
                            custom_title = f"👟 Campbell United All-Time Roster & Analytics ({p_cnt} Players • {g_cnt} Games)"
                            custom_desc = f"Career totals, per-game averages, shooting splits, championship honors, and film highlights across {s_cnt} seasons."
                        elif tab_val == "collab":
                            custom_title = "🤝 Campbell United Collab Studio & VLM/CV Benchmark Lab"
                            custom_desc = "Blind PBP alignment scorecard, CV miss recovery benchmarks, and 1-tap teammate active-learning verification queue."
                        elif tab_val == "d1_graphs":
                            custom_title = "🕸️ Court Graphs: Zero-Cost Neo4j & Division 1 Disruption (Video + Podcast Series)"
                            custom_desc = "8–0 D2 Champions moving up to D1! Watch Episodes 1 & 2 (1080p game clips, court diagrams, player height matchups & $0 Neo4j Cypher lab)."
                    elif play_val and re.fullmatch(r"\d+(\.\d+)?", str(play_val).strip()):
                        sec = int(round(float(play_val)))
                        if sec in PLAY_OG_METADATA and (not game_val or game_val in ("2026-10-31", "pickup")):
                            custom_title, custom_desc = PLAY_OG_METADATA[sec]
                        elif game_val:
                            bundle_og = load_cached_json("majestic_games_bundle.json", default_val={})
                            g_entry = bundle_og.get(game_val) if isinstance(bundle_og, dict) else None
                            g_cfg = (g_entry.get("config") if isinstance(g_entry, dict) else None) or {}
                            short_game = str(g_cfg.get("short_title") or g_cfg.get("title") or game_val)
                            full_game = str(g_cfg.get("title") or short_game)
                            evs = (g_entry.get("events") if isinstance(g_entry, dict) else None) or []
                            matched_ev = None
                            best_dist = 9.0
                            for ev in evs:
                                if isinstance(ev, dict) and ev.get("s") is not None:
                                    raw_s = float(ev.get("s") or 0.0)
                                    ev_tags_chk = ev.get("tags") or []
                                    is_tov_chk = (
                                        "TOV" in ev_tags_chk
                                        or "turnover" in str(ev.get("action") or "").lower()
                                        or "turnover" in str(ev.get("desc") or "").lower()
                                    )
                                    ui_s = max(0.0, raw_s - 6.0) if is_tov_chk else raw_s
                                    dist = min(abs(ui_s - float(sec)), abs(raw_s - float(sec)) + 0.01)
                                    if dist < best_dist:
                                        best_dist = dist
                                        matched_ev = ev
                            mm, ss = sec // 60, sec % 60
                            if matched_ev:
                                ev_tags = matched_ev.get("tags") or []
                                ev_desc = str(matched_ev.get("desc") or "").strip()
                                ev_t = str(matched_ev.get("t") or f"{mm:02d}:{ss:02d}")
                                if "CHG" in ev_tags:
                                    icon = "🛡️"
                                elif "TOV" in ev_tags or "turnover" in ev_desc.lower():
                                    icon = "🔄"
                                elif "MISS" in ev_tags or str(matched_ev.get("type") or "").upper() == "MISS":
                                    icon = "🎥"
                                elif "STL" in ev_tags or "BLK" in ev_tags:
                                    icon = "🔒"
                                elif "REB" in ev_tags and "MAKE" not in ev_tags:
                                    icon = "💪"
                                else:
                                    icon = "🏀"
                                clean_ev = ev_desc if len(ev_desc) <= 90 else (ev_desc[:87].rstrip() + "...")
                                custom_title = f"{icon} {clean_ev} | {short_game}"
                                custom_desc = f"Watch play @ {ev_t} (starts w/ 5s setup pre-roll) in {full_game} — CPSN Film Room."
                            else:
                                custom_title = f"🎬 Film Clip @ {mm:02d}:{ss:02d} | {short_game}"
                                custom_desc = f"Watch play @ {mm:02d}:{ss:02d} (starts w/ 5s setup pre-roll) in {full_game} — CPSN Film Room."
                        else:
                            mm, ss = sec // 60, sec % 60
                            custom_title = f"🏀 CPSN Film Clip @ {mm:02d}:{ss:02d} — CPSN Film Room"
                            custom_desc = f"Watch this play at {mm:02d}:{ss:02d} (with 5s pre-roll to catch the pass) in CPSN Film Room!"

                    req_host = self.headers.get("Host") or "bball-film-room-615717094211.us-central1.run.app"
                    req_proto = self.headers.get("X-Forwarded-Proto") or ("https" if IS_CLOUD_RUN or "run.app" in req_host else "http")
                    public_base = f"{req_proto}://{req_host}"
                    canon_q = {}
                    if game_val:
                        canon_q["game"] = game_val
                    if view_val:
                        canon_q["view"] = view_val
                    if play_val:
                        canon_q["play"] = play_val
                    if reel_val:
                        canon_q["reel"] = reel_val
                    if player_val:
                        canon_q["player"] = player_val
                    if tab_val and not game_val and not player_val:
                        canon_q["tab"] = tab_val
                    canonical_og_url = f"{public_base}/?{urlencode(canon_q)}" if canon_q else f"{public_base}/"

                    thumb_q = {}
                    if game_val:
                        thumb_q["game"] = game_val
                    elif player_thumb_game:
                        thumb_q["game"] = player_thumb_game
                    if play_val:
                        thumb_q["play"] = play_val
                    elif player_thumb_play:
                        thumb_q["play"] = player_thumb_play
                    if reel_val:
                        thumb_q["reel"] = reel_val
                    if game_val in ("scouting_dec6", "scouting_dec6_evan"):
                        thumb_q["v"] = "dec6_v2"
                    if tab_val == "d1_graphs" and not game_val and not play_val:
                        custom_og_img = "https://storage.googleapis.com/basketball-highlights-store/majestic/d1_graph_series/court_graphs_ep1_poster.jpg?v=p1"
                    else:
                        custom_og_img = f"{public_base}/api/og-thumb?{urlencode(thumb_q)}" if thumb_q else f"{public_base}/api/og-thumb"

                    esc_url = html_lib.escape(canonical_og_url, quote=True)
                    esc_img = html_lib.escape(custom_og_img, quote=True)
                    html = re.sub(
                        r'(<meta\s+property="og:url"\s+content=")[^"]*(")',
                        lambda m: f"{m.group(1)}{esc_url}{m.group(2)}",
                        html,
                    )
                    html = re.sub(
                        r'(<meta\s+property="og:image"\s+content=")[^"]*(")',
                        lambda m: f"{m.group(1)}{esc_img}{m.group(2)}",
                        html,
                    )
                    html = re.sub(
                        r'(<meta\s+name="twitter:image"\s+content=")[^"]*(")',
                        lambda m: f"{m.group(1)}{esc_img}{m.group(2)}",
                        html,
                    )
                    if custom_title and custom_desc:
                        esc_title = html_lib.escape(custom_title, quote=True)
                        esc_desc = html_lib.escape(custom_desc, quote=True)
                        html = re.sub(
                            r'(<title>)[^<]*(</title>)',
                            lambda m: f"{m.group(1)}{esc_title}{m.group(2)}",
                            html,
                            count=1,
                        )
                        html = re.sub(
                            r'(<meta\s+property="og:title"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{esc_title}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+name="twitter:title"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{esc_title}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{esc_desc}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{esc_desc}{m.group(2)}",
                            html,
                        )
                    payload = html.encode("utf-8")
                    extra_hdrs = [("Set-Cookie", AUTH_COOKIE_HEADER)] if has_valid_k else None
                    self._send_bytes_response(
                        200,
                        "text/html; charset=utf-8",
                        payload,
                        cache_control="no-cache",
                        extra_headers=extra_hdrs,
                        allow_gzip=True,
                    )
                    return
                except Exception:
                    pass

        if parsed.path == "/api/d1_graph_lab":
            dl_kind = (qs.get("download") or [""])[0].strip().lower()
            if dl_kind == "cypher":
                cypher_path = os.path.join("data", "d1_graph_lab", "d1_neo4j_seed.cypher")
                cypher_txt = ""
                if os.path.exists(cypher_path):
                    with open(cypher_path, "r", encoding="utf-8") as cf:
                        cypher_txt = cf.read()
                self._send_bytes_response(
                    200,
                    "text/plain; charset=utf-8",
                    cypher_txt.encode("utf-8"),
                    cache_control="no-cache",
                    extra_headers=[("Content-Disposition", 'attachment; filename="d1_neo4j_seed.cypher"')],
                    allow_gzip=True,
                )
                return
            manifest = load_cached_json(os.path.join("data", "d1_graph_lab", "d1_series_manifest.json"), default_val={})
            payload = json.dumps(manifest).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/cu_opponents":
            opponents = load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={})
            payload = json.dumps(opponents).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/cu_franchise":
            part = (qs.get("part") or [""])[0].strip().lower()
            if part == "summary":
                resp_obj = load_cached_json(os.path.join("data", "cu_franchise_summary.json"), default_val={})
            elif part == "roster":
                resp_obj = load_cached_json(os.path.join("data", "cu_franchise_roster.json"), default_val={})
            elif part == "opponents":
                resp_obj = load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={})
            elif part == "miss_recovery":
                resp_obj = load_cached_json(os.path.join("data", "pbp_v2_miss_recovery_10g.json"), default_val={})
            else:
                summary = load_cached_json(os.path.join("data", "cu_franchise_summary.json"), default_val={})
                roster = load_cached_json(os.path.join("data", "cu_franchise_roster.json"), default_val={})
                opponents = load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={})
                benchmark = load_cached_json(os.path.join("data", "pbp_v2_benchmark_results.json"), default_val={})
                miss_rec = load_cached_json(os.path.join("data", "pbp_v2_miss_recovery_10g.json"), default_val={})
                fb = load_feedback()
                seasons_list = (
                    summary.get("seasons")
                    if isinstance(summary, dict) and isinstance(summary.get("seasons"), list)
                    else (roster.get("seasons") if isinstance(roster, dict) and isinstance(roster.get("seasons"), list) else [])
                )
                games_list = (
                    summary.get("games")
                    if isinstance(summary, dict) and isinstance(summary.get("games"), list)
                    else []
                )
                players_list = (
                    roster.get("players")
                    if isinstance(roster, dict) and isinstance(roster.get("players"), list)
                    else (roster if isinstance(roster, list) else [])
                )
                records_obj = (
                    roster.get("franchise_records")
                    if isinstance(roster, dict) and roster.get("franchise_records")
                    else (summary.get("franchise_records") if isinstance(summary, dict) else {})
                )
                if isinstance(miss_rec, dict) and (miss_rec.get("summary") or miss_rec.get("holdout_benchmark")):
                    miss_recovery_summary = {
                        "summary": miss_rec.get("summary") or {},
                        "holdout_benchmark": miss_rec.get("holdout_benchmark") or {},
                        "lessons_learned": miss_rec.get("lessons_learned") or [],
                        "all_in_readiness": miss_rec.get("all_in_readiness") or {},
                    }
                elif isinstance(summary, dict) and isinstance(summary.get("miss_recovery_benchmark"), dict):
                    miss_recovery_summary = summary.get("miss_recovery_benchmark") or {}
                else:
                    miss_recovery_summary = {}
                q_obj = build_collab_queue(fb, limit=60)
                resp_obj = {
                    "ok": True,
                    "summary": summary,
                    "seasons": seasons_list,
                    "games": games_list,
                    "roster": roster,
                    "players": players_list,
                    "opponents": opponents,
                    "franchise_records": records_obj or {},
                    "collab_queue": q_obj.get("items", []),
                    "benchmark": benchmark,
                    "miss_recovery_summary": miss_recovery_summary,
                    "collab_game_anchors": fb.get("collab_game_anchors") or {},
                    "collab_stats": q_obj.get("collab_stats") or compute_collab_stats(fb),
                }
            payload = json.dumps(resp_obj).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/miss_recovery":
            miss_rec = load_cached_json(
                os.path.join("data", "pbp_v2_miss_recovery_10g.json"),
                default_val={
                    "ok": False,
                    "status": "pending",
                    "summary": {},
                    "holdout_benchmark": {},
                    "lessons_learned": [],
                    "all_in_readiness": {},
                    "games": {},
                    "player_rollups_10g": {},
                },
            )
            if isinstance(miss_rec, dict):
                resp_miss = dict(miss_rec)
                if "ok" not in resp_miss:
                    resp_miss["ok"] = bool(resp_miss.get("summary") or resp_miss.get("games"))
            else:
                resp_miss = {"ok": False, "status": "invalid", "summary": {}, "games": {}}
            payload = json.dumps(resp_miss).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/pbp_benchmark":
            benchmark = load_cached_json(
                os.path.join("data", "pbp_v2_benchmark_results.json"),
                default_val={"ok": False, "status": "pending", "games": []},
            )
            payload = json.dumps(benchmark).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/collab_queue":
            try:
                limit_val = int((qs.get("limit") or ["60"])[0])
            except ValueError:
                limit_val = 60
            game_filter = ((qs.get("game") or [""])[0]).strip()
            include_verified = ((qs.get("include_verified") or ["0"])[0]).strip() in ("1", "true", "yes")
            fb = load_feedback()
            queue_resp = build_collab_queue(
                fb,
                limit=limit_val,
                game_filter=game_filter,
                include_verified=include_verified,
            )
            payload = json.dumps(queue_resp).encode("utf-8")
            self._send_bytes_response(200, "application/json; charset=utf-8", payload, cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/majestic":
            bundle_path = "majestic_games_bundle.json"
            if os.path.isfile(bundle_path):
                sig, raw_bytes, gz_bytes, file_len = _get_cached_file_bytes_and_gzip(bundle_path, include_raw=True)
                if raw_bytes is not None and sig is not None:
                    etag_val = f'W/"{sig[0]:x}-{sig[1]:x}"'
                    self._send_bytes_response(
                        200,
                        "application/json",
                        raw_bytes,
                        cache_control="no-cache",
                        allow_gzip=True,
                        etag=etag_val,
                        precompressed_gzip=gz_bytes,
                    )
                    return
            self._send_bytes_response(200, "application/json", b"{}", cache_control="no-cache", allow_gzip=True)
            return

        if parsed.path == "/api/feedback":
            data = load_feedback()
            payload = json.dumps(data).encode("utf-8")
            self._send_bytes_response(200, "application/json", payload, cache_control="no-cache", allow_gzip=True)
            return

        # ── Pickup Locations Hub & Progressive Player Re-ID GET APIs ──
        if parsed.path == "/api/pickup/locations":
            locs = pickup_hub.load_locations()
            sessions = pickup_hub.load_all_pickup_sessions()
            roster = load_crew_master_roster()
            norm_players = [
                pickup_hub.normalize_player_profile(k, v)
                for k, v in roster.items()
                if isinstance(v, dict)
            ]
            out_locs = []
            for slug, loc in locs.items():
                loc_sessions = [s for s in sessions if s.get("location_slug") == slug]
                loc_players = [p for p in norm_players if slug in (p.get("home_locations") or [])]
                item = dict(loc)
                item["session_count"] = len(loc_sessions)
                item["player_count"] = len(loc_players)
                item["latest_date"] = loc_sessions[0].get("date") if loc_sessions else ""
                out_locs.append(item)
            out_locs.sort(key=lambda x: (-x["session_count"], x["name"].lower()))
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "locations": out_locs}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/sessions":
            loc_filter = (qs.get("location") or [""])[0].strip()
            sessions = pickup_hub.load_all_pickup_sessions()
            if loc_filter:
                sessions = [s for s in sessions if s.get("location_slug") == loc_filter]
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "sessions": sessions}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/players":
            loc_filter = (qs.get("location") or [""])[0].strip()
            q_text = (qs.get("q") or [""])[0].strip()
            roster = load_crew_master_roster()
            players = [
                pickup_hub.normalize_player_profile(k, v)
                for k, v in roster.items()
                if isinstance(v, dict)
            ]
            if loc_filter:
                players = [p for p in players if loc_filter in (p.get("home_locations") or [])]
            if q_text:
                ql = q_text.lower()
                players = [
                    p for p in players
                    if ql in json.dumps(p).lower()
                ]
            def _player_sort_key(p):
                freq = (p.get("court_frequency") or {}).get(loc_filter, "regular") if loc_filter else "regular"
                freq_rank = 0 if freq == "regular" else (1 if freq == "sometimes" else 2)
                return (0 if p.get("name_status") == "unknown" else 1, freq_rank, p["name"].lower())
            players.sort(key=_player_sort_key)
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "players": players}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/players/suggest":
            q_text = (qs.get("q") or [""])[0].strip()
            loc_filter = (qs.get("location") or [""])[0].strip()
            roster = load_crew_master_roster()
            matches = pickup_hub.suggest_player_matches(roster, query_text=q_text, location_slug=loc_filter, limit=6)
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "matches": matches}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/reid_gallery":
            loc_filter = (qs.get("location") or [""])[0].strip()
            sess_filter = (qs.get("session_id") or [""])[0].strip()
            roster = load_crew_master_roster()
            dossier = pickup_hub.build_personal_reid_dossier(
                roster,
                location_slug=loc_filter,
                session_id=sess_filter,
            )
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, **dossier}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/triage":
            items = pickup_hub.load_triage_queue()
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "items": items}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/decade_audit":
            audit = pickup_hub.compute_decade_audit()
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, **audit}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/checked_ledger":
            grade_f = (qs.get("grade") or [""])[0].strip()
            summary = pickup_hub.get_checked_ledger_summary(grade_filter=grade_f)
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, **summary}).encode("utf-8"),
                cache_control="no-cache",
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/pickup/reconcile_status":
            st = pickup_hub.get_reconcile_status()
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, "state": st}).encode("utf-8"),
                cache_control="no-cache",
            )
            return

        if parsed.path.startswith("/api/pickup/media/"):
            rel_parts = parsed.path[len("/api/pickup/media/"):].split("/")
            if len(rel_parts) == 3 and all(re.match(r"^[A-Za-z0-9._-]+$", p) for p in rel_parts):
                media_path = os.path.join(pickup_hub.PICKUP_MEDIA_DIR, *rel_parts)
                if os.path.isfile(media_path):
                    ext = os.path.splitext(media_path)[1].lower()
                    if ext in (".mp4", ".mov", ".webm"):
                        self.serve_video_range(media_path)
                        return
                    ctype = "image/jpeg" if ext in (".jpg", ".jpeg") else ("image/png" if ext == ".png" else "application/octet-stream")
                    with open(media_path, "rb") as f:
                        self._send_bytes_response(200, ctype, f.read(), cache_control="public, max-age=86400")
                    return
            self.send_error(404, "Pickup media not found")
            return

        # ── Google Photos Picker API GET endpoints ──
        if parsed.path == "/api/gphotos/status":
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            host = self.headers.get("Host") or "localhost:8090"
            base_url = f"{proto}://{host}"
            status = pickup_hub.get_gphotos_status(base_url)
            self._send_bytes_response(
                200,
                "application/json",
                json.dumps({"ok": True, **status}).encode("utf-8"),
                cache_control="no-cache",
            )
            return

        if parsed.path == "/api/gphotos/auth/start":
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            host = self.headers.get("Host") or "localhost:8090"
            base_url = f"{proto}://{host}"
            loc_state = (qs.get("location") or ["campbell-park"])[0].strip()
            try:
                auth_url = pickup_hub.build_gphotos_auth_url(base_url, state=loc_state)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
                return
            self.send_response(302)
            self.send_header("Location", auth_url)
            self.end_headers()
            return

        if parsed.path == "/api/gphotos/auth/callback":
            code = (qs.get("code") or [""])[0].strip()
            state_loc = (qs.get("location") or qs.get("state") or [""])[0].strip()
            err = (qs.get("error") or [""])[0].strip()
            if err or not code:
                redir = f"/?tab=pickup&gphotos_error={urllib.parse.quote(err or 'missing_code')}"
                self.send_response(302)
                self.send_header("Location", redir)
                self.end_headers()
                return
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            host = self.headers.get("Host") or "localhost:8090"
            base_url = f"{proto}://{host}"
            try:
                pickup_hub.exchange_gphotos_code(code, base_url)
                redir = f"/?tab=pickup&location={urllib.parse.quote(state_loc)}&gphotos=connected" if state_loc else "/?tab=pickup&gphotos=connected"
            except Exception as exc:
                redir = f"/?tab=pickup&gphotos_error={urllib.parse.quote(str(exc)[:180])}"
            self.send_response(302)
            self.send_header("Location", redir)
            self.end_headers()
            return

        if parsed.path.startswith("/api/gphotos/sessions/"):
            picker_sid = parsed.path[len("/api/gphotos/sessions/"):].strip("/")
            try:
                res = pickup_hub.poll_picker_session(picker_sid)
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, **res}).encode("utf-8"), cache_control="no-cache")
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if parsed.path.startswith("/api/gphotos/import/"):
            job_id = parsed.path[len("/api/gphotos/import/"):].strip("/")
            job = pickup_hub.get_import_job(job_id)
            if not job:
                self._send_bytes_response(404, "application/json", json.dumps({"ok": False, "error": "Import job not found"}).encode("utf-8"), cache_control=None)
                return
            self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "job": job}).encode("utf-8"), cache_control="no-cache")
            return

        if parsed.path == "/api/export/gold_dataset":
            fb = load_feedback()
            export_obj = {
                "ok": True,
                "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "collab_stats": compute_collab_stats(fb),
                "collab_calibrations": fb.get("collab_calibrations") or {},
                "collab_game_anchors": fb.get("collab_game_anchors") or {},
                "collab_live_tags": fb.get("collab_live_tags") or {},
                "custom_plays": fb.get("custom_plays") or [],
                "plays": fb.get("plays") or {},
                "crew_roster_map": fb.get("crew_roster_map") or {},
                "crew_master_roster": fb.get("crew_master_roster") or {},
            }
            payload = json.dumps(export_obj, indent=2).encode("utf-8")
            self._send_bytes_response(
                200,
                "application/json; charset=utf-8",
                payload,
                cache_control="no-cache",
                extra_headers=[("Content-Disposition", 'attachment; filename="cpsn_gold_dataset.json"')],
                allow_gzip=True,
            )
            return

        if parsed.path == "/api/clip":
            if not self.is_authorized(qs):
                self.send_error(401, "Team Passcode Required to Download Clips")
                return
            try:
                center_sec = max(0.0, float(qs.get("s", ["0"])[0]))
                duration = max(1.0, min(60.0, float(qs.get("dur", ["11"])[0])))
            except ValueError:
                self.send_error(400, "Invalid clip timestamp or duration")
                return
            raw_name = qs.get("name", [""])[0]
            game_slug = qs.get("game", ["pickup"])[0]
            try:
                src_video = resolve_safe_game_video(game_slug)
            except ValueError as ve:
                self.send_error(400, str(ve))
                return
            except FileNotFoundError as fnf:
                self.send_error(404, str(fnf))
                return

            start_sec = max(0.0, center_sec - 6.0)
            mm = int(center_sec) // 60
            ss = int(center_sec) % 60
            known_slugs = {
                1385: "Josh_outlet_Kenny_walkoff_layup_10-31-26",
                1355: "Rock_to_Timor_clutch_jumper_10-31-26",
                1297: "Timor_steal_Damien_layup_10-31-26",
                2141: "Josh_missed_deep_3pt_10-31-26",
                2238: "Brian_bounce_runner_10-31-26",
                539: "Damien_steal_fastbreak_layup_10-31-26",
                378: "Game1_winner_layup_10-31-26",
                186: "Donnie_reverse_layup_10-31-26",
            }
            clean_name = re.sub(r"[^A-Za-z0-9_\-]+", "_", raw_name).strip("_")
            if not clean_name:
                if game_slug in ("pickup", "2026-10-31") and int(round(center_sec)) in known_slugs:
                    clean_name = known_slugs[int(round(center_sec))]
                else:
                    clean_name = f"bball_clip_{mm:02d}m{ss:02d}s"
            if clean_name.lower().endswith(".mp4"):
                clean_name = clean_name[:-4]
            out_name = f"{clean_name}.mp4"

            tmp_fd, tmp_path = tempfile.mkstemp(suffix=".mp4")
            os.close(tmp_fd)
            try:
                cmd = [
                    "ffmpeg", "-y",
                    "-ss", f"{start_sec:.2f}",
                    "-i", src_video,
                    "-t", f"{duration:.2f}",
                    "-c", "copy",
                    "-movflags", "+faststart",
                    tmp_path,
                ]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25, check=True)
                with open(tmp_path, "rb") as f:
                    clip_bytes = f.read()
                self._send_bytes_response(
                    200,
                    "video/mp4",
                    clip_bytes,
                    cache_control=None,
                    extra_headers=[("Content-Disposition", f'attachment; filename="{out_name}"')],
                    allow_gzip=False,
                )
            except subprocess.TimeoutExpired:
                self.send_error(504, "Clip extraction timed out")
            except Exception as e:
                self.send_error(500, f"Clip extraction failed: {e}")
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
            return

        return super().do_GET()

    def _read_json_post_body(self):
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            self._send_bytes_response(400, "application/json", json.dumps({"error": "Invalid Content-Length"}).encode("utf-8"), cache_control=None)
            return None
        if length < 0 or length > 1024 * 1024:
            self._send_bytes_response(413, "application/json", json.dumps({"error": "Payload too large (max 1 MB)"}).encode("utf-8"), cache_control=None)
            return None
        raw_bytes = self.rfile.read(length) if length > 0 else b"{}"
        try:
            raw_text = raw_bytes.decode("utf-8")
            parsed_body = json.loads(raw_text) if raw_text.strip() else {}
        except Exception:
            self._send_bytes_response(400, "application/json", json.dumps({"error": "Invalid JSON body"}).encode("utf-8"), cache_control=None)
            return None
        if not isinstance(parsed_body, dict):
            self._send_bytes_response(400, "application/json", json.dumps({"error": "JSON body must be an object"}).encode("utf-8"), cache_control=None)
            return None
        return parsed_body

    def do_POST(self):
        # ── Pickup Locations, Progressive Player Re-ID & Google Photos Picker POST APIs ──
        if self.path.startswith("/api/pickup/reconcile_media"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                deep = bool(body.get("deep_score", True))
                res = pickup_hub.reconcile_orphaned_media(deep_score=deep)
                self._send_bytes_response(
                    200,
                    "application/json",
                    json.dumps({"ok": True, **res}).encode("utf-8"),
                    cache_control=None,
                )
            except Exception as exc:
                self._send_bytes_response(
                    400,
                    "application/json",
                    json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"),
                    cache_control=None,
                )
            return

        if self.path.startswith("/api/pickup/locations"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                loc = pickup_hub.create_or_update_location(body)
                with _FEEDBACK_LOCK:
                    log_dir = os.path.dirname(os.path.abspath(JSONL_LOG_FILE)) or "."
                    os.makedirs(log_dir, exist_ok=True)
                    with open(JSONL_LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps({
                            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "event": "pickup_location_created",
                            "location_slug": loc["slug"],
                            "name": loc["name"],
                        }) + "\n")
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "location": loc}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/sessions"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                if body.get("action") == "add_entity":
                    sid = str(body.get("session_id") or "").strip()
                    ent = pickup_hub.add_unassigned_entity(sid, body.get("entity") or body)
                    self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "entity": ent}).encode("utf-8"), cache_control=None)
                else:
                    sess = pickup_hub.save_pickup_session(body)
                    self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "session": sess}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/clips/grade"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                entry, log_entry = pickup_hub.grade_clip(body)
                with _FEEDBACK_LOCK:
                    log_dir = os.path.dirname(os.path.abspath(JSONL_LOG_FILE)) or "."
                    os.makedirs(log_dir, exist_ok=True)
                    with open(JSONL_LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps(log_entry) + "\n")
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "entry": entry}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/triage/resolve"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                resolved, log_entry = pickup_hub.resolve_triage_item(
                    str(body.get("item_id") or "").strip(),
                    str(body.get("decision") or "skip_family").strip(),
                    location_slug=str(body.get("location_slug") or "").strip(),
                    sport=str(body.get("sport") or "").strip(),
                    new_location_name=str(body.get("new_location_name") or "").strip(),
                )
                with _FEEDBACK_LOCK:
                    log_dir = os.path.dirname(os.path.abspath(JSONL_LOG_FILE)) or "."
                    os.makedirs(log_dir, exist_ok=True)
                    with open(JSONL_LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps(log_entry) + "\n")
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "item": resolved}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/triage"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                raw_items = body.get("items") if isinstance(body.get("items"), list) else [body]
                queue = pickup_hub.score_and_enqueue_triage_items(raw_items)
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "count": len(raw_items), "items": queue}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/players/merge"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                with _FEEDBACK_LOCK:
                    fb = load_feedback()
                    roster = dict(fb.get("crew_master_roster") or load_crew_master_roster())
                    merged, log_entry = pickup_hub.merge_player_profiles(
                        roster,
                        str(body.get("source_key") or "").strip(),
                        str(body.get("target_key") or "").strip(),
                        author=str(body.get("author") or "Nick").strip(),
                    )
                    fb["crew_master_roster"] = roster
                    save_feedback(fb, log_entry=log_entry)
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "player": merged}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/pickup/players"):
            body = self._read_json_post_body()
            if body is None:
                return
            try:
                with _FEEDBACK_LOCK:
                    fb = load_feedback()
                    roster = dict(fb.get("crew_master_roster") or load_crew_master_roster())
                    updated, log_entry = pickup_hub.upsert_player_clarification(roster, body)
                    fb["crew_master_roster"] = roster
                    save_feedback(fb, log_entry=log_entry)
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "player": updated}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/gphotos/config"):
            body = self._read_json_post_body()
            if body is None:
                return
            cid = str(body.get("client_id") or "").strip()
            csec = str(body.get("client_secret") or "").strip()
            if not cid or not csec:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": "Both client_id and client_secret are required."}).encode("utf-8"), cache_control=None)
                return
            pickup_hub.save_gphotos_oauth_config(cid, csec)
            self._send_bytes_response(200, "application/json", json.dumps({"ok": True}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/gphotos/sessions"):
            try:
                sess = pickup_hub.create_picker_session()
                self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "session": sess}).encode("utf-8"), cache_control=None)
            except Exception as exc:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/gphotos/import"):
            body = self._read_json_post_body()
            if body is None:
                return
            loc_slug = str(body.get("location_slug") or "campbell-park").strip()
            title = str(body.get("session_title") or "").strip()
            sdate = str(body.get("session_date") or "").strip()
            items = body.get("items") or []
            if not isinstance(items, list) or not items:
                self._send_bytes_response(400, "application/json", json.dumps({"ok": False, "error": "No media items provided to import."}).encode("utf-8"), cache_control=None)
                return
            def _log_ingest(entry):
                with _FEEDBACK_LOCK:
                    log_dir = os.path.dirname(os.path.abspath(JSONL_LOG_FILE)) or "."
                    os.makedirs(log_dir, exist_ok=True)
                    with open(JSONL_LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps(entry) + "\n")
            job = pickup_hub.start_gphotos_import_job(loc_slug, title, sdate, items, log_callback=_log_ingest)
            self._send_bytes_response(200, "application/json", json.dumps({"ok": True, "job": job}).encode("utf-8"), cache_control=None)
            return

        if self.path.startswith("/api/auth"):
            body = self._read_json_post_body()
            if body is None:
                return
            pw = str(body.get("passcode") or "").strip().lower()
            if pw == TEAM_PASSCODE:
                resp = json.dumps({"ok": True}).encode("utf-8")
                self._send_bytes_response(
                    200,
                    "application/json",
                    resp,
                    cache_control=None,
                    extra_headers=[("Set-Cookie", AUTH_COOKIE_HEADER)],
                    allow_gzip=True,
                )
            else:
                resp = json.dumps({"ok": False, "error": "Invalid team passcode"}).encode("utf-8")
                self._send_bytes_response(401, "application/json", resp, cache_control=None, allow_gzip=True)
            return

        if self.path.startswith("/api/feedback"):
            body = self._read_json_post_body()
            if body is None:
                return
            action = str(body.get("action") or "").strip()
            target_sid = str(body.get("game_slug") or body.get("session_id") or "").strip()
            allow_pickup_unauthed = (
                action in _PICKUP_FEEDBACK_ACTIONS
                and _is_pickup_feedback_target(target_sid)
            )
            if not self.is_authorized() and not allow_pickup_unauthed:
                resp = json.dumps({"error": "Team passcode required"}).encode("utf-8")
                self._send_bytes_response(401, "application/json", resp, cache_control=None, allow_gzip=True)
                return
            with _FEEDBACK_LOCK:
                data = load_feedback()

                play_key = str(body.get("play_key") or "")
                now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

                if play_key and play_key not in data["plays"]:
                    data["plays"][play_key] = {
                        "accurate_votes": 0,
                        "wrong_votes": 0,
                        "fire_votes": 0,
                        "notes": [],
                    }

                log_entry = None

                if action == "vote_play" and play_key:
                    vote_type = body.get("vote")
                    if vote_type == "accurate":
                        data["plays"][play_key]["accurate_votes"] += 1
                    elif vote_type == "wrong":
                        data["plays"][play_key]["wrong_votes"] += 1
                    elif vote_type == "fire":
                        data["plays"][play_key]["fire_votes"] = data["plays"][play_key].get("fire_votes", 0) + 1
                    log_entry = {
                        "timestamp": now_iso,
                        "session_id": body.get("session_id") or "2026-10-31",
                        "dataset_split": "eval_benchmark" if vote_type == "wrong" else "verified_train",
                        "event": "vote_play",
                        "play_key": play_key,
                        "vote": vote_type,
                        "ai_original": body.get("ai_original"),
                    }

                elif action == "add_note" and play_key:
                    note_id = f"note_{int(time.time() * 1000)}"
                    note = {
                        "id": note_id,
                        "author": str(body.get("author") or "").strip() or "Anonymous Baller",
                        "issue_type": body.get("issue_type") or "Wrong Player / Stat",
                        "claimed_player": str(body.get("claimed_player") or "").strip(),
                        "comment": str(body.get("comment") or "").strip(),
                        "facts_votes": 0,
                        "cap_votes": 0,
                        "created_at": now_iso,
                    }
                    data["plays"][play_key]["notes"].append(note)
                    data["plays"][play_key]["wrong_votes"] += 1
                    log_entry = {
                        "timestamp": now_iso,
                        "session_id": body.get("session_id") or "2026-10-31",
                        "dataset_split": "hard_negative_eval_and_train",
                        "event": "play_correction",
                        "play_key": play_key,
                        "video_seconds": body.get("video_seconds"),
                        "ai_original": body.get("ai_original"),
                        "user_correction": note,
                    }

                elif action == "vote_note" and play_key:
                    note_id = body.get("note_id")
                    vote_type = body.get("vote")
                    for n in data["plays"][play_key]["notes"]:
                        if n["id"] == note_id:
                            if vote_type == "facts":
                                n["facts_votes"] = n.get("facts_votes", 0) + 1
                            elif vote_type == "cap":
                                n["cap_votes"] = n.get("cap_votes", 0) + 1
                            log_entry = {
                                "timestamp": now_iso,
                                "session_id": body.get("session_id") or "2026-10-31",
                                "event": "peer_verification_vote",
                                "play_key": play_key,
                                "note_id": note_id,
                                "vote": vote_type,
                                "facts_votes": n["facts_votes"],
                                "cap_votes": n["cap_votes"],
                            }
                            break

                elif action == "add_missing_play":
                    try:
                        sec = int(float(body.get("video_seconds") or 0))
                    except (TypeError, ValueError):
                        sec = 0
                    mm = sec // 60
                    ss = sec % 60
                    sess_id = str(body.get("session_id") or "2026-10-31").strip() or "2026-10-31"
                    custom_play = {
                        "id": f"custom_{int(time.time() * 1000)}",
                        "session_id": sess_id,
                        "s": sec,
                        "t": f"{mm:02d}:{ss:02d}",
                        "g": body.get("segment") or "G2",
                        "hoop": body.get("hoop") or "Near",
                        "player": body.get("player") or "Unknown Player",
                        "event_type": body.get("event_type") or "MADE",
                        "desc": str(body.get("desc") or "").strip(),
                        "author": str(body.get("author") or "").strip() or "Anonymous Baller",
                        "created_at": now_iso,
                    }
                    data["custom_plays"].append(custom_play)
                    log_entry = {
                        "timestamp": now_iso,
                        "session_id": sess_id,
                        "dataset_split": "recall_failure_eval",
                        "event": "missing_play_added",
                        "custom_play": custom_play,
                    }

                elif action == "map_crew_player":
                    visual_id = str(body.get("visual_id") or "").strip()
                    real_name = str(body.get("real_name") or "").strip()
                    traits = str(body.get("traits") or "").strip()
                    footwear_gear = str(body.get("footwear_gear") or "").strip()
                    session_id = str(body.get("session_id") or "2026-10-31").strip() or "2026-10-31"
                    if visual_id and real_name:
                        data["crew_roster_map"][visual_id] = {
                            "real_name": real_name,
                            "traits": traits,
                            "footwear_gear": footwear_gear,
                            "updated_at": now_iso,
                        }
                        if "crew_master_roster" not in data or not isinstance(data["crew_master_roster"], dict):
                            data["crew_master_roster"] = load_crew_master_roster()
                        existing_master = data["crew_master_roster"].get(real_name, {})
                        outfit_hist = dict(existing_master.get("outfit_history") or {})
                        prev_session_outfits = outfit_hist.get(session_id, [])
                        if isinstance(prev_session_outfits, str):
                            prev_session_outfits = [prev_session_outfits] if prev_session_outfits else []
                        elif not isinstance(prev_session_outfits, list):
                            prev_session_outfits = []
                        if visual_id not in prev_session_outfits:
                            prev_session_outfits.append(visual_id)
                        outfit_hist[session_id] = prev_session_outfits

                        bio = dict(existing_master.get("biometric_anchors") or {})
                        if footwear_gear:
                            bio["footwear_and_gear"] = footwear_gear

                        data["crew_master_roster"][real_name] = {
                            "player_id": existing_master.get("player_id", f"crew_{real_name.lower().replace(' ', '_')}"),
                            "name": real_name,
                            "permanent_traits": traits or existing_master.get("permanent_traits", ""),
                            "biometric_anchors": bio,
                            "default_team_role": existing_master.get("default_team_role", "Crew Regular"),
                            "outfit_history": outfit_hist,
                            "updated_at": now_iso,
                        }
                        log_entry = {
                            "timestamp": now_iso,
                            "session_id": session_id,
                            "dataset_split": "reid_gallery_train",
                            "event": "crew_identity_mapping",
                            "visual_id": visual_id,
                            "real_name": real_name,
                            "traits": traits,
                            "footwear_gear": footwear_gear,
                        }

                elif action == "update_session_metadata":
                    if "session_metadata" not in data:
                        data["session_metadata"] = {}
                    data["session_metadata"]["game_format"] = body.get("game_format", "5v5_full_court")
                    data["session_metadata"]["camera_angle"] = body.get("camera_angle", "corner_elevated")
                    if "hoop_rois_4k" in body:
                        data["session_metadata"]["hoop_rois_4k"] = body["hoop_rois_4k"]
                    data["session_metadata"]["updated_at"] = now_iso
                    log_entry = {
                        "timestamp": now_iso,
                        "session_id": body.get("session_id", "2026-10-31"),
                        "event": "session_metadata_updated",
                        "game_format": data["session_metadata"]["game_format"],
                        "camera_angle": data["session_metadata"]["camera_angle"],
                        "hoop_rois_4k": data["session_metadata"].get("hoop_rois_4k"),
                    }

                last_action_result = None

                if action in ("collab_calibrate", "collab_calibrate_play"):
                    session_id = str(body.get("game_slug") or body.get("session_id") or "2026-10-31").strip()
                    pkey = str(body.get("play_key") or "").strip()
                    if session_id and pkey:
                        if "collab_calibrations" not in data or not isinstance(data["collab_calibrations"], dict):
                            data["collab_calibrations"] = {}
                        if session_id not in data["collab_calibrations"]:
                            data["collab_calibrations"][session_id] = {}
                        prev_cal = dict(data["collab_calibrations"][session_id].get(pkey) or {})
                        v_player = (
                            body.get("verified_player")
                            if body.get("verified_player") is not None
                            else body.get("player", prev_cal.get("verified_player", prev_cal.get("player", "")))
                        )
                        v_assist = (
                            body.get("verified_assist")
                            if body.get("verified_assist") is not None
                            else body.get("assist_player", prev_cal.get("verified_assist", prev_cal.get("assist_player", "")))
                        )
                        v_action = (
                            body.get("verified_action")
                            if body.get("verified_action") is not None
                            else body.get("action_label", prev_cal.get("verified_action", ""))
                        )
                        v_splash = (
                            body.get("splash_s")
                            if body.get("splash_s") is not None
                            else body.get("calibrated_s", prev_cal.get("splash_s", prev_cal.get("calibrated_s")))
                        )
                        raw_shot_res = (
                            body.get("verified_shot_result")
                            if body.get("verified_shot_result") is not None
                            else body.get("shot_result", prev_cal.get("verified_shot_result"))
                        )
                        v_shot_res = None
                        if raw_shot_res is not None and str(raw_shot_res).strip() != "":
                            cand_res = str(raw_shot_res).strip().upper()
                            v_shot_res = cand_res if cand_res in ("MISS", "MAKE") else prev_cal.get("verified_shot_result")
                        raw_shot_val = (
                            body.get("verified_shot_value")
                            if body.get("verified_shot_value") is not None
                            else body.get("shot_value", prev_cal.get("verified_shot_value"))
                        )
                        v_shot_val = prev_cal.get("verified_shot_value")
                        if raw_shot_val is not None and str(raw_shot_val).strip() != "":
                            try:
                                cand_val = int(raw_shot_val)
                                if cand_val in (1, 2, 3):
                                    v_shot_val = cand_val
                            except Exception:
                                pass
                        if not v_action and v_shot_res in ("MISS", "MAKE") and v_shot_val in (2, 3):
                            v_action = f"{v_shot_val}-pt FG {'Missed' if v_shot_res == 'MISS' else 'Made'}"
                        new_cal = {
                            "play_key": pkey,
                            "status": body.get("status", prev_cal.get("status", "verified")),
                            "verified_player": v_player,
                            "player": v_player,
                            "verified_assist": v_assist,
                            "assist_player": v_assist,
                            "verified_action": v_action,
                            "verified_shot_result": v_shot_res,
                            "verified_shot_value": v_shot_val,
                            "start_s": body.get("start_s", prev_cal.get("start_s")),
                            "splash_s": v_splash,
                            "calibrated_s": v_splash,
                            "orig_s": body.get("orig_s", prev_cal.get("orig_s")),
                            "led_clock": body.get("led_clock", prev_cal.get("led_clock", "")),
                            "note": str(body.get("note") or prev_cal.get("note") or "").strip(),
                            "contributor": str(body.get("contributor") or prev_cal.get("contributor") or "Team Reviewer").strip(),
                            "updated_at": now_iso,
                        }
                        data["collab_calibrations"][session_id][pkey] = new_cal
                        drift_s = None
                        if new_cal.get("splash_s") is not None and new_cal.get("orig_s") is not None:
                            try:
                                drift_s = round(float(new_cal["splash_s"]) - float(new_cal["orig_s"]), 2)
                            except Exception:
                                drift_s = None
                        log_entry = {
                            "timestamp": now_iso,
                            "session_id": session_id,
                            "game_slug": session_id,
                            "dataset_split": "collab_gold_verified",
                            "event": action,
                            "play_key": pkey,
                            "drift_delta_s": drift_s,
                            "calibration": new_cal,
                        }
                        last_action_result = {
                            "ok": True,
                            "action": action,
                            "game_slug": session_id,
                            "play_key": pkey,
                            "verified_player": v_player,
                            "verified_shot_result": v_shot_res,
                            "verified_shot_value": v_shot_val,
                            "splash_s": v_splash,
                            "drift_delta_s": drift_s,
                        }

                elif action in ("collab_anchor_game", "reset_collab_anchor_game"):
                    game_slug = str(body.get("game_slug") or body.get("session_id") or "").strip()
                    if "collab_game_anchors" not in data or not isinstance(data["collab_game_anchors"], dict):
                        data["collab_game_anchors"] = {}

                    if action == "reset_collab_anchor_game" and game_slug:
                        removed = data["collab_game_anchors"].pop(game_slug, None)
                        log_entry = {
                            "timestamp": now_iso,
                            "session_id": game_slug,
                            "game_slug": game_slug,
                            "event": "reset_collab_anchor_game",
                            "removed_anchor": removed,
                        }
                        last_action_result = {
                            "ok": True,
                            "action": "reset_collab_anchor_game",
                            "game_slug": game_slug,
                        }
                    elif game_slug:
                        period_raw = str(body.get("part") or body.get("period") or body.get("half") or "P1").strip().lower()
                        is_p2 = ("2" in period_raw) or ("h2" in period_raw)

                        bundle = load_cached_json("majestic_games_bundle.json", default_val={})
                        g_obj = (bundle.get(game_slug) or {}) if isinstance(bundle, dict) else {}
                        cfg = (g_obj.get("config") or {}) if isinstance(g_obj, dict) else {}
                        events = (g_obj.get("events") or []) if isinstance(g_obj, dict) else []

                        raw_tipoff = body.get(
                            "new_tipoff_sec",
                            body.get("tipoff_s", body.get("tipoff_sec", body.get("video_seconds", body.get("anchor_s")))),
                        )
                        raw_orig = body.get(
                            "orig_tipoff_sec",
                            body.get("orig_tipoff_s", body.get("expected_tipoff_s")),
                        )
                        raw_delta = body.get("delta_sec", body.get("delta_s"))

                        if raw_orig is None:
                            if is_p2:
                                if cfg.get("p2_tipoff_sec") is not None:
                                    raw_orig = float(cfg.get("p2_tipoff_sec"))
                                elif cfg.get("p2_first_sec") is not None:
                                    raw_orig = float(cfg.get("p2_first_sec"))
                                else:
                                    p2_evs = [e for e in events if isinstance(e, dict) and "2nd" in str(e.get("period") or "").lower() and e.get("s") is not None]
                                    raw_orig = float(p2_evs[0]["s"]) if p2_evs else 1200.0
                            else:
                                if cfg.get("tipoff_sec") is not None:
                                    raw_orig = float(cfg.get("tipoff_sec"))
                                elif cfg.get("p1_first_sec") is not None:
                                    raw_orig = float(cfg.get("p1_first_sec"))
                                else:
                                    p1_evs = [e for e in events if isinstance(e, dict) and e.get("s") is not None]
                                    raw_orig = float(p1_evs[0]["s"]) if p1_evs else 0.0

                        orig_tipoff_s = round(float(raw_orig or 0.0), 2)
                        if raw_delta is not None and raw_tipoff is None:
                            delta_s = round(float(raw_delta), 2)
                            tipoff_s = max(0.0, round(orig_tipoff_s + delta_s, 2))
                        elif raw_tipoff is not None:
                            tipoff_s = max(0.0, round(float(raw_tipoff), 2))
                            delta_s = round(float(raw_delta), 2) if raw_delta is not None else round(tipoff_s - orig_tipoff_s, 2)
                        else:
                            tipoff_s = orig_tipoff_s
                            delta_s = 0.0

                        prev_anchor = dict(data["collab_game_anchors"].get(game_slug) or {})
                        contributor = str(body.get("contributor") or prev_anchor.get("contributor") or "Team Reviewer").strip()
                        yt_id = str(body.get("yt_id") or cfg.get("yt_id") or prev_anchor.get("yt_id") or "").strip()
                        shifted_cnt = len(events)

                        p1_tip = prev_anchor.get("tipoff_s", tipoff_s) if is_p2 else tipoff_s
                        p1_orig = prev_anchor.get("orig_tipoff_s", orig_tipoff_s) if is_p2 else orig_tipoff_s
                        p1_del = prev_anchor.get("delta_s", delta_s) if is_p2 else delta_s
                        p2_tip = tipoff_s if is_p2 else prev_anchor.get("p2_tipoff_s")
                        p2_orig = orig_tipoff_s if is_p2 else prev_anchor.get("p2_orig_tipoff_s")
                        p2_del = delta_s if is_p2 else prev_anchor.get("p2_delta_s")

                        anchor_record = {
                            "game_slug": game_slug,
                            "part": "P2" if is_p2 else "P1",
                            "tipoff_s": p1_tip,
                            "new_tipoff_sec": p1_tip,
                            "orig_tipoff_s": p1_orig,
                            "orig_tipoff_sec": p1_orig,
                            "delta_s": p1_del,
                            "delta_sec": p1_del,
                            "p2_tipoff_s": p2_tip,
                            "p2_new_tipoff_sec": p2_tip,
                            "p2_orig_tipoff_s": p2_orig,
                            "p2_orig_tipoff_sec": p2_orig,
                            "p2_delta_s": p2_del,
                            "p2_delta_sec": p2_del,
                            "yt_id": yt_id,
                            "shifted_events_count": shifted_cnt,
                            "contributor": contributor,
                            "note": str(body.get("note") or prev_anchor.get("note") or "").strip(),
                            "updated_at": now_iso,
                        }
                        data["collab_game_anchors"][game_slug] = anchor_record
                        log_entry = {
                            "timestamp": now_iso,
                            "session_id": game_slug,
                            "game_slug": game_slug,
                            "dataset_split": "collab_gold_game_anchor",
                            "event": "collab_anchor_game",
                            "period": "P2" if is_p2 else "P1",
                            "tipoff_s": tipoff_s,
                            "orig_tipoff_s": orig_tipoff_s,
                            "delta_s": delta_s,
                            "shifted_events_count": shifted_cnt,
                            "yt_id": yt_id,
                            "contributor": contributor,
                        }
                        last_action_result = {
                            "ok": True,
                            "action": "collab_anchor_game",
                            "game_slug": game_slug,
                            "period": "P2" if is_p2 else "P1",
                            "tipoff_s": tipoff_s,
                            "new_tipoff_sec": tipoff_s,
                            "orig_tipoff_s": orig_tipoff_s,
                            "orig_tipoff_sec": orig_tipoff_s,
                            "delta_s": delta_s,
                            "delta_sec": delta_s,
                            "shifted_events_count": shifted_cnt,
                        }

                elif action == "collab_tag_live":
                    session_id = str(body.get("game_slug") or body.get("session_id") or "2026-10-31").strip()
                    sec = round(float(body.get("video_seconds") or 0), 1)
                    mm = int(sec) // 60
                    ss = int(sec) % 60
                    if "collab_live_tags" not in data or not isinstance(data["collab_live_tags"], dict):
                        data["collab_live_tags"] = {}
                    if session_id not in data["collab_live_tags"]:
                        data["collab_live_tags"][session_id] = []
                    linked_key = str(body.get("linked_opp_play_key") or "").strip()
                    existing_idx = None
                    if linked_key:
                        for idx_t, t_item in enumerate(data["collab_live_tags"][session_id]):
                            if str(t_item.get("linked_opp_play_key") or "") == linked_key:
                                existing_idx = idx_t
                                break
                    tag_id = (
                        data["collab_live_tags"][session_id][existing_idx]["id"]
                        if existing_idx is not None
                        else f"ctag_{int(time.time() * 1000)}"
                    )
                    play_sec = max(0, int(round(sec if linked_key else sec - 3.5)))
                    p_mm = int(play_sec) // 60
                    p_ss = int(play_sec) % 60
                    act_type = body.get("action_type") or "3-pt FG Made"
                    tag_obj = {
                        "id": tag_id,
                        "s": play_sec,
                        "splash_s": sec,
                        "t": f"{p_mm:02d}:{p_ss:02d}" if linked_key else f"{mm:02d}:{ss:02d}",
                        "player": str(body.get("player") or "Unassigned (Team)").strip(),
                        "action_type": act_type,
                        "pts_added": int(body.get("pts_added") if body.get("pts_added") is not None else (3 if "3-pt" in str(act_type) else (2 if "2-pt" in str(act_type) else 0))),
                        "contributor": str(body.get("contributor") or "Team Reviewer").strip(),
                        "note": str(body.get("note") or "").strip(),
                        "linked_opp_play_key": linked_key,
                        "opp_offender": str(body.get("opp_offender") or "").strip(),
                        "score_str": str(body.get("score_str") or "").strip(),
                        "seg_label": str(body.get("seg_label") or "").strip(),
                        "hoop": str(body.get("hoop") or "").strip(),
                        "created_at": now_iso,
                    }
                    if existing_idx is not None:
                        data["collab_live_tags"][session_id][existing_idx] = tag_obj
                    else:
                        data["collab_live_tags"][session_id].append(tag_obj)
                    log_entry = {
                        "timestamp": now_iso,
                        "session_id": session_id,
                        "dataset_split": "collab_live_crowd_tags",
                        "event": "collab_tag_live",
                        "tag": tag_obj,
                    }

                elif action == "remove_collab_live_tag":
                    session_id = str(body.get("game_slug") or body.get("session_id") or "2026-10-31").strip()
                    tag_id = str(body.get("tag_id") or "").strip()
                    linked_key = str(body.get("linked_opp_play_key") or "").strip()
                    if "collab_live_tags" in data and isinstance(data["collab_live_tags"], dict) and session_id in data["collab_live_tags"]:
                        before_list = data["collab_live_tags"][session_id]
                        data["collab_live_tags"][session_id] = [
                            t for t in before_list
                            if not (
                                (tag_id and str(t.get("id") or "") == tag_id)
                                or (linked_key and str(t.get("linked_opp_play_key") or "") == linked_key)
                            )
                        ]
                        log_entry = {
                            "timestamp": now_iso,
                            "session_id": session_id,
                            "event": "remove_collab_live_tag",
                            "tag_id": tag_id,
                            "linked_opp_play_key": linked_key,
                        }

                save_feedback(data, log_entry)
                resp_data = dict(data)
                resp_data["collab_stats"] = compute_collab_stats(data)
                if last_action_result is not None:
                    resp_data["last_action_result"] = last_action_result
            payload = json.dumps(resp_data).encode("utf-8")
            self._send_bytes_response(200, "application/json", payload, cache_control=None, allow_gzip=True)
            return

        self.send_error(404, "Endpoint not found")

    def _is_blocked_static_path(self, url_path, fs_path):
        clean_url = (url_path or "").split("?", 1)[0]
        parts = [p for p in clean_url.split("/") if p]
        if any(p.startswith(".") for p in parts):
            return True
        fname = os.path.basename(fs_path or clean_url).lower()
        ext = os.path.splitext(fname)[1].lower()
        if ext in (".py", ".pyc", ".pyo", ".jsonl", ".md", ".sh", ".bat", ".ps1", ".yml", ".yaml", ".log", ".tmp"):
            return True
        if fname in ("dockerfile", "training_feedback.json", "training_corrections.jsonl", "crew_master_roster.json"):
            return True
        return False

    def send_head(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        force_download = qs.get("download", ["0"])[0] == "1"
        is_miss_sheet = parsed.path.startswith("/data/vlm_miss_sheets/")
        cache_ctrl = "public, max-age=86400" if is_miss_sheet else "no-cache"

        if parsed.path.startswith("/majestic_games/") and parsed.path.endswith(".mp4"):
            fname = os.path.basename(parsed.path)
            stem = fname[:-4]
            if not SAFE_SLUG_RE.fullmatch(stem):
                self.send_error(400, "Invalid video filename")
                return None
            sub_dir = "reels/" if "/reels/" in parsed.path else ""
            if IS_CLOUD_RUN:
                self.send_response(302)
                self.send_header("Location", f"https://storage.googleapis.com/basketball-highlights-store/majestic/{sub_dir}{fname}")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                return None
            oct_path = os.path.join("majestic_oct2026", fname)
            wtn_path = os.path.join("majestic_wtn", fname)
            c7_path = os.path.join("majestic_crew7", fname)
            reel_path = os.path.join("majestic_games", "reels", fname)
            if os.path.exists(oct_path):
                path = oct_path
            elif os.path.exists(wtn_path):
                path = wtn_path
            elif os.path.exists(c7_path):
                path = c7_path
            elif os.path.exists(reel_path):
                path = reel_path
            else:
                path = os.path.join("majestic_games", fname)
        elif is_miss_sheet:
            fname = os.path.basename(parsed.path)
            if not re.fullmatch(r"[A-Za-z0-9._\-]+\.(?:jpg|jpeg|png|webp)", fname, re.IGNORECASE):
                self.send_error(400, "Invalid contact sheet filename")
                return None
            path = os.path.join("data", "vlm_miss_sheets", fname)
        elif parsed.path.endswith("20261031_full_game.mp4"):
            if IS_CLOUD_RUN:
                # Redirect video streaming & download requests on Cloud Run directly to Google Cloud Storage Edge CDN
                # so browser HTTP 206 byte-ranges never hit Cloud Run's 32 MB limit or GCS FUSE stale file handles.
                self.send_response(302)
                self.send_header("Location", PUBLIC_GCS_VIDEO_URL)
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                return None
            path = VIDEO_FILE if os.path.exists(VIDEO_FILE) else self.translate_path(parsed.path)
        else:
            path = self.translate_path(parsed.path)

        if self._is_blocked_static_path(parsed.path, path):
            self.send_error(403, "Forbidden")
            return None

        if os.path.isdir(path):
            if parsed.path.endswith("/"):
                for index_name in ("index.html", "index.htm"):
                    index_cand = os.path.join(path, index_name)
                    if os.path.isfile(index_cand):
                        path = index_cand
                        break
            if os.path.isdir(path):
                return super().send_head()
        ctype = self.guess_type(path)
        try:
            f = open(path, "rb")
        except OSError:
            self.send_error(404, "File not found")
            return None

        fs = os.fstat(f.fileno())
        file_len = fs.st_size
        range_header = self.headers.get("Range")

        if range_header and not force_download:
            m = re.match(r"bytes=(\d+)-(\d*)", range_header)
            if m:
                start = int(m.group(1))
                if m.group(2):
                    end = int(m.group(2))
                else:
                    end = min(start + MAX_RANGE_CHUNK - 1, file_len - 1) if IS_CLOUD_RUN else (file_len - 1)
                if start >= file_len:
                    f.close()
                    self.send_error(416, "Requested Range Not Satisfiable")
                    return None
                end = min(end, file_len - 1)
                length = end - start + 1

                self.send_response(206)
                self.send_header("Content-type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_len}")
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", cache_ctrl)
                self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
                self._send_security_headers()
                self.end_headers()
                f.seek(start)
                self._range_remaining = length
                return f

        compressible = (not force_download) and (file_len > GZIP_MIN_BYTES) and _is_compressible_type(ctype, path)
        wants_gzip = compressible and _client_accepts_gzip(self.headers)
        base_etag = f'W/"{fs.st_mtime_ns:x}-{file_len:x}"'
        eff_etag = f'W/"{fs.st_mtime_ns:x}-{file_len:x}-gz"' if wants_gzip else base_etag

        if not force_download and _etag_matches(self.headers.get("If-None-Match"), eff_etag):
            f.close()
            self.send_response(304)
            self.send_header("ETag", eff_etag)
            self.send_header("Cache-Control", cache_ctrl)
            if compressible:
                self.send_header("Vary", "Accept-Encoding")
            self._send_security_headers()
            self.end_headers()
            return None

        if wants_gzip:
            _, _, gz_bytes, _ = _get_cached_file_bytes_and_gzip(path, st=fs, include_raw=False)
            if gz_bytes:
                f.close()
                self.send_response(200)
                self.send_header("Content-type", ctype)
                self.send_header("ETag", eff_etag)
                self.send_header("Vary", "Accept-Encoding")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(gz_bytes)))
                self.send_header("Cache-Control", cache_ctrl)
                self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
                self._send_security_headers()
                self.end_headers()
                self._range_remaining = len(gz_bytes)
                return io.BytesIO(gz_bytes)

        self.send_response(200)
        self.send_header("Content-type", ctype)
        if force_download:
            self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.send_header("ETag", base_etag)
        if compressible:
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(file_len))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", cache_ctrl)
        self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
        self._send_security_headers()
        self.end_headers()
        self._range_remaining = file_len
        return f

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_range_remaining", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        bufsize = 64 * 1024
        try:
            while remaining > 0:
                chunk = source.read(min(bufsize, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    port = int(os.environ.get("PORT", "8080"))
    host = "0.0.0.0" if IS_CLOUD_RUN or "PORT" in os.environ else "127.0.0.1"
    server = ThreadingHTTPServer((host, port), RangeAndFeedbackHandler)
    print(f"Serving ESPN Film Room + Highlight Clip Downloader + Training API on http://{host}:{port}")
    server.serve_forever()

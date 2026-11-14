import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import parse_qs, urlparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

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
                            merged = dict(roster[k])
                            merged.update(v)
                            if "biometric_anchors" in roster[k] and "biometric_anchors" not in v:
                                merged["biometric_anchors"] = roster[k]["biometric_anchors"]
                            roster[k] = merged
                        else:
                            roster[k] = v
        except Exception:
            pass
    return roster


def save_crew_master_roster(roster):
    try:
        with open(CREW_MASTER_FILE, "w", encoding="utf-8") as f:
            json.dump(roster, f, indent=2)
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
            # Merge global persistent crew_master_roster so all regular ballers are always present
            master = load_crew_master_roster()
            if isinstance(loaded.get("crew_master_roster"), dict):
                master.update(loaded["crew_master_roster"])
            loaded["crew_master_roster"] = master
            return loaded
    except Exception:
        return default_data


def save_feedback(data, log_entry=None):
    if "crew_master_roster" in data and isinstance(data["crew_master_roster"], dict):
        save_crew_master_roster(data["crew_master_roster"])
    with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    if log_entry:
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
        cached = _JSON_MTIME_CACHE.get(abs_path)
        if cached and cached[0] == sig:
            return cached[1]
        with open(abs_path, "r", encoding="utf-8") as f:
            parsed = json.load(f)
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
    if not raw or raw == "pickup":
        return VIDEO_FILE if (not IS_CLOUD_RUN and os.path.exists(VIDEO_FILE)) else PUBLIC_GCS_VIDEO_URL

    if "\x00" in raw or "/" in raw or "\\" in raw or ".." in raw:
        raise ValueError("Invalid game slug")

    slug = raw[:-4] if raw.lower().endswith(".mp4") else raw
    if not SAFE_SLUG_RE.fullmatch(slug):
        raise ValueError("Invalid game slug")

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

    bundle = load_cached_json("majestic_games_bundle.json", default_val={})
    if isinstance(bundle, dict) and slug in bundle:
        g_obj = bundle.get(slug) or {}
        cfg = g_obj.get("config") if isinstance(g_obj, dict) else {}
        if isinstance(cfg, dict):
            v_url = str(cfg.get("video_url") or "").strip()
            if v_url.startswith("https://storage.googleapis.com/"):
                return v_url
        if IS_CLOUD_RUN:
            return f"https://storage.googleapis.com/basketball-highlights-store/majestic/{slug}.mp4"

    if IS_CLOUD_RUN:
        return f"https://storage.googleapis.com/basketball-highlights-store/majestic/{slug}.mp4"

    raise FileNotFoundError(f"No local MP4 video found for game slug '{slug}'")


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


class RangeAndFeedbackHandler(SimpleHTTPRequestHandler):
    """HTTP handler supporting:
    1. Byte-Range (206 Partial Content) for local playback & direct CDN redirect on Cloud Run.
    2. GET /api/clip?s=<sec>&dur=<sec> for instant lossless 9-second MP4 highlight downloads.
    3. GET/POST /api/feedback for storing RLHF training corrections, day-to-day crew identity mappings, and Cap/Facts votes.
    4. Dynamic OpenGraph meta tags for ?play= and ?reel= deep-links shared in WhatsApp / iMessage / Discord.
    """

    def is_authorized(self, qs=None):
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        k_val = ((qs.get("k") or qs.get("key") or [""])[0]).strip().lower()
        has_valid_k = (k_val == TEAM_PASSCODE)

        if parsed.path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path in ("/", "/index.html"):
            game_val = (qs.get("game") or [None])[0]
            play_val = (qs.get("play") or qs.get("t") or [None])[0]
            reel_val = (qs.get("reel") or [None])[0]
            player_val = (qs.get("player") or [None])[0]
            if (game_val or play_val or reel_val or player_val or has_valid_k) and os.path.exists("index.html"):
                try:
                    with open("index.html", "r", encoding="utf-8") as f:
                        html = f.read()
                    custom_title = None
                    custom_desc = None
                    game_og_map = {
                        "scouting_nov15": (
                            "📋 Campbell United Scouting Report: vs. Latto Talent (Sun Nov 15 @ 5:00 PM — Battle for #1!)",
                            "1080p Scouting Tape & Matchup Plan for CU (4-0) vs. Latto Talent (3-1): #9 Diallo Holmes (20.3 PPG), #1 Sean Steven, #5 Brandon Nguyen & #2 Troy!",
                        ),
                        "scouting_nov8": (
                            "📋 Campbell United Scouting Report: vs. Ricecookers (Sun Nov 8 @ 8:00 PM)",
                            "Complete personnel breakdown (#3 Dustin, #22 Sim, #7 Nate, #1 Aaron, #4 Eugene, #12 AJ, #11 Dylan), tactical keys to victory & game film!",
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
                            "Watch #4 Adam Fecteau's 3-Dunk 1st Half vs. Misfits 2 + Colab GPU Analytics across Campbell United's 4-0 streak!",
                        ),
                    }
                    view_val = (qs.get("view") or [None])[0]
                    if (game_val == "scouting_nov15_evan" or (game_val == "scouting_nov15" and view_val == "evan")) and not play_val:
                        custom_title = "📝 Evan's Coach's Brief & Lineup Lab: CU (4-0) vs. Latto Talent (3-1) — Sun Nov 15 @ 5PM"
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
                        p_match = next(
                            (
                                x for x in p_list_og
                                if str(x.get("player_id") or "").lower() == str(player_val).strip().lower()
                                or str(x.get("display_name") or "").lower() == str(player_val).strip().lower()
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
                    elif play_val and play_val.isdigit():
                        sec = int(play_val)
                        if sec in PLAY_OG_METADATA and not game_val:
                            custom_title, custom_desc = PLAY_OG_METADATA[sec]
                        else:
                            mm, ss = sec // 60, sec % 60
                            custom_title = f"🏀 Campbell United Highlight @ {mm:02d}:{ss:02d} — CPSN Film Room"
                            custom_desc = f"Watch this play at {mm:02d}:{ss:02d} (with 5s pre-roll to catch the pass) or download the 11s MP4 clip!"
                    if custom_title and custom_desc:
                        html = re.sub(
                            r'(<meta\s+property="og:title"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{custom_title}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+name="twitter:title"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{custom_title}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{custom_desc}{m.group(2)}",
                            html,
                        )
                        html = re.sub(
                            r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")',
                            lambda m: f"{m.group(1)}{custom_desc}{m.group(2)}",
                            html,
                        )
                    payload = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    if has_valid_k:
                        self.send_header("Set-Cookie", AUTH_COOKIE_HEADER)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                except Exception:
                    pass

        if parsed.path == "/api/cu_opponents":
            opponents = load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={})
            payload = json.dumps(opponents).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/cu_franchise":
            summary = load_cached_json(os.path.join("data", "cu_franchise_summary.json"), default_val={})
            roster = load_cached_json(os.path.join("data", "cu_franchise_roster.json"), default_val={})
            opponents = load_cached_json(os.path.join("data", "cu_opponents_history.json"), default_val={})
            benchmark = load_cached_json(os.path.join("data", "pbp_v2_benchmark_results.json"), default_val={})
            miss_rec = load_cached_json(os.path.join("data", "pbp_v2_miss_recovery_10g.json"), default_val={})
            fb = load_feedback()
            part = (qs.get("part") or [""])[0].strip().lower()
            if part == "summary":
                resp_obj = summary
            elif part == "roster":
                resp_obj = roster
            elif part == "opponents":
                resp_obj = opponents
            elif part == "miss_recovery":
                resp_obj = miss_rec
            else:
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/pbp_benchmark":
            benchmark = load_cached_json(
                os.path.join("data", "pbp_v2_benchmark_results.json"),
                default_val={"ok": False, "status": "pending", "games": []},
            )
            payload = json.dumps(benchmark).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/majestic":
            bundle_path = "majestic_games_bundle.json"
            if os.path.exists(bundle_path):
                with open(bundle_path, "rb") as f:
                    payload = f.read()
            else:
                payload = b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/feedback":
            data = load_feedback()
            payload = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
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
                clean_name = known_slugs.get(
                    int(round(center_sec)),
                    f"bball_clip_{mm:02d}m{ss:02d}s",
                )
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
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                with open(tmp_path, "rb") as f:
                    clip_bytes = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Disposition", f'attachment; filename="{out_name}"')
                self.send_header("Content-Length", str(len(clip_bytes)))
                self.end_headers()
                self.wfile.write(clip_bytes)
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

    def do_POST(self):
        if self.path.startswith("/api/auth"):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                body = json.loads(raw)
            except Exception:
                body = {}
            pw = str(body.get("passcode") or "").strip().lower()
            if pw == TEAM_PASSCODE:
                resp = json.dumps({"ok": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", AUTH_COOKIE_HEADER)
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
            else:
                resp = json.dumps({"ok": False, "error": "Invalid team passcode"}).encode("utf-8")
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
            return

        if self.path.startswith("/api/feedback"):
            if not self.is_authorized():
                resp = json.dumps({"error": "Team passcode required"}).encode("utf-8")
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            body = json.loads(raw) if raw else {}
            data = load_feedback()

            action = body.get("action")
            play_key = str(body.get("play_key", ""))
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
                    "session_id": body.get("session_id", "2026-10-31"),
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
                    "author": body.get("author", "Anonymous Baller").strip() or "Anonymous Baller",
                    "issue_type": body.get("issue_type", "Wrong Player / Stat"),
                    "claimed_player": body.get("claimed_player", ""),
                    "comment": body.get("comment", "").strip(),
                    "facts_votes": 0,
                    "cap_votes": 0,
                    "created_at": now_iso,
                }
                data["plays"][play_key]["notes"].append(note)
                data["plays"][play_key]["wrong_votes"] += 1
                log_entry = {
                    "timestamp": now_iso,
                    "session_id": body.get("session_id", "2026-10-31"),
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
                            "session_id": body.get("session_id", "2026-10-31"),
                            "event": "peer_verification_vote",
                            "play_key": play_key,
                            "note_id": note_id,
                            "vote": vote_type,
                            "facts_votes": n["facts_votes"],
                            "cap_votes": n["cap_votes"],
                        }
                        break

            elif action == "add_missing_play":
                sec = int(float(body.get("video_seconds", 0)))
                mm = sec // 60
                ss = sec % 60
                custom_play = {
                    "id": f"custom_{int(time.time() * 1000)}",
                    "s": sec,
                    "t": f"{mm:02d}:{ss:02d}",
                    "g": body.get("segment", "G2"),
                    "hoop": body.get("hoop", "Near"),
                    "player": body.get("player", "Unknown Player"),
                    "event_type": body.get("event_type", "MADE"),
                    "desc": body.get("desc", "").strip(),
                    "author": body.get("author", "Anonymous Baller").strip() or "Anonymous Baller",
                    "created_at": now_iso,
                }
                data["custom_plays"].append(custom_play)
                log_entry = {
                    "timestamp": now_iso,
                    "session_id": body.get("session_id", "2026-10-31"),
                    "dataset_split": "recall_failure_eval",
                    "event": "missing_play_added",
                    "custom_play": custom_play,
                }

            elif action == "map_crew_player":
                visual_id = body.get("visual_id", "").strip()
                real_name = body.get("real_name", "").strip()
                traits = body.get("traits", "").strip()
                footwear_gear = body.get("footwear_gear", "").strip()
                session_id = body.get("session_id", "2026-10-31")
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
                pkey = str(body.get("play_key", "")).strip()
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
                        "note": (body.get("note") or prev_cal.get("note") or "").strip(),
                        "contributor": (body.get("contributor") or prev_cal.get("contributor") or "Team Reviewer").strip(),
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
                    contributor = (body.get("contributor") or prev_anchor.get("contributor") or "Team Reviewer").strip()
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
                        "note": (body.get("note") or prev_anchor.get("note") or "").strip(),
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
                sec = round(float(body.get("video_seconds", 0)), 1)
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
                act_type = body.get("action_type", "3-pt FG Made")
                tag_obj = {
                    "id": tag_id,
                    "s": play_sec,
                    "splash_s": sec,
                    "t": f"{p_mm:02d}:{p_ss:02d}" if linked_key else f"{mm:02d}:{ss:02d}",
                    "player": (body.get("player") or "Unassigned (Team)").strip(),
                    "action_type": act_type,
                    "pts_added": int(body.get("pts_added", 3 if "3-pt" in str(act_type) else (2 if "2-pt" in str(act_type) else 0))),
                    "contributor": (body.get("contributor") or "Team Reviewer").strip(),
                    "note": (body.get("note") or "").strip(),
                    "linked_opp_play_key": linked_key,
                    "opp_offender": (body.get("opp_offender") or "").strip(),
                    "score_str": (body.get("score_str") or "").strip(),
                    "seg_label": (body.get("seg_label") or "").strip(),
                    "hoop": (body.get("hoop") or "").strip(),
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        self.send_error(404, "Endpoint not found")

    def send_head(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        force_download = qs.get("download", ["0"])[0] == "1"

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
        elif parsed.path.startswith("/data/vlm_miss_sheets/"):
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
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
                self.end_headers()
                f.seek(start)
                self._range_remaining = length
                return f

        self.send_response(200)
        self.send_header("Content-type", ctype)
        if force_download:
            self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.send_header("Content-Length", str(file_len))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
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

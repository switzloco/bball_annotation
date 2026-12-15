"""
pickup_hub.py — Multi-Location Casual Pickup Hub, Progressive Player Re-ID,
and Google Photos Picker API Integration.

Designed to integrate cleanly into server.py with zero extra third-party
dependencies (stdlib only) and full compatibility with both local dev and
Cloud Run (/mnt/gcs persistence).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

import sports_triage_scorer

GCS_ROOT_DIR = "/mnt/gcs"
IS_CLOUD_RUN = os.path.exists(GCS_ROOT_DIR)

if IS_CLOUD_RUN:
    PICKUP_DATA_DIR = os.path.join(GCS_ROOT_DIR, "pickup_hub")
    PICKUP_MEDIA_DIR = os.path.join(GCS_ROOT_DIR, "pickup_media")
else:
    PICKUP_DATA_DIR = os.path.join("data", "pickup_hub")
    PICKUP_MEDIA_DIR = os.path.join("data", "pickup_media")

os.makedirs(PICKUP_DATA_DIR, exist_ok=True)
os.makedirs(PICKUP_MEDIA_DIR, exist_ok=True)

LOCATIONS_FILE = os.path.join(PICKUP_DATA_DIR, "locations.json")
PICKUP_SESSIONS_FILE = os.path.join(PICKUP_DATA_DIR, "sessions.json")
TRIAGE_QUEUE_FILE = os.path.join(PICKUP_DATA_DIR, "triage_queue.json")
CHECKED_LEDGER_FILE = os.path.join(PICKUP_DATA_DIR, "checked_media_ledger.json")
GPHOTOS_CONFIG_FILE = os.path.join(PICKUP_DATA_DIR, "gphotos_oauth_config.json")
GPHOTOS_TOKEN_FILE = os.path.join(PICKUP_DATA_DIR, "gphotos_token.json")
LEGACY_CPSN_PICKUP_FILE = os.path.join("data", "cpsn_pickup_sessions.json")
CU_GAMES_CATALOG_FILE = os.path.join("data", "cu_games_catalog.json")

GPHOTOS_SCOPE = "https://www.googleapis.com/auth/photospicker.mediaitems.readonly"
GPHOTOS_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GPHOTOS_TOKEN_URL = "https://oauth2.googleapis.com/token"
GPHOTOS_PICKER_API = "https://photospicker.googleapis.com/v1"

_HUB_LOCK = threading.Lock()
_IMPORT_JOBS: dict[str, dict[str, Any]] = {}
_RECONCILE_LOCK = threading.Lock()
_RECONCILE_STATE: dict[str, Any] = {
    "running": False,
    "scored": 0,
    "total": 0,
    "recovered_sessions": 0,
    "recovered_clips": 0,
    "last_run": "",
    "last_error": "",
}


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _parse_capture_time_from_filename(filename: str) -> str:
    """Extracts YYYY-MM-DDTHH:MM:SSZ from PXL_YYYYMMDD_HHMMSS / VID_... filenames."""
    m = re.search(r"(?:PXL|VID|MVIMG|IMG)[_-]?(20\d{2})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})", str(filename or ""), re.I)
    if not m:
        m = re.search(r"(20\d{2})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})", str(filename or ""))
    if m:
        y, mo, d, hh, mm, ss = m.groups()
        if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
            return f"{y}-{mo}-{d}T{hh}:{mm}:{ss}Z"
    m_date = re.search(r"(20\d{2})-(\d{2})-(\d{2})", str(filename or ""))
    if m_date:
        return f"{m_date.group(1)}-{m_date.group(2)}-{m_date.group(3)}T00:00:00Z"
    return ""


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return s or f"court-{int(time.time())}"


def _write_json_atomic(target_path: str, obj: Any) -> None:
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
            except Exception:
                pass
        raise


def _read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 1. Locations & Pickup Sessions
# ---------------------------------------------------------------------------

DEFAULT_LOCATIONS: dict[str, dict[str, Any]] = {
    "campbell-park": {
        "slug": "campbell-park",
        "name": "Campbell Park Outdoor",
        "short_name": "Campbell Park",
        "sport": "basketball",
        "emoji": "🏀",
        "court_type": "Outdoor Full Court",
        "city": "Campbell, CA",
        "lat": 37.2863,
        "lon": -121.9394,
        "radius_m": 300,
        "description": "Saturday morning & weekday outdoor pickup basketball at Campbell Park.",
        "accent_color": "#22c55e",
        "created_at": "2026-10-31T00:00:00Z",
    },
    "ccc-aux-gym": {
        "slug": "ccc-aux-gym",
        "name": "Campbell Community Center (CCC)",
        "short_name": "CCC Gym",
        "sport": "basketball",
        "emoji": "🏟️",
        "court_type": "Indoor Aux / Main Gym",
        "city": "Campbell, CA",
        "lat": 37.28888,
        "lon": -121.95229,
        "radius_m": 300,
        "description": "Indoor evening & Friday pickup basketball at Campbell Community Center.",
        "accent_color": "#38bdf8",
        "created_at": "2026-10-31T00:00:00Z",
    },
    "stryker-endoscopy": {
        "slug": "stryker-endoscopy",
        "name": "Stryker Endoscopy Court",
        "short_name": "Stryker Endoscopy",
        "sport": "basketball",
        "emoji": "🏀",
        "court_type": "Campus / Work Pickup Court",
        "city": "San Jose, CA (5900 Optical Ct)",
        "lat": 37.25516,
        "lon": -121.78389,
        "radius_m": 350,
        "description": "Pickup basketball runs at Stryker Endoscopy (5900 Optical Ct).",
        "accent_color": "#f97316",
        "created_at": "2026-12-05T00:00:00Z",
    },
    "john-mise-park": {
        "slug": "john-mise-park",
        "name": "John Mise Park Ultimate",
        "short_name": "John Mise Park",
        "sport": "frisbee",
        "emoji": "🥏",
        "court_type": "Outdoor Grass Field",
        "city": "San Jose, CA (594 Park Meadow Dr)",
        "lat": 37.3159,
        "lon": -121.9909,
        "radius_m": 350,
        "description": "Ultimate Frisbee pickup games at John Mise Park.",
        "accent_color": "#a855f7",
        "created_at": "2026-12-05T00:00:00Z",
    },
    "ramac-park": {
        "slug": "ramac-park",
        "name": "RAMAC Park Ultimate",
        "short_name": "RAMAC Park",
        "sport": "frisbee",
        "emoji": "🥏",
        "court_type": "Outdoor Grass Field",
        "city": "San Jose, CA (Charlotte Dr & Lexington Ave)",
        "lat": 37.2509,
        "lon": -121.8006,
        "radius_m": 350,
        "description": "Ultimate Frisbee pickup games at RAMAC Park.",
        "accent_color": "#ec4899",
        "created_at": "2026-12-05T00:00:00Z",
    },
}


def _infer_location_slug(venue: str, slug: str = "") -> str:
    combined = f"{venue} {slug}".lower()
    if "ccc" in combined or "community center" in combined:
        return "ccc-aux-gym"
    if "campbell park" in combined or "_cp_" in combined or "2026-10-31" in combined:
        return "campbell-park"
    return _slugify(venue) if venue else "campbell-park"


def load_locations() -> dict[str, dict[str, Any]]:
    locs = {k: dict(v) for k, v in DEFAULT_LOCATIONS.items()}
    saved = _read_json(LOCATIONS_FILE, {})
    if isinstance(saved, dict):
        for k, v in saved.items():
            if isinstance(v, dict):
                merged = dict(locs.get(k, {}))
                merged.update(v)
                merged["slug"] = k
                locs[k] = merged
    return locs


def save_locations(locs: dict[str, dict[str, Any]]) -> None:
    _write_json_atomic(LOCATIONS_FILE, locs)


def create_or_update_location(payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        raise ValueError("Location name is required")
    slug = _slugify(payload.get("slug") or name)
    with _HUB_LOCK:
        locs = load_locations()
        existing = dict(locs.get(slug) or {})
        now = _now_iso()
        loc = {
            "slug": slug,
            "name": name,
            "short_name": str(payload.get("short_name") or name).strip()[:28],
            "sport": str(payload.get("sport") or existing.get("sport") or "basketball").strip().lower(),
            "emoji": str(payload.get("emoji") or existing.get("emoji") or ("🥏" if str(payload.get("sport") or "").lower() == "frisbee" else "🏀")).strip()[:4],
            "court_type": str(payload.get("court_type") or existing.get("court_type") or "Outdoor / Indoor Pickup").strip(),
            "city": str(payload.get("city") or existing.get("city") or "").strip(),
            "lat": float(payload["lat"]) if payload.get("lat") not in (None, "") else existing.get("lat"),
            "lon": float(payload["lon"]) if payload.get("lon") not in (None, "") else existing.get("lon"),
            "radius_m": int(float(payload.get("radius_m") or existing.get("radius_m") or 350)),
            "description": str(payload.get("description") or existing.get("description") or "").strip(),
            "accent_color": str(payload.get("accent_color") or existing.get("accent_color") or "#f59e0b").strip(),
            "created_at": existing.get("created_at") or now,
            "updated_at": now,
        }
        locs[slug] = loc
        save_locations(locs)
    return loc


def _has_unindexed_media_dirs(saved: dict[str, Any]) -> bool:
    """Fast directory scan checking whether PICKUP_MEDIA_DIR has folders absent from sessions.json."""
    if not os.path.isdir(PICKUP_MEDIA_DIR):
        return False
    try:
        for loc_entry in os.scandir(PICKUP_MEDIA_DIR):
            if not loc_entry.is_dir() or loc_entry.name.startswith("."):
                continue
            for sess_entry in os.scandir(loc_entry.path):
                if not sess_entry.is_dir() or sess_entry.name.startswith("."):
                    continue
                if sess_entry.name not in saved:
                    return True
    except OSError:
        return False
    return False


def get_reconcile_status() -> dict[str, Any]:
    return dict(_RECONCILE_STATE)


def reconcile_orphaned_media(deep_score: bool = False) -> dict[str, Any]:
    """
    Scans PICKUP_MEDIA_DIR/<loc_slug>/<session_id>/ for downloaded media files not yet
    indexed in sessions.json (e.g., if Cloud Run scaled down mid-import) and registers them.
    When deep_score=True, launches a background thread to run ffprobe + thumbnail + audio
    quality scoring and persists progress every 5 clips.
    """
    video_exts = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
    photo_exts = {".jpg", ".jpeg", ".png", ".webp"}
    media_exts = video_exts | photo_exts

    recovered_sessions: list[str] = []
    recovered_clips = 0
    changed = False

    if not os.path.isdir(PICKUP_MEDIA_DIR):
        return {
            "recovered_sessions": [],
            "recovered_clips": 0,
            "deep_scoring_started": False,
            "total_to_score": 0,
            "state": get_reconcile_status(),
        }

    locs = load_locations()

    with _HUB_LOCK:
        saved = _read_json(PICKUP_SESSIONS_FILE, {})
        if not isinstance(saved, dict):
            saved = {}

        for loc_slug in sorted(os.listdir(PICKUP_MEDIA_DIR)):
            if loc_slug.startswith("."):
                continue
            loc_dir = os.path.join(PICKUP_MEDIA_DIR, loc_slug)
            if not os.path.isdir(loc_dir):
                continue

            for session_id in sorted(os.listdir(loc_dir)):
                if session_id.startswith("."):
                    continue
                sess_dir = os.path.join(loc_dir, session_id)
                if not os.path.isdir(sess_dir):
                    continue

                try:
                    all_files = sorted(os.listdir(sess_dir))
                except OSError:
                    continue

                thumb_files = {f for f in all_files if f.lower().endswith("_thumb.jpg")}
                media_files = [
                    f for f in all_files
                    if os.path.splitext(f)[1].lower() in media_exts and not f.lower().endswith("_thumb.jpg")
                ]
                if not media_files:
                    continue

                sess_existed = session_id in saved and isinstance(saved.get(session_id), dict)
                sess_obj = dict(saved.get(session_id) or {})
                existing_items = list(sess_obj.get("media_items") or [])
                existing_basenames = {
                    os.path.basename(str(m.get("media_url") or ""))
                    for m in existing_items
                    if m.get("media_url")
                }
                existing_names = {str(m.get("filename") or "") for m in existing_items if m.get("filename")}

                added_here = 0
                for idx, fname in enumerate(media_files, start=1):
                    m_prefix = re.match(r"^(\d+)_(.+)$", fname)
                    prefix = m_prefix.group(1) if m_prefix else ""
                    clean_name = m_prefix.group(2) if m_prefix else fname

                    if fname in existing_basenames or (clean_name in existing_names and fname in existing_basenames):
                        continue
                    # Also avoid re-adding if already registered via exact clean filename in this session
                    already_by_url = any(str(m.get("media_url") or "").endswith(f"/{fname}") for m in existing_items)
                    if already_by_url:
                        continue

                    ext = os.path.splitext(fname)[1].lower()
                    is_video = ext in video_exts
                    thumb_candidate = f"{prefix}_thumb.jpg" if prefix else ""
                    has_thumb = thumb_candidate in thumb_files
                    ctime = _parse_capture_time_from_filename(clean_name) or _parse_capture_time_from_filename(session_id)

                    media_rec = {
                        "id": f"rec_{prefix or idx}",
                        "gphotos_id": "",
                        "type": "VIDEO" if is_video else "PHOTO",
                        "filename": clean_name,
                        "create_time": ctime,
                        "media_url": f"/api/pickup/media/{loc_slug}/{session_id}/{fname}",
                        "thumb_url": f"/api/pickup/media/{loc_slug}/{session_id}/{thumb_candidate}" if has_thumb else "",
                        "width": None,
                        "height": None,
                        "duration_sec": None,
                        "grade": "unreviewed",
                        "suggested_grade": "unreviewed",
                        "quality_score": None,
                        "quality_flags": [],
                        "triage": {},
                        "recovered_from_disk": True,
                    }
                    existing_items.append(media_rec)
                    added_here += 1
                    recovered_clips += 1

                if added_here > 0 or not sess_existed:
                    changed = True
                    if not sess_existed:
                        recovered_sessions.append(session_id)
                    dates = sorted(
                        str(m.get("create_time") or "")[:10]
                        for m in existing_items
                        if len(str(m.get("create_time") or "")) >= 10
                    )
                    d_min = dates[0] if dates else session_id[:10]
                    d_max = dates[-1] if dates else session_id[:10]
                    date_range = d_max if d_min == d_max else f"{d_min} → {d_max}"
                    loc_short = (locs.get(loc_slug) or {}).get("short_name") or loc_slug

                    sess_obj.setdefault("session_id", session_id)
                    sess_obj["location_slug"] = sess_obj.get("location_slug") or loc_slug
                    sess_obj["source"] = sess_obj.get("source") or "google_photos_picker"
                    sess_obj["date"] = d_max or sess_obj.get("date") or session_id[:10]
                    sess_obj["title"] = sess_obj.get("title") or f"{loc_short} Google Photos Batch — {date_range}"
                    sess_obj["plays_count"] = int(sess_obj.get("plays_count") or 0)
                    sess_obj["duration_sec"] = int(sum(float(m.get("duration_sec") or 0) for m in existing_items))
                    sess_obj["subtitle"] = (
                        f"Recovered {len(existing_items)} clip(s) from GCS storage ({date_range})"
                        if not sess_existed
                        else f"Imported {len(existing_items)} clip(s) ({added_here} recovered from GCS)"
                    )
                    sess_obj["media_items"] = existing_items
                    sess_obj.setdefault("unassigned_entities", [])
                    sess_obj["updated_at"] = _now_iso()
                    if not sess_obj.get("created_at"):
                        sess_obj["created_at"] = sess_obj["updated_at"]
                    saved[session_id] = sess_obj

        if changed:
            _write_json_atomic(PICKUP_SESSIONS_FILE, saved)

        # Count items needing deep scoring
        pending_targets: list[tuple[str, str]] = []
        for sid, s in saved.items():
            if not isinstance(s, dict):
                continue
            for m in (s.get("media_items") or []):
                if m.get("duration_sec") is None or m.get("quality_score") is None:
                    murl = str(m.get("media_url") or "")
                    if murl.startswith("/api/pickup/media/"):
                        pending_targets.append((sid, murl))

    _RECONCILE_STATE["recovered_sessions"] = len(recovered_sessions)
    _RECONCILE_STATE["recovered_clips"] = recovered_clips
    _RECONCILE_STATE["last_run"] = _now_iso()

    deep_started = False
    if deep_score and pending_targets and not _RECONCILE_STATE.get("running"):
        if _RECONCILE_LOCK.acquire(blocking=False):
            deep_started = True
            _RECONCILE_STATE.update({
                "running": True,
                "scored": 0,
                "total": len(pending_targets),
                "last_error": "",
            })

            def _score_worker():
                try:
                    locs_now = load_locations()
                    scored_count = 0
                    since_flush = 0
                    with _HUB_LOCK:
                        working_saved = _read_json(PICKUP_SESSIONS_FILE, {})
                        if not isinstance(working_saved, dict):
                            working_saved = {}

                    for sid, murl in pending_targets:
                        rel_parts = murl[len("/api/pickup/media/"):].split("/")
                        if len(rel_parts) != 3:
                            continue
                        media_path = os.path.join(PICKUP_MEDIA_DIR, *rel_parts)
                        if not os.path.exists(media_path):
                            continue

                        sess_rec = working_saved.get(sid)
                        if not isinstance(sess_rec, dict):
                            continue
                        target_m = None
                        for item in (sess_rec.get("media_items") or []):
                            if str(item.get("media_url") or "") == murl:
                                target_m = item
                                break
                        if target_m is None:
                            continue

                        thumb_url = str(target_m.get("thumb_url") or "")
                        thumb_path = ""
                        if thumb_url.startswith("/api/pickup/media/"):
                            t_parts = thumb_url[len("/api/pickup/media/"):].split("/")
                            if len(t_parts) == 3:
                                cand_t = os.path.join(PICKUP_MEDIA_DIR, *t_parts)
                                if os.path.exists(cand_t):
                                    thumb_path = cand_t

                        is_vid = str(target_m.get("type") or "").upper() == "VIDEO"
                        try:
                            sc = sports_triage_scorer.score_media_item(
                                {
                                    "filename": target_m.get("filename") or rel_parts[2],
                                    "title": sess_rec.get("title") or "",
                                    "create_time": target_m.get("create_time") or "",
                                    "width": target_m.get("width"),
                                    "height": target_m.get("height"),
                                },
                                locs_now,
                                video_path=media_path if is_vid else None,
                                thumb_path=thumb_path or (media_path if not is_vid else None),
                                use_gemini=False,
                            )
                            target_m["duration_sec"] = sc.get("duration_sec")
                            target_m["suggested_grade"] = sc.get("suggested_grade", "unreviewed")
                            target_m["quality_score"] = sc.get("quality_score", 50)
                            target_m["quality_flags"] = sc.get("quality_flags", [])
                            target_m["triage"] = sc
                            if sc.get("create_time") and not target_m.get("create_time"):
                                target_m["create_time"] = sc["create_time"]
                            sess_rec["duration_sec"] = int(
                                sum(float(x.get("duration_sec") or 0) for x in (sess_rec.get("media_items") or []))
                            )
                            sess_rec["updated_at"] = _now_iso()
                        except Exception as exc:
                            _RECONCILE_STATE["last_error"] = str(exc)

                        scored_count += 1
                        since_flush += 1
                        _RECONCILE_STATE["scored"] = scored_count
                        if since_flush >= 5:
                            with _HUB_LOCK:
                                latest = _read_json(PICKUP_SESSIONS_FILE, {})
                                if not isinstance(latest, dict):
                                    latest = {}
                                # Merge scored fields without overwriting user grades
                                for ls_id, ls_rec in working_saved.items():
                                    if ls_id not in latest:
                                        latest[ls_id] = ls_rec
                                        continue
                                    by_url = {
                                        str(x.get("media_url") or ""): x
                                        for x in (latest[ls_id].get("media_items") or [])
                                    }
                                    for wm in (ls_rec.get("media_items") or []):
                                        lm = by_url.get(str(wm.get("media_url") or ""))
                                        if lm is not None:
                                            for fld in ("duration_sec", "suggested_grade", "quality_score", "quality_flags", "triage"):
                                                if wm.get(fld) is not None:
                                                    lm[fld] = wm[fld]
                                    latest[ls_id]["duration_sec"] = ls_rec.get("duration_sec", latest[ls_id].get("duration_sec"))
                                _write_json_atomic(PICKUP_SESSIONS_FILE, latest)
                            since_flush = 0

                    with _HUB_LOCK:
                        latest = _read_json(PICKUP_SESSIONS_FILE, {})
                        if not isinstance(latest, dict):
                            latest = {}
                        for ls_id, ls_rec in working_saved.items():
                            if ls_id not in latest:
                                latest[ls_id] = ls_rec
                                continue
                            by_url = {
                                str(x.get("media_url") or ""): x
                                for x in (latest[ls_id].get("media_items") or [])
                            }
                            for wm in (ls_rec.get("media_items") or []):
                                lm = by_url.get(str(wm.get("media_url") or ""))
                                if lm is not None:
                                    for fld in ("duration_sec", "suggested_grade", "quality_score", "quality_flags", "triage"):
                                        if wm.get(fld) is not None:
                                            lm[fld] = wm[fld]
                            latest[ls_id]["duration_sec"] = ls_rec.get("duration_sec", latest[ls_id].get("duration_sec"))
                        _write_json_atomic(PICKUP_SESSIONS_FILE, latest)
                finally:
                    _RECONCILE_STATE["running"] = False
                    _RECONCILE_STATE["last_run"] = _now_iso()
                    _RECONCILE_LOCK.release()

            t = threading.Thread(target=_score_worker, daemon=True)
            t.start()

    return {
        "recovered_sessions": recovered_sessions,
        "recovered_clips": recovered_clips,
        "deep_scoring_started": deep_started,
        "total_to_score": len(pending_targets),
        "state": get_reconcile_status(),
    }


def load_all_pickup_sessions() -> list[dict[str, Any]]:
    """
    Merges legacy CPSN YouTube pickup runs (data/cpsn_pickup_sessions.json)
    plus newly imported Google Photos / custom pickup sessions.
    """
    sessions_by_id: dict[str, dict[str, Any]] = {}

    # 1. Seed core Oct 31 + Oct 15 runs that live in the main film room
    seeded_core = [
        {
            "session_id": "2026-10-31",
            "location_slug": "campbell-park",
            "title": "Campbell Park Full Run — Oct 31, 2026",
            "date": "2026-10-31",
            "source": "film_room",
            "film_room_slug": "2026-10-31",
            "plays_count": 32,
            "duration_sec": 2400,
            "subtitle": "Full-court 5v5 • Josh, Damien, Kenny, Brian, Donnie, Timor, Rock, Spider",
            "media_items": [],
            "unassigned_entities": [],
        },
        {
            "session_id": "2026-10-15_Pickup_G1",
            "location_slug": "campbell-park",
            "title": "CU × Pickup Crew Run — Oct 15, 2026",
            "date": "2026-10-15",
            "source": "film_room",
            "film_room_slug": "2026-10-15_Pickup_G1",
            "plays_count": 19,
            "duration_sec": 1200,
            "subtitle": "Campbell Park • CU regulars & pickup crew",
            "media_items": [],
            "unassigned_entities": [],
        },
    ]
    for s in seeded_core:
        sessions_by_id[s["session_id"]] = s

    # 2. Load legacy CPSN pickup sessions
    legacy = _read_json(LEGACY_CPSN_PICKUP_FILE, {})
    if isinstance(legacy, dict):
        for slug, item in legacy.items():
            cfg = (item or {}).get("config") or {}
            venue = cfg.get("venue") or ""
            loc_slug = _infer_location_slug(venue, slug)
            sessions_by_id[slug] = {
                "session_id": slug,
                "location_slug": loc_slug,
                "title": cfg.get("title") or cfg.get("short_title") or slug,
                "date": cfg.get("date") or slug[:10],
                "source": "youtube_archive",
                "film_room_slug": slug,
                "yt_id": cfg.get("yt_id"),
                "yt_parts": cfg.get("yt_parts") or [],
                "plays_count": int((item or {}).get("total_fused_events") or len((item or {}).get("cu_highlight_events") or [])),
                "duration_sec": int(cfg.get("total_duration_sec") or 0),
                "subtitle": cfg.get("subtitle") or venue,
                "media_items": [],
                "unassigned_entities": [],
            }

    # 3. Overlay custom / Google Photos imported sessions (auto-reconcile orphaned disk dirs first)
    saved = _read_json(PICKUP_SESSIONS_FILE, {})
    if not isinstance(saved, dict):
        saved = {}
    if _has_unindexed_media_dirs(saved):
        reconcile_orphaned_media(deep_score=False)
        saved = _read_json(PICKUP_SESSIONS_FILE, {})
    if isinstance(saved, dict):
        for sid, s in saved.items():
            if isinstance(s, dict):
                s_copy = dict(s)
                s_copy["session_id"] = sid
                sessions_by_id[sid] = s_copy

    sessions = list(sessions_by_id.values())
    sessions.sort(key=lambda x: str(x.get("date") or ""), reverse=True)
    return sessions


def save_pickup_session(session_obj: dict[str, Any]) -> dict[str, Any]:
    sid = str(session_obj.get("session_id") or "").strip() or f"run_{int(time.time())}"
    with _HUB_LOCK:
        saved = _read_json(PICKUP_SESSIONS_FILE, {})
        if not isinstance(saved, dict):
            saved = {}
        existing = dict(saved.get(sid) or {})
        existing.update(session_obj)
        existing["session_id"] = sid
        existing["updated_at"] = _now_iso()
        if not existing.get("created_at"):
            existing["created_at"] = existing["updated_at"]
        saved[sid] = existing
        _write_json_atomic(PICKUP_SESSIONS_FILE, saved)
    return existing


def add_unassigned_entity(session_id: str, entity: dict[str, Any]) -> dict[str, Any]:
    with _HUB_LOCK:
        saved = _read_json(PICKUP_SESSIONS_FILE, {})
        if not isinstance(saved, dict):
            saved = {}
        sess = dict(saved.get(session_id) or {"session_id": session_id})
        entities = list(sess.get("unassigned_entities") or [])
        ent_id = str(entity.get("entity_id") or f"ent_{uuid.uuid4().hex[:8]}")
        new_ent = {
            "entity_id": ent_id,
            "label": str(entity.get("label") or "Unassigned Player").strip(),
            "outfit": str(entity.get("outfit") or "").strip(),
            "physical_clue": str(entity.get("physical_clue") or "").strip(),
            "style_clue": str(entity.get("style_clue") or "").strip(),
            "timestamp_hint": str(entity.get("timestamp_hint") or "").strip(),
            "status": str(entity.get("status") or "unresolved"),
            "resolved_player_key": entity.get("resolved_player_key") or "",
            "created_at": _now_iso(),
        }
        entities = [e for e in entities if e.get("entity_id") != ent_id]
        entities.append(new_ent)
        sess["unassigned_entities"] = entities
        sess["updated_at"] = _now_iso()
        saved[session_id] = sess
        _write_json_atomic(PICKUP_SESSIONS_FILE, saved)
    return new_ent


# ---------------------------------------------------------------------------
# 2. Progressive Player Identity & Style Resolution
# ---------------------------------------------------------------------------

def normalize_player_profile(key: str, raw: dict[str, Any]) -> dict[str, Any]:
    """
    Ensures every entry in crew_master_roster.json has consistent structured
    physical_attributes, play_style, home_locations, aliases, and clarification_log
    without breaking any legacy Film Room keys.
    """
    p = dict(raw or {})
    name = str(p.get("name") or key).strip()
    bio = dict(p.get("biometric_anchors") or {})
    phys = dict(p.get("physical_attributes") or {})
    style = dict(p.get("play_style") or {})

    # Backfill structured physical attributes from legacy biometric_anchors if absent
    if not phys.get("height_build") and bio.get("height_build"):
        phys["height_build"] = bio["height_build"]
    if not phys.get("hair_face") and bio.get("hair_and_face"):
        phys["hair_face"] = bio["hair_and_face"]
    if not phys.get("distinguishing_gear") and bio.get("footwear_and_gear"):
        phys["distinguishing_gear"] = bio["footwear_and_gear"]
    phys.setdefault("height_build", "")
    phys.setdefault("hair_face", "")
    phys.setdefault("distinguishing_gear", "")
    phys.setdefault("handedness", "")
    phys.setdefault("notes", "")

    if not style.get("signature_moves") and bio.get("court_signature"):
        style["signature_moves"] = bio["court_signature"]
    style.setdefault("archetype", p.get("default_team_role") or "")
    style.setdefault("shot_profile", "")
    style.setdefault("tendencies", "")
    style.setdefault("defense_notes", "")
    style.setdefault("signature_moves", "")

    # Infer home_locations ONLY if 'home_locations' was not explicitly set (respect explicit [] for CU league-only players)
    if "home_locations" in p and isinstance(p.get("home_locations"), list):
        home_locs = list(p.get("home_locations") or [])
    else:
        inferred = set()
        for sess_id in (p.get("outfit_history") or {}).keys():
            sl = str(sess_id).lower()
            if "ccc" in sl:
                inferred.add("ccc-aux-gym")
            elif "2026-10-31" in sl or "_cp_" in sl:
                inferred.add("campbell-park")
        if name in {"#7 Nick Switzer", "#30 Wes", "#11 Hursh"}:
            inferred.add("campbell-park")
        elif not inferred and not p.get("cu_jersey"):
            inferred.add("campbell-park")
        home_locs = sorted(inferred)

    court_freq = dict(p.get("court_frequency") or {})
    if name in {"#7 Nick Switzer", "#30 Wes", "#11 Hursh"} and "campbell-park" in home_locs:
        court_freq.setdefault("campbell-park", "sometimes")

    p["key"] = key
    p["player_id"] = p.get("player_id") or f"pl_{_slugify(name)}"
    p["name"] = name
    p["name_status"] = p.get("name_status") or ("unknown" if name.lower().startswith("unassigned") else "confirmed")
    p["aliases"] = list(dict.fromkeys([str(a).strip() for a in (p.get("aliases") or []) if str(a).strip()]))
    p["home_locations"] = list(dict.fromkeys([str(l).strip() for l in home_locs if str(l).strip()]))
    p["court_frequency"] = court_freq
    p["physical_attributes"] = phys
    p["play_style"] = style
    p["clarification_log"] = list(p.get("clarification_log") or [])
    p["reid_gallery"] = list(p.get("reid_gallery") or [])
    p["outfit_history"] = dict(p.get("outfit_history") or {})
    p["permanent_traits"] = str(p.get("permanent_traits") or "").strip()
    return p


def _synthesize_traits_summary(phys: dict[str, Any], style: dict[str, Any], fallback: str = "") -> str:
    parts = []
    for v in (
        phys.get("height_build"),
        phys.get("hair_face"),
        phys.get("handedness") and f"{phys.get('handedness')}-handed",
        phys.get("distinguishing_gear"),
        style.get("archetype"),
        style.get("shot_profile"),
        style.get("signature_moves"),
    ):
        s = str(v or "").strip()
        if s and s not in parts:
            parts.append(s)
    return " • ".join(parts) if parts else fallback


def upsert_player_clarification(
    roster: dict[str, Any],
    payload: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Creates or updates a canonical player profile with progressive physical
    attributes, play-style fingerprints, aliases, locations, and outfit history.
    Returns (updated_player_profile, training_log_entry).
    """
    now = _now_iso()
    orig_key = str(payload.get("original_key") or "").strip()
    display_name = str(payload.get("name") or orig_key).strip()
    if not display_name:
        raise ValueError("Player name or nickname is required")

    existing_raw = roster.get(orig_key) or roster.get(display_name) or {}
    norm = normalize_player_profile(orig_key or display_name, existing_raw)

    # Handle rename cleanly while preserving old name as alias
    if orig_key and orig_key != display_name and orig_key in roster:
        if orig_key not in norm["aliases"]:
            norm["aliases"].append(orig_key)
        del roster[orig_key]

    norm["name"] = display_name
    if payload.get("name_status") in ("confirmed", "nickname", "unknown"):
        norm["name_status"] = payload["name_status"]

    # Aliases
    if "aliases" in payload:
        raw_aliases = payload["aliases"]
        if isinstance(raw_aliases, str):
            raw_aliases = [x.strip() for x in raw_aliases.split(",") if x.strip()]
        if isinstance(raw_aliases, list):
            norm["aliases"] = list(dict.fromkeys([str(a).strip() for a in raw_aliases if str(a).strip()]))

    # Home locations
    if "home_locations" in payload and isinstance(payload["home_locations"], list):
        norm["home_locations"] = list(dict.fromkeys([_slugify(l) for l in payload["home_locations"] if str(l).strip()]))
    add_loc = str(payload.get("location_slug") or "").strip()
    if add_loc and add_loc not in norm["home_locations"]:
        norm["home_locations"].append(add_loc)

    # Physical attributes
    phys_in = payload.get("physical_attributes") or {}
    if isinstance(phys_in, dict):
        for field in ("height_build", "hair_face", "distinguishing_gear", "handedness", "notes"):
            if field in phys_in:
                norm["physical_attributes"][field] = str(phys_in[field] or "").strip()

    # Play style
    style_in = payload.get("play_style") or {}
    if isinstance(style_in, dict):
        for field in ("archetype", "shot_profile", "tendencies", "defense_notes", "signature_moves"):
            if field in style_in:
                norm["play_style"][field] = str(style_in[field] or "").strip()

    # Keep legacy biometric_anchors + permanent_traits synced
    bio = dict(norm.get("biometric_anchors") or {})
    if norm["physical_attributes"].get("height_build"):
        bio["height_build"] = norm["physical_attributes"]["height_build"]
    if norm["physical_attributes"].get("hair_face"):
        bio["hair_and_face"] = norm["physical_attributes"]["hair_face"]
    if norm["physical_attributes"].get("distinguishing_gear"):
        bio["footwear_and_gear"] = norm["physical_attributes"]["distinguishing_gear"]
    if norm["play_style"].get("signature_moves"):
        bio["court_signature"] = norm["play_style"]["signature_moves"]
    norm["biometric_anchors"] = bio

    if payload.get("permanent_traits"):
        norm["permanent_traits"] = str(payload["permanent_traits"]).strip()
    else:
        norm["permanent_traits"] = _synthesize_traits_summary(
            norm["physical_attributes"], norm["play_style"], norm.get("permanent_traits", "")
        )

    if norm["play_style"].get("archetype"):
        norm["default_team_role"] = norm["play_style"]["archetype"]

    # Optional session outfit & clarification note
    session_id = str(payload.get("session_id") or "").strip()
    outfit = str(payload.get("outfit") or "").strip()
    if session_id and outfit:
        prev = norm["outfit_history"].get(session_id, [])
        if isinstance(prev, str):
            prev = [prev] if prev else []
        elif not isinstance(prev, list):
            prev = []
        if outfit not in prev:
            prev.append(outfit)
        norm["outfit_history"][session_id] = prev

    clar_note = str(payload.get("clarification_note") or "").strip()
    if clar_note or outfit:
        norm["clarification_log"].append({
            "timestamp": now,
            "session_id": session_id,
            "location_slug": add_loc,
            "outfit": outfit,
            "note": clar_note,
            "author": str(payload.get("author") or "Nick").strip(),
        })
        if session_id:
            norm["reid_gallery"].append({
                "session_id": session_id,
                "location_slug": add_loc,
                "outfit": outfit,
                "note": clar_note,
                "timestamp": now,
                "verified_by": str(payload.get("author") or "Nick").strip(),
            })

    norm["updated_at"] = now
    norm.pop("key", None)
    roster[display_name] = norm

    log_entry = {
        "timestamp": now,
        "session_id": session_id or "global_roster",
        "location_slug": add_loc,
        "dataset_split": "reid_gallery_train",
        "event": "pickup_player_clarified",
        "player_id": norm["player_id"],
        "display_name": display_name,
        "name_status": norm["name_status"],
        "physical_attributes": norm["physical_attributes"],
        "play_style": norm["play_style"],
        "outfit": outfit,
        "clarification_note": clar_note,
    }
    return normalize_player_profile(display_name, norm), log_entry


def merge_player_profiles(
    roster: dict[str, Any],
    source_key: str,
    target_key: str,
    author: str = "Nick",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Merges a temporary/duplicate player (source_key) into a canonical player (target_key).
    """
    if source_key == target_key:
        raise ValueError("Source and target players must be different")
    if source_key not in roster:
        raise ValueError(f"Source player '{source_key}' not found")
    if target_key not in roster:
        raise ValueError(f"Target player '{target_key}' not found")

    src = normalize_player_profile(source_key, roster[source_key])
    tgt = normalize_player_profile(target_key, roster[target_key])

    # Merge aliases
    aliases = list(tgt["aliases"])
    for a in [src["name"], *src["aliases"]]:
        if a and a != tgt["name"] and a not in aliases:
            aliases.append(a)
    tgt["aliases"] = aliases

    # Merge locations
    tgt["home_locations"] = list(dict.fromkeys([*tgt["home_locations"], *src["home_locations"]]))

    # Fill missing physical/style fields from source
    for field, val in src["physical_attributes"].items():
        if val and not tgt["physical_attributes"].get(field):
            tgt["physical_attributes"][field] = val
    for field, val in src["play_style"].items():
        if val and not tgt["play_style"].get(field):
            tgt["play_style"][field] = val

    # Merge outfit history
    for sid, outfits in src["outfit_history"].items():
        s_list = [outfits] if isinstance(outfits, str) else list(outfits or [])
        t_cur = tgt["outfit_history"].get(sid, [])
        t_list = [t_cur] if isinstance(t_cur, str) else list(t_cur or [])
        for o in s_list:
            if o and o not in t_list:
                t_list.append(o)
        tgt["outfit_history"][sid] = t_list

    # Merge gallery & clarification logs
    now = _now_iso()
    tgt["reid_gallery"] = [*tgt["reid_gallery"], *src["reid_gallery"]]
    tgt["clarification_log"] = [
        *tgt["clarification_log"],
        *src["clarification_log"],
        {
            "timestamp": now,
            "note": f"Merged profile '{src['name']}' into '{tgt['name']}'",
            "author": author,
        },
    ]
    tgt["permanent_traits"] = _synthesize_traits_summary(
        tgt["physical_attributes"], tgt["play_style"], tgt.get("permanent_traits", "")
    )
    tgt["updated_at"] = now
    tgt.pop("key", None)

    roster[target_key] = tgt
    del roster[source_key]

    log_entry = {
        "timestamp": now,
        "dataset_split": "reid_gallery_train",
        "event": "pickup_player_merged",
        "source_name": source_key,
        "target_name": target_key,
        "target_player_id": tgt["player_id"],
        "author": author,
    }
    return normalize_player_profile(target_key, tgt), log_entry


def suggest_player_matches(
    roster: dict[str, Any],
    query_text: str = "",
    location_slug: str = "",
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Ranks canonical players by how well they match a location + physical/style/outfit description.
    """
    tokens = [
        t for t in re.findall(r"[a-z0-9]+", str(query_text or "").lower())
        if len(t) >= 3 and t not in {"the", "and", "with", "guy", "player", "wears", "wearing", "from"}
    ]
    scored = []
    for k, raw in roster.items():
        if not isinstance(raw, dict):
            continue
        p = normalize_player_profile(k, raw)
        score = 0
        reasons = []

        if location_slug and location_slug in p["home_locations"]:
            score += 25
            reasons.append(f"Regular at {location_slug}")

        phys_blob = " ".join(str(v) for v in p["physical_attributes"].values()).lower()
        style_blob = " ".join(str(v) for v in p["play_style"].values()).lower()
        name_blob = " ".join([p["name"], *p["aliases"], p["permanent_traits"]]).lower()
        outfit_blob = json.dumps(p["outfit_history"]).lower()

        matched_phys = []
        matched_style = []
        matched_other = []
        for tok in tokens:
            if tok in phys_blob:
                score += 18
                matched_phys.append(tok)
            elif tok in style_blob:
                score += 16
                matched_style.append(tok)
            elif tok in name_blob or tok in outfit_blob:
                score += 12
                matched_other.append(tok)

        if matched_phys:
            reasons.append("Physical: " + ", ".join(dict.fromkeys(matched_phys[:4])))
        if matched_style:
            reasons.append("Style: " + ", ".join(dict.fromkeys(matched_style[:4])))
        if matched_other:
            reasons.append("History: " + ", ".join(dict.fromkeys(matched_other[:3])))

        if score > 0 or not tokens:
            scored.append({
                "key": k,
                "player_id": p["player_id"],
                "name": p["name"],
                "name_status": p["name_status"],
                "score": min(99, score),
                "reasons": reasons,
                "physical_attributes": p["physical_attributes"],
                "play_style": p["play_style"],
                "home_locations": p["home_locations"],
            })

    scored.sort(key=lambda x: (-x["score"], x["name"].lower()))
    return scored[:limit]


_JERSEY_TEXT_RE = re.compile(
    r"(?:Campbell United\s+(?:Red\s+|Blue\s+|White\s+)?#\d+\s*(?:jersey|/)\s*|"
    r"always wears #\d+[^,;.)]*|"
    r"wore\s+(?:spare\s+)?#\d+[^,;.)]*|"
    r"rostered as #\d+[^,;.)]*|"
    r"\(\s*wore[^)]*#\d+[^)]*\)|"
    r"\bCU\s+#\d+\b|"
    r"#\d+\s+jersey|"
    r"#\d+\s*/\s*)",
    re.I,
)


def _strip_jersey_text(text: str) -> str:
    s = re.sub(r"^#\d+\s+", "", str(text or "").strip())
    s = _JERSEY_TEXT_RE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ,;•-")
    return s


def build_personal_reid_dossier(
    roster: dict[str, Any],
    location_slug: str = "",
    session_id: str = "",
) -> dict[str, Any]:
    """
    Constructs a jersey-agnostic Personal Description Re-ID Dossier for a pickup court
    and/or specific film session, plus a ready-to-use Gemini VLM prompt block that
    identifies players strictly by physical appearance, hair/face, build, non-jersey gear,
    today's outfit, and play style (never jersey numbers).
    """
    candidates: list[tuple[int, dict[str, Any]]] = []
    for k, raw in (roster or {}).items():
        if not isinstance(raw, dict):
            continue
        p = normalize_player_profile(k, raw)
        in_session = bool(session_id and session_id in (p.get("outfit_history") or {}))
        in_loc = bool(location_slug and location_slug in (p.get("home_locations") or []))
        if not in_session and not in_loc and (location_slug or session_id):
            continue
        freq = (p.get("court_frequency") or {}).get(location_slug, "regular") if location_slug else "regular"
        tier = 0 if in_session else (1 if freq != "sometimes" else 2)
        candidates.append((tier, p))

    candidates.sort(key=lambda item: (item[0], _strip_jersey_text(item[1]["name"]).lower()))

    players_out: list[dict[str, Any]] = []
    prompt_lines: list[str] = [
        "PICKUP FILM PERSONAL VISUAL RE-ID DOSSIER (DO NOT USE JERSEY NUMBERS):",
        "Identify players strictly by physical build, ethnicity/hair/facial hair, non-jersey accessories, today's pickup outfit, and signature basketball tendencies:",
    ]

    for tier, p in candidates:
        phys = p.get("physical_attributes") or {}
        style = p.get("play_style") or {}
        outfits = (p.get("outfit_history") or {}).get(session_id) if session_id else []
        if isinstance(outfits, str):
            outfits = [outfits] if outfits else []
        elif not isinstance(outfits, list):
            outfits = []

        display_name = _strip_jersey_text(p["name"])
        height_build = _strip_jersey_text(phys.get("height_build") or "")
        hair_face = _strip_jersey_text(phys.get("hair_face") or "")
        gear = _strip_jersey_text(phys.get("distinguishing_gear") or "")
        handedness = str(phys.get("handedness") or "").strip()
        style_parts = [
            _strip_jersey_text(style.get("archetype") or ""),
            _strip_jersey_text(style.get("shot_profile") or ""),
            _strip_jersey_text(style.get("signature_moves") or ""),
        ]
        play_style_summary = " • ".join(x for x in style_parts if x)
        clue_parts = [x for x in (hair_face, height_build, gear, handedness) if x]
        short_visual_clue = ", ".join(clue_parts[:3]) or _strip_jersey_text(p.get("permanent_traits") or "")

        players_out.append({
            "key": p["key"],
            "display_name": display_name,
            "tier": tier,
            "today_outfit": outfits,
            "height_build": height_build,
            "hair_face": hair_face,
            "distinguishing_gear": gear,
            "handedness": handedness,
            "play_style_summary": play_style_summary,
            "short_visual_clue": short_visual_clue,
        })

        outfit_str = f" | Today's outfit: {', '.join(outfits)}" if outfits else ""
        style_str = f" | Style: {play_style_summary}" if play_style_summary else ""
        prompt_lines.append(f"- {display_name}: {short_visual_clue}{outfit_str}{style_str}")

    return {
        "location_slug": location_slug,
        "session_id": session_id,
        "players": players_out,
        "vlm_prompt_block": "\n".join(prompt_lines),
    }


# ---------------------------------------------------------------------------
# 3. Google Photos Picker API OAuth & Media Import
# ---------------------------------------------------------------------------

def get_gphotos_oauth_config() -> dict[str, str]:
    saved = _read_json(GPHOTOS_CONFIG_FILE, {})
    client_id = os.environ.get("GOOGLE_PHOTOS_CLIENT_ID") or saved.get("client_id") or ""
    client_secret = os.environ.get("GOOGLE_PHOTOS_CLIENT_SECRET") or saved.get("client_secret") or ""
    return {
        "client_id": client_id.strip(),
        "client_secret": client_secret.strip(),
    }


def save_gphotos_oauth_config(client_id: str, client_secret: str) -> None:
    _write_json_atomic(
        GPHOTOS_CONFIG_FILE,
        {
            "client_id": client_id.strip(),
            "client_secret": client_secret.strip(),
            "updated_at": _now_iso(),
        },
    )


def _load_gphotos_token() -> dict[str, Any]:
    tok = _read_json(GPHOTOS_TOKEN_FILE, {})
    return tok if isinstance(tok, dict) else {}


def _save_gphotos_token(tok: dict[str, Any]) -> None:
    _write_json_atomic(GPHOTOS_TOKEN_FILE, tok)


def get_gphotos_status(base_url: str) -> dict[str, Any]:
    cfg = get_gphotos_oauth_config()
    tok = _load_gphotos_token()
    configured = bool(cfg["client_id"] and cfg["client_secret"])
    connected = bool(tok.get("access_token") or tok.get("refresh_token"))
    return {
        "configured": configured,
        "connected": connected,
        "client_id_preview": (cfg["client_id"][:14] + "...") if len(cfg["client_id"]) > 14 else cfg["client_id"],
        "redirect_uri": f"{base_url.rstrip('/')}/api/gphotos/auth/callback",
        "scope": GPHOTOS_SCOPE,
        "active_jobs": list(_IMPORT_JOBS.values())[-5:],
    }


def build_gphotos_auth_url(base_url: str, state: str = "pickup") -> str:
    cfg = get_gphotos_oauth_config()
    if not cfg["client_id"]:
        raise ValueError("Google Photos OAuth Client ID is not configured yet.")
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": f"{base_url.rstrip('/')}/api/gphotos/auth/callback",
        "response_type": "code",
        "scope": GPHOTOS_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GPHOTOS_AUTH_URL}?{urllib.parse.urlencode(params)}"


def exchange_gphotos_code(code: str, base_url: str) -> dict[str, Any]:
    cfg = get_gphotos_oauth_config()
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise ValueError("Google Photos OAuth credentials are not configured.")
    form = urllib.parse.urlencode({
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": f"{base_url.rstrip('/')}/api/gphotos/auth/callback",
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(GPHOTOS_TOKEN_URL, data=form, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=20) as resp:
        tok = json.loads(resp.read().decode("utf-8"))
    tok["expires_at"] = int(time.time()) + int(tok.get("expires_in", 3600)) - 60
    tok["updated_at"] = _now_iso()
    _save_gphotos_token(tok)
    return tok


def get_valid_gphotos_access_token() -> str:
    tok = _load_gphotos_token()
    if not tok:
        raise ValueError("Not connected to Google Photos. Click 'Connect Google Photos' first.")
    now = int(time.time())
    if tok.get("access_token") and int(tok.get("expires_at") or 0) > now:
        return tok["access_token"]
    refresh = tok.get("refresh_token")
    if not refresh:
        raise ValueError("Google Photos session expired. Please reconnect Google Photos.")
    cfg = get_gphotos_oauth_config()
    form = urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    req = urllib.request.Request(GPHOTOS_TOKEN_URL, data=form, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=20) as resp:
        refreshed = json.loads(resp.read().decode("utf-8"))
    tok["access_token"] = refreshed["access_token"]
    tok["expires_at"] = int(time.time()) + int(refreshed.get("expires_in", 3600)) - 60
    tok["updated_at"] = _now_iso()
    _save_gphotos_token(tok)
    return tok["access_token"]


def _gphotos_api_json(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = get_valid_gphotos_access_token()
    url = f"{GPHOTOS_PICKER_API}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise RuntimeError(f"Google Photos Picker API HTTP {e.code}: {err_body[:300]}") from e


def create_picker_session() -> dict[str, Any]:
    return _gphotos_api_json("POST", "/sessions", body={})


def poll_picker_session(picker_session_id: str) -> dict[str, Any]:
    sess = _gphotos_api_json("GET", f"/sessions/{urllib.parse.quote(picker_session_id)}")
    result: dict[str, Any] = {
        "session": sess,
        "media_items_set": bool(sess.get("mediaItemsSet")),
        "items": [],
    }
    if result["media_items_set"]:
        items_resp = _gphotos_api_json(
            "GET",
            f"/mediaItems?sessionId={urllib.parse.quote(picker_session_id)}&pageSize=50",
        )
        raw_items = items_resp.get("mediaItems") or []
        cleaned = []
        for it in raw_items:
            mf = it.get("mediaFile") or {}
            meta = mf.get("mediaFileMetadata") or {}
            cleaned.append({
                "id": it.get("id"),
                "type": it.get("type") or ("VIDEO" if "video" in str(mf.get("mimeType") or "").lower() else "PHOTO"),
                "create_time": it.get("createTime") or "",
                "filename": mf.get("filename") or f"clip_{it.get('id', 'item')}.mp4",
                "mime_type": mf.get("mimeType") or "",
                "base_url": mf.get("baseUrl") or "",
                "width": meta.get("width"),
                "height": meta.get("height"),
                "video_fps": (meta.get("videoMetadata") or {}).get("fps"),
                "processing_status": (meta.get("videoMetadata") or {}).get("processingStatus"),
            })
        result["items"] = cleaned
    return result


def start_gphotos_import_job(
    location_slug: str,
    session_title: str,
    session_date: str,
    items: list[dict[str, Any]],
    log_callback=None,
) -> dict[str, Any]:
    job_id = f"gp_{uuid.uuid4().hex[:10]}"
    date_part = (session_date or time.strftime("%Y-%m-%d")).strip()[:10]
    session_id = f"{date_part}_{location_slug}_{uuid.uuid4().hex[:4]}"
    job = {
        "job_id": job_id,
        "session_id": session_id,
        "location_slug": location_slug,
        "title": session_title or f"{location_slug} Pickup — {date_part}",
        "date": date_part,
        "status": "downloading",
        "total": len(items),
        "completed": 0,
        "skipped_already_checked": 0,
        "errors": [],
        "created_at": _now_iso(),
    }
    _IMPORT_JOBS[job_id] = job

    def _flush_session(saved_media_list: list[dict[str, Any]], final: bool = False) -> None:
        if location_slug == "auto-triage":
            return
        dates = sorted(
            str(m.get("create_time") or "")[:10]
            for m in saved_media_list
            if len(str(m.get("create_time") or "")) >= 10
        )
        sess_date = dates[-1] if dates else date_part
        status_note = "Ready for grading & CV" if final else f"Importing... ({len(saved_media_list)}/{len(items)})"
        session_record = {
            "session_id": session_id,
            "location_slug": location_slug,
            "title": job["title"],
            "date": sess_date,
            "source": "google_photos_picker",
            "plays_count": 0,
            "duration_sec": int(sum(float(m.get("duration_sec") or 0) for m in saved_media_list)),
            "subtitle": f"Imported {len(saved_media_list)} item(s) from Google Photos Picker • {status_note}",
            "media_items": list(saved_media_list),
            "unassigned_entities": [],
        }
        save_pickup_session(session_record)

    def _worker():
        saved_media = []
        out_dir = os.path.join(PICKUP_MEDIA_DIR, location_slug, session_id)
        os.makedirs(out_dir, exist_ok=True)
        try:
            token = get_valid_gphotos_access_token()
        except Exception as exc:
            job["status"] = "failed"
            job["errors"].append(str(exc))
            return

        for idx, it in enumerate(items, start=1):
            raw_name = str(it.get("filename") or f"clip_{idx}.mp4")
            gp_id = str(it.get("id") or "").strip()
            ctime = str(it.get("create_time") or "").strip()

            # Skip previously checked stinkers / family videos permanently
            prev_checked = is_already_checked(gp_id, raw_name, ctime)
            if prev_checked and prev_checked.get("grade") in ("stinker", "family"):
                job["skipped_already_checked"] += 1
                job["completed"] = idx
                continue

            base_url = str(it.get("base_url") or "").strip()
            is_video = str(it.get("type") or "").upper() == "VIDEO" or "video" in str(it.get("mime_type") or "").lower()
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw_name)
            if is_video and not safe_name.lower().endswith((".mp4", ".mov", ".webm")):
                safe_name += ".mp4"
            if not is_video and not safe_name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                safe_name += ".jpg"

            local_path = os.path.join(out_dir, f"{idx:02d}_{safe_name}")
            thumb_path = os.path.join(out_dir, f"{idx:02d}_thumb.jpg")
            dl_url = f"{base_url}=dv" if is_video else f"{base_url}=d"
            thumb_url = f"{base_url}=w640-h360"

            try:
                if base_url:
                    req = urllib.request.Request(dl_url)
                    req.add_header("Authorization", f"Bearer {token}")
                    with urllib.request.urlopen(req, timeout=180) as resp, open(local_path, "wb") as out_f:
                        while True:
                            chunk = resp.read(1024 * 1024)
                            if not chunk:
                                break
                            out_f.write(chunk)
                    # Also save lightweight thumbnail
                    try:
                        treq = urllib.request.Request(thumb_url)
                        treq.add_header("Authorization", f"Bearer {token}")
                        with urllib.request.urlopen(treq, timeout=30) as tresp, open(thumb_path, "wb") as tf:
                            tf.write(tresp.read())
                    except Exception:
                        thumb_path = ""

                rel_media_url = f"/api/pickup/media/{location_slug}/{session_id}/{os.path.basename(local_path)}"
                rel_thumb_url = (
                    f"/api/pickup/media/{location_slug}/{session_id}/{os.path.basename(thumb_path)}"
                    if thumb_path and os.path.exists(thumb_path)
                    else ""
                )
                locs_now = load_locations()
                triage_score = sports_triage_scorer.score_media_item(
                    {
                        "filename": raw_name,
                        "title": job["title"],
                        "create_time": ctime,
                        "width": it.get("width"),
                        "height": it.get("height"),
                    },
                    locs_now,
                    video_path=local_path if (is_video and os.path.exists(local_path)) else None,
                    thumb_path=thumb_path if (thumb_path and os.path.exists(thumb_path)) else (local_path if (not is_video and os.path.exists(local_path)) else None),
                    use_gemini=bool(os.environ.get("GEMINI_API_KEY")),
                )
                clip_id = gp_id or f"m_{idx}"
                media_rec = {
                    "id": clip_id,
                    "gphotos_id": gp_id,
                    "type": "VIDEO" if is_video else "PHOTO",
                    "filename": raw_name,
                    "create_time": ctime,
                    "media_url": rel_media_url,
                    "thumb_url": rel_thumb_url,
                    "width": it.get("width"),
                    "height": it.get("height"),
                    "duration_sec": triage_score.get("duration_sec"),
                    "grade": "unreviewed",
                    "suggested_grade": triage_score.get("suggested_grade", "unreviewed"),
                    "quality_score": triage_score.get("quality_score", 50),
                    "quality_flags": triage_score.get("quality_flags", []),
                    "triage": triage_score,
                }
                saved_media.append(media_rec)
                if location_slug == "auto-triage":
                    upsert_triage_records([{
                        "item_id": f"{session_id}_{idx}",
                        "gphotos_id": gp_id,
                        "source": "google_photos_picker",
                        "filename": raw_name,
                        "create_time": ctime,
                        "media_url": rel_media_url,
                        "thumb_url": rel_thumb_url,
                        "type": "VIDEO" if is_video else "PHOTO",
                        "status": "pending",
                        **triage_score,
                    }])
                elif len(saved_media) % 5 == 0:
                    _flush_session(saved_media, final=False)
            except Exception as exc:
                job["errors"].append(f"{raw_name}: {exc}")
            job["completed"] = idx

        _flush_session(saved_media, final=True)
        if log_callback:
            try:
                log_callback({
                    "timestamp": _now_iso(),
                    "session_id": session_id,
                    "location_slug": location_slug,
                    "dataset_split": "pickup_ingest_queue",
                    "event": "pickup_gphotos_imported",
                    "items_count": len(saved_media),
                })
            except Exception:
                pass
        job["status"] = "completed" if not job["errors"] else "completed_with_errors"

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return job


def get_import_job(job_id: str) -> dict[str, Any] | None:
    return _IMPORT_JOBS.get(job_id)


# ---------------------------------------------------------------------------
# 4. High-Recall Sports Triage Queue (Basketball + Ultimate Frisbee)
# ---------------------------------------------------------------------------

def load_triage_queue() -> list[dict[str, Any]]:
    raw = _read_json(TRIAGE_QUEUE_FILE, [])
    items = raw if isinstance(raw, list) else []
    items.sort(key=lambda x: (
        0 if x.get("status", "pending") == "pending" else 1,
        -int(x.get("p_sports") or 0),
        str(x.get("create_time") or ""),
    ))
    return items


def upsert_triage_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    with _HUB_LOCK:
        existing = _read_json(TRIAGE_QUEUE_FILE, [])
        if not isinstance(existing, list):
            existing = []
        by_id = {str(x.get("item_id")): x for x in existing if isinstance(x, dict) and x.get("item_id")}
        now = _now_iso()
        for rec in records:
            iid = str(rec.get("item_id") or f"tr_{uuid.uuid4().hex[:10]}")
            merged = dict(by_id.get(iid) or {})
            merged.update(rec)
            merged["item_id"] = iid
            merged.setdefault("status", "pending")
            merged["updated_at"] = now
            by_id[iid] = merged
        out = list(by_id.values())
        _write_json_atomic(TRIAGE_QUEUE_FILE, out)
    return load_triage_queue()


def score_and_enqueue_triage_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    locs = load_locations()
    scored_records = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        if it.get("p_sports") is not None and it.get("reasons"):
            rec = dict(it)
        else:
            sc = sports_triage_scorer.score_media_item(it, locs)
            rec = {**it, **sc}
        rec.setdefault("item_id", str(it.get("item_id") or f"tr_{uuid.uuid4().hex[:10]}"))
        rec.setdefault("status", "pending")
        scored_records.append(rec)
    return upsert_triage_records(scored_records)


def resolve_triage_item(
    item_id: str,
    decision: str,
    *,
    location_slug: str = "",
    sport: str = "",
    new_location_name: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    decision: "confirm_basketball" | "confirm_frisbee" | "skip_family"
    Logs labeled training example so future triage thresholds/models improve over time.
    """
    now = _now_iso()
    with _HUB_LOCK:
        existing = _read_json(TRIAGE_QUEUE_FILE, [])
        if not isinstance(existing, list):
            existing = []
        target = None
        for it in existing:
            if str(it.get("item_id")) == str(item_id):
                target = it
                break
        if not target:
            raise ValueError(f"Triage item '{item_id}' not found")

        resolved_loc_slug = location_slug or target.get("matched_location_slug") or ""
        if decision in ("confirm_basketball", "confirm_frisbee"):
            resolved_sport = "frisbee" if decision == "confirm_frisbee" else "basketball"
            if new_location_name.strip():
                created_loc = create_or_update_location({
                    "name": new_location_name.strip(),
                    "sport": resolved_sport,
                    "lat": target.get("lat"),
                    "lon": target.get("lon"),
                    "radius_m": 350,
                })
                resolved_loc_slug = created_loc["slug"]
            if not resolved_loc_slug:
                resolved_loc_slug = "john-mise-park" if resolved_sport == "frisbee" else "campbell-park"

            # Register as a pickup session under that court/field
            date_str = str(target.get("create_time") or now)[:10]
            sid = f"{date_str}_{resolved_loc_slug}_{uuid.uuid4().hex[:4]}"
            save_pickup_session({
                "session_id": sid,
                "location_slug": resolved_loc_slug,
                "sport": resolved_sport,
                "title": target.get("title") or f"{resolved_loc_slug} — {target.get('filename') or date_str}",
                "date": date_str,
                "source": target.get("source") or "triage_confirmed",
                "plays_count": 0,
                "duration_sec": int(float(target.get("duration_sec") or 0)),
                "subtitle": f"Confirmed {resolved_sport.title()} via Smart Triage ({target.get('p_sports', 0)}% score)",
                "media_items": [{
                    "id": target["item_id"],
                    "type": target.get("type") or "VIDEO",
                    "filename": target.get("filename") or "clip.mp4",
                    "create_time": target.get("create_time") or "",
                    "media_url": target.get("media_url") or "",
                    "thumb_url": target.get("thumb_url") or "",
                    "duration_sec": target.get("duration_sec"),
                    "triage": target,
                }] if target.get("media_url") else [],
                "unassigned_entities": [],
            })
            target["status"] = "confirmed"
            target["confirmed_sport"] = resolved_sport
            target["confirmed_location_slug"] = resolved_loc_slug
            target["created_session_id"] = sid
        else:
            target["status"] = "skipped_family"
            target["confirmed_sport"] = "other"

        target["resolved_at"] = now
        _write_json_atomic(TRIAGE_QUEUE_FILE, existing)

    log_entry = {
        "timestamp": now,
        "dataset_split": "sports_triage_train",
        "event": "triage_label_resolved",
        "item_id": item_id,
        "decision": decision,
        "p_basketball": target.get("p_basketball"),
        "p_frisbee": target.get("p_frisbee"),
        "duration_sec": target.get("duration_sec"),
        "lat": target.get("lat"),
        "lon": target.get("lon"),
        "matched_location_slug": target.get("matched_location_slug"),
        "confirmed_location_slug": target.get("confirmed_location_slug", ""),
        "reasons": target.get("reasons") or [],
    }
    return target, log_entry


# ---------------------------------------------------------------------------
# 5. Checked Media Ledger, Clip Grading & 10-Year Decade Coverage Audit
# ---------------------------------------------------------------------------

VALID_CLIP_GRADES = ("highlight", "full_game", "blooper", "stinker", "family", "unreviewed")


def _canonical_clip_key(
    gphotos_id: str = "",
    session_id: str = "",
    clip_id: str = "",
    filename: str = "",
    create_time: str = "",
) -> str:
    gp = str(gphotos_id or "").strip()
    if gp:
        return f"gp::{gp}"
    if session_id and clip_id:
        return f"sess::{session_id}::{clip_id}"
    if filename or create_time:
        return f"file::{filename}::{create_time}"
    return f"clip::{uuid.uuid4().hex[:10]}"


def load_checked_ledger() -> dict[str, dict[str, Any]]:
    raw = _read_json(CHECKED_LEDGER_FILE, {})
    return raw if isinstance(raw, dict) else {}


def save_checked_ledger(ledger: dict[str, dict[str, Any]]) -> None:
    _write_json_atomic(CHECKED_LEDGER_FILE, ledger)


def is_already_checked(gphotos_id: str = "", filename: str = "", create_time: str = "") -> dict[str, Any] | None:
    ledger = load_checked_ledger()
    gp = str(gphotos_id or "").strip()
    if gp and f"gp::{gp}" in ledger:
        return ledger[f"gp::{gp}"]
    fn = str(filename or "").strip()
    ct = str(create_time or "").strip()
    if fn and ct:
        fk = f"file::{fn}::{ct}"
        if fk in ledger:
            return ledger[fk]
        for entry in ledger.values():
            if entry.get("filename") == fn and entry.get("create_time") == ct:
                return entry
    return None


def get_checked_ledger_summary(grade_filter: str = "") -> dict[str, Any]:
    ledger = load_checked_ledger()
    entries = list(ledger.values())
    counts = {g: 0 for g in VALID_CLIP_GRADES if g != "unreviewed"}
    for e in entries:
        g = str(e.get("grade") or "")
        if g in counts:
            counts[g] += 1
    if grade_filter:
        entries = [e for e in entries if e.get("grade") == grade_filter]
    entries.sort(key=lambda x: str(x.get("checked_at") or ""), reverse=True)
    return {"entries": entries, "counts": counts}


def grade_clip(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Grades a clip as highlight | full_game | blooper | stinker | family | unreviewed.
    Updates sessions.json / triage_queue.json and records the decision permanently in
    checked_media_ledger.json so stinkers & family clips stay hidden and won't be re-imported.
    """
    grade = str(payload.get("grade") or "unreviewed").strip().lower()
    if grade not in VALID_CLIP_GRADES:
        raise ValueError(f"Invalid grade '{grade}'. Must be one of {VALID_CLIP_GRADES}")

    now = _now_iso()
    session_id = str(payload.get("session_id") or "").strip()
    clip_id = str(payload.get("clip_id") or "").strip()
    gphotos_id = str(payload.get("gphotos_id") or "").strip()
    triage_item_id = str(payload.get("triage_item_id") or "").strip()
    filename = str(payload.get("filename") or "").strip()
    create_time = str(payload.get("create_time") or "").strip()
    location_slug = str(payload.get("location_slug") or "").strip()
    sport = str(payload.get("sport") or "").strip().lower()
    note = str(payload.get("note") or "").strip()
    author = str(payload.get("author") or "Nick").strip()
    quality_score = payload.get("quality_score")
    duration_sec = payload.get("duration_sec")

    with _HUB_LOCK:
        # 1. Update media_items in sessions.json if present
        if session_id and clip_id:
            saved = _read_json(PICKUP_SESSIONS_FILE, {})
            if isinstance(saved, dict) and session_id in saved:
                sess = saved[session_id]
                for m in (sess.get("media_items") or []):
                    if str(m.get("id")) == clip_id or (gphotos_id and str(m.get("gphotos_id") or "") == gphotos_id):
                        m["grade"] = grade
                        m["grade_note"] = note
                        m["graded_at"] = now
                        filename = filename or str(m.get("filename") or "")
                        create_time = create_time or str(m.get("create_time") or "")
                        gphotos_id = gphotos_id or str(m.get("gphotos_id") or "")
                        location_slug = location_slug or str(sess.get("location_slug") or "")
                        if not sport:
                            sport = str((m.get("triage") or {}).get("predicted_sport") or "basketball")
                        if quality_score is None:
                            quality_score = m.get("quality_score")
                        if duration_sec is None:
                            duration_sec = m.get("duration_sec")
                sess["updated_at"] = now
                _write_json_atomic(PICKUP_SESSIONS_FILE, saved)

        # 2. Update triage_queue.json if present
        if triage_item_id:
            tq = _read_json(TRIAGE_QUEUE_FILE, [])
            if isinstance(tq, list):
                changed = False
                for t in tq:
                    if str(t.get("item_id")) == triage_item_id:
                        t["grade"] = grade
                        t["grade_note"] = note
                        if grade in ("stinker", "family"):
                            t["status"] = "skipped_family" if grade == "family" else "stinker_checked"
                        elif grade == "unreviewed":
                            t["status"] = "pending"
                        filename = filename or str(t.get("filename") or "")
                        create_time = create_time or str(t.get("create_time") or "")
                        gphotos_id = gphotos_id or str(t.get("gphotos_id") or "")
                        location_slug = location_slug or str(t.get("matched_location_slug") or "")
                        if quality_score is None:
                            quality_score = t.get("quality_score")
                        if duration_sec is None:
                            duration_sec = t.get("duration_sec")
                        changed = True
                if changed:
                    _write_json_atomic(TRIAGE_QUEUE_FILE, tq)

        # 3. Update Checked Media Ledger
        ledger = load_checked_ledger()
        clip_key = _canonical_clip_key(gphotos_id, session_id, clip_id, filename, create_time)
        alt_keys = [
            k for k in (
                _canonical_clip_key(gphotos_id, "", "", "", "") if gphotos_id else "",
                _canonical_clip_key("", session_id, clip_id, "", "") if (session_id and clip_id) else "",
                _canonical_clip_key("", "", "", filename, create_time) if (filename and create_time) else "",
            )
            if k
        ]
        if grade == "unreviewed":
            for ak in [clip_key, *alt_keys]:
                ledger.pop(ak, None)
            entry = {
                "clip_key": clip_key,
                "gphotos_id": gphotos_id,
                "session_id": session_id,
                "clip_id": clip_id,
                "filename": filename,
                "create_time": create_time,
                "location_slug": location_slug,
                "sport": sport or "basketball",
                "grade": "unreviewed",
                "note": note,
                "checked_at": now,
                "checked_by": author,
            }
        else:
            entry = {
                "clip_key": clip_key,
                "gphotos_id": gphotos_id,
                "session_id": session_id,
                "clip_id": clip_id,
                "filename": filename,
                "create_time": create_time,
                "location_slug": location_slug,
                "sport": "other" if grade == "family" else (sport or "basketball"),
                "grade": grade,
                "note": note,
                "quality_score": quality_score,
                "duration_sec": duration_sec,
                "checked_at": now,
                "checked_by": author,
            }
            ledger[clip_key] = entry
        save_checked_ledger(ledger)

    log_entry = {
        "timestamp": now,
        "dataset_split": "clip_quality_train",
        "event": "clip_graded",
        "clip_key": clip_key,
        "session_id": session_id,
        "clip_id": clip_id,
        "filename": filename,
        "location_slug": location_slug,
        "sport": entry["sport"],
        "grade": grade,
        "note": note,
        "quality_score": quality_score,
        "duration_sec": duration_sec,
        "author": author,
    }
    return entry, log_entry


def _parse_year_month(date_str: str) -> tuple[int, int] | None:
    m = re.match(r"^\s*(20\d{2})[-/](\d{1,2})", str(date_str or ""))
    if not m:
        return None
    yr, mo = int(m.group(1)), int(m.group(2))
    if 1 <= mo <= 12:
        return yr, mo
    return None


def compute_decade_audit() -> dict[str, Any]:
    """
    Audits the last 10+ years (2016-2026) across:
      - All pickup sessions & individual clip capture dates (media_items[].create_time)
      - All Campbell United league games (data/cu_games_catalog.json)
      - Checked Media Ledger (highlights, bloopers, stinkers checked, family checked)
      - Pending high-recall triage queue items
    Identifies dark years, seasonal gaps, and unseeded locations with ready-to-paste
    Google Photos search queries.
    """
    end_year = max(2026, int(time.strftime("%Y")))
    start_year = end_year - 10  # 2016..2026 (full last decade)
    years = list(range(start_year, end_year + 1))

    locs = load_locations()
    sessions = load_all_pickup_sessions()
    ledger = load_checked_ledger()
    triage_items = load_triage_queue()

    # Build year -> 12 months grid
    grid: dict[int, list[dict[str, int]]] = {
        y: [
            {"month": m, "bball": 0, "frisbee": 0, "league": 0, "total": 0, "highlights": 0, "bloopers": 0, "stinkers": 0}
            for m in range(1, 13)
        ]
        for y in years
    }

    loc_stats: dict[str, dict[str, Any]] = {
        slug: {
            "slug": slug,
            "name": loc.get("name") or slug,
            "short_name": loc.get("short_name") or slug,
            "sport": loc.get("sport") or "basketball",
            "emoji": loc.get("emoji") or "🏀",
            "lat": loc.get("lat"),
            "lon": loc.get("lon"),
            "total_clips": 0,
            "earliest_date": "",
            "latest_date": "",
            "active_years": set(),
        }
        for slug, loc in locs.items()
    }

    totals = {
        "total_active_clips": 0,
        "total_highlights": 0,
        "total_full_games": 0,
        "total_bloopers": 0,
        "total_stinkers_checked": 0,
        "total_family_checked": 0,
        "total_league_games": 0,
        "start_year": start_year,
        "end_year": end_year,
    }

    def _bump_loc(slug: str, date_str: str, count: int = 1) -> None:
        if slug not in loc_stats:
            return
        st = loc_stats[slug]
        st["total_clips"] += count
        d10 = str(date_str or "")[:10]
        if len(d10) == 10:
            if not st["earliest_date"] or d10 < st["earliest_date"]:
                st["earliest_date"] = d10
            if not st["latest_date"] or d10 > st["latest_date"]:
                st["latest_date"] = d10
            ym = _parse_year_month(d10)
            if ym:
                st["active_years"].add(ym[0])

    # 1. Pickup sessions (per-clip create_time when media_items exist, else session date)
    seen_ledger_keys: set[str] = set()
    for sess in sessions:
        loc_slug = str(sess.get("location_slug") or "")
        loc_sport = str((locs.get(loc_slug) or {}).get("sport") or sess.get("sport") or "basketball").lower()
        media_items = sess.get("media_items") or []

        if media_items:
            for m in media_items:
                grade = str(m.get("grade") or "unreviewed").lower()
                if m.get("gphotos_id"):
                    seen_ledger_keys.add(f"gp::{m['gphotos_id']}")
                if sess.get("session_id") and m.get("id"):
                    seen_ledger_keys.add(f"sess::{sess['session_id']}::{m['id']}")

                d_raw = str(m.get("create_time") or sess.get("date") or "")
                ym = _parse_year_month(d_raw)
                sport = str((m.get("triage") or {}).get("predicted_sport") or loc_sport).lower()
                if sport not in ("basketball", "frisbee"):
                    sport = loc_sport

                if grade == "stinker":
                    totals["total_stinkers_checked"] += 1
                    if ym and ym[0] in grid:
                        grid[ym[0]][ym[1] - 1]["stinkers"] += 1
                    continue
                if grade == "family":
                    totals["total_family_checked"] += 1
                    continue

                totals["total_active_clips"] += 1
                if grade == "highlight":
                    totals["total_highlights"] += 1
                elif grade == "full_game":
                    totals["total_full_games"] += 1
                elif grade == "blooper":
                    totals["total_bloopers"] += 1

                _bump_loc(loc_slug, d_raw, 1)
                if ym and ym[0] in grid:
                    cell = grid[ym[0]][ym[1] - 1]
                    if sport == "frisbee":
                        cell["frisbee"] += 1
                    else:
                        cell["bball"] += 1
                    cell["total"] += 1
                    if grade == "highlight":
                        cell["highlights"] += 1
                    elif grade == "blooper":
                        cell["bloopers"] += 1
        else:
            d_raw = str(sess.get("date") or "")
            ym = _parse_year_month(d_raw)
            totals["total_active_clips"] += 1
            totals["total_full_games"] += 1
            _bump_loc(loc_slug, d_raw, 1)
            if ym and ym[0] in grid:
                cell = grid[ym[0]][ym[1] - 1]
                if loc_sport == "frisbee":
                    cell["frisbee"] += 1
                else:
                    cell["bball"] += 1
                cell["total"] += 1

    # 2. Checked ledger entries not already counted inside media_items
    for k, e in ledger.items():
        if k in seen_ledger_keys:
            continue
        grade = str(e.get("grade") or "")
        ym = _parse_year_month(str(e.get("create_time") or ""))
        if grade == "stinker":
            totals["total_stinkers_checked"] += 1
            if ym and ym[0] in grid:
                grid[ym[0]][ym[1] - 1]["stinkers"] += 1
        elif grade == "family":
            totals["total_family_checked"] += 1
        elif grade == "highlight":
            totals["total_highlights"] += 1
        elif grade == "blooper":
            totals["total_bloopers"] += 1

    # 3. Campbell United League games catalog
    cu_cat = _read_json(CU_GAMES_CATALOG_FILE, {})
    for g in (cu_cat.get("games") or []):
        if str(g.get("status") or "").lower() == "upcoming":
            continue
        d_raw = str(g.get("date") or "")
        ym = _parse_year_month(d_raw)
        totals["total_league_games"] += 1
        if ym and ym[0] in grid:
            cell = grid[ym[0]][ym[1] - 1]
            cell["league"] += 1
            cell["total"] += 1

    # 4. Pending triage items (sports candidates)
    for t in triage_items:
        if t.get("status", "pending") != "pending" or int(t.get("p_sports") or 0) < 35:
            continue
        ym = _parse_year_month(str(t.get("create_time") or ""))
        if ym and ym[0] in grid:
            cell = grid[ym[0]][ym[1] - 1]
            if t.get("predicted_sport") == "frisbee":
                cell["frisbee"] += 1
            else:
                cell["bball"] += 1
            cell["total"] += 1

    # Build yearly_summary
    yearly_summary = []
    for y in years:
        months = grid[y]
        bball_cnt = sum(m["bball"] for m in months)
        frisbee_cnt = sum(m["frisbee"] for m in months)
        league_cnt = sum(m["league"] for m in months)
        active_months = sum(1 for m in months if m["total"] > 0)
        yearly_summary.append({
            "year": y,
            "basketball_clips": bball_cnt,
            "frisbee_clips": frisbee_cnt,
            "league_games": league_cnt,
            "total_sports": bball_cnt + frisbee_cnt + league_cnt,
            "highlights": sum(m["highlights"] for m in months),
            "bloopers": sum(m["bloopers"] for m in months),
            "stinkers_checked": sum(m["stinkers"] for m in months),
            "active_months": active_months,
            "months": months,
        })

    # Build location_coverage
    location_coverage = []
    for slug, st in loc_stats.items():
        act_yrs = sorted(y for y in st["active_years"] if start_year <= y <= end_year)
        miss_yrs = [y for y in years if y not in act_yrs]
        status = "active" if st["total_clips"] >= 3 else ("sparse" if st["total_clips"] > 0 else "missing")
        location_coverage.append({
            "slug": slug,
            "name": st["name"],
            "short_name": st["short_name"],
            "sport": st["sport"],
            "emoji": st["emoji"],
            "total_clips": st["total_clips"],
            "earliest_date": st["earliest_date"],
            "latest_date": st["latest_date"],
            "active_years": act_yrs,
            "missing_years": miss_yrs,
            "status": status,
        })
    location_coverage.sort(key=lambda x: (x["total_clips"], x["name"].lower()))

    # Build prioritized missing_gaps with Google Photos search queries
    missing_gaps: list[dict[str, Any]] = []
    for lc in location_coverage:
        if lc["total_clips"] == 0:
            sport_word = "frisbee" if lc["sport"] == "frisbee" else "basketball"
            missing_gaps.append({
                "severity": "high",
                "category": "missing_location",
                "title": f"0 clips imported yet for {lc['emoji']} {lc['name']}",
                "detail": f"No {sport_word} footage has been imported or confirmed at this geofenced spot across {start_year}–{end_year}.",
                "search_queries": [
                    f"{lc['short_name']} videos",
                    f"{lc['short_name']} {sport_word}",
                ],
                "location_slug": lc["slug"],
            })

    dark_years = [ys["year"] for ys in yearly_summary if ys["total_sports"] == 0]
    if dark_years:
        # Group consecutive dark years
        ranges: list[list[int]] = []
        for dy in dark_years:
            if ranges and ranges[-1][1] == dy - 1:
                ranges[-1][1] = dy
            else:
                ranges.append([dy, dy])
        for r0, r1 in ranges:
            label = str(r0) if r0 == r1 else f"{r0}–{r1}"
            queries = [f"{y} basketball" for y in range(r0, min(r1 + 1, r0 + 3))]
            queries.append(f"{r0} frisbee")
            missing_gaps.append({
                "severity": "high",
                "category": "dark_years",
                "title": f"Zero sports footage indexed in {label}",
                "detail": f"Complete blind spot across {label} (0 Basketball, 0 Ultimate Frisbee, 0 League games imported).",
                "search_queries": queries,
            })

    # Detect 4+ consecutive zero-clip months in recent years (2022..end_year)
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    streak: list[tuple[int, int]] = []
    for ys in yearly_summary:
        if ys["year"] < max(start_year, end_year - 4):
            continue
        for m in ys["months"]:
            if m["total"] == 0:
                streak.append((ys["year"], m["month"]))
            else:
                if len(streak) >= 4:
                    y0, m0 = streak[0]
                    y1, m1 = streak[-1]
                    missing_gaps.append({
                        "severity": "medium",
                        "category": "seasonal_gap",
                        "title": f"{len(streak)}-month gap: {month_names[m0 - 1]} {y0} → {month_names[m1 - 1]} {y1}",
                        "detail": "Long stretch with no pickup or league video imported during an active era.",
                        "search_queries": [f"{y0} Campbell Park", f"{y0} frisbee", f"{y1} basketball"],
                    })
                streak = []
    if len(streak) >= 4:
        y0, m0 = streak[0]
        y1, m1 = streak[-1]
        missing_gaps.append({
            "severity": "medium",
            "category": "seasonal_gap",
            "title": f"{len(streak)}-month gap: {month_names[m0 - 1]} {y0} → {month_names[m1 - 1]} {y1}",
            "detail": "Recent stretch with no sports footage imported yet.",
            "search_queries": [f"{y1} basketball", f"{y1} frisbee"],
        })

    return {
        "totals": totals,
        "yearly_summary": yearly_summary,
        "location_coverage": location_coverage,
        "missing_gaps": missing_gaps,
    }

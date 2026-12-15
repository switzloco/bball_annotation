"""
sports_triage_scorer.py — High-Recall Multi-Signal Basketball & Ultimate Frisbee Scorer.

Combines:
  1. GPS Geofence (Haversine distance to known Basketball & Ultimate Frisbee locations)
  2. Video Duration / Length priors (with 3+ min safety-net floor for unknown locations)
  3. Thumbnail / Keyframe Visual analysis (grass/sky for Ultimate, hardwood/asphalt for Basketball,
     plus optional Gemini Vision verification when GEMINI_API_KEY is available)
  4. Audio Spectral analysis via FFmpeg PCM (sneaker squeaks / rim clangs / dribble thuds vs.
     outdoor field/callout ambience)
  5. Filename / Album / Metadata keyword hints

Design Principle: HIGH RECALL (never miss a game; an occasional family video in the review queue
is acceptable, missing a real game is not).
"""

from __future__ import annotations

import array
import base64
import json
import math
import os
import re
import subprocess
import urllib.request
from typing import Any

EARTH_RADIUS_M = 6_371_000.0

BBALL_KEYWORDS = (
    "bball", "basketball", "hoop", "hoops", "pickup", "campbell", "ccc",
    "stryker", "gym", "court", "layup", "dunk", "3pt", "scrimmage", "majestic",
)
FRISBEE_KEYWORDS = (
    "frisbee", "ultimate", "ulti", "disc", "mise", "ramac", "pull", "huck",
    "layout", "endzone", "turf", "field",
)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rlat1, rlon1 = math.radians(lat1), math.radians(lon1)
    rlat2, rlon2 = math.radians(lat2), math.radians(lon2)
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = math.sin(dlat / 2.0) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def probe_video_metadata(media_path: str) -> dict[str, Any]:
    """
    Uses ffprobe to extract duration_sec, width, height, and embedded QuickTime/ISO GPS lat/lon.
    """
    out: dict[str, Any] = {"duration_sec": None, "width": None, "height": None, "lat": None, "lon": None}
    if not media_path or not os.path.isfile(media_path):
        return out
    try:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            media_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if res.returncode != 0 or not res.stdout:
            return out
        info = json.loads(res.stdout)
        fmt = info.get("format") or {}
        if fmt.get("duration"):
            out["duration_sec"] = float(fmt["duration"])
        tags = fmt.get("tags") or {}
        for k, v in tags.items():
            kl = str(k).lower()
            if "location" in kl and isinstance(v, str):
                # ISO 6709 format like "+37.2863-121.9394/" or "+37.2863-121.9394+056.0/"
                m = re.match(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", v.strip())
                if m:
                    out["lat"] = float(m.group(1))
                    out["lon"] = float(m.group(2))
        for st in (info.get("streams") or []):
            if st.get("codec_type") == "video":
                out["width"] = st.get("width")
                out["height"] = st.get("height")
                if out["duration_sec"] is None and st.get("duration"):
                    out["duration_sec"] = float(st["duration"])
                break
    except Exception:
        pass
    return out


def analyze_thumbnail_visuals(image_path: str | None = None, video_path: str | None = None) -> dict[str, Any]:
    """
    Fast, zero-extra-dependency visual heuristic using ffmpeg raw RGB24 downscale (64x36)
    to measure grass/turf green ratio, top-third sky blue ratio, and indoor hardwood warm amber ratio.
    """
    result = {
        "analyzed": False,
        "grass_ratio": 0.0,
        "sky_ratio": 0.0,
        "hardwood_ratio": 0.0,
        "asphalt_ratio": 0.0,
        "bball_visual_pts": 0,
        "frisbee_visual_pts": 0,
        "visual_reasons": [],
    }
    src = image_path if (image_path and os.path.isfile(image_path)) else video_path
    if not src or not os.path.isfile(src):
        return result

    try:
        cmd = ["ffmpeg", "-v", "error"]
        if src == video_path:
            cmd += ["-ss", "3"]
        cmd += [
            "-i", src,
            "-frames:v", "1",
            "-vf", "scale=64:36",
            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=15)
        raw = proc.stdout
        if len(raw) < 64 * 36 * 3:
            return result

        w, h = 64, 36
        total = w * h
        top_pixels = w * (h // 3)
        grass_cnt = 0
        sky_cnt = 0
        hardwood_cnt = 0
        asphalt_cnt = 0
        luma_sum = 0.0
        luma_sq_sum = 0.0

        for y in range(h):
            row_off = y * w * 3
            for x in range(w):
                idx = row_off + x * 3
                r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                luma_sum += luma
                luma_sq_sum += luma * luma
                # Grass / turf green
                if g >= 65 and g > r * 1.12 and g > b * 1.15:
                    grass_cnt += 1
                # Sky blue (mostly upper third)
                if y < h // 3 and b >= 115 and b > r * 1.15 and g >= 90:
                    sky_cnt += 1
                # Indoor hardwood / warm gym floor amber-tan
                if r >= 115 and g >= 75 and b <= 115 and (r - b) >= 42 and (r - g) >= 12 and (g - b) >= 15:
                    hardwood_cnt += 1
                # Outdoor asphalt / concrete court neutral grey-brown
                if 75 <= r <= 175 and 75 <= g <= 175 and 70 <= b <= 175 and max(r, g, b) - min(r, g, b) <= 22:
                    asphalt_cnt += 1

        grass_r = grass_cnt / total
        sky_r = sky_cnt / max(1, top_pixels)
        hardwood_r = hardwood_cnt / total
        asphalt_r = asphalt_cnt / total
        luma_mean = luma_sum / total
        luma_var = max(0.0, (luma_sq_sum / total) - (luma_mean * luma_mean))
        luma_std = math.sqrt(luma_var)

        result["analyzed"] = True
        result["grass_ratio"] = round(grass_r, 3)
        result["sky_ratio"] = round(sky_r, 3)
        result["hardwood_ratio"] = round(hardwood_r, 3)
        result["asphalt_ratio"] = round(asphalt_r, 3)
        result["luma_mean"] = round(luma_mean, 1)
        result["luma_std"] = round(luma_std, 1)

        b_pts = 0
        f_pts = 0
        reasons = []

        if grass_r >= 0.22:
            f_pts += 28
            reasons.append(f"🌿 Large grass/turf field ({int(grass_r * 100)}%)")
            if sky_r >= 0.18:
                f_pts += 8
                reasons.append("☀️ Open outdoor sky")
            # Outdoor park basketball courts often have grass around them too
            b_pts += 8
        elif grass_r >= 0.10 and sky_r >= 0.15:
            f_pts += 14
            b_pts += 8
            reasons.append("🌳 Outdoor park scenery")

        if hardwood_r >= 0.18:
            b_pts += 26
            reasons.append(f"🏀 Indoor gym/hardwood tones ({int(hardwood_r * 100)}%)")
        elif hardwood_r >= 0.09:
            b_pts += 12

        if asphalt_r >= 0.30 and grass_r < 0.25:
            b_pts += 14
            reasons.append("🛣️ Outdoor court/asphalt surface")

        result["bball_visual_pts"] = b_pts
        result["frisbee_visual_pts"] = f_pts
        result["visual_reasons"] = reasons
    except Exception:
        pass
    return result


def analyze_audio_signature(video_path: str | None) -> dict[str, Any]:
    """
    Extracts up to 20s of 8kHz mono PCM via ffmpeg and measures high-frequency sneaker/rim
    transients vs. low-frequency dribble thuds vs. outdoor field ambience.
    Pure stdlib (no numpy required on Cloud Run).
    """
    result = {
        "analyzed": False,
        "rms": 0.0,
        "hf_transient_ratio": 0.0,
        "lf_pulse_ratio": 0.0,
        "bball_audio_pts": 0,
        "frisbee_audio_pts": 0,
        "audio_reasons": [],
    }
    if not video_path or not os.path.isfile(video_path):
        return result

    try:
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", "2",
            "-t", "18",
            "-i", video_path,
            "-ac", "1",
            "-ar", "8000",
            "-f", "s16le",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=20)
        raw = proc.stdout
        if len(raw) < 4000:
            return result

        samples = array.array("h")
        samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
        n = len(samples)
        if n < 1000:
            return result

        # Analyze in 0.25s frames (2000 samples @ 8kHz)
        frame_sz = 2000
        num_frames = n // frame_sz
        hf_spikes = 0
        lf_pulses = 0
        excitement_bursts = 0
        max_frame_rms = 0.0
        active_frames = 0
        total_sq = 0.0

        for fi in range(num_frames):
            base = fi * frame_sz
            seg = samples[base : base + frame_sz]
            sq = 0.0
            diff_sq = 0.0
            prev = seg[0]
            zc = 0
            for s in seg:
                sq += s * s
                d = s - prev
                diff_sq += d * d
                if (s > 0 >= prev) or (s < 0 <= prev):
                    zc += 1
                prev = s
            rms = math.sqrt(sq / frame_sz) / 32768.0
            if rms > max_frame_rms:
                max_frame_rms = rms
            if rms > 0.14:
                excitement_bursts += 1
            total_sq += sq
            if rms > 0.015:
                active_frames += 1
            # High-frequency ratio (first-difference energy / total energy) + zero crossings
            hf_ratio = (diff_sq / (sq + 1.0))
            if rms > 0.025 and (hf_ratio > 0.45 or zc > 420):
                hf_spikes += 1
            if rms > 0.03 and hf_ratio < 0.18:
                lf_pulses += 1

        overall_rms = math.sqrt(total_sq / max(1, num_frames * frame_sz)) / 32768.0
        hf_frac = hf_spikes / max(1, num_frames)
        lf_frac = lf_pulses / max(1, num_frames)

        result["analyzed"] = True
        result["rms"] = round(overall_rms, 4)
        result["max_rms"] = round(max_frame_rms, 4)
        result["excitement_bursts"] = excitement_bursts
        result["hf_transient_ratio"] = round(hf_frac, 3)
        result["lf_pulse_ratio"] = round(lf_frac, 3)

        b_pts = 0
        f_pts = 0
        reasons = []

        # Basketball gyms & outdoor rims produce sharp high-freq squeaks/clangs + impulsive thuds
        if hf_frac >= 0.12:
            b_pts += 20
            reasons.append("🔊 High-freq sneaker/rim audio bursts")
        elif hf_frac >= 0.05:
            b_pts += 10
            reasons.append("🔊 Court audio transients")

        if lf_frac >= 0.10:
            b_pts += 10
            f_pts += 8
            reasons.append("🔊 Active rhythmic/outdoor audio")
        elif active_frames / max(1, num_frames) >= 0.5 and overall_rms >= 0.02:
            f_pts += 10
            reasons.append("🔊 Sustained outdoor/sideline ambience")

        result["bball_audio_pts"] = b_pts
        result["frisbee_audio_pts"] = f_pts
        result["audio_reasons"] = reasons
    except Exception:
        pass
    return result


def analyze_thumbnail_with_gemini(image_path: str) -> dict[str, Any] | None:
    """
    Optional high-accuracy Gemini Vision thumbnail classifier (uses GEMINI_API_KEY if set).
    Returns {"p_basketball": int, "p_frisbee": int, "reason": str} or None.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or not image_path or not os.path.isfile(image_path):
        return None
    try:
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        prompt = (
            "Look at this video thumbnail. Is this a Basketball game/pickup/shootaround, "
            "an Ultimate Frisbee game/field, or something else (family/home/other)? "
            "Err on the side of HIGH RECALL for sports (never miss a game). "
            "Respond ONLY with JSON: {\"p_basketball\": 0-100, \"p_frisbee\": 0-100, \"reason\": \"short phrase\"}."
        )
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        return {
            "p_basketball": int(max(0, min(100, float(parsed.get("p_basketball", 0))))),
            "p_frisbee": int(max(0, min(100, float(parsed.get("p_frisbee", 0))))),
            "reason": str(parsed.get("reason") or "Gemini Vision").strip(),
        }
    except Exception:
        return None


def score_media_item(
    item: dict[str, Any],
    locations: dict[str, dict[str, Any]],
    *,
    video_path: str | None = None,
    thumb_path: str | None = None,
    use_gemini: bool = False,
) -> dict[str, Any]:
    """
    Scores a single video/photo item for Basketball and Ultimate Frisbee probability.
    Optimized for HIGH RECALL so real games are never missed (even at unknown locations).
    """
    # 1. Merge probed metadata if local video exists
    lat = item.get("lat")
    lon = item.get("lon")
    duration_sec = item.get("duration_sec")
    width = item.get("width")
    height = item.get("height")
    probed: dict[str, Any] = {}

    if video_path and (duration_sec is None or lat is None or lon is None or not width or not height):
        probed = probe_video_metadata(video_path)
        if duration_sec is None:
            duration_sec = probed.get("duration_sec")
        if lat is None and probed.get("lat") is not None:
            lat = probed["lat"]
            lon = probed["lon"]
        if not width:
            width = probed.get("width")
        if not height:
            height = probed.get("height")

    b_score = 0.0
    f_score = 0.0
    reasons: list[str] = []

    # 2. GPS Geofence matching across ALL registered locations
    nearest_loc = None
    nearest_dist_m = None
    matched_location_slug = None
    has_gps = lat is not None and lon is not None and not (float(lat) == 0.0 and float(lon) == 0.0)

    if has_gps:
        lat_f, lon_f = float(lat), float(lon)
        for slug, loc in (locations or {}).items():
            llat, llon = loc.get("lat"), loc.get("lon")
            if llat is None or llon is None:
                continue
            d_m = haversine_m(lat_f, lon_f, float(llat), float(llon))
            if nearest_dist_m is None or d_m < nearest_dist_m:
                nearest_dist_m = d_m
                nearest_loc = loc

        if nearest_loc is not None and nearest_dist_m is not None:
            radius = float(nearest_loc.get("radius_m") or 350.0)
            sport = str(nearest_loc.get("sport") or "basketball").lower()
            loc_name = nearest_loc.get("short_name") or nearest_loc.get("name") or nearest_loc.get("slug")
            if nearest_dist_m <= radius:
                matched_location_slug = nearest_loc.get("slug")
                if sport == "frisbee":
                    f_score += 64
                    b_score += 8
                else:
                    b_score += 64
                    f_score += 8
                reasons.append(f"📍 {int(nearest_dist_m)}m from {loc_name} (+64)")
            elif nearest_dist_m <= radius * 2.5:
                matched_location_slug = nearest_loc.get("slug")
                if sport == "frisbee":
                    f_score += 38
                else:
                    b_score += 38
                reasons.append(f"📍 Near {loc_name} ({int(nearest_dist_m)}m, +38)")

    # 3. Duration / Length prior (high-recall)
    if duration_sec is not None:
        dur = float(duration_sec)
        if dur >= 600:
            b_score += 28
            f_score += 28
            reasons.append(f"⏱️ Full-game length ({int(dur // 60)}m{int(dur % 60):02d}s, +28)")
        elif dur >= 180:
            b_score += 22
            f_score += 22
            reasons.append(f"⏱️ Long run/point ({int(dur // 60)}m{int(dur % 60):02d}s, +22)")
        elif dur >= 45:
            b_score += 14
            f_score += 14
            reasons.append(f"⏱️ Clip length ({int(dur)}s, +14)")
        elif dur >= 15:
            b_score += 8
            f_score += 8
            reasons.append(f"⏱️ Short highlight ({int(dur)}s, +8)")
        elif dur < 8:
            b_score -= 6
            f_score -= 6
            reasons.append(f"⏱️ Very short ({dur:.1f}s)")

    # 4. Filename / Album / Title keywords
    text_blob = " ".join([
        str(item.get("filename") or ""),
        str(item.get("title") or ""),
        str(item.get("album") or ""),
        str(item.get("description") or ""),
    ]).lower()
    if any(kw in text_blob for kw in BBALL_KEYWORDS):
        b_score += 28
        reasons.append("🏷️ Basketball filename/album match (+28)")
    if any(kw in text_blob for kw in FRISBEE_KEYWORDS):
        f_score += 28
        reasons.append("🏷️ Frisbee filename/album match (+28)")

    # 5. Visual analysis (fast local RGB/HSV + optional Gemini Vision)
    vis = analyze_thumbnail_visuals(image_path=thumb_path, video_path=video_path)
    if vis["analyzed"]:
        b_score += vis["bball_visual_pts"]
        f_score += vis["frisbee_visual_pts"]
        reasons.extend(vis["visual_reasons"])

    gem_res = None
    if use_gemini and thumb_path and os.path.isfile(thumb_path):
        gem_res = analyze_thumbnail_with_gemini(thumb_path)
        if gem_res:
            # Blend Gemini Vision strongly while preserving GPS recall
            b_score = max(b_score, gem_res["p_basketball"]) if gem_res["p_basketball"] >= 40 else (b_score * 0.5 + gem_res["p_basketball"] * 0.5)
            f_score = max(f_score, gem_res["p_frisbee"]) if gem_res["p_frisbee"] >= 40 else (f_score * 0.5 + gem_res["p_frisbee"] * 0.5)
            reasons.append(f"✨ Gemini Vision: {gem_res['reason']}")

    # 6. Audio spectral analysis
    aud = analyze_audio_signature(video_path)
    if aud["analyzed"]:
        b_score += aud["bball_audio_pts"]
        f_score += aud["frisbee_audio_pts"]
        reasons.extend(aud["audio_reasons"])

    # 7. High-recall safety net for unknown locations (never miss a long game!)
    if duration_sec is not None and float(duration_sec) >= 180:
        if not gem_res or max(gem_res["p_basketball"], gem_res["p_frisbee"]) >= 15:
            if max(b_score, f_score) < 38:
                b_score = max(b_score, 38)
                f_score = max(f_score, 36)
                reasons.append("🛡️ High-recall safety net (3+ min video at unmapped location)")

    p_bball = int(max(0, min(99, round(b_score))))
    p_frisbee = int(max(0, min(99, round(f_score))))
    p_sports = max(p_bball, p_frisbee)

    if p_bball >= p_frisbee and p_bball > 0:
        predicted_sport = "basketball"
    elif p_frisbee > p_bball:
        predicted_sport = "frisbee"
    else:
        predicted_sport = "unknown"

    if p_sports >= 70:
        bucket = "definite"
    elif p_sports >= 35:
        bucket = "likely"
    elif p_sports >= 18:
        bucket = "borderline"
    else:
        bucket = "unlikely"

    new_loc_candidate = bool(has_gps and not matched_location_slug and p_sports >= 35)

    # 8. Clip Quality & Highlight / Full Run / Blooper / Stinker Auto-Grade
    q_score = 55
    q_flags: list[str] = []
    max_dim = max(int(width or 0), int(height or 0))
    if max_dim >= 3000:
        q_score += 20
        q_flags.append("4K UHD")
    elif max_dim >= 1800:
        q_score += 14
        q_flags.append("1080p HD")
    elif max_dim >= 1200:
        q_score += 8
        q_flags.append("720p")
    elif 0 < max_dim < 700:
        q_score -= 18
        q_flags.append("⚠️ Low-res")

    if vis.get("analyzed"):
        lm = float(vis.get("luma_mean", 100))
        ls = float(vis.get("luma_std", 40))
        if lm < 28 or ls < 14:
            q_score -= 35
            q_flags.append("🌑 Dark / pocket / blurry frame")
        elif lm > 235 and ls < 18:
            q_score -= 25
            q_flags.append("☀️ Washed-out frame")

    if aud.get("analyzed"):
        bursts = int(aud.get("excitement_bursts") or 0)
        if bursts >= 3:
            q_score += 16
            q_flags.append("🔥 Crowd/reaction audio spike")
        elif float(aud.get("rms") or 0) < 0.004:
            q_score -= 10
            q_flags.append("🔇 Nearly silent")

    dur_f = float(duration_sec) if duration_sec is not None else None
    if dur_f is not None:
        if dur_f < 4.5:
            q_score -= 26
            q_flags.append(f"⚠️ Very short ({dur_f:.1f}s)")
        elif 8 <= dur_f <= 75:
            q_score += 10
            q_flags.append("⚡ Highlight-length clip")
        elif dur_f >= 180:
            q_score += 12
            q_flags.append("🎬 Full-run length")

    q_score = int(max(0, min(100, q_score)))
    if q_score < 32 or (dur_f is not None and dur_f < 4.5 and p_sports < 60):
        suggested_grade = "stinker"
    elif dur_f is not None and dur_f >= 180:
        suggested_grade = "full_game"
    elif q_score >= 62 and p_sports >= 30:
        suggested_grade = "highlight"
    else:
        suggested_grade = "unreviewed"

    return {
        "p_basketball": p_bball,
        "p_frisbee": p_frisbee,
        "p_sports": p_sports,
        "predicted_sport": predicted_sport,
        "bucket": bucket,
        "quality_score": q_score,
        "suggested_grade": suggested_grade,
        "quality_flags": q_flags,
        "matched_location_slug": matched_location_slug,
        "nearest_location_name": (nearest_loc.get("short_name") if nearest_loc else ""),
        "nearest_distance_m": round(nearest_dist_m, 1) if nearest_dist_m is not None else None,
        "lat": float(lat) if has_gps else None,
        "lon": float(lon) if has_gps else None,
        "duration_sec": round(float(duration_sec), 1) if duration_sec is not None else None,
        "new_location_candidate": new_loc_candidate,
        "reasons": reasons or ["No strong sport signal detected yet"],
    }

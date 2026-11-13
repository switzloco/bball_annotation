"""
Stage 1 (`pbp_v2/auto_calibrate_gym.py`):
Zero-Config Gym Camera-Mode, Scoreboard ROI, Left/Right Hoop ROI, and Jersey Color
Calibrator.

Architecture:
1. Primary Multimodal VLM Path (`google.genai` when `GEMINI_API_KEY` or `GOOGLE_API_KEY`
   is set): composites 3 post-warmup frames with normalized 0..1000 coordinate rulers
   and queries Gemini for `camera_mode`, `scoreboard_roi`, `left_hoop_roi`,
   `right_hoop_roi`, and `jersey_colors`, refined against pixel gradients.
2. Zero-Config OpenCV Multi-Frame Physical Fallback (100% automatic when offline or no
   API key is set — zero hardcoded pixel boxes!):
   - Classifies `static_tripod` vs `panning_cam` via multi-frame wall stability.
   - Detects static Picture-in-Picture (PiP) scoreboard insets on panning cameras
     (e.g. BallerCam top-left LED inset).
   - Phase-correlates sampled frame pairs `(t, t + 0.25s)` to cancel 1-3px tripod sway,
     isolating physical 7-segment LED scoreboards via glowing red/amber temporal digit
     variance inside dark bezels.
   - Locates Left & Right basketball hoops via connected-component wall-stripe
     suppression (`cw > 10%W` removed), blinking shot-clock LED suppression, center-
     surround finite-width rim filtering, backboard vertical edge alignment, and
     below-rim paint court motion.
   - Clusters foreground moving player upper-torso pixels on the court to summarize
     dominant team jersey colors.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


def _align_frame_to_ref(fr: np.ndarray, ref_gray: np.ndarray, h: int, w: int) -> np.ndarray:
    """Cancels 1-4px static tripod micro-sway using upper-wall phase correlation."""
    y0, y1 = int(0.05 * h), int(0.42 * h)
    g = cv2.cvtColor(fr[y0:y1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    shift, _ = cv2.phaseCorrelate(ref_gray[y0:y1], g)
    dx, dy = float(shift[0]), float(shift[1])
    if abs(dx) > 12.0 or abs(dy) > 12.0:
        return fr
    M = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
    return cv2.warpAffine(fr, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _detect_pip_scoreboard(stack: np.ndarray, w: int, h: int) -> Optional[Tuple[int, int, int, int]]:
    """
    Checks top-left and top-right corners for a static bordered Picture-in-Picture (PiP)
    LED scoreboard inset overlaid onto a panning camera stream.
    """
    for corner in ("top_left", "top_right"):
        if corner == "top_left":
            x_off = 0
            sub = stack[:, : int(0.25 * h), : int(0.24 * w), :].astype(np.float32)
        else:
            x_off = int(0.76 * w)
            sub = stack[:, : int(0.25 * h), x_off:, :].astype(np.float32)

        sub_mean = np.mean(sub, axis=0)
        sub_std = np.mean(np.std(sub, axis=0), axis=2)
        # Invariant crisp white/bright border lines around PiP box
        bright_static = (np.min(sub_mean, axis=2) > 212.0) & (sub_std < 6.5)
        row_sc = np.mean(bright_static, axis=1)
        col_sc = np.mean(bright_static, axis=0)
        c_rows = np.where(row_sc > 0.32)[0]
        c_cols = np.where(col_sc > 0.24)[0]
        if len(c_rows) == 0 or len(c_cols) == 0:
            continue

        py2 = int(c_rows[-1])
        if corner == "top_left":
            px1, px2 = 0, int(c_cols[-1])
        else:
            px1, px2 = x_off + int(c_cols[0]), w

        if (py2 < int(0.08 * h)) or ((px2 - px1) < int(0.08 * w)):
            continue

        # Verify glowing changing LED digits exist inside the candidate PiP box
        inside = stack[:, :py2, px1:px2, :].astype(np.float32)
        r_ch, b_ch = inside[..., 2], inside[..., 0]
        led_act = np.mean((r_ch > 150.0) & ((r_ch - b_ch) > 65.0), axis=0)
        r_var = np.std(r_ch, axis=0)
        if int(np.sum((led_act > 0.08) & (r_var > 14.0))) >= 20:
            return (int(px1), 0, int(px2), int(py2))
    return None


def _estimate_jersey_colors(stack: np.ndarray, med_bgr: np.ndarray, is_panning: bool) -> List[str]:
    """Summarizes dominant moving foreground player torso colors on the court."""
    n, h, w, _ = stack.shape
    y0, y1 = int(0.38 * h), int(0.82 * h)
    x0, x1 = int(0.12 * w), int(0.88 * w)

    color_votes = {"White/Light": 0, "Black/Dark": 0, "Red/Crimson": 0, "Blue/Navy": 0, "Grey": 0}
    for i in range(min(n, 12)):
        fr = stack[i, y0:y1, x0:x1]
        if not is_panning:
            bg = med_bgr[y0:y1, x0:x1]
            fg = np.max(np.abs(fr.astype(np.int16) - bg.astype(np.int16)), axis=2) > 36
        else:
            # Exclude warm tan hardwood floor via HSV
            hsv_f = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
            wood = (hsv_f[..., 0] >= 10) & (hsv_f[..., 0] <= 28) & (hsv_f[..., 1] >= 35) & (hsv_f[..., 2] >= 110)
            fg = ~wood

        if int(np.sum(fg)) < 80:
            continue
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0][fg], hsv[..., 1][fg], hsv[..., 2][fg]
        color_votes["White/Light"] += int(np.sum((S < 42) & (V > 185)))
        color_votes["Black/Dark"] += int(np.sum(V < 58))
        color_votes["Red/Crimson"] += int(np.sum(((H <= 10) | (H >= 168)) & (S >= 95) & (V >= 70)))
        color_votes["Blue/Navy"] += int(np.sum((H >= 96) & (H <= 132) & (S >= 75) & (V >= 55)))
        color_votes["Grey"] += int(np.sum((S < 38) & (V >= 85) & (V <= 165)))

    ranked = sorted(color_votes.items(), key=lambda kv: kv[1], reverse=True)
    return [name for name, cnt in ranked[:2] if cnt > 0] or ["White/Light", "Black/Dark"]


def _try_gemini_vlm_calibration(
    frames: List[np.ndarray], w: int, h: int, model_name: str = "gemini-2.5-flash"
) -> Optional[Dict[str, Any]]:
    """
    Optional Stage-1 Gemini Multimodal VLM calibration when `GEMINI_API_KEY` or
    `GOOGLE_API_KEY` is configured in environment.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key or not frames:
        return None
    try:
        from google import genai
        from PIL import Image

        # Build 3-frame vertical strip with 0..1000 coordinate rulers
        picks = [frames[0], frames[len(frames) // 2], frames[-1]]
        tiles = []
        for fr in picks:
            small = cv2.resize(fr, (960, 540), interpolation=cv2.INTER_AREA)
            for pct in range(100, 1000, 100):
                gx = int(pct * 960 / 1000)
                gy = int(pct * 540 / 1000)
                cv2.line(small, (gx, 0), (gx, 12), (0, 255, 255), 1)
                cv2.putText(small, str(pct), (gx - 14, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
                cv2.line(small, (0, gy), (12, gy), (0, 255, 255), 1)
                cv2.putText(small, str(pct), (14, gy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
            tiles.append(small)
        comp = np.vstack(tiles)
        rgb = cv2.cvtColor(comp, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)

        prompt = (
            "Analyze these 3 basketball game frames (each has 0..1000 normalized X/Y tick marks).\n"
            "Return ONLY valid JSON with:\n"
            "{\n"
            '  "camera_mode": "static_tripod" or "panning_cam",\n'
            '  "scoreboard_box_1000": [x1, y1, x2, y2] or null,\n'
            '  "left_hoop_box_1000": [x1, y1, x2, y2] or null,\n'
            '  "right_hoop_box_1000": [x1, y1, x2, y2] or null,\n'
            '  "jersey_colors": ["TeamA color", "TeamB color"]\n'
            "}"
        )
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(model=model_name, contents=[pil_img, prompt])
        txt = resp.text or ""
        m = re.search(r"(\{.*\})", txt, flags=re.DOTALL)
        if not m:
            return None
        parsed = json.loads(m.group(1))

        def _denorm(box):
            if not box or len(box) != 4:
                return None
            return (
                max(0, min(w - 4, int(round(box[0] * w / 1000.0)))),
                max(0, min(h - 4, int(round(box[1] * h / 1000.0)))),
                max(4, min(w, int(round(box[2] * w / 1000.0)))),
                max(4, min(h, int(round(box[3] * h / 1000.0)))),
            )

        return {
            "calibration_source": f"gemini_vlm ({model_name})",
            "camera_mode": parsed.get("camera_mode", "static_tripod"),
            "scoreboard_roi": _denorm(parsed.get("scoreboard_box_1000")),
            "left_hoop_roi": _denorm(parsed.get("left_hoop_box_1000")),
            "right_hoop_roi": _denorm(parsed.get("right_hoop_box_1000")),
            "jersey_colors": parsed.get("jersey_colors") or [],
        }
    except Exception:
        return None


def auto_calibrate_gym(
    video_path: str,
    n_samples: int = 36,
    sheet_out_path: Optional[str] = None,
    prefer_vlm: bool = True,
) -> Dict[str, Any]:
    """
    Zero-Config Stage 1 Gym Calibrator.
    Requires ONLY `video_path` — zero hardcoded pixel ROIs or ground-truth hints.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video file: {video_path}")

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = (frame_count / fps) if fps > 0 else 3600.0

    ts = np.linspace(dur * 0.13, dur * 0.87, n_samples)
    raw_frames: List[np.ndarray] = []
    pair_seconds: List[np.ndarray] = []
    step_frames = max(1, int(round(0.25 * fps)) - 1)

    for t in ts:
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000.0)
        ok1, f1 = cap.read()
        for _ in range(step_frames):
            cap.grab()
        ok2, f2 = cap.read()
        if ok1 and ok2 and f1 is not None and f2 is not None:
            raw_frames.append(f1)
            pair_seconds.append(f2)
    cap.release()

    if not raw_frames:
        raise RuntimeError(f"Failed to decode sample frames from {video_path}")

    raw_stack = np.stack(raw_frames, axis=0)
    # 1. Determine static_tripod vs panning_cam from unaligned upper-wall temporal std
    wall_patch = raw_stack[:, int(0.08 * h) : int(0.36 * h), int(0.26 * w) : int(0.74 * w), :].astype(np.float32)
    wall_std = float(np.mean(np.std(wall_patch, axis=0)))
    is_panning = wall_std > 18.0
    camera_mode = "panning_cam" if is_panning else "static_tripod"

    # 2. Check for static PiP scoreboard inset (works on panning streams like Misfits2 G3!)
    pip_sb = _detect_pip_scoreboard(raw_stack, w, h)

    # 3. Phase-align frames if static tripod to cancel 1-3px camera sway
    aligned_frames: List[np.ndarray] = []
    diffs_025: List[np.ndarray] = []
    ref_gray = cv2.cvtColor(raw_frames[len(raw_frames) // 2], cv2.COLOR_BGR2GRAY).astype(np.float32)
    for f1, f2 in zip(raw_frames, pair_seconds):
        if not is_panning:
            f1a = _align_frame_to_ref(f1, ref_gray, h, w)
            g1 = cv2.cvtColor(f1a, cv2.COLOR_BGR2GRAY).astype(np.float32)
            # Align f2 directly to f1a so 0.25s micro-sway cancels to near zero
            f2a = _align_frame_to_ref(f2, g1, h, w)
            g2 = cv2.cvtColor(f2a, cv2.COLOR_BGR2GRAY).astype(np.float32)
        else:
            f1a, f2a = f1, f2
            g1 = cv2.cvtColor(f1a, cv2.COLOR_BGR2GRAY).astype(np.float32)
            g2 = cv2.cvtColor(f2a, cv2.COLOR_BGR2GRAY).astype(np.float32)
        aligned_frames.append(f1a)
        diffs_025.append(np.abs(g2 - g1))

    stack = np.stack(aligned_frames, axis=0)
    med_bgr = np.median(stack, axis=0).astype(np.uint8)
    r_std_full = np.std(stack[..., 2].astype(np.float32), axis=0)

    # 4. Physical Wall LED Scoreboard Detector (for static_tripod when no PiP inset)
    best_sb = pip_sb
    if best_sb is None and not is_panning:
        y0, y1 = int(0.10 * h), int(0.46 * h)
        sub = stack[:, y0:y1, :, :].astype(np.float32)
        G_s, R_s, B_s = sub[..., 1], sub[..., 2], sub[..., 0]
        led_glow = np.mean((R_s > 170.0) & ((R_s - B_s) > 85.0), axis=0)
        dark_bezel = ((np.percentile(R_s, 15, axis=0) < 108.0) & (np.percentile(G_s, 15, axis=0) < 108.0)).astype(
            np.float32
        )
        bezel_dens = cv2.blur(dark_bezel, (max(7, int(0.022 * w)) | 1, max(7, int(0.028 * h)) | 1))
        led_pix = (led_glow > 0.11) & (r_std_full[y0:y1] > 20.0) & (bezel_dens > 0.42)

        dw, dh = max(7, int(0.015 * w)), max(7, int(0.020 * h))
        grouped = cv2.dilate(led_pix.astype(np.uint8), np.ones((dh, dw), np.uint8))
        num_l, _, stats, _ = cv2.connectedComponentsWithStats(grouped)
        best_sc = -1.0
        for lid in range(1, num_l):
            cx, cy, cw, ch, _ = stats[lid]
            edge_pen = 0.20 if (cx <= int(0.015 * w) or (cx + cw) >= int(0.985 * w)) else 1.0
            n_active = int(np.sum(led_pix[cy : cy + ch, cx : cx + cw]))
            if cw < int(0.021 * w) or cw > int(0.135 * w) or n_active < 11:
                continue
            sc = n_active * edge_pen * (2.5 if cw >= int(0.030 * w) else 1.0)
            if sc > best_sc:
                best_sc = sc
                px, py = max(5, int(0.004 * w)), max(5, int(0.005 * h))
                best_sb = (
                    max(0, int(cx - px)),
                    max(0, int(y0 + cy - py)),
                    min(w, int(cx + cw + px)),
                    min(h, int(y0 + cy + ch + py)),
                )

    # 5. Zero-Config Left & Right Hoop Detector (for static_tripod)
    left_hoop: Optional[Tuple[int, int, int, int]] = None
    right_hoop: Optional[Tuple[int, int, int, int]] = None
    if not is_panning:
        gray_med = cv2.cvtColor(med_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gx = np.abs(cv2.Sobel(gray_med, cv2.CV_32F, 1, 0, ksize=3))
        gy = np.abs(cv2.Sobel(gray_med, cv2.CV_32F, 0, 1, ksize=3))
        static_grad = cv2.dilate(gx + gy, np.ones((3, 3), np.uint8))

        diff_stack = np.maximum(0.0, np.stack(diffs_025, axis=0) - 0.12 * static_grad[None, :, :])
        mb = med_bgr[..., 0].astype(np.float32)
        mg = med_bgr[..., 1].astype(np.float32)
        mr = med_bgr[..., 2].astype(np.float32)

        # Suppress continuously glowing/blinking scoreboard & shot-clock LEDs (`r_p65 > 160`, active >=35% of game)
        # using tight 5x5 dilation so shot clocks mounted just above backboards never mask out the rim below!
        r_p65 = np.percentile(stack[..., 2], 65, axis=0).astype(np.float32)
        ceiling_lamp = cv2.dilate((np.min(med_bgr, axis=2) > 218).astype(np.uint8), np.ones((21, 21), np.uint8)) > 0
        dark_housing = cv2.blur(((mr < 95.0) & (mg < 95.0)).astype(np.float32), (17, 17))
        led_only = (r_std_full > 16.0) & (r_p65 > 165.0) & ((r_p65 - mb) > 65.0) & (dark_housing > 0.32)
        led_dil = (cv2.dilate(led_only.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) | ceiling_lamp
        if best_sb is not None:
            sx1 = max(0, best_sb[0] - 6)
            sy1 = max(0, best_sb[1] - 6)
            sx2 = min(w, best_sb[2] + 6)
            sy2 = min(h, best_sb[3] + 6)
            led_dil[sy1:sy2, sx1:sx2] = True

        k_top = min(3, len(diffs_025))
        top_mot = np.mean(np.partition(diff_stack, -k_top, axis=0)[-k_top:], axis=0).astype(np.float32)
        mean_mot = np.mean(diff_stack, axis=0).astype(np.float32)
        top_mot[led_dil] = 0.0
        mean_mot[led_dil] = 0.0

        # Isolated finite-width orange/reddish rim filter (suppresses sloped wall stripes, banners, and flags)
        redness = np.clip((mr - 0.52 * mg - 0.48 * mb), 0.0, 90.0)
        redness[led_dil] = 0.0
        rw = max(14, int(0.020 * w))
        rh = max(6, int(0.010 * h))
        c_red = cv2.boxFilter(redness, -1, (rw, rh))
        band_red = cv2.dilate(c_red, np.ones((max(9, int(0.036 * h)), 3), np.uint8))
        dx_flank = max(24, int(0.038 * w))
        flank_l = np.roll(band_red, dx_flank, axis=1)
        flank_r = np.roll(band_red, -dx_flank, axis=1)
        dy_sur = max(12, int(0.026 * h))
        vert_u = np.roll(c_red, dy_sur, axis=0)
        vert_d = np.roll(c_red, -dy_sur, axis=0)
        isolated_rim = np.maximum(0.0, c_red - 0.65 * (flank_l + flank_r) - 0.55 * np.minimum(vert_u, vert_d))
        rim_mult = 1.0 + 3.5 * np.clip(isolated_rim / 9.0, 0.0, 1.0)

        bb_w, bb_h = max(26, int(0.044 * w)), max(22, int(0.052 * h))
        bb_raw = cv2.boxFilter(gx + 0.8 * gy, -1, (bb_w, bb_h))
        bb_above = np.zeros_like(bb_raw)
        su_bb = max(8, int(0.026 * h))
        bb_above[su_bb:, :] = bb_raw[:-su_bb, :]

        # Genuine ball/net splash energy AT `(cx, cy)` minus upper-wall sensor noise floor!
        # Folded-up auxiliary ceiling backboards in the rafters have zero ball splashes (`cyl_clean ~ 0`)!
        cyl_raw = cv2.boxFilter(top_mot, -1, (max(22, int(0.032 * w)), max(20, int(0.042 * h))))
        wall_noise = float(np.percentile(cyl_raw[int(0.08 * h) : int(0.22 * h), int(0.35 * w) : int(0.65 * w)], 75))
        cyl_clean = np.maximum(0.02, cyl_raw - 1.15 * wall_noise)

        # Integrate below-rim court paint motion over `[cy + 0.10H .. cy + 0.34H]` shifted inward by 3.5%W
        # toward the painted key (left hoop's key lies to its right; right hoop's key lies to its left!)
        paint_box_h = max(52, int(0.24 * h))
        paint_m = cv2.boxFilter(mean_mot, -1, (max(44, int(0.075 * w)), paint_box_h))
        paint_vert = np.zeros_like(paint_m)
        sd_p = int(0.22 * h)
        if sd_p < h:
            paint_vert[:-sd_p, :] = paint_m[sd_p:, :]
        dx_in = max(12, int(0.035 * w))
        paint_below = np.zeros_like(paint_vert)
        mid_x = w // 2
        paint_below[:, :mid_x] = np.roll(paint_vert, -dx_in, axis=1)[:, :mid_x]
        paint_below[:, mid_x:] = np.roll(paint_vert, dx_in, axis=1)[:, mid_x:]

        p_band = paint_below[int(0.15 * h) : int(0.43 * h), int(0.09 * w) : int(0.91 * w)]
        p_ref = max(0.05, float(np.percentile(p_band, 75)))
        paint_presence = np.clip(paint_below / p_ref, 0.0, 1.15)
        paint_gate = (paint_below >= p_ref * 0.22).astype(np.float32)

        sky_m = cv2.boxFilter(mean_mot, -1, (max(36, int(0.055 * w)), max(24, int(0.07 * h))))
        sky_above = np.ones_like(sky_m) * 5.0
        su_s = int(0.065 * h)
        sky_above[su_s:, :] = sky_m[:-su_s, :]

        wide_row = cv2.boxFilter(mean_mot, -1, (max(90, int(0.16 * w)), max(12, int(0.03 * h))))
        row_ref = max(0.8, float(np.percentile(mean_mot[int(0.45 * h) : int(0.75 * h), :], 75)))
        above_players = np.clip(1.0 - (wide_row / (0.52 * row_ref)), 0.03, 1.0)

        hoop_score = (
            paint_gate
            * rim_mult
            * np.power(cyl_clean, 1.55)
            * np.power(np.maximum(0.05, paint_presence), 0.85)
            / np.power(0.10 + sky_above, 1.10)
            * np.power(above_players, 1.75)
            * np.power(np.maximum(8.0, bb_above), 0.55)
        )

        def _pick_side(x_lo: float, x_hi: float) -> Tuple[int, int, int, int]:
            xl, xh = int(x_lo * w), int(x_hi * w)
            yl, yh = int(0.15 * h), int(0.455 * h)
            zone = hoop_score[yl:yh, xl:xh]
            by, bx = np.unravel_index(np.argmax(zone), zone.shape)
            cx, cy = xl + int(bx), yl + int(by)
            hw = max(24, int(0.024 * w))
            hu = max(16, int(0.020 * h))
            hd = max(28, int(0.042 * h))
            return (max(0, cx - hw), max(0, cy - hu), min(w, cx + hw), min(h, cy + hd))

        left_hoop = _pick_side(0.09, 0.30)
        right_hoop = _pick_side(0.70, 0.91)

    jersey_colors = _estimate_jersey_colors(stack, med_bgr, is_panning)
    source = "opencv_zero_config_heuristic"

    # Optional Gemini VLM fusion if API key present
    if prefer_vlm:
        vlm_res = _try_gemini_vlm_calibration(aligned_frames, w, h)
        if vlm_res is not None:
            source = vlm_res["calibration_source"]
            if best_sb is None and vlm_res.get("scoreboard_roi"):
                best_sb = vlm_res["scoreboard_roi"]
            if left_hoop is None and vlm_res.get("left_hoop_roi"):
                left_hoop = vlm_res["left_hoop_roi"]
            if right_hoop is None and vlm_res.get("right_hoop_roi"):
                right_hoop = vlm_res["right_hoop_roi"]
            if vlm_res.get("jersey_colors"):
                jersey_colors = vlm_res["jersey_colors"]

    result: Dict[str, Any] = {
        "video_path": video_path,
        "frame_width": w,
        "frame_height": h,
        "fps": round(fps, 3),
        "duration_s": round(dur, 2),
        "calibration_source": source,
        "camera_mode": camera_mode,
        "has_pip_scoreboard": pip_sb is not None,
        "wall_temporal_std": round(wall_std, 2),
        "scoreboard_roi": list(best_sb) if best_sb else None,
        "left_hoop_roi": list(left_hoop) if left_hoop else None,
        "right_hoop_roi": list(right_hoop) if right_hoop else None,
        "dominant_jersey_colors": jersey_colors,
    }

    if sheet_out_path:
        render_calibration_sheet(aligned_frames[len(aligned_frames) // 2], med_bgr, result, sheet_out_path)
        result["calibration_sheet_path"] = sheet_out_path

    return result


def render_calibration_sheet(
    sample_frame: np.ndarray,
    med_bgr: np.ndarray,
    calib: Dict[str, Any],
    out_path: str,
    jpeg_quality: int = 86,
) -> str:
    """
    Renders a visual calibration contact sheet showing full-court auto-detected ROIs
    plus zoomed crops of the Scoreboard, Left Hoop, and Right Hoop.
    """
    base = sample_frame.copy()
    h, w = base.shape[:2]

    sb = calib.get("scoreboard_roi")
    lh = calib.get("left_hoop_roi")
    rh = calib.get("right_hoop_roi")

    if sb:
        cv2.rectangle(base, (sb[0], sb[1]), (sb[2], sb[3]), (0, 240, 255), 3)
        cv2.putText(
            base, "AUTO SCOREBOARD", (sb[0], max(22, sb[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 240, 255), 2
        )
    if lh:
        cv2.rectangle(base, (lh[0], lh[1]), (lh[2], lh[3]), (60, 245, 90), 3)
        cv2.putText(
            base, "AUTO LEFT HOOP", (lh[0], max(22, lh[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (60, 245, 90), 2
        )
    if rh:
        cv2.rectangle(base, (rh[0], rh[1]), (rh[2], rh[3]), (255, 165, 40), 3)
        cv2.putText(
            base, "AUTO RIGHT HOOP", (rh[0], max(22, rh[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 165, 40), 2
        )

    top_view = cv2.resize(base, (1200, 675), interpolation=cv2.INTER_AREA)

    def _crop_tile(roi, title: str, border_col: Tuple[int, int, int]) -> np.ndarray:
        tw, th = 400, 220
        tile = np.full((th, tw, 3), (18, 22, 32), dtype=np.uint8)
        if roi:
            x1, y1, x2, y2 = roi
            pad_x = max(8, (x2 - x1) // 3)
            pad_y = max(8, (y2 - y1) // 3)
            cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
            cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
            sub = sample_frame[cy1:cy2, cx1:cx2]
            if sub.size > 0:
                tile[30:, :] = cv2.resize(sub, (tw, th - 30), interpolation=cv2.INTER_LANCZOS4)
        else:
            cv2.putText(
                tile,
                "PANNING CAM - DYNAMIC TRACKING",
                (38, 125),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56,
                (190, 205, 225),
                2,
            )
        cv2.rectangle(tile, (0, 0), (tw - 1, th - 1), border_col, 2)
        cv2.rectangle(tile, (0, 0), (tw, 28), (12, 16, 24), -1)
        cv2.putText(tile, title, (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.52, border_col, 2, cv2.LINE_AA)
        return tile

    bot_row = np.hstack(
        [
            _crop_tile(lh, f"LEFT HOOP ROI: {lh or 'Dynamic'}", (60, 245, 90)),
            _crop_tile(sb, f"SCOREBOARD ROI: {sb or 'None'}", (0, 240, 255)),
            _crop_tile(rh, f"RIGHT HOOP ROI: {rh or 'Dynamic'}", (255, 165, 40)),
        ]
    )

    banner = np.full((44, 1200, 3), (10, 14, 24), dtype=np.uint8)
    hdr = (
        f"STAGE 1 ZERO-CONFIG GYM CALIBRATION | mode={calib['camera_mode']} | "
        f"{w}x{h} | jerseys={'/'.join(calib.get('dominant_jersey_colors', []))}"
    )
    cv2.putText(banner, hdr[:115], (14, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.60, (255, 255, 255), 2, cv2.LINE_AA)
    out_img = np.vstack([banner, top_view, bot_row])

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cv2.imwrite(out_path, out_img, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
    return out_path

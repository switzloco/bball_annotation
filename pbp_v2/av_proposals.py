"""
Stage 2A (`pbp_v2/av_proposals.py`):
Fast Multimodal Audio/Visual & Physical LED Scoreboard Proposal Extractor.

1. 10 Hz Audio Spectral Extractor (`ffmpeg` -> 22,050 Hz mono PCM -> 0.1s STFT):
   - Referee Whistles (`2.8 - 4.2 kHz` narrowband tonal prominence)
   - Period Horns / Buzzers (`350 - 950 Hz` sustained harmonic energy)
   - Rim Clangs (`400 - 1,200 Hz` percussive positive spectral flux)
   - Net Swishes (`4.0 - 10.0 kHz` high-frequency friction bursts)
2. Physical LED Scoreboard Change-Point & Live-Clock Detector (`2 Hz` native-res crop):
   - Separates ticking game-clock LEDs from Home/Guest score digit LEDs
   - Infers live running-clock intervals (`p1_tipoff_sec`, `halftime`, `p2_tipoff_sec`)
   - Detects discrete score step increments (`led_home_flips`, `led_guest_flips`, `led_any_flips`)
3. OpenCV Hoop-Cylinder Optical Energy & Panning-Camera Tracker (`3 Hz` stream):
   - Static tripod: continuous `left_rim_energy(t)` and `right_rim_energy(t)` + native-res
     local refinement helper
   - Panning AI camera (BallerCam): continuous horizontal optical pan velocity `pan_vx(t)`,
     active court side `court_pan_pos(t)` (`-1 = left`, `+1 = right`), dynamic in-frame
     rim-zone splash energy, and post-possession pan turnaround timestamps.
"""

import subprocess
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks


def _robust_z(arr: np.ndarray) -> np.ndarray:
    if arr.size == 0:
        return arr
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med))) * 1.4826
    scale = max(mad, float(np.std(arr)) * 0.5, 1e-6)
    return (arr - med) / scale


def extract_audio_10hz(video_path: str, sr: int = 22050) -> Dict[str, Any]:
    """
    Decodes full-game audio via `ffmpeg` at 22,050 Hz mono (`Nyquist = 11,025 Hz`,
    covering the full 4-10 kHz net-swish band) and extracts 10 Hz (`0.10s` hop)
    spectral impulse tracks.
    """
    hop = sr // 10  # 2205 samples = exact 0.10s step
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-i",
        video_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sr),
        "-f",
        "s16le",
        "-",
    ]
    try:
        raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    except Exception:
        return {
            "hz": 10.0,
            "n_steps": 0,
            "duration_s": 0.0,
            "whistle_z": np.zeros(1, dtype=np.float32),
            "buzzer_z": np.zeros(1, dtype=np.float32),
            "clang_z": np.zeros(1, dtype=np.float32),
            "swish_z": np.zeros(1, dtype=np.float32),
            "rim_audio_z": np.zeros(1, dtype=np.float32),
            "whistle_peaks": [],
            "buzzer_peaks": [],
            "rim_audio_peaks": [],
        }

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    n_steps = max(1, len(samples) // hop)
    frames = samples[: n_steps * hop].reshape(n_steps, hop)
    win = np.hanning(hop).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames * win, axis=1))
    freqs = np.fft.rfftfreq(hop, d=1.0 / sr)

    # 1. Referee Whistle (2.8 - 4.2 kHz narrowband tonal crest)
    m_whistle = (freqs >= 2800.0) & (freqs <= 4200.0)
    m_whistle_core = (freqs >= 3150.0) & (freqs <= 4150.0)
    m_bg = (freqs >= 1400.0) & (freqs <= 6500.0)
    w_band = np.mean(spec[:, m_whistle] ** 2, axis=1)
    w_crest = np.max(spec[:, m_whistle_core], axis=1) / (np.median(spec[:, m_bg], axis=1) + 1e-5)
    whistle_raw = uniform_filter1d(w_crest * np.sqrt(w_band + 1e-7), size=2)
    whistle_z = np.clip(_robust_z(whistle_raw), -2.0, 25.0).astype(np.float32)

    # 2. Horn / Buzzer (350 - 950 Hz sustained harmonic over 0.6s)
    m_horn = (freqs >= 350.0) & (freqs <= 950.0)
    m_low_bg = (freqs >= 120.0) & (freqs <= 2000.0)
    horn_tonal = np.max(spec[:, m_horn], axis=1) / (np.median(spec[:, m_low_bg], axis=1) + 1e-5)
    horn_e = np.mean(spec[:, m_horn] ** 2, axis=1)
    buzzer_raw = uniform_filter1d(horn_tonal * np.sqrt(horn_e + 1e-7), size=6)
    buzzer_z = np.clip(_robust_z(buzzer_raw), -2.0, 25.0).astype(np.float32)

    # 3. Rim Clang (400 - 1,200 Hz percussive positive flux)
    m_clang = (freqs >= 400.0) & (freqs <= 1200.0)
    clang_sub = np.log1p(1000.0 * spec[:, m_clang] ** 2)
    clang_diff = np.maximum(0.0, np.diff(clang_sub, axis=0, prepend=clang_sub[:1]))
    clang_flux = np.mean(clang_diff, axis=1)
    clang_z = np.clip(_robust_z(clang_flux), -2.0, 20.0).astype(np.float32)

    # 4. Net Swish (4.0 - 10.0 kHz broadband friction burst, gated against loud whistle harmonics)
    m_swish = (freqs >= 4000.0) & (freqs <= 10000.0)
    swish_sub = np.log1p(2500.0 * spec[:, m_swish] ** 2)
    swish_diff = np.maximum(0.0, np.diff(swish_sub, axis=0, prepend=swish_sub[:1]))
    swish_flux = uniform_filter1d(np.mean(swish_diff, axis=1), size=2)
    swish_z_raw = np.clip(_robust_z(swish_flux), -2.0, 20.0)
    # Suppress whistle harmonic bleed when referee blows whistle
    swish_z = np.where(whistle_z > 4.5, swish_z_raw * 0.25, swish_z_raw).astype(np.float32)

    rim_audio_z = (0.62 * clang_z + 0.58 * swish_z).astype(np.float32)

    w_idx, _ = find_peaks(whistle_z, height=3.8, distance=18)  # >= 1.8s apart
    b_idx, _ = find_peaks(buzzer_z, height=4.2, distance=80)
    r_idx, _ = find_peaks(rim_audio_z, height=2.2, distance=12)

    return {
        "hz": 10.0,
        "n_steps": int(n_steps),
        "duration_s": round(n_steps * 0.1, 2),
        "whistle_z": whistle_z,
        "buzzer_z": buzzer_z,
        "clang_z": clang_z,
        "swish_z": swish_z,
        "rim_audio_z": rim_audio_z,
        "whistle_peaks": [
            {"t": round(int(i) * 0.1, 2), "z": round(float(whistle_z[i]), 2)} for i in w_idx
        ],
        "buzzer_peaks": [
            {"t": round(int(i) * 0.1, 2), "z": round(float(buzzer_z[i]), 2)} for i in b_idx
        ],
        "rim_audio_peaks": [
            {
                "t": round(int(i) * 0.1, 2),
                "z": round(float(rim_audio_z[i]), 2),
                "clang_z": round(float(clang_z[i]), 2),
                "swish_z": round(float(swish_z[i]), 2),
            }
            for i in r_idx
        ],
    }


def extract_led_scoreboard_signals(
    video_path: str,
    scoreboard_roi: Optional[Tuple[int, int, int, int]],
    fps_scan: float = 2.0,
) -> Dict[str, Any]:
    """
    Streams the native-resolution `scoreboard_roi` crop at `fps_scan` (2.0 Hz) via
    `ffmpeg` and extracts:
    - `clock_running_prob`: continuous [0..1] live game-clock running indicator
    - `led_periods`: auto-detected period start/end video timestamps
    - `led_flips`: physical LED score change-point timestamps (`t_led`, `side`, `strength`)
    """
    if scoreboard_roi is None:
        return {
            "available": False,
            "fps": fps_scan,
            "clock_running_prob": np.zeros(1, dtype=np.float32),
            "home_step_z": np.zeros(1, dtype=np.float32),
            "guest_step_z": np.zeros(1, dtype=np.float32),
            "any_step_z": np.zeros(1, dtype=np.float32),
            "led_periods": [],
            "led_flips": [],
        }

    x1, y1, x2, y2 = [int(v) for v in scoreboard_roi]
    cw = max(16, (x2 - x1) & ~1)
    ch = max(16, (y2 - y1) & ~1)

    vf = f"crop={cw}:{ch}:{x1}:{y1},fps={fps_scan}"
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-i",
        video_path,
        "-an",
        "-vf",
        vf,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]
    try:
        raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    except Exception:
        return {
            "available": False,
            "fps": fps_scan,
            "clock_running_prob": np.zeros(1, dtype=np.float32),
            "home_step_z": np.zeros(1, dtype=np.float32),
            "guest_step_z": np.zeros(1, dtype=np.float32),
            "any_step_z": np.zeros(1, dtype=np.float32),
            "led_periods": [],
            "led_flips": [],
        }

    frame_bytes = cw * ch * 3
    n_frames = len(raw) // frame_bytes
    if n_frames < 20:
        return {
            "available": False,
            "fps": fps_scan,
            "clock_running_prob": np.zeros(1, dtype=np.float32),
            "home_step_z": np.zeros(1, dtype=np.float32),
            "guest_step_z": np.zeros(1, dtype=np.float32),
            "any_step_z": np.zeros(1, dtype=np.float32),
            "led_periods": [],
            "led_flips": [],
        }

    crops = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape(n_frames, ch, cw, 3)
    #Glowing red/amber LED luminance channel: max(R - 0.5*B, 0.7*R + 0.3*G - 0.6*B)
    B = crops[..., 0].astype(np.float32)
    G = crops[..., 1].astype(np.float32)
    R = crops[..., 2].astype(np.float32)
    led_lum = np.maximum(0.0, np.maximum(R - 0.55 * B, 0.65 * R + 0.35 * G - 0.65 * B))

    # Cancel 1-2px tripod micro-sway across the crop sequence using phase correlation to median crop
    ref_patch = np.median(led_lum, axis=0).astype(np.float32)
    aligned = np.empty_like(led_lum)
    for idx in range(n_frames):
        cur = led_lum[idx]
        shift, _ = cv2.phaseCorrelate(ref_patch, cur)
        dx, dy = float(shift[0]), float(shift[1])
        if abs(dx) <= 4.5 and abs(dy) <= 4.5 and (abs(dx) > 0.15 or abs(dy) > 0.15):
            M = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
            aligned[idx] = cv2.warpAffine(
                cur, M, (cw, ch), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
            )
        else:
            aligned[idx] = cur

    # Normalize overall brightness flicker per frame
    p95 = np.percentile(aligned.reshape(n_frames, -1), 96, axis=1).reshape(n_frames, 1, 1)
    norm_led = aligned / np.maximum(p95, 25.0)

    # Identify Clock zone vs Score zones automatically:
    # Clock seconds digit ticks every 1.0s -> highest frame-to-frame (0.5s) median absolute diff!
    step1_diff = np.abs(np.diff(norm_led, axis=0, prepend=norm_led[:1]))
    fast_tick_map = np.mean(step1_diff, axis=0)
    # Row profile of fast ticking -> clock is usually in top 55% of scoreboard
    row_tick = np.mean(fast_tick_map, axis=1)
    top_half_tick = float(np.mean(row_tick[: max(2, int(0.52 * ch))]))
    bot_half_tick = float(np.mean(row_tick[max(2, int(0.52 * ch)) :]))

    if top_half_tick >= bot_half_tick * 0.85:
        clk_y1, clk_y2 = 0, max(4, int(0.48 * ch))
        sc_y1, sc_y2 = max(3, int(0.42 * ch)), ch
    else:
        sc_y1, sc_y2 = 0, max(4, int(0.55 * ch))
        clk_y1, clk_y2 = max(3, int(0.48 * ch)), ch

    # Clock running indicator: high 1.0s diff inside clock sub-ROI
    clk_diff_2 = np.mean(
        np.abs(norm_led[:, clk_y1:clk_y2, :] - np.roll(norm_led[:, clk_y1:clk_y2, :], 2, axis=0)),
        axis=(1, 2),
    )
    clk_diff_2[:2] = 0.0
    clk_smooth = uniform_filter1d(clk_diff_2, size=max(3, int(6.0 * fps_scan)))
    thr_clk = max(float(np.percentile(clk_smooth, 25)) * 1.45, float(np.max(clk_smooth)) * 0.24, 0.012)
    clock_running_prob = np.clip((clk_smooth - thr_clk * 0.65) / max(thr_clk * 0.7, 1e-4), 0.0, 1.0).astype(
        np.float32
    )

    # Partition Score zone into Left (Home) and Right (Guest) thirds (excluding middle period digit!)
    score_band = norm_led[:, sc_y1:sc_y2, :]
    home_zone = score_band[:, :, : max(3, int(0.40 * cw))]
    guest_zone = score_band[:, :, min(cw - 3, int(0.60 * cw)) :]

    # Two-window plateau step detector: W_before = [t - 3.5s .. t - 0.5s], W_after = [t + 0.5s .. t + 3.5s]
    w_len = max(3, int(round(3.0 * fps_scan)))  # 6 frames = 3.0s

    def plateau_step_score(zone: np.ndarray) -> np.ndarray:
        n = zone.shape[0]
        flat = zone.reshape(n, -1)
        out = np.zeros(n, dtype=np.float32)
        for i in range(w_len + 1, n - w_len - 1):
            pre = flat[i - w_len - 1 : i - 1]
            post = flat[i + 1 : i + w_len + 1]
            m_pre = np.median(pre, axis=0)
            m_post = np.median(post, axis=0)
            # State jump magnitude on active segments
            delta = np.abs(m_post - m_pre)
            top_k = max(4, flat.shape[1] // 8)
            jump = float(np.mean(np.partition(delta, -top_k)[-top_k:]))
            # Internal plateau stability (rejects camera bumps / occlusion walk-bys!)
            jit_pre = float(np.mean(np.std(pre, axis=0)))
            jit_post = float(np.mean(np.std(post, axis=0)))
            out[i] = jump / (0.035 + 1.4 * (jit_pre + jit_post))
        return _robust_z(out).astype(np.float32)

    home_step_z = np.clip(plateau_step_score(home_zone), -2.0, 25.0)
    guest_step_z = np.clip(plateau_step_score(guest_zone), -2.0, 25.0)
    any_step_z = np.maximum(home_step_z, guest_step_z)

    min_dist = max(4, int(round(4.0 * fps_scan)))
    h_idx, _ = find_peaks(home_step_z, height=2.1, distance=min_dist)
    g_idx, _ = find_peaks(guest_step_z, height=2.1, distance=min_dist)

    flips: List[Dict[str, Any]] = []
    for idx in h_idx:
        # Suppress if guest jumped way harder at exact same frame due to global glare
        if guest_step_z[idx] > home_step_z[idx] * 1.35:
            continue
        flips.append(
            {
                "t_led": round(float(idx) / fps_scan, 2),
                "side": "home",
                "z": round(float(home_step_z[idx]), 2),
                "clock_running": round(float(clock_running_prob[idx]), 2),
            }
        )
    for idx in g_idx:
        if home_step_z[idx] > guest_step_z[idx] * 1.35:
            continue
        flips.append(
            {
                "t_led": round(float(idx) / fps_scan, 2),
                "side": "guest",
                "z": round(float(guest_step_z[idx]), 2),
                "clock_running": round(float(clock_running_prob[idx]), 2),
            }
        )
    flips.sort(key=lambda d: d["t_led"])

    # Auto-detect Period 1 & Period 2 live intervals from `clock_running_prob` + dense LED flips!
    # Smooth over 90s to bridge brief timeouts while keeping >=120s halftime dip clear
    macro_live = uniform_filter1d((clock_running_prob > 0.35).astype(np.float32), size=int(75 * fps_scan))
    active_mask = macro_live > 0.25
    runs: List[Tuple[float, float]] = []
    in_run = False
    s_idx = 0
    for i, val in enumerate(active_mask):
        if val and not in_run:
            in_run = True
            s_idx = i
        elif not val and in_run:
            in_run = False
            dur_r = (i - s_idx) / fps_scan
            if dur_r >= 180.0:
                runs.append((round(s_idx / fps_scan, 1), round(i / fps_scan, 1)))
    if in_run and (len(active_mask) - s_idx) / fps_scan >= 180.0:
        runs.append((round(s_idx / fps_scan, 1), round(len(active_mask) / fps_scan, 1)))

    return {
        "available": True,
        "fps": fps_scan,
        "n_steps": int(n_frames),
        "clock_running_prob": clock_running_prob,
        "home_step_z": home_step_z,
        "guest_step_z": guest_step_z,
        "any_step_z": any_step_z,
        "led_periods": runs,
        "led_flips": flips,
    }


def extract_court_and_hoop_visuals(
    video_path: str,
    calib: Dict[str, Any],
    fps_scan: float = 3.0,
) -> Dict[str, Any]:
    """
    Streams 480x270 BGR frames at `fps_scan` (3.0 Hz) in one fast `ffmpeg` pass to compute:
    - `left_rim_z(t)`, `right_rim_z(t)` (rim cylinder optical energy)
    - `court_motion_z(t)` (live play vs dead-ball / pre-game / halftime activity)
    - `court_pan_pos(t)` & `pan_turnarounds` (for panning AI cameras like BallerCam)
    """
    sw, sh = 480, 270
    fw = int(calib.get("frame_width") or 1920)
    fh = int(calib.get("frame_height") or 1080)
    is_panning = calib.get("camera_mode") == "panning_cam"

    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-i",
        video_path,
        "-an",
        "-vf",
        f"fps={fps_scan},scale={sw}:{sh}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except Exception:
        return {"fps": fps_scan, "n_steps": 0}

    frame_bytes = sw * sh * 3
    sx = sw / float(max(1, fw))
    sy = sh / float(max(1, fh))

    def _scale_roi(roi: Optional[Tuple[int, int, int, int]], default_box: Tuple[int, int, int, int]):
        if roi is None:
            return default_box
        x1, y1, x2, y2 = roi
        return (
            max(0, int(round(x1 * sx))),
            max(0, int(round(y1 * sy))),
            min(sw, max(int(round(x1 * sx)) + 8, int(round(x2 * sx)))),
            min(sh, max(int(round(y1 * sy)) + 8, int(round(y2 * sy)))),
        )

    lh_box = _scale_roi(calib.get("left_hoop_roi"), (int(0.08 * sw), int(0.18 * sh), int(0.28 * sw), int(0.45 * sh)))
    rh_box = _scale_roi(calib.get("right_hoop_roi"), (int(0.72 * sw), int(0.18 * sh), int(0.92 * sw), int(0.45 * sh)))

    left_energy: List[float] = []
    right_energy: List[float] = []
    court_motion: List[float] = []
    pan_vx_list: List[float] = []
    hoop_side_obs: List[float] = []  # -1 if hoop visible on left, +1 if hoop visible on right

    prev_gray: Optional[np.ndarray] = None
    prev_wall_prof: Optional[np.ndarray] = None

    while True:
        buf = proc.stdout.read(frame_bytes) if proc.stdout else b""
        if len(buf) < frame_bytes:
            break
        fr = np.frombuffer(buf, dtype=np.uint8).reshape(sh, sw, 3)
        gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).astype(np.float32)

        # Horizontal pan estimation via upper-wall 1D column profile shift
        wall_prof = np.mean(gray[int(0.08 * sh) : int(0.42 * sh), :], axis=0)
        wall_prof = wall_prof - np.mean(wall_prof)
        vx = 0.0
        if prev_wall_prof is not None:
            # 1D cross-correlation over lags [-32 .. +32] px
            max_lag = 32
            c_best = -1e18
            best_lag = 0
            w_mid = wall_prof[max_lag : sw - max_lag]
            for lag in range(-max_lag, max_lag + 1, 2):
                cand = prev_wall_prof[max_lag - lag : sw - max_lag - lag]
                val = float(np.dot(w_mid, cand))
                if val > c_best:
                    c_best = val
                    best_lag = lag
            # Scene moves left (`best_lag < 0`) -> camera panned RIGHT (`vx > 0`)!
            vx = float(-best_lag)
        prev_wall_prof = wall_prof
        pan_vx_list.append(vx)

        if prev_gray is not None:
            diff = np.abs(gray - prev_gray)
            # Court floor motion (compensated for pan magnitude)
            floor_diff = float(np.mean(diff[int(0.42 * sh) : int(0.88 * sh), int(0.08 * sw) : int(0.92 * sw)]))
            court_motion.append(max(0.0, floor_diff - abs(vx) * 0.55))

            if not is_panning:
                le = float(np.mean(diff[lh_box[1] : lh_box[3], lh_box[0] : lh_box[2]]))
                re = float(np.mean(diff[rh_box[1] : rh_box[3], rh_box[0] : rh_box[2]]))
                left_energy.append(le)
                right_energy.append(re)
                hoop_side_obs.append(0.0)
            else:
                # Detect red/orange rim inside upper court band [0.10H .. 0.44H]
                band = fr[int(0.10 * sh) : int(0.44 * sh), :]
                b_c, g_c, r_c = band[..., 0].astype(np.float32), band[..., 1].astype(np.float32), band[..., 2].astype(np.float32)
                orange = ((r_c > 135) & ((r_c - b_c) > 45) & ((r_c - g_c) > 25)).astype(np.float32)
                col_o = np.sum(orange, axis=0)
                l_sum = float(np.sum(col_o[: sw // 2]))
                r_sum = float(np.sum(col_o[sw // 2 :]))
                # Dynamic hoop box optical energy around strongest orange rim peak
                pk_x = int(np.argmax(cv2.blur(col_o.reshape(1, -1), (1, 15)).ravel()))
                y_sub = diff[int(0.12 * sh) : int(0.44 * sh), max(0, pk_x - 16) : min(sw, pk_x + 16)]
                dyn_e = max(0.0, float(np.mean(y_sub)) - abs(vx) * 0.65) if y_sub.size > 0 else 0.0
                if l_sum > r_sum * 1.35 and l_sum >= 6.0:
                    hoop_side_obs.append(-1.0)
                    left_energy.append(dyn_e)
                    right_energy.append(dyn_e * 0.25)
                elif r_sum > l_sum * 1.35 and r_sum >= 6.0:
                    hoop_side_obs.append(1.0)
                    left_energy.append(dyn_e * 0.25)
                    right_energy.append(dyn_e)
                else:
                    hoop_side_obs.append(0.0)
                    left_energy.append(dyn_e * 0.5)
                    right_energy.append(dyn_e * 0.5)
        else:
            court_motion.append(0.0)
            left_energy.append(0.0)
            right_energy.append(0.0)
            hoop_side_obs.append(0.0)

        prev_gray = gray

    proc.wait()
    n = max(1, len(court_motion))
    pan_vx = np.array(pan_vx_list[:n], dtype=np.float32)
    hoop_obs = np.array(hoop_side_obs[:n], dtype=np.float32)

    # Reconstruct bounded [-1, +1] court pan position on panning cameras via leaky integration + rim observations
    pan_pos = np.zeros(n, dtype=np.float32)
    if is_panning and n > 5:
        pos = 0.0
        for i in range(n):
            pos = np.clip(0.965 * pos + 0.055 * pan_vx[i] + 0.14 * hoop_obs[i], -1.25, 1.25)
            pan_pos[i] = pos
        p90_abs = max(0.35, float(np.percentile(np.abs(pan_pos), 90)))
        pan_pos = np.clip(pan_pos / p90_abs, -1.0, 1.0)
        # Weight dynamic rim energy by current court end (`pan_pos < 0` -> left hoop, `pan_pos > 0` -> right hoop)
        le_raw = np.array(left_energy, dtype=np.float32)
        re_raw = np.array(right_energy, dtype=np.float32)
        w_left = np.clip(0.5 - 0.65 * pan_pos, 0.05, 1.0)
        w_right = np.clip(0.5 + 0.65 * pan_pos, 0.05, 1.0)
        left_z = np.clip(_robust_z(le_raw * w_left), -2.0, 20.0).astype(np.float32)
        right_z = np.clip(_robust_z(re_raw * w_right), -2.0, 20.0).astype(np.float32)
    else:
        left_z = np.clip(_robust_z(np.array(left_energy, dtype=np.float32)), -2.0, 20.0).astype(np.float32)
        right_z = np.clip(_robust_z(np.array(right_energy, dtype=np.float32)), -2.0, 20.0).astype(np.float32)

    court_mot_arr = np.array(court_motion, dtype=np.float32)
    court_mot_z = _robust_z(uniform_filter1d(court_mot_arr, size=max(3, int(4.0 * fps_scan)))).astype(np.float32)

    # Detect Possession Turnarounds on panning cameras:
    # A shot/make/DREB at Left Hoop (`pan_pos < -0.25`) is followed 1.5-4.0s later by fast rightward pan (`pan_vx > 0`)!
    turnarounds: List[Dict[str, Any]] = []
    if is_panning and n > 20:
        vx_smooth = uniform_filter1d(pan_vx, size=max(3, int(1.5 * fps_scan)))
        ahead = max(3, int(round(2.5 * fps_scan)))
        from_left_impulse = np.zeros(n, dtype=np.float32)
        from_right_impulse = np.zeros(n, dtype=np.float32)
        for i in range(ahead, n - ahead):
            # At moment `i` (candidate shot splash), camera was aimed Left (`pan_pos <= -0.15`) and within +2.5s pans Right!
            if pan_pos[i] <= -0.10:
                from_left_impulse[i] = max(0.0, float(np.mean(vx_smooth[i + 1 : i + 1 + ahead]))) * (0.4 - float(pan_pos[i]))
            if pan_pos[i] >= 0.10:
                from_right_impulse[i] = max(0.0, float(-np.mean(vx_smooth[i + 1 : i + 1 + ahead]))) * (0.4 + float(pan_pos[i]))
        fl_z = _robust_z(from_left_impulse)
        fr_z = _robust_z(from_right_impulse)
        min_d = max(5, int(round(4.5 * fps_scan)))
        for idx in find_peaks(fl_z, height=1.8, distance=min_d)[0]:
            turnarounds.append({"t": round(float(idx) / fps_scan, 2), "hoop_side": "left", "z": round(float(fl_z[idx]), 2)})
        for idx in find_peaks(fr_z, height=1.8, distance=min_d)[0]:
            turnarounds.append({"t": round(float(idx) / fps_scan, 2), "hoop_side": "right", "z": round(float(fr_z[idx]), 2)})
        turnarounds.sort(key=lambda d: d["t"])

    # Auto-detect live basketball periods from macro court motion (works even when no scoreboard is visible, e.g. G4!)
    macro_mot = uniform_filter1d(
        (court_mot_z > -0.15).astype(np.float32)
        + (0.5 * (np.abs(pan_vx) > 1.5).astype(np.float32) if is_panning else 0.0),
        size=max(5, int(65 * fps_scan)),
    )
    thr_m = max(0.32, float(np.max(macro_mot)) * 0.42)
    live_mask = macro_mot >= thr_m
    motion_periods: List[Tuple[float, float]] = []
    in_p = False
    ps = 0
    for i, v in enumerate(live_mask):
        if v and not in_p:
            in_p = True
            ps = i
        elif not v and in_p:
            in_p = False
            if (i - ps) / fps_scan >= 95.0:  # >= 95s catches 2-minute OTs too!
                motion_periods.append((round(ps / fps_scan, 1), round(i / fps_scan, 1)))
    if in_p and (len(live_mask) - ps) / fps_scan >= 95.0:
        motion_periods.append((round(ps / fps_scan, 1), round(len(live_mask) / fps_scan, 1)))

    return {
        "fps": fps_scan,
        "n_steps": int(n),
        "is_panning": is_panning,
        "left_rim_z": left_z,
        "right_rim_z": right_z,
        "court_mot_z": court_mot_z,
        "pan_pos": pan_pos,
        "pan_turnarounds": turnarounds,
        "motion_periods": motion_periods,
    }


def extract_av_proposals(
    video_path: str,
    calib: Dict[str, Any],
    led_fps: float = 2.0,
    court_fps: float = 3.0,
) -> Dict[str, Any]:
    """
    Runs full Stage 2A Multimodal Proposal Extraction on `video_path` using Stage 1
    `calib` metadata (zero ground-truth timestamps touched).
    """
    audio = extract_audio_10hz(video_path)
    led = extract_led_scoreboard_signals(video_path, calib.get("scoreboard_roi"), fps_scan=led_fps)
    visual = extract_court_and_hoop_visuals(video_path, calib, fps_scan=court_fps)

    # Fuse LED periods and Motion/Whistle periods into canonical `detected_periods`
    dur = float(calib.get("duration_s") or audio.get("duration_s") or 3600.0)
    periods = list(led.get("led_periods") or [])
    if len(periods) < 2:
        periods = list(visual.get("motion_periods") or [])
    if not periods:
        periods = [(round(dur * 0.08, 1), round(dur * 0.48, 1)), (round(dur * 0.54, 1), round(dur * 0.96, 1))]

    # Snap period starts to nearest crisp opening referee whistle within [-20s, +25s] if present
    whistles = [w["t"] for w in audio.get("whistle_peaks", []) if w["z"] >= 4.2]
    refined_periods: List[Tuple[float, float]] = []
    for p_start, p_end in periods:
        near_w = [wt for wt in whistles if (p_start - 20.0) <= wt <= (p_start + 25.0)]
        snapped_start = min(near_w, key=lambda wt: abs(wt - p_start)) if near_w else p_start
        refined_periods.append((round(float(snapped_start), 1), round(float(p_end), 1)))

    return {
        "video_path": video_path,
        "duration_s": dur,
        "detected_periods": refined_periods,
        "audio": audio,
        "led": led,
        "visual": visual,
    }

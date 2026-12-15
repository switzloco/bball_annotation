#!/usr/bin/env python3
"""
generate_d1_podcast_audio.py — Multi-Speaker Conversational Podcast Audio Pipeline
Uses `gemini-3.8-flash-tts` (`Charon` + `Kore`) for natural two-host sports film-room
dialogue + `lyria-3.5` subtle instrumental underscore, producing:
  1. Per-chapter normalized 48 kHz stereo WAVs
  2. Sample-exact 48 kHz Episode Master WAVs (for single-pass rawvideo FFmpeg muxing)
  3. Standalone 192 kbps Podcast MP3s (`d1_graph_ep1_podcast.mp3`, `d1_graph_ep2_podcast.mp3`)
  4. Exact chapter start/duration metadata (`data/d1_graph_lab/audio_timings.json`)
"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import urllib.request
import wave

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "archer_reels" / "pipeline"))

import archer_common as ac
import d1_graph_series_spec as spec

WORK_DIR = ROOT / "data" / "d1_graph_lab" / "audio_work"
OUT_MEDIA_DIR = ROOT / "majestic_oct2026" / "d1_graph_series"
SR_HZ = 48000


def tts_multi_speaker_chapter(api_key: str, ep_num: int, ch: dict, out_wav: Path) -> float:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if out_wav.exists() and out_wav.stat().st_size > 80_000:
        return ac.media_duration(out_wav)

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent"
    parts = [
        {"text": text, "speechMetadata": {"speaker": speaker}}
        for speaker, text in ch["dialogue"]
    ]
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "multiSpeakerVoiceConfig": {
                    "speakerVoiceConfigs": [
                        {
                            "speaker": "Marcus",
                            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}},
                        },
                        {
                            "speaker": "Elena",
                            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}},
                        },
                    ]
                }
            },
        },
    }

    payload = json.dumps(body).encode("utf-8")
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            )
            with urllib.request.urlopen(req, timeout=150) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            idata = res["candidates"][0]["content"]["parts"][0]["inlineData"]
            raw_bytes = base64.b64decode(idata["data"])
            mime = idata.get("mimeType", "audio/wav")
            raw_ext = ".wav" if "wav" in mime else ".pcm"
            raw_tmp = out_wav.parent / f"_raw_ep{ep_num}_ch{ch['idx']:02d}{raw_ext}"
            raw_tmp.write_bytes(raw_bytes)

            if "L16" in mime or "pcm" in mime.lower():
                ac.run_cmd([
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw_tmp),
                    "-af", "loudnorm=I=-15.0:TP=-1.2:LRA=8,apad=pad_dur=0.55",
                    "-ar", str(SR_HZ), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
                ])
            else:
                ac.run_cmd([
                    "ffmpeg", "-y", "-v", "error", "-i", str(raw_tmp),
                    "-af", "loudnorm=I=-15.0:TP=-1.2:LRA=8,apad=pad_dur=0.55",
                    "-ar", str(SR_HZ), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
                ])
            raw_tmp.unlink(missing_ok=True)
            dur = ac.media_duration(out_wav)
            print(f"  [EP{ep_num} CH{ch['idx']:02d}] {dur:.2f}s -> {out_wav.name}")
            return dur
        except Exception as exc:
            last_err = exc
            wait_s = 3.0 * (attempt + 1)
            print(f"  [EP{ep_num} CH{ch['idx']:02d}] Retry {attempt+1}/4 after {ac.sanitize_err(str(exc), api_key)} (sleep {wait_s}s)")
            time.sleep(wait_s)
    raise RuntimeError(f"Failed TTS for EP{ep_num} CH{ch['idx']}: {ac.sanitize_err(str(last_err), api_key)}")


def make_synth_fallback_beat(out_wav: Path, dur_s: float = 32.0) -> Path:
    """Warm, unobtrusive low-end ambient court pulse fallback if Lyria times out."""
    n = int(SR_HZ * dur_s)
    buf = bytearray()
    for i in range(n):
        t = i / SR_HZ
        beat = (t * 1.5) % 1.0
        env = math.exp(-5.0 * beat)
        s = 0.16 * env * math.sin(2 * math.pi * 65.4 * t) + 0.06 * math.sin(2 * math.pi * 196.0 * t) * (0.5 + 0.5 * math.sin(2 * math.pi * 0.25 * t))
        v = max(-32000, min(32000, int(s * 32767)))
        buf.extend(struct.pack("<hh", v, v))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR_HZ)
        wf.writeframes(bytes(buf))
    return out_wav


def assemble_episode_audio(ep_num: int, chapters: list[dict], ch_wavs: list[Path], bg_music: Path, out_wav: Path, out_mp3: Path) -> dict:
    OUT_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    concat_txt = WORK_DIR / f"ep{ep_num}_concat.txt"
    lines = []
    timings = []
    cursor_s = 0.0
    # Exact frame quantization (30 fps) per chapter so audio and video chapter boundaries align to exact frames!
    FPS = 30
    quant_wavs = []
    for ch, cw in zip(chapters, ch_wavs):
        raw_dur = ac.media_duration(cw)
        n_frames = max(90, int(math.ceil(raw_dur * FPS)))
        exact_dur = n_frames / FPS
        q_wav = WORK_DIR / f"ep{ep_num}_ch{ch['idx']:02d}_q30.wav"
        ac.run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(cw),
            "-af", f"apad=whole_dur={exact_dur:.6f},atrim=0:{exact_dur:.6f}",
            "-ar", str(SR_HZ), "-ac", "2", "-c:a", "pcm_s16le", str(q_wav),
        ])
        quant_wavs.append(q_wav)
        lines.append(f"file '{q_wav.as_posix()}'")
        timings.append({
            "idx": ch["idx"],
            "title": ch["title"],
            "badge": ch["badge"],
            "start_s": round(cursor_s, 4),
            "start_frame": int(round(cursor_s * FPS)),
            "duration_s": round(exact_dur, 4),
            "frames": n_frames,
            "end_s": round(cursor_s + exact_dur, 4),
        })
        cursor_s += exact_dur

    concat_txt.write_text("\n".join(lines), encoding="utf-8")
    voice_master = WORK_DIR / f"ep{ep_num}_voice_only.wav"
    ac.run_cmd([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_txt), "-ar", str(SR_HZ), "-ac", "2", "-c:a", "pcm_s16le", str(voice_master),
    ])

    total_dur = cursor_s
    # Mix clean voice master with subtle looped Lyria instrumental bed (-23 dB under dialogue, slightly warmer at intro/outro)
    ac.run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(voice_master),
        "-stream_loop", "-1", "-i", str(bg_music),
        "-filter_complex",
        f"[1:a]atrim=0:{total_dur:.4f},volume=0.065,afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.0, total_dur-2.5):.4f}:d=2.4[bg];"
        f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[aout]",
        "-map", "[aout]",
        "-ar", str(SR_HZ), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ])

    ep_title = spec.SERIES_META["syllabus"][ep_num - 1]["title"]
    ac.run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(out_wav),
        "-c:a", "libmp3lame", "-b:a", "192k",
        "-metadata", f"title={ep_title}",
        "-metadata", "artist=Campbell United Film Room • Court Graphs",
        "-metadata", "album=Court Graphs: Zero-Cost Neo4j & D1 Disruption",
        "-metadata", f"track={ep_num}/5",
        str(out_mp3),
    ])

    final_dur = ac.media_duration(out_wav)
    print(f"==> EPISODE {ep_num} MASTER AUDIO READY: {final_dur:.2f}s ({final_dur/60.0:.2f} min) -> {out_mp3.name}")
    return {
        "ep": ep_num,
        "title": ep_title,
        "total_duration_s": round(final_dur, 4),
        "total_frames_30fps": sum(t["frames"] for t in timings),
        "master_wav": str(out_wav),
        "podcast_mp3": str(out_mp3),
        "chapters": timings,
    }


def main() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUT_MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    w1 = sum(len(t.split()) for ch in spec.EPISODE_1_CHAPTERS for _, t in ch["dialogue"])
    w2 = sum(len(t.split()) for ch in spec.EPISODE_2_CHAPTERS for _, t in ch["dialogue"])
    print(f"Script word counts: EP1={w1} words | EP2={w2} words")

    api_key = ac.resolve_api_key_in_memory()

    # 1. Generate subtle sports film-room lo-fi instrumental underscore via Lyria 3.5
    fallback_beat = WORK_DIR / "_fallback_beat.wav"
    make_synth_fallback_beat(fallback_beat)
    bg_music = WORK_DIR / "court_graphs_lofi_bed.wav"
    ac.generate_lyria_track(
        bg_music,
        "Warm modern sports documentary film-room instrumental underscore, subtle Boom-Bap hip-hop groove with mellow Fender Rhodes chords, clean upright bass, crisp brushed snare, thoughtful analytical basketball tactics vibe, no vocals, steady 88 BPM.",
        fallback_wav=fallback_beat,
    )

    # 2. Generate all 18 multi-speaker dialogue chapters (3 workers for smooth rate-limit headroom)
    jobs = []
    for ep_num, chapters in [(1, spec.EPISODE_1_CHAPTERS), (2, spec.EPISODE_2_CHAPTERS)]:
        for ch in chapters:
            out_w = WORK_DIR / f"ep{ep_num}_ch{ch['idx']:02d}.wav"
            jobs.append((ep_num, ch, out_w))

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(tts_multi_speaker_chapter, api_key, ep_n, c, ow) for ep_n, c, ow in jobs]
        for f in concurrent.futures.as_completed(futs):
            f.result()

    ep1_wavs = [WORK_DIR / f"ep1_ch{ch['idx']:02d}.wav" for ch in spec.EPISODE_1_CHAPTERS]
    ep2_wavs = [WORK_DIR / f"ep2_ch{ch['idx']:02d}.wav" for ch in spec.EPISODE_2_CHAPTERS]

    ep1_info = assemble_episode_audio(
        1,
        spec.EPISODE_1_CHAPTERS,
        ep1_wavs,
        bg_music,
        WORK_DIR / "ep1_master_48k.wav",
        OUT_MEDIA_DIR / "court_graphs_ep1_podcast.mp3",
    )
    ep2_info = assemble_episode_audio(
        2,
        spec.EPISODE_2_CHAPTERS,
        ep2_wavs,
        bg_music,
        WORK_DIR / "ep2_master_48k.wav",
        OUT_MEDIA_DIR / "court_graphs_ep2_podcast.mp3",
    )

    timings_path = ROOT / "data" / "d1_graph_lab" / "audio_timings.json"
    with open(timings_path, "w", encoding="utf-8") as f:
        json.dump({"ep1": ep1_info, "ep2": ep2_info}, f, indent=2)
    print(f"Saved exact chapter timings -> {timings_path}")


if __name__ == "__main__":
    main()

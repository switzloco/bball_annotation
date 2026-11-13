"""
pbp_v2 — Practical 3-Stage Basketball Video/Audio/VLM Play-by-Play Alignment Engine.

Stage 1 (`auto_calibrate_gym`):
    Zero-config gym camera-mode, scoreboard ROI, left/right hoop ROI, and jersey color
    calibrator (supports Gemini Multimodal VLM API with automatic OpenCV multi-frame
    physical LED + rim/backboard/net heuristic fallback).
Stage 2A (`av_proposals`):
    Fast Python + ffmpeg 10 Hz audio spectral extractor (referee whistles 2.8-4.2 kHz,
    period horns 350-950 Hz, rim clangs 400-1200 Hz, net swishes 4-10 kHz), OpenCV
    left/right hoop-cylinder optical energy & panning-camera turnaround tracker, and
    physical LED scoreboard running-clock & score change-point detector.
Stage 2B (`viterbi_aligner`):
    Constrained global monotonic sequence aligner & dead-ball clock solver across all
    4 PBP regimes (Regime A 0:00 clock overruns, Regime B live makes-only, Regime C
    wall-clock, Regime D 0:00 paper boxscores), paired with Tier-weighted stint priors
    and Shannon entropy active-learning uncertainty scoring.
Stage 3 (`vlm_contact_verifier`):
    Zoomed 1080p 2x3 contact-sheet builder (player/rim crop + physical LED scoreboard
    inset) and roster/gear-grounded VLM prompt & response parser using neutral
    deterministic ordering (`crew_master_roster.json`).
"""

from .auto_calibrate_gym import auto_calibrate_gym, render_calibration_sheet
from .av_proposals import extract_av_proposals
from .viterbi_aligner import viterbi_align_statlog, detect_unlogged_miss_candidates
from .vlm_contact_verifier import (
    build_play_contact_sheet,
    build_vlm_verification_prompt,
    parse_vlm_verification_response,
)
from .rerun_benchmark import run_all_benchmarks

__all__ = [
    "auto_calibrate_gym",
    "render_calibration_sheet",
    "extract_av_proposals",
    "viterbi_align_statlog",
    "detect_unlogged_miss_candidates",
    "build_play_contact_sheet",
    "build_vlm_verification_prompt",
    "parse_vlm_verification_response",
    "run_all_benchmarks",
]

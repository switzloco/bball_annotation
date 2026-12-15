#!/usr/bin/env python3
"""
render_d1_graph_videos_1080p.py — Single-Pass 1920x1080 @ 30fps Broadcast Video Renderer
for "Court Graphs: Zero-Cost Neo4j & Division 1 Disruption" (Episodes 1 & 2).

Follows all mandatory guardrails in VIDEO_REEL_QA_LEARNINGS.md:
- Single continuous `rawvideo bgr24` -> `ffmpeg libx264 -crf 17` pipe (zero intermediate mp4v)
- `-bf 0 -g 30 -keyint_min 15 -force_key_frames <chapter_starts>` for exact chapter seeking
- `-loglevel error` with `stderr=subprocess.DEVNULL` to prevent Windows pipe buffer deadlocks
- Crisp Pillow TrueType typography (Bahnschrift, Segoe UI Bold, Consolas Bold) + 30fps OpenCV vector animations
- Interleaves real 1080p basketball game film with animated Graph Topologies, Live Cypher Boards,
  Verified Player Height Matchup Ladders (5'9" to 6'4"), and Animated Half-Court X's & O's Diagrams.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import d1_graph_series_spec as spec

W, H = 1920, 1080
FPS = 30

FONT_TITLE_P = r"C:\Windows\Fonts\seguibl.ttf"
FONT_COND_P = r"C:\Windows\Fonts\bahnschrift.ttf"
FONT_SANS_P = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_REG_P = r"C:\Windows\Fonts\segoeui.ttf"
FONT_MONO_P = r"C:\Windows\Fonts\consolab.ttf"


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, FONT_SANS_P, FONT_COND_P):
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


F_H1 = get_font(FONT_TITLE_P, 48)
F_H2 = get_font(FONT_SANS_P, 34)
F_H3 = get_font(FONT_SANS_P, 26)
F_BODY = get_font(FONT_REG_P, 23)
F_SMALL = get_font(FONT_SANS_P, 19)
F_TINY = get_font(FONT_REG_P, 17)
F_MONO = get_font(FONT_MONO_P, 22)
F_MONO_SM = get_font(FONT_MONO_P, 19)
F_BIG_STAT = get_font(FONT_TITLE_P, 56)


def pil_to_bgr(im: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR)


def make_dark_studio_canvas(ep_num: int, ch_badge: str, ch_title: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Create sleek 1920x1080 dark slate sports analytics studio canvas with top HUD."""
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    # Subtle vertical gradient (#070b14 -> #0f172a -> #090d18)
    y_grad = np.linspace(0, 1, H)[:, None]
    arr[:, :, 0] = (7 + 10 * np.sin(y_grad * math.pi)).astype(np.uint8)
    arr[:, :, 1] = (11 + 14 * np.sin(y_grad * math.pi)).astype(np.uint8)
    arr[:, :, 2] = (20 + 24 * np.sin(y_grad * math.pi)).astype(np.uint8)

    # Subtle grid lines
    for gx in range(0, W, 80):
        arr[:, gx : gx + 1, :] = np.clip(arr[:, gx : gx + 1, :] + 7, 0, 255)
    for gy in range(88, H - 64, 80):
        arr[gy : gy + 1, :, :] = np.clip(arr[gy : gy + 1, :, :] + 7, 0, 255)

    im = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(im)

    # Top Header Bar
    draw.rectangle([0, 0, W, 86], fill=(10, 15, 29))
    draw.rectangle([0, 84, W, 87], fill=(56, 189, 248) if ep_num == 1 else (168, 85, 247))

    pill_col = (14, 116, 144) if ep_num == 1 else (109, 40, 217)
    draw.rounded_rectangle([32, 18, 235, 66], radius=10, fill=pill_col)
    draw.text((48, 28), f"COURT GRAPHS • EP {ep_num}", font=F_SMALL, fill=(255, 255, 255))

    draw.text((258, 16), ch_badge, font=F_SMALL, fill=(56, 189, 248) if ep_num == 1 else (192, 132, 252))
    draw.text((258, 41), ch_title, font=F_H3, fill=(248, 250, 252))

    # Right host pills
    draw.rounded_rectangle([1470, 20, 1675, 64], radius=10, fill=(17, 24, 39), outline=(56, 189, 248), width=2)
    draw.text((1488, 30), "MARCUS • TACTICS", font=F_TINY, fill=(186, 230, 253))
    draw.rounded_rectangle([1688, 20, 1888, 64], radius=10, fill=(17, 24, 39), outline=(52, 211, 153), width=2)
    draw.text((1706, 30), "ELENA • GRAPH DS", font=F_TINY, fill=(167, 243, 208))

    # Bottom footer bar
    draw.rectangle([0, H - 56, W, H], fill=(8, 12, 22))
    draw.text(
        (36, H - 40),
        "CAMPBELL UNITED FILM ROOM • $0 NEO4J COMMUNITY + NETWORKX • WINTER '27 DIVISION 1 PREP",
        font=F_TINY,
        fill=(148, 163, 184),
    )
    return im, draw


def build_hero_architecture_scene(ep_num: int, ch: dict, team_name: str, graph_db: dict) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])

    # Left Card: $0 Open-Source Graph Pipeline vs Enterprise Cloud
    draw.rounded_rectangle([48, 118, 930, 540], radius=18, fill=(15, 23, 42), outline=(56, 189, 248), width=2)
    draw.text((78, 142), "ZERO-COST ($0) BASKETBALL GRAPH STACK", font=F_H2, fill=(56, 189, 248))
    items = [
        ("1. Raw Majestic API + Film Hygiene", "21 Holiday '26 D1 Games • Orphan-DREB True FG% • 9s Assist Linker"),
        ("2. Python NetworkX Analytics ($0)", "PageRank • Betweenness Centrality • Louvain Communities • Cut Sim"),
        ("3. Local Neo4j Community Docker ($0)", "docker run -p 7474:7474 -p 7687:7687 neo4j:community (Zero Cloud Bill)"),
        ("4. Ready Cypher Seed in Repo ($0)", "data/d1_graph_lab/d1_neo4j_seed.cypher -> Instant Visual Querying"),
    ]
    y = 205
    for title_i, sub_i in items:
        draw.rounded_rectangle([78, y, 900, y + 70], radius=10, fill=(22, 33, 58))
        draw.text((98, y + 10), title_i, font=F_H3, fill=(248, 250, 252))
        draw.text((98, y + 40), sub_i, font=F_TINY, fill=(148, 163, 184))
        y += 80

    # Bottom-Left Card: 5-Episode Course Map
    draw.rounded_rectangle([48, 564, 930, 995], radius=18, fill=(15, 23, 42), outline=(74, 222, 128), width=2)
    draw.text((78, 586), "5-PART VIDEO & PODCAST SERIES ROADMAP", font=F_H3, fill=(74, 222, 128))
    sy = 632
    for s_ep in spec.SERIES_META["syllabus"]:
        active = s_ep["ep"] == ep_num
        bg_c = (30, 58, 138) if active else (20, 29, 49)
        bd_c = (250, 204, 21) if active else (51, 65, 85)
        draw.rounded_rectangle([78, sy, 900, sy + 62], radius=10, fill=bg_c, outline=bd_c, width=2 if active else 1)
        tag = "NOW PLAYING" if active else ("PUBLISHED" if s_ep["status"] == "published" else "SYLLABUS")
        draw.text((96, sy + 10), f"[{tag}] {s_ep['title'][:58]}", font=F_SMALL, fill=(255, 255, 255) if active else (203, 213, 225))
        draw.text((96, sy + 35), " • ".join(s_ep["graph_topics"][:3]), font=F_TINY, fill=(147, 197, 253) if active else (148, 163, 184))
        sy += 70

    # Right Card: Featured Team Snapshot (Campbell United or Calabreezees)
    tdata = (
        graph_db["campbell_united_benchmark"]
        if team_name == "Campbell United"
        else graph_db["d1_teams"][team_name]
    )
    draw.rounded_rectangle([965, 118, 1872, 995], radius=18, fill=(15, 23, 42), outline=(250, 204, 21), width=2)
    hdr_tag = "PROMOTED BENCHMARK: CAMPBELL UNITED (8-0 D2 CHAMPS)" if team_name == "Campbell United" else "REIGNING D1 CHAMPIONS: CALABREEZEES (55-49 FINAL)"
    draw.text((995, 144), hdr_tag, font=F_H3, fill=(250, 204, 21))
    draw.text(
        (995, 184),
        f"Topology: {tdata['topology_archetype']}  |  Top-1 Hub Share: {tdata['top1_hub_flow_pct']}%",
        font=F_BODY,
        fill=(226, 232, 240),
    )
    draw.text(
        (995, 218),
        f"Scoring: {tdata['ppg']} PPG vs {tdata['opp_ppg']} Opp PPG  |  ~{tdata['imputed_true_fg_pct']}% True FG (~{tdata['imputed_efg_pct']}% eFG)  |  {tdata['three_pm_pg']} 3PM/G",
        font=F_TINY,
        fill=(148, 163, 184),
    )

    # Mini network preview coordinates on right panel
    cx, cy, rad = 1418, 560, 235
    hubs = tdata["top_hubs"][:6]
    nodes_pos = {}
    for i, h in enumerate(hubs):
        ang = -math.pi / 2 + i * (2 * math.pi / max(1, len(hubs)))
        nx_p = int(cx + rad * math.cos(ang))
        ny_p = int(cy + rad * 0.88 * math.sin(ang))
        nodes_pos[h["player"]] = (nx_p, ny_p, h)

    anim_edges = []
    for ed in tdata["top_edges"][:8]:
        if ed["from"] in nodes_pos and ed["to"] in nodes_pos:
            x1, y1, _ = nodes_pos[ed["from"]]
            x2, y2, _ = nodes_pos[ed["to"]]
            w_px = max(2, min(8, int(ed["pts"] / 3)))
            draw.line([x1, y1, x2, y2], fill=(56, 189, 248), width=w_px)
            anim_edges.append((x1, y1, x2, y2, ed["pts"]))

    for lbl, (nx_p, ny_p, h) in nodes_pos.items():
        r_n = int(28 + min(22, h["flow_disruption_pct"] * 0.42))
        draw.ellipse([nx_p - r_n, ny_p - r_n, nx_p + r_n, ny_p + r_n], fill=(30, 64, 175), outline=(250, 204, 21), width=3)
        short_nm = h["name"] if team_name == "Campbell United" else lbl
        if len(short_nm) > 15:
            short_nm = short_nm[:14]
        draw.text((nx_p - r_n - 10, ny_p + r_n + 6), f"{short_nm} ({h['flow_disruption_pct']}%)", font=F_TINY, fill=(248, 250, 252))
        draw.text((nx_p - 18, ny_p - 11), f"{h['ppg']}p", font=F_SMALL, fill=(255, 255, 255))

    draw.rounded_rectangle([995, 885, 1842, 968], radius=12, fill=(22, 33, 58))
    draw.text(
        (1015, 900),
        "KEY INSIGHT: Distributed meshes (<44% single-hub dependency) absorb guard absences & foul pressure,",
        font=F_TINY,
        fill=(167, 243, 208),
    )
    draw.text(
        (1015, 928),
        "while >52% Heliocentric D1 stars collapse when top-locked in playoff elimination play.",
        font=F_TINY,
        fill=(226, 232, 240),
    )

    return pil_to_bgr(im), {"anim_edges": anim_edges}


def build_cypher_board_scene(ep_num: int, ch: dict, query_id: str) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    q = spec.CYPHER_BOARDS[query_id]

    # Top Neo4j Browser Terminal Window
    draw.rounded_rectangle([54, 114, 1866, 455], radius=16, fill=(9, 14, 26), outline=(56, 189, 248), width=2)
    draw.rectangle([56, 116, 1864, 164], fill=(19, 29, 51))
    draw.ellipse([80, 132, 96, 148], fill=(239, 68, 68))
    draw.ellipse([106, 132, 122, 148], fill=(250, 204, 21))
    draw.ellipse([132, 132, 148, 148], fill=(34, 197, 94))
    draw.text((172, 128), f"neo4j@localhost:7687 ($0 Community Edition)  —  {q['header']}", font=F_SMALL, fill=(125, 211, 252))

    cy_y = 186
    for idx_l, line in enumerate(q["cypher"], 1):
        draw.text((82, cy_y), f"{idx_l:>2} |", font=F_MONO, fill=(100, 116, 139))
        col = (148, 163, 184) if line.strip().startswith("//") else (167, 243, 208)
        if any(line.strip().startswith(k) for k in ("MATCH", "OPTIONAL", "WHERE", "WITH")):
            col = (125, 211, 252)
        elif any(line.strip().startswith(k) for k in ("RETURN", "ORDER")):
            col = (253, 224, 71)
        draw.text((148, cy_y), line, font=F_MONO, fill=col)
        cy_y += 44

    # Bottom Query Result Table
    draw.rounded_rectangle([54, 480, 1866, 930], radius=16, fill=(15, 23, 42), outline=(74, 222, 128), width=2)
    rows = q["rows"]
    headers = rows[0]
    ncols = len(headers)
    col_w = (1760) // ncols
    draw.rectangle([56, 482, 1864, 538], fill=(22, 38, 68))
    for ci, h_txt in enumerate(headers):
        draw.text((84 + ci * col_w, 498), h_txt, font=F_SMALL, fill=(56, 189, 248))

    ry = 552
    row_ys = []
    for ri, rvals in enumerate(rows[1:]):
        bg_r = (19, 30, 54) if ri % 2 == 0 else (14, 22, 40)
        if "CHAMP" in " ".join(rvals) or "SUN" in " ".join(rvals):
            bg_r = (30, 48, 78)
        draw.rounded_rectangle([72, ry, 1848, ry + 48], radius=8, fill=bg_r)
        row_ys.append(ry)
        for ci, val in enumerate(rvals):
            v_col = (248, 250, 252)
            if "%" in val or "0.7" in val or "CHAMP" in val:
                v_col = (250, 204, 21)
            elif "Lost" in val or "5 PF" in val or "0 AST" in val:
                v_col = (252, 165, 165)
            draw.text((84 + ci * col_w, ry + 12), val[:28], font=F_MONO_SM, fill=v_col)
        ry += 54

    draw.rounded_rectangle([54, 944, 1866, 1002], radius=12, fill=(20, 33, 56))
    draw.text((82, 961), f"GRAPH TAKEAWAY: {q['footer']}", font=F_SMALL, fill=(167, 243, 208))
    return pil_to_bgr(im), {"row_ys": row_ys}


def build_centrality_explainer_scene(ep_num: int, ch: dict) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    cards = [
        (
            "1. OUT-DEGREE CENTRALITY",
            "Primary Creator / Distributor",
            (56, 189, 248),
            "Sum of assisted points flowing OUT of a player's hands.",
            "D1 Leaders: #10 Coleman Wallace (28 AST -> 61p), #23 Daniel (27 AST -> 61p), #21 Nathan Martinez (25 AST -> 63p).",
            "CU Leader: Christian Raslowsky (24 AST -> 62p across 7 GP).",
        ),
        (
            "2. IN-DEGREE CENTRALITY",
            "Play Finisher / Catch-&-Shoot / Roller",
            (74, 222, 128),
            "Sum of assisted points terminating IN a player's hands.",
            "D1 Leaders: #10 Coleman Wallace (33 AST-IN -> 89p!), #33 James (20 AST-IN -> 56p, 60% 3PT).",
            "CU Pure Finishers: Chris (17 AST-IN -> 42p), Aaron (17 AST-IN -> 34p at rim).",
        ),
        (
            "3. PAGERANK (FLOW GRAVITY)",
            "Recursive High-Value Target",
            (250, 204, 21),
            "Measures who receives touches from other high-volume playmakers for high-efficiency buckets.",
            "D1 Leaders: #10 Coleman Wallace (0.261), #12 Yannick (0.247), #24 Qel (0.234), #24 Darrell B (0.229).",
            "High PageRank + High 3PT% = Must Top-Lock Above the Break.",
        ),
        (
            "4. BETWEENNESS CENTRALITY",
            "The Articulation Bridge (Playoff Killer!)",
            (244, 63, 94),
            "Fraction of shortest passing paths between teammates that MUST pass through this node.",
            "Fragile Bridges: #10 Coleman Wallace (0.750), #23 Daniel (0.705 — Misfits dropped 85p -> 49p without him!).",
            "Resilient Meshes: Calabreezees (max 0.356) & Campbell United (max 0.389) survive any 1 node cut!",
        ),
    ]
    coords = [(54, 118, 940, 540), (980, 118, 1866, 540), (54, 568, 940, 990), (980, 568, 1866, 990)]
    for (title_c, sub_c, col_c, d1, d2, d3), (x1, y1, x2, y2) in zip(cards, coords):
        draw.rounded_rectangle([x1, y1, x2, y2], radius=18, fill=(15, 23, 42), outline=col_c, width=3)
        draw.text((x1 + 30, y1 + 26), title_c, font=F_H2, fill=col_c)
        draw.text((x1 + 30, y1 + 72), sub_c, font=F_H3, fill=(248, 250, 252))
        draw.line([x1 + 30, y1 + 114, x2 - 30, y1 + 114], fill=(51, 65, 85), width=2)
        for idx_p, para in enumerate((d1, d2, d3)):
            # Simple word wrap at ~58 chars
            words = para.split()
            lines_w, cur = [], ""
            for w in words:
                if len(cur) + len(w) + 1 <= 56:
                    cur = (cur + " " + w).strip()
                else:
                    lines_w.append(cur)
                    cur = w
            if cur:
                lines_w.append(cur)
            py = y1 + 134 + idx_p * 92
            for lw in lines_w[:2]:
                draw.text((x1 + 30, py), lw, font=F_BODY if idx_p == 0 else F_SMALL, fill=(226, 232, 240) if idx_p < 2 else col_c)
                py += 30
    return pil_to_bgr(im), {}


def build_community_explainer_scene(ep_num: int, ch: dict) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    draw.rounded_rectangle([54, 118, 1866, 990], radius=18, fill=(15, 23, 42), outline=(168, 85, 247), width=2)
    draw.text((88, 145), "LOUVAIN COMMUNITY DETECTION: FINDING MINI-TEAMS INSIDE A ROSTER", font=F_H2, fill=(192, 132, 252))
    draw.text(
        (88, 192),
        "Modularity Q = (Fraction of passes inside sub-cliques) - (Expected fraction in a random passing network)",
        font=F_BODY,
        fill=(203, 213, 225),
    )

    # Draw Community 1 (Left Cluster - Cyan) vs Community 2 (Right Cluster - Emerald) bridged by High-Post Facilitator (Gold)
    draw.rounded_rectangle([96, 260, 780, 820], radius=24, fill=(14, 34, 60), outline=(56, 189, 248), width=2)
    draw.text((130, 284), "CALABREEZEES COMMUNITY 1", font=F_H3, fill=(56, 189, 248))
    draw.text((130, 318), "Veteran Perimeter Backcourt (75 Internal Ast Pts)", font=F_TINY, fill=(186, 230, 253))

    draw.rounded_rectangle([1140, 260, 1824, 820], radius=24, fill=(14, 45, 42), outline=(52, 211, 153), width=2)
    draw.text((1174, 284), "CALABREEZEES COMMUNITY 2", font=F_H3, fill=(52, 211, 153))
    draw.text((1174, 318), "Red Morton Stretch-Big Cluster (65 Internal Ast Pts)", font=F_TINY, fill=(167, 243, 208))

    c1_nodes = [
        ("#21 Nathan Martinez", "8.2p / 3.2a • Betw 0.29", 280, 460),
        ("#13 Shinobu Nagata", "13.0p / 4.2a • 21.3 PPG vs CU", 580, 450),
        ("#10 Babak", "10.5p • 18/40 3PT (7x3 in SF)", 430, 690),
    ]
    c2_nodes = [
        ("#4 Jagos Jovanovic", "9.5p / 7.2r • Betw 0.36 BRIDGE", 1290, 460),
        ("#33 James (ex-RM)", "21.2p / 10.8r • 21/35 3PT (60%!)", 1640, 460),
        ("#15 Talha (6'1\")", "Sharpshooter • 3/4 3PT in SF", 1480, 690),
    ]

    anim_edges = [
        (280, 460, 580, 450, 14),
        (580, 450, 430, 690, 15),
        (280, 460, 430, 690, 11),
        (1290, 460, 1640, 460, 18),
        (1640, 460, 1480, 690, 15),
        (280, 460, 1290, 460, 12),  # Inter-community bridge!
    ]
    for x1, y1, x2, y2, pts in anim_edges:
        col = (250, 204, 21) if (x1 == 280 and x2 == 1290) else (148, 163, 184)
        draw.line([x1, y1, x2, y2], fill=col, width=5)

    draw.rounded_rectangle([825, 415, 1095, 505], radius=12, fill=(66, 32, 6), outline=(250, 204, 21), width=2)
    draw.text((845, 432), "INTER-CLUSTER BRIDGE", font=F_TINY, fill=(250, 204, 21))
    draw.text((845, 458), "Martinez <-> Jagos", font=F_SMALL, fill=(255, 255, 255))

    for nm, sub_n, nx_p, ny_p in c1_nodes:
        draw.ellipse([nx_p - 46, ny_p - 46, nx_p + 46, ny_p + 46], fill=(3, 105, 161), outline=(125, 211, 252), width=3)
        draw.text((nx_p - 110, ny_p + 54), nm, font=F_SMALL, fill=(255, 255, 255))
        draw.text((nx_p - 120, ny_p + 80), sub_n, font=F_TINY, fill=(148, 163, 184))

    for nm, sub_n, nx_p, ny_p in c2_nodes:
        draw.ellipse([nx_p - 48, ny_p - 48, nx_p + 48, ny_p + 48], fill=(6, 95, 70), outline=(250, 204, 21) if "Jagos" in nm or "James" in nm else (110, 231, 183), width=3)
        draw.text((nx_p - 115, ny_p + 56), nm, font=F_SMALL, fill=(255, 255, 255))
        draw.text((nx_p - 125, ny_p + 82), sub_n, font=F_TINY, fill=(253, 224, 71) if "60%" in sub_n or "BRIDGE" in sub_n else (148, 163, 184))

    draw.rounded_rectangle([96, 855, 1824, 960], radius=14, fill=(22, 33, 58))
    draw.text(
        (124, 875),
        "WHY CALABREEZEES WON D1: Even when #13 Shinobu Nagata missed the D1 Final, Community 2 (#33 James 18p + #4 Jagos 9p/9r/4a)",
        font=F_SMALL,
        fill=(248, 250, 252),
    )
    draw.text(
        (124, 908),
        "and #21 Nathan Martinez + #10 Babak (12p, 3x 3PT) kept both communities connected! Disruption requires attacking Jagos/James fouls + PnP switching.",
        font=F_SMALL,
        fill=(167, 243, 208),
    )
    return pil_to_bgr(im), {"anim_edges": anim_edges}


def build_bridge_comparison_scene(ep_num: int, ch: dict) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])

    # Left: Calabreezees without #13 Shinobu Nagata -> SURVIVED (55-49 D1 Champs)
    draw.rounded_rectangle([48, 118, 936, 990], radius=18, fill=(12, 34, 34), outline=(52, 211, 153), width=3)
    draw.text((78, 144), "CALABREEZEES IN D1 FINAL (WITHOUT #13 SHINOBU)", font=F_H3, fill=(52, 211, 153))
    draw.text((78, 184), "Removed Node: #13 Shinobu Nagata (10 AST in Semifinal, 0.000 Betweenness)", font=F_SMALL, fill=(203, 213, 225))
    draw.rounded_rectangle([78, 230, 906, 330], radius=12, fill=(6, 78, 59))
    draw.text((102, 246), "RESULT: WON D1 CHAMPIONSHIP 55 - 49!", font=F_H2, fill=(250, 204, 21))
    draw.text((102, 290), "Redundant Bridges (#4 Jagos 0.36 Betw, #21 Nathan 0.29 Betw) Re-Routed Offense", font=F_TINY, fill=(236, 253, 245))

    cal_pts = [
        ("#4 Jagos (4 AST, 5 PF)", 260, 520, True),
        ("#21 Nathan (8p, 5r)", 260, 740, True),
        ("#33 James (18p, 3x3)", 680, 520, True),
        ("#10 Babak (12p, 3x3)", 680, 740, True),
        ("#13 Shinobu (ABSENT)", 470, 395, False),
    ]
    anim_edges = [(260, 520, 680, 520, 18), (260, 740, 680, 740, 12), (260, 520, 680, 740, 10), (260, 740, 680, 520, 10)]
    for x1, y1, x2, y2, _ in anim_edges:
        draw.line([x1, y1, x2, y2], fill=(52, 211, 153), width=5)
    for lbl, x, y, alive in cal_pts:
        fill_c = (6, 95, 70) if alive else (69, 10, 10)
        out_c = (110, 231, 183) if alive else (239, 68, 68)
        draw.ellipse([x - 42, y - 42, x + 42, y + 42], fill=fill_c, outline=out_c, width=3)
        if not alive:
            draw.line([x - 32, y - 32, x + 32, y + 32], fill=(239, 68, 68), width=5)
            draw.line([x + 32, y - 32, x - 32, y + 32], fill=(239, 68, 68), width=5)
        draw.text((x - 98, y + 50), lbl, font=F_TINY, fill=(248, 250, 252) if alive else (252, 165, 165))

    draw.text((78, 865), "CAVEAT FOR CU SCOUTING: Jagos (5 PF), Mo (6 PF) & James (4 PF) took 15 fouls!", font=F_SMALL, fill=(253, 224, 71))
    draw.text((78, 898), "Physical paint attacks by Chris, Christian, George & Matt can foul out their bridge!", font=F_TINY, fill=(203, 213, 225))

    # Right: Misfits 1 without #23 Daniel -> COLLAPSED (85 PTS -> 49 PTS)
    draw.rounded_rectangle([984, 118, 1872, 990], radius=18, fill=(38, 14, 24), outline=(244, 63, 94), width=3)
    draw.text((1014, 144), "MISFITS 1 IN D1 FINAL (WITHOUT #23 DANIEL)", font=F_H3, fill=(251, 113, 133))
    draw.text((1014, 184), "Removed Node: #23 Daniel (42.4% FlowTouch • 0.7051 BETWEENNESS BRIDGE!)", font=F_SMALL, fill=(203, 213, 225))
    draw.rounded_rectangle([1014, 230, 1842, 330], radius=12, fill=(127, 29, 29))
    draw.text((1038, 246), "RESULT: OFFENSE CRASHED 85 PTS -> 49 PTS!", font=F_H2, fill=(254, 202, 202))
    draw.text((1038, 290), "#32 Desmond dropped 13/18 -> 6/17 FG  |  #8 Ralph dropped 28p (13 FGA) -> 8p (5 FGA, 5 PF)", font=F_TINY, fill=(254, 226, 226))

    mis_pts = [
        ("#23 Daniel (0.71 BETW • DNP)", 1428, 450, False),
        ("#32 Desmond (6/17 FG Iso)", 1180, 680, True),
        ("#8 Ralph (Only 5 FGA, 5 PF)", 1676, 680, True),
    ]
    # Broken dashed lines
    for tx, ty in [(1180, 680), (1676, 680)]:
        for s_i in range(0, 10, 2):
            xa = int(1428 + (tx - 1428) * (s_i / 10.0))
            ya = int(450 + (ty - 450) * (s_i / 10.0))
            xb = int(1428 + (tx - 1428) * ((s_i + 1) / 10.0))
            yb = int(450 + (ty - 450) * ((s_i + 1) / 10.0))
            draw.line([xa, ya, xb, yb], fill=(239, 68, 68), width=4)

    for lbl, x, y, alive in mis_pts:
        fill_c = (30, 41, 59) if alive else (127, 29, 29)
        out_c = (251, 113, 133) if not alive else (148, 163, 184)
        draw.ellipse([x - 48, y - 48, x + 48, y + 48], fill=fill_c, outline=out_c, width=4)
        if not alive:
            draw.line([x - 36, y - 36, x + 36, y + 36], fill=(250, 204, 21), width=6)
            draw.line([x + 36, y - 36, x - 36, y + 36], fill=(250, 204, 21), width=6)
        draw.text((x - 125, y + 58), lbl, font=F_SMALL if not alive else F_TINY, fill=(253, 224, 71) if not alive else (226, 232, 240))

    draw.text((1014, 865), "CU GAME PLAN VS MISFITS (1-5 -> FLIP THE SCRIPT):", font=F_SMALL, fill=(250, 204, 21))
    draw.text((1014, 898), "Full-court deny #23 Daniel's bridge passes -> turns Misfits into a 49-point jump-shooting island!", font=F_TINY, fill=(226, 232, 240))

    return pil_to_bgr(im), {"anim_edges": anim_edges, "pulse_cut": (1428, 450)}


def build_team_graph_scene(ep_num: int, ch: dict, team_name: str, graph_db: dict, disrupt_top: bool = False) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    tdata = (
        graph_db["campbell_united_benchmark"]
        if team_name == "Campbell United"
        else graph_db["d1_teams"][team_name]
    )

    # Left Panel: Network Topology Visualization
    is_star = "Heliocentric" in tdata["topology_archetype"]
    bd_col = (244, 63, 94) if is_star else ((52, 211, 153) if team_name == "Campbell United" else (56, 189, 248))
    draw.rounded_rectangle([48, 114, 1140, 992], radius=18, fill=(13, 20, 38), outline=bd_col, width=3)
    draw.text((78, 138), f"{team_name.upper()}  •  {tdata['topology_archetype'].upper()}", font=F_H2, fill=bd_col)
    draw.text(
        (78, 182),
        f"Record: {tdata['record_played']}  |  {tdata['ppg']} PPG vs {tdata['opp_ppg']} PA  |  ~{tdata['imputed_true_fg_pct']}% True FG ({tdata['raw_fg_pct']}% box)  |  {tdata['three_pm_pg']} 3PM/G",
        font=F_TINY,
        fill=(203, 213, 225),
    )

    hubs = tdata["top_hubs"][:7]
    cx, cy = 594, 575
    nodes_pos = {}
    if is_star and hubs:
        # Place primary sun hub dead-center, spokes around!
        nodes_pos[hubs[0]["player"]] = (cx, cy, hubs[0], 0)
        for i, h in enumerate(hubs[1:], 1):
            ang = -math.pi / 2 + (i - 1) * (2 * math.pi / max(1, len(hubs) - 1))
            nx_p = int(cx + 315 * math.cos(ang))
            ny_p = int(cy + 255 * math.sin(ang))
            nodes_pos[h["player"]] = (nx_p, ny_p, h, i)
    else:
        for i, h in enumerate(hubs):
            ang = -math.pi / 2 + i * (2 * math.pi / max(1, len(hubs)))
            nx_p = int(cx + 310 * math.cos(ang))
            ny_p = int(cy + 250 * math.sin(ang))
            nodes_pos[h["player"]] = (nx_p, ny_p, h, i)

    anim_edges = []
    top1_lbl = hubs[0]["player"] if hubs else ""
    for ed in tdata["top_edges"][:9]:
        if ed["from"] in nodes_pos and ed["to"] in nodes_pos:
            x1, y1, _, _ = nodes_pos[ed["from"]]
            x2, y2, _, _ = nodes_pos[ed["to"]]
            is_cut = disrupt_top and (ed["from"] == top1_lbl or ed["to"] == top1_lbl)
            ecol = (239, 68, 68) if is_cut else (56, 189, 248)
            w_px = max(2, min(9, int(ed["pts"] / 2.5)))
            draw.line([x1, y1, x2, y2], fill=ecol, width=w_px)
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2
            draw.rounded_rectangle([mx - 38, my - 14, mx + 38, my + 14], radius=6, fill=(9, 14, 26), outline=ecol, width=1)
            draw.text((mx - 30, my - 10), f"{ed['assists']}a/{ed['pts']}p", font=F_TINY, fill=(250, 204, 21))
            if not is_cut:
                anim_edges.append((x1, y1, x2, y2, ed["pts"]))

    pulse_cut = None
    for lbl, (nx_p, ny_p, h, idx_h) in nodes_pos.items():
        r_n = int(32 + min(26, h["flow_disruption_pct"] * 0.45))
        is_target = disrupt_top and idx_h == 0
        if is_target:
            pulse_cut = (nx_p, ny_p)
        n_fill = (153, 27, 27) if is_target else ((6, 95, 70) if team_name == "Campbell United" else (30, 58, 138))
        n_out = (250, 204, 21) if idx_h == 0 else (125, 211, 252)
        draw.ellipse([nx_p - r_n, ny_p - r_n, nx_p + r_n, ny_p + r_n], fill=n_fill, outline=n_out, width=4 if idx_h == 0 else 2)
        disp_nm = h["name"] if team_name == "Campbell United" else lbl
        draw.text((nx_p - 22, ny_p - 14), f"{h['flow_disruption_pct']}%", font=F_SMALL, fill=(255, 255, 255))
        draw.rounded_rectangle([nx_p - 105, ny_p + r_n + 6, nx_p + 105, ny_p + r_n + 54], radius=8, fill=(9, 14, 26, 230))
        draw.text((nx_p - 96, ny_p + r_n + 9), disp_nm[:19], font=F_SMALL, fill=(250, 204, 21) if idx_h == 0 else (248, 250, 252))
        draw.text((nx_p - 96, ny_p + r_n + 31), f"{h['gp']}G/{h.get('close_gp',0)}c • {h['ppg']}p {h['rpg']}r • B:{h['betweenness']:.2f}", font=F_TINY, fill=(148, 163, 184))

    # Right Panel: Centrality, Communities & Disruption Metrics
    draw.rounded_rectangle([1170, 114, 1872, 992], radius=18, fill=(15, 23, 42), outline=(71, 85, 105), width=2)
    draw.text((1198, 140), "HUB CONCENTRATION & COMMUNITIES", font=F_H3, fill=(250, 204, 21))

    # Concentration Bars
    for bi, (blbl, bval) in enumerate([("Top-1 Hub Assisted Flow", tdata["top1_hub_flow_pct"]), ("Top-2 Hubs Combined Flow", tdata["top2_hub_flow_pct"])]):
        by = 190 + bi * 68
        draw.text((1198, by), f"{blbl}: {bval}%", font=F_SMALL, fill=(248, 250, 252))
        draw.rounded_rectangle([1198, by + 28, 1840, by + 48], radius=8, fill=(30, 41, 59))
        bw = int(642 * min(1.0, bval / 100.0))
        bcol = (244, 63, 94) if bval >= 52 else (52, 211, 153)
        draw.rounded_rectangle([1198, by + 28, 1198 + max(16, bw), by + 48], radius=8, fill=bcol)

    draw.text((1198, 342), f"LOUVAIN COMMUNITIES (Modularity = {tdata['modularity']})", font=F_SMALL, fill=(56, 189, 248))
    cy_c = 376
    for comm in tdata["communities"][:3]:
        draw.rounded_rectangle([1198, cy_c, 1844, cy_c + 86], radius=10, fill=(22, 33, 58))
        draw.text((1214, cy_c + 10), f"Cluster C{comm['community_id']} ({comm['internal_assisted_pts']} internal ast pts)", font=F_SMALL, fill=(167, 243, 208))
        m_str = ", ".join([m.split()[0] if team_name == "Campbell United" else m for m in comm["members"][:4]])
        draw.text((1214, cy_c + 42), m_str[:52], font=F_TINY, fill=(203, 213, 225))
        cy_c += 98

    draw.text((1198, 684), "TOP DIRECTED PASSING CHANNELS", font=F_SMALL, fill=(250, 204, 21))
    ey = 718
    for ed in tdata["top_edges"][:4]:
        draw.rounded_rectangle([1198, ey, 1844, ey + 54], radius=8, fill=(20, 29, 49))
        f_nm = ed["from"].split()[-1] if team_name == "Campbell United" else ed["from"]
        t_nm = ed["to"].split()[-1] if team_name == "Campbell United" else ed["to"]
        draw.text((1214, ey + 14), f"{f_nm[:16]} -> {t_nm[:16]}: {ed['assists']} AST ({ed['pts']}p, {ed['three_pm']}x3PT)", font=F_TINY, fill=(248, 250, 252))
        ey += 62

    return pil_to_bgr(im), {"anim_edges": anim_edges, "pulse_cut": pulse_cut}


def build_height_matchup_scene(ep_num: int, ch: dict, mode: str) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    draw.rounded_rectangle([48, 114, 1872, 992], radius=18, fill=(15, 23, 42), outline=(56, 189, 248), width=2)

    if mode == "ep1_star_stoppers":
        draw.text((82, 140), "VERIFIED CAMPBELL UNITED HEIGHT LADDER vs. D1 HELIOCENTRIC HUBS", font=F_H2, fill=(56, 189, 248))
        draw.text((82, 184), "Ordered strictly by Holiday '26 GP & competitive minutes • Zero cross-match exposure on 6'2\"-6'4\" D1 creators", font=F_SMALL, fill=(148, 163, 184))
        rows = [
            ("Chris", "6'4\"", "8/8 GP • 33.4m", "Interior Anchor & Stretch 5 (13/31 3PT)", "Anchor paint vertically vs #20 Justin McCoy / #8 Jelani (zero reach fouls)", (52, 211, 153)),
            ("Christian Raslowsky", "6'1\"-6'2\"", "7/8 GP • 36.3m", "Point-Forward Hub (19.1p/10.7r/3.4a)", "Weak-side rebounder -> 6-sec transition push; chin-high paint catches", (56, 189, 248)),
            ("Aaron", "6'0\"", "7/8 GP • 21.9m", "Rim-Cutter Finisher (17 Ast Finishes)", "Cap fouls <3 PF (3.3 PF/G); strictly stagger 1-for-1 with 6'4\" George", (250, 204, 21)),
            ("Adam Fecteau", "6'3\"", "6/8 GP • 29.5m", "Length Wing & PoA Stopper (11/25 3PT)", "TIER-1 TOP-LOCK on #10 Coleman Wallace, #24 Qel & #24 Darrell B", (244, 63, 94)),
            ("George & Matt Mocherman", "6'4\" / 6'4\"", "6/8 GP each", "Physical Screeners & Glass Wall", "First-contact box-outs + high screens to free CU handlers vs pressure", (52, 211, 153)),
            ("Evan Kovarik & Shane Hoffman", "6'2\" / 6'2\"", "5/8 GP each", "Primary Handler & Low-Foul Wing (0.5 PF)", "Co-share Top-Lock Hub denial w/ Adam; zero bailout jump-shooter fouls", (56, 189, 248)),
            ("Corey Randolph & Nick Switzer", "6'1\" / 5'9\"", "5/8 & 4/8 GP", "2-Dribble Security & 3PT Lock-and-Trail", "Strictly hug off-ball snipers (#23 Donovan Mitchell, #11 Marc Rodriguez); scram off big switches", (192, 132, 252)),
        ]
    else:
        draw.text((82, 140), "FRONTCOURT FOUL WARFARE & HEIGHT MATCHUPS vs. CALABREEZEES & MISFITS 1", font=F_H2, fill=(250, 204, 21))
        draw.text((82, 184), "Exploiting D1 Final Foul Trouble: #4 Jagos (5 PF), #29 Mo (6 PF), #33 James (4 PF) & Misfits #8 Ralph (5 PF x2!)", font=F_SMALL, fill=(252, 165, 165))
        rows = [
            ("Chris (6'4\") & Matt Mocherman (6'4\")", "6'4\" Stretch Bigs", "20 combined 3PM", "Guard #33 James (60% 3PT) & Box Out #8 Ralph", "Switch Jagos->James PnP seamlessly; pull #8 Ralph 23 ft out w/ 5-out 3s!", (52, 211, 153)),
            ("Christian Raslowsky (6'2\")", "6'2\" Point-Forward", "19.1 PPG / 10.7 RPG", "1st-Beat Pump-Fake Foul Hunter at Elbow", "Attack #4 Jagos & #8 Ralph closeouts chin-high to draw 2 fouls in 1H", (250, 204, 21)),
            ("Adam Fecteau (6'3\") & Shane Hoffman (6'2\")", "6'2\"-6'3\" Wings", "Switchable Length", "Switch #4 Jagos High-Post & Wall #32 Desmond", "Eliminate drop gaps on Calabreezees PnP; contest #32 Desmond vertically", (56, 189, 248)),
            ("George (6'4\")", "6'4\" Power Wall", "Physical PoA/Post", "#32 Desmond / #8 Ralph Physical Body", "Absorb chest contact without reaching; strict 1-for-1 stagger w/ Aaron", (52, 211, 153)),
            ("Evan Kovarik (6'2\") & Corey Randolph (6'1\")", "6'1\"-6'2\" Guards", "Full-Court Pressure", "Cut #23 Daniel (0.71 Betw) & #21 Nathan", "Ice #23 Daniel's bridge entries so Misfits stalls into 49-pt iso offense", (244, 63, 94)),
            ("Aaron (6'0\") & Nick Switzer (5'9\")", "5'9\"-6'0\" Guards", "45-Cuts & Arc Hug", "Hug #10 Babak (18/40 3PT) & #15 Talha (6'1\")", "Zero paint stunts off Calabreezees shooters; immediate scram off #33 James", (192, 132, 252)),
        ]

    y = 236
    row_h = 98 if len(rows) == 7 else 112
    for player_s, ht_s, exp_s, role_s, tactic_s, col in rows:
        draw.rounded_rectangle([78, y, 1842, y + row_h - 10], radius=12, fill=(21, 32, 56), outline=col, width=2)
        draw.rounded_rectangle([94, y + 14, 250, y + row_h - 24], radius=8, fill=(10, 16, 30), outline=col, width=1)
        draw.text((108, y + 24), ht_s, font=F_SMALL, fill=col)
        draw.text((272, y + 12), f"{player_s}  ({exp_s})", font=F_H3, fill=(248, 250, 252))
        draw.text((272, y + 48), f"Matchup: {role_s}  —  {tactic_s}", font=F_TINY, fill=(203, 213, 225))
        y += row_h

    return pil_to_bgr(im), {}


def build_court_diagram_base(ep_num: int, ch: dict, play_id: str) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])

    # Left 1180px: Regulation Half-Court Tactical Slate
    cx0, cy0, cw, ch_px = 52, 118, 1140, 870
    draw.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch_px], radius=18, fill=(16, 26, 46), outline=(56, 189, 248), width=3)

    # Half-court lines (top baseline at y=155, hoop at x=622, y=215)
    hx, hy = cx0 + cw // 2, cy0 + 95
    lc = (100, 130, 175)
    # Outer boundary
    draw.rectangle([cx0 + 50, cy0 + 40, cx0 + cw - 50, cy0 + ch_px - 35], outline=lc, width=3)
    # Key / Paint
    draw.rectangle([hx - 145, cy0 + 40, hx + 145, cy0 + 410], fill=(22, 36, 64), outline=lc, width=3)
    # Free-throw circle
    draw.ellipse([hx - 110, cy0 + 300, hx + 110, cy0 + 520], outline=lc, width=2)
    # 3-Point Arc + Corner lines
    draw.line([hx - 395, cy0 + 40, hx - 395, cy0 + 275], fill=lc, width=3)
    draw.line([hx + 395, cy0 + 40, hx + 395, cy0 + 275], fill=lc, width=3)
    draw.arc([hx - 395, cy0 - 165, hx + 395, cy0 + 615], start=18, end=162, fill=lc, width=3)
    # Backboard & Rim
    draw.line([hx - 48, cy0 + 75, hx + 48, cy0 + 75], fill=(248, 250, 252), width=5)
    draw.ellipse([hx - 16, hy - 16, hx + 16, hy + 16], outline=(249, 115, 22), width=4)

    # Right 650px: Coaching Callout Panel
    draw.rounded_rectangle([1222, 118, 1872, 988], radius=18, fill=(15, 23, 42), outline=(250, 204, 21), width=2)

    if play_id == "top_lock_star_hub":
        ptitle = "TOP-LOCK HUB ISOLATION"
        psub = "vs. Out The Net (#10 Coleman) & Out of Shape (#24 Qel)"
        bullets = [
            ("1. High Top-Lock Denial", "Adam (6'3\") / Evan (6'2\") / Shane (6'2\") chest-denies #10 Coleman or #24 Qel above the 3PT break — no catch!"),
            ("2. Force Non-Hub Initiation", "#23 Donovan Mitchell or #8 Jazeric forced to put ball on floor without their 55% central router."),
            ("3. Size-Protected Perimeter Hug", "Corey (6'1\") / Nick (5'9\") locks weak-side shooter (#11 Marc / #23 Mitchell) — ZERO paint stunts."),
            ("4. Vertical 6'4\" Rim Wall", "Chris (6'4\") / George (6'4\") walls paint vertically (hands straight up) — zero reach-in bailouts."),
        ]
        # Animated tokens: list of (label, color_bgr, (x_start,y_start), (x_end,y_end))
        tokens = [
            ("O1 #23", (70, 80, 220), (622, 760), (430, 650)),
            ("SUN #10/#24", (40, 40, 245), (860, 560), (920, 620)),
            ("Adam 6'3\"", (180, 120, 20), (825, 530), (885, 590)),  # Top-locking sun!
            ("Evan 6'2\"", (180, 120, 20), (622, 690), (455, 595)),
            ("O5 Big", (70, 80, 220), (520, 310), (490, 280)),
            ("Chris 6'4\"", (180, 120, 20), (565, 265), (535, 245)),
            ("O3 Sniper", (70, 80, 220), (255, 220), (255, 220)),
            ("Nick 5'9\"", (180, 120, 20), (295, 225), (290, 225)),  # Strict corner hug!
        ]
        denied_pass = ((430, 650), (900, 605))
    elif play_id == "switch_calabreezees_pnp":
        ptitle = "6'2\"-6'4\" LIKE-SIZED PnP SWITCH"
        psub = "vs. Calabreezees (#4 Jagos -> #33 James 60% 3PT)"
        bullets = [
            ("1. Never Drop vs #33 James", "James shot 21/35 (60%) from 3PT (7/11 in SF). Drop coverage concedes wide-open top-of-key bombs."),
            ("2. Seamless 6'2\"-6'4\" Switch", "Chris (6'4\") & Adam (6'3\") / Christian (6'2\") switch Jagos <-> James high-post PnP at point of screen."),
            ("3. Immediate Scram Rule", "Aaron (6'0\") / Nick (5'9\") stays glued to #10 Babak / #15 Talha on weak wing — zero post mismatches."),
            ("4. Attack Back at Foul-Prone Bigs", "On offense, run right back at #4 Jagos (5 PF Final) & #33 James (4 PF Final) w/ 1st-beat pump fakes."),
        ]
        tokens = [
            ("#21 Nathan", (70, 80, 220), (540, 720), (470, 640)),
            ("Evan 6'2\"", (180, 120, 20), (545, 655), (485, 585)),
            ("#4 Jagos", (70, 80, 220), (630, 470), (520, 340)),
            ("#33 James", (40, 40, 245), (740, 380), (770, 560)),  # Pops to 3PT arc!
            ("Chris 6'4\"", (180, 120, 20), (710, 345), (540, 315)),  # Switches onto rolling Jagos!
            ("Adam 6'3\"", (40, 190, 90), (620, 430), (755, 525)),  # Switches out onto popping James!
            ("#10 Babak", (70, 80, 220), (255, 240), (255, 240)),
            ("Nick 5'9\"", (180, 120, 20), (298, 242), (298, 242)),
        ]
        denied_pass = ((470, 640), (765, 550))
    else:
        ptitle = "5-OUT RALPH EXTRACTION & BRIDGE PRESS"
        psub = "vs. Misfits 1 (#23 Daniel 0.71 Betw & #8 Ralph 12 RPG)"
        bullets = [
            ("1. Cut #23 Daniel's Bridge", "Full-court pressure #23 Daniel (0.71 Betweenness) — without his clean entries, Misfits scored 49 pts."),
            ("2. Pull #8 Ralph 23 Feet Out", "CU runs 5-Out w/ Chris (6'4\", 13x 3PM) or Matt (6'4\") at top of arc — pulls 12-RPG Ralph out of paint!"),
            ("3. 1st-Beat Pump-Fake Fouls", "#8 Ralph fouled out (5 PF) in BOTH D1 playoff games! Christian & Chris attack his long closeouts."),
            ("4. Strict George/Aaron Stagger", "Never park two non-shooters together so Ralph cannot camp under the rim."),
        ]
        tokens = [
            ("Christian 6'2\"", (40, 190, 90), (622, 740), (520, 540)),
            ("Chris 6'4\" (3PT)", (40, 190, 90), (622, 570), (640, 595)),  # Pops to 24 ft!
            ("#8 Ralph (5 PF)", (40, 40, 245), (622, 260), (635, 535)),  # Dragged out of paint!
            ("Adam 6'3\"", (40, 190, 90), (960, 480), (985, 450)),
            ("Aaron 6'0\" Cut", (40, 190, 90), (255, 235), (585, 215)),  # Backdoor 45/baseline cut into empty paint!
            ("Shane 6'2\"", (40, 190, 90), (995, 225), (995, 225)),
        ]
        denied_pass = None

    draw.text((1250, 146), ptitle, font=F_H2, fill=(250, 204, 21))
    draw.text((1250, 192), psub, font=F_SMALL, fill=(125, 211, 252))
    by = 246
    for b_hdr, b_txt in bullets:
        draw.rounded_rectangle([1248, by, 1846, by + 165], radius=12, fill=(22, 33, 58))
        draw.text((1268, by + 14), b_hdr, font=F_H3, fill=(74, 222, 128))
        words = b_txt.split()
        lines_b, cur = [], ""
        for w in words:
            if len(cur) + len(w) + 1 <= 40:
                cur = (cur + " " + w).strip()
            else:
                lines_b.append(cur)
                cur = w
        if cur:
            lines_b.append(cur)
        ty = by + 54
        for lb in lines_b[:3]:
            draw.text((1268, ty), lb, font=F_SMALL, fill=(226, 232, 240))
            ty += 29
        by += 180

    return pil_to_bgr(im), {"tokens": tokens, "denied_pass": denied_pass, "play_id": play_id}


def build_episode_recap_scene(ep_num: int, ch: dict) -> tuple[np.ndarray, dict]:
    im, draw = make_dark_studio_canvas(ep_num, ch["badge"], ch["title"])
    draw.rounded_rectangle([64, 128, 1856, 980], radius=22, fill=(15, 23, 42), outline=(250, 204, 21), width=3)
    if ep_num == 1:
        draw.text((108, 162), "EPISODE 1 MASTER CHECKLIST • NODES, CENTRALITY & STAR COLLAPSES", font=F_H1, fill=(250, 204, 21))
        pts = [
            "1. $0 Graph Lab: Run Neo4j Community via local Docker + Python NetworkX + `d1_neo4j_seed.cypher` — $0 cloud cost.",
            "2. Film-Truth Hygiene: Pair sequential `assist` & `shot` rows within 9s (zero self-assists) & impute Orphan-DREB true FG%.",
            "3. Star Fragility Proven: Both 5-1 regular-season D1 giants (#10 Coleman Wallace 53% & #24 Qel 57%) collapsed in the Semis.",
            "4. Height-Matched Top-Lock: Use 6'2\"-6'3\" length (Adam, Evan, Shane) to deny D1 suns; keep 5'9\"-6'1\" guards hugging off-ball shooters.",
            "UP NEXT IN EPISODE 2: Louvain Community Detection, Why Misfits Dropped 85 -> 49 Pts Without #23 Daniel, & Cracking Calabreezees!",
        ]
    else:
        draw.text((108, 162), "EPISODE 2 MASTER CHECKLIST • COMMUNITIES, BRIDGES & HEIGHT WARFARE", font=F_H1, fill=(192, 132, 252))
        pts = [
            "1. Louvain Communities: Uncovered Calabreezees' 2 sub-cliques — C1 Backcourt (Martinez/Shinobu/Babak) + C2 Stretch-Bigs (Jagos/James/Talha).",
            "2. Betweenness Proof: Misfits crashed 85 -> 49 pts without 0.71-bridge #23 Daniel; Calabreezees survived losing Shinobu (0.00 Betw) via mesh redundancy.",
            "3. Cracking Calabreezees: Switch 6'2\"-6'4\" defenders (Chris, Matt, Adam, Christian, Shane) on Jagos->James PnP; hunt 1H fouls on Jagos & James.",
            "4. Flipping 1-5 vs Misfits: Full-court press #23 Daniel's bridge entries + 5-Out stretch #8 Ralph 23 ft out + strict 1-for-1 George/Aaron stagger.",
            "COMING IN EPISODES 3-5: Bipartite 5-Man Lineup Hypergraphs • Temporal Steal-to-3PT Chains • Live Winter '27 D1 War Room!",
        ]
    y = 265
    for idx_p, p in enumerate(pts):
        is_last = idx_p == len(pts) - 1
        draw.rounded_rectangle([108, y, 1812, y + 114], radius=14, fill=(30, 58, 138) if is_last else (22, 33, 58), outline=(56, 189, 248) if is_last else (51, 65, 85), width=2)
        draw.text((138, y + 36), p, font=F_H3 if is_last else F_BODY, fill=(250, 204, 21) if is_last else (248, 250, 252))
        y += 134
    return pil_to_bgr(im), {}


def build_clip_frame_overlay(ep_num: int, ch: dict, caption: str, sub: str) -> np.ndarray:
    """Pre-render crisp RGBA broadcast overlay frame (top HUD + lower-third banner) for real game clips."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    # Top translucent bar
    draw.rectangle([0, 0, W, 76], fill=(9, 13, 24, 220))
    draw.rectangle([0, 74, W, 77], fill=(56, 189, 248, 255) if ep_num == 1 else (168, 85, 247, 255))
    draw.rounded_rectangle([28, 14, 248, 60], radius=8, fill=(220, 38, 38, 245))
    draw.text((44, 24), f"LIVE FILM • EP {ep_num}", font=F_SMALL, fill=(255, 255, 255, 255))
    draw.text((270, 22), f"{ch['badge']}  —  {ch['title']}", font=F_H3, fill=(248, 250, 252, 255))

    # Sleek lower-third tactical card
    draw.rounded_rectangle([42, H - 154, 1520, H - 42], radius=14, fill=(9, 14, 28, 228), outline=(250, 204, 21, 245), width=3)
    draw.text((70, H - 136), caption, font=F_H3, fill=(250, 204, 21, 255))
    draw.text((70, H - 94), sub, font=F_BODY, fill=(241, 245, 249, 255))
    return np.asarray(im)  # RGBA uint8


def animate_board_frame(base_bgr: np.ndarray, meta: dict, kind: str, f_idx: int, total_f: int) -> np.ndarray:
    frame = base_bgr.copy()
    t = f_idx / max(1, total_f - 1)

    # Flowing directional edge particles
    for idx_e, (x1, y1, x2, y2, pts) in enumerate(meta.get("anim_edges") or []):
        phase = ((f_idx * 0.022) + idx_e * 0.23) % 1.0
        px = int(x1 + (x2 - x1) * phase)
        py = int(y1 + (y2 - y1) * phase)
        cv2.circle(frame, (px, py), 9, (120, 235, 255), -1, lineType=cv2.LINE_AA)
        cv2.circle(frame, (px, py), 15, (56, 189, 248), 2, lineType=cv2.LINE_AA)

    # Pulsing red disruption shockwave on targeted hub / cut bridge
    if meta.get("pulse_cut"):
        cx, cy = meta["pulse_cut"]
        rad = 46 + int(28 * ((f_idx % 45) / 45.0))
        cv2.circle(frame, (cx, cy), rad, (80, 80, 255), 3, lineType=cv2.LINE_AA)
        cv2.line(frame, (cx - 34, cy - 34), (cx + 34, cy + 34), (50, 215, 255), 5, lineType=cv2.LINE_AA)
        cv2.line(frame, (cx + 34, cy - 34), (cx - 34, cy + 34), (50, 215, 255), 5, lineType=cv2.LINE_AA)

    # Cypher active row highlight bar
    if kind == "cypher_board" and meta.get("row_ys"):
        rys = meta["row_ys"]
        active_r = min(len(rys) - 1, int(t * len(rys) * 1.15))
        ry = rys[active_r]
        cv2.rectangle(frame, (70, ry), (1850, ry + 48), (80, 220, 255), 2, lineType=cv2.LINE_AA)

    # Animated X's & O's Half-Court Tokens
    if kind == "court_diagram" and meta.get("tokens"):
        # Oscillate play smoothly (0 -> 1 -> hold -> reset loop every 5.5s = 165 frames)
        cyc = (f_idx % 180) / 180.0
        alpha_p = min(1.0, cyc * 1.45)
        smooth_p = 0.5 - 0.5 * math.cos(alpha_p * math.pi)
        cur_positions = []
        for lbl, col_bgr, (xs, ys), (xe, ye) in meta["tokens"]:
            # Trail line
            px = int(xs + (xe - xs) * smooth_p)
            py = int(ys + (ye - ys) * smooth_p)
            cur_positions.append((px, py))
            if abs(xe - xs) + abs(ye - ys) > 12:
                cv2.arrowedLine(frame, (xs, ys), (px, py), col_bgr, 3, cv2.LINE_AA, tipLength=0.14)
            cv2.circle(frame, (px, py), 24, col_bgr, -1, lineType=cv2.LINE_AA)
            cv2.circle(frame, (px, py), 25, (245, 250, 255), 2, lineType=cv2.LINE_AA)
            cv2.putText(frame, lbl, (px - 38, py + 44), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (245, 250, 255), 2, cv2.LINE_AA)

        if meta.get("denied_pass"):
            (p1x, p1y), (p2x, p2y) = meta["denied_pass"]
            mx, my = (p1x + p2x) // 2, (p1y + p2y) // 2
            cv2.line(frame, (p1x, p1y), (p2x, p2y), (70, 70, 245), 2, cv2.LINE_AA)
            cv2.putText(frame, "EDGE DENIED!", (mx - 65, my - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (60, 215, 255), 2, cv2.LINE_AA)
        elif meta.get("play_id") == "misfits_bridge_and_5out" and len(cur_positions) >= 5:
            # Show Christian -> backdoor Aaron pass into vacated paint!
            if alpha_p > 0.45:
                c_pos = cur_positions[0]
                a_pos = cur_positions[4]
                bp = min(1.0, (alpha_p - 0.45) / 0.45)
                bx = int(c_pos[0] + (a_pos[0] - c_pos[0]) * bp)
                by = int(c_pos[1] + (a_pos[1] - c_pos[1]) * bp)
                cv2.line(frame, c_pos, (bx, by), (60, 230, 255), 3, cv2.LINE_AA)
                cv2.circle(frame, (bx, by), 10, (30, 140, 255), -1, cv2.LINE_AA)

    return frame


def read_clip_frames(src_path: Path, start_s: float, end_s: float, needed_frames: int) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(src_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open clip video: {src_path}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, start_s) * 1000.0)
    max_raw = max(30, int(round((end_s - start_s) * src_fps)))
    raw_frames = []
    for _ in range(max_raw):
        ok, frm = cap.read()
        if not ok or frm is None:
            break
        if frm.shape[1] != W or frm.shape[0] != H:
            frm = cv2.resize(frm, (W, H), interpolation=cv2.INTER_LANCZOS4)
        raw_frames.append(frm)
    cap.release()
    if not raw_frames:
        raise RuntimeError(f"Zero frames decoded from {src_path} [{start_s}..{end_s}]")

    # Map smoothly across needed_frames (slow-motion stretch if needed_frames > len(raw_frames) so action stays continuous, never jarring jump-loop!)
    out = []
    n_src = len(raw_frames)
    for i in range(needed_frames):
        idx = min(n_src - 1, int((i / max(1, needed_frames - 1)) * (n_src - 1)))
        out.append(raw_frames[idx])
    return out


def render_episode(ep_num: int, chapters: list[dict], timing_info: dict, graph_db: dict, out_mp4: Path, out_poster: Path) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    master_wav = Path(timing_info["master_wav"])
    ch_timings = timing_info["chapters"]
    total_frames = timing_info["total_frames_30fps"]

    force_kf = ",".join(f"{t['start_s']:.4f}" for t in ch_timings)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-preset", "fast", "-crf", "17",
        "-bf", "0", "-g", "30", "-keyint_min", "15",
        "-force_key_frames", force_kf,
        "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]

    print(f"\n==> Rendering Episode {ep_num} ({total_frames} frames = {total_frames/FPS:.1f}s) -> {out_mp4.name}")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    global_f = 0
    poster_saved = False

    try:
        for ch, t_info in zip(chapters, ch_timings):
            ch_frames = t_info["frames"]
            vplan = ch["visual_plan"]
            # Allocate exact frame counts across sub-scenes summing to ch_frames
            alloc = []
            rem = ch_frames
            for si, sc in enumerate(vplan):
                if si == len(vplan) - 1:
                    nf = rem
                else:
                    nf = max(30, int(round(ch_frames * sc["share"])))
                    rem -= nf
                alloc.append((sc, nf))

            print(f"  [EP{ep_num} CH{ch['idx']:02d}] {ch_frames}f ({t_info['duration_s']:.1f}s) | {ch['title']}")
            for sc, nf in alloc:
                kind = sc["kind"]
                if kind == "clip":
                    src_p = ROOT / sc["src"]
                    c_frames = read_clip_frames(src_p, sc["start_s"], sc["end_s"], nf)
                    ov_rgba = build_clip_frame_overlay(ep_num, ch, sc["caption"], sc["sub"])
                    alpha = (ov_rgba[:, :, 3:4].astype(np.float32)) / 255.0
                    ov_bgr = ov_rgba[:, :, [2, 1, 0]].astype(np.float32)
                    for i, cf in enumerate(c_frames):
                        comp = (cf.astype(np.float32) * (1.0 - alpha) + ov_bgr * alpha).astype(np.uint8)
                        # Global progress bar along very bottom 4px
                        prog_w = int(W * (global_f / max(1, total_frames)))
                        comp[H - 5 : H, :prog_w] = (248, 189, 56) if ep_num == 1 else (247, 85, 168)
                        proc.stdin.write(comp.tobytes())
                        global_f += 1
                else:
                    if kind == "hero_architecture":
                        base_bgr, meta = build_hero_architecture_scene(ep_num, ch, sc["team"], graph_db)
                    elif kind == "cypher_board":
                        base_bgr, meta = build_cypher_board_scene(ep_num, ch, sc["query_id"])
                    elif kind == "centrality_explainer":
                        base_bgr, meta = build_centrality_explainer_scene(ep_num, ch)
                    elif kind == "community_explainer":
                        base_bgr, meta = build_community_explainer_scene(ep_num, ch)
                    elif kind == "bridge_comparison_board":
                        base_bgr, meta = build_bridge_comparison_scene(ep_num, ch)
                    elif kind == "team_graph":
                        base_bgr, meta = build_team_graph_scene(ep_num, ch, sc["team"], graph_db, sc.get("disrupt_top", False))
                    elif kind == "height_matchup_board":
                        base_bgr, meta = build_height_matchup_scene(ep_num, ch, sc["mode"])
                    elif kind == "court_diagram":
                        base_bgr, meta = build_court_diagram_base(ep_num, ch, sc["play_id"])
                    elif kind == "episode_recap":
                        base_bgr, meta = build_episode_recap_scene(ep_num, ch)
                    else:
                        raise ValueError(f"Unknown scene kind: {kind}")

                    for i in range(nf):
                        frm = animate_board_frame(base_bgr, meta, kind, i, nf)
                        # Subtle cross-fade in first 8 frames of sub-scene
                        if i < 8:
                            fade = (i + 1) / 8.0
                            frm = (frm.astype(np.float32) * (0.35 + 0.65 * fade)).astype(np.uint8)
                        prog_w = int(W * (global_f / max(1, total_frames)))
                        frm[H - 5 : H, :prog_w] = (248, 189, 56) if ep_num == 1 else (247, 85, 168)
                        if not poster_saved and ch["idx"] == 4 and i == 25:
                            cv2.imwrite(str(out_poster), frm, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
                            poster_saved = True
                        proc.stdin.write(frm.tobytes())
                        global_f += 1
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg exited with code {rc} for Episode {ep_num}")
    finally:
        if proc.poll() is None:
            proc.kill()

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"==> SAVED {out_mp4.name}: {size_mb:.1f} MB ({total_frames/FPS/60.0:.2f} min)")


def main() -> None:
    graph_db = json.load(open(ROOT / "data" / "d1_graph_lab" / "d1_graph_intelligence.json", encoding="utf-8"))
    timings = json.load(open(ROOT / "data" / "d1_graph_lab" / "audio_timings.json", encoding="utf-8"))
    out_dir = ROOT / "majestic_oct2026" / "d1_graph_series"

    render_episode(
        1,
        spec.EPISODE_1_CHAPTERS,
        timings["ep1"],
        graph_db,
        out_dir / "court_graphs_ep1_centrality_1080p.mp4",
        out_dir / "court_graphs_ep1_poster.jpg",
    )
    render_episode(
        2,
        spec.EPISODE_2_CHAPTERS,
        timings["ep2"],
        graph_db,
        out_dir / "court_graphs_ep2_communities_1080p.mp4",
        out_dir / "court_graphs_ep2_poster.jpg",
    )


if __name__ == "__main__":
    main()

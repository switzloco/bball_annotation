"""
build_cu_lifetime_roster.py — Entity Resolution & All-Time Franchise Lifetime Stats Engine
for Campbell United (and Spring 2025 'Campbell Divided') across all 13 MajesticStats seasons
(Summer 2024 through Holiday 2026 — 96 finished games, 59-37 all-time record).

Strictly enforces:
1. Anti-Sycophancy & Principal-Agent Separation Rules (D1–D5):
   - Deterministic ordering strictly by `(gp DESC, pts DESC, display_name ASC)`.
   - Symmetric exposure disclosure (`close_grinder_gp`, `blowout_gp`, `wins_in_gp`, `losses_in_gp`).
   - Objective, symmetric basketball role & kit descriptions; zero personal fallbacks or flattery.
   - Real player names (`Adam Fecteau`, `Matt Mocherman`, `Evan Kovarik`, etc.), never math set notation.
2. Majestic Stats Skepticism & Film-First Ground Truth Rule:
   - Never computes fake career `FG%` / `3PT%` / `FT%` across the 94 `MAKES_ONLY` games (`FGM == FGA`).
   - Reports `2PM`, `3PM`, `FTM`, `PTS/FGM`, and `three_point_rate_of_fgm` across all 96 career games,
     while isolating `tracked_shot_regime_stats` strictly to `PARTIAL_FG` games (`Holiday '26` G3 & G4)
     with `majestic_hygiene.sanitize_majestic_game` fat-finger deduplication and team-level
     Possession-Imputed True `FG%` / `eFG%` context.
   - Gates turnover per-game claims strictly on `tov_tracking_reliable` (`combined_logged_tov >= 10`).
   - Computes 2-man assist->scorer synergy strictly on the 29 chronological PBP games (24 live iPad
     `statlog` games + 5 RecLeague wall-clock PBP games), avoiding bulk-imported `0:00` paper-order artifacts.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import majestic_hygiene

PT_TZ = ZoneInfo("America/Los_Angeles")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SEASON_TIDS = [
    (1, "Summer 2024", "Summer '24", 291),
    (2, "Fall 2024", "Fall '24", 559),
    (3, "Holiday 2024", "Holiday '24", 532),
    (4, "Winter 2025", "Winter '25", 510),
    (5, "Spring 2025", "Spring '25", 478),
    (6, "Summer 2025", "Summer '25", 442),
    (7, "Fall 2025", "Fall '25", 409),
    (8, "Holiday 2025", "Holiday '25", 375),
    (9, "Winter 2026", "Winter '26", 13),
    (10, "Spring 2026", "Spring '26", 58),
    (11, "Summer 2026", "Summer '26", 1539),
    (12, "Fall 2026", "Fall '26", 1767),
    (13, "Holiday 2026", "Holiday '26", 2348),
]

CHAMPIONSHIP_SEASONS = {
    532: {
        "won_championship": True,
        "championship_game_id": 1591,
        "label": "Holiday 2024 Red East Champions (7-1)",
        "season": "Holiday 2024",
        "season_short": "Holiday '24",
        "division": "Red East",
        "finals_opponent": "GTBB",
        "finals_score_str": "W 72-61",
    },
    442: {
        "won_championship": True,
        "championship_game_id": 1353,
        "label": "Summer 2025 Maroon Champions (6-3, 6-Game Win Streak)",
        "season": "Summer 2025",
        "season_short": "Summer '25",
        "division": "Maroon",
        "finals_opponent": "Treez",
        "finals_score_str": "W 76-53",
    },
    1767: {
        "won_championship": True,
        "championship_game_id": 5211,
        "label": "Fall 2026 D3 Champions (W 76-66 vs Mustangs)",
        "season": "Fall 2026",
        "season_short": "Fall '26",
        "division": "D3",
        "finals_opponent": "Mustangs",
        "finals_score_str": "W 76-66",
    },
}

FINALS_GAME_IDS = {1591, 1353, 121, 5211}
CHAMPIONSHIP_WIN_GAME_IDS = {1591, 1353, 5211}

# Verified snapshot of Official Majestic API probe (`mh.majesticstats.com/api/games/standings` & `/api/stats/leaders`):
# Note: `/api/awards` and `/api/champions` return HTTP 404 (Majestic stores zero subjective MVP/All-League awards).
OFFICIAL_MAJESTIC_STANDINGS_BY_TID = {
    291: {"division": "Sunday East", "rank": 2, "teams_in_division": 6},
    559: {"division": "Red", "rank": 3, "teams_in_division": 7},
    532: {"division": "Red East", "rank": 1, "teams_in_division": 5},
    510: {"division": "Black", "rank": 1, "teams_in_division": 6},
    478: {"division": "Maroon", "rank": 7, "teams_in_division": 7},
    442: {"division": "Maroon", "rank": 2, "teams_in_division": 12},
    409: {"division": "Black", "rank": 2, "teams_in_division": 8},
    375: {"division": "Black", "rank": 6, "teams_in_division": 6},
    13: {"division": "Maroon", "rank": 3, "teams_in_division": 8},
    58: {"division": "Blue", "rank": 5, "teams_in_division": 6},
    1539: {"division": "D3", "rank": 1, "teams_in_division": 6},
    1767: {"division": "D3", "rank": 3, "teams_in_division": 6},
    2348: {"division": "D2", "rank": 2, "teams_in_division": 6, "in_progress": True},
}

OFFICIAL_MAJESTIC_DIVISION_TITLES = {
    "Christian Raslowsky": [
        {"season": "Summer 2025", "season_short": "Summer '25", "division": "Maroon", "stat": "RPG", "val": 10.8, "gp": 5},
        {"season": "Winter 2026", "season_short": "Winter '26", "division": "Maroon", "stat": "APG", "val": 5.7, "gp": 7},
        {"season": "Spring 2026", "season_short": "Spring '26", "division": "Blue", "stat": "APG", "val": 2.8, "gp": 4},
        {"season": "Fall 2026", "season_short": "Fall '26", "division": "D3", "stat": "APG", "val": 4.0, "gp": 4},
    ],
    "Adam Fecteau": [
        {"season": "Fall 2025", "season_short": "Fall '25", "division": "Black", "stat": "BPG", "val": 1.7, "gp": 6},
    ],
}

EXISTING_GOLD_SLUGS = {
    1093: "2025-11-09_CU_vs_Crew7",
    99: "2026-02-08_CU_vs_Eagles",
    59: "2026-02-15_CU_vs_PimpsDown",
    120: "2026-03-01_CU_vs_Treez_Playoffs",
    121: "2026-03-01_CU_vs_LattoTalent_Champ",
    5211: "2026-10-04_CU_vs_Mustangs_Champ",
    5505: "2026-10-18_CU_vs_HalalHoopers_G1",
    5893: "2026-10-25_CU_vs_TMT_G2",
    5858: "2026-11-01_CU_vs_Misfits2_G3",
    5803: "2026-11-08_CU_vs_Ricecookers_G4",
    1487: "2025-03-16_CU_vs_OutOfShape",
    1137: "2025-08-17_CU_vs_OutOfShape",
}

RECLEAGUE_WALLCLOCK_GAMES = {
    "2025-11-09_CU_vs_Crew7_recleague.json": ("Holiday 2025", 375, 1093),
    "2026-02-08_CU_vs_Eagles_recleague.json": ("Winter 2026", 13, 99),
    "2026-03-01_CU_vs_Treez_Playoffs_recleague.json": ("Winter 2026", 13, 120),
    "2026-03-01_CU_vs_LattoTalent_Champ_recleague.json": ("Winter 2026", 13, 121),
    "2026-02-15_CU_vs_PimpsDown_recleague.json": ("Winter 2026", 13, 59),
}

# Canonical player metadata: neutral, symmetric, objective basketball descriptions (Rules D2, D4, D5)
CANONICAL_PLAYER_META = {
    "Adam Fecteau": {
        "player_id": "cu_4_adam",
        "primary_jersey": "4",
        "roster_tier": "full_time_core",
        "role": "Wing Scorer / Rim Protector",
        "crew_key": "#4 Adam Fecteau",
        "permanent_traits": "Athletic wing/forward, pull-up 3PT shooter, transition slasher & weak-side shot blocker",
        "biometric_anchors": {
            "hair_and_face": "Medium brown hair and beard, lean athletic wing build",
            "height_build": "6'3\" wing/forward",
            "footwear_and_gear": "Campbell United #4 jersey (wore spare #9 in Summer '26 G3906), white left-leg compression sleeve, white shoes",
            "court_signature": "Transition pull-up 3-pointers, right-wing jumpers, weak-side blocks & above-the-rim finishes",
        },
        "film_verified_note": "1080p-verified 10'4.5\" above-the-rim dunk attempt vs Treez & 9'8.5\" buzzer finish vs Misfits 2",
    },
    "Matt Mocherman": {
        "player_id": "cu_22_matt",
        "primary_jersey": "22",
        "roster_tier": "full_time_core",
        "role": "Forward-Center / Rebounder",
        "crew_key": "#22 Matt Mocherman",
        "permanent_traits": "Physical interior forward/center, all-time top-2 franchise rebounder, reliable paint finisher & stretch spacer",
        "biometric_anchors": {
            "hair_and_face": "Short hair, sturdy interior forward build",
            "height_build": "6'3\"–6'4\" forward/center",
            "footwear_and_gear": "Campbell United Red #22 jersey, dark athletic shorts",
            "court_signature": "Defensive glass control, physical box-outs, pick-and-pop/roll finishes",
        },
        "film_verified_note": None,
    },
    "George": {
        "player_id": "cu_24_george",
        "primary_jersey": "24",
        "roster_tier": "full_time_core",
        "role": "Power Forward / Screen Anchor",
        "crew_key": "#24 George",
        "permanent_traits": "Tall interior forward, wears black right knee sleeve/brace, physical screen-setter & paint finisher",
        "biometric_anchors": {
            "hair_and_face": "Short dark hair, tall broad-shouldered forward",
            "height_build": "6'4\" power forward / center",
            "footwear_and_gear": "Campbell United Red #24 jersey, black right knee sleeve/brace, maroon/red basketball shoes",
            "court_signature": "High ball-screens, paint floaters/hooks, offensive glass battles",
        },
        "film_verified_note": None,
    },
    "Evan Kovarik": {
        "player_id": "cu_31_evan",
        "primary_jersey": "31",
        "roster_tier": "full_time_core",
        "role": "Guard-Forward / Primary Handler",
        "crew_key": "#31 Evan Kovarik",
        "permanent_traits": "Primary ball-handler & transition facilitator, two-level scorer & perimeter rebounder, wears bright orange shoes",
        "biometric_anchors": {
            "hair_and_face": "Reddish-blonde / light-brown hair with beard",
            "height_build": "6'2\" athletic guard/forward",
            "footwear_and_gear": "Campbell United Red #31 jersey, bright orange basketball shoes, black Nike shorts with white swoosh",
            "court_signature": "High-pace transition pushes, drive-and-kick creation, active perimeter rebounds",
        },
        "film_verified_note": None,
    },
    "Nick Switzer": {
        "player_id": "cu_7_nick",
        "primary_jersey": "7",
        "roster_tier": "full_time_core",
        "role": "Wing Spacer / Secondary Passer",
        "crew_key": "#7 Nick Switzer",
        "permanent_traits": "Perimeter catch-and-shoot 3PT spacer & secondary ball-mover, blonde/reddish-brown hair tied in top-knot/bun",
        "biometric_anchors": {
            "hair_and_face": "Blonde / reddish-brown hair tied in top-knot / man-bun, beard",
            "height_build": "6'1\" wing/guard",
            "footwear_and_gear": "Campbell United Red #7 jersey, dark shorts, white crew socks, dark basketball shoes",
            "court_signature": "Wing & corner catch-and-shoot 3-pointers, transition entry passes",
        },
        "film_verified_note": "~6/13 3PT on film vs. 6/8 box in Holiday '26 G3",
    },
    "Christian Raslowsky": {
        "player_id": "cu_44_christian",
        "primary_jersey": "44",
        "roster_tier": "full_time_core",
        "role": "Two-Way Point Forward",
        "crew_key": "#44 Christian Raslowsky",
        "permanent_traits": "High-volume two-way point forward, franchise all-time leader in points, rebounds & assists, wears blue knee sleeves",
        "biometric_anchors": {
            "hair_and_face": "Short light-brown/blonde hair, athletic forward/guard build",
            "height_build": "6'1\"–6'2\" two-way guard/forward",
            "footwear_and_gear": "Campbell United Red #44 jersey (wore spare #3 twice in Fall '25), black shorts, blue knee sleeves",
            "court_signature": "Double-double rebounding, coast-to-coast drives, interior & perimeter playmaking",
        },
        "film_verified_note": "Regulation-tying 3PT at buzzer in Holiday '26 G4 OT win",
    },
    "Corey Randolph": {
        "player_id": "cu_12_corey",
        "primary_jersey": "12",
        "roster_tier": "full_time_core",
        "role": "Two-Way Guard / Wing",
        "crew_key": "#12 Corey Randolph",
        "permanent_traits": "Veteran two-way guard/wing, perimeter 3PT shooter, ball-handler & passing-lane defender",
        "biometric_anchors": {
            "hair_and_face": "Athletic guard/wing build",
            "height_build": "6'0\"–6'1\" guard/wing",
            "footwear_and_gear": "Campbell United Red #12 jersey, dark athletic shorts",
            "court_signature": "Spot-up & pull-up 3-pointers, secondary ball-handling, perimeter steals",
        },
        "film_verified_note": None,
    },
    "Shane Hoffman": {
        "player_id": "cu_20_shane",
        "primary_jersey": "20",
        "roster_tier": "full_time_core",
        "role": "Forward-Wing / Floor Spacer",
        "crew_key": "#20 Shane Hoffman",
        "permanent_traits": "Strong forward/wing, perimeter 3PT floor spacer, middle-lane cutter & post finisher",
        "biometric_anchors": {
            "hair_and_face": "Short brown hair with trimmed beard",
            "height_build": "6'2\" strong athletic forward/wing",
            "footwear_and_gear": "Campbell United Red #20 jersey, dark athletic shorts, black crew socks",
            "court_signature": "Corner/wing catch-and-shoot 3-pointers, middle lane cuts, bank-shot runners",
        },
        "film_verified_note": "3/11 3PT on film vs. 3/12 box; hit OT winner in Holiday '26 G4",
    },
    "Eugene Kim": {
        "player_id": "cu_8_eugene",
        "primary_jersey": "8",
        "roster_tier": "franchise_alumni",
        "role": "Combo Guard / Volume 3PT Scorer",
        "crew_key": "#8 Eugene Kim",
        "permanent_traits": "High-volume pull-up & catch-and-shoot 3PT guard (franchise single-game record 10x 3PM) and primary creator",
        "biometric_anchors": {
            "hair_and_face": "Short dark hair, quick guard build",
            "height_build": "5'11\"–6'0\" combo guard",
            "footwear_and_gear": "Wore #99 (Holiday '24), #8 (Winter '25–Fall '25, Spring '26), and #1 (Winter '26)",
            "court_signature": "Deep pull-up & transition 3-pointers, high-tempo pick-and-roll creation",
        },
        "film_verified_note": None,
    },
    "Jeff Dunnam": {
        "player_id": "cu_11_jeff",
        "primary_jersey": "11",
        "roster_tier": "franchise_alumni",
        "role": "Wing Spacer / Veteran Guard",
        "crew_key": "#11 Jeff Dunnam",
        "permanent_traits": "9-season Campbell United original (#11), perimeter 3PT shooter & steady ball-mover",
        "biometric_anchors": {
            "hair_and_face": "Guard/wing build",
            "height_build": "6'0\"–6'1\" guard/wing",
            "footwear_and_gear": "Campbell United #11 jersey across 9 active seasons (Summer '24–Spring '26)",
            "court_signature": "Catch-and-shoot 3-pointers, low-mistake team defense & ball movement",
        },
        "film_verified_note": None,
    },
    "Wes": {
        "player_id": "cu_30_wes",
        "primary_jersey": "30",
        "roster_tier": "franchise_alumni",
        "role": "Point Guard / Facilitator",
        "crew_key": "#30 Wes",
        "permanent_traits": "8-season Campbell United guard (#8 in 2024, #30 in 2025–2026), steady playmaker & perimeter shooter",
        "biometric_anchors": {
            "hair_and_face": "Compact quick guard build",
            "height_build": "5'10\"–6'0\" guard",
            "footwear_and_gear": "Campbell United #30 jersey (wore #8 in Fall '24 & Holiday '24)",
            "court_signature": "Half-court ball distribution, high assist-to-scoring ratio, spot-up 3s",
        },
        "film_verified_note": None,
    },
    "Chris": {
        "player_id": "cu_16_chris",
        "primary_jersey": "16",
        "roster_tier": "full_time_core",
        "role": "Center-Forward / Interior Anchor",
        "crew_key": "#16 Chris",
        "permanent_traits": "Tall bearded forward/center, physical screen-setter, high-rate rebounder & interior wall with pick-and-pop range",
        "biometric_anchors": {
            "hair_and_face": "Dark hair with full dark beard",
            "height_build": "6'4\" strong interior forward/center",
            "footwear_and_gear": "Campbell United Red #16 jersey, grey athletic shorts, black crew socks, white shoes",
            "court_signature": "Vertical rim protection, defensive & offensive glass control, high-post cutter feeds",
        },
        "film_verified_note": None,
    },
    "Aaron": {
        "player_id": "cu_9_aaron",
        "primary_jersey": "9",
        "roster_tier": "full_time_core",
        "role": "Two-Way Slashing Wing",
        "crew_key": "#9 Aaron",
        "permanent_traits": "Two-way slashing wing/guard, baseline reverse finisher, paint cutter & transition scorer",
        "biometric_anchors": {
            "hair_and_face": "Short dark hair, athletic guard/wing build",
            "height_build": "6'0\" slashing wing/guard",
            "footwear_and_gear": "Campbell United Red #9 jersey, black shorts, black basketball shoes",
            "court_signature": "Left-baseline drives, reverse layups, transition leak-out finishes",
        },
        "film_verified_note": None,
    },
    "Jaylen Scott": {
        "player_id": "cu_8_jaylen",
        "primary_jersey": "8",
        "roster_tier": "franchise_alumni",
        "role": "Scoring Guard / Wing",
        "crew_key": "#8 Jaylen Scott",
        "permanent_traits": "Inaugural Summer '24 & Fall '24 scoring guard/wing (#8 / #7), 3PT shooter & slasher",
        "biometric_anchors": {
            "hair_and_face": "Athletic guard/wing",
            "height_build": "6'0\"–6'2\" guard/wing",
            "footwear_and_gear": "Campbell United #8 (Summer '24) & #7 (Fall '24 G1606)",
            "court_signature": "Perimeter 3-point shooting & transition scoring",
        },
        "film_verified_note": None,
    },
    "Wyatt S": {
        "player_id": "cu_5_wyatt",
        "primary_jersey": "5",
        "roster_tier": "franchise_alumni",
        "role": "Scoring Wing / Forward",
        "crew_key": "#5 Wyatt S",
        "permanent_traits": "All-around wing/forward scorer & rebounder (led Spring '25 Campbell Divided with 18.0 PPG; returned in Spring '26)",
        "biometric_anchors": {
            "hair_and_face": "Athletic wing/forward",
            "height_build": "6'2\"–6'3\" wing/forward",
            "footwear_and_gear": "Wore #5 (Spring '25 Campbell Divided) & spare #11 (Spring '26 G1918)",
            "court_signature": "Three-level scoring, rebounding & secondary playmaking",
        },
        "film_verified_note": None,
    },
    "Brian Chun": {
        "player_id": "cu_24_brian_chun",
        "primary_jersey": "24",
        "roster_tier": "franchise_alumni",
        "role": "Forward / Rebounder",
        "crew_key": "#24 Brian Chun",
        "permanent_traits": "Inaugural Summer '24 interior forward (#24), strong rebounder (8.0 RPG across 4 GP) & paint scorer",
        "biometric_anchors": {
            "hair_and_face": "Forward build",
            "height_build": "6'2\"–6'3\" forward",
            "footwear_and_gear": "Campbell United #24 jersey (Summer 2024)",
            "court_signature": "Interior rebounding & paint finishes",
        },
        "film_verified_note": None,
    },
    "Nic": {
        "player_id": "cu_9_nic",
        "primary_jersey": "9",
        "roster_tier": "franchise_alumni",
        "role": "Wing / Spacer",
        "crew_key": "#9 Nic",
        "permanent_traits": "Spring '26 rostered wing (#9), perimeter 3PT shooter across 4 games",
        "biometric_anchors": {
            "hair_and_face": "Guard/wing build",
            "height_build": "6'0\"–6'1\" wing",
            "footwear_and_gear": "Campbell United #9 jersey (Spring 2026)",
            "court_signature": "Catch-and-shoot 3-pointers & wing spacing",
        },
        "film_verified_note": None,
    },
    "Noah": {
        "player_id": "cu_23_noah",
        "primary_jersey": "23",
        "roster_tier": "franchise_alumni",
        "role": "Forward / Glass Cleaner",
        "crew_key": "#23 Noah",
        "permanent_traits": "2-season alumni forward (#23 in Summer '25 & Fall '25), holds Campbell United single-game record with 20 REB",
        "biometric_anchors": {
            "hair_and_face": "Tall athletic forward",
            "height_build": "6'3\"–6'4\" forward",
            "footwear_and_gear": "Campbell United #23 jersey (Summer '25 & Fall '25)",
            "court_signature": "Dominant rebounding (12.7 RPG) & stretch 3-point shooting",
        },
        "film_verified_note": None,
    },
    "Paul": {
        "player_id": "cu_14_paul",
        "primary_jersey": "14",
        "roster_tier": "franchise_alumni",
        "role": "Guard / Facilitator",
        "crew_key": "#14 Paul",
        "permanent_traits": "Holiday '24 Championship-season guard/wing (#4 / #14), high-assist ball-mover (3.0 APG in 3 GP)",
        "biometric_anchors": {
            "hair_and_face": "Guard/wing build",
            "height_build": "6'0\" guard/wing",
            "footwear_and_gear": "Wore #4 in Holiday '24 & rostered as #14 in Winter/Spring '25",
            "court_signature": "Unselfish passing & rebounding",
        },
        "film_verified_note": None,
    },
    "Lamar": {
        "player_id": "cu_14_lamar",
        "primary_jersey": "14",
        "roster_tier": "franchise_alumni",
        "role": "Forward / Defender",
        "crew_key": "#14 Lamar",
        "permanent_traits": "Spring '26 rostered forward/wing (#14), interior rebounder & defender across 3 games",
        "biometric_anchors": {
            "hair_and_face": "Athletic wing/forward",
            "height_build": "6'1\"–6'2\" wing/forward",
            "footwear_and_gear": "Campbell United #14 jersey (Spring 2026)",
            "court_signature": "Defensive rebounding & paint effort",
        },
        "film_verified_note": None,
    },
    "Josh": {
        "player_id": "cu_1_josh",
        "primary_jersey": "1",
        "roster_tier": "franchise_alumni",
        "role": "Scoring Guard / Wing",
        "crew_key": "#1 Josh (CU Alumni)",
        "permanent_traits": "3-season rostered alumni (#1 in Holiday '25–Spring '26), averaged 13.5 PPG across 2 Holiday '25 appearances",
        "biometric_anchors": {
            "hair_and_face": "Guard/wing build",
            "height_build": "6'1\" guard/wing",
            "footwear_and_gear": "Campbell United #1 jersey",
            "court_signature": "Perimeter 3-point shooting & rebounding",
        },
        "film_verified_note": None,
    },
    "Hursh": {
        "player_id": "cu_11_hursh",
        "primary_jersey": "11",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Guard/Wing",
        "crew_key": "#11 Hursh",
        "permanent_traits": "Summer '26 Week 2 guest call-up (#11), posted 10 PTS, 8 REB, 5 AST in 68-67 win vs Selfless",
        "biometric_anchors": {"footwear_and_gear": "Campbell United spare #11 jersey (Summer '26 G3897)"},
        "film_verified_note": None,
    },
    "David": {
        "player_id": "cu_12_david",
        "primary_jersey": "12",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Wing",
        "crew_key": "#12 David",
        "permanent_traits": "Summer '26 Week 4 guest call-up (#12), scored 7 PTS with 3 REB in 74-61 win vs Cone Work",
        "biometric_anchors": {"footwear_and_gear": "Campbell United spare #12 jersey (Summer '26 G3943)"},
        "film_verified_note": None,
    },
    "Laquavious": {
        "player_id": "cu_2_laquavious",
        "primary_jersey": "2",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Guard",
        "crew_key": "#2 Laquavious",
        "permanent_traits": "Summer '25 Championship-season call-up (#2), posted 7 PTS, 5 REB, 3 AST in G1266 vs Cone Work",
        "biometric_anchors": {"footwear_and_gear": "Campbell United #2 jersey (Summer '25 G1266)"},
        "film_verified_note": None,
    },
    "Josue": {
        "player_id": "cu_1_josue",
        "primary_jersey": "1",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Guard",
        "crew_key": "#1 Josue",
        "permanent_traits": "Summer '25 Championship-season call-up (#1), posted 5 PTS, 5 REB, 4 STL in G1266 vs Cone Work",
        "biometric_anchors": {"footwear_and_gear": "Campbell United #1 jersey (Summer '25 G1266)"},
        "film_verified_note": None,
    },
    "Yash": {
        "player_id": "cu_0_yash",
        "primary_jersey": "0",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Guard",
        "crew_key": "#0 Yash",
        "permanent_traits": "Summer '26 Week 2 guest call-up (#0), contributed 2 PTS, 4 REB, 1 AST in 68-67 win vs Selfless",
        "biometric_anchors": {"footwear_and_gear": "Campbell United #0 jersey (Summer '26 G3897)"},
        "film_verified_note": None,
    },
    "Geoff": {
        "player_id": "cu_0_geoff",
        "primary_jersey": "0",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Guard",
        "crew_key": "#0 Geoff",
        "permanent_traits": "Summer '25 Championship-season call-up (#0), logged 2 REB, 2 AST, 2 STL in G1266 vs Cone Work",
        "biometric_anchors": {"footwear_and_gear": "Campbell United #0 jersey (Summer '25 G1266)"},
        "film_verified_note": None,
    },
    "Mohammed": {
        "player_id": "cu_2_mohammed",
        "primary_jersey": "2",
        "roster_tier": "guest_callup",
        "role": "Guest Call-Up Wing",
        "crew_key": "#2 Mohammed (CU Call-Up)",
        "permanent_traits": "Spring '26 Week 4 guest call-up (#2), logged 7.4 MIN and 2 REB in G1893 vs Misfits",
        "biometric_anchors": {"footwear_and_gear": "#2 jersey (Spring '26 G1893 temp sub)"},
        "film_verified_note": None,
    },
}

TIER_LABELS = {
    "full_time_core": "Full-Time & Active Core",
    "franchise_alumni": "Multi-Season & Franchise Alumni",
    "guest_callup": "Guest / 1-Season Call-Up",
}


def fetch_majestic_json(api_path):
    url = "https://mh.majesticstats.com" + api_path
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def find_existing_cache_dirs():
    candidates = [
        os.path.join(BASE_DIR, "data", "cu_raw_seasons"),
    ]
    # Check sibling archivist worktree or local scratch cache if running before branch merge
    parent_wt = os.path.dirname(BASE_DIR)
    if os.path.isdir(parent_wt):
        for name in sorted(os.listdir(parent_wt)):
            if name.startswith("swarm-archivist"):
                candidates.append(os.path.join(parent_wt, name, "data", "cu_raw_seasons"))
    local_app = os.environ.get("USERPROFILE", "")
    if local_app:
        brain_root = os.path.join(local_app, ".gemini", "antigravity", "brain")
        if os.path.isdir(brain_root):
            for cid in os.listdir(brain_root):
                sc = os.path.join(brain_root, cid, "scratch", "cu_api_cache")
                if os.path.isdir(sc):
                    candidates.append(sc)
    return [c for c in candidates if os.path.isdir(c)]


def load_team_and_games():
    cache_dirs = find_existing_cache_dirs()
    fallback_cache = os.path.join(BASE_DIR, ".cache_cu_roster_tmp")

    # Load archivist catalog slugs if present
    catalog_slugs = dict(EXISTING_GOLD_SLUGS)
    catalog_paths = [os.path.join(BASE_DIR, "data", "cu_games_catalog.json")]
    parent_wt = os.path.dirname(BASE_DIR)
    if os.path.isdir(parent_wt):
        for name in sorted(os.listdir(parent_wt)):
            if name.startswith("swarm-archivist"):
                catalog_paths.append(os.path.join(parent_wt, name, "data", "cu_games_catalog.json"))
    for cp in catalog_paths:
        if os.path.exists(cp):
            with open(cp, "r", encoding="utf-8") as f:
                cat = json.load(f)
            for g in cat.get("games", []):
                if g.get("game_id") and g.get("slug"):
                    catalog_slugs[int(g["game_id"])] = g["slug"]
            break

    def read_or_fetch_team(tid):
        for cd in cache_dirs:
            p = os.path.join(cd, "teams", f"tid_{tid}.json")
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
        os.makedirs(os.path.join(fallback_cache, "teams"), exist_ok=True)
        fp = os.path.join(fallback_cache, "teams", f"tid_{tid}.json")
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                return json.load(f)
        d = fetch_majestic_json(f"/api/teams/{tid}?bootstrap=1")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        return d

    def read_or_fetch_game(gid):
        for cd in cache_dirs:
            p = os.path.join(cd, "games", f"game_{gid}.json")
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
        os.makedirs(os.path.join(fallback_cache, "games"), exist_ok=True)
        fp = os.path.join(fallback_cache, "games", f"game_{gid}.json")
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                return json.load(f)
        d = fetch_majestic_json(f"/api/games/{gid}/full")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        return d

    seasons_loaded = []
    for s_idx, s_name, s_short, tid in SEASON_TIDS:
        td = read_or_fetch_team(tid)
        fin_games = []
        upcoming_games = []
        for g in td.get("games", []):
            hs, aws = g.get("home_score"), g.get("away_score")
            is_fin = (g.get("status") == "final") or (
                hs is not None and aws is not None and (int(hs or 0) + int(aws or 0)) > 0
            )
            if is_fin:
                gd = read_or_fetch_game(int(g["id"]))
                fin_games.append((g, gd))
            else:
                upcoming_games.append(g)
        fin_games.sort(key=lambda pair: pair[1].get("game", {}).get("scheduled_at") or "")
        seasons_loaded.append({
            "season_idx": s_idx,
            "season": s_name,
            "season_short": s_short,
            "tid": tid,
            "team_data": td,
            "finished_games": fin_games,
            "upcoming_games": upcoming_games,
        })

    return seasons_loaded, catalog_slugs


def resolve_canonical_entity(tid, pid, raw_name, raw_jersey):
    """
    Resolves raw Majestic `(tid, pid, name, jersey)` to canonical Campbell United identity
    or `INACTIVE::<name>` for 0-GP placeholder rows.
    """
    nm = (raw_name or "").strip()
    m = re.match(r"^#(\d+)\s+(.*)$", nm)
    if m:
        if not raw_jersey:
            raw_jersey = m.group(1)
        nm = m.group(2).strip()

    j_str = str(raw_jersey or "").strip()

    if nm.startswith("Unknown Player"):
        return f"INACTIVE::{nm}"
    if nm == "James":
        return "INACTIVE::James (#19)"
    if nm in ("Matt Mocherman", "Matt Moocherman"):
        return "Matt Mocherman"
    if nm == "Adam Fecteau" or (nm == "Adam" and j_str == "9" and tid in (1539, 1767)):
        return "Adam Fecteau"
    if nm == "Christian Raslowsky" or (nm == "Christian" and j_str == "3" and tid == 409):
        return "Christian Raslowsky"
    if nm in ("Eugene", "Eugene Kim"):
        return "Eugene Kim"
    if nm in ("Jeff Dunnam", "Jeff"):
        return "Jeff Dunnam"
    if nm in ("Brian Chun", "Brian") and tid == 291:
        return "Brian Chun"
    if nm in ("Jaylen Scott", "Jalen"):
        return "Jaylen Scott"
    if nm in ("Wyatt S", "Wyatt"):
        return "Wyatt S"
    if nm == "Wes":
        return "Wes"
    return nm


def compute_game_slug(gid, tid, dt_pt, opp_name, catalog_slugs):
    if gid in catalog_slugs:
        return catalog_slugs[gid]
    prefix = "CD" if tid == 478 else "CU"
    opp_clean = re.sub(r"[^A-Za-z0-9]+", "", opp_name or "Opponent")
    return f"{dt_pt}_{prefix}_vs_{opp_clean}"


def compute_ppr(pts, reb, ast, stl, blk, tov, pf, chg=0):
    return round(pts + 1.2 * reb + 1.5 * ast + 2.0 * stl + 2.0 * blk + 2.5 * chg - 1.0 * tov - 0.5 * pf, 1)


def compute_game_score(pts, fgm, clean_fga, ftm, fta, reb, ast, stl, blk, pf, tov, is_partial_fg=False, tov_reliable=False):
    """
    Hollinger Game Score adapted for Majestic's two shot-tracking regimes:
    - Regime A (`is_partial_fg == True`): exact shot-attempt Hollinger Game Score
      `pts + 0.4*fgm - 0.7*clean_fga - 0.4*max(0, fta - ftm) + 0.7*reb + 0.7*ast + stl + 0.7*blk - 0.4*pf - tov_rel`
    - Regimes B/C/D (`MAKES_ONLY`): `pts + 0.7*reb + 0.7*ast + stl + 0.7*blk - 0.4*pf - tov_rel`
      (avoids applying fake `0.4*fgm - 0.7*fgm = -0.3*fgm` penalty where `FGA == FGM`).
    Turnovers are subtracted strictly in games passing `tov_tracking_reliable` (`combined_logged_tov >= 10`).
    """
    tov_term = float(tov) if tov_reliable else 0.0
    base = float(pts) + 0.7 * float(reb) + 0.7 * float(ast) + float(stl) + 0.7 * float(blk) - 0.4 * float(pf) - tov_term
    if is_partial_fg:
        base += 0.4 * float(fgm) - 0.7 * float(clean_fga) - 0.4 * float(max(0, fta - ftm))
    return round(base, 1)


def compute_ts_pct(pts, clean_fga, fta):
    """True Shooting % (`100 * PTS / (2 * (FGA + 0.44 * FTA))`), strictly for `REGIME_A_PARTIAL_FG`."""
    denom = 2.0 * (float(clean_fga) + 0.44 * float(fta))
    if denom <= 0.0:
        return None
    return round(100.0 * float(pts) / denom, 1)


def compute_efg_pct(fgm, threepm, clean_fga):
    """Effective FG% (`100 * (FGM + 0.5 * 3PM) / FGA`), strictly for `REGIME_A_PARTIAL_FG`."""
    if float(clean_fga) <= 0.0:
        return None
    return round(100.0 * (float(fgm) + 0.5 * float(threepm)) / float(clean_fga), 1)


def normalize_opponent_name(raw_name):
    """
    Normalizes franchise opponent names across all 13 Majestic seasons while keeping distinct
    sub-squads (`Misfits` vs `Misfits 2`, `Yay Area's Finest (Justus)` vs `(Rich)`) separate.
    """
    nm = re.sub(r"\s+", " ", (raw_name or "Opponent").strip())
    low = nm.lower()
    if low in ("calabreezees", "calabreezes", "calabrezees"):
        return "Calabreezees"
    if low in ("treez", "7 trees", "7 treez"):
        return "Treez"
    if low in ("wolfpack", "san jose wolfpack"):
        return "Wolfpack"
    if low == "out of shape":
        return "Out Of Shape"
    return nm


def make_opp_id(opp_name):
    slug = re.sub(r"[^a-z0-9]+", "_", opp_name.lower()).strip("_")
    return f"opp_{slug}"


def parse_wall_clock_sec(wc):
    try:
        dt = datetime.strptime((wc or "").strip(), "%I:%M:%S %p")
        return dt.hour * 3600 + dt.minute * 60 + dt.second
    except Exception:
        return None


def load_catalog_and_bundle():
    cat_by_gid = {}
    cat_path = os.path.join(BASE_DIR, "data", "cu_games_catalog.json")
    if os.path.exists(cat_path):
        with open(cat_path, "r", encoding="utf-8") as f:
            cat = json.load(f)
        for g in cat.get("games", []):
            if g.get("game_id") is not None:
                cat_by_gid[int(g["game_id"])] = g

    bundle_path = os.path.join(BASE_DIR, "majestic_games_bundle.json")
    bundle = {}
    if os.path.exists(bundle_path):
        with open(bundle_path, "r", encoding="utf-8") as f:
            bundle = json.load(f)
    return cat_by_gid, bundle


FILM_10G_SLUG_TO_GID = {
    "2025-09-18_CU_vs_Calabreezees": 1200,
    "2025-11-09_CU_vs_Crew7": 1093,
    "2026-02-08_CU_vs_Eagles": 99,
    "2026-02-15_CU_vs_PimpsDown": 59,
    "2026-03-01_CU_vs_LattoTalent_Champ": 121,
    "2026-10-04_CU_vs_Mustangs_Champ": 5211,
    "2026-10-18_CU_vs_HalalHoopers_G1": 5505,
    "2026-10-25_CU_vs_TMT_G2": 5893,
    "2026-11-01_CU_vs_Misfits2_G3": 5858,
    "2026-11-08_CU_vs_Ricecookers_G4": 5803,
}
FILM_10G_GID_TO_SLUG = {v: k for k, v in FILM_10G_SLUG_TO_GID.items()}
FILM_10G_OPPONENTS = {
    "Calabreezees",
    "Crew 7",
    "Eagles",
    "Pimps Down",
    "Latto Talent",
    "Mustangs",
    "Halal Hoopers",
    "TMT",
    "Misfits 2",
    "Ricecookers",
}


def _resolve_external_path(rel_path):
    p_local = os.path.join(BASE_DIR, rel_path)
    if os.path.exists(p_local):
        return p_local
    p_main = os.path.join(r"c:\dev\bball_annotation", rel_path)
    if os.path.exists(p_main):
        return p_main
    wt_parent = os.path.dirname(BASE_DIR)
    if os.path.isdir(wt_parent):
        found = []
        for entry in os.listdir(wt_parent):
            if entry.startswith("swarm-"):
                cand = os.path.join(wt_parent, entry, rel_path)
                if os.path.exists(cand):
                    found.append((os.path.getmtime(cand), cand))
        if found:
            found.sort(reverse=True)
            return found[0][1]
    return None


def _resolve_film_player_key(raw_key, tid_hint=None):
    if not raw_key:
        return None
    s = str(raw_key).strip()
    if s in CANONICAL_PLAYER_META:
        return s
    for ck_m, meta_m in CANONICAL_PLAYER_META.items():
        if meta_m.get("player_id") == s:
            return ck_m
    s_clean = s.replace("(TEMP)", "").strip()
    m_j = re.match(r"^#(\d+)\s+(.*)$", s_clean)
    j_num = m_j.group(1) if m_j else None
    nm_part = m_j.group(2).strip() if m_j else s_clean
    cand_ck = resolve_canonical_entity(tid_hint or 2348, None, nm_part, j_num)
    if cand_ck in CANONICAL_PLAYER_META and not cand_ck.startswith("INACTIVE::"):
        return cand_ck
    first_map = {
        "adam": "Adam Fecteau",
        "matt": "Matt Mocherman",
        "evan": "Evan Kovarik",
        "nick": "Nick Switzer",
        "christian": "Christian Raslowsky",
        "corey": "Corey Randolph",
        "shane": "Shane Hoffman",
        "eugene": "Eugene Kim",
        "jeff": "Jeff Dunnam",
        "george": "George",
        "wes": "Wes",
        "chris": "Chris",
        "aaron": "Aaron",
    }
    low_nm = nm_part.lower()
    if low_nm in first_map:
        return first_map[low_nm]
    for tok, target_ck in first_map.items():
        if low_nm.startswith(tok + " "):
            return target_ck
    return None


def load_miss_recovery_and_29g_imputation():
    miss_data = None
    override_p = os.environ.get("MISS_RECOVERY_JSON_PATH")
    miss_p = override_p if (override_p and os.path.exists(override_p)) else _resolve_external_path(os.path.join("data", "pbp_v2_miss_recovery_10g.json"))
    if miss_p:
        with open(miss_p, "r", encoding="utf-8") as f:
            miss_data = json.load(f)
    elif os.environ.get("MISS_RECOVERY_GIT_SPEC"):
        try:
            res = subprocess.run(
                ["git", "show", os.environ["MISS_RECOVERY_GIT_SPEC"]],
                cwd=BASE_DIR,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                miss_data = json.loads(res.stdout)
        except Exception:
            miss_data = None

    live_pbp_29g = None
    sum_p = os.path.join(BASE_DIR, "data", "cu_franchise_summary.json")
    if os.path.exists(sum_p):
        try:
            with open(sum_p, "r", encoding="utf-8") as f:
                sdoc = json.load(f)
            live_pbp_29g = sdoc.get("live_pbp_29g_rebound_imputed")
        except Exception:
            live_pbp_29g = None

    if not live_pbp_29g:
        cat_p = _resolve_external_path(os.path.join("data", "cu_games_catalog.json"))
        if cat_p:
            try:
                import reconstruct_all_cu_pbp as _rec_mod
                with open(cat_p, "r", encoding="utf-8") as f:
                    cat_doc = json.load(f)
                fin_g = [g for g in cat_doc.get("games", []) if g.get("status") == "final"]
                live_pbp_29g = _rec_mod.compute_29g_rebound_conservation_imputation(fin_g)
            except Exception:
                live_pbp_29g = None

    return miss_data, live_pbp_29g


def determine_playback_info(gid, slug, cat_by_gid, bundle):
    """Returns `(playback_mode, yt_id)` where `playback_mode` is `'local' | 'yt' | 'paper'`."""
    c_row = cat_by_gid.get(gid) or {}
    b_obj = bundle.get(slug) if isinstance(bundle, dict) else None
    b_cfg = (b_obj.get("config") or {}) if isinstance(b_obj, dict) else {}

    yt_id = (
        str(b_cfg.get("yt_id") or c_row.get("yt_id") or c_row.get("mh_yt_id") or c_row.get("eugene_yt_id") or "").strip()
        or None
    )

    has_local = False
    if b_cfg.get("has_video") or b_cfg.get("archive_mode") == "mp4_gold":
        has_local = True
    elif str(b_cfg.get("video_url") or c_row.get("gcs_video_url") or "").startswith("https://storage.googleapis.com/"):
        has_local = True
    else:
        for cand in (
            c_row.get("local_mp4_path"),
            os.path.join(BASE_DIR, "majestic_oct2026", f"{slug}.mp4"),
            os.path.join(BASE_DIR, "majestic_games", f"{slug}.mp4"),
        ):
            if cand and os.path.isfile(cand):
                has_local = True
                break

    if has_local:
        return "local", yt_id
    if yt_id or b_cfg.get("has_youtube"):
        return "yt", yt_id
    return "paper", None


def build_franchise_roster(update_crew_master=False):
    seasons_loaded, catalog_slugs = load_team_and_games()
    cat_by_gid, bundle = load_catalog_and_bundle()
    miss_data, live_pbp_29g = load_miss_recovery_and_29g_imputation()

    film_games_by_gid = {}
    film_player_by_gid_ck = {}
    film_rollup_by_ck = {}
    if isinstance(miss_data, dict):
        raw_mg = miss_data.get("games") or {}
        mg_items = list(raw_mg.items()) if isinstance(raw_mg, dict) else [
            (str(g.get("game_slug") or g.get("slug") or ""), g) for g in raw_mg if isinstance(g, dict)
        ]
        for g_slug_k, g_val in mg_items:
            if not isinstance(g_val, dict):
                continue
            gid_m = g_val.get("game_id")
            if gid_m is None:
                gid_m = FILM_10G_SLUG_TO_GID.get(g_slug_k)
            if gid_m is None and g_slug_k:
                for cand_gid, cand_slug in catalog_slugs.items():
                    if cand_slug == g_slug_k:
                        gid_m = cand_gid
                        break
            if gid_m is None:
                continue
            gid_m = int(gid_m)
            film_games_by_gid[gid_m] = g_val
            ps_map = g_val.get("player_shooting") or {}
            if isinstance(ps_map, dict):
                for p_raw_k, ps_v in ps_map.items():
                    if not isinstance(ps_v, dict):
                        continue
                    ck_resolved = _resolve_film_player_key(p_raw_k)
                    if ck_resolved:
                        film_player_by_gid_ck[(gid_m, ck_resolved)] = ps_v

        pr_map = miss_data.get("player_rollups_10g") or {}
        if isinstance(pr_map, dict):
            for p_raw_k, pr_v in pr_map.items():
                if not isinstance(pr_v, dict):
                    continue
                ck_resolved = _resolve_film_player_key(p_raw_k)
                if ck_resolved:
                    film_rollup_by_ck[ck_resolved] = pr_v

    live_29g_by_gid = {}
    if isinstance(live_pbp_29g, dict):
        for r29 in (live_pbp_29g.get("per_game") or []):
            if isinstance(r29, dict) and r29.get("game_id") is not None:
                live_29g_by_gid[int(r29["game_id"])] = r29

    # Track global sums for mathematical verification
    raw_boxscore_totals = defaultdict(int)
    total_scoreboard_pf = 0
    total_scoreboard_pa = 0
    total_wins = 0
    total_losses = 0
    all_game_meta = {}
    season_summaries = []

    # Per-game team boxscore totals (for player share-in-GP and reliable TOV rollups)
    team_totals_by_gid = defaultdict(lambda: defaultdict(int))
    reliable_tov_games_count = 0
    team_tov_in_reliable_games = 0
    team_ast_in_reliable_games = 0

    # Opponent accumulators across all 96 finished games
    opp_games_records = []
    opp_player_game_rows = []
    opp_regime_a_rollup = {
        "gp": 0,
        "fgm": 0,
        "raw_fga": 0,
        "clean_fga": 0,
        "threepm": 0,
        "clean_threepa": 0,
        "ftm": 0,
        "fta": 0,
        "pts": 0,
        "orphan_opp_misses": 0,
    }

    # Per-player accumulators
    player_rostered_seasons = defaultdict(set)
    player_majestic_ids = defaultdict(lambda: defaultdict(list))
    player_raw_aliases = defaultdict(set)
    player_game_logs = defaultdict(list)

    # PARTIAL_FG team hygiene rollup
    partial_fg_team_rollup = {
        "games_count": 0,
        "game_ids": [],
        "game_slugs": [],
        "team_pts": 0,
        "team_fgm": 0,
        "team_raw_fga": 0,
        "team_clean_fga": 0,
        "team_threepm": 0,
        "team_clean_threepa": 0,
        "team_ftm": 0,
        "team_fta": 0,
        "team_orphan_opp_dreb": 0,
        "team_imputed_fga": 0,
        "per_game_hygiene": [],
    }

    # Pre-index Gold / VLM-synced bundle slugs so their verified assist pairs override raw statlog without double-counting
    gold_bundle_by_gid = {}
    if isinstance(bundle, dict):
        for b_slug, b_obj in bundle.items():
            if not isinstance(b_obj, dict):
                continue
            b_cfg = b_obj.get("config") or {}
            b_gid = b_cfg.get("majestic_game_id")
            if b_gid is not None and b_cfg.get("archive_mode") in ("mp4_gold", "pbp_v2_3stage_av_led_vlm_synced"):
                gold_bundle_by_gid[int(b_gid)] = (b_slug, b_obj)

    # Chronological + Gold-film assist synergy accumulators
    assist_duos = defaultdict(lambda: {
        "assists": 0,
        "two_pt_ast": 0,
        "three_pt_ast": 0,
        "pts_created": 0,
        "seasons": set(),
        "game_ids": set(),
        "sample_game": None,
    })
    chronological_ast_games_count = 0
    chronological_ast_total = 0

    for s_obj in seasons_loaded:
        s_idx = s_obj["season_idx"]
        s_name = s_obj["season"]
        s_short = s_obj["season_short"]
        tid = s_obj["tid"]
        td = s_obj["team_data"]
        tinfo = td.get("team", {})
        team_name = tinfo.get("name") or ("Campbell Divided" if tid == 478 else "Campbell United")
        division = tinfo.get("division") or ""

        for r in td.get("roster", []):
            ck = resolve_canonical_entity(tid, r["id"], r.get("name"), r.get("jersey_number"))
            player_rostered_seasons[ck].add(s_name)
            if int(r["id"]) not in player_majestic_ids[ck][f"{s_name} (TID {tid})"]:
                player_majestic_ids[ck][f"{s_name} (TID {tid})"].append(int(r["id"]))
            player_raw_aliases[ck].add(f"#{r.get('jersey_number') or ''} {r.get('name') or ''}".strip())

        s_wins, s_losses, s_pf, s_pa = 0, 0, 0, 0
        s_player_pts = defaultdict(int)
        s_player_reb = defaultdict(int)
        s_player_ast = defaultdict(int)
        s_player_gp = defaultdict(int)
        s_regimes = set()

        for g_stub, gd in s_obj["finished_games"]:
            gid = int(g_stub["id"])
            gi = gd.get("game", {})
            is_home = (gi.get("home_team_id") == tid)
            cu_score = int(gi.get("home_score") if is_home else gi.get("away_score"))
            opp_score = int(gi.get("away_score") if is_home else gi.get("home_score"))
            opp_name = (gi.get("away_team") if is_home else gi.get("home_team")) or "Opponent"
            won = cu_score > opp_score
            margin = abs(cu_score - opp_score)
            is_close_grinder = (margin <= 8)
            is_blowout = (margin >= 15)

            sa_utc = gi.get("scheduled_at") or ""
            dt_pt = (
                datetime.fromisoformat(sa_utc.replace("Z", "+00:00")).astimezone(PT_TZ).strftime("%Y-%m-%d")
                if sa_utc
                else ""
            )
            slug = compute_game_slug(gid, tid, dt_pt, opp_name, catalog_slugs)
            score_str = f"{'W' if won else 'L'} {cu_score}-{opp_score}"

            s_wins += int(won)
            s_losses += int(not won)
            s_pf += cu_score
            s_pa += opp_score
            total_wins += int(won)
            total_losses += int(not won)
            total_scoreboard_pf += cu_score
            total_scoreboard_pa += opp_score

            clean_logs, hyg = majestic_hygiene.sanitize_majestic_game(gd, tid, slug)
            is_partial_fg = (hyg["regime"] == "PARTIAL_FG")
            tov_reliable = bool(hyg["tov_tracking_reliable"])

            # Determine 4-regime label matching archivist & pbp-engine
            raw_nonnull_logs = [r for r in gd.get("statlog", []) if r.get("period") is not None]
            nz_clk = sum(1 for r in raw_nonnull_logs if majestic_hygiene.parse_clk(r.get("clock")) > 0)
            ts_vals = [
                majestic_hygiene.parse_iso(r.get("logged_at"))
                for r in raw_nonnull_logs
                if majestic_hygiene.parse_iso(r.get("logged_at")) is not None
            ]
            ts_span = (max(ts_vals) - min(ts_vals)) if len(ts_vals) >= 2 else 0.0
            is_live_statlog = (nz_clk >= 5 or ts_span > 600.0)
            recleague_gids = {v[2] for v in RECLEAGUE_WALLCLOCK_GAMES.values()}

            if is_partial_fg:
                pbp_regime = "REGIME_A_PARTIAL_FG"
            elif is_live_statlog:
                pbp_regime = "REGIME_B_LIVE_MAKES_ONLY"
            elif gid in recleague_gids:
                pbp_regime = "REGIME_C_RECLEAGUE_WALLCLOCK"
            else:
                pbp_regime = "REGIME_D_ZERO_CLOCK_PAPER"
            s_regimes.add(pbp_regime)

            # Identify fat-finger dropped shot attempts per player in PARTIAL_FG games (both CU & Opponent)
            clean_ids = {r["id"] for r in clean_logs}
            dropped_fga_by_pid = defaultdict(int)
            dropped_3pa_by_pid = defaultdict(int)
            opp_dropped_fga_by_pid = defaultdict(int)
            opp_dropped_3pa_by_pid = defaultdict(int)
            for r in raw_nonnull_logs:
                if r.get("stat_type") == "shot" and r["id"] not in clean_ids:
                    if r.get("team_id") == tid:
                        dropped_fga_by_pid[r.get("player_id")] += 1
                        if int(r.get("value") or 0) == 3:
                            dropped_3pa_by_pid[r.get("player_id")] += 1
                    else:
                        opp_dropped_fga_by_pid[r.get("player_id")] += 1
                        if int(r.get("value") or 0) == 3:
                            opp_dropped_3pa_by_pid[r.get("player_id")] += 1

            playback_mode, game_yt_id = determine_playback_info(gid, slug, cat_by_gid, bundle)
            norm_opp_name = normalize_opponent_name(opp_name)

            if is_partial_fg:
                bx_cu_active = [b for b in gd.get("boxscore", []) if b.get("team_id") == tid and not b.get("dnp")]
                fgm_t = sum(int(b.get("fgm") or 0) for b in bx_cu_active)
                raw_fga_t = sum(int(b.get("fga") or 0) for b in bx_cu_active)
                tpm_t = sum(int(b.get("three_pm") or 0) for b in bx_cu_active)
                raw_3pa_t = sum(int(b.get("three_pa") or 0) for b in bx_cu_active)
                ftm_t = sum(int(b.get("ftm") or 0) for b in bx_cu_active)
                fta_t = sum(int(b.get("fta") or 0) for b in bx_cu_active)
                pts_t = sum(int(b.get("points") or 0) for b in bx_cu_active)
                clean_fga_t = max(fgm_t, raw_fga_t - sum(dropped_fga_by_pid.values()))
                clean_3pa_t = max(tpm_t, raw_3pa_t - sum(dropped_3pa_by_pid.values()))
                orphan_opp = int(hyg["orphan_unlogged_team_misses"] or 0)
                partial_fg_team_rollup["games_count"] += 1
                partial_fg_team_rollup["game_ids"].append(gid)
                partial_fg_team_rollup["game_slugs"].append(slug)
                partial_fg_team_rollup["team_pts"] += pts_t
                partial_fg_team_rollup["team_fgm"] += fgm_t
                partial_fg_team_rollup["team_raw_fga"] += raw_fga_t
                partial_fg_team_rollup["team_clean_fga"] += clean_fga_t
                partial_fg_team_rollup["team_threepm"] += tpm_t
                partial_fg_team_rollup["team_clean_threepa"] += clean_3pa_t
                partial_fg_team_rollup["team_ftm"] += ftm_t
                partial_fg_team_rollup["team_fta"] += fta_t
                partial_fg_team_rollup["team_orphan_opp_dreb"] += orphan_opp
                partial_fg_team_rollup["team_imputed_fga"] += (clean_fga_t + orphan_opp)
                partial_fg_team_rollup["per_game_hygiene"].append({
                    "game_id": gid,
                    "game_slug": slug,
                    "date": dt_pt,
                    "opponent": opp_name,
                    "score_str": score_str,
                    "logged_fg": hyg["logged_fg"],
                    "logged_efg_pct": hyg["logged_efg_pct"],
                    "logged_ts_pct": compute_ts_pct(pts_t, clean_fga_t, fta_t),
                    "imputed_true_fg": hyg["imputed_true_fg"],
                    "imputed_true_fg_pct": hyg["imputed_true_fg_pct"],
                    "imputed_true_efg_pct": hyg["imputed_true_efg_pct"],
                    "imputed_true_ts_pct": compute_ts_pct(pts_t, clean_fga_t + orphan_opp, fta_t),
                    "fat_finger_misses_removed": sum(dropped_fga_by_pid.values()),
                    "orphan_opp_dreb": orphan_opp,
                })

            all_game_meta[gid] = {
                "game_id": gid,
                "game_slug": slug,
                "date": dt_pt,
                "season": s_name,
                "season_short": s_short,
                "season_idx": s_idx,
                "team_id": tid,
                "team_name": team_name,
                "division": division,
                "opponent": opp_name,
                "opponent_normalized": norm_opp_name,
                "cu_score": cu_score,
                "opp_score": opp_score,
                "won": won,
                "score_str": score_str,
                "pbp_regime": pbp_regime,
                "playback_mode": playback_mode,
                "yt_id": game_yt_id,
                "tov_reliable": tov_reliable,
            }

            sl_pids = {
                r.get("player_id")
                for r in raw_nonnull_logs
                if r.get("team_id") == tid and r.get("player_id") is not None
            }
            opp_sl_pids = {
                r.get("player_id")
                for r in raw_nonnull_logs
                if r.get("team_id") != tid and r.get("player_id") is not None
            }

            if tov_reliable:
                reliable_tov_games_count += 1

            # Aggregate opponent boxscore for `data/cu_opponents_history.json`
            g_opp_fgm = 0
            g_opp_raw_fga = 0
            g_opp_clean_fga = 0
            g_opp_2pm = 0
            g_opp_3pm = 0
            g_opp_clean_3pa = 0
            g_opp_ftm = 0
            g_opp_fta = 0
            g_opp_reb = 0
            g_opp_ast = 0
            g_opp_stl = 0
            g_opp_blk = 0
            g_opp_tov = 0
            g_opp_pf = 0
            g_opp_pts_box = 0
            g_opp_active_players = []

            for b in gd.get("boxscore", []):
                if b.get("team_id") != tid:
                    op_pid = b.get("player_id")
                    op_pts = int(b.get("points") or 0)
                    op_reb = int(b.get("rebounds") or 0)
                    op_ast = int(b.get("assists") or 0)
                    op_stl = int(b.get("steals") or 0)
                    op_blk = int(b.get("blocks") or 0)
                    op_tov = int(b.get("turnovers") or 0)
                    op_pf = int(b.get("fouls") or 0)
                    op_tech = int(b.get("techs") or 0)
                    op_fgm = int(b.get("fgm") or 0)
                    op_fga = int(b.get("fga") or 0)
                    op_2pm = int(b.get("two_pm") or max(0, op_fgm - int(b.get("three_pm") or 0)))
                    op_3pm = int(b.get("three_pm") or 0)
                    op_3pa = int(b.get("three_pa") or 0)
                    op_ftm = int(b.get("ftm") or 0)
                    op_fta = int(b.get("fta") or 0)
                    op_sec = int(b.get("seconds_played") or 0)
                    op_sum = op_pts + op_reb + op_ast + op_stl + op_blk + op_tov + op_pf + op_tech + op_fga + op_fgm + op_fta + op_ftm
                    op_played = (
                        (b.get("dnp") is False)
                        or (op_sum > 0)
                        or (op_pid in opp_sl_pids)
                        or (b.get("dnp") is None and op_sec > 0)
                    )
                    if not op_played:
                        continue
                    op_cfga = max(op_fgm, op_fga - opp_dropped_fga_by_pid[op_pid])
                    op_c3pa = max(op_3pm, op_3pa - opp_dropped_3pa_by_pid[op_pid])
                    g_opp_pts_box += op_pts
                    g_opp_fgm += op_fgm
                    g_opp_raw_fga += op_fga
                    g_opp_clean_fga += op_cfga
                    g_opp_2pm += op_2pm
                    g_opp_3pm += op_3pm
                    g_opp_clean_3pa += op_c3pa
                    g_opp_ftm += op_ftm
                    g_opp_fta += op_fta
                    g_opp_reb += op_reb
                    g_opp_ast += op_ast
                    g_opp_stl += op_stl
                    g_opp_blk += op_blk
                    g_opp_tov += op_tov
                    g_opp_pf += op_pf

                    op_raw_nm = re.sub(r"\s+", " ", (b.get("name") or "Player").strip())
                    m_op = re.match(r"^#(\d+)\s+(.*)$", op_raw_nm)
                    op_j = str(b.get("jersey_number") or "").strip()
                    if m_op:
                        if not op_j:
                            op_j = m_op.group(1)
                        op_raw_nm = m_op.group(2).strip()
                    if not op_raw_nm.startswith("Unknown Player"):
                        p_row = {
                            "raw_name": op_raw_nm,
                            "jersey": op_j,
                            "opp_team_norm": norm_opp_name,
                            "opp_team_raw": opp_name,
                            "game_id": gid,
                            "game_slug": slug,
                            "date": dt_pt,
                            "season_idx": s_idx,
                            "season_short": s_short,
                            "division": division,
                            "cu_won": won,
                            "score_str": score_str,
                            "playback_mode": playback_mode,
                            "is_partial_fg": is_partial_fg,
                            "pts": op_pts,
                            "fgm": op_fgm,
                            "clean_fga": op_cfga,
                            "twopm": op_2pm,
                            "threepm": op_3pm,
                            "clean_threepa": op_c3pa,
                            "ftm": op_ftm,
                            "fta": op_fta,
                            "reb": op_reb,
                            "ast": op_ast,
                        }
                        g_opp_active_players.append(p_row)
                        opp_player_game_rows.append(p_row)
                    continue

                pid = int(b["player_id"])
                ck = resolve_canonical_entity(tid, pid, b.get("name"), b.get("jersey_number"))
                player_rostered_seasons[ck].add(s_name)
                if pid not in player_majestic_ids[ck][f"{s_name} (TID {tid})"]:
                    player_majestic_ids[ck][f"{s_name} (TID {tid})"].append(pid)
                player_raw_aliases[ck].add(f"#{b.get('jersey_number') or ''} {b.get('name') or ''}".strip())

                pts = int(b.get("points") or 0)
                reb = int(b.get("rebounds") or 0)
                ast = int(b.get("assists") or 0)
                stl = int(b.get("steals") or 0)
                blk = int(b.get("blocks") or 0)
                tov = int(b.get("turnovers") or 0)
                pf = int(b.get("fouls") or 0)
                techs = int(b.get("techs") or 0)
                fgm = int(b.get("fgm") or 0)
                fga = int(b.get("fga") or 0)
                twopm = int(b.get("two_pm") or 0)
                twopa = int(b.get("two_pa") or 0)
                threepm = int(b.get("three_pm") or 0)
                threepa = int(b.get("three_pa") or 0)
                ftm = int(b.get("ftm") or 0)
                fta = int(b.get("fta") or 0)
                sec = int(b.get("seconds_played") or 0)

                raw_boxscore_totals["pts"] += pts
                raw_boxscore_totals["reb"] += reb
                raw_boxscore_totals["ast"] += ast
                raw_boxscore_totals["stl"] += stl
                raw_boxscore_totals["blk"] += blk
                raw_boxscore_totals["tov"] += tov
                raw_boxscore_totals["pf"] += pf
                raw_boxscore_totals["techs"] += techs
                raw_boxscore_totals["fgm"] += fgm
                raw_boxscore_totals["twopm"] += twopm
                raw_boxscore_totals["threepm"] += threepm
                raw_boxscore_totals["ftm"] += ftm

                stat_sum = pts + reb + ast + stl + blk + tov + pf + techs + fga + fgm + fta + ftm
                played = (
                    (b.get("dnp") is False)
                    or (stat_sum > 0)
                    or (pid in sl_pids)
                    or (b.get("dnp") is None and sec > 0)
                )
                if not played:
                    continue

                team_totals_by_gid[gid]["pts_box"] += pts
                team_totals_by_gid[gid]["reb"] += reb
                team_totals_by_gid[gid]["ast"] += ast
                team_totals_by_gid[gid]["tov"] += tov
                if tov_reliable:
                    team_tov_in_reliable_games += tov
                    team_ast_in_reliable_games += ast

                ppr = compute_ppr(pts, reb, ast, stl, blk, tov, pf)
                clean_fga = max(fgm, fga - dropped_fga_by_pid[pid])
                clean_threepa = max(threepm, threepa - dropped_3pa_by_pid[pid])
                clean_twopa = max(twopm, clean_fga - clean_threepa)
                g_score = compute_game_score(
                    pts, fgm, clean_fga, ftm, fta, reb, ast, stl, blk, pf, tov,
                    is_partial_fg=is_partial_fg, tov_reliable=tov_reliable,
                )

                is_film_10g = gid in film_games_by_gid
                ps_film_g = film_player_by_gid_ck.get((gid, ck)) if is_film_10g else None
                if is_film_10g:
                    if ps_film_g:
                        film_3pa = max(threepm, int(ps_film_g.get("threepa") or 0), clean_threepa if is_partial_fg else threepm)
                        film_2pa_raw = int(ps_film_g.get("twopa") if ps_film_g.get("twopa") is not None else max(0, int(ps_film_g.get("fga") or 0) - film_3pa))
                        film_2pa = max(twopm, film_2pa_raw, clean_twopa if is_partial_fg else twopm)
                        film_fga = max(fgm, film_2pa + film_3pa, int(ps_film_g.get("fga") or 0), clean_fga if is_partial_fg else fgm)
                        film_2pa = max(twopm, film_fga - film_3pa)
                        film_fta = max(ftm, int(ps_film_g.get("fta") or 0), fta)
                        film_logged_m = int(ps_film_g.get("logged_misses") if ps_film_g.get("logged_misses") is not None else (max(0, clean_fga - fgm) if is_partial_fg else 0))
                        film_cv_m = int(ps_film_g.get("cv_recovered_misses") or 0)
                    else:
                        film_3pa = clean_threepa if is_partial_fg else threepm
                        film_2pa = clean_twopa if is_partial_fg else twopm
                        film_fga = clean_fga if is_partial_fg else fgm
                        film_fta = max(ftm, fta)
                        film_logged_m = max(0, clean_fga - fgm) if is_partial_fg else 0
                        film_cv_m = 0

                    g_fg_str = f"{fgm}/{film_fga}" if film_fga > 0 else ("0/0" if ftm > 0 or reb > 0 or ast > 0 else None)
                    g_three_str = f"{threepm}/{film_3pa}" if film_3pa > 0 else None
                    # Never fake 100%+ TS% on makes-only unattributed multi-bucket games where misses == 0 and fga > 2
                    tot_fg_misses_g = max(0, film_fga - fgm) + film_logged_m + film_cv_m
                    if (film_fga + 0.44 * film_fta) > 0 and (tot_fg_misses_g > 0 or film_fga <= 2):
                        g_ts_pct = compute_ts_pct(pts, film_fga, film_fta)
                        g_efg_pct = compute_efg_pct(fgm, threepm, film_fga) if film_fga > 0 else None
                    else:
                        g_ts_pct = None
                        g_efg_pct = None
                elif is_partial_fg:
                    film_fga, film_2pa, film_3pa, film_fta = clean_fga, clean_twopa, clean_threepa, fta
                    film_logged_m, film_cv_m = max(0, clean_fga - fgm), 0
                    g_fg_str = f"{fgm}/{clean_fga}" if clean_fga > 0 else None
                    g_three_str = f"{threepm}/{clean_threepa}" if clean_threepa > 0 else None
                    if (clean_fga + 0.44 * fta) > 0 and ((clean_fga - fgm) > 0 or clean_fga <= 2):
                        g_ts_pct = compute_ts_pct(pts, clean_fga, fta)
                        g_efg_pct = compute_efg_pct(fgm, threepm, clean_fga) if clean_fga > 0 else None
                    else:
                        g_ts_pct = None
                        g_efg_pct = None
                else:
                    film_fga = film_2pa = film_3pa = film_fta = 0
                    film_logged_m = film_cv_m = 0
                    g_fg_str = None
                    g_three_str = None
                    g_ts_pct = None
                    g_efg_pct = None

                player_game_logs[ck].append({
                    "game_id": gid,
                    "game_slug": slug,
                    "date": dt_pt,
                    "season_idx": s_idx,
                    "season": s_name,
                    "season_short": s_short,
                    "team_id": tid,
                    "team_name": team_name,
                    "division": division,
                    "opponent": opp_name,
                    "cu_score": cu_score,
                    "opp_score": opp_score,
                    "won": won,
                    "margin": margin,
                    "score_str": score_str,
                    "is_close_grinder": is_close_grinder,
                    "is_close_grinder_6pt": (margin <= 6),
                    "is_blowout": is_blowout,
                    "is_championship": (gid in CHAMPIONSHIP_WIN_GAME_IDS),
                    "is_finals": (gid in FINALS_GAME_IDS),
                    "playback_mode": playback_mode,
                    "yt_id": game_yt_id,
                    "pbp_regime": pbp_regime,
                    "is_partial_fg": is_partial_fg,
                    "is_film_10g": is_film_10g,
                    "tov_reliable": tov_reliable,
                    "pid": pid,
                    "raw_name": b.get("name"),
                    "jersey": str(b.get("jersey_number") or "").strip(),
                    "is_temp": bool(b.get("is_temp")),
                    "seconds_played": sec,
                    "pts": pts,
                    "fgm": fgm,
                    "raw_fga": fga,
                    "clean_fga": clean_fga,
                    "twopm": twopm,
                    "raw_twopa": twopa,
                    "clean_twopa": clean_twopa,
                    "threepm": threepm,
                    "raw_threepa": threepa,
                    "clean_threepa": clean_threepa,
                    "ftm": ftm,
                    "fta": fta,
                    "film_fga": film_fga,
                    "film_twopa": film_2pa,
                    "film_threepa": film_3pa,
                    "film_fta": film_fta,
                    "film_logged_misses": film_logged_m,
                    "film_cv_misses": film_cv_m,
                    "fg_str": g_fg_str,
                    "three_str": g_three_str,
                    "efg_pct": g_efg_pct,
                    "reb": reb,
                    "ast": ast,
                    "stl": stl,
                    "blk": blk,
                    "tov": tov,
                    "pf": pf,
                    "techs": techs,
                    "ppr": ppr,
                    "game_score": g_score,
                    "ts_pct": g_ts_pct,
                })

                s_player_pts[ck] += pts
                s_player_reb[ck] += reb
                s_player_ast[ck] += ast
                s_player_gp[ck] += 1

            # Record opponent game summary
            if g_opp_active_players:
                top_op = max(
                    g_opp_active_players,
                    key=lambda x: (x["pts"], x["reb"], x["ast"], x["raw_name"]),
                )
                top_op_label = (
                    f"#{top_op['jersey']} {top_op['raw_name']} ({top_op['pts']} PTS)"
                    if top_op["jersey"]
                    else f"{top_op['raw_name']} ({top_op['pts']} PTS)"
                )
            else:
                top_op_label = "—"

            opp_orphan_misses = int(hyg["orphan_unlogged_opp_misses"] or 0) if is_partial_fg else 0
            if is_partial_fg:
                opp_regime_a_rollup["gp"] += 1
                opp_regime_a_rollup["fgm"] += g_opp_fgm
                opp_regime_a_rollup["raw_fga"] += g_opp_raw_fga
                opp_regime_a_rollup["clean_fga"] += g_opp_clean_fga
                opp_regime_a_rollup["threepm"] += g_opp_3pm
                opp_regime_a_rollup["clean_threepa"] += g_opp_clean_3pa
                opp_regime_a_rollup["ftm"] += g_opp_ftm
                opp_regime_a_rollup["fta"] += g_opp_fta
                opp_regime_a_rollup["pts"] += g_opp_pts_box
                opp_regime_a_rollup["orphan_opp_misses"] += opp_orphan_misses

            opp_games_records.append({
                "game_id": gid,
                "game_slug": slug,
                "date": dt_pt,
                "season": s_name,
                "season_short": s_short,
                "season_idx": s_idx,
                "division": division,
                "opp_name_norm": norm_opp_name,
                "opp_name_raw": opp_name,
                "cu_score": cu_score,
                "opp_score": opp_score,
                "won": won,
                "is_partial_fg": is_partial_fg,
                "tov_reliable": tov_reliable,
                "playback_mode": playback_mode,
                "yt_id": game_yt_id,
                "opp_pts_box": g_opp_pts_box,
                "opp_fgm": g_opp_fgm,
                "opp_clean_fga": g_opp_clean_fga,
                "opp_2pm": g_opp_2pm,
                "opp_3pm": g_opp_3pm,
                "opp_clean_3pa": g_opp_clean_3pa,
                "opp_ftm": g_opp_ftm,
                "opp_fta": g_opp_fta,
                "opp_reb": g_opp_reb,
                "opp_ast": g_opp_ast,
                "opp_stl": g_opp_stl,
                "opp_blk": g_opp_blk,
                "opp_tov": g_opp_tov,
                "opp_pf": g_opp_pf,
                "opp_orphan_misses": opp_orphan_misses,
                "opp_top_player": top_op_label,
                "opp_players": g_opp_active_players,
            })

            # Extract 2-man assist->scorer synergy:
            # Prefer Gold/VLM-verified `majestic_games_bundle.json` assist pairs when present;
            # otherwise use chronological live iPad `statlog` (excluding REGIME_D paper imports).
            if gid in gold_bundle_by_gid:
                _, gb_obj = gold_bundle_by_gid[gid]
                g_paired = 0
                for ev in gb_obj.get("events", []):
                    if not ev.get("is_cu") or not ev.get("assist_player") or int(ev.get("pts_added") or 0) <= 0:
                        continue
                    passer = resolve_canonical_entity(tid, None, ev.get("assist_player"), None)
                    scorer = resolve_canonical_entity(tid, None, ev.get("player"), None)
                    if passer == scorer or passer.startswith("INACTIVE::") or scorer.startswith("INACTIVE::"):
                        continue
                    pts_val = 3 if int(ev.get("pts_added") or 0) == 3 else 2
                    duo = assist_duos[(passer, scorer)]
                    duo["assists"] += 1
                    if pts_val == 3:
                        duo["three_pt_ast"] += 1
                    else:
                        duo["two_pt_ast"] += 1
                    duo["pts_created"] += pts_val
                    duo["seasons"].add(s_name)
                    duo["game_ids"].add(gid)
                    if duo["sample_game"] is None or pts_val == 3:
                        duo["sample_game"] = {
                            "game_id": gid,
                            "game_slug": slug,
                            "date": dt_pt,
                            "season": s_name,
                            "opponent": opp_name,
                            "pts": pts_val,
                        }
                    g_paired += 1
                    chronological_ast_total += 1
                if g_paired > 0:
                    chronological_ast_games_count += 1
            elif is_live_statlog:
                cu_logs = sorted(
                    [r for r in clean_logs if r.get("team_id") == tid],
                    key=lambda r: (int(r.get("period") or 1), int(r.get("id") or 0)),
                )
                used_shots = set()
                g_paired = 0
                for idx_l, r in enumerate(cu_logs):
                    if r.get("stat_type") != "assist":
                        continue
                    t_ast = majestic_hygiene.parse_iso(r.get("logged_at"))
                    c_ast = majestic_hygiene.parse_clk(r.get("clock"))
                    p_ast = r.get("period")
                    best_j = None
                    best_dist = 999999.0
                    for delta in (-1, 1, -2, 2, -3, 3):
                        j = idx_l + delta
                        if 0 <= j < len(cu_logs) and j not in used_shots:
                            cand = cu_logs[j]
                            if (
                                cand.get("period") == p_ast
                                and cand.get("stat_type") == "shot"
                                and cand.get("made") is True
                                and cand.get("player_id") != r.get("player_id")
                            ):
                                t_sh = majestic_hygiene.parse_iso(cand.get("logged_at"))
                                c_sh = majestic_hygiene.parse_clk(cand.get("clock"))
                                dt_ts = abs(t_sh - t_ast) if (t_sh and t_ast) else 999.0
                                dt_clk = abs(c_sh - c_ast)
                                if dt_ts <= 12.0 or dt_clk <= 6:
                                    dist = min(dt_ts, float(dt_clk)) + 0.1 * abs(delta)
                                    if dist < best_dist:
                                        best_dist = dist
                                        best_j = j
                    if best_j is not None:
                        used_shots.add(best_j)
                        sh = cu_logs[best_j]
                        passer = resolve_canonical_entity(tid, r.get("player_id"), r.get("player_name"), r.get("jersey_number"))
                        scorer = resolve_canonical_entity(tid, sh.get("player_id"), sh.get("player_name"), sh.get("jersey_number"))
                        if passer == scorer:
                            continue
                        pts_val = int(sh.get("points") or sh.get("value") or 2)
                        duo = assist_duos[(passer, scorer)]
                        duo["assists"] += 1
                        if pts_val == 3:
                            duo["three_pt_ast"] += 1
                        else:
                            duo["two_pt_ast"] += 1
                        duo["pts_created"] += pts_val
                        duo["seasons"].add(s_name)
                        duo["game_ids"].add(gid)
                        if duo["sample_game"] is None or pts_val == 3:
                            duo["sample_game"] = {
                                "game_id": gid,
                                "game_slug": slug,
                                "date": dt_pt,
                                "season": s_name,
                                "opponent": opp_name,
                                "pts": pts_val,
                            }
                        g_paired += 1
                        chronological_ast_total += 1
                if g_paired > 0:
                    chronological_ast_games_count += 1

        # Top season leaders
        def top_leader(metric_dict):
            if not metric_dict:
                return None
            best_k = max(metric_dict.keys(), key=lambda k: (metric_dict[k], s_player_gp[k], k))
            val = metric_dict[best_k]
            gp_k = s_player_gp[best_k]
            return {
                "player_id": CANONICAL_PLAYER_META[best_k]["player_id"],
                "display_name": best_k,
                "primary_jersey": CANONICAL_PLAYER_META[best_k]["primary_jersey"],
                "total": val,
                "gp": gp_k,
                "per_game": round(val / gp_k, 1) if gp_k else 0.0,
            }

        champ_info = CHAMPIONSHIP_SEASONS.get(tid, {"won_championship": False, "championship_game_id": None, "label": None})
        season_summaries.append({
            "season_idx": s_idx,
            "season": s_name,
            "season_short": s_short,
            "team_id": tid,
            "team_name": team_name,
            "division": division,
            "games_played": len(s_obj["finished_games"]),
            "upcoming_games": len(s_obj["upcoming_games"]),
            "wins": s_wins,
            "losses": s_losses,
            "record": f"{s_wins}-{s_losses}",
            "win_pct": round(100.0 * s_wins / max(1, s_wins + s_losses), 1),
            "points_for": s_pf,
            "points_against": s_pa,
            "point_diff": s_pf - s_pa,
            "ppg_for": round(s_pf / max(1, len(s_obj["finished_games"])), 1),
            "ppg_against": round(s_pa / max(1, len(s_obj["finished_games"])), 1),
            "won_championship": champ_info["won_championship"],
            "championship_game_id": champ_info["championship_game_id"],
            "championship_label": champ_info["label"],
            "active_roster_count": len(s_player_gp),
            "pbp_regimes": sorted(s_regimes),
            "leaders": {
                "pts": top_leader(s_player_pts),
                "reb": top_leader(s_player_reb),
                "ast": top_leader(s_player_ast),
            },
        })

    # Add remaining RecLeague Wall-Clock PBP games (not already covered by Gold bundle) to chronological assist synergy
    for fn, (s_name, tid, gid) in RECLEAGUE_WALLCLOCK_GAMES.items():
        if gid in gold_bundle_by_gid:
            continue
        candidates = [
            os.path.join(BASE_DIR, "majestic_games", fn),
            os.path.join(BASE_DIR, "data", "cu_raw_seasons", "recleague", fn),
        ]
        fp = next((p for p in candidates if os.path.exists(p)), None)
        if not fp:
            continue
        with open(fp, "r", encoding="utf-8") as f:
            rd = json.load(f)
        entries = [e for e in rd.get("pbp_entries", []) if e.get("team") == "Campbell United"]
        used_shots = set()
        g_paired = 0
        gmeta = all_game_meta.get(gid, {})
        for i, e in enumerate(entries):
            if e.get("action") != "Assist":
                continue
            w_ast = parse_wall_clock_sec(e.get("wall_clock"))
            best_j = None
            best_dist = 999.0
            for delta in (-1, 1, -2, 2):
                j = i + delta
                if 0 <= j < len(entries) and j not in used_shots:
                    cand = entries[j]
                    if (
                        cand.get("period") == e.get("period")
                        and cand.get("action") in ("2-pt FG Made", "3-pt FG Made")
                        and cand.get("player") != e.get("player")
                    ):
                        w_sh = parse_wall_clock_sec(cand.get("wall_clock"))
                        dt = abs(w_sh - w_ast) if (w_sh is not None and w_ast is not None) else 999
                        if dt <= 12:
                            dist = dt + 0.1 * abs(delta)
                            if dist < best_dist:
                                best_dist = dist
                                best_j = j
            if best_j is not None:
                used_shots.add(best_j)
                sh = entries[best_j]
                passer = resolve_canonical_entity(tid, None, e.get("player"), None)
                scorer = resolve_canonical_entity(tid, None, sh.get("player"), None)
                if passer == scorer or passer.startswith("INACTIVE::") or scorer.startswith("INACTIVE::"):
                    continue
                pts_val = 3 if "3-pt" in (sh.get("action") or "") else 2
                duo = assist_duos[(passer, scorer)]
                duo["assists"] += 1
                if pts_val == 3:
                    duo["three_pt_ast"] += 1
                else:
                    duo["two_pt_ast"] += 1
                duo["pts_created"] += pts_val
                duo["seasons"].add(s_name)
                duo["game_ids"].add(gid)
                if duo["sample_game"] is None or pts_val == 3:
                    duo["sample_game"] = {
                        "game_id": gid,
                        "game_slug": gmeta.get("game_slug"),
                        "date": gmeta.get("date"),
                        "season": s_name,
                        "opponent": gmeta.get("opponent"),
                        "pts": pts_val,
                    }
                g_paired += 1
                chronological_ast_total += 1
        if g_paired > 0:
            chronological_ast_games_count += 1

    # Extract playable synced video highlights per canonical player from `majestic_games_bundle.json`
    # Strictly exclude paper scorebooks & uncalibrated REGIME_D 0:00 paper-order YouTube imports!
    slug_to_gmeta = {gm["game_slug"]: gm for gm in all_game_meta.values()}
    player_highlight_candidates = defaultdict(list)

    def _extract_clock_from_event(ev):
        for k in ("game_clock", "clock"):
            val = str(ev.get(k) or "").strip()
            if val:
                return val
        desc_s = str(ev.get("desc") or "")
        m_clk = re.search(r"(\d{1,2}:\d{2})\s+(?:1st Half|2nd Half|Overtime|OT)", desc_s, re.IGNORECASE)
        if m_clk:
            return m_clk.group(1)
        t_val = str(ev.get("t") or "").strip()
        return t_val or "—"

    def _resolve_bundle_player(tid_val, raw_player_str):
        if not raw_player_str:
            return None
        s_clean = str(raw_player_str).strip()
        if s_clean in ("Campbell United", "Campbell Divided", "Opponent", "Team"):
            return None
        m_pl = re.match(r"^#(\d+)\s+(.*)$", s_clean)
        if m_pl:
            j_num, nm_part = m_pl.group(1), m_pl.group(2).strip()
        else:
            j_num, nm_part = None, s_clean
        ck_res = resolve_canonical_entity(tid_val, None, nm_part, j_num)
        if ck_res in CANONICAL_PLAYER_META and not ck_res.startswith("INACTIVE::"):
            return ck_res
        return None

    cat_priority = {
        "GAME_WINNER": 0,
        "DUNK": 1,
        "CLUTCH": 2,
        "3PT": 3,
        "BLOCK": 4,
        "STEAL": 5,
        "ASSIST": 6,
        "BUCKET": 7,
    }

    if isinstance(bundle, dict):
        for b_slug, b_obj in bundle.items():
            if not isinstance(b_obj, dict):
                continue
            b_cfg = b_obj.get("config") or {}
            arch_mode = str(b_cfg.get("archive_mode") or "")
            pbp_reg = str(b_cfg.get("pbp_regime") or "")
            gm = slug_to_gmeta.get(b_slug)
            if not gm:
                b_gid = b_cfg.get("majestic_game_id")
                gm = all_game_meta.get(int(b_gid)) if b_gid is not None else None
            if not gm:
                continue

            # Synced film eligibility gate
            is_gold_mp4 = (arch_mode == "mp4_gold") or (gm["playback_mode"] == "local")
            is_vlm_synced = (arch_mode == "pbp_v2_3stage_av_led_vlm_synced")
            is_live_yt = (
                arch_mode == "youtube_film"
                and pbp_reg in ("REGIME_A_PARTIAL_FG", "REGIME_B_LIVE_MAKES_ONLY", "REGIME_C_RECLEAGUE_WALLCLOCK")
                and gm["playback_mode"] in ("local", "yt")
            )
            if not (is_gold_mp4 or is_vlm_synced or is_live_yt):
                continue

            pb_mode = "local" if gm["playback_mode"] == "local" else "yt"
            yt_id_val = gm.get("yt_id") or str(b_cfg.get("yt_id") or "").strip() or None
            if pb_mode == "yt" and not yt_id_val:
                continue

            tid_val = gm["team_id"]
            for ev_idx, ev in enumerate(b_obj.get("events") or []):
                if not isinstance(ev, dict) or not ev.get("is_cu"):
                    continue
                if ev.get("is_cv_recovered_miss") or str(ev.get("type") or "").upper() == "MISS":
                    continue
                vid_s = float(ev["splash_s"]) if ev.get("splash_s") is not None else float(ev.get("s") or 0.0)
                if vid_s <= 0.0:
                    continue

                act = str(ev.get("action") or "").strip()
                act_low = act.lower()
                if "missed" in act_low or act_low.startswith("miss "):
                    continue
                desc = str(ev.get("desc") or "").strip()
                desc_low = desc.lower()
                pts_val = int(ev.get("pts_added") or 0)
                hl_score = round(float(ev.get("highlight_score") or 0.0), 1)
                is_and1_ev = bool(ev.get("is_and1"))
                reel_end_ev = ev.get("reel_end_s")
                per_lbl = str(ev.get("period_label") or ev.get("period") or "Game").strip()
                clk_str = _extract_clock_from_event(ev)
                play_id = ev.get("statlog_id") if ev.get("statlog_id") is not None else (ev.get("idx") if ev.get("idx") is not None else ev_idx)
                clip_url = f"/api/clip?game={b_slug}&s={int(round(vid_s))}&dur=11" if pb_mode == "local" else None

                p2_id_val = str(b_cfg.get("yt_part2_id") or "").strip() or None
                ev_yt_id = (
                    p2_id_val
                    if (pb_mode == "yt" and p2_id_val and per_lbl not in ("1st Half", "H1", "1"))
                    else yt_id_val
                )
                src_tier = 0 if is_gold_mp4 else (
                    1 if (is_vlm_synced or b_cfg.get("yt_cv_synced") or ev.get("yt_cv_aligned") or ev.get("vlm_verified")) else 2
                )

                primary_ck = _resolve_bundle_player(tid_val, ev.get("player"))
                assist_ck = _resolve_bundle_player(tid_val, ev.get("assist_player"))

                # Classify primary actor highlight (strictly play-based, zero player/jersey bias)
                cat = None
                is_clutch_kw = any(
                    kw in desc_low
                    for kw in ("buzzer", "miracle", "dagger", "clutch", "go-ahead", "crunch-time", "overtime rejection", "game-tying", "at the horn")
                )
                if "game-winner" in desc_low or "game winner" in desc_low or hl_score >= 128.0:
                    cat = "GAME_WINNER"
                elif "dunk" in desc_low or "above-the-rim" in desc_low:
                    cat = "DUNK" if "dunk" in desc_low else "CLUTCH"
                elif (is_clutch_kw or hl_score >= 75.0 or "charge" in act_low or is_and1_ev) and (pts_val > 0 or "block" in act_low or "steal" in act_low or "charge" in act_low):
                    cat = "CLUTCH"
                elif pts_val == 3 or ("3-pt" in act_low and "made" in act_low):
                    cat = "3PT"
                elif "block" in act_low:
                    cat = "BLOCK"
                elif "steal" in act_low:
                    cat = "STEAL"
                elif pts_val == 2 or ("2-pt" in act_low and "made" in act_low) or "layup" in act_low or "finger-roll" in act_low:
                    cat = "BUCKET"

                vid_s_out = round(vid_s, 1)
                if primary_ck and cat:
                    hl_item = {
                        "game_slug": b_slug,
                        "date": gm["date"],
                        "season_short": gm["season_short"],
                        "opponent": gm["opponent"],
                        "play_id": play_id,
                        "video_s": vid_s_out,
                        "splash_s": vid_s_out,
                        "highlight_score": hl_score,
                        "is_and1": is_and1_ev,
                        "clock_str": clk_str,
                        "period_label": per_lbl,
                        "desc": desc,
                        "category": cat,
                        "pts_val": pts_val,
                        "playback_mode": pb_mode,
                        "yt_id": ev_yt_id,
                        "clip_url": clip_url,
                    }
                    if reel_end_ev is not None:
                        hl_item["reel_end_s"] = round(float(reel_end_ev), 1)
                    player_highlight_candidates[primary_ck].append({
                        "_sort": (src_tier, -hl_score, cat_priority[cat], -pts_val, -gm["season_idx"], -vid_s),
                        "item": hl_item,
                    })

                # Also emit ASSIST highlight for the passer on synced made field goals
                if assist_ck and assist_ck != primary_ck and pts_val >= 2:
                    ast_cat = "GAME_WINNER" if ("game-winner" in desc_low or "game winner" in desc_low or hl_score >= 128.0) else "ASSIST"
                    ast_score = round(max(24.0, hl_score * 0.85), 1)
                    player_highlight_candidates[assist_ck].append({
                        "_sort": (src_tier, -ast_score, cat_priority[ast_cat], -pts_val, -gm["season_idx"], -vid_s),
                        "item": {
                            "game_slug": b_slug,
                            "date": gm["date"],
                            "season_short": gm["season_short"],
                            "opponent": gm["opponent"],
                            "play_id": f"{play_id}_ast",
                            "video_s": vid_s_out,
                            "splash_s": vid_s_out,
                            "highlight_score": ast_score,
                            "is_and1": is_and1_ev,
                            "clock_str": clk_str,
                            "period_label": per_lbl,
                            "desc": desc,
                            "category": ast_cat,
                            "pts_val": pts_val,
                            "playback_mode": pb_mode,
                            "yt_id": ev_yt_id,
                            "clip_url": clip_url,
                        },
                    })

    # Finalize team-level PARTIAL_FG hygiene rollup
    tpts_pf = partial_fg_team_rollup["team_pts"]
    tfgm = partial_fg_team_rollup["team_fgm"]
    trfga = partial_fg_team_rollup["team_raw_fga"]
    tcfga = partial_fg_team_rollup["team_clean_fga"]
    ttpm = partial_fg_team_rollup["team_threepm"]
    tftm = partial_fg_team_rollup["team_ftm"]
    tfta = partial_fg_team_rollup["team_fta"]
    tifga = partial_fg_team_rollup["team_imputed_fga"]
    partial_fg_team_context = {
        "regime": "REGIME_A_PARTIAL_FG",
        "scope": "Holiday 2026 G3 (vs Misfits 2) & G4 (vs Ricecookers OT)",
        "games_count": partial_fg_team_rollup["games_count"],
        "game_ids": partial_fg_team_rollup["game_ids"],
        "game_slugs": partial_fg_team_rollup["game_slugs"],
        "team_logged_fg": f"{tfgm}/{tcfga}",
        "team_raw_logged_fg": f"{tfgm}/{trfga}",
        "team_logged_fg_pct": round(100.0 * tfgm / max(1, tcfga), 1),
        "team_logged_efg_pct": round(100.0 * (tfgm + 0.5 * ttpm) / max(1, tcfga), 1),
        "team_logged_ts_pct": compute_ts_pct(tpts_pf, tcfga, tfta),
        "team_logged_ft": f"{tftm}/{tfta}",
        "orphan_unlogged_team_misses": partial_fg_team_rollup["team_orphan_opp_dreb"],
        "team_imputed_true_fg": f"~{tfgm}/{tifga}",
        "team_imputed_true_fg_pct": round(100.0 * tfgm / max(1, tifga), 1),
        "team_imputed_true_efg_pct": round(100.0 * (tfgm + 0.5 * ttpm) / max(1, tifga), 1),
        "team_imputed_true_ts_pct": compute_ts_pct(tpts_pf, tifga, tfta),
        "per_game": partial_fg_team_rollup["per_game_hygiene"],
    }

    # Pre-build per-player synergy partner lists (using canonical real player names)
    synergy_assisted_by = defaultdict(list)
    synergy_assists_to = defaultdict(list)
    for (passer, scorer), d in assist_duos.items():
        if (
            passer in CANONICAL_PLAYER_META
            and scorer in CANONICAL_PLAYER_META
            and not passer.startswith("INACTIVE::")
            and not scorer.startswith("INACTIVE::")
            and d["assists"] > 0
        ):
            synergy_assists_to[passer].append({"player": scorer, "count": d["assists"]})
            synergy_assisted_by[scorer].append({"player": passer, "count": d["assists"]})
    for k in synergy_assists_to:
        synergy_assists_to[k].sort(key=lambda x: (-x["count"], x["player"]))
    for k in synergy_assisted_by:
        synergy_assisted_by[k].sort(key=lambda x: (-x["count"], x["player"]))

    # Build canonical active player objects & inactive 0-GP entries
    active_players = []
    inactive_roster_entries = []

    all_keys = sorted(set(list(player_rostered_seasons.keys()) + list(player_game_logs.keys())))
    season_order = {s_name: idx for idx, s_name, _, _ in SEASON_TIDS}

    for ck in all_keys:
        glogs = sorted(player_game_logs[ck], key=lambda x: (x["season_idx"], x["date"], x["game_id"]))
        if not glogs or ck.startswith("INACTIVE::"):
            clean_inact = ck.replace("INACTIVE::", "")
            inactive_roster_entries.append({
                "display_name": clean_inact,
                "gp": 0,
                "seasons_rostered": len(player_rostered_seasons[ck]),
                "rostered_season_names": sorted(player_rostered_seasons[ck], key=lambda s: season_order.get(s, 99)),
                "majestic_ids": dict(player_majestic_ids[ck]),
                "raw_aliases": sorted(player_raw_aliases[ck]),
                "note": "0 actual games played across all 96 franchise boxscores & statlogs",
            })
            continue

        # Assert zero duplicate game IDs per player
        gids = [g["game_id"] for g in glogs]
        assert len(gids) == len(set(gids)), f"Duplicate game_id detected for {ck}: {gids}"

        meta = CANONICAL_PLAYER_META[ck]
        gp = len(glogs)
        wins_in_gp = sum(1 for g in glogs if g["won"])
        losses_in_gp = gp - wins_in_gp
        close_grinder_gp = sum(1 for g in glogs if g["is_close_grinder"])
        blowout_gp = sum(1 for g in glogs if g["is_blowout"])

        # Close grinders <= 6 pts margin (`close_grinder_record_str`, `close_grinder_win_pct`)
        cg6_games = [g for g in glogs if g["is_close_grinder_6pt"]]
        cg6_gp = len(cg6_games)
        cg6_w = sum(1 for g in cg6_games if g["won"])
        cg6_l = cg6_gp - cg6_w
        close_grinder_record_str = f"{cg6_w}-{cg6_l}"
        close_grinder_win_pct = round(100.0 * cg6_w / cg6_gp, 1) if cg6_gp > 0 else None

        pts = sum(g["pts"] for g in glogs)
        fgm = sum(g["fgm"] for g in glogs)
        twopm = sum(g["twopm"] for g in glogs)
        threepm = sum(g["threepm"] for g in glogs)
        ftm = sum(g["ftm"] for g in glogs)
        reb = sum(g["reb"] for g in glogs)
        ast = sum(g["ast"] for g in glogs)
        stl = sum(g["stl"] for g in glogs)
        blk = sum(g["blk"] for g in glogs)
        tov = sum(g["tov"] for g in glogs)
        pf = sum(g["pf"] for g in glogs)
        techs = sum(g["techs"] for g in glogs)
        ppr_total = compute_ppr(pts, reb, ast, stl, blk, tov, pf)
        ppr_pg = round(ppr_total / gp, 1)

        game_score_total = round(sum(g["game_score"] for g in glogs), 1)
        game_score_pg = round(game_score_total / gp, 1)
        stocks_total = stl + blk
        stocks_pg = round(stocks_total / gp, 1)

        tov_pg_all = round(tov / gp, 1)
        tov_rel_games = [g for g in glogs if g["tov_reliable"]]
        tov_rel_gp = len(tov_rel_games)
        tov_rel_sum = sum(g["tov"] for g in tov_rel_games)
        topg_reliable = round(tov_rel_sum / tov_rel_gp, 1) if tov_rel_gp > 0 else None
        ast_in_reliable_tov_games = sum(g["ast"] for g in tov_rel_games)
        ast_to_tov_reliable = round(ast_in_reliable_tov_games / tov_rel_sum, 2) if tov_rel_sum > 0 else None

        # Team output share across the specific games this player appeared in
        team_pts_in_gp = sum(g["cu_score"] for g in glogs)
        team_reb_in_gp = sum(team_totals_by_gid[g["game_id"]]["reb"] for g in glogs)
        team_ast_in_gp = sum(team_totals_by_gid[g["game_id"]]["ast"] for g in glogs)
        team_pts_share_in_gp_pct = round(100.0 * pts / max(1, team_pts_in_gp), 1)
        team_reb_share_in_gp_pct = round(100.0 * reb / max(1, team_reb_in_gp), 1)
        team_ast_share_in_gp_pct = round(100.0 * ast / max(1, team_ast_in_gp), 1)

        on_roster_net_diff_total = sum(g["cu_score"] - g["opp_score"] for g in glogs)
        on_roster_net_diff_pg = round(on_roster_net_diff_total / gp, 1)

        sec_games = [g for g in glogs if g["seconds_played"] > 0]
        sec_gp = len(sec_games)
        sec_tot = sum(g["seconds_played"] for g in sec_games)

        # Jerseys worn ordered with primary_jersey first
        primary_j = meta["primary_jersey"]
        seen_jerseys = [primary_j] if primary_j else []
        for g in glogs:
            if g["jersey"] and g["jersey"] not in seen_jerseys:
                seen_jerseys.append(g["jersey"])

        active_season_names = sorted({g["season"] for g in glogs}, key=lambda s: season_order[s])

        # Per-season breakdown
        by_season = defaultdict(list)
        for g in glogs:
            by_season[g["season_idx"]].append(g)

        season_stats = []
        for s_idx in sorted(by_season.keys()):
            sg = by_season[s_idx]
            sgp = len(sg)
            sw = sum(1 for x in sg if x["won"])
            sl = sgp - sw
            s_pts = sum(x["pts"] for x in sg)
            s_fgm = sum(x["fgm"] for x in sg)
            s_2pm = sum(x["twopm"] for x in sg)
            s_3pm = sum(x["threepm"] for x in sg)
            s_ftm = sum(x["ftm"] for x in sg)
            s_reb = sum(x["reb"] for x in sg)
            s_ast = sum(x["ast"] for x in sg)
            s_stl = sum(x["stl"] for x in sg)
            s_blk = sum(x["blk"] for x in sg)
            s_tov = sum(x["tov"] for x in sg)
            s_pf = sum(x["pf"] for x in sg)
            s_ppr = compute_ppr(s_pts, s_reb, s_ast, s_stl, s_blk, s_tov, s_pf)
            s_sec_g = [x for x in sg if x["seconds_played"] > 0]
            s_mpg = round(sum(x["seconds_played"] for x in s_sec_g) / 60.0 / len(s_sec_g), 1) if s_sec_g else None
            s_jerseys = []
            for x in sg:
                if x["jersey"] and x["jersey"] not in s_jerseys:
                    s_jerseys.append(x["jersey"])

            pfg_sg = [x for x in sg if x["is_partial_fg"]]
            if pfg_sg:
                p_pts = sum(x["pts"] for x in pfg_sg)
                p_fgm = sum(x["fgm"] for x in pfg_sg)
                p_cfga = sum(x["clean_fga"] for x in pfg_sg)
                p_3pm = sum(x["threepm"] for x in pfg_sg)
                p_c3pa = sum(x["clean_threepa"] for x in pfg_sg)
                p_ftm = sum(x["ftm"] for x in pfg_sg)
                p_fta = sum(x["fta"] for x in pfg_sg)
                tracked_partial_fg = {
                    "gp": len(pfg_sg),
                    "fg": f"{p_fgm}/{p_cfga}",
                    "fg_pct": round(100.0 * p_fgm / max(1, p_cfga), 1) if p_cfga > 0 else None,
                    "three_pt": f"{p_3pm}/{p_c3pa}",
                    "three_pct": round(100.0 * p_3pm / max(1, p_c3pa), 1) if p_c3pa > 0 else None,
                    "ft": f"{p_ftm}/{p_fta}",
                    "efg_pct": compute_efg_pct(p_fgm, p_3pm, p_cfga),
                    "ts_pct": compute_ts_pct(p_pts, p_cfga, p_fta),
                }
            else:
                tracked_partial_fg = None

            season_stats.append({
                "season_idx": s_idx,
                "season": sg[0]["season"],
                "season_short": sg[0]["season_short"],
                "team_id": sg[0]["team_id"],
                "team_name": sg[0]["team_name"],
                "division": sg[0]["division"],
                "jerseys_worn": s_jerseys,
                "gp": sgp,
                "wins_in_gp": sw,
                "losses_in_gp": sl,
                "record": f"{sw}-{sl}",
                "pts": s_pts,
                "ppg": round(s_pts / sgp, 1),
                "fgm": s_fgm,
                "twopm": s_2pm,
                "threepm": s_3pm,
                "ftm": s_ftm,
                "reb": s_reb,
                "rpg": round(s_reb / sgp, 1),
                "ast": s_ast,
                "apg": round(s_ast / sgp, 1),
                "stl": s_stl,
                "blk": s_blk,
                "tov": s_tov,
                "pf": s_pf,
                "ppr_total": s_ppr,
                "ppr_pg": round(s_ppr / sgp, 1),
                "pts_per_fgm": round(s_pts / s_fgm, 2) if s_fgm > 0 else None,
                "tracked_mpg": s_mpg,
                "pbp_regimes": sorted({x["pbp_regime"] for x in sg}),
                "tracked_partial_fg": tracked_partial_fg,
            })

        # Honest Shooting Regime Split (`tracked_shot_regime_stats` strictly over PARTIAL_FG games)
        pfg_games = [g for g in glogs if g["is_partial_fg"]]
        if pfg_games:
            pf_fgm = sum(g["fgm"] for g in pfg_games)
            pf_raw_fga = sum(g["raw_fga"] for g in pfg_games)
            pf_clean_fga = sum(g["clean_fga"] for g in pfg_games)
            pf_2pm = sum(g["twopm"] for g in pfg_games)
            pf_clean_2pa = sum(g["clean_twopa"] for g in pfg_games)
            pf_3pm = sum(g["threepm"] for g in pfg_games)
            pf_raw_3pa = sum(g["raw_threepa"] for g in pfg_games)
            pf_clean_3pa = sum(g["clean_threepa"] for g in pfg_games)
            pf_ftm = sum(g["ftm"] for g in pfg_games)
            pf_fta = sum(g["fta"] for g in pfg_games)
            pf_pts = sum(g["pts"] for g in pfg_games)
            ts_pct_tracked = compute_ts_pct(pf_pts, pf_clean_fga, pf_fta)
            efg_pct_tracked = compute_efg_pct(pf_fgm, pf_3pm, pf_clean_fga)
            ts_tracked_gp = len(pfg_games) if (pf_clean_fga + pf_fta) > 0 else 0
            ts_tracked_summary = (
                f"{pf_fgm}/{pf_clean_fga} FG, {pf_3pm}/{pf_clean_3pa} 3P, {pf_ftm}/{pf_fta} FT ({len(pfg_games)}G)"
                if (pf_clean_fga + pf_fta) > 0
                else None
            )
            tracked_shot_regime_stats = {
                "has_tracked_attempts": (pf_clean_fga + pf_fta) > 0,
                "regime": "REGIME_A_PARTIAL_FG",
                "games_scope": "Holiday 2026 G3 & G4",
                "gp": len(pfg_games),
                "ts_tracked_gp": ts_tracked_gp,
                "game_ids": [g["game_id"] for g in pfg_games],
                "game_slugs": [g["game_slug"] for g in pfg_games],
                "pts": pf_pts,
                "fgm": pf_fgm,
                "raw_fga": pf_raw_fga,
                "clean_fga": pf_clean_fga,
                "logged_fg_str": f"{pf_fgm}/{pf_clean_fga}",
                "logged_fg_pct": round(100.0 * pf_fgm / pf_clean_fga, 1) if pf_clean_fga > 0 else None,
                "logged_efg_pct": efg_pct_tracked,
                "efg_pct_tracked": efg_pct_tracked,
                "ts_pct_tracked": ts_pct_tracked,
                "ts_tracked_summary": ts_tracked_summary,
                "twopm": pf_2pm,
                "clean_twopa": pf_clean_2pa,
                "logged_two_pct": round(100.0 * pf_2pm / pf_clean_2pa, 1) if pf_clean_2pa > 0 else None,
                "threepm": pf_3pm,
                "raw_threepa": pf_raw_3pa,
                "clean_threepa": pf_clean_3pa,
                "logged_three_str": f"{pf_3pm}/{pf_clean_3pa}",
                "logged_three_pct": round(100.0 * pf_3pm / pf_clean_3pa, 1) if pf_clean_3pa > 0 else None,
                "ftm": pf_ftm,
                "fta": pf_fta,
                "logged_ft_str": f"{pf_ftm}/{pf_fta}",
                "logged_ft_pct": round(100.0 * pf_ftm / pf_fta, 1) if pf_fta > 0 else None,
                "film_verified_note": meta.get("film_verified_note"),
                "team_imputed_efg_pct_context": partial_fg_team_context["team_imputed_true_efg_pct"],
                "team_imputed_ts_pct_context": partial_fg_team_context["team_imputed_true_ts_pct"],
            }
        else:
            ts_pct_tracked = None
            efg_pct_tracked = None
            ts_tracked_gp = 0
            ts_tracked_summary = None
            tracked_shot_regime_stats = {
                "has_tracked_attempts": False,
                "regime": "MAKES_ONLY",
                "games_scope": "0 PARTIAL_FG appearances (all career games are makes-only)",
                "gp": 0,
                "ts_tracked_gp": 0,
                "logged_fg_str": None,
                "logged_fg_pct": None,
                "logged_efg_pct": None,
                "efg_pct_tracked": None,
                "ts_pct_tracked": None,
                "ts_tracked_summary": None,
                "logged_three_str": None,
                "logged_three_pct": None,
                "logged_ft_str": None,
                "logged_ft_pct": None,
                "film_verified_note": meta.get("film_verified_note"),
                "team_imputed_efg_pct_context": None,
                "team_imputed_ts_pct_context": None,
            }

        # 10-Game Local 1080p Film-Analyzed Shooting Rollup (`film_shot_stats_10g` & primary `*_film` display fields)
        film_glogs = [g for g in glogs if g["is_film_10g"]]
        pr_10g = film_rollup_by_ck.get(ck)
        if film_glogs:
            f10_gp = len(film_glogs)
            f10_pts = sum(g["pts"] for g in film_glogs)
            f10_fgm = sum(g["fgm"] for g in film_glogs)
            f10_2pm = sum(g["twopm"] for g in film_glogs)
            f10_3pm = sum(g["threepm"] for g in film_glogs)
            f10_ftm = sum(g["ftm"] for g in film_glogs)
            f10_slugs = [g["game_slug"] for g in film_glogs]

            sum_g_3pa = sum(g["film_threepa"] for g in film_glogs)
            sum_g_2pa = sum(g["film_twopa"] for g in film_glogs)
            sum_g_fga = sum(g["film_fga"] for g in film_glogs)
            sum_g_fta = sum(g["film_fta"] for g in film_glogs)
            sum_g_log_m = sum(g["film_logged_misses"] for g in film_glogs)
            sum_g_cv_m = sum(g["film_cv_misses"] for g in film_glogs)

            if pr_10g:
                f10_3pa = max(f10_3pm, sum_g_3pa, int(pr_10g.get("threepa") or 0))
                f10_2pa = max(f10_2pm, sum_g_2pa, int(pr_10g.get("twopa") or 0))
                f10_fga = max(f10_fgm, f10_2pa + f10_3pa, sum_g_fga, int(pr_10g.get("fga") or 0))
                f10_2pa = max(f10_2pm, f10_fga - f10_3pa)
                f10_fta = max(f10_ftm, sum_g_fta, int(pr_10g.get("fta") or 0))
                f10_log_m = max(sum_g_log_m, int(pr_10g.get("logged_misses") or 0))
                f10_cv_m = max(sum_g_cv_m, int(pr_10g.get("cv_recovered_misses") or 0))
            else:
                f10_3pa = max(f10_3pm, sum_g_3pa)
                f10_2pa = max(f10_2pm, sum_g_2pa)
                f10_fga = max(f10_fgm, f10_2pa + f10_3pa, sum_g_fga)
                f10_2pa = max(f10_2pm, f10_fga - f10_3pa)
                f10_fta = max(f10_ftm, sum_g_fta)
                f10_log_m = sum_g_log_m
                f10_cv_m = sum_g_cv_m

            # Anti-fake-100%+ TS% gate: require real film misses or genuine small-sample <=2 FGA on analyzed film
            has_valid_film_sample = ((f10_fga + 0.44 * f10_fta) > 0) and (
                (f10_log_m + f10_cv_m + max(0, f10_fga - f10_fgm)) > 0 or (1 <= f10_fga <= 2)
            )
            if has_valid_film_sample:
                fg_pct_film = round(100.0 * f10_fgm / f10_fga, 1) if f10_fga > 0 else None
                two_pct_film = round(100.0 * f10_2pm / f10_2pa, 1) if f10_2pa > 0 else None
                three_pct_film = round(100.0 * f10_3pm / f10_3pa, 1) if f10_3pa > 0 else None
                ft_pct_film = round(100.0 * f10_ftm / f10_fta, 1) if f10_fta > 0 else None
                efg_pct_film = compute_efg_pct(f10_fgm, f10_3pm, f10_fga) if f10_fga > 0 else None
                ts_pct_film = compute_ts_pct(f10_pts, f10_fga, f10_fta)
            else:
                fg_pct_film = two_pct_film = three_pct_film = ft_pct_film = efg_pct_film = ts_pct_film = None

            film_shooting_gp = f10_gp if (f10_fga + f10_fta) > 0 else 0
            if film_shooting_gp > 0 and fg_pct_film is not None:
                tp_clause = f"{f10_3pm}/{f10_3pa} 3P ({three_pct_film:.1f}%)" if three_pct_film is not None else f"{f10_3pm}/{f10_3pa} 3P"
                film_shooting_summary = (
                    f"{f10_fgm}/{f10_fga} FG ({fg_pct_film:.1f}%), {tp_clause}, "
                    f"{f10_ftm}/{f10_fta} FT across {f10_gp} filmed game{'s' if f10_gp != 1 else ''}"
                )
            else:
                film_shooting_summary = None

            film_shot_stats_10g = {
                "film_gp": f10_gp,
                "pts": f10_pts,
                "fgm": f10_fgm,
                "fga": f10_fga,
                "fg_str": f"{f10_fgm}/{f10_fga}",
                "fg_pct": fg_pct_film,
                "twopm": f10_2pm,
                "twopa": f10_2pa,
                "two_str": f"{f10_2pm}/{f10_2pa}",
                "two_pct": two_pct_film,
                "threepm": f10_3pm,
                "threepa": f10_3pa,
                "three_str": f"{f10_3pm}/{f10_3pa}",
                "three_pct": three_pct_film,
                "ftm": f10_ftm,
                "fta": f10_fta,
                "ft_str": f"{f10_ftm}/{f10_fta}",
                "ft_pct": ft_pct_film,
                "efg_pct": efg_pct_film,
                "ts_pct": ts_pct_film,
                "logged_misses": f10_log_m,
                "cv_recovered_misses": f10_cv_m,
                "game_slugs": f10_slugs,
            }
        else:
            ts_pct_film = None
            efg_pct_film = None
            fg_pct_film = None
            three_pct_film = None
            film_shooting_gp = 0
            film_shooting_summary = None
            film_shot_stats_10g = None

        # Championship Rings & Finals Participation
        championships_won = []
        for c_tid in (532, 442, 1767):
            c_info = CHAMPIONSHIP_SEASONS[c_tid]
            s_games_in_champ = [g for g in glogs if g["team_id"] == c_tid]
            if s_games_in_champ:
                f_gid = c_info["championship_game_id"]
                f_meta = all_game_meta[f_gid]
                fg_row = next((g for g in s_games_in_champ if g["game_id"] == f_gid), None)
                championships_won.append({
                    "season": c_info["season"],
                    "season_short": c_info["season_short"],
                    "division": c_info["division"],
                    "finals_game_id": f_gid,
                    "finals_slug": f_meta["game_slug"],
                    "played_in_finals": fg_row is not None,
                    "finals_statline": (
                        f"{fg_row['pts']} PTS, {fg_row['reb']} REB, {fg_row['ast']} AST"
                        if fg_row is not None
                        else None
                    ),
                })
        championship_rings_count = len(championships_won)
        finals_appearances_count = sum(1 for g in glogs if g["game_id"] in FINALS_GAME_IDS)

        # Career Highs with Deep-Link Metadata
        def build_career_high(stat_key):
            best = max(
                glogs,
                key=lambda g: (g[stat_key], 1 if g["won"] else 0, g["ppr"], g["pts"], g["date"]),
            )
            val = best[stat_key]
            if val <= 0 and stat_key != "ppr":
                return {
                    "val": 0,
                    "tie_count": 0,
                    "date": None,
                    "season": None,
                    "opponent": None,
                    "score_str": None,
                    "game_id": None,
                    "game_slug": None,
                }
            ties = sum(1 for g in glogs if g[stat_key] == val)
            return {
                "val": val,
                "tie_count": ties,
                "date": best["date"],
                "season": best["season"],
                "season_short": best["season_short"],
                "season_idx": best["season_idx"],
                "team_name": best["team_name"],
                "opponent": best["opponent"],
                "score_str": best["score_str"],
                "won": best["won"],
                "game_id": best["game_id"],
                "game_slug": best["game_slug"],
                "statline_summary": f"{best['pts']} PTS, {best['reb']} REB, {best['ast']} AST",
            }

        career_highs = {
            "pts": build_career_high("pts"),
            "threepm": build_career_high("threepm"),
            "reb": build_career_high("reb"),
            "ast": build_career_high("ast"),
            "stl": build_career_high("stl"),
            "blk": build_career_high("blk"),
            "ppr": build_career_high("ppr"),
            "game_score": build_career_high("game_score"),
        }

        double_digit_pts_gp = sum(1 for g in glogs if g["pts"] >= 10)
        double_doubles = sum(
            1
            for g in glogs
            if sum(1 for v in (g["pts"], g["reb"], g["ast"], g["stl"], g["blk"]) if v >= 10) >= 2
        )
        triple_doubles = sum(
            1
            for g in glogs
            if sum(1 for v in (g["pts"], g["reb"], g["ast"], g["stl"], g["blk"]) if v >= 10) >= 3
        )
        twenty_pt_games = sum(1 for g in glogs if g["pts"] >= 20)
        thirty_pt_games = sum(1 for g in glogs if g["pts"] >= 30)

        def _format_game_log_item(g):
            return {
                "game_id": g["game_id"],
                "game_slug": g["game_slug"],
                "date": g["date"],
                "season_short": g["season_short"],
                "team_name": g["team_name"],
                "opponent": g["opponent"],
                "won": g["won"],
                "score_str": g["score_str"],
                "pts": g["pts"],
                "reb": g["reb"],
                "ast": g["ast"],
                "stl": g["stl"],
                "blk": g["blk"],
                "tov": g["tov"],
                "pf": g["pf"],
                "threepm": g["threepm"],
                "twopm": g["twopm"],
                "ftm": g["ftm"],
                "fg_str": g["fg_str"],
                "three_str": g["three_str"],
                "efg_pct": g["efg_pct"],
                "ts_pct": g["ts_pct"],
                "is_film_10g": g["is_film_10g"],
                "ppr": g["ppr"],
                "game_score": g["game_score"],
                "is_championship": g["is_championship"],
                "playback_mode": g["playback_mode"],
                "yt_id": g["yt_id"],
            }

        game_log_newest_first = [
            _format_game_log_item(g)
            for g in sorted(glogs, key=lambda x: (x["date"], x["season_idx"], x["game_id"]), reverse=True)
        ]
        best_games_top8 = [
            _format_game_log_item(g)
            for g in sorted(
                glogs,
                key=lambda x: (-x["game_score"], -x["ppr"], -x["pts"], -int(x["won"]), x["date"]),
            )[:8]
        ]

        # Select up to 12 deduplicated synced video highlights (prioritizing Gold 1080p MP4 & VLM-verified clips)
        cand_highlights = sorted(player_highlight_candidates.get(ck, []), key=lambda c: c["_sort"])
        top_highlights = []
        seen_hl_keys = set()
        for ch in cand_highlights:
            it = ch["item"]
            dedup_key = (it["game_slug"], int(round(float(it["video_s"]))), it["category"] == "ASSIST")
            if dedup_key in seen_hl_keys:
                continue
            seen_hl_keys.add(dedup_key)
            top_highlights.append(it)
            if len(top_highlights) >= 12:
                break

        advanced_analytics = {
            "game_score_total": game_score_total,
            "game_score_pg": game_score_pg,
            "game_score_methodology": (
                "Exact Hollinger Game Score on Regime A (Holiday '26 G3 & G4); adapted makes-only Game Score "
                "(pts + 0.7*reb + 0.7*ast + stl + 0.7*blk - 0.4*pf - tov_reliable_only) on Regimes B/C/D."
            ),
            "ppr_total": ppr_total,
            "ppr_pg": ppr_pg,
            "stocks_total": stocks_total,
            "stocks_pg": stocks_pg,
            "team_pts_share_in_gp_pct": team_pts_share_in_gp_pct,
            "team_reb_share_in_gp_pct": team_reb_share_in_gp_pct,
            "team_ast_share_in_gp_pct": team_ast_share_in_gp_pct,
            "on_roster_net_diff_total": on_roster_net_diff_total,
            "on_roster_net_diff_pg": on_roster_net_diff_pg,
            "close_grinder_record_str": close_grinder_record_str,
            "close_grinder_win_pct": close_grinder_win_pct,
            "double_digit_pts_gp": double_digit_pts_gp,
            "twenty_pt_games": twenty_pt_games,
            "thirty_pt_games": thirty_pt_games,
            "double_doubles": double_doubles,
            "synergy_partners": {
                "assisted_by": synergy_assisted_by.get(ck, []),
                "assists_to": synergy_assists_to.get(ck, []),
            },
        }

        active_players.append({
            "player_id": meta["player_id"],
            "display_name": ck,
            "label": f"#{primary_j} {ck}",
            "primary_jersey": primary_j,
            "all_jerseys": seen_jerseys,
            "roster_tier": meta["roster_tier"],
            "roster_tier_label": TIER_LABELS[meta["roster_tier"]],
            "role": meta["role"],
            "active_holiday_2026": ("Holiday 2026" in active_season_names),
            "seasons_played": len(active_season_names),
            "seasons_rostered": len(player_rostered_seasons[ck]),
            "first_season": active_season_names[0],
            "last_season": active_season_names[-1],
            "season_names": active_season_names,
            "majestic_ids": dict(player_majestic_ids[ck]),
            "raw_aliases": sorted(player_raw_aliases[ck]),
            "gp": gp,
            "wins_in_gp": wins_in_gp,
            "losses_in_gp": losses_in_gp,
            "record_str": f"{wins_in_gp}-{losses_in_gp}",
            "win_pct": round(100.0 * wins_in_gp / gp, 1),
            "close_grinder_gp": close_grinder_gp,
            "close_grinder_record_str": close_grinder_record_str,
            "close_grinder_win_pct": close_grinder_win_pct,
            "blowout_gp": blowout_gp,
            "pts": pts,
            "ppg": round(pts / gp, 1),
            "fgm": fgm,
            "twopm": twopm,
            "threepm": threepm,
            "ftm": ftm,
            "reb": reb,
            "rpg": round(reb / gp, 1),
            "ast": ast,
            "apg": round(ast / gp, 1),
            "stl": stl,
            "spg": round(stl / gp, 1),
            "blk": blk,
            "bpg": round(blk / gp, 1),
            "stocks_total": stocks_total,
            "stocks_pg": stocks_pg,
            "tov": tov,
            "tov_pg_all": tov_pg_all,
            "tov_reliable_gp": tov_rel_gp,
            "tov_in_reliable_games": tov_rel_sum,
            "topg_reliable": topg_reliable,
            "ast_in_reliable_tov_games": ast_in_reliable_tov_games,
            "ast_to_tov_reliable": ast_to_tov_reliable,
            "pf": pf,
            "pfpg": round(pf / gp, 1),
            "techs": techs,
            "ppr_total": ppr_total,
            "ppr_pg": ppr_pg,
            "game_score_total": game_score_total,
            "game_score_pg": game_score_pg,
            "pts_per_fgm": round(pts / fgm, 2) if fgm > 0 else None,
            "three_point_rate_of_fgm": round(100.0 * threepm / fgm, 1) if fgm > 0 else None,
            "ft_pts_share_pct": round(100.0 * ftm / pts, 1) if pts > 0 else None,
            "ts_pct_tracked": ts_pct_tracked,
            "efg_pct_tracked": efg_pct_tracked,
            "ts_tracked_gp": ts_tracked_gp,
            "ts_tracked_summary": ts_tracked_summary,
            "ts_pct_film": ts_pct_film,
            "efg_pct_film": efg_pct_film,
            "fg_pct_film": fg_pct_film,
            "three_pct_film": three_pct_film,
            "film_shooting_gp": film_shooting_gp,
            "film_shooting_summary": film_shooting_summary,
            "tracked_minutes_gp": sec_gp,
            "tracked_seconds_total": sec_tot,
            "tracked_mpg": round((sec_tot / 60.0) / sec_gp, 1) if sec_gp > 0 else None,
            "double_digit_pts_gp": double_digit_pts_gp,
            "double_doubles": double_doubles,
            "triple_doubles": triple_doubles,
            "twenty_pt_games": twenty_pt_games,
            "thirty_pt_games": thirty_pt_games,
            "championship_rings_count": championship_rings_count,
            "championships_won": championships_won,
            "finals_appearances_count": finals_appearances_count,
            "badges": [],
            "advanced_analytics": advanced_analytics,
            "tracked_shot_regime_stats": tracked_shot_regime_stats,
            "film_shot_stats_10g": film_shot_stats_10g,
            "career_highs": career_highs,
            "season_stats": season_stats,
            "best_games": best_games_top8,
            "game_log": game_log_newest_first,
            "top_highlights": top_highlights,
            "permanent_traits": meta["permanent_traits"],
            "biometric_anchors": meta["biometric_anchors"],
        })

    # ANTI-SYCOPHANCY RULE D1: Deterministic sort strictly by (career_gp DESC, career_pts DESC, display_name ASC)
    active_players.sort(key=lambda p: (-p["gp"], -p["pts"], p["display_name"]))
    for rank_idx, p in enumerate(active_players, 1):
        p["rank"] = rank_idx

    player_by_name = {p["display_name"]: p for p in active_players}

    # Compute strictly deterministic, rule-based `badges[]` uniformly across all 28 active players
    # 1. Finals Top Performers across the 3 Championship Finals games (gid in 1591, 1353, 5211)
    finals_top_performers = defaultdict(list)
    for c_tid in (532, 442, 1767):
        c_info = CHAMPIONSHIP_SEASONS[c_tid]
        f_gid = c_info["championship_game_id"]
        cands = []
        for ck_p, glogs_p in player_game_logs.items():
            if ck_p in player_by_name:
                for g in glogs_p:
                    if g["game_id"] == f_gid:
                        cands.append((ck_p, g))
        if cands:
            top_ck, top_g = max(cands, key=lambda x: (x[1]["game_score"], x[1]["ppr"], x[1]["pts"]))
            finals_top_performers[top_ck].append({
                "season_short": c_info["season_short"],
                "opponent": c_info["finals_opponent"],
                "statline": f"{top_g['pts']} PTS, {top_g['reb']} REB, {top_g['ast']} AST ({top_g['game_score']} GmSc)",
            })

    # 2. All-Time Franchise #1 Statistical Leaders
    alltime_stat_defs = [
        ("gp", "GP", lambda p: f"{p['gp']} GP"),
        ("pts", "PTS", lambda p: f"{p['pts']:,} PTS"),
        ("reb", "REB", lambda p: f"{p['reb']:,} REB"),
        ("ast", "AST", lambda p: f"{p['ast']:,} AST"),
        ("threepm", "3PM", lambda p: f"{p['threepm']:,} 3PM"),
        ("stl", "STL", lambda p: f"{p['stl']} STL"),
        ("blk", "BLK", lambda p: f"{p['blk']} BLK"),
    ]
    alltime_leaders_by_player = defaultdict(list)
    for st_key, st_lbl, fmt_fn in alltime_stat_defs:
        max_v = max(p[st_key] for p in active_players)
        if max_v > 0:
            for p in active_players:
                if p[st_key] == max_v:
                    lbl = f"#1 All-Time GP ({p['gp']})" if st_key == "gp" else f"#1 All-Time {st_lbl}"
                    alltime_leaders_by_player[p["display_name"]].append({
                        "id": f"alltime_1_{st_key}",
                        "icon": "🥇",
                        "label": lbl,
                        "tier": "gold",
                        "detail": f"Franchise all-time leader with {fmt_fn(p)} across {p['gp']} career games",
                    })

    # 3. Season Statistical Leaders across the 13 CU seasons (min 3 GP in season)
    season_leader_counts = {
        "pts": defaultdict(list),
        "reb": defaultdict(list),
        "ast": defaultdict(list),
    }
    for s_idx, s_name, s_short, _ in SEASON_TIDS:
        eligible_s = []
        for p in active_players:
            s_entry = next((ss for ss in p["season_stats"] if ss["season_idx"] == s_idx and ss["gp"] >= 3), None)
            if s_entry:
                eligible_s.append((p["display_name"], s_entry))
        if not eligible_s:
            continue
        for st_key in ("pts", "reb", "ast"):
            best_val = max(se[st_key] for _, se in eligible_s)
            if best_val > 0:
                for p_nm, se in eligible_s:
                    if se[st_key] == best_val:
                        season_leader_counts[st_key][p_nm].append(f"{s_short} ({se[st_key]} {st_key.upper()})")

    # 4. Single-game franchise record highs
    max_sg_pts = max(p["career_highs"]["pts"]["val"] for p in active_players)
    max_sg_3pm = max(p["career_highs"]["threepm"]["val"] for p in active_players)
    max_sg_reb = max(p["career_highs"]["reb"]["val"] for p in active_players)
    max_sg_ast = max(p["career_highs"]["ast"]["val"] for p in active_players)

    film_verified_badges_map = {
        "Shane Hoffman": {
            "id": "film_ot_game_winner_g4",
            "icon": "🚨",
            "label": "OT Game-Winner (Holiday '26 G4)",
            "tier": "blue",
            "detail": "Rainbow 3PT game-winner in Overtime to beat Ricecookers 66-63 (1080p film s=4372)",
        },
        "Christian Raslowsky": {
            "id": "film_buzzer_tying_3pt_g4",
            "icon": "🚨",
            "label": "Buzzer-Tying 3PT (Holiday '26 G4)",
            "tier": "blue",
            "detail": "Coast-to-coast regulation buzzer 3PT to tie Ricecookers 61-61 and force OT (1080p film s=4053)",
        },
        "Adam Fecteau": {
            "id": "film_above_rim_dunker",
            "icon": "🚀",
            "label": "1080p Above-the-Rim Dunker",
            "tier": "blue",
            "detail": "Calibrated 10'4.5\" above-the-rim dunk attempt vs Treez & 9'8.5\" buzzer finish vs Misfits 2",
        },
    }

    for p in active_players:
        nm = p["display_name"]
        b_list = []

        # Badge 1: Championship Rings
        rings = p["championship_rings_count"]
        if rings > 0:
            s_list_str = ", ".join(c["season_short"] for c in p["championships_won"])
            b_list.append({
                "id": f"champion_{rings}x",
                "icon": "🏆",
                "label": f"{rings}× Champion" if rings >= 2 else "Champion",
                "tier": "gold",
                "detail": f"Campbell United Championship Roster: {s_list_str}",
            })

        # Badge 2: Finals Top Performer
        if nm in finals_top_performers:
            ftp = finals_top_performers[nm]
            b_list.append({
                "id": "finals_top_performer",
                "icon": "👑",
                "label": f"{len(ftp)}× Finals Top Performer" if len(ftp) > 1 else "Finals Top Performer",
                "tier": "gold",
                "detail": "; ".join(f"{x['season_short']} vs {x['opponent']}: {x['statline']}" for x in ftp),
            })

        # Badge 3: All-Time Franchise Leaders
        b_list.extend(alltime_leaders_by_player.get(nm, []))

        # Badge 4: Season Statistical Leaders (min 3 GP) + Official Majestic Division Stat Leaders
        for st_key, lbl_word in (("pts", "Scoring"), ("reb", "Rebound"), ("ast", "Assist")):
            wins_s = season_leader_counts[st_key].get(nm, [])
            if wins_s:
                cnt = len(wins_s)
                b_list.append({
                    "id": f"season_leader_{st_key}",
                    "icon": "🎖️",
                    "label": f"{cnt}× Season {lbl_word} Leader" if cnt >= 2 else f"Season {lbl_word} Leader",
                    "tier": "silver",
                    "detail": ", ".join(wins_s),
                })
        if nm in OFFICIAL_MAJESTIC_DIVISION_TITLES:
            div_t = OFFICIAL_MAJESTIC_DIVISION_TITLES[nm]
            b_list.append({
                "id": "official_majestic_division_leader",
                "icon": "🎖️",
                "label": (
                    f"{len(div_t)}× Official Division Leader"
                    if len(div_t) >= 2
                    else f"Official Division {div_t[0]['stat']} Leader"
                ),
                "tier": "silver",
                "detail": "; ".join(f"{t['season_short']} {t['division']} #1 {t['stat']} ({t['val']})" for t in div_t),
            })

        # Badge 5: Objective Milestone & Film-Verified Badges
        if p["pts"] >= 1000:
            b_list.append({
                "id": "club_1000_pts",
                "icon": "💎",
                "label": "1,000+ PT Club",
                "tier": "gold",
                "detail": f"{p['pts']:,} career PTS across {p['gp']} games",
            })
        if p["thirty_pt_games"] > 0:
            ch_pts = p["career_highs"]["pts"]
            b_list.append({
                "id": "club_30pt_game",
                "icon": "🔥",
                "label": "30+ PT Game Club",
                "tier": "blue",
                "detail": f"{p['thirty_pt_games']}× 30+ PT game(s) — high of {ch_pts['val']} PTS vs {ch_pts['opponent']} ({ch_pts['season_short']})",
            })
        if p["career_highs"]["pts"]["val"] == max_sg_pts:
            ch = p["career_highs"]["pts"]
            b_list.append({
                "id": "record_single_game_pts",
                "icon": "⚡",
                "label": f"Franchise PTS Record ({max_sg_pts} PTS)",
                "tier": "emerald",
                "detail": f"{max_sg_pts} PTS vs {ch['opponent']} ({ch['date']}, {ch['season_short']})",
            })
        if p["career_highs"]["threepm"]["val"] == max_sg_3pm:
            ch = p["career_highs"]["threepm"]
            b_list.append({
                "id": "record_single_game_3pm",
                "icon": "🎯",
                "label": f"Franchise 3PT Record ({max_sg_3pm} 3PM)",
                "tier": "emerald",
                "detail": f"{max_sg_3pm} 3PM vs {ch['opponent']} ({ch['date']}, {ch['season_short']})",
            })
        if p["career_highs"]["reb"]["val"] == max_sg_reb:
            ch = p["career_highs"]["reb"]
            b_list.append({
                "id": "record_single_game_reb",
                "icon": "💪",
                "label": f"Franchise REB Record ({max_sg_reb} REB)",
                "tier": "emerald",
                "detail": f"{max_sg_reb} REB vs {ch['opponent']} ({ch['date']}, {ch['season_short']})",
            })
        if p["career_highs"]["ast"]["val"] == max_sg_ast:
            ch = p["career_highs"]["ast"]
            b_list.append({
                "id": "record_single_game_ast",
                "icon": "🧠",
                "label": f"Franchise AST Record ({max_sg_ast} AST)",
                "tier": "emerald",
                "detail": f"{max_sg_ast} AST vs {ch['opponent']} ({ch['date']}, {ch['season_short']})",
            })
        if p["triple_doubles"] > 0:
            b_list.append({
                "id": "triple_double_club",
                "icon": "🌟",
                "label": "Triple-Double Club",
                "tier": "gold",
                "detail": f"{p['triple_doubles']} career triple-double",
            })
        if p["double_doubles"] > 0:
            dd = p["double_doubles"]
            b_list.append({
                "id": "double_double_club",
                "icon": "📊",
                "label": f"Double-Double Club ({dd}×)" if dd >= 2 else "Double-Double Club",
                "tier": "emerald",
                "detail": f"{dd} career double-double{'s' if dd != 1 else ''}",
            })
        if nm in film_verified_badges_map:
            b_list.append(film_verified_badges_map[nm])

        p["badges"] = b_list

    # Build Franchise Records, Milestones & 2-Man Assist Synergy
    all_single_game_perfs = []
    for ck, glogs in player_game_logs.items():
        if ck.startswith("INACTIVE::") or ck not in player_by_name:
            continue
        p_obj = player_by_name[ck]
        for g in glogs:
            all_single_game_perfs.append({
                "player_id": p_obj["player_id"],
                "display_name": ck,
                "primary_jersey": p_obj["primary_jersey"],
                "jersey_worn": g["jersey"] or p_obj["primary_jersey"],
                **g,
            })

    def top_single_game(stat_key, top_n=10):
        ranked = sorted(
            [x for x in all_single_game_perfs if x[stat_key] > 0],
            key=lambda x: (-x[stat_key], -x["ppr"], -x["pts"], x["date"], x["display_name"]),
        )[:top_n]
        return [
            {
                "rank": idx,
                "val": r[stat_key],
                "player_id": r["player_id"],
                "display_name": r["display_name"],
                "jersey": r["jersey_worn"],
                "date": r["date"],
                "season": r["season"],
                "season_short": r["season_short"],
                "team_name": r["team_name"],
                "opponent": r["opponent"],
                "score_str": r["score_str"],
                "won": r["won"],
                "game_id": r["game_id"],
                "game_slug": r["game_slug"],
                "statline": f"{r['pts']} PTS, {r['reb']} REB, {r['ast']} AST, {r['threepm']} 3PM",
            }
            for idx, r in enumerate(ranked, 1)
        ]

    def top_career_leaders(stat_key, top_n=10, min_gp=1):
        pool = [p for p in active_players if p["gp"] >= min_gp and (p.get(stat_key) or 0) > 0]
        ranked = sorted(pool, key=lambda p: (-p[stat_key], -p["gp"], -p["pts"], p["display_name"]))[:top_n]
        return [
            {
                "rank": idx,
                "player_id": p["player_id"],
                "display_name": p["display_name"],
                "primary_jersey": p["primary_jersey"],
                "gp": p["gp"],
                "val": p[stat_key],
            }
            for idx, p in enumerate(ranked, 1)
        ]

    assist_synergy_list = []
    for (passer, scorer), d in sorted(
        assist_duos.items(),
        key=lambda kv: (-kv[1]["assists"], -kv[1]["pts_created"], kv[0][0], kv[0][1]),
    ):
        if passer not in player_by_name or scorer not in player_by_name:
            continue
        pp = player_by_name[passer]
        sp = player_by_name[scorer]
        assist_synergy_list.append({
            "passer_id": pp["player_id"],
            "passer_name": passer,
            "passer": passer,
            "passer_jersey": pp["primary_jersey"],
            "passer_label": pp["label"],
            "scorer_id": sp["player_id"],
            "scorer_name": scorer,
            "scorer": scorer,
            "scorer_jersey": sp["primary_jersey"],
            "scorer_label": sp["label"],
            "assists": d["assists"],
            "count": d["assists"],
            "two_pt_ast": d["two_pt_ast"],
            "three_pt_ast": d["three_pt_ast"],
            "pts_created": d["pts_created"],
            "games_together_with_ast": len(d["game_ids"]),
            "seasons": sorted(d["seasons"], key=lambda s: season_order.get(s, 99)),
            "sample_game": d["sample_game"],
        })

    # Aggregate 10-Game Local 1080p Film Team & Opponent Defense rollups when `film_games_by_gid` is populated
    if film_games_by_gid:
        f10_t_gp = len(film_games_by_gid)
        f10_cu_fgm = sum(int(gm.get("cu_fgm") or 0) for gm in film_games_by_gid.values())
        f10_cu_fga = sum(max(int(gm.get("cu_fgm") or 0), int(gm.get("cu_fga") or 0)) for gm in film_games_by_gid.values())
        f10_cu_3pm = sum(int(gm.get("cu_3pm") or 0) for gm in film_games_by_gid.values())
        f10_cu_3pa = sum(max(int(gm.get("cu_3pm") or 0), int(gm.get("cu_3pa") or 0)) for gm in film_games_by_gid.values())
        f10_cu_ftm = sum(int(gm.get("cu_ftm") or 0) for gm in film_games_by_gid.values())
        f10_cu_fta = sum(max(int(gm.get("cu_ftm") or 0), int(gm.get("cu_fta_est") if gm.get("cu_fta_est") is not None else (gm.get("cu_fta") or 0))) for gm in film_games_by_gid.values())
        f10_cu_pts = sum(all_game_meta[gid_k]["cu_score"] for gid_k in film_games_by_gid if gid_k in all_game_meta)

        f10_op_fgm = sum(int(gm.get("opp_fgm") or 0) for gm in film_games_by_gid.values())
        f10_op_fga = sum(max(int(gm.get("opp_fgm") or 0), int(gm.get("opp_fga") or 0)) for gm in film_games_by_gid.values())
        f10_op_3pm = sum(int(gm.get("opp_3pm") or 0) for gm in film_games_by_gid.values())
        f10_op_3pa = sum(max(int(gm.get("opp_3pm") or 0), int(gm.get("opp_3pa") or 0)) for gm in film_games_by_gid.values())
        f10_op_ftm = sum(int(gm.get("opp_ftm") or 0) for gm in film_games_by_gid.values())
        f10_op_fta = sum(max(int(gm.get("opp_ftm") or 0), int(gm.get("opp_fta_est") if gm.get("opp_fta_est") is not None else (gm.get("opp_fta") or 0))) for gm in film_games_by_gid.values())
        f10_op_pts = sum(all_game_meta[gid_k]["opp_score"] for gid_k in film_games_by_gid if gid_k in all_game_meta)

        film_scope_lbl = (
            f"{f10_t_gp} CV+VLM Film-Analyzed Games (10 Local 1080p + {f10_t_gp - 10} Rolling-YT 720p)"
            if f10_t_gp > 10
            else f"{f10_t_gp} Local 1080p Film-Analyzed Games (Fall '25–Holiday '26)"
        )
        cu_film_10g_summary = {
            "gp": f10_t_gp,
            "games": f10_t_gp,
            "scope": film_scope_lbl,
            "fgm": f10_cu_fgm,
            "fga": f10_cu_fga,
            "fg_str": f"{f10_cu_fgm}/{f10_cu_fga}",
            "fg_pct": round(100.0 * f10_cu_fgm / max(1, f10_cu_fga), 1),
            "threepm": f10_cu_3pm,
            "threepa": f10_cu_3pa,
            "three_str": f"{f10_cu_3pm}/{f10_cu_3pa}",
            "three_pct": round(100.0 * f10_cu_3pm / max(1, f10_cu_3pa), 1) if f10_cu_3pa > 0 else None,
            "ftm": f10_cu_ftm,
            "fta_est": f10_cu_fta,
            "efg_pct": compute_efg_pct(f10_cu_fgm, f10_cu_3pm, f10_cu_fga),
            "ts_pct": compute_ts_pct(f10_cu_pts, f10_cu_fga, f10_cu_fta),
        }
        film_10g_defense_summary = {
            "gp": f10_t_gp,
            "games": f10_t_gp,
            "games_scope": film_scope_lbl,
            "opp_fgm": f10_op_fgm,
            "opp_fga": f10_op_fga,
            "opp_fg_str": f"{f10_op_fgm}/{f10_op_fga}",
            "opp_fg_pct": round(100.0 * f10_op_fgm / max(1, f10_op_fga), 1),
            "opp_3pm": f10_op_3pm,
            "opp_3pa": f10_op_3pa,
            "opp_3pt_str": f"{f10_op_3pm}/{f10_op_3pa}",
            "opp_3pt_pct": round(100.0 * f10_op_3pm / max(1, f10_op_3pa), 1) if f10_op_3pa > 0 else None,
            "opp_ftm": f10_op_ftm,
            "opp_fta_est": f10_op_fta,
            "opp_efg_pct": compute_efg_pct(f10_op_fgm, f10_op_3pm, f10_op_fga),
            "opp_ts_pct": compute_ts_pct(f10_op_pts, f10_op_fga, f10_op_fta),
        }
    else:
        cu_film_10g_summary = None
        film_10g_defense_summary = None

    team_advanced_summary = {
        "ts_pct_film_10g": cu_film_10g_summary["ts_pct"] if cu_film_10g_summary else None,
        "efg_pct_film_10g": cu_film_10g_summary["efg_pct"] if cu_film_10g_summary else None,
        "fg_pct_film_10g": cu_film_10g_summary["fg_pct"] if cu_film_10g_summary else None,
        "three_pct_film_10g": cu_film_10g_summary["three_pct"] if cu_film_10g_summary else None,
        "film_10g_fg_str": cu_film_10g_summary["fg_str"] if cu_film_10g_summary else None,
        "film_10g_3pt_str": cu_film_10g_summary["three_str"] if cu_film_10g_summary else None,
        "film_shooting_gp": cu_film_10g_summary["gp"] if cu_film_10g_summary else 0,
        "film_10g_shooting": cu_film_10g_summary,
        "live_pbp_29g_imputed": (live_pbp_29g or {}).get("cu_team"),
        "ts_pct_tracked": partial_fg_team_context["team_logged_ts_pct"],
        "efg_pct_tracked": partial_fg_team_context["team_logged_efg_pct"],
        "imputed_true_efg_pct": partial_fg_team_context["team_imputed_true_efg_pct"],
        "imputed_true_ts_pct": partial_fg_team_context["team_imputed_true_ts_pct"],
        "tracked_shooting_gp": partial_fg_team_context["games_count"],
        "tracked_shooting_scope": partial_fg_team_context["scope"],
        "tov_reliable_gp": reliable_tov_games_count,
        "team_tov_in_reliable_games": team_tov_in_reliable_games,
        "team_topg_reliable": round(team_tov_in_reliable_games / max(1, reliable_tov_games_count), 1),
        "team_ast_in_reliable_tov_games": team_ast_in_reliable_games,
        "ast_to_tov_reliable": (
            round(team_ast_in_reliable_games / team_tov_in_reliable_games, 2)
            if team_tov_in_reliable_games > 0
            else None
        ),
        "chronological_synergy_games_count": chronological_ast_games_count,
        "total_paired_assists": chronological_ast_total,
        "top_synergy_duos": assist_synergy_list[:12],
    }

    official_majestic_league_audit = {
        "api_awards_probe": "https://mh.majesticstats.com/api/awards & /api/champions return HTTP 404 (Majestic stores zero subjective MVP/All-League awards)",
        "verified_official_endpoints": [
            "https://mh.majesticstats.com/api/games/standings?season=<season_id>",
            "https://mh.majesticstats.com/api/stats/leaders?season=<season_id>",
        ],
        "regular_season_division_first_place_finishes": [
            {"season": "Holiday 2024", "division": "Red East", "rank": "1/5"},
            {"season": "Winter 2025", "division": "Black", "rank": "1/6"},
            {"season": "Summer 2026", "division": "D3", "rank": "1/6"},
        ],
        "division_standings_by_tid": {str(k): v for k, v in OFFICIAL_MAJESTIC_STANDINGS_BY_TID.items()},
        "official_division_statistical_leaders": OFFICIAL_MAJESTIC_DIVISION_TITLES,
    }

    # Team single-game records
    games_sorted_score = sorted(all_game_meta.values(), key=lambda g: (-g["cu_score"], -(g["cu_score"] - g["opp_score"])))
    games_sorted_margin = sorted([g for g in all_game_meta.values() if g["won"]], key=lambda g: (-(g["cu_score"] - g["opp_score"]), -g["cu_score"]))
    clutch_wins = sorted([g for g in all_game_meta.values() if g["won"] and (g["cu_score"] - g["opp_score"]) <= 3], key=lambda g: (g["cu_score"] - g["opp_score"], g["date"]))

    # Longest win streak across chronological 96 games
    chrono_games = sorted(all_game_meta.values(), key=lambda g: (g["season_idx"], g["date"], g["game_id"]))
    best_streak, cur_streak = [], []
    for g in chrono_games:
        if g["won"]:
            cur_streak.append(g)
            if len(cur_streak) > len(best_streak):
                best_streak = list(cur_streak)
        else:
            cur_streak = []

    scoring_clubs = {
        "thousand_point_club": [
            {
                "player_id": p["player_id"],
                "display_name": p["display_name"],
                "primary_jersey": p["primary_jersey"],
                "pts": p["pts"],
                "gp": p["gp"],
                "ppg": p["ppg"],
            }
            for p in sorted([x for x in active_players if x["pts"] >= 1000], key=lambda x: -x["pts"])
        ],
        "five_hundred_point_club": [
            {
                "player_id": p["player_id"],
                "display_name": p["display_name"],
                "primary_jersey": p["primary_jersey"],
                "pts": p["pts"],
                "gp": p["gp"],
                "ppg": p["ppg"],
                "pts_to_1000": max(0, 1000 - p["pts"]),
            }
            for p in sorted([x for x in active_players if x["pts"] >= 500], key=lambda x: -x["pts"])
        ],
        "on_deck_trackers": [
            {
                "player_id": p["player_id"],
                "display_name": p["display_name"],
                "primary_jersey": p["primary_jersey"],
                "pts": p["pts"],
                "reb": p["reb"],
                "gp": p["gp"],
                "milestone_target": "1,000 PTS" if p["pts"] >= 500 else "500 PTS",
                "pts_needed": (1000 - p["pts"]) if p["pts"] >= 500 else (500 - p["pts"]),
            }
            for p in sorted([x for x in active_players if 300 <= x["pts"] < 1000], key=lambda x: -x["pts"])
        ],
        "triple_double_club": [
            {
                "player_id": r["player_id"],
                "display_name": r["display_name"],
                "date": r["date"],
                "season": r["season"],
                "opponent": r["opponent"],
                "score_str": r["score_str"],
                "game_id": r["game_id"],
                "game_slug": r["game_slug"],
                "statline": f"{r['pts']} PTS, {r['reb']} REB, {r['ast']} AST",
            }
            for r in all_single_game_perfs
            if sum(1 for v in (r["pts"], r["reb"], r["ast"], r["stl"], r["blk"]) if v >= 10) >= 3
        ],
    }

    entity_resolution_audit = [
        {
            "canonical_name": "Matt Mocherman",
            "player_id": "cu_22_matt",
            "merged_entries": ["Matt Mocherman (#22, 12 seasons)", "Matt Moocherman (#22, Spring 2025 TID 478 pid=5402)"],
            "forensic_evidence": "In Spring 2025 (TID 478), pid=5392 ('Matt Mocherman') had 0 appearances across all 6 games while pid=5402 ('Matt Moocherman') played G1394 & G1401 (14 PTS, 22 REB). Zero game overlap.",
        },
        {
            "canonical_name": "Eugene Kim",
            "player_id": "cu_8_eugene",
            "merged_entries": ["Eugene (#99 Holiday '24; #8 Winter '25–Holiday '25 & Spring '26 pid=7420; #1 Winter '26, Spring '26 pid=7395, Summer '26 pid=7954)"],
            "forensic_evidence": "In Spring 2026 (TID 58), #8 Eugene (pid=7420) played G1893 (18 PTS) & G2209 (16 PTS, 2018s), while #1 Eugene (pid=7395) was inactive (0 stats; accidental 12s clock tick while marked dnp=True in G2209 excluded so G2209 is never double-counted).",
        },
        {
            "canonical_name": "Wes",
            "player_id": "cu_30_wes",
            "merged_entries": ["Wes (#8 in Fall '24 & Holiday '24; #30 in Spring '25–Winter '26 + Spring '26 temp sub pid=7417)"],
            "forensic_evidence": "Wore #8 in 2024 before switching to #30 from Spring 2025 onward (when Eugene wore #8); also subbed 1 game in Spring 2026 G1893 as #30 Wes (pid=7417, is_temp=True). 28 GP across 8 active seasons.",
        },
        {
            "canonical_name": "Brian Chun",
            "player_id": "cu_24_brian_chun",
            "merged_entries": ["Brian Chun (#24, Summer '24 TID 291 pid=3246)", "Brian (#24, Summer '24 TID 291 pid=3254)"],
            "forensic_evidence": "In Summer 2024 (TID 291), #24 Brian Chun (pid=3246) played G816 & G822 while #24 Brian (pid=3254) played G853 & G863. Zero game overlap (2 + 2 = 4 GP, 34 PTS, 32 REB).",
        },
        {
            "canonical_name": "Adam Fecteau",
            "player_id": "cu_4_adam",
            "merged_entries": ["Adam Fecteau (#4, all 13 seasons)", "Adam (#9, Summer '26 TID 1539 pid=8953 & Fall '26 Wk1 rollover pid=10255)"],
            "forensic_evidence": "In Summer 2026 G3906 (2026-06-14 vs Mamba's Marksmen), #4 Adam Fecteau (pid=7963) was marked dnp=True at pre-game check-in (00:34:56Z, 0s, 0 stats) while permanent roster row #9 Adam (pid=8953, is_temp=False) played 1274s (2 PTS, 3 REB, 1 PF) wearing open spare #9 before #9 Aaron joined two weeks later in G3943. In G3943–G4208, #4 Adam Fecteau returned to #4 while #9 Adam sat dnp=True (and rolled over dnp=True in Fall '26 G4282 as pid=10255). Zero game overlap (77 career GP).",
        },
        {
            "canonical_name": "Christian Raslowsky",
            "player_id": "cu_44_christian",
            "merged_entries": ["Christian Raslowsky (#44, 12 active seasons)", "Christian (#3, Fall '25 TID 409 pid=4603)"],
            "forensic_evidence": "In Fall 2025 (TID 409), #44 Christian Raslowsky (pid=4593) played 5 of 7 games (G1137, G1176, G1189, G1200, G1211) and #3 Christian (pid=4603, is_temp=False) played the exact other 2 games (G1156 & G1217: 9 PTS/6 REB & 9 PTS/3 REB) wearing spare #3. Zero game overlap (60 career GP).",
        },
        {
            "canonical_name": "Jaylen Scott",
            "player_id": "cu_8_jaylen",
            "merged_entries": ["Jaylen Scott (#8, Summer '24 TID 291 pid=3247)", "Jalen (#7, Fall '24 TID 559 pid=6316 + 0-GP rollovers pid=6004, 5747, 5394)"],
            "forensic_evidence": "After wearing #8 in Summer '24 (7 GP, 83 PTS), Wes joined wearing #8 in Fall '24; Jalen (#7, pid=6316) played Fall '24 Wk2 G1606 (when #7 Nick Switzer & #8 Wes were both absent) and rolled over inactive through Spring '25. Zero game overlap (8 career GP).",
        },
        {
            "canonical_name": "Jeff Dunnam & Wyatt S",
            "player_id": "cu_11_jeff / cu_5_wyatt",
            "merged_entries": ["Jeff Dunnam (#11) + Jeff (#11 temp sub in Spring '26 G1893 pid=7419)", "Wyatt S (#5 Spring '25) + Wyatt (#11 temp sub in Spring '26 G1918 pid=7487)"],
            "forensic_evidence": "Spring 2026 temp call-up rows matched by name, spare jersey availability, and alumni attendance (G1893 had alumni Eugene, Wes, and #11 Jeff; G1918 had #11 Wyatt playing 32.9 min with 11 PTS, 4 REB, 2 AST).",
        },
        {
            "canonical_name": "Distinct #4 Paul (Holiday 2024)",
            "player_id": "cu_14_paul",
            "merged_entries": ["Paul (#4 in Holiday '24 pid=6010; #14 in Winter '25 pid=5750 & Spring '25 pid=5396)"],
            "forensic_evidence": "Kept separate from #4 Adam Fecteau because both played simultaneously in Holiday '24 G1564 & G1591.",
        },
    ]

    # =========================================================================
    # BUILD `data/cu_opponents_history.json` ACROSS ALL 96 FINISHED GAMES
    # =========================================================================
    season_short_order = {s_short: idx for idx, _, s_short, _ in SEASON_TIDS}
    opp_by_team = defaultdict(list)
    for gr in opp_games_records:
        opp_by_team[gr["opp_name_norm"]].append(gr)

    opponent_teams = []
    for opp_nm, gr_list in opp_by_team.items():
        gp_o = len(gr_list)
        cu_w = sum(1 for x in gr_list if x["won"])
        cu_l = gp_o - cu_w
        cu_pf_o = sum(x["cu_score"] for x in gr_list)
        opp_pa_o = sum(x["opp_score"] for x in gr_list)
        o_pts_box = sum(x["opp_pts_box"] for x in gr_list)
        o_fgm = sum(x["opp_fgm"] for x in gr_list)
        o_2pm = sum(x["opp_2pm"] for x in gr_list)
        o_3pm = sum(x["opp_3pm"] for x in gr_list)
        o_ftm = sum(x["opp_ftm"] for x in gr_list)
        o_reb = sum(x["opp_reb"] for x in gr_list)
        o_ast = sum(x["opp_ast"] for x in gr_list)
        o_stl = sum(x["opp_stl"] for x in gr_list)
        o_blk = sum(x["opp_blk"] for x in gr_list)

        rel_tov_g = [x for x in gr_list if x["tov_reliable"]]
        opp_tov_rel_pg = (
            round(sum(x["opp_tov"] for x in rel_tov_g) / len(rel_tov_g), 1)
            if rel_tov_g
            else None
        )

        # Tracked Regime A shooting strictly when opponent played in Holiday '26 G3 or G4
        reg_a_g = [x for x in gr_list if x["is_partial_fg"]]
        if reg_a_g:
            ra_fgm = sum(x["opp_fgm"] for x in reg_a_g)
            ra_cfga = sum(x["opp_clean_fga"] for x in reg_a_g)
            ra_3pm = sum(x["opp_3pm"] for x in reg_a_g)
            ra_c3pa = sum(x["opp_clean_3pa"] for x in reg_a_g)
            ra_ftm = sum(x["opp_ftm"] for x in reg_a_g)
            ra_fta = sum(x["opp_fta"] for x in reg_a_g)
            ra_pts = sum(x["opp_pts_box"] for x in reg_a_g)
            tracked_shooting_obj = {
                "gp": len(reg_a_g),
                "fg_str": f"{ra_fgm}/{ra_cfga}",
                "fg_pct": round(100.0 * ra_fgm / max(1, ra_cfga), 1),
                "three_str": f"{ra_3pm}/{ra_c3pa}",
                "three_pct": round(100.0 * ra_3pm / max(1, ra_c3pa), 1) if ra_c3pa > 0 else 0.0,
                "ft_str": f"{ra_ftm}/{ra_fta}",
                "ft_pct": round(100.0 * ra_ftm / max(1, ra_fta), 1) if ra_fta > 0 else 0.0,
                "efg_pct": compute_efg_pct(ra_fgm, ra_3pm, ra_cfga) or 0.0,
                "ts_pct": compute_ts_pct(ra_pts, ra_cfga, ra_fta) or 0.0,
            }
        else:
            tracked_shooting_obj = None

        # 1080p Film-Recovered opponent defensive shooting across the 10 filmed games
        film_opp_g = [x for x in gr_list if x["game_id"] in film_games_by_gid]
        if film_opp_g:
            fo_fgm = sum(int(film_games_by_gid[x["game_id"]].get("opp_fgm") or x["opp_fgm"]) for x in film_opp_g)
            fo_fga = sum(max(int(film_games_by_gid[x["game_id"]].get("opp_fgm") or x["opp_fgm"]), int(film_games_by_gid[x["game_id"]].get("opp_fga") or 0)) for x in film_opp_g)
            fo_3pm = sum(int(film_games_by_gid[x["game_id"]].get("opp_3pm") or x["opp_3pm"]) for x in film_opp_g)
            fo_3pa = sum(max(int(film_games_by_gid[x["game_id"]].get("opp_3pm") or x["opp_3pm"]), int(film_games_by_gid[x["game_id"]].get("opp_3pa") or 0)) for x in film_opp_g)
            fo_ftm = sum(int(film_games_by_gid[x["game_id"]].get("opp_ftm") or x["opp_ftm"]) for x in film_opp_g)
            fo_fta = sum(max(int(film_games_by_gid[x["game_id"]].get("opp_ftm") or x["opp_ftm"]), int(film_games_by_gid[x["game_id"]].get("opp_fta_est") if film_games_by_gid[x["game_id"]].get("opp_fta_est") is not None else (film_games_by_gid[x["game_id"]].get("opp_fta") or x["opp_fta"]))) for x in film_opp_g)
            fo_pts = sum(x["opp_score"] for x in film_opp_g)
            film_shooting_obj = {
                "gp": len(film_opp_g),
                "fgm": fo_fgm,
                "fga": fo_fga,
                "threepm": fo_3pm,
                "threepa": fo_3pa,
                "ftm": fo_ftm,
                "fta": fo_fta,
                "fg_str": f"{fo_fgm}/{fo_fga}",
                "fg_pct": round(100.0 * fo_fgm / max(1, fo_fga), 1),
                "three_str": f"{fo_3pm}/{fo_3pa}",
                "three_pct": round(100.0 * fo_3pm / max(1, fo_3pa), 1) if fo_3pa > 0 else 0.0,
                "efg_pct": compute_efg_pct(fo_fgm, fo_3pm, fo_fga) or 0.0,
                "ts_pct": compute_ts_pct(fo_pts, fo_fga, fo_fta) or 0.0,
            }
        else:
            film_shooting_obj = None

        # 29-Game Rebound-Conservation Imputed opponent shooting across chronological PBP games
        imp29_opp_g = [live_29g_by_gid[x["game_id"]] for x in gr_list if x["game_id"] in live_29g_by_gid]
        if imp29_opp_g:
            i29_fgm = sum(int(r["opp_fgm"]) for r in imp29_opp_g)
            i29_fga = sum(int(r["opp_imputed_fga"]) for r in imp29_opp_g)
            i29_3pm = sum(int(r["opp_3pm"]) for r in imp29_opp_g)
            i29_pts = sum(int(r["opp_pts"]) for r in imp29_opp_g)
            i29_ftm = sum(x["opp_ftm"] for x in gr_list if x["game_id"] in live_29g_by_gid)
            i29_fta = int(round(i29_ftm / 0.68)) if i29_ftm > 0 else 0
            live_pbp_imputed_obj = {
                "gp": len(imp29_opp_g),
                "fg_str": f"~{i29_fgm}/{i29_fga}",
                "fg_pct": round(100.0 * i29_fgm / max(1, i29_fga), 1),
                "efg_pct": compute_efg_pct(i29_fgm, i29_3pm, i29_fga) or 0.0,
                "ts_pct": compute_ts_pct(i29_pts, i29_fga, i29_fta) or 0.0,
            }
        else:
            live_pbp_imputed_obj = None

        # Aggregate top scorer on this opponent franchise vs CU
        team_pl_map = defaultdict(lambda: {"pts_total": 0, "gp": 0, "max_pts": 0, "jerseys": []})
        for x in gr_list:
            seen_in_g = set()
            for pr in x["opp_players"]:
                pk = pr["raw_name"]
                team_pl_map[pk]["pts_total"] += pr["pts"]
                if pk not in seen_in_g:
                    team_pl_map[pk]["gp"] += 1
                    seen_in_g.add(pk)
                if pr["pts"] > team_pl_map[pk]["max_pts"]:
                    team_pl_map[pk]["max_pts"] = pr["pts"]
                if pr["jersey"] and pr["jersey"] not in team_pl_map[pk]["jerseys"]:
                    team_pl_map[pk]["jerseys"].append(pr["jersey"])

        if team_pl_map:
            best_op_nm, best_op_d = max(
                team_pl_map.items(),
                key=lambda kv: (kv[1]["pts_total"], kv[1]["max_pts"], kv[1]["gp"], kv[0]),
            )
            top_scorer_vs_cu = {
                "name": best_op_nm,
                "jersey": best_op_d["jerseys"][0] if best_op_d["jerseys"] else "",
                "pts_total": best_op_d["pts_total"],
                "gp": best_op_d["gp"],
                "max_pts": best_op_d["max_pts"],
            }
        else:
            top_scorer_vs_cu = {"name": "—", "jersey": "", "pts_total": 0, "gp": 0, "max_pts": 0}

        seasons_faced = sorted(
            {x["season_short"] for x in gr_list},
            key=lambda ss: season_short_order.get(ss, 99),
        )
        raw_team_names = sorted({x["opp_name_raw"] for x in gr_list})

        games_for_team = [
            {
                "game_id": x["game_id"],
                "game_slug": x["game_slug"],
                "date": x["date"],
                "season_short": x["season_short"],
                "division": x["division"],
                "cu_score": x["cu_score"],
                "opp_score": x["opp_score"],
                "won": x["won"],
                "opp_3pm": x["opp_3pm"],
                "opp_top_player": x["opp_top_player"],
                "playback_mode": x["playback_mode"],
            }
            for x in sorted(gr_list, key=lambda g: (g["date"], g["season_idx"], g["game_id"]), reverse=True)
        ]

        opponent_teams.append({
            "opp_id": make_opp_id(opp_nm),
            "opp_name": opp_nm,
            "raw_team_names": raw_team_names,
            "seasons_faced": seasons_faced,
            "gp": gp_o,
            "cu_wins": cu_w,
            "cu_losses": cu_l,
            "cu_record_str": f"{cu_w}-{cu_l}",
            "cu_win_pct": round(100.0 * cu_w / gp_o, 1),
            "cu_pf": cu_pf_o,
            "opp_pa": opp_pa_o,
            "cu_ppg": round(cu_pf_o / gp_o, 1),
            "opp_ppg": round(opp_pa_o / gp_o, 1),
            "point_diff": cu_pf_o - opp_pa_o,
            "opp_fgm": o_fgm,
            "opp_2pm": o_2pm,
            "opp_3pm": o_3pm,
            "opp_ftm": o_ftm,
            "opp_3pm_pg": round(o_3pm / gp_o, 1),
            "opp_pts_per_fgm": round(o_pts_box / o_fgm, 2) if o_fgm > 0 else 0.0,
            "opp_reb_pg": round(o_reb / gp_o, 1),
            "opp_ast_pg": round(o_ast / gp_o, 1),
            "opp_stl_pg": round(o_stl / gp_o, 1),
            "opp_blk_pg": round(o_blk / gp_o, 1),
            "opp_tov_reliable_pg": opp_tov_rel_pg,
            "film_shooting": film_shooting_obj,
            "live_pbp_imputed_shooting": live_pbp_imputed_obj,
            "tracked_shooting": tracked_shooting_obj,
            "top_scorer_vs_cu": top_scorer_vs_cu,
            "games": games_for_team,
        })

    # Sort opponent_teams deterministically by (gp DESC, opp_pa DESC, opp_name ASC)
    opponent_teams.sort(key=lambda t: (-t["gp"], -t["opp_pa"], t["opp_name"]))

    # Aggregate individual opponent players across all 96 boxscores:
    # Merge full first+last names (and unique surname 'Beattie') across opponent teams, while keeping
    # single-word first names ('Aaron', 'Daniel', 'Austin', etc.) scoped per opponent franchise so distinct
    # players who share a common first name are never falsely merged.
    opp_player_groups = defaultdict(list)
    for pr in opp_player_game_rows:
        r_nm = pr["raw_name"]
        nm_clean = re.sub(r"\s+", " ", r_nm.strip())
        if " " in nm_clean or nm_clean.lower() in ("beattie",):
            grp_key = ("FULL", nm_clean.lower())
        else:
            grp_key = ("TEAM_SCOPED", nm_clean.lower(), pr["opp_team_norm"])
        opp_player_groups[grp_key].append(pr)

    all_opp_players_agg = []
    for _, rows in opp_player_groups.items():
        # Deduplicate same-game dual rows if any exist by summing within game_id
        by_gid = {}
        for r in rows:
            gid_k = r["game_id"]
            if gid_k not in by_gid:
                by_gid[gid_k] = dict(r)
            else:
                acc = by_gid[gid_k]
                for sk in ("pts", "fgm", "clean_fga", "twopm", "threepm", "clean_threepa", "ftm", "fta", "reb", "ast"):
                    acc[sk] += r[sk]
        g_rows = sorted(by_gid.values(), key=lambda x: (x["season_idx"], x["date"], x["game_id"]))
        gp_v = len(g_rows)
        cu_w_v = sum(1 for x in g_rows if x["cu_won"])
        cu_l_v = gp_v - cu_w_v
        pts_v = sum(x["pts"] for x in g_rows)
        fgm_v = sum(x["fgm"] for x in g_rows)
        twopm_v = sum(x["twopm"] for x in g_rows)
        threepm_v = sum(x["threepm"] for x in g_rows)
        ftm_v = sum(x["ftm"] for x in g_rows)
        reb_v = sum(x["reb"] for x in g_rows)
        ast_v = sum(x["ast"] for x in g_rows)

        jerseys_v = []
        teams_v = []
        for x in g_rows:
            if x["jersey"] and x["jersey"] not in jerseys_v:
                jerseys_v.append(x["jersey"])
            if x["opp_team_norm"] not in teams_v:
                teams_v.append(x["opp_team_norm"])

        pfg_v = [x for x in g_rows if x["is_partial_fg"]]
        if pfg_v:
            pfg_pts = sum(x["pts"] for x in pfg_v)
            pfg_cfga = sum(x["clean_fga"] for x in pfg_v)
            pfg_fta = sum(x["fta"] for x in pfg_v)
            tracked_ts = compute_ts_pct(pfg_pts, pfg_cfga, pfg_fta)
        else:
            tracked_ts = None

        best_g = max(g_rows, key=lambda x: (x["pts"], x["reb"], x["ast"], x["threepm"], x["date"]))
        disp_nm = g_rows[-1]["raw_name"]

        all_opp_players_agg.append({
            "player_name": disp_nm,
            "jerseys": jerseys_v,
            "teams": teams_v,
            "gp_vs_cu": gp_v,
            "cu_record_vs_player": f"{cu_w_v}-{cu_l_v}",
            "pts_vs_cu": pts_v,
            "ppg_vs_cu": round(pts_v / gp_v, 1),
            "threepm_vs_cu": threepm_v,
            "twopm_vs_cu": twopm_v,
            "ftm_vs_cu": ftm_v,
            "reb_vs_cu": reb_v,
            "ast_vs_cu": ast_v,
            "pts_per_fgm": round(pts_v / fgm_v, 2) if fgm_v > 0 else None,
            "tracked_ts_pct": tracked_ts,
            "best_game_vs_cu": {
                "pts": best_g["pts"],
                "reb": best_g["reb"],
                "ast": best_g["ast"],
                "threepm": best_g["threepm"],
                "date": best_g["date"],
                "season_short": best_g["season_short"],
                "team": best_g["opp_team_norm"],
                "score_str": best_g["score_str"],
                "game_slug": best_g["game_slug"],
            },
        })

    all_opp_players_agg.sort(
        key=lambda x: (-x["pts_vs_cu"], -x["best_game_vs_cu"]["pts"], -x["gp_vs_cu"], x["player_name"])
    )
    opponent_players_top50 = all_opp_players_agg[:50]

    # Opponent global summary across all 96 games
    tot_opp_pts_box = sum(x["opp_pts_box"] for x in opp_games_records)
    tot_opp_fgm = sum(x["opp_fgm"] for x in opp_games_records)
    tot_opp_2pm = sum(x["opp_2pm"] for x in opp_games_records)
    tot_opp_3pm = sum(x["opp_3pm"] for x in opp_games_records)
    tot_opp_ftm = sum(x["opp_ftm"] for x in opp_games_records)
    tot_opp_reb = sum(x["opp_reb"] for x in opp_games_records)
    tot_opp_ast = sum(x["opp_ast"] for x in opp_games_records)
    tot_opp_stl = sum(x["opp_stl"] for x in opp_games_records)
    tot_opp_blk = sum(x["opp_blk"] for x in opp_games_records)
    rel_opp_games = [x for x in opp_games_records if x["tov_reliable"]]
    opp_tov_rel_global_pg = round(sum(x["opp_tov"] for x in rel_opp_games) / max(1, len(rel_opp_games)), 1)

    oa_fgm = opp_regime_a_rollup["fgm"]
    oa_cfga = opp_regime_a_rollup["clean_fga"]
    oa_3pm = opp_regime_a_rollup["threepm"]
    oa_c3pa = opp_regime_a_rollup["clean_threepa"]
    oa_ftm = opp_regime_a_rollup["ftm"]
    oa_fta = opp_regime_a_rollup["fta"]
    oa_pts = opp_regime_a_rollup["pts"]
    oa_imp_fga = oa_cfga + opp_regime_a_rollup["orphan_opp_misses"]

    opponents_payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "total_games": len(opp_games_records),
            "unique_opponents_count": len(opponent_teams),
            "cu_wins": total_wins,
            "cu_losses": total_losses,
            "cu_pf": total_scoreboard_pf,
            "opp_pa": total_scoreboard_pa,
            "cu_ppg": round(total_scoreboard_pf / 96.0, 1),
            "opp_ppg": round(total_scoreboard_pa / 96.0, 1),
            "opp_fgm": tot_opp_fgm,
            "opp_2pm": tot_opp_2pm,
            "opp_3pm": tot_opp_3pm,
            "opp_ftm": tot_opp_ftm,
            "opp_3pm_pg": round(tot_opp_3pm / 96.0, 1),
            "opp_pts_per_fgm": round(tot_opp_pts_box / max(1, tot_opp_fgm), 2),
            "opp_3pt_rate_of_fgm_pct": round(100.0 * tot_opp_3pm / max(1, tot_opp_fgm), 1),
            "opp_reb_pg": round(tot_opp_reb / 96.0, 1),
            "opp_ast_pg": round(tot_opp_ast / 96.0, 1),
            "opp_stl_pg": round(tot_opp_stl / 96.0, 1),
            "opp_blk_pg": round(tot_opp_blk / 96.0, 1),
            "opp_tov_reliable_pg": opp_tov_rel_global_pg,
            "tracked_regime_a_defense": {
                "gp": opp_regime_a_rollup["gp"],
                "games_scope": "Holiday 2026 G3 & G4",
                "opp_logged_fg_str": f"{oa_fgm}/{oa_cfga}",
                "opp_logged_fg_pct": round(100.0 * oa_fgm / max(1, oa_cfga), 1),
                "opp_logged_3pt_str": f"{oa_3pm}/{oa_c3pa}",
                "opp_logged_3pt_pct": round(100.0 * oa_3pm / max(1, oa_c3pa), 1),
                "opp_logged_ft_str": f"{oa_ftm}/{oa_fta}",
                "opp_logged_ft_pct": round(100.0 * oa_ftm / max(1, oa_fta), 1),
                "opp_logged_efg_pct": compute_efg_pct(oa_fgm, oa_3pm, oa_cfga),
                "opp_logged_ts_pct": compute_ts_pct(oa_pts, oa_cfga, oa_fta),
                "opp_imputed_true_fg_str": f"~{oa_fgm}/{oa_imp_fga}",
                "opp_imputed_true_fg_pct": round(100.0 * oa_fgm / max(1, oa_imp_fga), 1),
                "opp_imputed_true_efg_pct": compute_efg_pct(oa_fgm, oa_3pm, oa_imp_fga),
            },
            "film_10g_defense": film_10g_defense_summary,
            "live_pbp_29g_imputed_defense": (
                {
                    "gp": live_pbp_29g["opp_defense"]["gp"],
                    "games_scope": "29 Chronological PBP Games (Regimes A + B + C Rebound-Conservation)",
                    "opp_fgm": live_pbp_29g["opp_defense"]["fgm"],
                    "opp_imputed_fga": live_pbp_29g["opp_defense"]["imputed_fga"],
                    "opp_fg_str": live_pbp_29g["opp_defense"]["fg_str"],
                    "opp_fg_pct": live_pbp_29g["opp_defense"]["fg_pct"],
                    "opp_3pm": live_pbp_29g["opp_defense"]["threepm"],
                    "opp_efg_pct": live_pbp_29g["opp_defense"]["efg_pct"],
                    "opp_ftm": live_pbp_29g["opp_defense"]["ftm"],
                    "opp_fta_est": live_pbp_29g["opp_defense"]["fta_est"],
                    "opp_ts_pct": live_pbp_29g["opp_defense"]["ts_pct"],
                }
                if isinstance(live_pbp_29g, dict) and live_pbp_29g.get("opp_defense")
                else None
            ),
        },
        "opponent_teams": opponent_teams,
        "opponent_players": opponent_players_top50,
    }

    # MATHEMATICAL PARITY & HYGIENE VERIFICATION SUITE
    assert len(season_summaries) == 13, f"Expected 13 seasons, got {len(season_summaries)}"
    assert len(all_game_meta) == 96, f"Expected 96 finished games, got {len(all_game_meta)}"
    assert total_wins == 59 and total_losses == 37, f"Expected 59-37, got {total_wins}-{total_losses}"
    assert total_scoreboard_pf == 6335 and total_scoreboard_pa == 6023, (
        f"Unexpected scoreboard PF/PA: {total_scoreboard_pf}-{total_scoreboard_pa}"
    )
    assert sum(t["gp"] for t in opponent_teams) == 96, "Opponent teams GP sum must equal 96"
    assert sum(t["cu_wins"] for t in opponent_teams) == 59 and sum(t["cu_losses"] for t in opponent_teams) == 37
    assert sum(t["cu_pf"] for t in opponent_teams) == 6335 and sum(t["opp_pa"] for t in opponent_teams) == 6023

    for cat_key in ("pts", "reb", "ast", "stl", "blk", "tov", "pf", "techs", "fgm", "twopm", "threepm", "ftm"):
        player_sum = sum(p[cat_key] for p in active_players)
        assert player_sum == raw_boxscore_totals[cat_key], (
            f"Math parity mismatch on {cat_key}: players={player_sum} vs boxscores={raw_boxscore_totals[cat_key]}"
        )

    regime_a_gids = {5858, 5803}
    allowed_shooting_gids = regime_a_gids | set(film_games_by_gid.keys())
    for p in active_players:
        assert sum(s["gp"] for s in p["season_stats"]) == p["gp"]
        assert sum(s["pts"] for s in p["season_stats"]) == p["pts"]
        assert sum(s["reb"] for s in p["season_stats"]) == p["reb"]
        assert sum(s["ast"] for s in p["season_stats"]) == p["ast"]
        assert p["twopm"] * 2 + p["threepm"] * 3 + p["ftm"] == p["pts"], f"Point formula mismatch for {p['display_name']}"
        assert "fg_pct" not in p and "three_pct" not in p and "ft_pct" not in p
        assert len(p["game_log"]) == p["gp"], f"game_log length mismatch for {p['display_name']}"
        assert 1 <= len(p["best_games"]) <= min(8, p["gp"]), f"best_games length mismatch for {p['display_name']}"
        # Zero fake TS% on makes-only games/players!
        if p["ts_tracked_gp"] == 0:
            assert p["ts_pct_tracked"] is None and p["efg_pct_tracked"] is None and p["ts_tracked_summary"] is None
        if p["film_shooting_gp"] == 0:
            assert p["ts_pct_film"] is None and p["efg_pct_film"] is None and p["fg_pct_film"] is None and p["film_shooting_summary"] is None
        else:
            fs10 = p["film_shot_stats_10g"]
            assert fs10 is not None and fs10["fgm"] <= fs10["fga"] and fs10["threepm"] <= fs10["threepa"], (
                f"Film FGM<=FGA invariant violated for {p['display_name']}: {fs10}"
            )
            if p["fg_pct_film"] is not None:
                assert 0.0 <= p["fg_pct_film"] <= 100.0, f"Invalid fg_pct_film for {p['display_name']}: {p['fg_pct_film']}"
            if p["three_pct_film"] is not None:
                assert 0.0 <= p["three_pct_film"] <= 100.0, f"Invalid three_pct_film for {p['display_name']}: {p['three_pct_film']}"
        for gl in p["game_log"]:
            if gl["game_id"] not in allowed_shooting_gids:
                assert gl["ts_pct"] is None and gl["fg_str"] is None, f"Fake TS%/FG leaked on makes-only game {gl['game_id']} for {p['display_name']}"
        for syn_side in ("assisted_by", "assists_to"):
            for sp_item in p["advanced_analytics"]["synergy_partners"][syn_side]:
                assert sp_item["player"] in player_by_name and not sp_item["player"].startswith("#"), (
                    f"Invalid synergy partner name: {sp_item}"
                )

    for ot in opponent_teams:
        if ot["opp_name"] not in ("Misfits 2", "Ricecookers"):
            assert ot["tracked_shooting"] is None, f"Fake tracked_shooting leaked onto makes-only opponent {ot['opp_name']}"
        if film_games_by_gid:
            has_filmed_matchup = any(int(gm_r["game_id"]) in film_games_by_gid for gm_r in (ot.get("games") or []))
            if has_filmed_matchup:
                ofs = ot["film_shooting"]
                assert ofs is not None, f"Missing film_shooting on filmed opponent {ot['opp_name']}"
                assert ofs["fgm"] <= ofs["fga"] and ofs["threepm"] <= ofs["threepa"], f"Opponent FGM<=FGA violated on {ot['opp_name']}: {ofs}"
                assert 0.0 <= float(ofs["fg_pct"] or 0.0) <= 100.0, f"Invalid opponent fg_pct on {ot['opp_name']}: {ofs}"
                if ofs.get("ts_pct") is not None:
                    assert float(ofs["ts_pct"]) < 95.0, f"Fake >=95% TS% on opponent {ot['opp_name']}: {ofs}"
            else:
                assert ot["film_shooting"] is None, f"Unexpected film_shooting on non-filmed opponent {ot['opp_name']}"

    # Verify Anti-Sycophancy D1 ordering
    assert active_players[0]["display_name"] != "Nick Switzer", "D1 violation: operator must not be hardcoded #1"
    for i in range(len(active_players) - 1):
        a, b = active_players[i], active_players[i + 1]
        assert (a["gp"], a["pts"]) >= (b["gp"], b["pts"]), f"D1 sort violation between {a['display_name']} and {b['display_name']}"

    tier_counts = defaultdict(int)
    for p in active_players:
        tier_counts[p["roster_tier"]] += 1

    film_policy_cnt = len(film_games_by_gid) if film_games_by_gid else 10
    franchise_payload = {
        "schema_version": "2.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "franchise_overview": {
            "franchise_name": "Campbell United",
            "alternate_season_names": {"Spring 2025": "Campbell Divided"},
            "seasons_count": 13,
            "finished_games_count": 96,
            "upcoming_games_count": 2,
            "wins": total_wins,
            "losses": total_losses,
            "record": f"{total_wins}-{total_losses}",
            "win_pct": round(100.0 * total_wins / 96, 1),
            "points_for": total_scoreboard_pf,
            "points_against": total_scoreboard_pa,
            "point_diff": total_scoreboard_pf - total_scoreboard_pa,
            "player_attributed_points": raw_boxscore_totals["pts"],
            "scoreboard_vs_boxscore_note": "95 of 96 games match scoreboard 100%; Holiday 2025 G1123 has 2 unattributed team pts (75 scoreboard vs 73 player boxscore)",
            "championships_won": 3,
            "championship_seasons": ["Holiday 2024", "Summer 2025", "Fall 2026"],
            "active_players_all_time": len(active_players),
            "inactive_zero_gp_entries": len(inactive_roster_entries),
            "roster_tier_counts": dict(tier_counts),
            "default_sort": "gp DESC, pts DESC, display_name ASC (Anti-Sycophancy Rule D1)",
            "shooting_hygiene_policy": (
                "94 of 96 raw Majestic games are MAKES_ONLY (FGM == FGA). Fake 96-game career FG%/3PT%/FT%/TS% are never computed; "
                "all-time cards report 2PM, 3PM, FTM & PTS/FGM, while primary shooting efficiency (ts_pct_film, efg_pct_film, fg_pct_film, three_pct_film) "
                f"is powered by {film_policy_cnt}-game CV+VLM Film-Analyzed shot tracking (film_shot_stats_10g), alongside 29-game Rebound-Conservation team imputation "
                "and 2-game raw iPad PARTIAL_FG (tracked_shot_regime_stats) for direct comparison."
            ),
        },
        "team_advanced_summary": team_advanced_summary,
        "official_majestic_league_audit": official_majestic_league_audit,
        "majestic_hygiene_shooting_context": partial_fg_team_context,
        "seasons": season_summaries,
        "players": active_players,
        "inactive_roster_entries": inactive_roster_entries,
        "franchise_records": {
            "all_time_leaders": {
                "gp": top_career_leaders("gp", 10),
                "pts": top_career_leaders("pts", 10),
                "threepm": top_career_leaders("threepm", 10),
                "twopm": top_career_leaders("twopm", 10),
                "ftm": top_career_leaders("ftm", 10),
                "reb": top_career_leaders("reb", 10),
                "ast": top_career_leaders("ast", 10),
                "stl": top_career_leaders("stl", 10),
                "blk": top_career_leaders("blk", 10),
                "ppr_total": top_career_leaders("ppr_total", 10),
                "game_score_total": top_career_leaders("game_score_total", 10),
                "ppg_min10gp": sorted(
                    [
                        {
                            "player_id": p["player_id"],
                            "display_name": p["display_name"],
                            "primary_jersey": p["primary_jersey"],
                            "gp": p["gp"],
                            "pts": p["pts"],
                            "val": p["ppg"],
                        }
                        for p in active_players
                        if p["gp"] >= 10
                    ],
                    key=lambda x: (-x["val"], -x["pts"]),
                )[:10],
            },
            "scoring_clubs": scoring_clubs,
            "single_game_records": {
                "pts": top_single_game("pts", 10),
                "threepm": top_single_game("threepm", 10),
                "reb": top_single_game("reb", 10),
                "ast": top_single_game("ast", 10),
                "stl": top_single_game("stl", 10),
                "blk": top_single_game("blk", 10),
                "ppr": top_single_game("ppr", 10),
                "game_score": top_single_game("game_score", 10),
            },
            "team_records": {
                "highest_scoring_games": games_sorted_score[:5],
                "largest_margins_of_victory": [
                    {**g, "margin": g["cu_score"] - g["opp_score"]} for g in games_sorted_margin[:5]
                ],
                "closest_clutch_wins": [
                    {**g, "margin": g["cu_score"] - g["opp_score"]} for g in clutch_wins[:6]
                ],
                "longest_win_streak": {
                    "length": len(best_streak),
                    "start_date": best_streak[0]["date"] if best_streak else None,
                    "end_date": best_streak[-1]["date"] if best_streak else None,
                    "seasons_spanned": sorted({g["season"] for g in best_streak}, key=lambda s: season_order[s]),
                    "games": [
                        {"game_id": g["game_id"], "game_slug": g["game_slug"], "date": g["date"], "opponent": g["opponent"], "score_str": g["score_str"]}
                        for g in best_streak
                    ],
                },
            },
            "assist_synergy": {
                "methodology": (
                    "Computed strictly over Gold/VLM-verified film bundles + chronological PBP games (live iPad statlog games "
                    "in Spring '26–Holiday '26 + RecLeague wall-clock PBP games in Holiday '25–Winter '26) where assist and made "
                    "basket timestamps are within <=12s, excluding uncalibrated zero-clock paper games."
                ),
                "games_analyzed": chronological_ast_games_count,
                "total_paired_assists": chronological_ast_total,
                "top_duos": assist_synergy_list[:35],
            },
        },
        "entity_resolution_audit": entity_resolution_audit,
    }

    os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)
    out_roster_path = os.path.join(BASE_DIR, "data", "cu_franchise_roster.json")
    with open(out_roster_path, "w", encoding="utf-8") as f:
        json.dump(franchise_payload, f, indent=2, ensure_ascii=False, allow_nan=False)

    out_opponents_path = os.path.join(BASE_DIR, "data", "cu_opponents_history.json")
    with open(out_opponents_path, "w", encoding="utf-8") as f:
        json.dump(opponents_payload, f, indent=2, ensure_ascii=False, allow_nan=False)

    # Sync Cloud Run deploy mirrors automatically
    cr_data_dir = os.path.join(BASE_DIR, "cloud_run_deploy", "data")
    if os.path.isdir(os.path.join(BASE_DIR, "cloud_run_deploy")):
        os.makedirs(cr_data_dir, exist_ok=True)
        shutil.copy2(out_roster_path, os.path.join(cr_data_dir, "cu_franchise_roster.json"))
        shutil.copy2(out_opponents_path, os.path.join(cr_data_dir, "cu_opponents_history.json"))

    if update_crew_master:
        crew_path = os.path.join(BASE_DIR, "crew_master_roster.json")
        with open(crew_path, "r", encoding="utf-8") as f:
            existing_crew = json.load(f)

        updated_crew = {}
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for p in active_players:
            meta = CANONICAL_PLAYER_META[p["display_name"]]
            ckey = meta["crew_key"]
            prev = existing_crew.get(ckey, {})
            if not prev and p["display_name"] == "Shane Hoffman":
                prev = existing_crew.get("#20 Shane Hoffman (White Pinnie / Black Sleeves)", {})

            entry = dict(prev)
            entry["player_id"] = p["player_id"]
            entry["name"] = ckey
            entry["display_name"] = p["display_name"]
            entry["cu_jersey"] = f"#{p['primary_jersey']}"
            entry["all_jerseys"] = [f"#{j}" for j in p["all_jerseys"]]
            entry["cu_team"] = "Campbell United"
            entry["roster_tier"] = p["roster_tier"]
            entry["majestic_ids"] = {
                k: (v[0] if len(v) == 1 else v) for k, v in p["majestic_ids"].items()
            }
            entry["career_summary"] = {
                "seasons_played": p["seasons_played"],
                "gp": p["gp"],
                "pts": p["pts"],
                "ppg": p["ppg"],
                "reb": p["reb"],
                "ast": p["ast"],
                "threepm": p["threepm"],
            }
            entry["permanent_traits"] = p["permanent_traits"]
            if p["display_name"] == "Nick Switzer" and "biometric_confidence" in entry:
                entry["biometric_confidence"] = (
                    "98% Ground-Truth Match (Verified in Nov 1 Misfits 2 s=1040s & s=3147s wearing Red #7 "
                    "with blonde/reddish-brown top-knot/bun; confirmed absent from Oct 15 pickup run)"
                )
            merged_anchors = dict(prev.get("biometric_anchors", {}))
            merged_anchors.update(p["biometric_anchors"])
            entry["biometric_anchors"] = merged_anchors
            entry["default_team_role"] = f"Campbell United #{p['primary_jersey']} / {p['role']}"
            if "outfit_history" not in entry:
                entry["outfit_history"] = {}
            entry["updated_at"] = now_iso
            updated_crew[ckey] = entry

        for k, v in existing_crew.items():
            if k not in updated_crew:
                entry = dict(v)
                if k == "#20 Shane Hoffman (White Pinnie / Black Sleeves)":
                    shane_p = player_by_name["Shane Hoffman"]
                    entry["majestic_ids"] = {
                        sk: (sv[0] if len(sv) == 1 else sv) for sk, sv in shane_p["majestic_ids"].items()
                    }
                updated_crew[k] = entry

        with open(crew_path, "w", encoding="utf-8") as f:
            json.dump(updated_crew, f, indent=2, ensure_ascii=False, allow_nan=False)

    print(
        f"[OK] Built {out_roster_path} ({os.path.getsize(out_roster_path) / 1024:.1f} KB) "
        f"& {out_opponents_path} ({os.path.getsize(out_opponents_path) / 1024:.1f} KB)."
    )
    print(
        f"     13 seasons | 96 games ({total_wins}-{total_losses}) | {len(active_players)} active players "
        f"(Core={tier_counts['full_time_core']}, Alumni={tier_counts['franchise_alumni']}, CallUps={tier_counts['guest_callup']}) "
        f"| {len(opponent_teams)} unique opponents | {len(opponent_players_top50)} top opponent scorers."
    )
    print(
        f"     Top 5 by Deterministic GP Sort (D1): "
        + ", ".join(f"#{p['rank']} {p['display_name']} ({p['gp']} GP, {p['pts']} PTS)" for p in active_players[:5])
    )


if __name__ == "__main__":
    build_franchise_roster(update_crew_master=("--update-crew-master" in sys.argv))

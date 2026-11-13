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
    532: {"won_championship": True, "championship_game_id": 1591, "label": "Holiday 2024 Red East Champions (7-1)"},
    442: {"won_championship": True, "championship_game_id": 1353, "label": "Summer 2025 Maroon Champions (6-3, 6-Game Win Streak)"},
    1767: {"won_championship": True, "championship_game_id": 5211, "label": "Fall 2026 D3 Champions (W 76-66 vs Mustangs)"},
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
    "2026-02-15_CU_vs_PimpsDown_recleague.json": ("Winter 2026", 13, 59),
    "2026-03-01_CU_vs_Treez_Playoffs_recleague.json": ("Winter 2026", 13, 120),
    "2026-03-01_CU_vs_LattoTalent_Champ_recleague.json": ("Winter 2026", 13, 121),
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
        "film_verified_note": "3x 1080p-verified dunks in Holiday '26 G3",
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


def parse_wall_clock_sec(wc):
    try:
        dt = datetime.strptime((wc or "").strip(), "%I:%M:%S %p")
        return dt.hour * 3600 + dt.minute * 60 + dt.second
    except Exception:
        return None


def build_franchise_roster():
    seasons_loaded, catalog_slugs = load_team_and_games()

    # Track global sums for mathematical verification
    raw_boxscore_totals = defaultdict(int)
    total_scoreboard_pf = 0
    total_scoreboard_pa = 0
    total_wins = 0
    total_losses = 0
    all_game_meta = {}
    season_summaries = []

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
        "team_fgm": 0,
        "team_raw_fga": 0,
        "team_clean_fga": 0,
        "team_threepm": 0,
        "team_orphan_opp_dreb": 0,
        "team_imputed_fga": 0,
        "per_game_hygiene": [],
    }

    # Chronological assist synergy accumulators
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

            # Identify fat-finger dropped shot attempts per player in PARTIAL_FG games
            clean_ids = {r["id"] for r in clean_logs}
            dropped_fga_by_pid = defaultdict(int)
            dropped_3pa_by_pid = defaultdict(int)
            for r in raw_nonnull_logs:
                if r.get("team_id") == tid and r.get("stat_type") == "shot" and r["id"] not in clean_ids:
                    dropped_fga_by_pid[r.get("player_id")] += 1
                    if int(r.get("value") or 0) == 3:
                        dropped_3pa_by_pid[r.get("player_id")] += 1

            if is_partial_fg:
                bx_cu_active = [b for b in gd.get("boxscore", []) if b.get("team_id") == tid and not b.get("dnp")]
                fgm_t = sum(int(b.get("fgm") or 0) for b in bx_cu_active)
                raw_fga_t = sum(int(b.get("fga") or 0) for b in bx_cu_active)
                tpm_t = sum(int(b.get("three_pm") or 0) for b in bx_cu_active)
                clean_fga_t = raw_fga_t - sum(dropped_fga_by_pid.values())
                orphan_opp = int(hyg["orphan_unlogged_team_misses"] or 0)
                partial_fg_team_rollup["games_count"] += 1
                partial_fg_team_rollup["game_ids"].append(gid)
                partial_fg_team_rollup["game_slugs"].append(slug)
                partial_fg_team_rollup["team_fgm"] += fgm_t
                partial_fg_team_rollup["team_raw_fga"] += raw_fga_t
                partial_fg_team_rollup["team_clean_fga"] += clean_fga_t
                partial_fg_team_rollup["team_threepm"] += tpm_t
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
                    "imputed_true_fg": hyg["imputed_true_fg"],
                    "imputed_true_fg_pct": hyg["imputed_true_fg_pct"],
                    "imputed_true_efg_pct": hyg["imputed_true_efg_pct"],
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
                "cu_score": cu_score,
                "opp_score": opp_score,
                "won": won,
                "score_str": score_str,
                "pbp_regime": pbp_regime,
            }

            sl_pids = {
                r.get("player_id")
                for r in raw_nonnull_logs
                if r.get("team_id") == tid and r.get("player_id") is not None
            }

            for b in gd.get("boxscore", []):
                if b.get("team_id") != tid:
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

                ppr = compute_ppr(pts, reb, ast, stl, blk, tov, pf)
                clean_fga = max(fgm, fga - dropped_fga_by_pid[pid])
                clean_threepa = max(threepm, threepa - dropped_3pa_by_pid[pid])
                clean_twopa = max(twopm, clean_fga - clean_threepa)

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
                    "score_str": score_str,
                    "is_close_grinder": is_close_grinder,
                    "is_blowout": is_blowout,
                    "pbp_regime": pbp_regime,
                    "is_partial_fg": is_partial_fg,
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
                    "reb": reb,
                    "ast": ast,
                    "stl": stl,
                    "blk": blk,
                    "tov": tov,
                    "pf": pf,
                    "techs": techs,
                    "ppr": ppr,
                })

                s_player_pts[ck] += pts
                s_player_reb[ck] += reb
                s_player_ast[ck] += ast
                s_player_gp[ck] += 1

            # Extract chronological 2-man assist->scorer synergy on live statlog games
            if is_live_statlog:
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

    # Add the 5 RecLeague Wall-Clock PBP games to chronological assist synergy
    for fn, (s_name, tid, gid) in RECLEAGUE_WALLCLOCK_GAMES.items():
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

    # Finalize team-level PARTIAL_FG hygiene rollup
    tfgm = partial_fg_team_rollup["team_fgm"]
    trfga = partial_fg_team_rollup["team_raw_fga"]
    tcfga = partial_fg_team_rollup["team_clean_fga"]
    ttpm = partial_fg_team_rollup["team_threepm"]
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
        "orphan_unlogged_team_misses": partial_fg_team_rollup["team_orphan_opp_dreb"],
        "team_imputed_true_fg": f"~{tfgm}/{tifga}",
        "team_imputed_true_fg_pct": round(100.0 * tfgm / max(1, tifga), 1),
        "team_imputed_true_efg_pct": round(100.0 * (tfgm + 0.5 * ttpm) / max(1, tifga), 1),
        "per_game": partial_fg_team_rollup["per_game_hygiene"],
    }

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

        tov_rel_games = [g for g in glogs if g["tov_reliable"]]
        tov_rel_gp = len(tov_rel_games)
        tov_rel_sum = sum(g["tov"] for g in tov_rel_games)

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
                p_fgm = sum(x["fgm"] for x in pfg_sg)
                p_cfga = sum(x["clean_fga"] for x in pfg_sg)
                p_3pm = sum(x["threepm"] for x in pfg_sg)
                p_c3pa = sum(x["clean_threepa"] for x in pfg_sg)
                tracked_partial_fg = {
                    "gp": len(pfg_sg),
                    "fg": f"{p_fgm}/{p_cfga}",
                    "fg_pct": round(100.0 * p_fgm / max(1, p_cfga), 1) if p_cfga > 0 else None,
                    "three_pt": f"{p_3pm}/{p_c3pa}",
                    "three_pct": round(100.0 * p_3pm / max(1, p_c3pa), 1) if p_c3pa > 0 else None,
                    "efg_pct": round(100.0 * (p_fgm + 0.5 * p_3pm) / max(1, p_cfga), 1) if p_cfga > 0 else None,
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
            tracked_shot_regime_stats = {
                "has_tracked_attempts": True,
                "regime": "REGIME_A_PARTIAL_FG",
                "games_scope": "Holiday 2026 G3 & G4",
                "gp": len(pfg_games),
                "game_ids": [g["game_id"] for g in pfg_games],
                "game_slugs": [g["game_slug"] for g in pfg_games],
                "pts": pf_pts,
                "fgm": pf_fgm,
                "raw_fga": pf_raw_fga,
                "clean_fga": pf_clean_fga,
                "logged_fg_str": f"{pf_fgm}/{pf_clean_fga}",
                "logged_fg_pct": round(100.0 * pf_fgm / pf_clean_fga, 1) if pf_clean_fga > 0 else None,
                "logged_efg_pct": round(100.0 * (pf_fgm + 0.5 * pf_3pm) / pf_clean_fga, 1) if pf_clean_fga > 0 else None,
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
            }
        else:
            tracked_shot_regime_stats = {
                "has_tracked_attempts": False,
                "regime": "MAKES_ONLY",
                "games_scope": "0 PARTIAL_FG appearances (all career games are makes-only)",
                "gp": 0,
                "logged_fg_str": None,
                "logged_fg_pct": None,
                "logged_efg_pct": None,
                "logged_three_str": None,
                "logged_three_pct": None,
                "logged_ft_str": None,
                "logged_ft_pct": None,
                "film_verified_note": meta.get("film_verified_note"),
                "team_imputed_efg_pct_context": None,
            }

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
        }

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
            "tov": tov,
            "tov_reliable_gp": tov_rel_gp,
            "tov_in_reliable_games": tov_rel_sum,
            "topg_reliable": round(tov_rel_sum / tov_rel_gp, 1) if tov_rel_gp > 0 else None,
            "pf": pf,
            "pfpg": round(pf / gp, 1),
            "techs": techs,
            "ppr_total": ppr_total,
            "ppr_pg": round(ppr_total / gp, 1),
            "pts_per_fgm": round(pts / fgm, 2) if fgm > 0 else None,
            "three_point_rate_of_fgm": round(100.0 * threepm / fgm, 1) if fgm > 0 else None,
            "ft_pts_share_pct": round(100.0 * ftm / pts, 1) if pts > 0 else None,
            "tracked_minutes_gp": sec_gp,
            "tracked_seconds_total": sec_tot,
            "tracked_mpg": round((sec_tot / 60.0) / sec_gp, 1) if sec_gp > 0 else None,
            "double_doubles": double_doubles,
            "triple_doubles": triple_doubles,
            "twenty_pt_games": twenty_pt_games,
            "thirty_pt_games": thirty_pt_games,
            "tracked_shot_regime_stats": tracked_shot_regime_stats,
            "career_highs": career_highs,
            "season_stats": season_stats,
            "permanent_traits": meta["permanent_traits"],
            "biometric_anchors": meta["biometric_anchors"],
        })

    # ANTI-SYCOPHANCY RULE D1: Deterministic sort strictly by (career_gp DESC, career_pts DESC, display_name ASC)
    active_players.sort(key=lambda p: (-p["gp"], -p["pts"], p["display_name"]))
    for rank_idx, p in enumerate(active_players, 1):
        p["rank"] = rank_idx

    player_by_name = {p["display_name"]: p for p in active_players}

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
            "passer_jersey": pp["primary_jersey"],
            "passer_label": pp["label"],
            "scorer_id": sp["player_id"],
            "scorer_name": scorer,
            "scorer_jersey": sp["primary_jersey"],
            "scorer_label": sp["label"],
            "assists": d["assists"],
            "two_pt_ast": d["two_pt_ast"],
            "three_pt_ast": d["three_pt_ast"],
            "pts_created": d["pts_created"],
            "games_together_with_ast": len(d["game_ids"]),
            "seasons": sorted(d["seasons"], key=lambda s: season_order.get(s, 99)),
            "sample_game": d["sample_game"],
        })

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

    # MATHEMATICAL PARITY VERIFICATION SUITE
    assert len(season_summaries) == 13, f"Expected 13 seasons, got {len(season_summaries)}"
    assert len(all_game_meta) == 96, f"Expected 96 finished games, got {len(all_game_meta)}"
    assert total_wins == 59 and total_losses == 37, f"Expected 59-37, got {total_wins}-{total_losses}"
    assert total_scoreboard_pf == 6335 and total_scoreboard_pa == 6023, (
        f"Unexpected scoreboard PF/PA: {total_scoreboard_pf}-{total_scoreboard_pa}"
    )

    for cat_key in ("pts", "reb", "ast", "stl", "blk", "tov", "pf", "techs", "fgm", "twopm", "threepm", "ftm"):
        player_sum = sum(p[cat_key] for p in active_players)
        assert player_sum == raw_boxscore_totals[cat_key], (
            f"Math parity mismatch on {cat_key}: players={player_sum} vs boxscores={raw_boxscore_totals[cat_key]}"
        )

    for p in active_players:
        assert sum(s["gp"] for s in p["season_stats"]) == p["gp"]
        assert sum(s["pts"] for s in p["season_stats"]) == p["pts"]
        assert sum(s["reb"] for s in p["season_stats"]) == p["reb"]
        assert sum(s["ast"] for s in p["season_stats"]) == p["ast"]
        assert p["twopm"] * 2 + p["threepm"] * 3 + p["ftm"] == p["pts"], f"Point formula mismatch for {p['display_name']}"
        assert "fg_pct" not in p and "three_pct" not in p and "ft_pct" not in p

    # Verify Anti-Sycophancy D1 ordering
    assert active_players[0]["display_name"] != "Nick Switzer", "D1 violation: operator must not be hardcoded #1"
    for i in range(len(active_players) - 1):
        a, b = active_players[i], active_players[i + 1]
        assert (a["gp"], a["pts"]) >= (b["gp"], b["pts"]), f"D1 sort violation between {a['display_name']} and {b['display_name']}"

    tier_counts = defaultdict(int)
    for p in active_players:
        tier_counts[p["roster_tier"]] += 1

    franchise_payload = {
        "schema_version": "1.0",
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
                "94 of 96 franchise games are MAKES_ONLY (FGM == FGA). Fake career FG%/3PT%/FT% are never computed; "
                "all-time cards show 2PM, 3PM, FTM & PTS/FGM, while tracked_shot_regime_stats isolates Holiday '26 G3 & G4 (PARTIAL_FG) "
                "paired with majestic_hygiene Possession-Imputed True eFG%."
            ),
        },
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
                    "Computed strictly over the 29 chronological PBP games (24 live iPad statlog games in Spring '26–Holiday '26 "
                    "+ 5 RecLeague wall-clock PBP games in Holiday '25–Winter '26) where assist and made basket timestamps are within <=12s, "
                    "excluding 67 zero-clock paper games whose statlogs are grouped by player."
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
        json.dump(franchise_payload, f, indent=2, ensure_ascii=False)

    # Enrich `crew_master_roster.json` while preserving 100% of existing Crew / Pickup / #2 Mo entries
    crew_path = os.path.join(BASE_DIR, "crew_master_roster.json")
    with open(crew_path, "r", encoding="utf-8") as f:
        existing_crew = json.load(f)

    updated_crew = {}
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. Insert all 28 active Campbell United players (Core, Alumni & Call-Ups) ordered deterministically by (GP DESC, PTS DESC)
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

    # 2. Preserve EVERY remaining existing key in `crew_master_roster.json` (Pickup, Oct 31 Crew, #2 Mo, Shane pickup alias)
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
        json.dump(updated_crew, f, indent=2, ensure_ascii=False)

    print(
        f"[OK] Built {out_roster_path} ({os.path.getsize(out_roster_path) / 1024:.1f} KB) "
        f"& enriched {crew_path} ({len(updated_crew)} entries)."
    )
    print(
        f"     13 seasons | 96 games ({total_wins}-{total_losses}) | {len(active_players)} active players "
        f"(Core={tier_counts['full_time_core']}, Alumni={tier_counts['franchise_alumni']}, CallUps={tier_counts['guest_callup']}) "
        f"+ {len(inactive_roster_entries)} 0-GP entries."
    )
    print(
        f"     Top 5 by Deterministic GP Sort (D1): "
        + ", ".join(f"#{p['rank']} {p['display_name']} ({p['gp']} GP, {p['pts']} PTS)" for p in active_players[:5])
    )


if __name__ == "__main__":
    build_franchise_roster()

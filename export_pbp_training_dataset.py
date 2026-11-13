"""
export_pbp_training_dataset.py — 96-Game Campbell United Play-by-Play, Collab Gold Label,
and Biometric Re-ID Training Dataset Exporter with Strict GroupKFold-by-Game Partitioning.

Guarantees zero data leakage:
1. Every play/event from a given `game_slug` / `game_id` is assigned to the exact same split.
2. All 4 Blind Re-Run Benchmark games (`Ricecookers G4`, `Misfits2 G3`, `Eagles`, `PimpsDown`,
   plus any newly synced out-of-sample YouTube benchmark game) are locked in
   `blind_benchmark_holdout` (`fold_id = -1`) and never enter `train` or `val`.
3. Remaining games are partitioned deterministically into 5 Regime-Stratified GroupKFold folds
   (`fold_id` 0 = `val`, `fold_id` 1..4 = `train`).
4. Roster biometric/kit priors are ordered deterministically by Games Played descending
   (Anti-Sycophancy Guardrail D1) with zero personal fallbacks (D5).
"""

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone


LOCKED_BENCHMARK_SLUGS = {
    "2026-11-08_CU_vs_Ricecookers_G4",
    "2026-11-01_CU_vs_Misfits2_G3",
    "2026-02-08_CU_vs_Eagles",
    "2026-02-15_CU_vs_PimpsDown",
    "2025-09-18_CU_vs_Calabreezees",
}


def load_json_safe(path, default_val):
    if not os.path.isfile(path):
        return default_val
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default_val


def load_jsonl_safe(path):
    rows = []
    if not os.path.isfile(path):
        return rows
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def infer_regime(cfg, events):
    explicit = str((cfg or {}).get("pbp_regime") or "").strip()
    if explicit:
        return explicit
    hyg = (cfg or {}).get("hygiene_summary") or {}
    if hyg.get("regime") == "PARTIAL_FG":
        return "REGIME_A_PARTIAL_FG"
    if str((cfg or {}).get("json_path") or "").endswith("_recleague.json"):
        return "REGIME_C_RECLEAGUE_WALLCLOCK"
    clocks = [str(e.get("game_clock") or "").strip() for e in (events or []) if isinstance(e, dict)]
    nonzero = [c for c in clocks if c and c not in ("0:00", "00:00") and not c.startswith("LED")]
    has_miss = any("MISS" in (e.get("tags") or []) or "Missed" in str(e.get("action") or "") for e in (events or []) if isinstance(e, dict))
    if has_miss and nonzero:
        return "REGIME_A_PARTIAL_FG"
    if nonzero:
        return "REGIME_B_LIVE_MAKES_ONLY"
    return "REGIME_D_ZERO_CLOCK_PAPER"


def assign_stratified_group_folds(game_meta_list, benchmark_slugs, n_folds=5):
    """
    Assigns every game deterministically:
    - Locked benchmark games -> split='blind_benchmark_holdout', fold_id=-1
    - Remaining games -> grouped by `pbp_regime`, sorted deterministically by `(date, slug)`,
      and round-robin assigned across `0..n_folds-1` so every fold has identical regime balance.
    """
    assignments = {}
    by_regime = defaultdict(list)

    for gm in game_meta_list:
        slug = gm["game_slug"]
        if slug in benchmark_slugs:
            assignments[slug] = {"split": "blind_benchmark_holdout", "fold_id": -1}
        else:
            by_regime[gm["pbp_regime"]].append(gm)

    for regime in sorted(by_regime.keys()):
        bucket = sorted(
            by_regime[regime],
            key=lambda g: (
                str(g.get("date") or ""),
                hashlib.sha1(g["game_slug"].encode("utf-8")).hexdigest()[:8],
                g["game_slug"],
            ),
        )
        for idx, gm in enumerate(bucket):
            fold_id = idx % n_folds
            split_name = "val" if fold_id == 0 else "train"
            assignments[gm["game_slug"]] = {"split": split_name, "fold_id": fold_id}

    return assignments


def build_reid_priors(crew_master, franchise_roster):
    """Build deterministic GP-ordered biometric/gear priors (Anti-Sycophancy D1 compliant)."""
    gp_lookup = {}
    roster_players = []
    if isinstance(franchise_roster, dict):
        roster_players = franchise_roster.get("players") or []
    elif isinstance(franchise_roster, list):
        roster_players = franchise_roster

    for p in roster_players:
        if not isinstance(p, dict):
            continue
        disp = str(p.get("display_name") or p.get("name") or "").strip()
        j = str(p.get("primary_jersey") or "").strip().lstrip("#")
        gp = int(p.get("gp") or 0)
        pts = int(p.get("pts") or 0)
        if disp:
            gp_lookup[disp.lower()] = (gp, pts)
            if j:
                gp_lookup[f"#{j} {disp}".lower()] = (gp, pts)
                gp_lookup[f"#{j} {disp.split()[0]}".lower()] = (gp, pts)

    priors = []
    if isinstance(crew_master, dict):
        for key, val in crew_master.items():
            if not isinstance(val, dict):
                continue
            name = str(val.get("name") or key).strip()
            gp_pts = gp_lookup.get(name.lower())
            if gp_pts is None:
                short_n = re_strip_jersey(name).lower()
                gp_pts = gp_lookup.get(short_n, (len(val.get("outfit_history") or {}), 0))
            bio = val.get("biometric_anchors") or {}
            priors.append({
                "player_key": key,
                "name": name,
                "cu_jersey": val.get("cu_jersey", ""),
                "cu_team": val.get("cu_team", val.get("default_team_role", "")),
                "career_gp_sort": int(gp_pts[0]),
                "career_pts_sort": int(gp_pts[1]),
                "hair_and_face": bio.get("hair_and_face", ""),
                "height_build": bio.get("height_build", ""),
                "footwear_and_gear": bio.get("footwear_and_gear", ""),
                "permanent_traits": val.get("permanent_traits", ""),
            })

    # Strict D1 deterministic sort: (career_gp DESC, career_pts DESC, name ASC)
    priors.sort(key=lambda r: (-r["career_gp_sort"], -r["career_pts_sort"], r["name"]))
    return priors


def re_strip_jersey(text):
    t = str(text or "").strip()
    if t.startswith("#"):
        parts = t.split(None, 1)
        return parts[1].strip() if len(parts) > 1 else t
    return t


def export_dataset(
    repo_root=".",
    out_json="data/pbp_training_export.json",
    out_jsonl=None,
    out_csv=None,
    n_folds=5,
):
    bundle = load_json_safe(os.path.join(repo_root, "majestic_games_bundle.json"), {})
    summary = load_json_safe(os.path.join(repo_root, "data", "cu_franchise_summary.json"), {})
    catalog = load_json_safe(os.path.join(repo_root, "data", "cu_games_catalog.json"), [])
    franchise_roster = load_json_safe(os.path.join(repo_root, "data", "cu_franchise_roster.json"), {})
    benchmark_res = load_json_safe(os.path.join(repo_root, "data", "pbp_v2_benchmark_results.json"), {})
    newly_synced = load_json_safe(os.path.join(repo_root, "data", "pbp_v2_newly_synced_game.json"), {})
    feedback = load_json_safe(os.path.join(repo_root, "training_feedback.json"), {})
    corrections_jsonl = load_jsonl_safe(os.path.join(repo_root, "training_corrections.jsonl"))
    crew_master = load_json_safe(os.path.join(repo_root, "crew_master_roster.json"), {})

    benchmark_slugs = set(LOCKED_BENCHMARK_SLUGS)
    if isinstance(newly_synced, dict):
        ns_slug = str(newly_synced.get("slug") or (newly_synced.get("config") or {}).get("slug") or "").strip()
        if ns_slug:
            benchmark_slugs.add(ns_slug)
    if isinstance(benchmark_res, dict):
        for g_entry in (benchmark_res.get("games") or benchmark_res.get("tests") or []):
            if isinstance(g_entry, dict):
                b_slug = str(g_entry.get("game_slug") or g_entry.get("slug") or "").strip()
                for part in b_slug.split("+"):
                    clean_part = part.strip()
                    if clean_part:
                        benchmark_slugs.add(clean_part)

    # Index catalog metadata if available (skipping UPCOMING / scheduled games)
    cat_by_slug = {}
    cat_list = catalog.get("games", []) if isinstance(catalog, dict) else (catalog if isinstance(catalog, list) else [])
    for row in cat_list:
        if not isinstance(row, dict) or not row.get("slug"):
            continue
        if str(row.get("pbp_regime") or "") == "UPCOMING" or str(row.get("status") or "").lower() in ("upcoming", "scheduled"):
            continue
        cat_by_slug[str(row["slug"])] = row
        if row.get("existing_bundle_slug"):
            cat_by_slug[str(row["existing_bundle_slug"])] = row
    if isinstance(summary, dict):
        for row in (summary.get("games") or []):
            if not isinstance(row, dict) or not row.get("slug"):
                continue
            if str(row.get("pbp_regime") or "") == "UPCOMING" or str(row.get("status") or "").lower() in ("upcoming", "scheduled"):
                continue
            if str(row["slug"]) not in cat_by_slug:
                cat_by_slug[str(row["slug"])] = row

    # Collect all games from bundle + catalog
    games_map = {}
    if isinstance(bundle, dict):
        for slug, g_obj in bundle.items():
            if not isinstance(g_obj, dict) or "events" not in g_obj:
                continue
            cfg = g_obj.get("config") or {}
            if str(cfg.get("pbp_regime") or "") == "UPCOMING" or str(cfg.get("status") or "").lower() in ("upcoming", "scheduled"):
                continue
            evs = g_obj.get("events") or []
            cat_meta = cat_by_slug.get(slug, {})
            regime = str(cat_meta.get("pbp_regime") or infer_regime(cfg, evs))
            date_str = str(cat_meta.get("date") or (slug[:10] if len(slug) >= 10 and slug[4] == "-" else ""))
            is_cu = bool(
                cat_meta
                or cfg.get("is_campbell_franchise")
                or str(cfg.get("cu_team_name") or "") in ("Campbell United", "Campbell Divided")
                or "_CU_vs_" in slug
                or "_CD_vs_" in slug
            )
            games_map[slug] = {
                "game_slug": slug,
                "game_id": cat_meta.get("game_id") or cfg.get("majestic_game_id") or cfg.get("id") or slug,
                "season": cat_meta.get("season") or cfg.get("season") or "",
                "date": date_str,
                "is_campbell_franchise": is_cu,
                "pbp_regime": regime,
                "has_video": bool(cfg.get("has_video") or cat_meta.get("local_mp4_path") or cfg.get("video_path")),
                "has_youtube": bool(cfg.get("has_youtube") or cfg.get("yt_id") or cat_meta.get("yt_id")),
                "yt_id": str(cfg.get("yt_id") or cat_meta.get("yt_id") or ""),
                "events": evs,
            }

    # Add any catalog games not yet in bundle (e.g. if run before bundle merge)
    for slug, cat_meta in cat_by_slug.items():
        if slug not in games_map:
            gid = cat_meta.get("game_id")
            raw_game_path = os.path.join(repo_root, "data", "cu_raw_seasons", "games", f"game_{gid}.json")
            raw_g = load_json_safe(raw_game_path, {})
            statlog = [r for r in (raw_g.get("statlog") or []) if isinstance(r, dict) and r.get("period") is not None]
            synth_evs = []
            for idx_s, r in enumerate(statlog, 1):
                synth_evs.append({
                    "idx": idx_s,
                    "statlog_id": r.get("id"),
                    "period": f"Period {r.get('period', 1)}",
                    "game_clock": r.get("clock") or "0:00",
                    "action": r.get("stat_type") or "stat",
                    "pts_added": int(r.get("value") or 0) if r.get("made") else 0,
                    "is_cu": r.get("team_id") == cat_meta.get("team_id"),
                    "s": None,
                })
            games_map[slug] = {
                "game_slug": slug,
                "game_id": gid or slug,
                "season": cat_meta.get("season") or "",
                "date": str(cat_meta.get("date") or ""),
                "is_campbell_franchise": True,
                "pbp_regime": str(cat_meta.get("pbp_regime") or "REGIME_D_ZERO_CLOCK_PAPER"),
                "has_video": bool(cat_meta.get("local_mp4_path")),
                "has_youtube": bool(cat_meta.get("yt_id")),
                "yt_id": str(cat_meta.get("yt_id") or ""),
                "events": synth_evs,
            }

    # Include 2026-10-31 pickup session for gold RLHF corrections
    if "2026-10-31" not in games_map:
        games_map["2026-10-31"] = {
            "game_slug": "2026-10-31",
            "game_id": "pickup_2026_10_31",
            "season": "Pickup Crew",
            "date": "2026-10-31",
            "is_campbell_franchise": False,
            "pbp_regime": "PICKUP_SELF_SUPERVISED",
            "has_video": True,
            "has_youtube": False,
            "yt_id": "",
            "events": [],
        }

    fold_map = assign_stratified_group_folds(list(games_map.values()), benchmark_slugs, n_folds=n_folds)

    collab_cals = feedback.get("collab_calibrations") or {}
    collab_anchors = feedback.get("collab_game_anchors") or {}
    collab_live_tags = feedback.get("collab_live_tags") or {}

    records = []
    for slug in sorted(games_map.keys()):
        gm = games_map[slug]
        split_info = fold_map[slug]
        split_name = split_info["split"]
        fold_id = split_info["fold_id"]
        is_blind = split_name == "blind_benchmark_holdout"
        anchor_obj = collab_anchors.get(slug) if isinstance(collab_anchors, dict) else None
        cal_map = collab_cals.get(slug) if isinstance(collab_cals, dict) else {}

        for idx_e, ev in enumerate(gm["events"], 1):
            if not isinstance(ev, dict):
                continue
            pkey = str(ev.get("play_key") or ev.get("statlog_id") or ev.get("id") or ev.get("idx") or idx_e)
            cal = cal_map.get(pkey) if isinstance(cal_map, dict) else None

            raw_s = ev.get("orig_s", ev.get("s"))
            splash_s = ev.get("splash_s", raw_s)
            gold_drift = None

            if isinstance(cal, dict) and cal.get("status", "verified") in ("verified", "calibrated", "confirmed", "gold"):
                label_tier = "TIER_1_COLLAB_GOLD"
                if cal.get("splash_s") is not None:
                    splash_s = float(cal["splash_s"])
                if cal.get("splash_s") is not None and cal.get("orig_s") is not None:
                    gold_drift = round(float(cal["splash_s"]) - float(cal["orig_s"]), 2)
            elif str(ev.get("collab_status") or "").startswith("verified") or (gm["has_video"] and ev.get("isMajesticVerified") and splash_s is not None):
                label_tier = "TIER_1_FILM_SYNCED"
            elif int(ev.get("pts_added") or 0) > 0 or "Foul" in str(ev.get("action") or ""):
                label_tier = "TIER_2_SCOREBOARD_SILVER"
            else:
                label_tier = "TIER_3_TABLE_APPROX"

            if anchor_obj and not is_blind and raw_s is not None and label_tier != "TIER_1_COLLAB_GOLD":
                delta = float(anchor_obj.get("delta_s") or 0.0)
                splash_s = round(float(raw_s) + delta, 2)
                gold_drift = round(delta, 2)

            rec = {
                "record_id": f"{slug}::{pkey}",
                "game_slug": slug,
                "game_id": gm["game_id"],
                "season": gm["season"],
                "date": gm["date"],
                "is_campbell_franchise": gm["is_campbell_franchise"],
                "split": split_name,
                "fold_id": fold_id,
                # Input features X (safe at test inference time — zero target timestamps)
                "X_period": str(ev.get("period") or "1st Half"),
                "X_raw_game_clock": str(ev.get("game_clock") or "0:00"),
                "X_action": str(ev.get("action") or "Play"),
                "X_pts_added": int(ev.get("pts_added") or 0),
                "X_is_cu": bool(ev.get("is_cu", True)),
                "X_cu_score": int(ev.get("cu_score") or 0),
                "X_opp_score": int(ev.get("opp_score") or 0),
                "X_pbp_regime": gm["pbp_regime"],
                "X_has_video": gm["has_video"],
                "X_has_youtube": gm["has_youtube"],
                # Supervision targets y (masked in blind_feature_only evaluation)
                "y_label_tier": label_tier,
                "y_gold_video_s": round(float(splash_s), 2) if splash_s is not None else None,
                "y_drift_delta_s": gold_drift,
                "y_player": str((cal or {}).get("verified_player") or ev.get("player") or "Unassigned (Team)"),
                "y_assist": (cal or {}).get("verified_assist") or ev.get("assist_player"),
            }
            records.append(rec)

    # Fold in explicit RLHF / Collab JSONL corrections with group-consistent splits
    gold_corrections = []
    for row in corrections_jsonl:
        sess = str(row.get("game_slug") or row.get("session_id") or "2026-10-31")
        sp_info = fold_map.get(sess, {"split": "train", "fold_id": 1})
        gold_corrections.append({
            "session_id": sess,
            "split": sp_info["split"],
            "fold_id": sp_info["fold_id"],
            "event": row.get("event"),
            "play_key": row.get("play_key"),
            "video_seconds": row.get("video_seconds"),
            "drift_delta_s": row.get("drift_delta_s"),
            "failure_mode": row.get("failure_mode"),
            "timestamp": row.get("timestamp"),
        })

    # Zero-Leakage Mathematical Verification
    games_by_split = defaultdict(set)
    for r in records:
        games_by_split[r["split"]].add(r["game_slug"])
    train_val_overlap = games_by_split["train"] & games_by_split["val"]
    train_bench_overlap = games_by_split["train"] & games_by_split["blind_benchmark_holdout"]
    val_bench_overlap = games_by_split["val"] & games_by_split["blind_benchmark_holdout"]
    assert not train_val_overlap, f"Leakage between train and val: {train_val_overlap}"
    assert not train_bench_overlap, f"Leakage between train and benchmark: {train_bench_overlap}"
    assert not val_bench_overlap, f"Leakage between val and benchmark: {val_bench_overlap}"

    cu_games = [g for g in games_map.values() if g["is_campbell_franchise"]]
    regime_counts = Counter(g["pbp_regime"] for g in cu_games)
    split_record_counts = Counter(r["split"] for r in records)
    tier_counts = Counter(r["y_label_tier"] for r in records)

    export_payload = {
        "schema_version": "pbp_training_export_v2.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "partition_strategy": f"{n_folds}-Fold Regime-Stratified GroupKFold by game_slug + Locked 4-Game Blind Benchmark Holdout",
        "leakage_audit": {
            "zero_game_overlap_verified": True,
            "train_games_count": len(games_by_split["train"]),
            "val_games_count": len(games_by_split["val"]),
            "blind_benchmark_games_count": len(games_by_split["blind_benchmark_holdout"]),
            "locked_benchmark_slugs": sorted(benchmark_slugs),
            "train_val_overlap_count": len(train_val_overlap),
            "train_benchmark_overlap_count": len(train_bench_overlap),
            "val_benchmark_overlap_count": len(val_bench_overlap),
        },
        "summary": {
            "total_games_exported": len(games_map),
            "campbell_franchise_games_count": len(cu_games),
            "total_play_records": len(records),
            "split_record_counts": dict(split_record_counts),
            "label_tier_counts": dict(tier_counts),
            "cu_games_by_regime": dict(regime_counts),
            "gold_jsonl_events_count": len(gold_corrections),
            "collab_anchored_games_count": len(collab_anchors) if isinstance(collab_anchors, dict) else 0,
            "collab_live_tags_count": sum(len(v) for v in collab_live_tags.values() if isinstance(v, list)) if isinstance(collab_live_tags, dict) else 0,
        },
        "reid_gallery_priors": build_reid_priors(crew_master, franchise_roster),
        "gold_corrections": gold_corrections,
        "collab_game_anchors": collab_anchors,
        "csv_columns": [
            "record_id", "game_slug", "game_id", "season", "date", "split", "fold_id",
            "X_period", "X_raw_game_clock", "X_action", "X_pts_added", "X_is_cu",
            "X_cu_score", "X_opp_score", "X_pbp_regime", "X_has_video", "X_has_youtube",
            "y_label_tier", "y_gold_video_s", "y_drift_delta_s", "y_player", "y_assist",
        ],
        "records": records,
    }

    out_abs = os.path.join(repo_root, out_json) if not os.path.isabs(out_json) else out_json
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    with open(out_abs, "w", encoding="utf-8") as f:
        json.dump(export_payload, f, indent=2)

    if out_jsonl:
        jl_abs = os.path.join(repo_root, out_jsonl) if not os.path.isabs(out_jsonl) else out_jsonl
        os.makedirs(os.path.dirname(jl_abs), exist_ok=True)
        with open(jl_abs, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")

    if out_csv and records:
        csv_abs = os.path.join(repo_root, out_csv) if not os.path.isabs(out_csv) else out_csv
        os.makedirs(os.path.dirname(csv_abs), exist_ok=True)
        cols = export_payload["csv_columns"]
        with open(csv_abs, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

    return export_payload


def main():
    parser = argparse.ArgumentParser(description="Export GroupKFold PBP + Collab Gold Training Dataset.")
    parser.add_argument("--repo-root", default=".", help="Path to bball_annotation repository root.")
    parser.add_argument("--out-json", default="data/pbp_training_export.json", help="Output master JSON path.")
    parser.add_argument("--out-jsonl", default=None, help="Optional JSONL output path.")
    parser.add_argument("--out-csv", default=None, help="Optional CSV output path.")
    parser.add_argument("--folds", type=int, default=5, help="Number of GroupKFold folds for non-benchmark games.")
    args = parser.parse_args()

    payload = export_dataset(
        repo_root=args.repo_root,
        out_json=args.out_json,
        out_jsonl=args.out_jsonl,
        out_csv=args.out_csv,
        n_folds=args.folds,
    )
    s = payload["summary"]
    la = payload["leakage_audit"]
    print(
        f"[export_pbp_training_dataset] Exported {s['total_play_records']} records across "
        f"{s['total_games_exported']} games ({s['campbell_franchise_games_count']} CU franchise) -> {args.out_json}"
    )
    print(
        f"  Splits (games): train={la['train_games_count']}, val={la['val_games_count']}, "
        f"blind_benchmark={la['blind_benchmark_games_count']} | Zero-Overlap Verified={la['zero_game_overlap_verified']}"
    )
    print(f"  Label Tiers   : {s['label_tier_counts']}")


if __name__ == "__main__":
    main()

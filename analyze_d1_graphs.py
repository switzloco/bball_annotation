#!/usr/bin/env python3
"""
analyze_d1_graphs.py — Open-Source ($0) Graph Data Science, Community Detection,
Centrality, Network Disruption & Height/Positional Matchup Engine for Majestic D1
vs. Campbell United (Holiday '26 Undefeated D2 Champions moving up to D1).

Also exports a ready-to-run Free Neo4j Community Cypher seed file (`data/d1_graph_lab/d1_neo4j_seed.cypher`)
so any query taught in the 5-part series can be run directly in Neo4j Community / Aura Free ($0).
"""

from __future__ import annotations

import glob
import json
import os
from collections import defaultdict
from datetime import datetime
import networkx as nx
import majestic_hygiene as mh

D1_TEAMS = {
    2335: "Calabreezees",
    2345: "Misfits 1",
    2354: "Out The Net",
    2359: "Out of Shape",
    2344: "Fleetwork",
    2369: "Lockdown Elite",
}

CU_TID = 2348


def parse_ts(s: str | None) -> float | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def analyze_team_pool(team_map: dict[int, str], game_dicts: list[dict]) -> dict[str, dict]:
    team_data = {}
    for tid, tname in team_map.items():
        team_data[tid] = {
            "tid": tid,
            "name": tname,
            "gp": 0,
            "wins": 0,
            "losses": 0,
            "forfeit_wins": 0,
            "forfeit_losses": 0,
            "pf": 0,
            "pa": 0,
            "logged_fgm": 0,
            "logged_fga": 0,
            "logged_3pm": 0,
            "logged_3pa": 0,
            "orphan_opp_dreb": 0,
            "total_ast": 0,
            "linked_ast": 0,
            "players": {},
            "assist_edges": defaultdict(lambda: {"count": 0, "pts": 0, "three_pm": 0, "two_pm": 0}),
            "transition_edges": defaultdict(lambda: {"count": 0, "pts": 0}),
            "co_court_edges": defaultdict(lambda: {"games": 0, "shared_min_est": 0.0, "net_diff": 0}),
            "game_results": [],
        }

    seen_gids = set()
    sorted_games = sorted(game_dicts, key=lambda x: str((x.get("game") or {}).get("scheduled_at") or ""))
    for gd in sorted_games:
        g = gd.get("game") or {}
        gid = g.get("id")
        if not gid or gid in seen_gids:
            continue
        htid, atid = g.get("home_team_id"), g.get("away_team_id")
        if htid not in team_data and atid not in team_data:
            continue
        seen_gids.add(gid)

        hs, as_ = int(g.get("home_score") or 0), int(g.get("away_score") or 0)
        is_forfeit = (g.get("forfeit_team_id") is not None) or (hs == 20 and as_ == 0) or (hs == 0 and as_ == 20)
        bx_all = [b for b in (gd.get("boxscore") or []) if not b.get("dnp")]
        game_tracks_misses = sum(max(0, int(b.get("fga") or 0) - int(b.get("fgm") or 0)) for b in bx_all) > 0

        for side_tid, opp_tid, opp_nm, my_s, op_s in [
            (htid, atid, g.get("away_team"), hs, as_),
            (atid, htid, g.get("home_team"), as_, hs),
        ]:
            if side_tid not in team_data:
                continue
            td = team_data[side_tid]
            if is_forfeit:
                if my_s > op_s:
                    td["forfeit_wins"] += 1
                else:
                    td["forfeit_losses"] += 1
                continue
            td["gp"] += 1
            if my_s > op_s:
                td["wins"] += 1
            else:
                td["losses"] += 1
            td["pf"] += my_s
            td["pa"] += op_s
            td["game_results"].append(
                {
                    "gid": gid,
                    "date": str(g.get("scheduled_at"))[:10],
                    "opp": team_map.get(opp_tid) or str(opp_nm or opp_tid),
                    "score": f"{my_s}-{op_s}",
                    "win": my_s > op_s,
                    "diff": my_s - op_s,
                }
            )

            active_p = []
            for b in gd.get("boxscore") or []:
                if b.get("team_id") != side_tid or b.get("dnp"):
                    continue
                secs = int(b.get("seconds_played") or 0)
                pts = int(b.get("points") or 0)
                reb = int(b.get("rebounds") or 0)
                ast = int(b.get("assists") or 0)
                stl = int(b.get("steals") or 0)
                blk = int(b.get("blocks") or 0)
                tov = int(b.get("turnovers") or 0)
                fls = int(b.get("fouls") or 0)
                fgm = int(b.get("fgm") or 0)
                fga = int(b.get("fga") or 0)
                tpm = int(b.get("three_pm") or 0)
                tpa = int(b.get("three_pa") or 0)
                ftm = int(b.get("ftm") or 0)
                fta = int(b.get("fta") or 0)
                if secs == 0 and (pts + reb + ast + stl + blk + tov + fls + fga) == 0:
                    continue
                pid = b["player_id"]
                jnum = str(b.get("jersey_number") or "").strip()
                raw_nm = str(b.get("name") or "").strip()
                pname = f"#{jnum} {raw_nm}".strip() if jnum else raw_nm
                td["logged_fgm"] += fgm
                td["logged_fga"] += fga
                td["logged_3pm"] += tpm
                td["logged_3pa"] += tpa
                td["total_ast"] += ast
                p_rec = td["players"].setdefault(
                    pid,
                    {
                        "pid": pid,
                        "label": pname,
                        "name": raw_nm,
                        "jersey": jnum,
                        "gp": 0,
                        "close_gp": 0,
                        "pts": 0,
                        "reb": 0,
                        "ast": 0,
                        "stl": 0,
                        "blk": 0,
                        "tov": 0,
                        "pf": 0,
                        "fgm": 0,
                        "fga": 0,
                        "tpm": 0,
                        "tpa": 0,
                        "tracked_tpm": 0,
                        "tracked_tpa": 0,
                        "ftm": 0,
                        "fta": 0,
                        "sec": 0,
                        "fouled_out_gp": 0,
                        "plus_minus_game_sum": 0,
                    },
                )
                p_rec["gp"] += 1
                if abs(my_s - op_s) <= 10:
                    p_rec["close_gp"] += 1
                p_rec["pts"] += pts
                p_rec["reb"] += reb
                p_rec["ast"] += ast
                p_rec["stl"] += stl
                p_rec["blk"] += blk
                p_rec["tov"] += tov
                p_rec["pf"] += fls
                p_rec["fgm"] += fgm
                p_rec["fga"] += fga
                p_rec["tpm"] += tpm
                p_rec["tpa"] += tpa
                if game_tracks_misses:
                    p_rec["tracked_tpm"] += tpm
                    p_rec["tracked_tpa"] += tpa
                p_rec["ftm"] += ftm
                p_rec["fta"] += fta
                p_rec["sec"] += secs
                if fls >= 5:
                    p_rec["fouled_out_gp"] += 1
                p_rec["plus_minus_game_sum"] += my_s - op_s
                active_p.append((pid, pname, secs if secs > 0 else 1500))

            for i in range(len(active_p)):
                for j in range(i + 1, len(active_p)):
                    p1, _, s1 = active_p[i]
                    p2, _, s2 = active_p[j]
                    key = tuple(sorted([p1, p2]))
                    ce = td["co_court_edges"][key]
                    ce["games"] += 1
                    ce["shared_min_est"] += min(s1, s2) / 60.0
                    ce["net_diff"] += my_s - op_s

        if is_forfeit:
            continue

        raw_sl = [
            e
            for e in (gd.get("statlog") or [])
            if e.get("period") is not None and e.get("stat_type") != "dnp"
        ]
        raw_sl.sort(key=lambda e: (parse_ts(e.get("logged_at")) or 0.0, e.get("id") or 0))

        # Orphan Opp DREB check (Majestic Hygiene Rule #1)
        for idx, ev in enumerate(raw_sl):
            if ev.get("stat_type") == "rebound":
                reb_tid = ev.get("team_id")
                has_prior_miss = False
                t_reb = parse_ts(ev.get("logged_at")) or 0
                for k in range(max(0, idx - 3), idx):
                    pev = raw_sl[k]
                    if (t_reb - (parse_ts(pev.get("logged_at")) or 0)) <= 14.0:
                        if pev.get("stat_type") in ("shot", "freethrow") and pev.get("made") is False:
                            has_prior_miss = True
                            break
                if not has_prior_miss:
                    opp_of_reb = atid if reb_tid == htid else htid
                    if opp_of_reb in team_data:
                        prev_ev = raw_sl[idx - 1] if idx > 0 else None
                        if not (
                            prev_ev
                            and prev_ev.get("team_id") != reb_tid
                            and prev_ev.get("made") is True
                            and (t_reb - (parse_ts(prev_ev.get("logged_at")) or 0)) <= 5.0
                        ):
                            team_data[opp_of_reb]["orphan_opp_dreb"] += 1

        # Assist -> Made Shot bipartite temporal matching (zero self-assist invariant)
        for side_tid in (htid, atid):
            if side_tid not in team_data:
                continue
            td = team_data[side_tid]
            team_evs = [e for e in raw_sl if e.get("team_id") == side_tid]
            assists = [e for e in team_evs if e.get("stat_type") == "assist" and e.get("player_id")]
            makes = [
                e
                for e in team_evs
                if e.get("stat_type") == "shot" and e.get("made") is True and e.get("player_id")
            ]
            used_makes = set()
            for a in assists:
                ta = parse_ts(a.get("logged_at")) or 0
                best_m = None
                best_dt = 999.0
                for m in makes:
                    if m["id"] in used_makes:
                        continue
                    if m.get("player_id") == a.get("player_id"):
                        continue
                    tm = parse_ts(m.get("logged_at")) or 0
                    dt = abs(tm - ta)
                    if dt <= 9.0 and a.get("period") == m.get("period") and dt < best_dt:
                        best_dt = dt
                        best_m = m
                if best_m is not None:
                    used_makes.add(best_m["id"])
                    td["linked_ast"] += 1
                    u = a["player_id"]
                    v = best_m["player_id"]
                    pts = int(best_m.get("points") or best_m.get("value") or 2)
                    ed = td["assist_edges"][(u, v)]
                    ed["count"] += 1
                    ed["pts"] += pts
                    if pts == 3:
                        ed["three_pm"] += 1
                    else:
                        ed["two_pm"] += 1

        # Transition Steal/Block -> Made Shot within 12s
        for idx, ev in enumerate(raw_sl):
            if (
                ev.get("stat_type") in ("steal", "block")
                and ev.get("team_id") in team_data
                and ev.get("player_id")
            ):
                stid = ev["team_id"]
                t0 = parse_ts(ev.get("logged_at")) or 0
                for k in range(idx + 1, min(len(raw_sl), idx + 5)):
                    nev = raw_sl[k]
                    dt = (parse_ts(nev.get("logged_at")) or 0) - t0
                    if dt > 12.0:
                        break
                    if (
                        nev.get("team_id") == stid
                        and nev.get("stat_type") == "shot"
                        and nev.get("made") is True
                        and nev.get("player_id")
                    ):
                        te = team_data[stid]["transition_edges"][(ev["player_id"], nev["player_id"])]
                        te["count"] += 1
                        te["pts"] += int(nev.get("points") or 2)
                        break

    summary_out = {}
    for tid, td in team_data.items():
        players = td["players"]
        G_dir = nx.DiGraph()
        G_undir = nx.Graph()
        for pid, p in players.items():
            G_dir.add_node(pid, **p)
            G_undir.add_node(pid, **p)

        for (u, v), ed in td["assist_edges"].items():
            if u in G_dir and v in G_dir:
                G_dir.add_edge(
                    u, v, weight=ed["pts"], count=ed["count"], three_pm=ed["three_pm"], two_pm=ed["two_pm"]
                )
                if G_undir.has_edge(u, v):
                    G_undir[u][v]["ast_pts"] = G_undir[u][v].get("ast_pts", 0) + ed["pts"]
                    G_undir[u][v]["weight"] += ed["pts"] * 2.0
                else:
                    G_undir.add_edge(u, v, weight=ed["pts"] * 2.0, ast_pts=ed["pts"], shared_games=0)

        for (u, v), ce in td["co_court_edges"].items():
            if u in G_undir and v in G_undir:
                if G_undir.has_edge(u, v):
                    G_undir[u][v]["shared_games"] = ce["games"]
                    G_undir[u][v]["weight"] += ce["games"] * 1.5
                else:
                    G_undir.add_edge(u, v, weight=ce["games"] * 1.5, ast_pts=0, shared_games=ce["games"])

        pr = nx.pagerank(G_dir, weight="weight") if G_dir.number_of_edges() > 0 else {n: 0 for n in G_dir}
        betw = (
            nx.betweenness_centrality(
                G_undir, weight=lambda u, v, d: 1.0 / max(0.1, d.get("weight", 1.0))
            )
            if G_undir.number_of_nodes() > 2
            else {n: 0 for n in G_undir}
        )
        out_w = dict(G_dir.out_degree(weight="weight"))
        in_w = dict(G_dir.in_degree(weight="weight"))
        out_c = dict(G_dir.out_degree(weight="count"))
        in_c = dict(G_dir.in_degree(weight="count"))

        G_ast_undir = nx.Graph()
        for pid in players:
            G_ast_undir.add_node(pid)
        for (u, v), ed in td["assist_edges"].items():
            if u in G_ast_undir and v in G_ast_undir:
                if G_ast_undir.has_edge(u, v):
                    G_ast_undir[u][v]["weight"] += ed["pts"]
                else:
                    G_ast_undir.add_edge(u, v, weight=ed["pts"])
        active_sub = G_ast_undir.subgraph([n for n, d in G_ast_undir.degree() if d > 0])
        if active_sub.number_of_edges() >= 2:
            comms_raw = list(nx.community.louvain_communities(active_sub, weight="weight", seed=42))
            modularity = round(nx.community.modularity(active_sub, comms_raw, weight="weight"), 3)
        else:
            comms_raw = [set(active_sub.nodes())] if active_sub.number_of_nodes() else []
            modularity = 0.0

        communities = []
        for idx_c, cset in enumerate(
            sorted(comms_raw, key=lambda c: sum(players[x]["pts"] for x in c), reverse=True), 1
        ):
            internal_pts = sum(
                ed["pts"] for (u, v), ed in td["assist_edges"].items() if u in cset and v in cset
            )
            communities.append(
                {
                    "community_id": idx_c,
                    "members": [
                        (players[x]["name"] if tid == CU_TID else players[x]["label"])
                        for x in sorted(
                            cset,
                            key=lambda x: (
                                players[x]["gp"],
                                players[x]["close_gp"],
                                players[x]["sec"],
                                players[x]["pts"],
                            ),
                            reverse=True,
                        )
                    ],
                    "combined_pts": sum(players[x]["pts"] for x in cset),
                    "internal_assisted_pts": internal_pts,
                }
            )

        total_ast_pts = max(1, sum(ed["pts"] for ed in td["assist_edges"].values()))
        node_disruption = []
        for pid, p in players.items():
            created_pts = out_w.get(pid, 0)
            finished_ast_pts = in_w.get(pid, 0)
            edge_pts_touching = sum(
                ed["pts"] for (u, v), ed in td["assist_edges"].items() if u == pid or v == pid
            )
            pct_flow = round(100.0 * edge_pts_touching / total_ast_pts, 1)
            pct_team_pts_involved = round(100.0 * (p["pts"] + created_pts) / max(1, td["pf"]), 1)
            mpg = round((p["sec"] / 60.0) / max(1, p["gp"]), 1)
            node_disruption.append(
                {
                    "pid": pid,
                    "player": p["label"],
                    "name": p["name"],
                    "jersey": p["jersey"],
                    "gp": p["gp"],
                    "close_gp": p["close_gp"],
                    "mpg": mpg,
                    "ppg": round(p["pts"] / max(1, p["gp"]), 1),
                    "rpg": round(p["reb"] / max(1, p["gp"]), 1),
                    "apg": round(p["ast"] / max(1, p["gp"]), 1),
                    "spg": round(p["stl"] / max(1, p["gp"]), 1),
                    "bpg": round(p["blk"] / max(1, p["gp"]), 1),
                    "pfpg": round(p["pf"] / max(1, p["gp"]), 1),
                    "fouled_out_gp": p["fouled_out_gp"],
                    "three_pm": p["tpm"],
                    "three_pa": p["tpa"],
                    "tracked_three_pm": p["tracked_tpm"],
                    "tracked_three_pa": p["tracked_tpa"],
                    "three_str": (
                        f"{p['tpm']}x 3PM ({p['tracked_tpm']}/{p['tracked_tpa']} tracked)"
                        if p["tracked_tpa"] < p["tpa"] and p["tracked_tpa"] > 0
                        else f"{p['tpm']}/{p['tpa']}"
                    ),
                    "ft_str": f"{p['ftm']}/{p['fta']}",
                    "pagerank": round(pr.get(pid, 0), 4),
                    "betweenness": round(betw.get(pid, 0), 4),
                    "ast_out_cnt": out_c.get(pid, 0),
                    "ast_out_pts": created_pts,
                    "ast_in_cnt": in_c.get(pid, 0),
                    "ast_in_pts": finished_ast_pts,
                    "flow_disruption_pct": pct_flow,
                    "offense_involvement_pct": pct_team_pts_involved,
                }
            )
        node_disruption.sort(
            key=lambda x: (x["flow_disruption_pct"], x["offense_involvement_pct"]), reverse=True
        )

        top_edges = []
        for (u, v), ed in sorted(
            td["assist_edges"].items(), key=lambda kv: (kv[1]["pts"], kv[1]["count"]), reverse=True
        )[:10]:
            if u in players and v in players:
                top_edges.append(
                    {
                        "from_pid": u,
                        "to_pid": v,
                        "from": players[u]["label"],
                        "to": players[v]["label"],
                        "assists": ed["count"],
                        "pts": ed["pts"],
                        "three_pm": ed["three_pm"],
                        "two_pm": ed["two_pm"],
                        "share_of_ast_pts_pct": round(100.0 * ed["pts"] / total_ast_pts, 1),
                    }
                )

        top_transitions = []
        for (u, v), te in sorted(
            td["transition_edges"].items(), key=lambda kv: (kv[1]["pts"], kv[1]["count"]), reverse=True
        )[:5]:
            if u in players and v in players:
                top_transitions.append(
                    {
                        "spark": players[u]["label"],
                        "finisher": players[v]["label"],
                        "count": te["count"],
                        "pts": te["pts"],
                    }
                )

        imp_fga = max(td["logged_fga"], td["logged_fgm"] + int(round(td["orphan_opp_dreb"] * 0.72)))
        if td["logged_fga"] > td["logged_fgm"]:
            imp_fga = td["logged_fga"] + int(round(td["orphan_opp_dreb"] * 0.45))
        raw_fg = round(100.0 * td["logged_fgm"] / max(1, td["logged_fga"]), 1)
        true_fg_est = round(100.0 * td["logged_fgm"] / max(1, imp_fga), 1)
        true_efg_est = round(
            100.0 * (td["logged_fgm"] + 0.5 * td["logged_3pm"]) / max(1, imp_fga), 1
        )

        top1_flow = node_disruption[0]["flow_disruption_pct"] if node_disruption else 0.0
        top2_set = {x["pid"] for x in node_disruption[:2]}
        top2_edge_pts = sum(
            ed["pts"] for (u, v), ed in td["assist_edges"].items() if u in top2_set or v in top2_set
        )
        top2_flow = round(100.0 * top2_edge_pts / total_ast_pts, 1)

        if top1_flow >= 52.0:
            archetype = "Heliocentric Hub-and-Spoke"
        elif top2_flow >= 74.0:
            archetype = "Dual-Core Binary Star"
        else:
            archetype = "Distributed Passing Mesh"

        summary_out[td["name"]] = {
            "tid": tid,
            "team": td["name"],
            "played_gp": td["gp"],
            "record_played": f"{td['wins']}-{td['losses']}",
            "forfeits": f"{td['forfeit_wins']}W-{td['forfeit_losses']}L",
            "ppg": round(td["pf"] / max(1, td["gp"]), 1),
            "opp_ppg": round(td["pa"] / max(1, td["gp"]), 1),
            "diff_pg": round((td["pf"] - td["pa"]) / max(1, td["gp"]), 1),
            "raw_fg_pct": raw_fg,
            "imputed_true_fg_pct": true_fg_est,
            "imputed_efg_pct": true_efg_est,
            "three_pm_pg": round(td["logged_3pm"] / max(1, td["gp"]), 1),
            "total_ast": td["total_ast"],
            "linked_ast": td["linked_ast"],
            "modularity": modularity,
            "top1_hub_flow_pct": top1_flow,
            "top2_hub_flow_pct": top2_flow,
            "topology_archetype": archetype,
            "communities": communities,
            "top_hubs": node_disruption[:8],
            "all_players": node_disruption,
            "top_edges": top_edges,
            "top_transitions": top_transitions,
            "games": td["game_results"],
        }
    return summary_out


def export_cypher_seed(d1_summary: dict, cu_summary: dict, out_path: str) -> None:
    lines = [
        "// Free ($0) Neo4j Community Edition / Neo4j Desktop Cypher Seed",
        "// Campbell United -> Majestic Division 1 Graph Intelligence Lab",
        "CREATE CONSTRAINT player_pid IF NOT EXISTS FOR (p:Player) REQUIRE p.pid IS UNIQUE;",
        "CREATE CONSTRAINT team_tid IF NOT EXISTS FOR (t:Team) REQUIRE t.tid IS UNIQUE;",
        "",
    ]
    all_teams = list(d1_summary.values()) + list(cu_summary.values())
    for t in all_teams:
        div = "D2_Champs_Moving_To_D1" if t["tid"] == CU_TID else "D1"
        tname_esc = t["team"].replace("'", "\\'")
        lines.append(
            f"MERGE (t:Team {{tid: {t['tid']}}}) "
            f"SET t.name = '{tname_esc}', t.division = '{div}', t.record = '{t['record_played']}', "
            f"t.ppg = {t['ppg']}, t.opp_ppg = {t['opp_ppg']}, t.archetype = '{t['topology_archetype']}', "
            f"t.top1_hub_flow_pct = {t['top1_hub_flow_pct']}, t.modularity = {t['modularity']};"
        )
        for p in t["all_players"]:
            p_esc = p["player"].replace("'", "\\'")
            lines.append(
                f"MERGE (p:Player {{pid: {p['pid']}}}) "
                f"SET p.label = '{p_esc}', p.gp = {p['gp']}, p.ppg = {p['ppg']}, p.rpg = {p['rpg']}, "
                f"p.apg = {p['apg']}, p.pfpg = {p['pfpg']}, p.pagerank = {p['pagerank']}, "
                f"p.betweenness = {p['betweenness']}, p.flow_disruption_pct = {p['flow_disruption_pct']};"
            )
            lines.append(
                f"MATCH (p:Player {{pid: {p['pid']}}}), (t:Team {{tid: {t['tid']}}}) "
                f"MERGE (p)-[:PLAYS_FOR]->(t);"
            )
        for e in t["top_edges"]:
            lines.append(
                f"MATCH (u:Player {{pid: {e['from_pid']}}}), (v:Player {{pid: {e['to_pid']}}}) "
                f"MERGE (u)-[r:ASSISTED_BUCKET]->(v) "
                f"SET r.assists = {e['assists']}, r.pts = {e['pts']}, r.three_pm = {e['three_pm']}, "
                f"r.share_pct = {e['share_of_ast_pts_pct']};"
            )
        lines.append("")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    d1_raw = [json.load(open(fp, encoding="utf-8")) for fp in sorted(glob.glob("data/d1_graph_lab/raw_games/game_*.json"))]
    # Filter to Holiday 2026 D1 games (where both or one team is in Holiday '26 D1 TIDs)
    hol_d1_games = [
        gd
        for gd in d1_raw
        if ((gd.get("game") or {}).get("home_team_id") in D1_TEAMS)
        and ((gd.get("game") or {}).get("away_team_id") in D1_TEAMS)
    ]
    d1_summary = analyze_team_pool(D1_TEAMS, hol_d1_games)

    # Also load Campbell United Holiday 2026 D2 games (tid=2348)
    cu_files = sorted(glob.glob("data/cu_raw_seasons/games/game_*.json")) + sorted(
        glob.glob("majestic_oct2026/*full.json")
    )
    cu_games = []
    for fp in cu_files:
        try:
            gd = json.load(open(fp, encoding="utf-8"))
            g = gd.get("game") or {}
            if g.get("home_team_id") == CU_TID or g.get("away_team_id") == CU_TID:
                cu_games.append(gd)
        except Exception:
            pass
    cu_summary = analyze_team_pool({CU_TID: "Campbell United"}, cu_games)

    os.makedirs("data/d1_graph_lab", exist_ok=True)
    full_payload = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "season": "Holiday 2026 -> Winter 2027 D1 Promotion Intelligence",
        "d1_teams": d1_summary,
        "campbell_united_benchmark": cu_summary.get("Campbell United"),
    }
    with open("data/d1_graph_lab/d1_graph_intelligence.json", "w", encoding="utf-8") as f:
        json.dump(full_payload, f, indent=2)

    export_cypher_seed(d1_summary, cu_summary, "data/d1_graph_lab/d1_neo4j_seed.cypher")

    for tname, s in list(d1_summary.items()) + list(cu_summary.items()):
        print(
            f"\n================ {tname} ({s['record_played']} played | {s['ppg']} PPG vs {s['opp_ppg']} PA | {s['topology_archetype']} | Mod={s['modularity']}) ================"
        )
        print(
            f"  Shooting: {s['raw_fg_pct']}% box FG (~{s['imputed_true_fg_pct']}% true FG / ~{s['imputed_efg_pct']}% eFG) | {s['three_pm_pg']} 3PM/G | Linked AST: {s['linked_ast']}/{s['total_ast']}"
        )
        print(
            f"  Hub Concentration: Top-1 Hub = {s['top1_hub_flow_pct']}% of assisted pts | Top-2 Hubs = {s['top2_hub_flow_pct']}%"
        )
        for h in s["top_hubs"][:5]:
            print(
                f"    * {h['player']} ({h['gp']}GP/{h['close_gp']}close, {h['mpg']}m, {h['ppg']}p/{h['rpg']}r/{h['apg']}a, {h['three_str']} 3PT, {h['pfpg']} PF): "
                f"FlowTouch={h['flow_disruption_pct']}%, OffInv={h['offense_involvement_pct']}%, Out={h['ast_out_cnt']}a->{h['ast_out_pts']}p, In={h['ast_in_cnt']}a->{h['ast_in_pts']}p, PR={h['pagerank']}, Betw={h['betweenness']}"
            )
        print(
            "  Top Edges:",
            [
                f"{e['from']} -> {e['to']} ({e['assists']}a/{e['pts']}p, {e['three_pm']}x3PT, {e['share_of_ast_pts_pct']}%)"
                for e in s["top_edges"][:4]
            ],
        )
        print(
            "  Communities:",
            [
                f"C{c['community_id']}: {c['members']} ({c['internal_assisted_pts']} ast pts)"
                for c in s["communities"]
            ],
        )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
d1_graph_series_spec.py — Master 5-Part Series Curriculum & Full Scripts/Visual Timelines
for Episodes 1 & 2 of "Court Graphs: Zero-Cost Neo4j & Division 1 Disruption".

Adheres strictly to:
- Anti-Sycophancy & Principal-Agent Separation (.agents/rules/anti_sycophancy_principal_alignment.md)
- Majestic Stats Skepticism & Film-First Ground Truth (.agents/rules/majestic_data_skepticism_and_film_truth.md)
- Verified Player Heights from crew_master_roster.json
- Phonetic-clean TTS text (no raw symbols like 6'4" or 8-0 in TTS prompts) paired with exact display graphics.
"""

from __future__ import annotations

SERIES_META = {
    "series_id": "court_graphs_d1_2027",
    "title": "Court Graphs: Zero-Cost Neo4j & Division 1 Disruption",
    "subtitle": "5-Part Video & Podcast Course • Graph Theory, Free Cypher Tooling & Winter '27 D1 Scouting Blueprint",
    "hosts": [
        {"name": "Marcus", "voice": "Charon", "role": "Tactical Hoops & Matchup Strategist"},
        {"name": "Elena", "voice": "Kore", "role": "Graph Data Scientist & Cypher Architect"},
    ],
    "zero_cost_stack": [
        "Neo4j Community Edition via local Docker (`docker run -p 7474:7474 -p 7687:7687 neo4j:community`) — $0 forever",
        "Python `NetworkX` (`analyze_d1_graphs.py`) for PageRank, Betweenness, Louvain Communities & Cut Simulations — $0",
        "Ready-to-load `data/d1_graph_lab/d1_neo4j_seed.cypher` exported directly from all 21 Holiday '26 D1 games — $0",
    ],
    "syllabus": [
        {
            "ep": 1,
            "status": "published",
            "slug": "ep1_centrality_hubs",
            "title": "Ep 1: Nodes, Edges & Centrality — Why D1's 5-1 Giants Collapsed",
            "duration_target": "~6 min",
            "graph_topics": ["Property Graphs ($0 Neo4j Community)", "Directed Weighted Assist Edges", "In-Degree vs Out-Degree", "PageRank & Betweenness Centrality", "Heliocentric Star Vulnerability"],
            "d1_teams_covered": ["Out The Net (5-1 Reg, 73.3 PPG)", "Out of Shape (5-1 Reg, 57.4% Qel Hub)", "Fleetwork (#24 Darrell B 52.3% Hub)"],
            "bball_topics": ["Top-Locking & Face-Guarding Primary Hubs", "Severing Outgoing Passing Edges (#24 Qel Held to 0 AST)", "Campbell United 5'9\"–6'4\" Defensive Matchup Tiers"],
        },
        {
            "ep": 2,
            "status": "published",
            "slug": "ep2_communities_bridges",
            "title": "Ep 2: Louvain Communities, Bridge Cuts & Height Warfare — Calabreezees & Misfits 1",
            "duration_target": "~6 min",
            "graph_topics": ["Louvain Community Detection & Modularity", "Articulation Bridges vs Distributed Meshes", "Node-Removal Attack Tolerance", "Multi-Hop Cypher Disruption Queries"],
            "d1_teams_covered": ["Calabreezees (Holiday '26 D1 Champions)", "Misfits 1 (D1 Finalists, CU 1-5 Nemesis)", "Lockdown Elite (Dual-Core Binary Star)"],
            "bball_topics": ["Why Misfits Dropped from 85 to 49 Pts Without #23 Daniel", "Switching 6'2\"–6'4\" Length on #4 Jagos -> #33 James Pick-and-Pops", "5-Out Spacing & Foul-Hunting Against #8 Ralph and #4 Jagos"],
        },
        {
            "ep": 3,
            "status": "upcoming",
            "slug": "ep3_bipartite_lineups",
            "title": "Ep 3: Bipartite Lineup Hypergraphs & 1-Sub Sensitivity",
            "duration_target": "Coming Next",
            "graph_topics": ["Reifying 5-Man Lineups as Nodes", "Bipartite Projections", "4-Shared-Player Neighborhood Queries"],
            "d1_teams_covered": ["Campbell United vs D1 Bench Units", "BTA University (Fall '26 D1 Champs)"],
            "bball_topics": ["George (6'4\") & Aaron (6'0\") Strict 1-for-1 Non-Shooter Stagger", "Reconstructing Missing Majestic Sub Logs"],
        },
        {
            "ep": 4,
            "status": "upcoming",
            "slug": "ep4_temporal_chains",
            "title": "Ep 4: Temporal Play Chains (-[:NEXT_EVENT*1..4]->) & Turnover Lethality",
            "duration_target": "Coming Next",
            "graph_topics": ["Event Linked Lists in Neo4j", "Variable-Length Path Queries", "Orphan-DREB True Shooting Imputation"],
            "d1_teams_covered": ["All 6 Holiday '26 D1 Transition Profiles"],
            "bball_topics": ["8-Second Steal-to-Three Daggers", "Live-Ball Turnover Cost & 2-Dribble Handler Ceilings", "Do Timeouts Actually Break Runs?"],
        },
        {
            "ep": 5,
            "status": "upcoming",
            "slug": "ep5_war_room_rerouting",
            "title": "Ep 5: Winter '27 D1 Game-Night War Room — Foul Trouble & Live Graph Re-Routing",
            "duration_target": "Coming Next",
            "graph_topics": ["Dynamic Edge Re-Weighting", "Shortest-Path Mismatch Hunting", "Real-Time Halftime Graph Updates"],
            "d1_teams_covered": ["Full Winter '27 D1 Schedule Gauntlet"],
            "bball_topics": ["Hunting 3 First-Half Fouls on D1 Rim Protectors", "End-of-Game FT & Inbounder Protection"],
        },
    ],
}


EPISODE_1_CHAPTERS = [
    {
        "idx": 1,
        "title": "Welcome to D1 & The $0 Graph Stack",
        "badge": "CH 1 • PROMOTION TO D1 & ZERO-DOLLAR NEO4J",
        "visual_plan": [
            {"kind": "hero_architecture", "share": 0.55, "team": "Campbell United"},
            {"kind": "clip", "share": 0.45, "src": "majestic_games/reels/2026-11-08_CU_vs_Ricecookers_G4_OT_Win_Reel.mp4", "start_s": 3.5, "end_s": 12.5, "caption": "CAMPBELL UNITED (8-0 D2 CHAMPS) • MOVING UP TO MAJESTIC D1", "sub": "Shane Hoffman (6'2\") -> Adam Fecteau (6'3\") wing 3PT • Distributed Passing Mesh"},
        ],
        "dialogue": [
            ("Marcus", "Welcome to Episode One of Court Graphs. Campbell United just finished an undefeated eight and oh run to win the Holiday twenty twenty-six D two title, beating TMT sixty-three to fifty-one and Latto Talent sixty-one to fifty. Next season, we move up to Division One."),
            ("Elena", "And in D one, box scores only show who scored twenty points—not how an offense is wired or where it breaks. Today we learn graph theory and Neo4j using real play-by-play data from all twenty-one Holiday D one games."),
            ("Marcus", "First rule though: zero dollars spent on enterprise Neo4j cloud."),
            ("Elena", "Zero dollars needed. Run Neo4j Community Edition locally in one free Docker container paired with Python NetworkX. Every node and assist edge we study today is already exported as a free Cypher seed file right in our repo."),
        ],
    },
    {
        "idx": 2,
        "title": "Property Graphs 101: Nodes, Directed Edges & Film Truth",
        "badge": "CH 2 • PROPERTY GRAPHS & CYPHER 101",
        "visual_plan": [
            {"kind": "cypher_board", "share": 0.58, "query_id": "ep1_q1"},
            {"kind": "clip", "share": 0.42, "src": "majestic_games/reels/top10_nov2026/cu_2026_sick_assists_top10.mp4", "start_s": 32.2, "end_s": 40.2, "caption": "DIRECTED EDGE IN ACTION: (:Player)-[:ASSISTED_BUCKET {pts: 3}]->(:Player)", "sub": "Adam Fecteau (6'3\") cross-court laser -> Corey Randolph (6'0\") corner 3PT"},
        ],
        "dialogue": [
            ("Marcus", "Start from scratch, Elena. How does a basketball possession become a property graph instead of a table?"),
            ("Elena", "Think nouns and verbs. In Neo4j, nouns are Nodes—circles labeled Player, Team, Lineup, or Event. Verbs are Relationships—directed arrows carrying properties. A kickout corner three becomes Passer, arrow Assisted Bucket with points equals three, pointing to Scorer."),
            ("Marcus", "And Majestic iPad scorers log assists and shots as separate unlinked rows, plus drop missed shots, right?"),
            ("Elena", "Right. Under the hood we impute true shooting from orphan defensive rebounds, strip dead-ball clock overruns, and pair every assist with a teammate's make within nine seconds with zero self-assists—linking over ninety-five percent of D one assists cleanly."),
        ],
    },
    {
        "idx": 3,
        "title": "The 4 Centrality Metrics Every Coach Needs",
        "badge": "CH 3 • DEGREE, PAGERANK & BETWEENNESS",
        "visual_plan": [
            {"kind": "centrality_explainer", "share": 1.0},
        ],
        "dialogue": [
            ("Marcus", "Break down the four centrality metrics that actually win basketball games."),
            ("Elena", "First, Out-Degree: assisted points flowing out of your hands as a distributor. Second, In-Degree: assisted points finishing in your hands, like spot-up snipers or rim cutters."),
            ("Marcus", "Like Aaron on Campbell United—seventeen assisted finishes at the rim, pure In-Degree target."),
            ("Elena", "Exactly. Third is PageRank: high-volume creators repeatedly routing high-value shots to you. And fourth is Betweenness Centrality—how often you sit on the shortest path bridging teammates who otherwise never connect. Cut a high-betweenness bridge, and an offense fractures into isolated islands."),
        ],
    },
    {
        "idx": 4,
        "title": "D1 Case Study #1: Out The Net's Heliocentric Solar System",
        "badge": "CH 4 • OUT THE NET (5-1 REG • HELIOCENTRIC HUB)",
        "visual_plan": [
            {"kind": "team_graph", "share": 0.62, "team": "Out The Net"},
            {"kind": "cypher_board", "share": 0.38, "query_id": "ep1_q2"},
        ],
        "dialogue": [
            ("Marcus", "Put real D one names on that math. Out The Net went five and one in the regular season averaging seventy-three point three points a game. What did their graph reveal?"),
            ("Elena", "A textbook Heliocentric Hub-and-Spoke centered on number ten, Coleman Wallace—nineteen point seven points, four point three assists, and twenty-nine made threes across seven games, including twenty-two of fifty-five in tracked-miss weeks. Coleman posted zero point two six PageRank and a massive zero point seven five Betweenness Centrality."),
            ("Marcus", "Three-quarters of their shortest passing paths run straight through Coleman Wallace!"),
            ("Elena", "He touches fifty-three percent of every assisted point Out The Net scores. Their top three edges all feed Coleman: number twenty-three Donovan Mitchell for twenty-five points, number eleven Rob Jones for twenty-one, and number three Bryan Nguyen for fifteen. Add interior hub number twenty Justin McCoy, and two players touch seventy-five point six percent of the flow."),
        ],
    },
    {
        "idx": 5,
        "title": "D1 Case Study #2: Out of Shape & The 0-Assist Semifinal Collapse",
        "badge": "CH 5 • OUT OF SHAPE (57.4% HUB -> PLAYOFF COLLAPSE)",
        "visual_plan": [
            {"kind": "team_graph", "share": 0.50, "team": "Out of Shape", "disrupt_top": True},
            {"kind": "clip", "share": 0.50, "src": "majestic_games/reels/2026-02-01_C7_Mo_Winter26_Reel.mp4", "start_s": 96.5, "end_s": 113.5, "caption": "REAL D1 FILM: ATTACKING OUT OF SHAPE'S SHELL IN TRANSITION & BASELINE", "sub": "Out of Shape (#24 Qel 57.4% hub concentration) struggles when forced into long rotations"},
        ],
        "dialogue": [
            ("Marcus", "What about the other five and one regular-season giant, Out of Shape? Campbell United is one and two historically against them, with number zero Julian Conyers averaging eighteen against us."),
            ("Elena", "Even more heliocentric! Number twenty-four, Qel, touches fifty-seven point four percent of Out of Shape's assisted points—highest in D one—and eighty-one point eight percent alongside number fifteen Ray. Their top four edges all radiate out of Qel to number twenty-one Isaiah, Ray, Julian Conyers, and number eight Jelani."),
            ("Marcus", "And what happened in the December sixth semifinal against Calabreezees?"),
            ("Elena", "Total hub collapse. Calabreezees severed Qel's passing lanes and forced contested pull-ups. Qel finished with zero assists and shot six of twenty-two—three of fifteen from deep—in a ninety-four to fifty-nine blowout loss. Next night, Out The Net also lost eighty-five to sixty-four when Justin McCoy fouled out!"),
        ],
    },
    {
        "idx": 6,
        "title": "D1 Case Study #3: Fleetwork's Single-Engine Volatility",
        "badge": "CH 6 • FLEETWORK (#24 DARRELL B • 25x 3PM IN 4 GP)",
        "visual_plan": [
            {"kind": "team_graph", "share": 0.58, "team": "Fleetwork"},
            {"kind": "clip", "share": 0.42, "src": "majestic_games/reels/top10_nov2026/cu_2026_steals_and_fastbreaks_top10.mp4", "start_s": 12.0, "end_s": 24.0, "caption": "EDGE-CUTTING IN LIVE PLAY: JUMPING PREDICTABLE FEEDER LANES", "sub": "Anticipating primary hub entry passes turns high-centrality stars into live-ball turnovers"},
        ],
        "dialogue": [
            ("Marcus", "And there is a third heliocentric team in D one that proves the exact same rule: Fleetwork. Campbell United beat Fleetwork sixty-five to sixty back in Holiday twenty-five when number twenty-four Darrell B dropped twenty-five on us."),
            ("Elena", "Darrell B put up video-game numbers in Holiday D one: twenty-six point eight points, eight point five rebounds, five assists a game, and twenty-five made threes across just four appearances—over six made threes a night, going fourteen of twenty in tracked-miss games. He touches fifty-two point three percent of Fleetwork's assisted points with zero point five seven betweenness, fed heavily by number twenty-two Nick S and feeding number two Ausage at the rim."),
            ("Marcus", "Yet Fleetwork finished two and four and missed the playoffs! Why?"),
            ("Elena", "Look at Fleetwork's modularity score: zero point one nine eight, the most fractured graph in D one. Whenever Darrell B sat or missed a game, their secondary cluster with number twenty-five TP, number nine Destry, and number twenty-one JC had almost no high-efficiency cross-links. In graph theory, scale-free star networks dominate normal traffic, but they are fatally fragile to targeted node removal."),
        ],
    },
    {
        "idx": 7,
        "title": "Campbell United's Mesh Benchmark & Verified Height Ladder",
        "badge": "CH 7 • CU HEIGHT LADDER (5'9\" TO 6'4\") & MESH",
        "visual_plan": [
            {"kind": "height_matchup_board", "share": 0.58, "mode": "ep1_star_stoppers"},
            {"kind": "team_graph", "share": 0.42, "team": "Campbell United"},
        ],
        "dialogue": [
            ("Marcus", "Now compare those star-heavy D one teams to Campbell United's eight and oh mesh—and let's check real player heights, because disruption fails if a five-foot-nine guard gets cross-matched onto a six-foot-three wing."),
            ("Elena", "Campbell United is a true Distributed Mesh with zero point zero four modularity and forty-three percent top-hub share. Ordered by Holiday games and minutes, six-foot-four Chris played all eight games at zero point three six betweenness, while six-foot-two point-forward Christian Raslowsky posted zero point three nine betweenness across seven games."),
            ("Marcus", "Check our verified height tiers: six-foot-four Chris, six-foot-four George, and six-foot-four Matt Mocherman up front; six-foot-three Adam Fecteau, six-foot-two Evan Kovarik, six-foot-two Shane Hoffman, and Christian Raslowsky on the wing; plus six-foot-one Corey Randolph, six-foot Aaron, and five-foot-nine Nick Switzer at guard."),
            ("Elena", "Matching those exact height tiers to opponent nodes prevents every mismatch."),
        ],
    },
    {
        "idx": 8,
        "title": "Tactical Disruption: Top-Locking D1 Hubs Without Mismatch Bleed",
        "badge": "CH 8 • X'S & O'S: TOP-LOCK & EDGE-CUT SCHEME",
        "visual_plan": [
            {"kind": "court_diagram", "share": 0.56, "play_id": "top_lock_star_hub"},
            {"kind": "clip", "share": 0.44, "src": "majestic_games/reels/2026-11-08_CU_vs_Ricecookers_G4_OT_Win_Reel.mp4", "start_s": 41.5, "end_s": 51.0, "caption": "HIGH-LENGTH PERIMETER DENIAL -> TRANSITION CONVERSION", "sub": "Christian Raslowsky (6'2\") jumps the perimeter passing lane & goes coast-to-coast"},
        ],
        "dialogue": [
            ("Marcus", "Let's walk onto the half-court chalkboard against Out The Net, Out of Shape, and Fleetwork. You never play soft drop coverage against high-volume shooters like Coleman Wallace hitting over four threes a game or Darrell B burying six threes a night!"),
            ("Elena", "In graph terms, we execute a Node Isolation plus Feeder-Edge Cut. Put six-foot-three Adam Fecteau, six-foot-two Evan Kovarik, or six-foot-two Shane Hoffman in a high top-lock denial on Coleman Wallace, Qel, or Darrell B. Force the ball out of the zero-point-seven betweenness node and make secondary nodes initiate."),
            ("Marcus", "And watch the height assignments behind it! If Out The Net runs number twenty-three Donovan Mitchell or Out of Shape stations number eleven Marc Rodriguez on the weak-side arc, that is where six-foot-one Corey Randolph or five-foot-nine Nick Switzer locks and trails off-ball with zero paint stunts. Never cross-match a smaller guard onto Qel or Darrell B, and keep six-foot-four Chris or George anchoring the paint vertically without reaching so our bigs stay out of foul trouble."),
        ],
    },
    {
        "idx": 9,
        "title": "Episode 1 Cypher Takeaway & Preview of Episode 2",
        "badge": "CH 9 • CYPHER LAB RECAP & UP NEXT: CALABREEZEES",
        "visual_plan": [
            {"kind": "cypher_board", "share": 0.55, "query_id": "ep1_q3"},
            {"kind": "episode_recap", "share": 0.45, "ep": 1},
        ],
        "dialogue": [
            ("Elena", "Before we jump to Episode Two, check the Cypher query on screen. With four lines of free Cypher—matching Passer to Assisted Bucket to Scorer, summing points, and dividing by team total—you immediately spot whether a D one opponent is a fragile fifty-five percent star network or a resilient passing mesh."),
            ("Marcus", "That explains why five and one Out The Net and five and one Out of Shape both went home in the semifinals. But wait—who actually survived and won the D one championship yesterday? Calabreezees beat Misfits One fifty-five to forty-nine!"),
            ("Elena", "And neither of those finalists is a star graph! In Episode Two, we unlock Louvain Community Detection, Articulation Bridges, and frontcourt height warfare—including why losing one point guard dropped Misfits One from eighty-five points to forty-nine, while Calabreezees lost a ten-assist guard and still won the title. See you in Episode Two!"),
        ],
    },
]


EPISODE_2_CHAPTERS = [
    {
        "idx": 1,
        "title": "Why Face-Guarding Fails Against D1's Championship Finalists",
        "badge": "EP 2 • CH 1 • DISTRIBUTED MESHES & COMMUNITIES",
        "visual_plan": [
            {"kind": "hero_architecture", "share": 0.52, "team": "Calabreezees"},
            {"kind": "clip", "share": 0.48, "src": "majestic_games/reels/top10_nov2026/cu_2026_sick_assists_top10.mp4", "start_s": 7.8, "end_s": 14.3, "caption": "ACTUAL FILM VS. CALABREEZEES: 60-FT OUTLET -> TRANSITION 3PT", "sub": "Matt Mocherman (6'4\") board & outlet to Eugene Kim (6'3\") in CU's 76-70 win over Calabreezees"},
        ],
        "dialogue": [
            ("Marcus", "Welcome back to Court Graphs, Episode Two! In Episode One we proved how top-locking a heliocentric hub wrecks five-and-one teams like Out The Net and Out of Shape. But yesterday's Holiday D one championship was Calabreezees fifty-five, Misfits One forty-nine—and both of those rosters are Distributed Passing Meshes."),
            ("Elena", "And Campbell United has deep history with both! Campbell United is six and four all-time against Calabreezees, including that seventy-six to seventy battle on film right now, and one and five all-time against Misfits—our toughest franchise nemesis. When an opponent's top hub only touches thirty-four percent of assisted points, face-guarding one player does nothing. You have to study their Communities and their Bridges."),
        ],
    },
    {
        "idx": 2,
        "title": "Louvain Community Detection & Modularity Explained",
        "badge": "CH 2 • LOUVAIN COMMUNITIES & MODULARITY MATH",
        "visual_plan": [
            {"kind": "community_explainer", "share": 0.60},
            {"kind": "cypher_board", "share": 0.40, "query_id": "ep2_q1"},
        ],
        "dialogue": [
            ("Marcus", "Break down Community Detection for us without any textbook fluff. What is the Louvain algorithm actually finding inside a basketball team?"),
            ("Elena", "Even on a five-man court, players do not pass equally to all four teammates. Guards who carpool together, alumni from another team, or a high-low big duo form dense pockets of mutual passes. Louvain maximizes a score called Modularity—measuring how much denser passing is inside subgroups compared to passes between subgroups."),
            ("Marcus", "So instead of scouting ten individuals, Louvain reveals the two or three mini-teams hiding inside one jersey color!"),
            ("Elena", "Exactly! In free Python NetworkX it is literally one function call—louvain communities—and in free Neo4j Community you can inspect two-hop triangles and shared assist clusters with pure Cypher. When we ran Louvain on Calabreezees, it uncovered the exact secret behind how a two-and-four fourth seed suddenly blew out Out of Shape ninety-four to fifty-nine and won the D one crown."),
        ],
    },
    {
        "idx": 3,
        "title": "Inside Calabreezees: Two Communities & The Red Morton Stretch-Big Bridge",
        "badge": "CH 3 • CALABREEZEES (D1 CHAMPS • 11.4 3PM/G)",
        "visual_plan": [
            {"kind": "team_graph", "share": 0.62, "team": "Calabreezees"},
            {"kind": "clip", "share": 0.38, "src": "majestic_games/reels/2026-02-01_C7_Mo_Winter26_Reel.mp4", "start_s": 57.5, "end_s": 67.5, "caption": "D1 PERIMETER PACE & PULL-UP RANGE (11.4 MADE 3s PER GAME)", "sub": "D1 contenders punish any late closeout above the break — Calabreezees hit 21 threes in the Semifinal!"},
        ],
        "dialogue": [
            ("Marcus", "Show us what Louvain uncovered inside Calabreezees—how did a two-and-four fourth seed drop ninety-four points and twenty-one threes in the semifinal?"),
            ("Elena", "Two distinct communities! Community One is their veteran backcourt: number twenty-one Nathan Martinez, number thirteen Shinobu Nagata—twenty-one point three points a game career against Campbell United—and number ten Babak, who hit eighteen of forty from three."),
            ("Marcus", "And what ignited Community Two mid-season?"),
            ("Elena", "A cross-franchise bridge from Red Morton! Stretch big number thirty-three James joined for the final four games, pairing with high-post hub number four Jagos Jovanovic and six-foot-one shooter number fifteen Talha. Jagos to James for six threes was Calabreezees' top edge, with James averaging twenty-one point two points, ten point eight boards, and shooting sixty percent—twenty-one of thirty-five—from three!"),
        ],
    },
    {
        "idx": 4,
        "title": "The Tale of Two Absences: Why Misfits Collapsed Without #23 Daniel",
        "badge": "CH 4 • BETWEENNESS PROOF: #23 DANIEL VS #13 SHINOBU",
        "visual_plan": [
            {"kind": "bridge_comparison_board", "share": 1.0},
        ],
        "dialogue": [
            ("Marcus", "Here is the wildest graph lesson in the whole league. In yesterday's D one final, both teams missed a starting guard: Calabreezees lacked ten-assist semifinal star Shinobu Nagata, and Misfits One lacked number twenty-three Daniel. Why did Misfits collapse while Calabreezees won?"),
            ("Elena", "Compare their Betweenness Centrality! Shinobu had zero point zero zero betweenness because Nathan Martinez at zero point two nine and Jagos Jovanovic at zero point three six already had redundant edges to every shooter."),
            ("Marcus", "Like internet packets routing around a downed router! And Daniel on Misfits One?"),
            ("Elena", "Daniel had zero point seven one betweenness—a single-bridge bottleneck linking twenty-three-point scorer number thirty-two Desmond to twelve-rebound big number eight Ralph! With Daniel in the semifinal, Misfits scored eighty-five; Desmond and Ralph combined for sixty on twenty-four of thirty-one shooting. Without Daniel in the final, Misfits crashed to forty-nine points—Desmond shot six of seventeen and Ralph got just five shots!"),
        ],
    },
    {
        "idx": 5,
        "title": "Scouting Misfits 1 & Lockdown Elite: Binary Stars & Glass Eaters",
        "badge": "CH 5 • MISFITS 1 (CU 1-5 NEMESIS) & LOCKDOWN ELITE",
        "visual_plan": [
            {"kind": "team_graph", "share": 0.55, "team": "Misfits 1", "disrupt_top": True},
            {"kind": "team_graph", "share": 0.45, "team": "Lockdown Elite"},
        ],
        "dialogue": [
            ("Marcus", "That explains our one and five historical record against Misfits, including zero and three whenever number eight Ralph plays! Ralph averages twelve rebounds a game and has thirty-eight boards in three career games against Campbell United, even though he does not shoot threes. And what about the sixth D one team, Lockdown Elite?"),
            ("Elena", "Lockdown Elite is our third graph archetype: a Dual-Core Binary Star. Number twelve Yannick at eighteen point eight points a game with nine made threes in four games, paired with number eleven Jordan R at thirty-nine minutes a game, touch seventy-seven point five percent of Lockdown's assisted flow, bridged by number four Daryle at zero point three zero betweenness. Notice Jordan R averages three fouls a game—putting physical pressure on one half of a binary star leaves the other stranded."),
        ],
    },
    {
        "idx": 6,
        "title": "The Hidden Vulnerability of D1 Meshes: Frontcourt Foul Trouble!",
        "badge": "CH 6 • D1 FOUL VULNERABILITY & CU 6'4\" FRONTCOURT",
        "visual_plan": [
            {"kind": "height_matchup_board", "share": 0.54, "mode": "ep2_frontcourt_warfare"},
            {"kind": "clip", "share": 0.46, "src": "majestic_games/reels/2026-11-08_CU_vs_Ricecookers_G4_OT_Win_Reel.mp4", "start_s": 22.0, "end_s": 31.0, "caption": "5-OUT STRETCH & FOUL PRESSURE: CHRISTIAN -> MATT MOCHERMAN 3PT", "sub": "Christian Raslowsky (6'2\") collapses the paint & kicks out to 6'4\" Matt Mocherman from deep"},
        ],
        "dialogue": [
            ("Marcus", "Alright, million-dollar basketball question. When Calabreezees has their full squad—Shinobu, Nathan, Babak, Talha, Jagos, and stretch-big James—face-guarding one player won't break their mesh. So where is Calabreezees actually vulnerable, and how does Campbell United beat both Calabreezees and Misfits One?"),
            ("Elena", "Look at the foul column in the D one playoff box scores! Against Misfits One's physical drives in the championship, Calabreezees nearly ran out of bigs: Jagos Jovanovic fouled out with five fouls, number twenty-nine Mo fouled out with six fouls, and number thirty-three James finished with four fouls! And on Misfits One, number eight Ralph fouled out with five fouls in BOTH the semifinal and the final!"),
            ("Marcus", "Fifteen frontcourt fouls in a single title game! And look at Campbell United's height and skill fit for that exact weakness: six-foot-four Chris, six-foot-four George, six-foot-three to six-foot-four Matt Mocherman, six-foot-three Adam Fecteau, and six-foot-two point-forward Christian Raslowsky!"),
        ],
    },
    {
        "idx": 7,
        "title": "Chalkboard #1: Switching Jagos -> James Pick-and-Pops & Guard Matchups",
        "badge": "CH 7 • X'S & O'S: SWITCHING CALABREEZEES' STRETCH BRIDGE",
        "visual_plan": [
            {"kind": "court_diagram", "share": 0.58, "play_id": "switch_calabreezees_pnp"},
            {"kind": "clip", "share": 0.42, "src": "majestic_games/reels/top10_nov2026/cu_2026_team_block_party_reel.mp4", "start_s": 4.0, "end_s": 14.5, "caption": "6'2\"–6'4\" LENGTH AT THE ARC & RIM: VERTICAL CONTESTS WITHOUT FOULING", "sub": "Campbell United's multi-positional 6'2\"–6'4\" wings & bigs erase shots cleanly with verticality"},
        ],
        "dialogue": [
            ("Marcus", "Let's diagram the Calabreezees defensive game plan first. Their deadliest edge is Jagos Jovanovic setting or facilitating high-post actions for sixty-percent three-point shooter James. If our five-man plays traditional drop coverage in the paint, James hits seven threes and the game is over."),
            ("Elena", "So we sever the Jagos-to-James edge with like-sized switching! Put six-foot-four Chris or six-foot-four Matt Mocherman on James, and six-foot-three Adam Fecteau, six-foot-two Shane Hoffman, or Christian Raslowsky on Jagos. Because every defender in that frontcourt group stands six-two to six-four, we switch their high-post screens and handoffs seamlessly with zero drop gap!"),
            ("Marcus", "And check our perimeter height discipline at the same time: Evan Kovarik or Corey Randolph pressures Nathan Martinez and Shinobu Nagata over the top, while six-foot Aaron or five-foot-nine Nick Switzer matches up strictly on off-ball perimeter shooters like number ten Babak or number fifteen Talha—hugging the three-point line with zero help stunts off shooters, and scram-switching immediately so a smaller guard never gets stranded on six-foot-four James in the post!"),
        ],
    },
    {
        "idx": 8,
        "title": "Chalkboard #2: Breaking Misfits 1 — Bridge Pressure & 5-Out Ralph Extraction",
        "badge": "CH 8 • X'S & O'S: CUTTING #23 DANIEL & STRETCHING #8 RALPH",
        "visual_plan": [
            {"kind": "court_diagram", "share": 0.56, "play_id": "misfits_bridge_and_5out"},
            {"kind": "clip", "share": 0.44, "src": "majestic_oct2026/reels/2026-11-15_CU_vs_LT_Turnover_Film_Study_1080p.mp4", "start_s": 6.0, "end_s": 16.5, "caption": "BALL-SECURITY & SPACING DISCIPLINE AGAINST PHYSICAL D1 SHELLS", "sub": "Chin-high catches, 1-dribble kickouts & 1-for-1 non-shooter staggers keep paint lanes open"},
        ],
        "dialogue": [
            ("Marcus", "Now flip the chalkboard to Misfits One so we turn that one-and-five history around. Step one on defense: attack the zero-point-seven-one betweenness bridge, number twenty-three Daniel!"),
            ("Elena", "Put Evan Kovarik or Adam Fecteau full-court pressuring Daniel to cut his entry edges to number thirty-two Desmond, while six-foot-four George or Adam walls up Desmond's drives without reaching, and Chris puts an early first-contact forearm box-out on number eight Ralph before every shot goes up."),
            ("Marcus", "And offensively, we use Ralph's zero three-point range and five-foul tendency against him! Play five-out pick-and-pop with Chris—who hit thirteen threes this season—and Matt Mocherman alongside Christian Raslowsky and Adam Fecteau. Pull Ralph twenty-three feet from the rim, attack his closeouts with first-beat pump fakes to draw two early fouls in the first half, keep every paint catch chin-high, and strictly stagger six-foot-four George and six-foot Aaron one-for-one so we never park two non-shooters inside Ralph's rebounding zone, while Aaron caps his own fouls below three!"),
        ],
    },
    {
        "idx": 9,
        "title": "Run the Free Cypher Lab Yourself & What's Coming in Episodes 3–5",
        "badge": "CH 9 • YOUR $0 CYPHER WORKBOOK & EPISODES 3-5 ROADMAP",
        "visual_plan": [
            {"kind": "cypher_board", "share": 0.54, "query_id": "ep2_q2"},
            {"kind": "episode_recap", "share": 0.46, "ep": 2},
        ],
        "dialogue": [
            ("Elena", "Look at the multi-hop Cypher query on screen: you can run this exact query for zero dollars in Neo4j Community using our D one seed file to rank every D one bridge node, community cluster, and foul-prone anchor before winter tip-off."),
            ("Marcus", "In two episodes we went from basic nodes and edges all the way to explaining every single Holiday D one playoff upset—and building height-verified disruption game plans for Out The Net, Out of Shape, Fleetwork, Lockdown Elite, Misfits One, and the D one champs Calabreezees."),
            ("Elena", "Next up in Episodes Three, Four, and Five: Bipartite five-man lineup hypergraphs, variable-length temporal play chains for eight-second fastbreaks, and our live Winter twenty-seven game-night war room. Grab the Cypher queries right below the player on the Campbell United Film Room site, and let's go shock Division One!"),
        ],
    },
]


CYPHER_BOARDS = {
    "ep1_q1": {
        "header": "CYPHER 101 • DIRECTED ASSIST EDGES ($0 NEO4J COMMUNITY)",
        "cypher": [
            "MATCH (passer:Player)-[r:ASSISTED_BUCKET]->(scorer:Player)-[:PLAYS_FOR]->(t:Team)",
            "WHERE t.division = 'D1' AND passer <> scorer",
            "RETURN t.name AS team, passer.label AS from_node,",
            "       scorer.label AS to_node, r.assists AS ast, r.pts AS pts, r.three_pm AS threes",
            "ORDER BY r.pts DESC LIMIT 6;",
        ],
        "rows": [
            ["Team", "Passer (Out-Node)", "Scorer (In-Node)", "AST", "PTS", "3PM"],
            ["Out The Net", "#23 Donovan Mitchell", "#10 Coleman Wallace", "9", "25", "7"],
            ["Out The Net", "#11 Rob Jones", "#10 Coleman Wallace", "8", "21", "5"],
            ["Calabreezees", "#4 Jagos Jovanovic", "#33 James", "6", "18", "6"],
            ["Fleetwork", "#22 Nick S", "#24 Darrell B", "6", "18", "6"],
            ["Out of Shape", "#24 Qel", "#21 Isaiah", "6", "16", "4"],
            ["Misfits 1", "#23 Daniel", "#32 Desmond", "7", "16", "2"],
        ],
        "footer": "Majestic Hygiene Applied: 9s temporal pairing • Zero self-assists • Orphan-DREB true FG% under the hood",
    },
    "ep1_q2": {
        "header": "HELIOCENTRIC HUB DETECTOR • OUT THE NET (#10 COLEMAN WALLACE)",
        "cypher": [
            "MATCH (t:Team {name: 'Out The Net'})<-[:PLAYS_FOR]-(p:Player)",
            "OPTIONAL MATCH (p)-[out_r:ASSISTED_BUCKET]->()",
            "OPTIONAL MATCH ()-[in_r:ASSISTED_BUCKET]->(p)",
            "RETURN p.label AS player, p.ppg AS ppg, p.pagerank AS PR,",
            "       p.betweenness AS betw, p.flow_disruption_pct AS hub_flow_pct",
            "ORDER BY hub_flow_pct DESC LIMIT 4;",
        ],
        "rows": [
            ["Player", "PPG", "3PT (Tracked Wks 3+)", "PageRank", "Betweenness", "Hub Flow %"],
            ["#10 Coleman Wallace", "19.7", "29x 3PM (22/55 Wk3+)", "0.2610", "0.7500 (SUN)", "53.0%"],
            ["#23 Donovan Mitchell", "6.6", "14x 3PM (11/27 Wk3+)", "0.1445", "0.2143", "34.3%"],
            ["#20 Justin McCoy", "13.3", "7x 3PM (5 PF in SF)", "0.1598", "0.0000", "32.9%"],
            ["#11 Rob Jones", "13.2", "10x 3PM (9/33 Wk3+)", "0.1329", "0.0000", "28.6%"],
        ],
        "footer": "Playoff Proof: Despite 5-1 regular season, Out The Net lost Semifinal 85-64 when McCoy fouled out & spokes stalled",
    },
    "ep1_q3": {
        "header": "D1 TOPOLOGY RANKING • STAR NETWORKS VS DISTRIBUTED MESHES",
        "cypher": [
            "MATCH (t:Team)<-[:PLAYS_FOR]-(p:Player)",
            "WITH t, p ORDER BY p.flow_disruption_pct DESC",
            "WITH t, collect(p)[0] AS top_hub",
            "RETURN t.name AS team, t.archetype AS topology,",
            "       top_hub.label AS primary_hub, top_hub.flow_disruption_pct AS top1_pct",
            "ORDER BY top1_pct DESC;",
        ],
        "rows": [
            ["Team", "Topology Archetype", "Primary Hub Node", "Top-1 Flow", "Holiday '26 Result"],
            ["Out of Shape", "Heliocentric Star", "#24 Qel (0 AST in SF!)", "57.4%", "Lost SF 59-94"],
            ["Out The Net", "Heliocentric Star", "#10 Coleman Wallace", "53.0%", "Lost SF 64-85"],
            ["Fleetwork", "Heliocentric Star", "#24 Darrell B (4 GP)", "52.3%", "Missed Playoffs (2-4)"],
            ["Lockdown Elite", "Dual-Core Binary", "#12 Yannick / #11 Jordan R", "48.3%", "Missed Playoffs (1-5)"],
            ["Campbell United", "Distributed Mesh", "Christian (43%) / Chris (34%)", "43.1%", "8-0 D2 CHAMPIONS"],
            ["Misfits 1", "Mesh w/ 0.71 Bridge", "#23 Daniel -> #32 Desmond", "42.4%", "D1 Runner-Up (49p Final)"],
            ["Calabreezees", "Distributed Mesh", "#21 Nathan / #4 Jagos / #33 James", "34.2%", "D1 CHAMPIONS (55-49)"],
        ],
        "footer": "Key Law: Every >50% Heliocentric D1 Star Team collapsed or missed playoffs; both D1 Finalists + CU are <44% Meshes!",
    },
    "ep2_q1": {
        "header": "LOUVAIN COMMUNITY & CROSS-FRANCHISE BRIDGE QUERY • CALABREEZEES",
        "cypher": [
            "// Inspect internal community edges vs high-betweenness frontcourt bridge",
            "MATCH (u:Player)-[r:ASSISTED_BUCKET]->(v:Player)-[:PLAYS_FOR]->(:Team {name:'Calabreezees'})",
            "RETURN u.label AS passer, v.label AS finisher, r.assists AS ast,",
            "       r.three_pm AS threes, u.betweenness AS passer_betw",
            "ORDER BY r.pts DESC LIMIT 5;",
        ],
        "rows": [
            ["Passer", "Finisher", "Community Link", "AST -> PTS", "3PM", "Passer Betw"],
            ["#4 Jagos Jovanovic", "#33 James (ex-Red Morton)", "C2 Stretch-Big Cluster", "6 -> 18 pts", "6x 3PT", "0.3556 (#1)"],
            ["#33 James", "#15 Talha (6'0\"-6'1\")", "C2 Stretch-Big Cluster", "5 -> 15 pts", "5x 3PT", "0.0444"],
            ["#13 Shinobu Nagata", "#10 Babak (18/40 3PT)", "C1 Veteran Backcourt", "5 -> 15 pts", "5x 3PT", "0.0000"],
            ["#21 Nathan Martinez", "#13 Shinobu Nagata", "C1 Veteran Backcourt", "5 -> 14 pts", "4x 3PT", "0.2889 (#2)"],
        ],
        "footer": "Discovery: #33 James (21.2 PPG, 10.8 RPG, 21/35 3PT = 60%) bridged from Red Morton & ignited C2!",
    },
    "ep2_q2": {
        "header": "D1 NODE-CUT & FOUL-VULNERABILITY TARGETING QUERY",
        "cypher": [
            "MATCH (p:Player)-[:PLAYS_FOR]->(t:Team)",
            "WHERE t.division = 'D1' AND (p.betweenness >= 0.28 OR p.pfpg >= 2.5)",
            "RETURN t.name AS team, p.label AS target_node, p.betweenness AS bridge_score,",
            "       p.pfpg AS fouls_pg, p.flow_disruption_pct AS flow_pct",
            "ORDER BY p.betweenness DESC;",
        ],
        "rows": [
            ["D1 Team", "Target Node", "Betweenness", "Foul Risk", "CU Disruption Action"],
            ["Out The Net", "#10 Coleman Wallace", "0.7500", "0.4 PF ( McCoy 5 PF )", "Adam (6'3\") / Evan (6'2\") Top-Lock"],
            ["Misfits 1", "#23 Daniel + #8 Ralph", "0.7051", "Ralph 5 PF x2 Playoffs", "Press Daniel + 5-Out Stretch Ralph"],
            ["Out of Shape", "#24 Qel", "0.6071", "1.5 PF (0 AST vs CAL)", "6'2\"-6'3\" Length Denial, Cut Kickouts"],
            ["Fleetwork", "#24 Darrell B", "0.5714", "2.0 PF (4/6 GP)", "Top-Lock + Force Secondary Cluster"],
            ["Calabreezees", "#4 Jagos + #33 James", "0.3556", "Jagos 5 PF / James 4 PF", "Switch 6'2\"-6'4\" PnP + 1st-Beat Pump Fakes"],
            ["Lockdown Elite", "#4 Daryle / #11 Jordan R", "0.2976", "Jordan R 3.0 PF/G", "Attack Jordan R Closeouts, Split Binary"],
        ],
        "footer": "Free Seed File: Load `data/d1_graph_lab/d1_neo4j_seed.cypher` into local Neo4j Community ($0) to run live!",
    },
}

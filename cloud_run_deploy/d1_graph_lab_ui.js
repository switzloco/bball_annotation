/**
 * d1_graph_lab_ui.js — Interactive Division 1 Graph Intelligence, 5-Part Video/Podcast Course,
 * Live SVG Network Disruption Simulator & $0 Neo4j Community Cypher Workbook.
 */
(function () {
  'use strict';

  const GCS_SERIES_BASE = 'https://storage.googleapis.com/basketball-highlights-store/majestic/d1_graph_series';
  const LOCAL_SERIES_BASE = '/majestic_oct2026/d1_graph_series';

  let state = {
    loaded: false,
    loading: false,
    payload: null,
    selectedTeam: 'Calabreezees',
    simulateCut: false,
    activeEp: 1,
  };

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtMMSS(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${r < 10 ? '0' : ''}${r}`;
  }

  function isLocalDev() {
    const h = window.location.hostname || '';
    return h === '127.0.0.1' || h === 'localhost';
  }

  function mediaUrl(filename, versionTag) {
    const q = versionTag ? `?v=${encodeURIComponent(versionTag)}` : '';
    return `${GCS_SERIES_BASE}/${filename}${q}`;
  }

  function localMediaFallbackUrl(filename) {
    return `${LOCAL_SERIES_BASE}/${filename}`;
  }

  const HEIGHT_TACTICAL_DOSSIERS = {
    'Calabreezees': {
      badge: 'HOLIDAY \'26 D1 CHAMPIONS (55–49 FINAL • 11.4 3PM/G)',
      cuH2H: 'Campbell United is 6–4 all-time vs. Calabreezees (62.7–65.6 PPG)',
      heightSummary: 'Frontcourt stretch bridge (#33 James & #4 Jagos Jovanovic, ~6\'3"–6\'5" frontcourt size) paired with quick 5\'11"–6\'1" perimeter shooters (#21 Nathan Martinez, #13 Shinobu Nagata, #10 Babak, #15 Talha 6\'0"–6\'1").',
      foulVulnerability: 'HIGH FRONTCOURT FOUL EXPOSURE: In the 55–49 D1 Final vs. Misfits 1, #4 Jagos Jovanovic fouled out (5 PF), #29 Mo fouled out (6 PF), and #33 James finished with 4 PF (15 frontcourt fouls)!',
      cuDisruptionPlan: [
        'Like-Sized 6\'2"–6\'4" Pick-and-Pop Switching: Put Chris (6\'4") or Matt Mocherman (6\'4") on #33 James (21/35 3PT = 60%) and Adam Fecteau (6\'3"), Christian Raslowsky (6\'2"), or Shane Hoffman (6\'2") on #4 Jagos Jovanovic (0.36 Betweenness). Switch every Jagos-to-James screen with zero drop gap.',
        'Perimeter Height Protection & Scram Rule: Evan Kovarik (6\'2") or Corey Randolph (6\'1") pressures #21 Nathan Martinez & #13 Shinobu Nagata; Aaron (6\'0") or Nick Switzer (5\'9") locks and trails off-ball snipers (#10 Babak 18/40 3PT, #15 Talha) with zero paint stunts and immediate scram-switches off #33 James.',
        'Offense — Hunt 1H Frontcourt Fouls: Attack #4 Jagos & #33 James at the elbow with Christian Raslowsky and Chris using chin-high catches and mandatory 1st-beat pump fakes to put their C2 bridge on the bench.',
      ],
    },
    'Misfits 1': {
      badge: 'HOLIDAY \'26 D1 FINALISTS (72.1 PPG • CU 1–5 HISTORICAL NEMESIS)',
      cuH2H: 'Campbell United is 1–5 all-time vs. Misfits (0–3 when #8 Ralph plays — 38 REB in 3 GP vs. CU)',
      heightSummary: 'High-betweenness point guard #23 Daniel feeding explosive ~6\'2"–6\'3" wing scorer #32 Desmond (23.2 PPG) and physical ~6\'3"–6\'4" interior glass-cleaner #8 Ralph (12.0 RPG, non-shooter).',
      foulVulnerability: 'EXTREME #8 RALPH FOUL EXPOSURE + #23 DANIEL BOTTLENECK: Without #23 Daniel (0.7051 Betweenness) in the D1 Final, Misfits crashed from 85 PTS to 49 PTS, and #8 Ralph fouled out (5 PF) in BOTH playoff games!',
      cuDisruptionPlan: [
        'Full-Court Bridge Cut on #23 Daniel (0.71 Betw): Assign Evan Kovarik (6\'2") or Adam Fecteau (6\'3") to pressure #23 Daniel early and deny clean wing entries to #32 Desmond.',
        'Wall #32 Desmond + Early First-Contact Box-Outs on #8 Ralph: George (6\'4") or Adam walls #32 Desmond vertically without reaching; Chris (6\'4") or Matt Mocherman (6\'4") hits #8 Ralph with forearm box-outs before shot release.',
        '5-Out Ralph Extraction & Strict George/Aaron Stagger: Stretch #8 Ralph 23 feet from the rim with Chris (13x 3PM) & Matt pick-and-pops, attack Ralph\'s long closeouts for 5 fouls, and stagger George (6\'4") & Aaron (6\'0") 1-for-1 so two non-shooters never clog Ralph\'s lane.',
      ],
    },
    'Out The Net': {
      badge: 'HOLIDAY \'26 #1 REGULAR-SEASON SEED (5–1 REG • 73.3 PPG)',
      cuH2H: 'First D1 meeting ahead — upset 85–64 by Misfits 1 in Holiday \'26 Semifinal',
      heightSummary: 'Heliocentric perimeter scorer/creator #10 Coleman Wallace (19.7 PPG, 29× 3PM — 4.1/G; 22/55 box 3PT in tracked weeks) surrounded by perimeter feeders (#23 Donovan Mitchell, #11 Rob Jones, #3 Bryan Nguyen) and physical rebounder #20 Justin McCoy (8.4 RPG).',
      foulVulnerability: 'CENTRAL HUB + INTERIOR FOUL TROUBLE: #10 Coleman Wallace touches 53.0% of assisted points (0.750 Betweenness), and #20 Justin McCoy fouled out (5 PF) in their Semifinal loss.',
      cuDisruptionPlan: [
        '6\'2"–6\'3" Top-Lock Denial on #10 Coleman Wallace: Face-guard Coleman above the break with Adam Fecteau (6\'3"), Evan Kovarik (6\'2"), or Shane Hoffman (6\'2") — severing the Mitchell/Jones -> Coleman 3PT feeder edges.',
        'Size-Matched Off-Ball Hug: Corey Randolph (6\'1") or Nick Switzer (5\'9") locks onto #23 Donovan Mitchell (14× 3PM; 11/27 in tracked weeks) with zero help digs.',
        'Attack #20 Justin McCoy Inside: Chris (6\'4"), George (6\'4"), and Christian Raslowsky (6\'2") attack McCoy\'s chest to replicate Misfits\' 5-foul semifinal blueprint.',
      ],
    },
    'Out of Shape': {
      badge: 'HOLIDAY \'26 5–1 REGULAR-SEASON GIANT (57.4% HUB CONCENTRATION)',
      cuH2H: 'Campbell United is 1–2 all-time vs. Out of Shape (#0 Julian Conyers 18.0 PPG vs. CU)',
      heightSummary: 'All-around 6\'2"–6\'3" point-forward hub #24 Qel (17.0 PPG, 9.0 RPG, 4.3 APG) flanked by athletic wings/forwards #15 Ray (8.0 RPG), #21 Isaiah (22.7 PPG), #8 Jelani, and #0 Julian Conyers.',
      foulVulnerability: 'PROVEN PLAYOFF HUB COLLAPSE: Highest single-node dependency in D1 (57.4% Qel, 81.8% Top-2). When Calabreezees cut Qel\'s passing lanes in the Semifinal, Qel logged 0 ASSISTS on 6/22 FG (3/15 3PT) in a 94–59 blowout!',
      cuDisruptionPlan: [
        'Turn #24 Qel Into an Isolated Contested Jump-Shooter: Put Adam Fecteau (6\'3") or George (6\'4") on #24 Qel with gap-free perimeter containment while staying home on #21 Isaiah, #15 Ray, and #0 Julian Conyers.',
        'Defensive Glass + 6-Second Transition: Out of Shape plays 39–40 MPG ironman stints (5–6 active players); Chris, Matt, Christian, and Evan push 6-second outlets to gas their short rotation.',
      ],
    },
    'Fleetwork': {
      badge: 'HELIOCENTRIC SINGLE-ENGINE CONTENDER (#24 DARRELL B • 26.8 PPG)',
      cuH2H: 'Campbell United is 1–0 all-time vs. Fleetwork (Won 65–60 in Holiday \'25 vs. #24 Darrell B\'s 25 PTS)',
      heightSummary: 'Elite high-volume wing/forward #24 Darrell B (26.8 PPG, 8.5 RPG, 5.0 APG, 25× 3PM in 4 GP — 6.3/G; 14/20 box 3PT in tracked games) paired with interior finisher #2 Ausage (16.0 PPG), stretch forward #25 TP (9.3 RPG), and rebounder #21 JC.',
      foulVulnerability: 'HIGHEST GRAPH FRACTURE IN D1 (Modularity = 0.198): Top-1 Hub #24 Darrell B touches 52.3% of assisted flow; secondary cluster (#25 TP, #9 Destry 6/28 3PT) shoots low efficiency when isolated.',
      cuDisruptionPlan: [
        'Hard Top-Lock + Early Blitz on #24 Darrell B: Never give Darrell B airspace on catch-and-shoot or pull-up 3s (6.3 made 3s/G!). Force the ball to #9 Destry (21.4% 3PT) and #21 JC.',
        'Wall #2 Ausage Cuts: Chris (6\'4") and George (6\'4") sit on the Darrell B -> Ausage interior cut edge (7 AST -> 14 PTS).',
      ],
    },
    'Lockdown Elite': {
      badge: 'DUAL-CORE BINARY STAR (#12 YANNICK + #11 JORDAN R = 77.5% FLOW)',
      cuH2H: 'First D1 meeting ahead — dropped 101 PTS on Misfits 1 in Week 2',
      heightSummary: 'Sharpshooting wing #12 Yannick (18.8 PPG, 9× 3PM in 4 GP) and 39-MPG ironman #11 Jordan R (12.8 PPG, 5.8 RPG) bridged by #4 Daryle (0.30 Betweenness).',
      foulVulnerability: 'BINARY STAR + FOUL EXPOSURE: #11 Jordan R averages 3.0 PF/G and #2 Jordan N averages 2.5 PF/G.',
      cuDisruptionPlan: [
        'Split the Binary Star: Top-lock #12 Yannick at the 3PT arc with Shane Hoffman (6\'2") or Adam Fecteau (6\'3") while attacking #11 Jordan R downhill to trigger early foul trouble.',
      ],
    },
    'Campbell United': {
      badge: '8–0 UNDEFEATED HOLIDAY \'26 D2 CHAMPIONS • PROMOTED TO D1',
      cuH2H: '66.9 PPG vs. 55.1 Opp PPG (+11.8 Diff) • ~48.9% True FG / ~56.7% eFG • 98/100 Linked Assists',
      heightSummary: 'Verified D1-Ready Height Tiers: Frontcourt 6\'4" Chris, 6\'4" George, 6\'3"–6\'4" Matt Mocherman • Wings/Handlers 6\'3" Adam Fecteau, 6\'2" Evan Kovarik, 6\'2" Shane Hoffman, 6\'1"–6\'2" Christian Raslowsky • Guards 6\'0"–6\'1" Corey Randolph, 6\'0" Aaron, 5\'9" Nick Switzer.',
      foulVulnerability: 'SELF-SCOUT ACCOUNTABILITY FOR D1: Cap Aaron\'s reach-in fouls (3.3 PF/G), enforce chin-high catches & 1-dribble kickouts for Christian & Chris against D1 shot-blockers, maintain 2-dribble guard security, and protect 5\'9"–6\'0" guards from 6\'4" post switches via instant scrams.',
      cuDisruptionPlan: [
        'Resilient Distributed Mesh (Modularity = 0.044, Top-1 Hub = 43.1%): Ordered strictly by Holiday \'26 GP & competitive minutes — Chris (8 GP, 2 close, 0.36 Betw), Christian Raslowsky (7 GP, 2 close, 0.39 Betw), Aaron (7 GP, 2 close, 17 assisted rim finishes), Adam Fecteau (6 GP, 2 close, 31% flow), George (6 GP, 2 close), Matt Mocherman (6 GP, 2 close), Evan Kovarik (5 GP, 1 close), Shane Hoffman (5 GP, 2 close), Corey Randolph (5 GP, 1 close), Nick Switzer (4 GP, 0 close).',
        'Two Balanced Communities: C1 Interior/Transition (Chris, Aaron, George, Matt, Evan, Corey — 63 ast pts) seamlessly cross-linked with C2 Perimeter/Point-Forward (Christian, Adam, Shane, Nick — 67 ast pts).',
      ],
    },
  };

  async function ensureLoaded() {
    if (state.loaded || state.loading) return;
    state.loading = true;
    try {
      const resp = await fetch('/api/d1_graph_lab');
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.payload = await resp.json();
      state.loaded = true;
    } catch (err) {
      console.error('Failed loading /api/d1_graph_lab:', err);
    } finally {
      state.loading = false;
    }
  }

  function seekEpisodeChapter(epNum, sec, label) {
    const vid = document.getElementById(`d1GraphEp${epNum}Video`);
    const nowEl = document.getElementById(`d1GraphEp${epNum}NowPlaying`);
    if (!vid) return;
    const target = Number(sec) > 0.05 ? Number(sec) + 0.10 : 0.0;
    const applySeek = () => {
      try {
        vid.currentTime = target;
        const p = vid.play();
        if (p && typeof p.catch === 'function') p.catch(() => {});
      } catch (_) {}
    };
    if (vid.readyState >= 1) applySeek();
    else vid.addEventListener('loadedmetadata', applySeek, { once: true });
    if (nowEl) nowEl.textContent = `▶ Playing: ${label} (@ ${fmtMMSS(sec)})`;
    vid.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function attachLocalFallback(elId, localUrl) {
    const el = document.getElementById(elId);
    if (!el || el.dataset.fallbackBound) return;
    el.dataset.fallbackBound = '1';
    el.addEventListener('error', function () {
      if (!el.dataset.triedLocal) {
        el.dataset.triedLocal = '1';
        el.src = localUrl;
        if (typeof el.load === 'function') el.load();
      }
    });
  }

  function renderInteractiveTeamSvg(teamObj, simulateCut) {
    if (!teamObj) return '';
    const hubs = (teamObj.top_hubs || []).slice(0, 7);
    const edges = (teamObj.top_edges || []).slice(0, 10);
    const isStar = String(teamObj.topology_archetype || '').includes('Heliocentric');
    const isCu = teamObj.team === 'Campbell United';
    const W = 760, H = 450, cx = 380, cy = 228;
    const pos = {};
    if (isStar && hubs.length > 0) {
      pos[hubs[0].player] = { x: cx, y: cy, h: hubs[0], idx: 0 };
      const rest = hubs.slice(1);
      rest.forEach((h, i) => {
        const ang = -Math.PI / 2 + i * ((2 * Math.PI) / Math.max(1, rest.length));
        pos[h.player] = { x: Math.round(cx + 235 * Math.cos(ang)), y: Math.round(cy + 162 * Math.sin(ang)), h, idx: i + 1 };
      });
    } else {
      hubs.forEach((h, i) => {
        const ang = -Math.PI / 2 + i * ((2 * Math.PI) / Math.max(1, hubs.length));
        pos[h.player] = { x: Math.round(cx + 235 * Math.cos(ang)), y: Math.round(cy + 162 * Math.sin(ang)), h, idx: i };
      });
    }

    const top1Name = hubs[0] ? hubs[0].player : '';
    let svgEdges = '';
    edges.forEach((e) => {
      const p1 = pos[e.from];
      const p2 = pos[e.to];
      if (!p1 || !p2) return;
      const isSevered = simulateCut && (e.from === top1Name || e.to === top1Name);
      const stroke = isSevered ? '#ef4444' : '#38bdf8';
      const dash = isSevered ? 'stroke-dasharray="7,6" opacity="0.55"' : 'opacity="0.88"';
      const sw = Math.max(2, Math.min(7, Math.round(e.pts / 3)));
      const mx = Math.round((p1.x + p2.x) / 2);
      const my = Math.round((p1.y + p2.y) / 2);
      svgEdges += `
        <line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="${stroke}" stroke-width="${sw}" marker-end="url(#arrowHead)" ${dash} />
        <rect x="${mx - 30}" y="${my - 10}" width="60" height="19" rx="5" fill="#090e1a" stroke="${stroke}" stroke-width="1" />
        <text x="${mx}" y="${my + 3}" fill="#fde047" font-size="10.5" font-weight="800" text-anchor="middle">${e.assists}a/${e.pts}p</text>
      `;
    });

    let svgNodes = '';
    Object.values(pos).forEach(({ x, y, h, idx }) => {
      const r = Math.round(23 + Math.min(16, (h.flow_disruption_pct || 0) * 0.28));
      const isCutNode = simulateCut && idx === 0;
      const fill = isCutNode ? '#7f1d1d' : (isCu ? '#065f46' : (idx === 0 ? '#1e3a8a' : '#0f172a'));
      const stroke = isCutNode ? '#facc15' : (idx === 0 ? '#facc15' : '#7dd3fc');
      const shortLbl = isCu ? h.name : h.player;
      svgNodes += `
        <g>
          <circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${idx === 0 ? 3.5 : 2}" />
          ${isCutNode ? `<line x1="${x - 18}" y1="${y - 18}" x2="${x + 18}" y2="${y + 18}" stroke="#facc15" stroke-width="4"/><line x1="${x + 18}" y1="${y - 18}" x2="${x - 18}" y2="${y + 18}" stroke="#facc15" stroke-width="4"/>` : ''}
          <text x="${x}" y="${y + 4}" fill="#ffffff" font-size="11.5" font-weight="800" text-anchor="middle">${h.flow_disruption_pct}%</text>
          <rect x="${x - 76}" y="${y + r + 4}" width="152" height="34" rx="6" fill="rgba(9,14,26,0.92)" stroke="#334155" stroke-width="1" />
          <text x="${x}" y="${y + r + 18}" fill="${idx === 0 ? '#fde047' : '#f8fafc'}" font-size="11" font-weight="800" text-anchor="middle">${esc(shortLbl.slice(0, 20))}</text>
          <text x="${x}" y="${y + r + 32}" fill="#94a3b8" font-size="9.5" font-weight="700" text-anchor="middle">${h.gp}G/${h.close_gp ?? 0}c • ${h.ppg}p/${h.rpg}r • B:${Number(h.betweenness).toFixed(2)}</text>
        </g>
      `;
    });

    return `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:radial-gradient(circle at 50% 48%, #131e38 0%, #090e1a 100%);border-radius:10px;border:1px solid #263452;">
        <defs>
          <marker id="arrowHead" markerWidth="8" markerHeight="8" refX="19" refY="3.5" orient="auto">
            <polygon points="0 0, 7 3.5, 0 7" fill="#38bdf8" />
          </marker>
        </defs>
        ${svgEdges}
        ${svgNodes}
      </svg>
    `;
  }

  function renderEpisodeCard(epNum, epMeta, timingObj) {
    const isEp1 = epNum === 1;
    const vidFile = isEp1 ? 'court_graphs_ep1_centrality_1080p.mp4' : 'court_graphs_ep2_communities_1080p.mp4';
    const podFile = isEp1 ? 'court_graphs_ep1_podcast.mp3' : 'court_graphs_ep2_podcast.mp3';
    const posterFile = isEp1 ? 'court_graphs_ep1_poster.jpg' : 'court_graphs_ep2_poster.jpg';
    const durStr = timingObj ? fmtMMSS(timingObj.total_duration_s) : (epMeta.duration_target || '~8:20');
    const chapters = (timingObj && timingObj.chapters) || [];
    const accent = isEp1 ? '#38bdf8' : '#c084fc';

    const vidSrc = isLocalDev() ? localMediaFallbackUrl(vidFile) : mediaUrl(vidFile, '1080p2');
    const podSrc = isLocalDev() ? localMediaFallbackUrl(podFile) : mediaUrl(podFile, 'pod2');
    const posterSrc = isLocalDev() ? localMediaFallbackUrl(posterFile) : mediaUrl(posterFile, 'p2');

    return `
      <div class="scouting-panel" style="border-color:${accent};background:linear-gradient(180deg,#0f172a 0%,#090d18 100%);margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
              <span class="regime-badge regime-a" style="background:rgba(16,185,129,0.22);border-color:#34d399;color:#a7f3d0;">PUBLISHED • 1080p HD VIDEO + PODCAST</span>
              <span style="font-size:0.76rem;color:${accent};font-weight:800;">⏱️ ${durStr} • Two-Host Studio (Marcus &amp; Elena)</span>
            </div>
            <h3 style="margin:0;color:#f8fafc;font-size:1.22rem;">${esc(epMeta.title)}</h3>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <a href="${esc(vidSrc)}" download="${esc(vidFile)}" class="btn-link blue-btn" style="font-size:0.74rem;padding:6px 11px;text-decoration:none;">⬇️ Download 1080p Video</a>
            <a href="${esc(podSrc)}" download="${esc(podFile)}" class="btn-link green-btn" style="font-size:0.74rem;padding:6px 11px;text-decoration:none;">🎙️ Download Podcast MP3</a>
          </div>
        </div>

        <div class="scouting-tape-grid">
          <div>
            <video id="d1GraphEp${epNum}Video" controls preload="metadata" playsinline poster="${esc(posterSrc)}"
                   style="width:100%;border-radius:10px;border:1px solid #334155;background:#000;aspect-ratio:16/9;">
              <source src="${esc(vidSrc)}" type="video/mp4" />
            </video>
            <div id="d1GraphEp${epNum}NowPlaying" style="margin-top:7px;font-size:0.78rem;color:#fde68a;font-weight:700;">
              🎬 Ready: Click play or jump directly to any graph/scouting chapter →
            </div>
            <div style="margin-top:10px;padding:10px 12px;border-radius:9px;background:#111827;border:1px solid #28354f;">
              <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
                <span style="font-size:0.76rem;font-weight:800;color:#6ee7b7;">🎧 STANDALONE PODCAST EPISODE ${epNum} (EYES-FREE AUDIO EDITION)</span>
                <span style="font-size:0.7rem;color:#94a3b8;">192 kbps Stereo • ${durStr}</span>
              </div>
              <audio id="d1GraphEp${epNum}Audio" controls preload="metadata" src="${esc(podSrc)}" style="width:100%;height:36px;"></audio>
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:6px;max-height:515px;overflow-y:auto;padding-right:4px;">
            <div style="font-size:0.74rem;font-weight:800;color:${accent};text-transform:uppercase;letter-spacing:0.04em;margin-bottom:2px;">
              📑 Interactive Video Chapters (${chapters.length})
            </div>
            ${chapters.map((ch) => `
              <button type="button" class="scouting-chapter-btn" style="border-color:rgba(56,189,248,0.4);"
                      onclick="window.D1GraphLabUI.seekChapter(${epNum}, ${Number(ch.start_s) || 0}, '${esc(ch.title).replace(/'/g, "\\'")}')">
                <div style="display:flex;justify-content:space-between;gap:8px;font-size:0.71rem;color:${accent};margin-bottom:2px;">
                  <span>CH ${ch.idx}</span>
                  <span>${fmtMMSS(ch.start_s)} (${Math.round(ch.duration_s)}s)</span>
                </div>
                <div style="color:#f8fafc;font-size:0.79rem;">${esc(ch.title)}</div>
              </button>
            `).join('')}
          </div>
        </div>
      </div>
    `;
  }

  function render() {
    const mount = document.getElementById('d1GraphLabContainer');
    if (!mount) return;

    if (!state.loaded || !state.payload) {
      mount.innerHTML = `
        <div class="scouting-panel" style="text-align:center;padding:36px;">
          <div style="font-size:1.1rem;font-weight:800;color:#7dd3fc;">⏳ Loading Division 1 Graph Intelligence, Videos &amp; Podcast Series...</div>
        </div>
      `;
      return;
    }

    const { series_meta: meta, timings, graph_intelligence: gi, cypher_boards: cboards } = state.payload;
    const allTeamsMap = Object.assign({}, gi.d1_teams || {}, { 'Campbell United': gi.campbell_united_benchmark });
    const teamOrder = ['Calabreezees', 'Misfits 1', 'Out The Net', 'Out of Shape', 'Fleetwork', 'Lockdown Elite', 'Campbell United'];
    const curTeam = allTeamsMap[state.selectedTeam] || allTeamsMap['Calabreezees'];
    const dossier = HEIGHT_TACTICAL_DOSSIERS[state.selectedTeam] || HEIGHT_TACTICAL_DOSSIERS['Calabreezees'];
    const top1Hub = (curTeam && curTeam.top_hubs && curTeam.top_hubs[0]) || null;

    const ep1Meta = meta.syllabus[0];
    const ep2Meta = meta.syllabus[1];

    mount.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:16px;width:100%;max-width:1440px;margin:0 auto;padding:12px 14px 40px;">
        <!-- HERO BANNER -->
        <div class="hub-hero-banner" style="background:linear-gradient(135deg,#0c1e35 0%,#161332 55%,#0b1322 100%);border-color:rgba(56,189,248,0.5);">
          <div style="max-width:820px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
              <span class="regime-badge regime-b" style="font-size:0.7rem;">🚀 WINTER '27 DIVISION 1 PROMOTION LAB</span>
              <span class="regime-badge regime-a" style="font-size:0.7rem;">$0 NEO4J COMMUNITY + NETWORKX</span>
            </div>
            <h2 style="margin:0 0 6px;font-family:var(--font-display);font-size:1.65rem;letter-spacing:0.03em;color:#f8fafc;">
              🕸️ ${esc(meta.title)}
            </h2>
            <div style="font-size:0.86rem;color:#cbd5e1;line-height:1.45;">
              Campbell United swept Holiday '26 D2 undefeated (<strong>8–0 Champions</strong>) and moves up to <strong>Division 1</strong> next season.
              Learn graph theory, Cypher, centrality, and Louvain community detection for <strong>$0</strong> while scouting how every D1 offense operates—and how verified <strong>5'9"–6'4" height matchups</strong> disrupt them.
            </div>
          </div>
          <div class="hub-hero-kpis">
            <div class="hub-kpi-pill"><div class="val" style="color:#4ade80;">8–0 → D1</div><div class="lbl">CU Promotion</div></div>
            <div class="hub-kpi-pill"><div class="val" style="color:#38bdf8;">21 Games</div><div class="lbl">D1 PBP Graphed</div></div>
            <div class="hub-kpi-pill"><div class="val" style="color:#facc15;">2 Live Eps</div><div class="lbl">1080p + Podcast</div></div>
            <div class="hub-kpi-pill"><div class="val" style="color:#c084fc;">$0 Cost</div><div class="lbl">Neo4j Community</div></div>
          </div>
        </div>

        <!-- $0 QUICKSTART BAR -->
        <div class="hub-filter-bar" style="background:#0d1526;border-color:rgba(52,211,153,0.4);">
          <div style="font-size:0.8rem;color:#e2e8f0;">
            <strong style="color:#6ee7b7;">💻 Run Neo4j Locally for $0:</strong>
            <code style="background:#070b14;padding:3px 8px;border-radius:5px;color:#7dd3fc;margin-left:6px;">docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=none neo4j:community</code>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="collab-chip-btn verify-ok" onclick="window.D1GraphLabUI.copyDockerCmd(this)">📋 Copy $0 Docker Cmd</button>
            <a href="/api/d1_graph_lab?download=cypher" download="d1_neo4j_seed.cypher" class="btn-link blue-btn" style="font-size:0.74rem;padding:5px 10px;text-decoration:none;">⬇️ Download D1 Neo4j Seed (.cypher)</a>
          </div>
        </div>

        <!-- EPISODES 1 & 2 BROADCAST VIDEOS + PODCAST PLAYERS -->
        ${renderEpisodeCard(1, ep1Meta, timings && timings.ep1)}
        ${renderEpisodeCard(2, ep2Meta, timings && timings.ep2)}

        <!-- INTERACTIVE D1 GRAPH & DISRUPTION SIMULATOR -->
        <div class="scouting-panel" style="border-color:rgba(250,204,21,0.5);background:linear-gradient(180deg,#111827 0%,#090e1a 100%);">
          <h3>
            <span>✂️ Interactive D1 Team Graph, Height Matchup &amp; Disruption Simulator</span>
            <button type="button" class="collab-chip-btn ${state.simulateCut ? 'mo-live' : 'verify-ok'}"
                    onclick="window.D1GraphLabUI.toggleCut()" style="font-size:0.78rem;padding:6px 12px;">
              ${state.simulateCut ? '🔄 Restore Full Roster Graph' : `✂️ Simulate Top-Hub / Bridge Cut (${top1Hub ? esc(curTeam.team === 'Campbell United' ? top1Hub.name : top1Hub.player) : 'Hub'})`}
            </button>
          </h3>

          <div class="hub-pill-group" style="margin-bottom:14px;">
            ${teamOrder.map((tn) => {
              const t = allTeamsMap[tn];
              if (!t) return '';
              const tag = tn === 'Calabreezees' ? '🏆 D1 Champ' : (tn === 'Misfits 1' ? '🥈 D1 Finalist' : (tn === 'Campbell United' ? '⭐ 8-0 Benchmark' : `${t.record_played}`));
              return `<button type="button" class="hub-pill-btn ${state.selectedTeam === tn ? 'active' : ''}" onclick="window.D1GraphLabUI.selectTeam('${esc(tn)}')">${esc(tn)} <span style="opacity:0.8;font-size:0.68rem;">(${esc(tag)})</span></button>`;
            }).join('')}
          </div>

          <div class="scouting-grid-2col">
            <div>
              ${renderInteractiveTeamSvg(curTeam, state.simulateCut)}
              <div style="margin-top:10px;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;">
                <div class="hub-kpi-pill"><div class="val" style="font-size:1.05rem;color:#38bdf8;">${esc(curTeam.topology_archetype)}</div><div class="lbl">Graph Archetype</div></div>
                <div class="hub-kpi-pill"><div class="val" style="font-size:1.15rem;color:${curTeam.top1_hub_flow_pct >= 52 ? '#fb7185' : '#4ade80'};">${curTeam.top1_hub_flow_pct}%</div><div class="lbl">Top-1 Hub Flow Share</div></div>
                <div class="hub-kpi-pill"><div class="val" style="font-size:1.15rem;color:#facc15;">${curTeam.modularity}</div><div class="lbl">Louvain Modularity</div></div>
                <div class="hub-kpi-pill"><div class="val" style="font-size:1.15rem;color:#e2e8f0;">~${curTeam.imputed_true_fg_pct}% / ~${curTeam.imputed_efg_pct}%</div><div class="lbl">Imputed True FG / eFG</div></div>
              </div>
            </div>

            <div style="display:flex;flex-direction:column;gap:10px;">
              <div style="padding:12px 14px;border-radius:9px;background:#0c1322;border:1px solid #28354f;">
                <div style="font-size:0.73rem;font-weight:800;color:#facc15;margin-bottom:3px;">${esc(dossier.badge)}</div>
                <div style="font-size:0.8rem;color:#7dd3fc;font-weight:700;margin-bottom:6px;">${esc(dossier.cuH2H)}</div>
                <div style="font-size:0.79rem;color:#e2e8f0;line-height:1.4;margin-bottom:6px;"><strong>📏 Height &amp; Positional Profile:</strong> ${esc(dossier.heightSummary)}</div>
                <div style="font-size:0.78rem;color:#fda4af;line-height:1.4;"><strong>⚠️ Graph &amp; Foul Vulnerability:</strong> ${esc(dossier.foulVulnerability)}</div>
              </div>

              <div style="padding:12px 14px;border-radius:9px;background:#0c1920;border:1px solid rgba(52,211,153,0.4);">
                <div style="font-size:0.76rem;font-weight:800;color:#6ee7b7;text-transform:uppercase;margin-bottom:6px;">🛡️ Campbell United Disruption &amp; Matchup Blueprint</div>
                ${dossier.cuDisruptionPlan.map((line) => `
                  <div class="tactical-key-item" style="margin-bottom:6px;font-size:0.78rem;color:#f1f5f9;line-height:1.38;">${esc(line)}</div>
                `).join('')}
              </div>

              <div style="padding:10px 12px;border-radius:9px;background:#0c1322;border:1px solid #263149;">
                <div style="font-size:0.74rem;font-weight:800;color:#c084fc;margin-bottom:6px;">🧩 Louvain Communities Detected (${(curTeam.communities || []).length})</div>
                ${(curTeam.communities || []).map((c) => `
                  <div style="font-size:0.77rem;color:#cbd5e1;margin-bottom:4px;">
                    <strong style="color:#e9d5ff;">Cluster C${c.community_id} (${c.internal_assisted_pts} internal ast pts):</strong> ${esc((c.members || []).join(', '))}
                  </div>
                `).join('')}
              </div>
            </div>
          </div>
        </div>

        <!-- 5-PART SERIES SYLLABUS ROADMAP -->
        <div class="scouting-panel" style="border-color:rgba(168,85,247,0.45);">
          <h3><span>🎓 Full 5-Episode Video &amp; Podcast Curriculum</span><span style="font-size:0.75rem;color:#c084fc;">Episodes 1–2 Published • Episodes 3–5 Queued</span></h3>
          <div class="seasons-cards-grid">
            ${meta.syllabus.map((ep) => {
              const live = ep.status === 'published';
              return `
                <div class="season-card ${live ? 'champ-season' : ''}" style="border-color:${live ? 'rgba(52,211,153,0.55)' : '#263048'};">
                  <div class="season-card-top">
                    <span class="regime-badge ${live ? 'regime-a' : 'regime-c'}">${live ? '✅ LIVE VIDEO + PODCAST' : '🗓️ SYLLABUS MODULE'}</span>
                    <span style="font-size:0.74rem;color:#94a3b8;font-weight:700;">${esc(ep.duration_target)}</span>
                  </div>
                  <div style="font-size:0.95rem;font-weight:800;color:#f8fafc;">${esc(ep.title)}</div>
                  <div style="font-size:0.76rem;color:#7dd3fc;"><strong>Graph &amp; Neo4j:</strong> ${esc(ep.graph_topics.join(' • '))}</div>
                  <div style="font-size:0.76rem;color:#fde68a;"><strong>D1 Targets:</strong> ${esc(ep.d1_teams_covered.join(' • '))}</div>
                  <div style="font-size:0.76rem;color:#cbd5e1;"><strong>Basketball Tactics:</strong> ${esc(ep.bball_topics.join(' • '))}</div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- COPYABLE CYPHER WORKBOOK -->
        <div class="scouting-panel" style="border-color:rgba(56,189,248,0.45);">
          <h3><span>💻 Free Neo4j Cypher Workbook (Copy &amp; Run Against D1 Seed)</span></h3>
          <div class="personnel-grid">
            ${Object.entries(cboards || {}).map(([qid, qb]) => `
              <div class="personnel-card" style="border-top-color:#38bdf8;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <strong style="font-size:0.78rem;color:#7dd3fc;">${esc(qb.header)}</strong>
                  <button type="button" class="collab-chip-btn" onclick="window.D1GraphLabUI.copyCypher('${esc(qid)}', this)">📋 Copy</button>
                </div>
                <pre style="margin:6px 0;padding:9px;border-radius:7px;background:#060a12;border:1px solid #1e293b;color:#a7f3d0;font-size:0.72rem;overflow-x:auto;line-height:1.4;">${esc((qb.cypher || []).join('\n'))}</pre>
                <div style="font-size:0.73rem;color:#cbd5e1;">${esc(qb.footer)}</div>
              </div>
            `).join('')}
          </div>
        </div>
      </div>
    `;

    attachLocalFallback('d1GraphEp1Video', localMediaFallbackUrl('court_graphs_ep1_centrality_1080p.mp4'));
    attachLocalFallback('d1GraphEp1Audio', localMediaFallbackUrl('court_graphs_ep1_podcast.mp3'));
    attachLocalFallback('d1GraphEp2Video', localMediaFallbackUrl('court_graphs_ep2_communities_1080p.mp4'));
    attachLocalFallback('d1GraphEp2Audio', localMediaFallbackUrl('court_graphs_ep2_podcast.mp3'));
  }

  window.D1GraphLabUI = {
    async open() {
      await ensureLoaded();
      render();
    },
    selectTeam(teamName) {
      state.selectedTeam = teamName;
      state.simulateCut = false;
      render();
    },
    toggleCut() {
      state.simulateCut = !state.simulateCut;
      render();
    },
    seekChapter(epNum, sec, label) {
      seekEpisodeChapter(epNum, sec, label);
    },
    copyDockerCmd(btn) {
      const cmd = 'docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=none neo4j:community';
      navigator.clipboard.writeText(cmd).then(() => {
        const orig = btn.textContent;
        btn.textContent = '✅ Copied!';
        setTimeout(() => { btn.textContent = orig; }, 1800);
      });
    },
    copyCypher(qid, btn) {
      const qb = state.payload && state.payload.cypher_boards && state.payload.cypher_boards[qid];
      if (!qb) return;
      navigator.clipboard.writeText((qb.cypher || []).join('\n')).then(() => {
        const orig = btn.textContent;
        btn.textContent = '✅ Copied!';
        setTimeout(() => { btn.textContent = orig; }, 1800);
      });
    },
  };
})();

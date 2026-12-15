/* pickup_hub_ui.js — Multi-Location Casual Pickup Hub, Google Photos Picker UI,
 * and Progressive Player Clarification & Re-ID Directory.
 */
(function () {
  'use strict';

  const state = {
    locations: [],
    sessions: [],
    players: [],
    triageItems: [],
    decadeAudit: null,
    checkedLedger: { entries: [], counts: {} },
    activeSportFilter: 'all', // 'all' | 'basketball' | 'frisbee'
    activeLocationSlug: '',
    clipGradeFilter: 'active', // 'active' | 'highlight' | 'full_game' | 'blooper' | 'unreviewed'
    showUnlikelyTriage: false,
    showStinkersDrawer: false,
    showDecadePanel: true,
    playerScope: 'location', // 'location' | 'all'
    playerSearch: '',
    gphotosStatus: null,
    activePickerSession: null,
    pickerPollTimer: null,
    pickerSelectedItems: [],
    activeImportJob: null,
    importPollTimer: null,
    reconcileState: null,
    reconcileMessage: '',
    suggestResults: null,
    editingPlayer: null,
    showAddLocationForm: false,
    showGphotosSetup: false,
  };

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async function apiJson(url, opts) {
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function syncLocationUrl(slug) {
    if (!window.history || !window.history.replaceState) return;
    const u = new URL(window.location.href);
    u.searchParams.set('tab', 'pickup');
    if (slug) u.searchParams.set('location', slug);
    else u.searchParams.delete('location');
    u.searchParams.delete('player');
    window.history.replaceState({}, '', u.toString());
  }

  async function loadHubData() {
    const [locRes, sessRes, plRes, gpRes, trRes, decRes, ledRes] = await Promise.all([
      apiJson('/api/pickup/locations'),
      apiJson('/api/pickup/sessions'),
      apiJson('/api/pickup/players'),
      apiJson('/api/gphotos/status').catch(() => ({ configured: false, connected: false })),
      apiJson('/api/pickup/triage').catch(() => ({ items: [] })),
      apiJson('/api/pickup/decade_audit').catch(() => null),
      apiJson('/api/pickup/checked_ledger').catch(() => ({ entries: [], counts: {} })),
    ]);
    state.locations = locRes.locations || [];
    state.sessions = sessRes.sessions || [];
    state.players = plRes.players || [];
    state.gphotosStatus = gpRes;
    state.triageItems = trRes.items || [];
    state.decadeAudit = decRes;
    state.checkedLedger = ledRes || { entries: [], counts: {} };
    if (state.activeLocationSlug && !state.locations.some(l => l.slug === state.activeLocationSlug)) {
      state.activeLocationSlug = '';
    }
  }

  function getActiveLocation() {
    return state.locations.find(l => l.slug === state.activeLocationSlug) || null;
  }

  function getFilteredSessions() {
    if (!state.activeLocationSlug) return state.sessions;
    return state.sessions.filter(s => s.location_slug === state.activeLocationSlug);
  }

  function getFilteredPlayers() {
    let list = state.players;
    if (state.activeLocationSlug && state.playerScope === 'location') {
      list = list.filter(p => (p.home_locations || []).includes(state.activeLocationSlug));
    }
    if (state.playerSearch.trim()) {
      const q = state.playerSearch.trim().toLowerCase();
      list = list.filter(p => JSON.stringify(p).toLowerCase().includes(q));
    }
    return list;
  }

  function injectStylesOnce() {
    if (document.getElementById('pickupHubStyles')) return;
    const style = document.createElement('style');
    style.id = 'pickupHubStyles';
    style.textContent = `
      .pk-wrap { max-width: 1280px; margin: 0 auto; padding: 18px 16px 48px; color: #e2e8f0; }
      .pk-hero { background: linear-gradient(135deg, rgba(15,23,42,0.96), rgba(30,41,59,0.92)); border: 1px solid rgba(148,163,184,0.22); border-radius: 16px; padding: 20px 22px; margin-bottom: 18px; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 14px; align-items: center; }
      .pk-hero h2 { margin: 0 0 4px; font-size: 1.35rem; font-weight: 900; color: #f8fafc; }
      .pk-hero p { margin: 0; font-size: 0.86rem; color: #94a3b8; max-width: 680px; }
      .pk-btn { background: #1e293b; color: #f8fafc; border: 1px solid rgba(148,163,184,0.3); border-radius: 9px; padding: 8px 13px; font-size: 0.8rem; font-weight: 700; cursor: pointer; transition: all .15s; }
      .pk-btn:hover { background: #334155; border-color: #60a5fa; }
      .pk-btn.primary { background: linear-gradient(135deg, #2563eb, #1d4ed8); border-color: #60a5fa; color: #fff; }
      .pk-btn.green { background: linear-gradient(135deg, #16a34a, #15803d); border-color: #4ade80; color: #fff; }
      .pk-btn.amber { background: linear-gradient(135deg, #d97706, #b45309); border-color: #fbbf24; color: #fff; }
      .pk-btn.small { padding: 5px 10px; font-size: 0.74rem; }
      .pk-loc-strip { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }
      .pk-loc-card { flex: 1 1 210px; max-width: 290px; background: rgba(15,23,42,0.88); border: 1px solid rgba(148,163,184,0.22); border-radius: 12px; padding: 12px 14px; cursor: pointer; text-align: left; transition: all .15s; }
      .pk-loc-card:hover { border-color: #60a5fa; transform: translateY(-1px); }
      .pk-loc-card.active { border-color: #4ade80; background: rgba(22,163,74,0.14); box-shadow: 0 0 0 1px rgba(74,222,128,0.35); }
      .pk-loc-title { font-weight: 800; font-size: 0.92rem; color: #f8fafc; display: flex; justify-content: space-between; align-items: center; }
      .pk-loc-meta { font-size: 0.74rem; color: #94a3b8; margin-top: 4px; }
      .pk-grid-2 { display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 18px; align-items: start; }
      @media (max-width: 960px) { .pk-grid-2 { grid-template-columns: 1fr; } }
      .pk-panel { background: rgba(15,23,42,0.92); border: 1px solid rgba(148,163,184,0.2); border-radius: 14px; padding: 16px 18px; margin-bottom: 16px; }
      .pk-panel h3 { margin: 0 0 6px; font-size: 1rem; font-weight: 800; color: #f8fafc; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
      .pk-sub { font-size: 0.78rem; color: #94a3b8; margin: 0 0 12px; }
      .pk-session-card { background: rgba(30,41,59,0.72); border: 1px solid rgba(148,163,184,0.18); border-radius: 11px; padding: 12px 14px; margin-bottom: 10px; }
      .pk-session-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
      .pk-badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.69rem; font-weight: 800; background: rgba(59,130,246,0.2); color: #93c5fd; border: 1px solid rgba(96,165,250,0.35); }
      .pk-badge.green { background: rgba(34,197,94,0.18); color: #86efac; border-color: rgba(74,222,128,0.35); }
      .pk-badge.amber { background: rgba(245,158,11,0.18); color: #fde68a; border-color: rgba(251,191,36,0.35); }
      .pk-badge.purple { background: rgba(168,85,247,0.18); color: #d8b4fe; border-color: rgba(192,132,252,0.35); }
      .pk-player-card { background: rgba(30,41,59,0.68); border: 1px solid rgba(148,163,184,0.18); border-radius: 11px; padding: 11px 13px; margin-bottom: 9px; }
      .pk-player-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
      .pk-trait-row { font-size: 0.76rem; color: #cbd5e1; margin-top: 5px; line-height: 1.4; }
      .pk-input, .pk-select, .pk-textarea { width: 100%; box-sizing: border-box; background: #0f172a; color: #f8fafc; border: 1px solid rgba(148,163,184,0.3); border-radius: 8px; padding: 7px 10px; font-size: 0.8rem; font-family: inherit; }
      .pk-textarea { min-height: 60px; resize: vertical; }
      .pk-form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
      @media (max-width: 640px) { .pk-form-grid { grid-template-columns: 1fr; } }
      .pk-label { display: block; font-size: 0.72rem; font-weight: 700; color: #94a3b8; margin-bottom: 4px; }
      .pk-modal-backdrop { position: fixed; inset: 0; background: rgba(2,6,23,0.78); backdrop-filter: blur(4px); z-index: 9999; display: flex; align-items: center; justify-content: center; padding: 16px; }
      .pk-modal { background: #0f172a; border: 1px solid rgba(148,163,184,0.3); border-radius: 16px; max-width: 720px; width: 100%; max-height: 90vh; overflow-y: auto; padding: 20px 22px; color: #f8fafc; box-shadow: 0 24px 60px rgba(0,0,0,0.65); }
      .pk-media-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; margin-top: 10px; }
      .pk-media-tile { background: #0f172a; border: 1px solid rgba(148,163,184,0.2); border-radius: 9px; overflow: hidden; display: flex; flex-direction: column; }
      .pk-media-tile video, .pk-media-tile img { width: 100%; display: block; max-height: 165px; object-fit: cover; background: #000; }
      .pk-grade-bar { display: flex; gap: 4px; flex-wrap: wrap; padding: 6px 8px 8px; border-top: 1px solid rgba(148,163,184,0.12); background: rgba(15,23,42,0.9); }
      .pk-gbtn { background: #1e293b; color: #cbd5e1; border: 1px solid rgba(148,163,184,0.25); border-radius: 6px; padding: 3px 6px; font-size: 0.67rem; font-weight: 700; cursor: pointer; }
      .pk-gbtn:hover { border-color: #60a5fa; color: #fff; }
      .pk-gbtn.on-hl { background: rgba(245,158,11,0.25); border-color: #fbbf24; color: #fde68a; }
      .pk-gbtn.on-full { background: rgba(37,99,235,0.25); border-color: #60a5fa; color: #bfdbfe; }
      .pk-gbtn.on-bloop { background: rgba(168,85,247,0.25); border-color: #c084fc; color: #e9d5ff; }
      .pk-heatmap-wrap { overflow-x: auto; margin: 10px 0; }
      .pk-heatmap-tbl { width: 100%; border-collapse: collapse; font-size: 0.72rem; }
      .pk-heatmap-tbl th, .pk-heatmap-tbl td { padding: 4px 5px; text-align: center; border: 1px solid rgba(148,163,184,0.12); }
      .pk-hm-cell { border-radius: 4px; font-weight: 800; min-width: 24px; }
      .pk-kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(115px, 1fr)); gap: 8px; margin-bottom: 10px; }
      .pk-kpi { background: rgba(30,41,59,0.7); border: 1px solid rgba(148,163,184,0.18); border-radius: 9px; padding: 8px 10px; }
      .pk-kpi-num { font-size: 1.08rem; font-weight: 900; color: #f8fafc; }
      .pk-kpi-lbl { font-size: 0.68rem; color: #94a3b8; }
    `;
    document.head.appendChild(style);
  }

  function render() {
    injectStylesOnce();
    const mount = document.getElementById('pickupHubContainer');
    if (!mount) return;

    const activeLoc = getActiveLocation();
    const sessions = getFilteredSessions();
    const players = getFilteredPlayers();
    const gp = state.gphotosStatus || { configured: false, connected: false, redirect_uri: '' };

    const shareUrl = activeLoc
      ? `${window.location.origin}/?tab=pickup&location=${encodeURIComponent(activeLoc.slug)}`
      : `${window.location.origin}/?tab=pickup`;

    const visibleLocations = state.activeSportFilter === 'all'
      ? state.locations
      : state.locations.filter(l => (l.sport || 'basketball') === state.activeSportFilter);

    const sportFilterHtml = `
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;align-items:center;">
        <span style="font-size:0.74rem;font-weight:800;color:#94a3b8;">SPORT FILTER:</span>
        <button type="button" class="pk-btn small ${state.activeSportFilter === 'all' ? 'primary' : ''}" onclick="PickupHubUI.setSportFilter('all')">🌍 All Sports (${state.locations.length})</button>
        <button type="button" class="pk-btn small ${state.activeSportFilter === 'basketball' ? 'primary' : ''}" onclick="PickupHubUI.setSportFilter('basketball')">🏀 Basketball (${state.locations.filter(l => (l.sport || 'basketball') === 'basketball').length})</button>
        <button type="button" class="pk-btn small ${state.activeSportFilter === 'frisbee' ? 'primary' : ''}" onclick="PickupHubUI.setSportFilter('frisbee')">🥏 Ultimate Frisbee (${state.locations.filter(l => l.sport === 'frisbee').length})</button>
      </div>
    `;

    const locCardsHtml = `
      <button type="button" class="pk-loc-card ${!state.activeLocationSlug ? 'active' : ''}" onclick="PickupHubUI.selectLocation('')">
        <div class="pk-loc-title"><span>🗺️ All Locations</span><span class="pk-badge">${state.sessions.length} runs</span></div>
        <div class="pk-loc-meta">${state.locations.length} geofenced spots • ${state.players.length} unified players</div>
      </button>
      ${visibleLocations.map(loc => `
        <button type="button" class="pk-loc-card ${state.activeLocationSlug === loc.slug ? 'active' : ''}" onclick="PickupHubUI.selectLocation('${esc(loc.slug)}')">
          <div class="pk-loc-title"><span>${esc(loc.emoji || (loc.sport === 'frisbee' ? '🥏' : '🏀'))} ${esc(loc.short_name || loc.name)}</span><span class="pk-badge ${loc.sport === 'frisbee' ? 'purple' : 'green'}">${loc.session_count || 0} runs</span></div>
          <div class="pk-loc-meta">${esc(loc.court_type || 'Pickup')} ${loc.lat ? '• 📍 GPS' : ''} • ${loc.player_count || 0} regulars</div>
        </button>
      `).join('')}
    `;

    const addLocationHtml = state.showAddLocationForm ? `
      <div class="pk-panel" style="border-color:rgba(74,222,128,0.45);">
        <h3>➕ Add New Basketball Court or Ultimate Frisbee Field <button type="button" class="pk-btn small" onclick="PickupHubUI.toggleAddLocation(false)">✕ Close</button></h3>
        <div class="pk-form-grid">
          <div><label class="pk-label">Court / Field Name *</label><input class="pk-input" id="pkNewLocName" placeholder="e.g. San Jose YMCA / Parkview Fields" /></div>
          <div>
            <label class="pk-label">Sport</label>
            <select class="pk-select" id="pkNewLocSport">
              <option value="basketball">🏀 Basketball</option>
              <option value="frisbee">🥏 Ultimate Frisbee</option>
            </select>
          </div>
          <div><label class="pk-label">Court / Field Type</label><input class="pk-input" id="pkNewLocType" placeholder="Outdoor Court / Indoor Gym / Grass Field" value="Outdoor Full Court" /></div>
          <div><label class="pk-label">City / Area</label><input class="pk-input" id="pkNewLocCity" placeholder="e.g. San Jose, CA" /></div>
          <div><label class="pk-label">Latitude (for GPS auto-detection)</label><input class="pk-input" id="pkNewLocLat" placeholder="e.g. 37.2863" /></div>
          <div><label class="pk-label">Longitude (for GPS auto-detection)</label><input class="pk-input" id="pkNewLocLon" placeholder="e.g. -121.9394" /></div>
        </div>
        <div style="margin-bottom:10px;"><label class="pk-label">Description / Typical Run Schedule</label><input class="pk-input" id="pkNewLocDesc" placeholder="e.g. Sunday 9am casual 5v5 or Saturday pickup ultimate" /></div>
        <button type="button" class="pk-btn green" onclick="PickupHubUI.saveNewLocation()">💾 Create Location Sub-Page</button>
      </div>
    ` : '';

    // Google Photos Picker Card
    let gphotosBodyHtml = '';
    if (!gp.configured || state.showGphotosSetup) {
      gphotosBodyHtml = `
        <div style="background:rgba(15,23,42,0.75);border:1px solid rgba(96,165,250,0.3);border-radius:10px;padding:12px;margin-bottom:10px;">
          <div style="font-size:0.8rem;font-weight:800;color:#93c5fd;margin-bottom:6px;">🔧 1-Time Google Photos Picker API Setup</div>
          <div style="font-size:0.74rem;color:#cbd5e1;line-height:1.45;margin-bottom:8px;">
            1. In Google Cloud Console, enable <b>Google Photos Picker API</b>.<br/>
            2. Create an <b>OAuth 2.0 Web Client</b> and add this Authorized Redirect URI:<br/>
            <code style="display:inline-block;margin-top:4px;padding:3px 7px;background:#020617;border-radius:6px;color:#86efac;">${esc(gp.redirect_uri || (window.location.origin + '/api/gphotos/auth/callback'))}</code>
          </div>
          <div class="pk-form-grid">
            <div><label class="pk-label">OAuth Client ID</label><input class="pk-input" id="pkGpClientId" placeholder="12345...apps.googleusercontent.com" /></div>
            <div><label class="pk-label">OAuth Client Secret</label><input class="pk-input" id="pkGpClientSecret" type="password" placeholder="GOCSPX-..." /></div>
          </div>
          <button type="button" class="pk-btn primary small" onclick="PickupHubUI.saveGphotosConfig()">💾 Save OAuth Credentials</button>
          ${gp.configured ? `<button type="button" class="pk-btn small" style="margin-left:6px;" onclick="PickupHubUI.toggleGphotosSetup(false)">Cancel</button>` : ''}
        </div>
      `;
    }

    const pickerSelectedHtml = state.pickerSelectedItems.length ? `
      <div style="margin-top:12px;padding:12px;background:rgba(22,163,74,0.12);border:1px solid rgba(74,222,128,0.35);border-radius:10px;">
        <div style="font-weight:800;font-size:0.84rem;color:#86efac;margin-bottom:8px;">✅ ${state.pickerSelectedItems.length} clip(s) selected from Google Photos!</div>
        <div class="pk-form-grid">
          <div><label class="pk-label">Run Title</label><input class="pk-input" id="pkImportTitle" value="${esc((activeLoc ? activeLoc.short_name : 'Pickup') + ' Run — ' + new Date().toISOString().slice(0,10))}" /></div>
          <div><label class="pk-label">Run Date</label><input class="pk-input" id="pkImportDate" type="date" value="${esc((state.pickerSelectedItems[0].create_time || '').slice(0,10) || new Date().toISOString().slice(0,10))}" /></div>
        </div>
        <div style="margin-bottom:10px;">
          <label class="pk-label">Target Location (or Auto-Triage to rank Basketball vs. Frisbee vs. Family)</label>
          <select class="pk-select" id="pkImportLoc">
            <option value="auto-triage" ${!state.activeLocationSlug ? 'selected' : ''}>🎯 Auto-Triage Queue (Score Basketball / Frisbee / Family first)</option>
            ${state.locations.map(l => `<option value="${esc(l.slug)}" ${l.slug === state.activeLocationSlug ? 'selected' : ''}>${esc(l.emoji || '🏀')} ${esc(l.name)}</option>`).join('')}
          </select>
        </div>
        <ul style="margin:0 0 10px 18px;padding:0;font-size:0.75rem;color:#cbd5e1;">
          ${state.pickerSelectedItems.map(it => `<li>${esc(it.type)} — <b>${esc(it.filename)}</b> (${esc((it.create_time || '').slice(0,10))})</li>`).join('')}
        </ul>
        <button type="button" class="pk-btn green" onclick="PickupHubUI.importSelectedGphotos()">⬇️ Download &amp; Add to Court</button>
      </div>
    ` : '';

    const importJobHtml = state.activeImportJob ? `
      <div style="margin-top:10px;padding:10px 12px;background:rgba(37,99,235,0.16);border:1px solid rgba(96,165,250,0.4);border-radius:9px;font-size:0.78rem;">
        <b>Import Status:</b> ${esc(state.activeImportJob.status)} (${state.activeImportJob.completed || 0}/${state.activeImportJob.total || 0})
        ${state.activeImportJob.skipped_already_checked ? ` • 🗄️ ${state.activeImportJob.skipped_already_checked} skipped (already checked stinker/family)` : ''}
        ${(state.activeImportJob.errors || []).length ? `<div style="color:#fca5a5;margin-top:4px;">Errors: ${esc(state.activeImportJob.errors.join('; '))}</div>` : ''}
      </div>
    ` : '';

    const gphotosPanelHtml = `
      <div class="pk-panel">
        <h3>
          <span>📸 Google Photos Picker Import</span>
          <span class="pk-badge ${gp.connected ? 'green' : 'amber'}">${gp.connected ? '● Connected' : (gp.configured ? 'Ready to Connect' : 'Setup Needed')}</span>
        </h3>
        <p class="pk-sub">Select casual pickup videos directly from your Google Photos library and save them into <b>${esc(activeLoc ? activeLoc.name : 'any court')}</b> for film review &amp; training.</p>
        ${gphotosBodyHtml}
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
          ${gp.configured && !gp.connected ? `<button type="button" class="pk-btn primary" onclick="PickupHubUI.connectGphotos()">🔗 Connect Google Photos</button>` : ''}
          ${gp.connected ? `<button type="button" class="pk-btn green" onclick="PickupHubUI.launchPicker()">📸 Open Google Photos Picker</button>` : ''}
          ${gp.configured ? `<button type="button" class="pk-btn small" onclick="PickupHubUI.toggleGphotosSetup(true)">⚙️ OAuth Config</button>` : ''}
          <button type="button" class="pk-btn small" onclick="PickupHubUI.reconcileMedia()">🔄 Scan &amp; Score GCS Clips</button>
          ${state.activePickerSession && !state.pickerSelectedItems.length ? `<span style="font-size:0.76rem;color:#fde68a;">⏳ Waiting for selection in Google Photos tab... <a href="${esc(state.activePickerSession.pickerUri)}" target="_blank" style="color:#60a5fa;">Re-open Picker</a></span>` : ''}
        </div>
        ${state.reconcileMessage ? `<div style="margin-top:8px;padding:7px 10px;border-radius:8px;background:rgba(16,185,129,0.12);border:1px solid rgba(52,211,153,0.35);font-size:0.75rem;color:#a7f3d0;">${esc(state.reconcileMessage)}</div>` : ''}
        ${pickerSelectedHtml}
        ${importJobHtml}
      </div>
    `;

    // Compute live clip grade counts across visible sessions
    const gradeCounts = { active: 0, highlight: 0, full_game: 0, blooper: 0, unreviewed: 0, hidden: 0 };
    sessions.forEach(s => {
      (s.media_items || []).forEach(m => {
        const g = (m.grade || 'unreviewed').toLowerCase();
        if (g === 'stinker' || g === 'family') {
          gradeCounts.hidden += 1;
        } else {
          gradeCounts.active += 1;
          if (gradeCounts[g] != null) gradeCounts[g] += 1;
        }
      });
    });

    const clipFilterBarHtml = gradeCounts.active + gradeCounts.hidden > 0 ? `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;align-items:center;">
        <button type="button" class="pk-btn small ${state.clipGradeFilter === 'active' ? 'primary' : ''}" onclick="PickupHubUI.setClipGradeFilter('active')">🎬 All Active (${gradeCounts.active})</button>
        <button type="button" class="pk-btn small ${state.clipGradeFilter === 'highlight' ? 'amber' : ''}" onclick="PickupHubUI.setClipGradeFilter('highlight')">🔥 Highlights (${gradeCounts.highlight})</button>
        <button type="button" class="pk-btn small ${state.clipGradeFilter === 'full_game' ? 'primary' : ''}" onclick="PickupHubUI.setClipGradeFilter('full_game')">🏀 Full Runs (${gradeCounts.full_game})</button>
        <button type="button" class="pk-btn small ${state.clipGradeFilter === 'blooper' ? 'primary' : ''}" onclick="PickupHubUI.setClipGradeFilter('blooper')">😂 Bloopers (${gradeCounts.blooper})</button>
        <button type="button" class="pk-btn small ${state.clipGradeFilter === 'unreviewed' ? 'primary' : ''}" onclick="PickupHubUI.setClipGradeFilter('unreviewed')">👀 Unreviewed (${gradeCounts.unreviewed})</button>
        ${(gradeCounts.hidden > 0 || ((state.checkedLedger.counts || {}).stinker || 0) + ((state.checkedLedger.counts || {}).family || 0) > 0)
          ? `<button type="button" class="pk-btn small" style="opacity:0.78;" onclick="PickupHubUI.toggleStinkersDrawer()">🗄️ ${(state.checkedLedger.counts || {}).stinker || 0} Checked Stinker(s) Hidden</button>`
          : ''}
      </div>
    ` : '';

    // Sessions list (Stinkers & Family clips are NEVER shown in normal views)
    const sessionsHtml = sessions.length ? sessions.map(s => {
      const locObj = state.locations.find(l => l.slug === s.location_slug);
      const allMedia = s.media_items || [];
      const visibleMedia = allMedia.filter(m => {
        const g = (m.grade || 'unreviewed').toLowerCase();
        if (g === 'stinker' || g === 'family') return false;
        if (state.clipGradeFilter === 'active') return true;
        return g === state.clipGradeFilter;
      });
      const hiddenInSess = allMedia.filter(m => m.grade === 'stinker' || m.grade === 'family').length;

      return `
        <div class="pk-session-card">
          <div class="pk-session-head">
            <div>
              <div style="font-weight:800;font-size:0.9rem;color:#f8fafc;">${esc(s.title)}</div>
              <div style="font-size:0.75rem;color:#94a3b8;margin-top:3px;">
                ${esc(s.date || '')} • ${esc(locObj ? locObj.short_name : s.location_slug)}
                ${s.plays_count ? ` • <b>${s.plays_count} synced plays</b>` : ''}
                ${allMedia.length ? ` • <b>${visibleMedia.length} shown</b>${hiddenInSess ? ` (${hiddenInSess} stinker/family hidden)` : ''}` : ''}
              </div>
              ${s.subtitle ? `<div style="font-size:0.74rem;color:#cbd5e1;margin-top:4px;">${esc(s.subtitle)}</div>` : ''}
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              ${s.film_room_slug ? `<button type="button" class="pk-btn primary small" onclick="PickupHubUI.openInFilmRoom('${esc(s.film_room_slug)}')">🎬 Open in Film Room</button>` : ''}
            </div>
          </div>
          ${visibleMedia.length ? `
            <div class="pk-media-grid">
              ${visibleMedia.map(m => {
                const g = (m.grade || 'unreviewed').toLowerCase();
                const sg = m.suggested_grade || (m.triage || {}).suggested_grade || '';
                const qs = m.quality_score != null ? m.quality_score : (m.triage || {}).quality_score;
                const qFlags = m.quality_flags || (m.triage || {}).quality_flags || [];
                const durS = m.duration_sec != null ? `${Math.floor(m.duration_sec / 60)}:${String(Math.round(m.duration_sec % 60)).padStart(2, '0')}` : '';
                const capDate = (m.create_time || '').slice(0, 10);
                const gradeBadge = g === 'highlight' ? '<span class="pk-badge amber">🔥 Highlight</span>'
                  : g === 'full_game' ? '<span class="pk-badge green">🏀 Full Run</span>'
                    : g === 'blooper' ? '<span class="pk-badge purple">😂 Blooper</span>'
                      : (sg && sg !== 'unreviewed' ? `<span class="pk-badge" style="opacity:0.85;">AI: ${esc(sg)}</span>` : '<span class="pk-badge" style="opacity:0.65;">Unreviewed</span>');
                return `
                  <div class="pk-media-tile">
                    ${m.type === 'VIDEO'
                      ? `<video controls preload="metadata" poster="${esc(m.thumb_url || '')}" src="${esc(m.media_url)}"></video>`
                      : `<img src="${esc(m.media_url)}" alt="${esc(m.filename)}" />`}
                    <div style="padding:7px 8px;flex:1;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;flex-wrap:wrap;margin-bottom:3px;">
                        ${gradeBadge}
                        <span style="font-size:0.68rem;color:#94a3b8;">${esc(capDate)}${durS ? ` • ${durS}` : ''}${qs != null ? ` • Q:${qs}` : ''}</span>
                      </div>
                      <div style="font-size:0.73rem;font-weight:700;color:#e2e8f0;word-break:break-all;">${esc(m.filename)}</div>
                      ${qFlags.length ? `<div style="font-size:0.67rem;color:#94a3b8;margin-top:2px;">${esc(qFlags.slice(0, 3).join(' • '))}</div>` : ''}
                    </div>
                    <div class="pk-grade-bar">
                      <button type="button" class="pk-gbtn ${g === 'highlight' ? 'on-hl' : ''}" onclick="PickupHubUI.gradeClip('${esc(s.session_id)}','${esc(m.id)}','highlight')">🔥 Highlight</button>
                      <button type="button" class="pk-gbtn ${g === 'full_game' ? 'on-full' : ''}" onclick="PickupHubUI.gradeClip('${esc(s.session_id)}','${esc(m.id)}','full_game')">🏀 Full</button>
                      <button type="button" class="pk-gbtn ${g === 'blooper' ? 'on-bloop' : ''}" onclick="PickupHubUI.gradeClip('${esc(s.session_id)}','${esc(m.id)}','blooper')">😂 Blooper</button>
                      <button type="button" class="pk-gbtn" onclick="PickupHubUI.gradeClip('${esc(s.session_id)}','${esc(m.id)}','stinker')" title="Hide forever & log in Checked Stinkers Ledger">🗑️ Stinker</button>
                      <button type="button" class="pk-gbtn" onclick="PickupHubUI.gradeClip('${esc(s.session_id)}','${esc(m.id)}','family')" title="Hide non-sports clip & log in ledger">🏠 Family</button>
                    </div>
                  </div>
                `;
              }).join('')}
            </div>
          ` : (allMedia.length ? `<div style="font-size:0.75rem;color:#94a3b8;margin-top:8px;">All ${allMedia.length} clip(s) in this batch are filtered out or marked as checked stinkers/family.</div>` : '')}
        </div>
      `;
    }).join('') : `<div style="padding:18px;text-align:center;color:#94a3b8;font-size:0.82rem;">No pickup runs at this court yet. Use the Google Photos Picker above to import your first run!</div>`;

    // Smart "Who Is This?" Matcher
    const suggestHtml = (state.suggestResults && state.suggestResults.length) ? `
      <div style="margin-top:8px;padding:10px;background:rgba(15,23,42,0.85);border:1px solid rgba(168,85,247,0.35);border-radius:10px;">
        <div style="font-size:0.74rem;font-weight:800;color:#d8b4fe;margin-bottom:6px;">🎯 Top Candidate Matches (Physical + Play Style + Court History)</div>
        ${state.suggestResults.map(m => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(148,163,184,0.12);font-size:0.76rem;">
            <div>
              <b>${esc(m.name)}</b> <span class="pk-badge purple">${m.score}%</span>
              <div style="font-size:0.71rem;color:#94a3b8;">${esc((m.reasons || []).join(' • ') || 'Canonical profile')}</div>
            </div>
            <button type="button" class="pk-btn small" onclick="PickupHubUI.openPlayerModal('${esc(m.key)}')">✏️ Clarify</button>
          </div>
        `).join('')}
      </div>
    ` : '';

    // Players Directory
    const playersHtml = players.length ? players.map(p => {
      const phys = p.physical_attributes || {};
      const style = p.play_style || {};
      const statusBadge = p.name_status === 'confirmed'
        ? '<span class="pk-badge green">Verified Name</span>'
        : p.name_status === 'nickname'
          ? '<span class="pk-badge amber">Nickname</span>'
          : '<span class="pk-badge purple">Needs Name</span>';
      const freqAtCourt = state.activeLocationSlug && p.court_frequency ? p.court_frequency[state.activeLocationSlug] : '';
      const freqBadge = freqAtCourt === 'sometimes'
        ? '<span class="pk-badge amber">✨ Sometimes Here</span>'
        : (freqAtCourt === 'regular' && state.activeLocationSlug ? '<span class="pk-badge green">🌳 Regular</span>' : '');
      const physSummary = [phys.height_build, phys.hair_face, phys.handedness ? `${phys.handedness}-handed` : '', phys.distinguishing_gear].filter(Boolean).join(' • ');
      const styleSummary = [style.archetype, style.shot_profile, style.signature_moves].filter(Boolean).join(' • ');
      const outfitCount = Object.keys(p.outfit_history || {}).length;
      return `
        <div class="pk-player-card">
          <div class="pk-player-top">
            <div>
              <span style="font-weight:800;font-size:0.88rem;color:#f8fafc;">${esc(p.name)}</span>
              ${statusBadge}
              ${freqBadge}
              ${(p.aliases || []).length ? `<span style="font-size:0.7rem;color:#94a3b8;margin-left:4px;">aka ${esc(p.aliases.slice(0, 2).join(', '))}</span>` : ''}
            </div>
            <button type="button" class="pk-btn small" onclick="PickupHubUI.openPlayerModal('${esc(p.key || p.name)}')">✏️ Explain / Edit</button>
          </div>
          ${physSummary ? `<div class="pk-trait-row">🧬 <b>Physical:</b> ${esc(physSummary)}</div>` : ''}
          ${styleSummary ? `<div class="pk-trait-row">🏀 <b>Style:</b> ${esc(styleSummary)}</div>` : ''}
          ${(!physSummary && !styleSummary && p.permanent_traits) ? `<div class="pk-trait-row">📝 ${esc(p.permanent_traits)}</div>` : ''}
          <div style="font-size:0.7rem;color:#94a3b8;margin-top:6px;display:flex;gap:8px;flex-wrap:wrap;">
            <span>📍 ${(p.home_locations || []).map(l => esc(l)).join(', ') || 'Unassigned court'}</span>
            <span>👕 ${outfitCount} logged run(s)</span>
          </div>
        </div>
      `;
    }).join('') : `<div style="padding:14px;text-align:center;color:#94a3b8;font-size:0.8rem;">No players match this filter yet. Click "+ Add / Explain Player" to start building this court's roster!</div>`;

    // High-Recall Smart Triage Queue Panel (Basketball + Ultimate Frisbee)
    const pendingTriage = (state.triageItems || []).filter(t => (t.status || 'pending') === 'pending');
    const visibleTriage = state.showUnlikelyTriage
      ? pendingTriage
      : pendingTriage.filter(t => t.bucket !== 'unlikely');
    const unlikelyCount = pendingTriage.filter(t => t.bucket === 'unlikely').length;

    const triagePanelHtml = `
      <div class="pk-panel" style="border-color:rgba(168,85,247,0.35);">
        <h3>
          <span>🎯 High-Recall Sports Triage Queue (🏀 Bball &amp; 🥏 Ultimate)</span>
          <span class="pk-badge purple">${pendingTriage.length} pending</span>
        </h3>
        <p class="pk-sub">Ranks clips by GPS geofence (5 main courts/fields + custom), length, thumbnail visuals &amp; audio. Tuned for <b>high recall</b> so no game is ever missed—even at new locations.</p>
        ${visibleTriage.length ? visibleTriage.slice(0, 30).map(t => {
          const bBadge = t.bucket === 'definite' ? '<span class="pk-badge green">🔥 Definite</span>'
            : t.bucket === 'likely' ? '<span class="pk-badge">👀 Likely</span>'
              : t.bucket === 'borderline' ? '<span class="pk-badge amber">🟡 Safety Net</span>'
                : '<span class="pk-badge" style="opacity:0.6;">🏠 Likely Family</span>';
          const durTxt = t.duration_sec ? `${Math.floor(t.duration_sec / 60)}m${String(Math.round(t.duration_sec % 60)).padStart(2, '0')}s` : '';
          return `
            <div class="pk-session-card" style="padding:10px 12px;">
              <div class="pk-session-head">
                <div style="flex:1;min-width:200px;">
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:4px;">
                    ${bBadge}
                    <span class="pk-badge green">🏀 ${t.p_basketball || 0}%</span>
                    <span class="pk-badge purple">🥏 ${t.p_frisbee || 0}%</span>
                    ${durTxt ? `<span style="font-size:0.72rem;color:#cbd5e1;">⏱️ ${durTxt}</span>` : ''}
                  </div>
                  <div style="font-weight:800;font-size:0.84rem;color:#f8fafc;">${esc(t.filename || t.title || t.item_id)}</div>
                  <div style="font-size:0.72rem;color:#94a3b8;margin-top:3px;">${esc((t.reasons || []).join(' • '))}</div>
                  ${t.new_location_candidate ? `<div style="font-size:0.71rem;color:#fde68a;margin-top:3px;">📍 Unmapped GPS (${t.lat?.toFixed(4)}, ${t.lon?.toFixed(4)}) — confirming can save this as a new court/field!</div>` : ''}
                </div>
                <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;">
                  <button type="button" class="pk-btn green small" onclick="PickupHubUI.resolveTriage('${esc(t.item_id)}', 'confirm_basketball', '${esc(t.matched_location_slug || '')}', ${t.new_location_candidate ? 'true' : 'false'})">🏀 Bball</button>
                  <button type="button" class="pk-btn primary small" onclick="PickupHubUI.resolveTriage('${esc(t.item_id)}', 'confirm_frisbee', '${esc(t.matched_location_slug || '')}', ${t.new_location_candidate ? 'true' : 'false'})">🥏 Frisbee</button>
                  <button type="button" class="pk-btn small" onclick="PickupHubUI.resolveTriage('${esc(t.item_id)}', 'skip_family', '', false)">🏠 Family</button>
                </div>
              </div>
            </div>
          `;
        }).join('') : `<div style="font-size:0.78rem;color:#94a3b8;padding:8px 0;">Queue is clear! Import a mixed batch from <b>Google Photos Picker → Auto-Triage Queue</b>, or run <code>py scan_media_triage.py &lt;takeout_folder&gt; --push ${esc(window.location.origin)}</code> to bulk-scan years of Google Photos exports with full GPS lat/lons.</div>`}
        ${unlikelyCount ? `<button type="button" class="pk-btn small" style="margin-top:6px;" onclick="PickupHubUI.toggleUnlikelyTriage()">${state.showUnlikelyTriage ? 'Hide' : 'Show'} ${unlikelyCount} Low-Probability / Family item(s)</button>` : ''}
      </div>
    `;

    // 10-Year Decade Coverage & Missing-Footage Analyzer Panel
    const dec = state.decadeAudit;
    let decadePanelHtml = '';
    if (dec && dec.yearly_summary) {
      const t = dec.totals || {};
      const mLabels = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];
      const heatmapRows = dec.yearly_summary.map(ys => {
        const cells = (ys.months || []).map(m => {
          let bg = 'rgba(15,23,42,0.85)';
          let fg = '#475569';
          if (m.total > 0) {
            if (m.frisbee > 0 && (m.bball + m.league) > 0) {
              bg = 'rgba(245,158,11,0.38)';
              fg = '#fde68a';
            } else if (m.frisbee > 0) {
              bg = 'rgba(168,85,247,0.38)';
              fg = '#e9d5ff';
            } else {
              bg = m.total >= 3 ? 'rgba(34,197,94,0.45)' : 'rgba(34,197,94,0.24)';
              fg = '#bbf7d0';
            }
          }
          const tip = `${ys.year}-${String(m.month).padStart(2, '0')}: ${m.bball} pickup bball, ${m.league} league, ${m.frisbee} frisbee (${m.stinkers} stinker checked)`;
          return `<td title="${esc(tip)}" style="background:${bg};color:${fg};" class="pk-hm-cell">${m.total || '·'}</td>`;
        }).join('');
        return `<tr><td style="font-weight:800;color:#e2e8f0;text-align:left;">${ys.year}</td>${cells}<td style="font-weight:800;color:${ys.total_sports ? '#86efac' : '#f87171'};">${ys.total_sports}</td></tr>`;
      }).join('');

      const gapsHtml = (dec.missing_gaps || []).slice(0, 10).map(g => `
        <div style="padding:8px 10px;margin-bottom:6px;background:rgba(30,41,59,0.7);border-left:3px solid ${g.severity === 'high' ? '#f87171' : '#fbbf24'};border-radius:8px;font-size:0.75rem;">
          <div style="font-weight:800;color:#f8fafc;">${g.severity === 'high' ? '🚨' : '⚠️'} ${esc(g.title)}</div>
          <div style="color:#94a3b8;margin:2px 0 5px;">${esc(g.detail)}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${(g.search_queries || []).map(sq => `<button type="button" class="pk-gbtn" onclick="PickupHubUI.copyLink('${esc(sq)}')" title="Copy Google Photos search query">📋 Search: "${esc(sq)}"</button>`).join('')}
          </div>
        </div>
      `).join('');

      decadePanelHtml = `
        <div class="pk-panel" style="border-color:rgba(56,189,248,0.35);margin-bottom:16px;">
          <h3>
            <span>📅 10-Year Sports Archive Audit (${t.start_year || 2016}–${t.end_year || 2026})</span>
            <button type="button" class="pk-btn small" onclick="PickupHubUI.toggleDecadePanel()">${state.showDecadePanel ? '▾ Collapse' : '▸ Expand Gap Heatmap'}</button>
          </h3>
          ${state.showDecadePanel ? `
            <p class="pk-sub">Fuses your Google Photos imports, YouTube archives, Campbell United league catalog, and Checked Stinkers Ledger to show exactly which years &amp; courts you are missing.</p>
            <div class="pk-kpi-row">
              <div class="pk-kpi"><div class="pk-kpi-num" style="color:#fde68a;">${t.total_highlights || 0}</div><div class="pk-kpi-lbl">🔥 Highlights</div></div>
              <div class="pk-kpi"><div class="pk-kpi-num" style="color:#86efac;">${t.total_full_games || 0}</div><div class="pk-kpi-lbl">🏀 Full Runs</div></div>
              <div class="pk-kpi"><div class="pk-kpi-num" style="color:#d8b4fe;">${t.total_bloopers || 0}</div><div class="pk-kpi-lbl">😂 Bloopers</div></div>
              <div class="pk-kpi"><div class="pk-kpi-num" style="color:#93c5fd;">${t.total_league_games || 0}</div><div class="pk-kpi-lbl">🏆 League Games</div></div>
              <div class="pk-kpi"><div class="pk-kpi-num" style="color:#94a3b8;">${t.total_stinkers_checked || 0}</div><div class="pk-kpi-lbl">🗄️ Stinkers Checked</div></div>
            </div>
            <div class="pk-heatmap-wrap">
              <table class="pk-heatmap-tbl">
                <thead><tr><th style="text-align:left;">Year</th>${mLabels.map(ml => `<th>${ml}</th>`).join('')}<th>Total</th></tr></thead>
                <tbody>${heatmapRows}</tbody>
              </table>
            </div>
            ${gapsHtml ? `<div style="margin-top:10px;"><div style="font-size:0.78rem;font-weight:800;color:#fca5a5;margin-bottom:6px;">🔎 Where You're Probably Missing Footage (Click to Copy Google Photos Search):</div>${gapsHtml}</div>` : ''}
          ` : ''}
        </div>
      `;
    }

    // Collapsed Checked Stinkers & Family Audit Ledger Drawer
    const stinkersLedgerEntries = (state.checkedLedger.entries || []).filter(e => e.grade === 'stinker' || e.grade === 'family');
    const stinkersDrawerHtml = state.showStinkersDrawer ? `
      <div class="pk-panel" style="border-color:rgba(148,163,184,0.35);">
        <h3>
          <span>🗄️ Checked Stinkers &amp; Non-Sports Audit Log (${stinkersLedgerEntries.length})</span>
          <button type="button" class="pk-btn small" onclick="PickupHubUI.toggleStinkersDrawer()">✕ Close</button>
        </h3>
        <p class="pk-sub">These clips are permanently recorded as checked, hidden from your film feeds, and auto-skipped if selected again.</p>
        <div style="max-height:260px;overflow-y:auto;">
          ${stinkersLedgerEntries.length ? stinkersLedgerEntries.map(e => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border-bottom:1px solid rgba(148,163,184,0.12);font-size:0.75rem;">
              <div>
                <b>${esc(e.filename || e.clip_key)}</b> <span class="pk-badge">${esc(e.grade)}</span>
                <div style="font-size:0.69rem;color:#94a3b8;">${esc((e.create_time || '').slice(0, 10))} • ${esc(e.location_slug || 'unassigned')} • Checked ${esc((e.checked_at || '').slice(0, 10))}</div>
              </div>
              <button type="button" class="pk-btn small" onclick="PickupHubUI.restoreCheckedClip('${esc(e.session_id || '')}','${esc(e.clip_id || '')}','${esc(e.gphotos_id || '')}','${esc(e.filename || '')}','${esc(e.create_time || '')}')">↩️ Restore</button>
            </div>
          `).join('') : '<div style="font-size:0.76rem;color:#94a3b8;">No checked stinkers logged yet.</div>'}
        </div>
      </div>
    ` : '';

    mount.innerHTML = `
      <div class="pk-wrap">
        <div class="pk-hero">
          <div>
            <h2>${activeLoc ? `${esc(activeLoc.emoji || '🏀')} ${esc(activeLoc.name)}` : '🌳 Casual Basketball &amp; Ultimate Frisbee Hub'}</h2>
            <p>${activeLoc
              ? esc(activeLoc.description || `${activeLoc.court_type || 'Pickup'} • ${activeLoc.city || ''}`)
              : 'All your casual Basketball courts & Ultimate Frisbee fields in one place — with Google Photos Picker imports, Highlight/Blooper/Stinker grading, 10-year gap tracking, and a shared player identity graph.'}</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="pk-btn green" onclick="PickupHubUI.toggleAddLocation(true)">➕ Add Court / Field</button>
            <button type="button" class="pk-btn primary" onclick="PickupHubUI.openPlayerModal('')">🧠 Explain / Add Player</button>
            <button type="button" class="pk-btn" onclick="PickupHubUI.copyLink('${esc(shareUrl)}')">🔗 Copy Sub-Page Link</button>
          </div>
        </div>

        ${sportFilterHtml}
        <div class="pk-loc-strip">${locCardsHtml}</div>
        ${addLocationHtml}
        ${decadePanelHtml}

        <div class="pk-grid-2">
          <div>
            ${gphotosPanelHtml}
            ${triagePanelHtml}
            <div class="pk-panel">
              <h3><span>🎬 Pickup Runs ${activeLoc ? `at ${esc(activeLoc.short_name)}` : '(All Courts)'}</span><span class="pk-badge">${sessions.length}</span></h3>
              <p class="pk-sub">Grade clips as Highlights, Full Runs, Bloopers, or Stinkers (stinkers stay hidden &amp; logged so you never re-check them).</p>
              ${clipFilterBarHtml}
              ${stinkersDrawerHtml}
              ${sessionsHtml}
            </div>
          </div>

          <div>
            <div class="pk-panel">
              <h3>
                <span>🧠 Progressive Player Identity &amp; Style Graph</span>
                <button type="button" class="pk-btn small primary" onclick="PickupHubUI.openPlayerModal('')">+ New</button>
              </h3>
              <p class="pk-sub">Explain who a player is over time—even before you know their real name—using physical traits, gear, and play style. Every update feeds <code>training_corrections.jsonl</code>.</p>

              <div style="margin-bottom:10px;">
                <label class="pk-label">🔍 "Who Is This?" Quick Matcher (type traits, shoes, or play style)</label>
                <div style="display:flex;gap:6px;">
                  <input class="pk-input" id="pkWhoIsThisInput" placeholder="e.g. tall lean teal shoes wing 3pt, or glasses baseline..." onkeydown="if(event.key==='Enter') PickupHubUI.runWhoIsThis()" />
                  <button type="button" class="pk-btn amber small" onclick="PickupHubUI.runWhoIsThis()">Match</button>
                </div>
                ${suggestHtml}
              </div>

              <div style="display:flex;gap:6px;margin-bottom:10px;align-items:center;flex-wrap:wrap;">
                ${activeLoc ? `
                  <button type="button" class="pk-btn small ${state.playerScope === 'location' ? 'primary' : ''}" onclick="PickupHubUI.setPlayerScope('location')">This Court</button>
                  <button type="button" class="pk-btn small ${state.playerScope === 'all' ? 'primary' : ''}" onclick="PickupHubUI.setPlayerScope('all')">All Courts (${state.players.length})</button>
                ` : ''}
                <input class="pk-input" style="flex:1;min-width:140px;" placeholder="Filter roster..." value="${esc(state.playerSearch)}" oninput="PickupHubUI.setPlayerSearch(this.value)" />
              </div>

              <div style="max-height:680px;overflow-y:auto;padding-right:4px;">${playersHtml}</div>
            </div>
          </div>
        </div>
      </div>
      ${renderPlayerModal()}
    `;
  }

  function renderPlayerModal() {
    if (state.editingPlayer === null) return '';
    const p = state.editingPlayer;
    const isNew = !p._existingKey;
    const phys = p.physical_attributes || {};
    const style = p.play_style || {};
    const mergeCandidates = state.players.filter(x => (x.key || x.name) !== p._existingKey);

    return `
      <div class="pk-modal-backdrop" onclick="if(event.target===this) PickupHubUI.closePlayerModal()">
        <div class="pk-modal">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;font-size:1.08rem;">${isNew ? '🧠 Add / Explain New Pickup Player' : `✏️ Clarify Player: ${esc(p.name)}`}</h3>
            <button type="button" class="pk-btn small" onclick="PickupHubUI.closePlayerModal()">✕</button>
          </div>

          <div class="pk-form-grid">
            <div>
              <label class="pk-label">Name or Temporary Nickname *</label>
              <input class="pk-input" id="pkEdName" value="${esc(p.name || '')}" placeholder="e.g. Kenny or 'Tall Lefty w/ Knee Brace'" />
            </div>
            <div>
              <label class="pk-label">Name Clarity Status</label>
              <select class="pk-select" id="pkEdStatus">
                <option value="confirmed" ${p.name_status === 'confirmed' ? 'selected' : ''}>✅ Confirmed Real Name</option>
                <option value="nickname" ${p.name_status === 'nickname' ? 'selected' : ''}>🏷️ Temporary Nickname</option>
                <option value="unknown" ${p.name_status === 'unknown' ? 'selected' : ''}>❓ Unknown (Track by Traits)</option>
              </select>
            </div>
          </div>

          <div style="margin-bottom:10px;">
            <label class="pk-label">Aliases / Past Labels (comma-separated)</label>
            <input class="pk-input" id="pkEdAliases" value="${esc((p.aliases || []).join(', '))}" placeholder="e.g. Grey Hoodie Guy, Teal Shoes" />
          </div>

          <div style="margin-bottom:12px;">
            <label class="pk-label">Courts Where They Play</label>
            <div style="display:flex;flex-wrap:wrap;gap:8px;">
              ${state.locations.map(l => {
                const checked = (p.home_locations || []).includes(l.slug) || (isNew && l.slug === state.activeLocationSlug);
                return `<label style="font-size:0.78rem;display:flex;align-items:center;gap:4px;background:#1e293b;padding:4px 9px;border-radius:8px;cursor:pointer;">
                  <input type="checkbox" class="pkEdLocCheck" value="${esc(l.slug)}" ${checked ? 'checked' : ''} /> ${esc(l.emoji || '🏀')} ${esc(l.short_name)}
                </label>`;
              }).join('')}
            </div>
          </div>

          <div style="font-size:0.8rem;font-weight:800;color:#93c5fd;margin:10px 0 6px;">🧬 Physical Attributes (Outfit-Invariant)</div>
          <div class="pk-form-grid">
            <div><label class="pk-label">Height &amp; Build</label><input class="pk-input" id="pkEdHeight" value="${esc(phys.height_build || '')}" placeholder="e.g. 6'2 lean wing, stocky guard" /></div>
            <div><label class="pk-label">Hair / Facial Hair / Face</label><input class="pk-input" id="pkEdHair" value="${esc(phys.hair_face || '')}" placeholder="e.g. curly brown hair, bald + beard" /></div>
            <div><label class="pk-label">Distinguishing Gear / Shoes</label><input class="pk-input" id="pkEdGear" value="${esc(phys.distinguishing_gear || '')}" placeholder="e.g. glasses, teal shoes, left knee sleeve" /></div>
            <div>
              <label class="pk-label">Handedness</label>
              <select class="pk-select" id="pkEdHand">
                <option value="" ${!phys.handedness ? 'selected' : ''}>Unknown</option>
                <option value="right" ${phys.handedness === 'right' ? 'selected' : ''}>Right-handed</option>
                <option value="left" ${phys.handedness === 'left' ? 'selected' : ''}>Left-handed</option>
                <option value="ambidextrous" ${phys.handedness === 'ambidextrous' ? 'selected' : ''}>Ambidextrous</option>
              </select>
            </div>
          </div>

          <div style="font-size:0.8rem;font-weight:800;color:#86efac;margin:10px 0 6px;">🏀 Play-Style Fingerprint</div>
          <div class="pk-form-grid">
            <div><label class="pk-label">Archetype / Role</label><input class="pk-input" id="pkEdArchetype" value="${esc(style.archetype || '')}" placeholder="e.g. Wing Sharpshooter, Rim Runner, Floor General" /></div>
            <div><label class="pk-label">Shot Profile &amp; Release</label><input class="pk-input" id="pkEdShot" value="${esc(style.shot_profile || '')}" placeholder="e.g. high-arc corner 3s, mid-range pull-up" /></div>
            <div><label class="pk-label">Signature Moves / Tendencies</label><input class="pk-input" id="pkEdSig" value="${esc(style.signature_moves || '')}" placeholder="e.g. always drives left, reverse layups, transition pull-ups" /></div>
            <div><label class="pk-label">Defense / Motor Notes</label><input class="pk-input" id="pkEdDef" value="${esc(style.defense_notes || '')}" placeholder="e.g. weak-side shot blocker, active hands" /></div>
          </div>

          <div style="font-size:0.8rem;font-weight:800;color:#fde68a;margin:10px 0 6px;">📝 New Clarification Note / Today's Outfit (Logs to Training Data)</div>
          <div class="pk-form-grid">
            <div><label class="pk-label">Outfit Worn in Run (optional)</label><input class="pk-input" id="pkEdOutfit" placeholder="e.g. Navy Warriors Tee / Grey Shorts" /></div>
            <div><label class="pk-label">Session ID (optional)</label><input class="pk-input" id="pkEdSessionId" value="${esc((getFilteredSessions()[0] || {}).session_id || '')}" placeholder="e.g. 2026-10-31" /></div>
          </div>
          <div style="margin-bottom:12px;">
            <label class="pk-label">Explanation / Note (how to recognize this player over time)</label>
            <textarea class="pk-textarea" id="pkEdNote" placeholder="e.g. Same guy from CCC Friday runs—switches shirts often, look for his quick left-to-right crossover and white high-tops."></textarea>
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <button type="button" class="pk-btn green" onclick="PickupHubUI.savePlayerModal()">💾 Save Player Clarification</button>
            ${!isNew && mergeCandidates.length ? `
              <div style="display:flex;gap:6px;align-items:center;">
                <select class="pk-select" id="pkMergeTarget" style="width:auto;max-width:210px;">
                  <option value="">🔀 Merge this profile into...</option>
                  ${mergeCandidates.map(c => `<option value="${esc(c.key || c.name)}">${esc(c.name)}</option>`).join('')}
                </select>
                <button type="button" class="pk-btn amber small" onclick="PickupHubUI.mergeCurrentPlayer()">Merge</button>
              </div>
            ` : ''}
          </div>
        </div>
      </div>
    `;
  }

  // ── Public API ──
  window.PickupHubUI = {
    async open(locationSlug) {
      if (typeof locationSlug === 'string') {
        state.activeLocationSlug = locationSlug;
      }
      await loadHubData();
      render();
    },

    selectLocation(slug) {
      state.activeLocationSlug = slug || '';
      state.suggestResults = null;
      syncLocationUrl(state.activeLocationSlug);
      render();
    },

    setSportFilter(sport) {
      state.activeSportFilter = sport || 'all';
      render();
    },

    toggleUnlikelyTriage() {
      state.showUnlikelyTriage = !state.showUnlikelyTriage;
      render();
    },

    setClipGradeFilter(filterVal) {
      state.clipGradeFilter = filterVal || 'active';
      render();
    },

    toggleStinkersDrawer() {
      state.showStinkersDrawer = !state.showStinkersDrawer;
      render();
    },

    toggleDecadePanel() {
      state.showDecadePanel = !state.showDecadePanel;
      render();
    },

    async gradeClip(sessionId, clipId, grade) {
      let note = '';
      if (grade === 'blooper') {
        const entered = prompt('Optional blooper note (or leave blank):', '');
        if (entered === null) return;
        note = entered.trim();
      }
      try {
        await apiJson('/api/pickup/clips/grade', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: sessionId, clip_id: clipId, grade, note }),
        });
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    async restoreCheckedClip(sessionId, clipId, gphotosId, filename, createTime) {
      try {
        await apiJson('/api/pickup/clips/grade', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            session_id: sessionId,
            clip_id: clipId,
            gphotos_id: gphotosId,
            filename,
            create_time: createTime,
            grade: 'unreviewed',
          }),
        });
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    async resolveTriage(itemId, decision, defaultLocSlug, isNewLocCandidate) {
      let newLocName = '';
      if (isNewLocCandidate && decision !== 'skip_family') {
        const entered = prompt('This video has a new GPS location! Enter a court/field name to save this GPS for future auto-detection (or leave blank to use default):', '');
        if (entered === null) return;
        newLocName = entered.trim();
      }
      try {
        await apiJson('/api/pickup/triage/resolve', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            item_id: itemId,
            decision,
            location_slug: defaultLocSlug || state.activeLocationSlug || '',
            new_location_name: newLocName,
          }),
        });
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    toggleAddLocation(show) {
      state.showAddLocationForm = Boolean(show);
      render();
    },

    async saveNewLocation() {
      const name = (document.getElementById('pkNewLocName') || {}).value || '';
      if (!name.trim()) return alert('Please enter a court or field name.');
      const sport = (document.getElementById('pkNewLocSport') || {}).value || 'basketball';
      const latRaw = ((document.getElementById('pkNewLocLat') || {}).value || '').trim();
      const lonRaw = ((document.getElementById('pkNewLocLon') || {}).value || '').trim();
      try {
        const res = await apiJson('/api/pickup/locations', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: name.trim(),
            sport,
            court_type: (document.getElementById('pkNewLocType') || {}).value || '',
            city: (document.getElementById('pkNewLocCity') || {}).value || '',
            emoji: sport === 'frisbee' ? '🥏' : '🏀',
            lat: latRaw ? Number(latRaw) : null,
            lon: lonRaw ? Number(lonRaw) : null,
            description: (document.getElementById('pkNewLocDesc') || {}).value || '',
          }),
        });
        state.showAddLocationForm = false;
        state.activeLocationSlug = res.location.slug;
        syncLocationUrl(state.activeLocationSlug);
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    toggleGphotosSetup(show) {
      state.showGphotosSetup = Boolean(show);
      render();
    },

    async saveGphotosConfig() {
      const cid = ((document.getElementById('pkGpClientId') || {}).value || '').trim();
      const csec = ((document.getElementById('pkGpClientSecret') || {}).value || '').trim();
      if (!cid || !csec) return alert('Enter both Client ID and Client Secret.');
      try {
        await apiJson('/api/gphotos/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ client_id: cid, client_secret: csec }),
        });
        state.showGphotosSetup = false;
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    connectGphotos() {
      const loc = encodeURIComponent(state.activeLocationSlug || 'campbell-park');
      window.location.href = `/api/gphotos/auth/start?location=${loc}`;
    },

    async launchPicker() {
      try {
        const res = await apiJson('/api/gphotos/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        state.activePickerSession = res.session;
        state.pickerSelectedItems = [];
        render();
        if (res.session && res.session.pickerUri) {
          window.open(res.session.pickerUri, '_blank', 'noopener');
        }
        if (state.pickerPollTimer) clearInterval(state.pickerPollTimer);
        state.pickerPollTimer = setInterval(async () => {
          if (!state.activePickerSession || !state.activePickerSession.id) return;
          try {
            const poll = await apiJson(`/api/gphotos/sessions/${encodeURIComponent(state.activePickerSession.id)}`);
            if (poll.media_items_set) {
              clearInterval(state.pickerPollTimer);
              state.pickerPollTimer = null;
              state.pickerSelectedItems = poll.items || [];
              render();
            }
          } catch (_) {}
        }, 3000);
      } catch (err) {
        alert(err.message);
      }
    },

    async importSelectedGphotos() {
      if (!state.pickerSelectedItems.length) return;
      const title = ((document.getElementById('pkImportTitle') || {}).value || '').trim();
      const date = ((document.getElementById('pkImportDate') || {}).value || '').trim();
      const loc = ((document.getElementById('pkImportLoc') || {}).value || state.activeLocationSlug || 'campbell-park').trim();
      try {
        const res = await apiJson('/api/gphotos/import', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            location_slug: loc,
            session_title: title,
            session_date: date,
            items: state.pickerSelectedItems,
          }),
        });
        state.activeImportJob = res.job;
        state.pickerSelectedItems = [];
        state.activePickerSession = null;
        render();

        if (state.importPollTimer) clearInterval(state.importPollTimer);
        state.importPollTimer = setInterval(async () => {
          if (!state.activeImportJob || !state.activeImportJob.job_id) return;
          try {
            const st = await apiJson(`/api/gphotos/import/${encodeURIComponent(state.activeImportJob.job_id)}`);
            state.activeImportJob = st.job;
            if (st.job.status !== 'downloading') {
              clearInterval(state.importPollTimer);
              state.importPollTimer = null;
              await loadHubData();
            }
            render();
          } catch (_) {}
        }, 2000);
      } catch (err) {
        alert(err.message);
      }
    },

    async reconcileMedia() {
      state.reconcileMessage = 'Scanning GCS storage for orphaned clips & launching quality scorer...';
      render();
      try {
        const res = await apiJson('/api/pickup/reconcile_media', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ deep_score: true }),
        });
        state.reconcileState = res.state || null;
        if (res.deep_scoring_started) {
          state.reconcileMessage = `Recovered ${res.recovered_clips || 0} new clip(s) across ${ (res.recovered_sessions || []).length } batch(es). Scoring ${res.total_to_score || 0} clip(s) in background...`;
        } else {
          state.reconcileMessage = `Storage scan complete (${res.recovered_clips || 0} newly indexed clip(s); ${res.total_to_score || 0} awaiting scoring).`;
        }
        await loadHubData();
        render();
      } catch (err) {
        state.reconcileMessage = `Scan failed: ${err.message}`;
        render();
      }
    },

    setPlayerScope(scope) {
      state.playerScope = scope;
      render();
    },

    setPlayerSearch(val) {
      state.playerSearch = val || '';
      render();
    },

    async runWhoIsThis() {
      const q = ((document.getElementById('pkWhoIsThisInput') || {}).value || '').trim();
      if (!q) {
        state.suggestResults = null;
        render();
        return;
      }
      try {
        const res = await apiJson(`/api/pickup/players/suggest?q=${encodeURIComponent(q)}&location=${encodeURIComponent(state.activeLocationSlug || '')}`);
        state.suggestResults = res.matches || [];
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    openPlayerModal(playerKey) {
      if (!playerKey) {
        state.editingPlayer = {
          _existingKey: '',
          name: '',
          name_status: 'confirmed',
          aliases: [],
          home_locations: state.activeLocationSlug ? [state.activeLocationSlug] : [],
          physical_attributes: {},
          play_style: {},
        };
      } else {
        const found = state.players.find(p => (p.key || p.name) === playerKey);
        state.editingPlayer = found ? Object.assign({ _existingKey: found.key || found.name }, JSON.parse(JSON.stringify(found))) : { _existingKey: '', name: playerKey, physical_attributes: {}, play_style: {} };
      }
      render();
    },

    closePlayerModal() {
      state.editingPlayer = null;
      render();
    },

    async savePlayerModal() {
      const p = state.editingPlayer;
      if (!p) return;
      const name = ((document.getElementById('pkEdName') || {}).value || '').trim();
      if (!name) return alert('Please enter a name or temporary nickname.');
      const homeLocs = Array.from(document.querySelectorAll('.pkEdLocCheck:checked')).map(el => el.value);
      const payload = {
        original_key: p._existingKey || '',
        name,
        name_status: (document.getElementById('pkEdStatus') || {}).value || 'confirmed',
        aliases: ((document.getElementById('pkEdAliases') || {}).value || '').trim(),
        home_locations: homeLocs,
        location_slug: state.activeLocationSlug || homeLocs[0] || '',
        physical_attributes: {
          height_build: ((document.getElementById('pkEdHeight') || {}).value || '').trim(),
          hair_face: ((document.getElementById('pkEdHair') || {}).value || '').trim(),
          distinguishing_gear: ((document.getElementById('pkEdGear') || {}).value || '').trim(),
          handedness: ((document.getElementById('pkEdHand') || {}).value || '').trim(),
        },
        play_style: {
          archetype: ((document.getElementById('pkEdArchetype') || {}).value || '').trim(),
          shot_profile: ((document.getElementById('pkEdShot') || {}).value || '').trim(),
          signature_moves: ((document.getElementById('pkEdSig') || {}).value || '').trim(),
          defense_notes: ((document.getElementById('pkEdDef') || {}).value || '').trim(),
        },
        outfit: ((document.getElementById('pkEdOutfit') || {}).value || '').trim(),
        session_id: ((document.getElementById('pkEdSessionId') || {}).value || '').trim(),
        clarification_note: ((document.getElementById('pkEdNote') || {}).value || '').trim(),
      };
      try {
        await apiJson('/api/pickup/players', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        state.editingPlayer = null;
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    async mergeCurrentPlayer() {
      const p = state.editingPlayer;
      const target = ((document.getElementById('pkMergeTarget') || {}).value || '').trim();
      if (!p || !p._existingKey || !target) return alert('Select a target player to merge into.');
      if (!confirm(`Merge "${p.name}" into "${target}"? All aliases, courts, outfits, and notes will be combined.`)) return;
      try {
        await apiJson('/api/pickup/players/merge', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source_key: p._existingKey, target_key: target }),
        });
        state.editingPlayer = null;
        await loadHubData();
        render();
      } catch (err) {
        alert(err.message);
      }
    },

    openInFilmRoom(slug) {
      if (typeof window.switchGameSession === 'function') {
        window.switchPrimaryCuTab('film_room', true);
        window.switchGameSession(slug);
      } else {
        window.location.href = `/?game=${encodeURIComponent(slug)}`;
      }
    },

    copyLink(val) {
      const msg = String(val || '').startsWith('http') ? 'Copied court sub-page link!\n' : 'Copied Google Photos search query:\n';
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(val).then(() => alert(msg + val)).catch(() => prompt('Copy:', val));
      } else {
        prompt('Copy:', val);
      }
    },
  };
})();

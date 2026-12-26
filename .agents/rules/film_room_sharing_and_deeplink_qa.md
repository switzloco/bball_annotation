# Film Room Deep-Linking, Media Tiers & Social Sharing QA Rules

## Why This Rule Exists
Teammate & WhatsApp field-testing (`?game=2026-09-27_CU_vs_LattoTalent&play=3438`) exposed classic "works on a warm dev tab, fails 50% of the time for teammates on cold load" bugs:
1. Flashing a default pickup session's plays while `majestic_games_bundle.json` downloaded (*"I think it pulled up something else at first"*).
2. Booting a YouTube embed at `tipoff_sec` and firing a blind `setTimeout(..., 300)` `seekTo(playSec)` that raced YouTube's cross-origin `iframe_api` `onReady` (*"I don't think it cuts straight to the highlight... I tested 2x, once worked"*).
3. Assuming every game has a GCS `.mp4` (`/api/clip` `net::ERR_FAILED`), defaulting unmatched event types (`TOV`) to `missed_shot` or `"Highlight"`, static outdoor `og:image` previews, and `wa.me` 4-byte UTF-8 emoji corruption (``).

---

## Mandatory Engineering & QA Rules

### 1. Cold-Load Deep-Link Determinism (Zero `setTimeout` Seek Races)
- **Never** initialize `<iframe id="ytEmbedIframe">` or `<video id="bballVideo">` at `tipoff_sec` when the URL contains `?play=<sec>` (or `?t=<sec>`) and then try to `seekTo` inside a fixed `setTimeout(..., 300)`.
- Always pass `initialPlaySec` directly into `switchGameSession(sessionId, skipUrlSync, initialPlaySec)` (`resolveInitialPlayTarget`) so:
  - **YouTube games** boot the iframe `src` directly with `&start=<targetSec>&autoplay=1` on the correct `yt_parts` / `P2` segment from frame zero.
  - **Direct MP4 games** set `pendingSeekTarget = targetSec` and `#t=<targetSec>` *before* `loadedmetadata` / `canplay` `cueToTipoff` handlers can fire.
- **Always queue YouTube seeks until `onReady` (`ytPlayerReady === true`)**:
  - Maintain `pendingYtSeek = { sec, autoplay }` and flush it inside `YT.Player` `events.onReady`.
  - Maintain `pendingYtVerifySec` and check `ytPlayer.getCurrentTime()` once on first `YT.PlayerState.PLAYING` (`ev.data === 1`); if `|cur - target| > 6s` (e.g., logged-in YouTube watch-history resume override), force `ytPlayer.seekTo(target, true)`.

### 2. Zero Wrong-Session Flash During Async Boot
- Initialize `BASE_PLAYS = []` on page load — never preload another game's play array (`PICKUP_BASE_PLAYS`) into global state before `handleUrlDeepLinks()` resolves `?game=`.
- Render an explicit loading state (`⏳ Loading synced game film & play-by-play...`) and fetch `/api/feedback` (`loadFeedbackFromServer(true)`) concurrently with `ensureMajesticBundleLoaded()` (`majestic_games_bundle.json`) so stale UI never renders before the requested game loads.

### 3. Explicit 3-Tier Media Capability Handling (`Direct MP4` vs. `YouTube-Only` vs. `Paper`)
Every Film Room session belongs to one of three media tiers:
1. **Direct GCS/Local MP4** (`has_video: true` or `isSessionDirectMp4Available(id)`): Supports HTML5 `<video>`, server `/api/clip` MP4 slicing (`/mnt/gcs/majestic/<slug>.mp4`), and exact `ffmpeg` frame extraction in `/api/og-thumb`.
2. **YouTube-Synced Film** (`has_youtube: true, has_video: false`): Plays via synced YouTube IFrame API (`yt_id` / `yt_part2_id` / `yt_parts`). Must render `📺 YT Clip ↗` timestamp deep-links instead of `/api/clip` MP4 downloads (never run live `yt-dlp` inside Cloud Run request handlers), and fetch/cache `1280x720` `i.ytimg.com` thumbnails in `/api/og-thumb`.
3. **Historical Paper Scorebook** (`!has_video && !has_youtube`): Hides video player chrome cleanly (`setFilmPlaybackSurface('paper')`).

### 4. Exhaustive Event Taxonomy & Turnover Lead-Time Parity (`tovLeadSec`)
- Never end a basketball event-type `if / else if` chain (`MADE`, `3PT`, `DEF`, `CHG`, `FT`, `PUTBACK`, `REB`, `TOV`, `FOUL`, `AST`, `MISS`) with `'missed_shot'` or `'Highlight'` as the fallback `else` — use neutral `'play'` / `'Film Clip'`.
- Plain `REB` events without `MAKE` or explicit `"putback"` / `"tip-in"` text must be tagged `REB_NOTE`, never `PUTBACK`.
- **Turnover Lead-Time Convention**: In `index.html`, turnovers set `p.s = p.videoS = Math.max(0, rawSec - 6)` (`tovLeadSec`) while `p.splashS = rawSec` so clips/seeks include the pass leading into the turnover. Any code matching `?play=<sec>` (`handleUrlDeepLinks`, `resolveInitialPlayTarget`, `server.py` OpenGraph matcher) must match `ui_s = raw_s - 6` for `TOV` events and seek relative to `p.videoS` (not `p.splashS`).

### 5. WhatsApp & Social Link-Preview QA Gate
- Use `https://api.whatsapp.com/send?text=` instead of `https://wa.me/?text=` so 4-byte UTF-8 emojis (`🏀`, `🎬`, `🔄`) never corrupt into `` replacement diamonds on WhatsApp Web/Desktop redirects.
- Dynamically rewrite `og:title`, `og:description`, `og:image`, `twitter:image`, and canonical `og:url` per `?game=...&play=...` in `server.py` so WhatsApp caches previews per play rather than reusing the root domain card.
- **Pre-Signoff QA Checklist whenever adding a game or editing playback/sharing**:
  1. Open `/?game=<slug>&play=<sec>` in a **cold browser session** (no prior tab cache) and verify: zero flash of another game, active play card highlighted & scrolled into view, and `<video>` `currentTime` or `#ytEmbedIframe` `src` `start=` equals `play - 5s`.
  2. Fetch `/?game=<slug>&play=<sec>` with `User-Agent: WhatsApp/2.23` and verify `og:title`, `og:url`, and `HTTP 200 image/jpeg` (> 20 KB) from `/api/og-thumb`.
  3. Always sync `index.html`, `server.py`, and `majestic_games_bundle.json` into `cloud_run_deploy/` and deploy to `--project basketball-annotater --region us-central1`.

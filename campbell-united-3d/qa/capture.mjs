// Campbell Park 3D — headless QA capture (runs in the Playwright container in Cloud Build).
// For each scenario: open ?qa=<id>&manual=1, step the game frame-by-frame via window.__HOOPS_QA__.advance,
// screenshot every 2 sim frames (30 fps of game time), encode an mp4 + a 6-frame strip, dump telemetry.
//
// Env: PREVIEW_URL (required), QA_OUT (default qa-artifacts), QA_SCENARIOS ("all" or comma list), QA_SEED.
import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const BASE = (process.env.PREVIEW_URL || '').replace(/\/+$/, '');
const OUT = process.env.QA_OUT || 'qa-artifacts';
const ONLY = (process.env.QA_SCENARIOS || 'all').trim();
const SEED = process.env.QA_SEED || '13379';
const STEP = 2; // sim frames per captured frame -> 30 fps of game time
const READY_TIMEOUT_MS = 120_000;
const VIEWPORT = { width: 412, height: 915 }; // Pixel-class portrait CSS size

if (!BASE) {
  console.error('PREVIEW_URL is required');
  process.exit(2);
}
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});

async function openScenario(id) {
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1 });
  const page = await context.newPage();
  const consoleErrors = [];
  page.on('pageerror', (e) => consoleErrors.push(`pageerror: ${e.message}`));
  await page.goto(`${BASE}/?qa=${encodeURIComponent(id)}&manual=1&seed=${SEED}`, { waitUntil: 'load', timeout: 90_000 });
  await page.waitForFunction(() => window.__HOOPS_QA__ && window.__HOOPS_QA__.ready === true, null, {
    timeout: READY_TIMEOUT_MS,
  });
  return { context, page, consoleErrors };
}

// Discover scenario ids from the app itself (single source of truth: src/qa/scenarios.ts).
let scenarioIds;
{
  const { context, page } = await openScenario('idle_sizeup');
  scenarioIds = await page.evaluate(() => window.__HOOPS_QA__.allScenarios);
  await context.close();
}
if (ONLY !== 'all') {
  const wanted = new Set(ONLY.split(',').map((s) => s.trim()).filter(Boolean));
  scenarioIds = scenarioIds.filter((s) => wanted.has(s));
}
console.log(`[capture] ${BASE} scenarios: ${scenarioIds.join(', ')}`);

const summary = { base: BASE, seed: SEED, createdAt: new Date().toISOString(), scenarios: [] };
let crashed = false;

for (const id of scenarioIds) {
  const t0 = Date.now();
  const framesDir = path.join(OUT, `${id}_frames`);
  fs.rmSync(framesDir, { recursive: true, force: true });
  fs.mkdirSync(framesDir, { recursive: true });
  const entry = { id, ok: false, frames: 0, captured: 0, errors: [], perf: null, expect: '', ms: 0 };
  try {
    const { context, page, consoleErrors } = await openScenario(id);
    let idx = 0;
    // Frame 0 (before stepping)
    await page.screenshot({ path: path.join(framesDir, `${String(idx++).padStart(5, '0')}.jpg`), type: 'jpeg', quality: 82 });
    for (;;) {
      const done = await page.evaluate((n) => {
        window.__HOOPS_QA__.advance(n);
        return window.__HOOPS_QA__.done;
      }, STEP);
      await page.screenshot({ path: path.join(framesDir, `${String(idx++).padStart(5, '0')}.jpg`), type: 'jpeg', quality: 82 });
      if (done || idx > 2000) break;
    }
    const api = await page.evaluate(() => {
      const q = window.__HOOPS_QA__;
      return { frame: q.frame, durationFrames: q.durationFrames, telemetry: q.telemetry, perf: q.perf, errors: q.errors, expect: q.expect, done: q.done };
    });
    fs.writeFileSync(path.join(OUT, `${id}_telemetry.json`), JSON.stringify(api, null, 1));
    entry.frames = api.frame;
    entry.captured = idx;
    entry.errors = [...api.errors, ...consoleErrors];
    entry.perf = api.perf;
    entry.expect = api.expect;
    entry.minPlayerDistanceFt = api.telemetry.reduce((m, s) => Math.min(m, s.minPlayerDistanceFt), Infinity);
    entry.ok = api.done;
    await context.close();

    // Encode game-time-accurate 30 fps mp4 and a 6-frame strip for quick viewing.
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', '30', '-i', path.join(framesDir, '%05d.jpg'),
      '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23',
      path.join(OUT, `${id}.mp4`)]);
    const every = Math.max(1, Math.floor(idx / 6));
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', '30', '-i', path.join(framesDir, '%05d.jpg'),
      '-vf', `select='not(mod(n\\,${every}))',scale=206:-1,tile=6x1`, '-frames:v', '1', '-q:v', '4',
      path.join(OUT, `${id}_strip.jpg`)]);
  } catch (err) {
    entry.errors.push(`capture failure: ${err && err.message ? err.message : String(err)}`);
    crashed = true;
  } finally {
    fs.rmSync(framesDir, { recursive: true, force: true });
    entry.ms = Date.now() - t0;
    summary.scenarios.push(entry);
    console.log(`[capture] ${id}: ok=${entry.ok} frames=${entry.frames} captured=${entry.captured} errors=${entry.errors.length} drawCalls=${entry.perf?.drawCalls ?? '?'} in ${Math.round(entry.ms / 1000)}s`);
  }
}

summary.gatesOk = summary.scenarios.every((s) => s.ok && s.errors.length === 0);
fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(summary, null, 2));
await browser.close();
console.log(`[capture] gatesOk=${summary.gatesOk}`);
process.exit(crashed ? 1 : 0);

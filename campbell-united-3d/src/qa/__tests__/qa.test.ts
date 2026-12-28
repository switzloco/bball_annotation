import { describe, expect, it } from 'vitest';
import { CAMPBELL_UNITED_BASE_ROSTER } from '../../engine3d/roster';
import { Game3DEngine } from '../../engine3d/game3d';
import { QA_SCENARIOS } from '../scenarios';
import { QA_FIXED_DT, QA_SAMPLE_EVERY, sampleEngine, scenarioInputAt } from '../driver';

const PARK_IDS = ['pk_15_josh', 'pk_5_donnie', 'pk_2_mo', 'pk_10_spider', 'pk_22_mohammed'];

function runScenario(id: string, seed = 13379) {
  const sc = QA_SCENARIOS.find((s) => s.id === id)!;
  const lineup = PARK_IDS.map((pid) => CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === pid)!);
  const engine = new Game3DEngine({ lineup, venueTheme: sc.venue, defenseScheme: 'park_ogs' });
  engine.setSeed(seed);
  engine.startPossession(sc.userOffense);
  sc.setup?.(engine);
  const frames = Math.round(sc.durationSec / QA_FIXED_DT);
  const samples = [];
  let maxSingleFrameStepFt = 0;
  for (let f = 0; f < frames; f++) {
    const prev = engine.getAllPlayers().map((p) => ({ x: p.pos.x, y: p.pos.y }));
    engine.step(QA_FIXED_DT, scenarioInputAt(sc, f));
    engine.drainSounds();
    const after = engine.getAllPlayers();
    for (let i = 0; i < after.length; i++) {
      const stepDist = Math.hypot(after[i].pos.x - prev[i].x, after[i].pos.y - prev[i].y);
      if (stepDist > maxSingleFrameStepFt) maxSingleFrameStepFt = stepDist;
    }
    if ((f + 1) % QA_SAMPLE_EVERY === 0) samples.push(sampleEngine(engine, f + 1));
  }
  return { engine, samples, maxSingleFrameStepFt };
}

describe('QA scenarios', () => {
  it('have unique ids, expectations and in-range timelines', () => {
    const ids = new Set<string>();
    for (const sc of QA_SCENARIOS) {
      expect(ids.has(sc.id)).toBe(false);
      ids.add(sc.id);
      expect(sc.expect.length).toBeGreaterThan(30);
      for (const h of sc.holds) expect(h.to).toBeLessThanOrEqual(sc.durationSec + 0.001);
      for (const t of sc.taps) expect(t.t).toBeLessThan(sc.durationSec);
    }
  });

  it('every scenario runs headless to completion with finite state', () => {
    for (const sc of QA_SCENARIOS) {
      const { samples } = runScenario(sc.id);
      expect(samples.length).toBeGreaterThan(10);
      for (const s of samples) {
        expect(Number.isFinite(s.ball.x) && Number.isFinite(s.ball.y) && Number.isFinite(s.ball.z)).toBe(true);
        for (const p of s.players) expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
      }
    }
  });

  it('is deterministic for the same seed', () => {
    const a = runScenario('hesi_blowby').samples;
    const b = runScenario('hesi_blowby').samples;
    expect(JSON.stringify(a)).toBe(JSON.stringify(b));
  });

  it('scripted taps actually trigger the intended moves', () => {
    const hesi = runScenario('hesi_blowby').samples;
    expect(hesi.some((s) => s.players.some((p) => p.id.startsWith('home_0') && p.mv === 'hesi'))).toBe(true);
    const combo = runScenario('cross_combo').samples;
    const seen = new Set(combo.flatMap((s) => s.players.filter((p) => p.id.startsWith('home_0')).map((p) => p.mv)));
    expect(seen.has('crossover')).toBe(true);
    const layup = runScenario('drive_right_layup').samples;
    const layupMoves = new Set(layup.flatMap((s) => s.players.filter((p) => p.id.startsWith('home_0')).map((p) => p.mv)));
    expect(layupMoves.has('layup')).toBe(true);
    const maxShooterZ = Math.max(...layup.flatMap((s) => s.players.filter((p) => p.id.startsWith('home_0')).map((p) => p.z)));
    expect(maxShooterZ).toBeGreaterThan(1.3);
    expect(maxShooterZ).toBeLessThan(3.2);
    const maxBallZ = Math.max(...layup.map((s) => s.ball.z));
    expect(maxBallZ).toBeGreaterThanOrEqual(10.2);
    expect(maxBallZ).toBeLessThan(12.6);
    for (const s of layup) {
      if (s.f < 108) expect(s.phase).not.toBe('resetting');
    }
    const maxLayupContesters = Math.max(...layup.map((s) => s.players.filter((p) => p.mv === 'contest').length));
    expect(maxLayupContesters).toBeGreaterThanOrEqual(1);
    expect(maxLayupContesters).toBeLessThanOrEqual(2);
    for (const sc of QA_SCENARIOS) {
      const { samples, maxSingleFrameStepFt } = runScenario(sc.id);
      expect(maxSingleFrameStepFt, `${sc.id} maxSingleFrameStepFt`).toBeLessThanOrEqual(1.0);
      for (const s of samples) {
        const contesters = s.players.filter((p) => p.mv === 'contest').length;
        expect(contesters, `${sc.id} f=${s.f} contesters`).toBeLessThanOrEqual(2);
        expect(s.minPlayerDistanceFt, `${sc.id} f=${s.f} minDist`).toBeGreaterThanOrEqual(1.6);
      }
    }

    // Post Away Screen for #44 Christian -> screen set IN THE PAINT, cross-paint cut, catch & vertical dunk score!
    const pa = runScenario('post_away_christian').samples;
    const chrisScreenedInPaint = pa.some((s) =>
      s.players.some((p) => p.id.includes('cu_16_chris') && p.mv === 'screen' && p.x < 26)
    );
    expect(chrisScreenedInPaint).toBe(true);
    const christianSamples = pa.map((s) => s.players.find((p) => p.id.includes('cu_44_christian'))!);
    const minChrX = Math.min(...christianSamples.map((p) => p.x));
    const maxChrX = Math.max(...christianSamples.map((p) => p.x));
    const minChrY = Math.min(...christianSamples.map((p) => p.y));
    expect(minChrX).toBeLessThan(20);
    expect(maxChrX).toBeGreaterThan(27);
    expect(minChrY).toBeLessThan(10);
    const christianDunked = christianSamples.some((p) => p.mv === 'dunk');
    const maxChrZ = Math.max(...christianSamples.map((p) => p.z));
    expect(christianDunked).toBe(true);
    expect(maxChrZ).toBeGreaterThanOrEqual(2.7);
    expect(Math.max(...pa.map((s) => s.score[0]))).toBeGreaterThan(0);

    // T-0203: Check-up hold -> pass-in -> Kevin/Omar enforcer knockdown foul!
    const chk = runScenario('check_up_and_fouls').samples;
    expect(chk.some((s) => s.players.some((p) => p.mv === 'check_hold'))).toBe(true);
    expect(chk.some((s) => s.ball.holder === 'home_1_pk_5_donnie')).toBe(true);
    expect(chk.some((s) => s.players.some((p) => p.mv === 'knockdown'))).toBe(true);
  });
});

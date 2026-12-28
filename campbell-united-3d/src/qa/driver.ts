import { EMPTY_INPUT_3D, type Game3DEngine } from '../engine3d/game3d';
import type { HumanInput3D } from '../engine3d/types';
import type { QaScenario } from './scenarios';

export const QA_FIXED_DT = 1 / 60;
export const QA_SAMPLE_EVERY = 6; // 10 Hz telemetry

export interface QaPlayerSample {
  id: string;
  x: number;
  y: number;
  z: number;
  mv: string;
  face: number;
  look: number;
  ft: number;
}

export interface QaSample {
  f: number;
  phase: string;
  ball: { x: number; y: number; z: number; mode: string; holder: string | null; inFlight: boolean };
  players: QaPlayerSample[];
  minPlayerDistanceFt: number;
  score: [number, number];
}

export interface QaPerf {
  fps: number;
  drawCalls: number;
  triangles: number;
  frameMs: number;
}

export interface HoopsQaApi {
  version: 1;
  scenario: string;
  ready: boolean;
  done: boolean;
  frame: number;
  durationFrames: number;
  advance: (n: number) => void;
  telemetry: QaSample[];
  perf: QaPerf;
  errors: string[];
  expect: string;
  allScenarios: string[];
}

export interface QaParams {
  scenarioId: string | null;
  manual: boolean;
  showFps: boolean;
  seed: number;
}

export function readQaParams(): QaParams {
  if (typeof window === 'undefined') return { scenarioId: null, manual: false, showFps: false, seed: 13379 };
  const sp = new URLSearchParams(window.location.search);
  const seed = parseInt(sp.get('seed') ?? '13379', 10);
  return {
    scenarioId: sp.get('qa'),
    manual: sp.get('manual') === '1',
    showFps: sp.get('fps') === '1',
    seed: Number.isFinite(seed) ? seed : 13379,
  };
}

/** Builds the per-frame input for a scenario. Pure and deterministic. */
export function scenarioInputAt(scenario: QaScenario, frame: number): HumanInput3D {
  const t = frame * QA_FIXED_DT;
  const input: HumanInput3D = { ...EMPTY_INPUT_3D };
  for (const h of scenario.holds) {
    if (t >= h.from && t < h.to) Object.assign(input, h.input);
  }
  for (const tap of scenario.taps) {
    if (Math.round(tap.t / QA_FIXED_DT) === frame) Object.assign(input, tap.input);
  }
  return input;
}

export function sampleEngine(engine: Game3DEngine, frame: number): QaSample {
  const all = engine.getAllPlayers();
  let minD = Infinity;
  for (let i = 0; i < all.length; i++) {
    for (let j = i + 1; j < all.length; j++) {
      const d = Math.hypot(all[i].pos.x - all[j].pos.x, all[i].pos.y - all[j].pos.y);
      if (d < minD) minD = d;
    }
  }
  const r2 = (v: number) => Math.round(v * 100) / 100;
  return {
    f: frame,
    phase: engine.phase,
    ball: {
      x: r2(engine.ball.pos.x),
      y: r2(engine.ball.pos.y),
      z: r2(engine.ball.pos.z),
      mode: engine.ball.ballMode ?? 'none',
      holder: engine.ball.holderId,
      inFlight: engine.ball.inFlight,
    },
    players: all.map((p) => ({
      id: p.id,
      x: r2(p.pos.x),
      y: r2(p.pos.y),
      z: r2(p.jumpZ),
      mv: p.moveType,
      face: r2(p.bodyFacing),
      look: r2(p.facing),
      ft: r2(p.followThroughTimer),
    })),
    minPlayerDistanceFt: r2(minD),
    score: [engine.offenseScore, engine.defenseScore],
  };
}

/** Captures window errors and console.error into the QA api so CI can fail on runtime errors. */
export function installQaErrorCapture(errors: string[]): void {
  if (typeof window === 'undefined') return;
  window.addEventListener('error', (e) => errors.push(`error: ${e.message}`));
  window.addEventListener('unhandledrejection', (e) => errors.push(`unhandledrejection: ${String(e.reason)}`));
  const orig = console.error.bind(console);
  console.error = (...a: unknown[]) => {
    errors.push(`console.error: ${a.map((x) => String(x)).join(' ').slice(0, 400)}`);
    orig(...a);
  };
}

declare global {
  interface Window {
    __HOOPS_QA__?: HoopsQaApi;
  }
}

import { describe, expect, it } from 'vitest';
import { CAMPBELL_UNITED_BASE_ROSTER } from '../roster';
import { Game3DEngine } from '../game3d';
import { advanceStrideByDistance, getStrideLengthFt, stepPlayerVelocity } from '../locomotion';
import type { CourtPlayer3D } from '../types';

function makePlayer(): CourtPlayer3D {
  const lineup = CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5);
  const engine = new Game3DEngine({ lineup });
  const p = engine.homeTeam[0];
  p.vel = { x: 0, y: 0 };
  p.stridePhase = 0;
  p.plantTimer = 0;
  p.stamina = 100;
  return p;
}

describe('momentum locomotion (T-0101)', () => {
  it('accelerates from 0 to 95% top speed in 0.35–0.60 s', () => {
    for (const speedAttr of [65, 80, 95]) {
      const p = makePlayer();
      p.roster = {
        ...p.roster,
        attributes: { ...p.roster.attributes, speed: speedAttr },
      };
      const topSpeed = 11.2 + (speedAttr - 65) * 0.14;
      const dt = 1 / 60;
      let t = 0;
      while (t < 2.0 && p.vel.x < topSpeed * 0.95) {
        stepPlayerVelocity(p, 1, 0, topSpeed, dt);
        t += dt;
      }
      expect(t).toBeGreaterThanOrEqual(0.35);
      expect(t).toBeLessThanOrEqual(0.60);
    }
  });

  it('takes at least 0.25 s for a 180° reversal at top speed', () => {
    const p = makePlayer();
    const topSpeed = 11.2 + (p.roster.attributes.speed - 65) * 0.14;
    p.vel = { x: topSpeed, y: 0 };
    const dt = 1 / 60;
    let t = 0;
    while (t < 2.0 && p.vel.x > -topSpeed * 0.95) {
      stepPlayerVelocity(p, -1, 0, topSpeed, dt);
      t += dt;
    }
    expect(t).toBeGreaterThanOrEqual(0.25);
    expect(t).toBeLessThan(1.5);
  });

  it('smoothly decelerates to zero instead of stopping instantaneously', () => {
    const p = makePlayer();
    p.vel = { x: 13.0, y: 0 };
    stepPlayerVelocity(p, 0, 0, 0, 1 / 60);
    expect(p.vel.x).toBeGreaterThan(11.5);
    expect(p.vel.x).toBeLessThan(13.0);
    for (let i = 0; i < 60; i++) {
      stepPlayerVelocity(p, 0, 0, 0, 1 / 60);
    }
    expect(Math.hypot(p.vel.x, p.vel.y)).toBeLessThan(0.05);
  });

  it('advances stridePhase strictly proportional to distance moved (±5%)', () => {
    const p = makePlayer();
    const strideLen = getStrideLengthFt(p.roster.biometrics.heightInches);

    // Idle frame: 0 distance => 0 stride change
    advanceStrideByDistance(p, p.pos.x, p.pos.y);
    expect(p.stridePhase).toBe(0);

    // Walk & sprint frames
    for (const stepDist of [0.12, 0.28, 0.05]) {
      const prevX = p.pos.x;
      const prevY = p.pos.y;
      const prevPhase = p.stridePhase;
      p.pos.x += stepDist * 0.6;
      p.pos.y += stepDist * 0.8;
      advanceStrideByDistance(p, prevX, prevY);
      const expected = (stepDist / strideLen) * Math.PI;
      const actual = p.stridePhase - prevPhase;
      expect(Math.abs(actual - expected) / expected).toBeLessThanOrEqual(0.05);
    }
  });
});

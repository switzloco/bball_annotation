import { clamp } from './physics3d';
import type { CourtPlayer3D } from './types';

/** Height-scaled stride length in feet (~3.1 ft for a 6'0" player). */
export function getStrideLengthFt(heightInches: number): number {
  return clamp((heightInches / 72) * 3.1, 2.4, 4.2);
}

/**
 * Advances stridePhase strictly from actual horizontal ground distance traveled.
 * Half-cycle (PI) equals one footstep of length getStrideLengthFt(heightInches).
 */
export function advanceStrideByDistance(
  p: CourtPlayer3D,
  prevX: number,
  prevY: number
): number {
  const d = Math.hypot(p.pos.x - prevX, p.pos.y - prevY);
  if (d > 0.0001) {
    p.stridePhase += (d / getStrideLengthFt(p.roster.biometrics.heightInches)) * Math.PI;
  }
  return d;
}

export interface StepVelocityOptions {
  sprinting?: boolean;
  turnPenalty?: boolean;
  accelScale?: number;
  decelScale?: number;
}

/**
 * Momentum-based velocity integrator with attribute-scaled acceleration,
 * smooth deceleration, and a brief plant/cut penalty for sharp reversals (>100°).
 */
export function stepPlayerVelocity(
  p: CourtPlayer3D,
  dirX: number,
  dirY: number,
  targetSpeed: number,
  dt: number,
  opts: StepVelocityOptions = {}
): void {
  const speedAttr = p.roster.attributes.speed;
  const baseAccel = (25 + (speedAttr - 65) * 0.42) * (opts.accelScale ?? 1.0);
  const baseDecel = (30 + (speedAttr - 65) * 0.25) * (opts.decelScale ?? 1.0);

  if (p.plantTimer && p.plantTimer > 0) {
    p.plantTimer = Math.max(0, p.plantTimer - dt);
  }

  let effectiveTargetSpeed = targetSpeed;
  if (opts.sprinting && targetSpeed > 0.2) {
    if (p.stamina < 25) {
      const fat = clamp((p.stamina - 15) / 10, 0, 1);
      effectiveTargetSpeed *= 0.84 + 0.16 * fat;
    }
    p.stamina = Math.max(15, p.stamina - dt * 9);
  }

  const dMag = Math.hypot(dirX, dirY);
  const hasDir = dMag > 0.01 && effectiveTargetSpeed > 0.2;
  const nx = hasDir ? dirX / dMag : 0;
  const ny = hasDir ? dirY / dMag : 0;

  const targetVx = hasDir ? nx * effectiveTargetSpeed : 0;
  const targetVy = hasDir ? ny * effectiveTargetSpeed : 0;

  const curSpeed = Math.hypot(p.vel.x, p.vel.y);
  let rate = hasDir ? baseAccel : baseDecel;

  if (hasDir && curSpeed > 4.0 && opts.turnPenalty !== false) {
    const dot = (p.vel.x * nx + p.vel.y * ny) / curSpeed;
    // Cut angle > ~100° (cos 100° ~= -0.174): trigger short plant penalty & harder braking.
    if (dot < -0.17) {
      p.plantTimer = Math.max(p.plantTimer ?? 0, 0.14);
      rate = baseDecel * 1.15;
    } else if ((p.plantTimer ?? 0) > 0) {
      rate = baseAccel * 0.45;
    }
  } else if (hasDir && (p.plantTimer ?? 0) > 0) {
    rate = baseAccel * 0.45;
  }

  const dvx = targetVx - p.vel.x;
  const dvy = targetVy - p.vel.y;
  const dLen = Math.hypot(dvx, dvy);
  const maxStep = Math.max(0, rate * dt);

  if (dLen <= maxStep || dLen < 1e-5) {
    p.vel.x = targetVx;
    p.vel.y = targetVy;
  } else {
    const s = maxStep / dLen;
    p.vel.x += dvx * s;
    p.vel.y += dvy * s;
  }
}

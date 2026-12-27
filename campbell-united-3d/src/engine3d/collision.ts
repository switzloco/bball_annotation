import { BACKBOARD_Y, HOOP_X, HOOP_Y, clamp } from './physics3d';
import type { BuildType, CourtPlayer3D } from './types';

/** Body collision capsule radius in feet, scaled by athletic build type. */
export function getPlayerRadiusFt(buildType: BuildType): number {
  switch (buildType) {
    case 'lean':
      return 0.90;
    case 'stocky':
      return 1.06;
    case 'power':
      return 1.12;
    case 'athletic':
    default:
      return 0.98;
  }
}

/** Effective mass for collision push resolution (anchored screens weigh 3.5x). */
export function getPlayerMass(p: CourtPlayer3D): number {
  let base = 1.0;
  switch (p.roster.biometrics.buildType) {
    case 'lean':
      base = 0.85;
      break;
    case 'stocky':
      base = 1.15;
      break;
    case 'power':
      base = 1.28;
      break;
    default:
      base = 1.0;
  }
  return p.screenActive ? base * 3.5 : base;
}

function clampPlayerCourtPos(p: CourtPlayer3D, courtW: number, courtL: number): void {
  p.pos.x = clamp(p.pos.x, 1.5, courtW - 1.5);
  const minY = Math.abs(p.pos.x - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.2;
  p.pos.y = clamp(p.pos.y, minY, courtL - 1.8);
}

/**
 * Multi-iteration capsule-vs-capsule separation for all 10 players.
 * Guarantees no pass-through overlap, removes inward closing velocity, and
 * triggers physical body-up momentum transfer on head-on drives.
 */
export function resolvePlayerCollisions(
  players: CourtPlayer3D[],
  ballHolderId: string | null,
  courtW: number,
  courtL: number,
  onBodyUp?: (handler: CourtPlayer3D, defender: CourtPlayer3D) => void
): void {
  const n = players.length;
  for (let iter = 0; iter < 3; iter++) {
    for (let i = 0; i < n; i++) {
      const a = players[i];
      const rA = getPlayerRadiusFt(a.roster.biometrics.buildType);
      const mA = getPlayerMass(a);
      for (let j = i + 1; j < n; j++) {
        const b = players[j];
        const rB = getPlayerRadiusFt(b.roster.biometrics.buildType);
        const mB = getPlayerMass(b);
        const minDist = rA + rB;

        let dx = b.pos.x - a.pos.x;
        let dy = b.pos.y - a.pos.y;
        let dist = Math.hypot(dx, dy);
        if (dist >= minDist) continue;

        let nx = 1;
        let ny = 0;
        if (dist < 0.001) {
          const angle = i * 1.7 + j * 0.9;
          nx = Math.cos(angle);
          ny = Math.sin(angle);
          dist = 0;
        } else {
          nx = dx / dist;
          ny = dy / dist;
        }

        const overlap = minDist - dist;
        const totalMass = mA + mB;
        const wA = mB / totalMass;
        const wB = mA / totalMass;

        a.pos.x -= nx * overlap * wA;
        a.pos.y -= ny * overlap * wA;
        b.pos.x += nx * overlap * wB;
        b.pos.y += ny * overlap * wB;
        clampPlayerCourtPos(a, courtW, courtL);
        clampPlayerCourtPos(b, courtW, courtL);

        // Relative velocity along contact normal (from A toward B)
        const rvx = b.vel.x - a.vel.x;
        const rvy = b.vel.y - a.vel.y;
        const vn = rvx * nx + rvy * ny;
        if (vn < 0) {
          // Remove inward closing component (mass-weighted) so players don't push back inside
          a.vel.x += vn * nx * wA;
          a.vel.y += vn * ny * wA;
          b.vel.x -= vn * nx * wB;
          b.vel.y -= vn * ny * wB;

          // Body-up trigger on iteration 0 for ball handler colliding head-on with a set defender
          if (iter === 0 && ballHolderId !== null && a.team !== b.team) {
            const handler = a.id === ballHolderId ? a : b.id === ballHolderId ? b : null;
            const defender = handler === a ? b : handler === b ? a : null;
            if (handler && defender && defender.frozenTimer <= 0 && !defender.screenActive) {
              const closingSpeed = -vn;
              const defRimD = Math.hypot(defender.pos.x - HOOP_X, defender.pos.y - HOOP_Y);
              const hanRimD = Math.hypot(handler.pos.x - HOOP_X, handler.pos.y - HOOP_Y);
              if (closingSpeed > 4.5 && defRimD < hanRimD + 0.5) {
                handler.vel.x *= 0.65;
                handler.vel.y *= 0.65;
                handler.plantTimer = Math.max(handler.plantTimer ?? 0, 0.16);
                handler.stamina = Math.max(15, handler.stamina - 3);
                if (handler.stamina < 40) handler.rhythmCombo = 0;
                onBodyUp?.(handler, defender);
              }
            }
          }
        }
      }
    }
  }
}

/**
 * Computes a gentle tangential steering offset so off-ball cutters and defenders
 * curl cleanly around stationary screens/bodies instead of walking directly into them.
 */
export function computeAvoidanceSteer(
  mover: CourtPlayer3D,
  targetX: number,
  targetY: number,
  allPlayers: CourtPlayer3D[],
  ignoreIds?: Set<string>
): { tx: number; ty: number } {
  const toX = targetX - mover.pos.x;
  const toY = targetY - mover.pos.y;
  const toLen = Math.hypot(toX, toY);
  if (toLen < 1.0) return { tx: targetX, ty: targetY };

  const fx = toX / toLen;
  const fy = toY / toLen;
  let steerX = 0;
  let steerY = 0;

  for (const other of allPlayers) {
    if (other.id === mover.id || ignoreIds?.has(other.id)) continue;
    const ox = other.pos.x - mover.pos.x;
    const oy = other.pos.y - mover.pos.y;
    const d = Math.hypot(ox, oy);
    const avoidR = other.screenActive ? 2.8 : 2.35;
    if (d < 0.05 || d > avoidR + 1.2) continue;

    // Project onto mover's forward ray
    const proj = ox * fx + oy * fy;
    if (proj <= 0 || proj > toLen) continue;

    const perp = ox * -fy + oy * fx;
    if (Math.abs(perp) < avoidR) {
      const pushMag = ((avoidR - Math.abs(perp)) / avoidR) * (other.screenActive ? 2.6 : 1.6);
      const side = perp >= 0 ? -1 : 1; // curl around the closer side
      steerX += -fy * side * pushMag;
      steerY += fx * side * pushMag;
    }
  }

  return {
    tx: clamp(targetX + steerX, 2.0, 48.0),
    ty: clamp(targetY + steerY, 4.4, 45.0),
  };
}

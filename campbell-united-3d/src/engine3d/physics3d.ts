import type { Ball3DState, CourtPlayer3D, SoundEvent3D, Vec2, Vec3 } from './types';

// Official half-court dimensions in feet (matches Campbell United 2.5D Sim).
export const COURT_WIDTH = 50;
export const COURT_LENGTH = 47;
export const HOOP_X = 25;
export const HOOP_Y = 5.25;
export const BACKBOARD_Y = 4.0;
export const RIM_Z = 10.0;
export const RIM_RADIUS_FT = 0.75; // 18-inch diameter rim
export const RIM_TUBE_RADIUS_FT = 0.085;
export const BALL_RADIUS_FT = 0.395; // Size 7 basketball (~9.5" diameter)
export const THREE_ARC_RADIUS = 23.75;
export const CORNER_THREE_X_DIST = 22.0;
export const DEEP_THREE_THRESHOLD = 26.0;
export const LOGO_THREE_THRESHOLD = 29.5;
export const PAINT_HALF_WIDTH = 8.0;
export const FT_LINE_Y = 19.0;
export const GRAVITY_FT_S2 = 32.174;

export const RIM_SEGMENTS = 24;
export const NET_RINGS = 3;
export const NET_COLS = 12;

export function clamp(v: number, min: number, max: number): number {
  return v < min ? min : v > max ? max : v;
}

export function dist2D(a: Vec2, b: Vec2): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function dist3D(a: Vec3, b: Vec3): number {
  return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
}

export function isThreePointer(pos: Vec2): boolean {
  const dx = Math.abs(pos.x - HOOP_X);
  const d = Math.hypot(dx, pos.y - HOOP_Y);
  if (pos.y <= 14.0) return dx >= CORNER_THREE_X_DIST;
  return d >= THREE_ARC_RADIUS;
}

export function getStandingReachFt(heightInches: number): number {
  // NBA average standing reach ~ 1.33x height
  return (heightInches / 12) * 1.33;
}

export interface NetNode {
  pos: Vec3;
  prev: Vec3;
  rest: Vec3;
  pinned: boolean;
}

export interface NetSpring {
  a: number;
  b: number;
  restLen: number;
  stiffness: number;
}

/**
 * 36-node spring-Verlet 3D net solver used for both Campbell Park silver chain-link nets
 * and Majestic 2K nylon nets. Responds physically to ball passages and rim hits!
 */
export class VerletNet3D {
  readonly nodes: NetNode[] = [];
  readonly springs: NetSpring[] = [];
  readonly rings = NET_RINGS;
  readonly cols = NET_COLS;

  constructor() {
    const netHeight = 1.65;
    for (let r = 0; r < this.rings; r++) {
      const t = r / (this.rings - 1);
      const radius = RIM_RADIUS_FT * (0.98 - t * 0.40);
      const z = RIM_Z - 0.05 - t * netHeight;
      for (let c = 0; c < this.cols; c++) {
        const angle = (c / this.cols) * Math.PI * 2 + r * 0.24;
        const pos: Vec3 = {
          x: HOOP_X + Math.cos(angle) * radius,
          y: HOOP_Y + Math.sin(angle) * radius,
          z,
        };
        this.nodes.push({
          pos: { ...pos },
          prev: { ...pos },
          rest: { ...pos },
          pinned: r === 0,
        });
      }
    }

    const idx = (r: number, c: number) => r * this.cols + ((c + this.cols) % this.cols);

    for (let r = 0; r < this.rings; r++) {
      for (let c = 0; c < this.cols; c++) {
        // Ring circumferential spring
        this.addSpring(idx(r, c), idx(r, c + 1), 0.72);
        // Vertical & diagonal diamond web springs
        if (r < this.rings - 1) {
          this.addSpring(idx(r, c), idx(r + 1, c), 0.90);
          this.addSpring(idx(r, c), idx(r + 1, c - 1), 0.65);
        }
      }
    }
  }

  private addSpring(a: number, b: number, stiffness: number): void {
    const restLen = dist3D(this.nodes[a].pos, this.nodes[b].pos);
    this.springs.push({ a, b, restLen, stiffness });
  }

  applyImpulse(origin: Vec3, force: Vec3, radius = 1.6): void {
    for (const n of this.nodes) {
      if (n.pinned) continue;
      const d = dist3D(n.pos, origin);
      if (d < radius) {
        const w = 1 - d / radius;
        n.prev.x -= force.x * w;
        n.prev.y -= force.y * w;
        n.prev.z -= force.z * w;
      }
    }
  }

  step(dt: number, ballPos: Vec3, ballVel: Vec3, windX = 0): void {
    const subDt = Math.min(0.025, dt);
    const damping = 0.935;
    const g = -GRAVITY_FT_S2 * 0.42 * subDt * subDt;

    for (const n of this.nodes) {
      if (n.pinned) continue;
      const vx = (n.pos.x - n.prev.x) * damping;
      const vy = (n.pos.y - n.prev.y) * damping;
      const vz = (n.pos.z - n.prev.z) * damping;
      n.prev.x = n.pos.x;
      n.prev.y = n.pos.y;
      n.prev.z = n.pos.z;

      // Subtle breeze & gentle spring-back toward rest silhouette
      const restore = 0.015;
      n.pos.x += vx + (n.rest.x - n.pos.x) * restore + windX * subDt * subDt * 0.35;
      n.pos.y += vy + (n.rest.y - n.pos.y) * restore;
      n.pos.z += vz + g + (n.rest.z - n.pos.z) * restore;

      // Ball -> Net radial displacement
      const dx = n.pos.x - ballPos.x;
      const dy = n.pos.y - ballPos.y;
      const dz = n.pos.z - ballPos.z;
      const distSq = dx * dx + dy * dy + dz * dz;
      const minD = BALL_RADIUS_FT + 0.14;
      if (distSq > 1e-6 && distSq < minD * minD) {
        const d = Math.sqrt(distSq);
        const push = minD - d;
        const nx = dx / d;
        const ny = dy / d;
        const nz = dz / d;
        n.pos.x += nx * push * 0.72 + ballVel.x * 0.0022;
        n.pos.y += ny * push * 0.72 + ballVel.y * 0.0022;
        n.pos.z += nz * push * 0.35 + ballVel.z * 0.0018;
      }
    }

    // Distance constraint relaxation (3 iterations for snappy chain-net feel)
    for (let it = 0; it < 3; it++) {
      for (const s of this.springs) {
        const na = this.nodes[s.a];
        const nb = this.nodes[s.b];
        const dx = nb.pos.x - na.pos.x;
        const dy = nb.pos.y - na.pos.y;
        const dz = nb.pos.z - na.pos.z;
        const len = Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (len < 1e-5) continue;
        const diff = ((len - s.restLen) / len) * 0.5 * s.stiffness;
        if (!na.pinned && !nb.pinned) {
          na.pos.x += dx * diff;
          na.pos.y += dy * diff;
          na.pos.z += dz * diff;
          nb.pos.x -= dx * diff;
          nb.pos.y -= dy * diff;
          nb.pos.z -= dz * diff;
        } else if (na.pinned && !nb.pinned) {
          nb.pos.x -= dx * diff * 2;
          nb.pos.y -= dy * diff * 2;
          nb.pos.z -= dz * diff * 2;
        } else if (!na.pinned && nb.pinned) {
          na.pos.x += dx * diff * 2;
          na.pos.y += dy * diff * 2;
          na.pos.z += dz * diff * 2;
        }
      }
    }
  }
}

/**
 * Computes exact ballistic launch velocity so the shot reaches targetPos at the ideal arc peak.
 */
export function solveBallisticShot(
  start: Vec3,
  target: Vec3,
  apexHeightFt: number
): Vec3 {
  const safeApex = Math.max(apexHeightFt, start.z + 1.2, target.z + 1.5);
  const vz0 = Math.sqrt(2 * GRAVITY_FT_S2 * (safeApex - start.z));
  const tUp = vz0 / GRAVITY_FT_S2;
  const tDown = Math.sqrt((2 * (safeApex - target.z)) / GRAVITY_FT_S2);
  const totalT = Math.max(0.28, tUp + tDown);
  return {
    x: (target.x - start.x) / totalT,
    y: (target.y - start.y) / totalT,
    z: vz0,
  };
}

/**
 * Steps ball flight with true 3D gravity, 24-capsule rim torus collision,
 * backboard bank restitution, and ground bounces.
 */
export function stepBallPhysics3D(
  ball: Ball3DState,
  dt: number,
  simTime: number,
  isPark: boolean,
  net: VerletNet3D,
  onRimHit: () => void,
  onSound: (ev: SoundEvent3D) => void
): { scoredBasket: boolean; hitBackboard: boolean } {
  const subSteps = 3;
  const h = dt / subSteps;
  let scoredBasket = false;
  let hitBackboard = false;

  for (let s = 0; s < subSteps; s++) {
    ball.prevZ = ball.pos.z;
    ball.vel.z -= GRAVITY_FT_S2 * h;
    ball.pos.x += ball.vel.x * h;
    ball.pos.y += ball.vel.y * h;
    ball.pos.z += ball.vel.z * h;

    // 1. Backboard collision (width 6ft, z from 9.7 to 13.0 at y = BACKBOARD_Y)
    const minY = BACKBOARD_Y + BALL_RADIUS_FT;
    if (
      ball.pos.y < minY &&
      ball.pos.y > BACKBOARD_Y - 0.5 &&
      ball.vel.y < 0 &&
      Math.abs(ball.pos.x - HOOP_X) <= 3.1 &&
      ball.pos.z >= RIM_Z - 0.45 &&
      ball.pos.z <= RIM_Z + 3.25
    ) {
      ball.pos.y = minY;
      ball.vel.y = Math.abs(ball.vel.y) * 0.58;
      ball.vel.x *= 0.84;
      ball.vel.z *= 0.82;
      hitBackboard = true;
      ball.hasHitRim = true;
      onSound({ type: 'backboard', intensity: Math.min(1, Math.hypot(ball.vel.x, ball.vel.y) / 22) });
    }

    // 2. 24-capsule 3D rim torus collision
    const dx = ball.pos.x - HOOP_X;
    const dy = ball.pos.y - HOOP_Y;
    const horizDist = Math.hypot(dx, dy);
    const closestRingX = horizDist > 1e-4 ? HOOP_X + (dx / horizDist) * RIM_RADIUS_FT : HOOP_X + RIM_RADIUS_FT;
    const closestRingY = horizDist > 1e-4 ? HOOP_Y + (dy / horizDist) * RIM_RADIUS_FT : HOOP_Y;
    const cx = ball.pos.x - closestRingX;
    const cy = ball.pos.y - closestRingY;
    const cz = ball.pos.z - RIM_Z;
    const rimDist = Math.hypot(cx, cy, cz);
    const contactDist = BALL_RADIUS_FT + RIM_TUBE_RADIUS_FT;

    if (rimDist > 1e-4 && rimDist < contactDist) {
      const nx = cx / rimDist;
      const ny = cy / rimDist;
      const nz = cz / rimDist;
      ball.pos.x += nx * (contactDist - rimDist + 0.004);
      ball.pos.y += ny * (contactDist - rimDist + 0.004);
      ball.pos.z += nz * (contactDist - rimDist + 0.004);

      const vn = ball.vel.x * nx + ball.vel.y * ny + ball.vel.z * nz;
      if (vn < 0) {
        const restitution = 0.54;
        ball.vel.x -= (1 + restitution) * vn * nx;
        ball.vel.y -= (1 + restitution) * vn * ny;
        ball.vel.z -= (1 + restitution) * vn * nz;
        // Backspin rim-touch damping favors soft shooter rolls!
        ball.vel.x += ball.spin.x * 0.08;
        ball.vel.y += ball.spin.y * 0.08;
        ball.hasHitRim = true;
        if (simTime - ball.lastRimBounceAt > 0.09) {
          ball.lastRimBounceAt = simTime;
          onRimHit();
          net.applyImpulse(ball.pos, { x: ball.vel.x * 0.025, y: ball.vel.y * 0.025, z: -0.06 }, 1.2);
          onSound({ type: 'rim', intensity: Math.min(1, Math.abs(vn) / 18) });
        }
      }
    }

    // 3. Detect ball passing downward cleanly through the rim cylinder!
    if (
      !ball.hasPassedRimPlane &&
      ball.prevZ >= RIM_Z - 0.08 &&
      ball.pos.z < RIM_Z - 0.08 &&
      ball.vel.z < 0 &&
      Math.hypot(ball.pos.x - HOOP_X, ball.pos.y - HOOP_Y) <= RIM_RADIUS_FT - 0.08
    ) {
      ball.hasPassedRimPlane = true;
      scoredBasket = true;
      net.applyImpulse(
        { x: HOOP_X, y: HOOP_Y, z: RIM_Z - 0.5 },
        { x: ball.vel.x * 0.032, y: ball.vel.y * 0.032, z: -0.14 },
        1.8
      );
      onSound({ type: isPark ? 'chain_swish' : 'swish', intensity: 1.0 });
    }

    // 4. Floor bounce
    if (ball.pos.z < BALL_RADIUS_FT) {
      ball.pos.z = BALL_RADIUS_FT;
      if (Math.abs(ball.vel.z) > 1.8) {
        ball.vel.z = -ball.vel.z * 0.72;
        ball.vel.x *= 0.88;
        ball.vel.y *= 0.88;
        onSound({ type: 'bounce', intensity: Math.min(1, Math.abs(ball.vel.z) / 16) });
      } else {
        ball.vel.z = 0;
        ball.vel.x *= 0.90;
        ball.vel.y *= 0.90;
      }
    }
  }

  // Soft keep-in-bounds rebound containment around half-court perimeter
  if (ball.pos.x < 0.8) {
    ball.pos.x = 0.8;
    ball.vel.x = Math.abs(ball.vel.x) * 0.55;
  } else if (ball.pos.x > COURT_WIDTH - 0.8) {
    ball.pos.x = COURT_WIDTH - 0.8;
    ball.vel.x = -Math.abs(ball.vel.x) * 0.55;
  }
  if (ball.pos.y < 1.2) {
    ball.pos.y = 1.2;
    ball.vel.y = Math.abs(ball.vel.y) * 0.55;
  } else if (ball.pos.y > COURT_LENGTH - 1.0) {
    ball.pos.y = COURT_LENGTH - 1.0;
    ball.vel.y = -Math.abs(ball.vel.y) * 0.55;
  }

  return { scoredBasket, hitBackboard };
}

/**
 * Checks whether any leaping defender intercepts the ascending shot in 3D space.
 */
export function check3DShotBlock(
  ball: Ball3DState,
  defenders: CourtPlayer3D[],
  shooterId: string | null
): CourtPlayer3D | null {
  if (ball.blockChecked || ball.flightType !== 'shot' || ball.vel.z < -2.0) return null;
  const toHoopX = HOOP_X - ball.pos.x;
  const toHoopY = HOOP_Y - ball.pos.y;
  const toHoopLen = Math.hypot(toHoopX, toHoopY);
  for (const d of defenders) {
    if (d.id === shooterId) continue;
    if (d.jumpZ < 0.95) continue;
    const toDefX = d.pos.x - ball.pos.x;
    const toDefY = d.pos.y - ball.pos.y;
    const horizDist = Math.hypot(toDefX, toDefY);
    if (horizDist > 0.98) continue;
    if (toHoopLen > 0.5 && horizDist > 0.05) {
      const align = (toHoopX * toDefX + toHoopY * toDefY) / (toHoopLen * horizDist);
      if (align < 0.35) continue;
    }
    const reachZ = getStandingReachFt(d.roster.biometrics.heightInches) + d.jumpZ;
    if (ball.pos.z <= reachZ + 0.15 && ball.pos.z >= reachZ - 0.68) {
      ball.blockChecked = true;
      return d;
    }
  }
  return null;
}

import type { CourtPlayerState, DrivingLaneMetrics, ShotZone, Vec2 } from './types';

// Real-world basketball half-court dimensions in feet.
export const COURT_WIDTH = 50;
export const COURT_LENGTH = 47;
export const HOOP_X = 25;
export const HOOP_Y = 5.25;
export const BACKBOARD_Y = 4.0;
export const RIM_Z = 10.0;
export const RIM_RADIUS_FT = 0.75;

export const PAINT_HALF_WIDTH = 8.0; // 16 ft wide NBA/pro key
export const FT_LINE_Y = 19.0;
export const FT_CIRCLE_RADIUS = 6.0;
export const RESTRICTED_ARC_RADIUS = 4.0;

export const THREE_ARC_RADIUS = 23.75;
export const CORNER_THREE_X_DIST = 22.0; // x = 3 and x = 47
export const CORNER_THREE_JOIN_Y =
  HOOP_Y + Math.sqrt(THREE_ARC_RADIUS * THREE_ARC_RADIUS - CORNER_THREE_X_DIST * CORNER_THREE_X_DIST); // ~14.23 ft

export const DEEP_THREE_THRESHOLD = 26.0;
export const LOGO_THREE_THRESHOLD = 29.5;

export const HOOP_POS: Vec2 = { x: HOOP_X, y: HOOP_Y };

export function clamp(value: number, min: number, max: number): number {
  return value < min ? min : value > max ? max : value;
}

export function dist2D(a: Vec2, b: Vec2): number {
  const dx = a.x - b.x;
  const dy = a.y - b.y;
  return Math.hypot(dx, dy);
}

export function distanceToHoop(pos: Vec2): number {
  return dist2D(pos, HOOP_POS);
}

export function isInPaint(pos: Vec2): boolean {
  return (
    Math.abs(pos.x - HOOP_X) <= PAINT_HALF_WIDTH &&
    pos.y >= 0 &&
    pos.y <= FT_LINE_Y
  );
}

export function isThreePointer(pos: Vec2): boolean {
  const dx = Math.abs(pos.x - HOOP_X);
  if (pos.y <= CORNER_THREE_JOIN_Y) {
    return dx >= CORNER_THREE_X_DIST;
  }
  return distanceToHoop(pos) >= THREE_ARC_RADIUS;
}

export function classifyShotZone(pos: Vec2): ShotZone {
  const d = distanceToHoop(pos);
  if (isThreePointer(pos)) {
    return d >= DEEP_THREE_THRESHOLD ? 'deep_three' : 'three';
  }
  if (d <= 5.5) return 'rim';
  if (isInPaint(pos) || d <= 12.0) return 'paint';
  return 'midrange';
}

export function clampToCourt(pos: Vec2, margin = 1.25): Vec2 {
  return {
    x: clamp(pos.x, margin, COURT_WIDTH - margin),
    y: clamp(pos.y, margin, COURT_LENGTH - 2.2),
  };
}

export function normalizeVec2(v: Vec2): Vec2 {
  const len = Math.hypot(v.x, v.y);
  if (len < 1e-6) return { x: 0, y: 0 };
  return { x: v.x / len, y: v.y / len };
}

export function lerpVec2(a: Vec2, b: Vec2, t: number): Vec2 {
  return {
    x: a.x + (b.x - a.x) * t,
    y: a.y + (b.y - a.y) * t,
  };
}

/** Distance from point p to line segment a->b and parameter t in [0,1]. */
export function pointToSegmentDistance(p: Vec2, a: Vec2, b: Vec2): { dist: number; t: number; closest: Vec2 } {
  const vx = b.x - a.x;
  const vy = b.y - a.y;
  const lenSq = vx * vx + vy * vy;
  if (lenSq < 1e-6) {
    return { dist: dist2D(p, a), t: 0, closest: { ...a } };
  }
  const t = clamp(((p.x - a.x) * vx + (p.y - a.y) * vy) / lenSq, 0, 1);
  const closest = { x: a.x + t * vx, y: a.y + t * vy };
  return { dist: dist2D(p, closest), t, closest };
}

/**
 * Evaluates straight, left-hip, and right-hip driving corridors from handlerPos
 * to the rim, plus paint congestion and overall defensive stretch distance.
 */
export function computeDrivingLaneOpenness(
  handlerPos: Vec2,
  defenders: CourtPlayerState[],
  gravityAvg = 0.5
): DrivingLaneMetrics {
  const target: Vec2 = { x: HOOP_X, y: HOOP_Y + 1.3 };
  const dir = normalizeVec2({ x: target.x - handlerPos.x, y: target.y - handlerPos.y });
  const perp = { x: -dir.y, y: dir.x };
  const distToTarget = Math.max(1, dist2D(handlerPos, target));

  const hipOffset = Math.min(4.2, distToTarget * 0.22);
  const candidates: Vec2[][] = [
    [handlerPos, target],
    [
      handlerPos,
      {
        x: handlerPos.x + dir.x * distToTarget * 0.48 + perp.x * hipOffset,
        y: handlerPos.y + dir.y * distToTarget * 0.48 + perp.y * hipOffset,
      },
      target,
    ],
    [
      handlerPos,
      {
        x: handlerPos.x + dir.x * distToTarget * 0.48 - perp.x * hipOffset,
        y: handlerPos.y + dir.y * distToTarget * 0.48 - perp.y * hipOffset,
      },
      target,
    ],
  ];

  let bestScore = -1;
  let bestPath = candidates[0];
  const corridorRadius = 3.2;

  for (const path of candidates) {
    let minClearance = 9.0;
    let congestionPenalty = 0;

    for (const def of defenders) {
      let defMinDist = 99;
      for (let i = 0; i < path.length - 1; i++) {
        const seg = pointToSegmentDistance(def.pos, path[i], path[i + 1]);
        // Weight defenders slightly ahead of handler toward the rim most strongly.
        if (seg.t > 0.12 && seg.t < 0.96) {
          defMinDist = Math.min(defMinDist, seg.dist);
        }
      }
      if (defMinDist < minClearance) {
        minClearance = defMinDist;
      }
      if (defMinDist < corridorRadius) {
        const pen = ((corridorRadius - defMinDist) / corridorRadius) * (def.frozenTimer > 0 ? 0.22 : 1.0);
        congestionPenalty += pen * 0.38;
      }
    }

    const score = clamp((minClearance / 5.4) - congestionPenalty * 0.30, 0.10, 1.0);
    if (score > bestScore) {
      bestScore = score;
      bestPath = path;
    }
  }

  let paintDefenders = 0;
  let sumRimDist = 0;
  for (const def of defenders) {
    const rd = distanceToHoop(def.pos);
    sumRimDist += rd;
    if (rd <= 10.5) paintDefenders++;
  }
  const avgDefenderDistFromRim = defenders.length > 0 ? sumRimDist / defenders.length : 18;

  // Combine corridor clarity, paint crowding, and average defender distance from rim.
  const rimSpaceFactor = clamp((avgDefenderDistFromRim - 9.5) / 14.5, 0, 1);
  const paintFactor = clamp(1 - paintDefenders * 0.20, 0.18, 1);
  const opennessPct = clamp(
    Math.round((bestScore * 0.44 + rimSpaceFactor * 0.34 + paintFactor * 0.22) * 100),
    12,
    99
  );
  const gravityStretchScore = clamp(
    Math.round((rimSpaceFactor * 0.62 + gravityAvg * 0.38) * 100),
    5,
    99
  );

  return {
    opennessPct,
    bestCorridorPoints: bestPath,
    paintDefenders,
    avgDefenderDistFromRim: +avgDefenderDistFromRim.toFixed(1),
    gravityStretchScore,
  };
}

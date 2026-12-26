import {
  BACKBOARD_Y,
  CORNER_THREE_JOIN_Y,
  CORNER_THREE_X_DIST,
  COURT_LENGTH,
  COURT_WIDTH,
  DEEP_THREE_THRESHOLD,
  FT_CIRCLE_RADIUS,
  FT_LINE_Y,
  HOOP_X,
  HOOP_Y,
  LOGO_THREE_THRESHOLD,
  PAINT_HALF_WIDTH,
  RESTRICTED_ARC_RADIUS,
  RIM_RADIUS_FT,
  RIM_Z,
  THREE_ARC_RADIUS,
  dist2D,
} from '../engine/court';
import type { BasketballSimEngine } from '../engine/engine';
import { computePlayerGravity } from '../engine/shooting';
import type {
  CameraMode,
  CourtPlayerState,
  OverlayConfig,
  PlayActionType,
  ShotChartPoint,
  Vec2,
} from '../engine/types';
import { CourtProjection } from './projection';
import { getCachedPlayerAvatar } from './avatarCache';

export interface RenderOptions {
  cameraMode: CameraMode;
  overlays: OverlayConfig;
  shotChartPoints?: ShotChartPoint[];
  opponentPrimaryColor: string;
  opponentAccentColor: string;
  selectedEditSlot?: number | null;
  editMode?: boolean;
  highlightDeepRangeArc?: boolean;
  bottomInsetPx?: number;
}

function drawCourtPoly(ctx: CanvasRenderingContext2D, proj: CourtProjection, pts: Vec2[]): void {
  if (pts.length === 0) return;
  ctx.beginPath();
  pts.forEach((p, idx) => {
    const sp = proj.project(p.x, p.y, 0);
    if (idx === 0) ctx.moveTo(sp.x, sp.y);
    else ctx.lineTo(sp.x, sp.y);
  });
  ctx.closePath();
}

function drawCourtPolyline(ctx: CanvasRenderingContext2D, proj: CourtProjection, pts: Vec2[]): void {
  if (pts.length === 0) return;
  ctx.beginPath();
  pts.forEach((p, idx) => {
    const sp = proj.project(p.x, p.y, 0);
    if (idx === 0) ctx.moveTo(sp.x, sp.y);
    else ctx.lineTo(sp.x, sp.y);
  });
}

function arcPoints(cx: number, cy: number, r: number, aStart: number, aEnd: number, steps = 42): Vec2[] {
  const out: Vec2[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const a = aStart + (aEnd - aStart) * t;
    out.push({ x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r });
  }
  return out;
}

function drawArenaBackdrop(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  isPark: boolean
): void {
  if (isPark) {
    // Unmistakable bright California DAYLIGHT outdoor Campbell Park!
    const horizonY = h * 0.21;

    // Sky dome gradient (deep azure -> crisp sky blue -> warm sunlit horizon)
    const sky = ctx.createLinearGradient(0, 0, 0, horizonY + 18);
    sky.addColorStop(0, '#0284c7');
    sky.addColorStop(0.55, '#38bdf8');
    sky.addColorStop(0.88, '#bae6fd');
    sky.addColorStop(1, '#fef3c7');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, horizonY + 18);

    // Warm golden sun disc + soft halo
    const sunX = w * 0.14;
    const sunY = Math.max(24, horizonY * 0.42);
    const sunHalo = ctx.createRadialGradient(sunX, sunY, 6, sunX, sunY, w * 0.28);
    sunHalo.addColorStop(0, 'rgba(254, 249, 195, 0.96)');
    sunHalo.addColorStop(0.18, 'rgba(253, 224, 71, 0.55)');
    sunHalo.addColorStop(1, 'rgba(251, 191, 36, 0)');
    ctx.fillStyle = sunHalo;
    ctx.fillRect(0, 0, w, horizonY + 40);
    ctx.beginPath();
    ctx.arc(sunX, sunY, Math.max(12, w * 0.032), 0, Math.PI * 2);
    ctx.fillStyle = '#fef9c3';
    ctx.fill();

    // Soft daylight clouds drifting across blue sky
    ctx.fillStyle = 'rgba(255, 255, 255, 0.85)';
    const clouds: [number, number, number][] = [
      [0.36, 0.28, 22],
      [0.41, 0.26, 26],
      [0.46, 0.29, 20],
      [0.74, 0.34, 20],
      [0.79, 0.31, 25],
      [0.84, 0.35, 18],
    ];
    for (const [cx, cy, cr] of clouds) {
      ctx.beginPath();
      ctx.ellipse(w * cx, horizonY * cy, cr * (w / 450), cr * 0.48 * (w / 450), 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Distant Santa Cruz Mountains ridge line
    ctx.beginPath();
    ctx.moveTo(0, horizonY + 8);
    ctx.quadraticCurveTo(w * 0.22, horizonY * 0.56, w * 0.48, horizonY * 0.78);
    ctx.quadraticCurveTo(w * 0.74, horizonY * 0.52, w, horizonY * 0.74);
    ctx.lineTo(w, horizonY + 18);
    ctx.closePath();
    ctx.fillStyle = '#3b6b59';
    ctx.fill();

    // Sunlit green Campbell Park grass lawn surrounding the entire court!
    const lawn = ctx.createLinearGradient(0, horizonY, 0, h);
    lawn.addColorStop(0, '#4d9b44');
    lawn.addColorStop(0.28, '#3f843a');
    lawn.addColorStop(0.65, '#2f6a2f');
    lawn.addColorStop(1, '#225224');
    ctx.fillStyle = lawn;
    ctx.fillRect(0, horizonY, w, h - horizonY);

    // Subtle mowed park grass stripes
    ctx.fillStyle = 'rgba(255, 255, 255, 0.045)';
    for (let y = horizonY; y < h; y += 36) {
      ctx.fillRect(0, y, w, 18);
    }

    // Tan decomposed-granite park walking path running behind the baseline fence
    ctx.fillStyle = '#ccb389';
    ctx.fillRect(0, horizonY - 2, w, Math.max(10, h * 0.032));
    ctx.fillStyle = 'rgba(120, 90, 48, 0.22)';
    ctx.fillRect(0, horizonY + Math.max(8, h * 0.030), w, 2);

    // Lush California oak, evergreen redwood & golden autumn sycamore tree canopy!
    ctx.save();
    const canopies: { cx: number; r: number; dy: number; color: string; trunk?: boolean }[] = [
      { cx: 0.03, r: 0.095, dy: -0.025, color: '#166534', trunk: true },
      { cx: 0.11, r: 0.075, dy: -0.015, color: '#d97706', trunk: true },
      { cx: 0.19, r: 0.072, dy: -0.028, color: '#eab308', trunk: true },
      { cx: 0.28, r: 0.064, dy: -0.012, color: '#15803d', trunk: true },
      { cx: 0.37, r: 0.056, dy: -0.010, color: '#3f6212' },
      { cx: 0.63, r: 0.058, dy: -0.014, color: '#15803d' },
      { cx: 0.72, r: 0.070, dy: -0.026, color: '#b45309', trunk: true },
      { cx: 0.81, r: 0.080, dy: -0.016, color: '#2f6a37', trunk: true },
      { cx: 0.90, r: 0.078, dy: -0.032, color: '#1b5e36', trunk: true },
      { cx: 0.97, r: 0.092, dy: -0.015, color: '#14532d', trunk: true },
    ];
    for (const c of canopies) {
      const rx = Math.max(24, w * c.r);
      const cx = w * c.cx;
      const cy = horizonY + h * c.dy - rx * 0.25;
      if (c.trunk) {
        ctx.fillStyle = '#5c3c24';
        ctx.fillRect(cx - 4, cy + rx * 0.2, 8, Math.max(12, horizonY - cy + 4));
      }
      ctx.beginPath();
      ctx.arc(cx, cy, rx * 0.68, 0, Math.PI * 2);
      ctx.fillStyle = c.color;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(cx - rx * 0.16, cy - rx * 0.16, rx * 0.42, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(255, 255, 200, 0.18)';
      ctx.fill();
    }

    // Galvanized chain-link park perimeter fence along the back edge of the court pad
    const fenceTop = horizonY - Math.max(22, h * 0.048);
    const fenceBot = horizonY + Math.max(10, h * 0.025);
    ctx.strokeStyle = 'rgba(241, 245, 249, 0.40)';
    ctx.lineWidth = 1;
    const fh = fenceBot - fenceTop;
    for (let x = -fh; x < w + fh; x += 12) {
      ctx.beginPath();
      ctx.moveTo(x, fenceTop);
      ctx.lineTo(x + fh, fenceBot);
      ctx.moveTo(x + fh, fenceTop);
      ctx.lineTo(x, fenceBot);
      ctx.stroke();
    }
    ctx.strokeStyle = '#cbd5e1';
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    ctx.moveTo(0, fenceTop);
    ctx.lineTo(w, fenceTop);
    ctx.stroke();
    for (let px = w * 0.06; px <= w * 0.96; px += w * 0.18) {
      ctx.beginPath();
      ctx.moveTo(px, fenceTop);
      ctx.lineTo(px, fenceBot + 2);
      ctx.stroke();
    }

    // Two classic dark park lampposts
    for (const lx of [w * 0.24, w * 0.76]) {
      ctx.strokeStyle = '#1e293b';
      ctx.lineWidth = 2.8;
      ctx.beginPath();
      ctx.moveTo(lx, horizonY + 8);
      ctx.lineTo(lx, horizonY * 0.25);
      ctx.lineTo(lx + (lx < w * 0.5 ? 10 : -10), horizonY * 0.23);
      ctx.stroke();
      const lampX = lx + (lx < w * 0.5 ? 10 : -10);
      ctx.fillStyle = '#fef08a';
      ctx.beginPath();
      ctx.arc(lampX, horizonY * 0.24, 3.6, 0, Math.PI * 2);
      ctx.fill();
    }

    // Side park wooden benches & blue water cooler nestled on the grass outside court sidelines
    ctx.fillStyle = '#854d27';
    ctx.fillRect(w * 0.015, h * 0.48, Math.max(8, w * 0.018), h * 0.14);
    ctx.fillRect(w * 0.968, h * 0.48, Math.max(8, w * 0.018), h * 0.14);
    ctx.fillStyle = '#0284c7';
    ctx.beginPath();
    ctx.arc(w * 0.976, h * 0.44, 6.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#f8fafc';
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();
  } else {
    // Majestic 2K indoor arena lighting.
    const bg = ctx.createLinearGradient(0, 0, 0, h);
    bg.addColorStop(0, '#070a12');
    bg.addColorStop(0.25, '#111827');
    bg.addColorStop(1, '#060911');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // Subtle stadium spotlight glow
    const spot = ctx.createRadialGradient(w * 0.5, h * 0.36, 20, w * 0.5, h * 0.42, w * 0.58);
    spot.addColorStop(0, 'rgba(254, 243, 199, 0.11)');
    spot.addColorStop(0.55, 'rgba(220, 38, 38, 0.05)');
    spot.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = spot;
    ctx.fillRect(0, 0, w, h);
  }
}

function drawCourtSurface(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  isPark: boolean,
  showDeepRings: boolean
): void {
  // Apron border
  drawCourtPoly(ctx, proj, [
    { x: -2.4, y: -1.6 },
    { x: COURT_WIDTH + 2.4, y: -1.6 },
    { x: COURT_WIDTH + 2.4, y: COURT_LENGTH + 1.8 },
    { x: -2.4, y: COURT_LENGTH + 1.8 },
  ]);
  ctx.fillStyle = isPark ? '#a8b0b8' : '#18181b';
  ctx.fill();
  ctx.strokeStyle = isPark ? 'rgba(71, 85, 105, 0.55)' : 'rgba(220, 38, 38, 0.45)';
  ctx.lineWidth = 2;
  ctx.stroke();

  // Main playable court floor
  const courtBounds: Vec2[] = [
    { x: 0, y: 0 },
    { x: COURT_WIDTH, y: 0 },
    { x: COURT_WIDTH, y: COURT_LENGTH },
    { x: 0, y: COURT_LENGTH },
  ];
  drawCourtPoly(ctx, proj, courtBounds);
  ctx.save();
  ctx.clip();

  const pTop = proj.project(25, 0);
  const pBot = proj.project(25, COURT_LENGTH);
  const floorGrad = ctx.createLinearGradient(0, pTop.y, 0, pBot.y);
  if (isPark) {
    // Signature sunlit Campbell Park forest-emerald outdoor acrylic court!
    floorGrad.addColorStop(0, '#30806b');
    floorGrad.addColorStop(0.52, '#276b59');
    floorGrad.addColorStop(1, '#1e584a');
  } else {
    // Majestic 2K warm maple hardwood
    floorGrad.addColorStop(0, '#b57b42');
    floorGrad.addColorStop(0.45, '#c99053');
    floorGrad.addColorStop(1, '#a9713a');
  }
  ctx.fillStyle = floorGrad;
  ctx.fill();

  if (isPark) {
    // Subtle asphalt speckle & weathered court texture bands
    ctx.fillStyle = 'rgba(255, 255, 255, 0.025)';
    for (let i = 0; i < 180; i++) {
      const rx = (i * 37.3) % COURT_WIDTH;
      const ry = (i * 19.7) % COURT_LENGTH;
      const sp = proj.project(rx, ry);
      ctx.fillRect(sp.x, sp.y, 1.5, 1.5);
    }
    // Warm diagonal park shadow
    const sh = proj.project(0, 0);
    const sh2 = proj.project(26, 22);
    ctx.fillStyle = 'rgba(15, 23, 42, 0.14)';
    ctx.beginPath();
    ctx.moveTo(sh.x - 40, sh.y);
    ctx.lineTo(sh2.x, sh.y);
    ctx.lineTo(sh.x + 90, sh2.y + 80);
    ctx.lineTo(sh.x - 40, sh2.y + 80);
    ctx.closePath();
    ctx.fill();
  } else {
    // Maple plank lines running lengthwise along y
    ctx.strokeStyle = 'rgba(72, 41, 14, 0.14)';
    ctx.lineWidth = 1;
    for (let x = 0; x <= COURT_WIDTH; x += 1.66) {
      drawCourtPolyline(ctx, proj, [
        { x, y: 0 },
        { x, y: COURT_LENGTH },
      ]);
      ctx.stroke();
    }
    // Arena gloss sheen
    const sheen = ctx.createRadialGradient(
      proj.project(25, 20).x,
      proj.project(25, 20).y,
      10,
      proj.project(25, 20).x,
      proj.project(25, 20).y,
      proj.width * 0.48
    );
    sheen.addColorStop(0, 'rgba(255, 250, 235, 0.16)');
    sheen.addColorStop(1, 'rgba(255, 250, 235, 0)');
    ctx.fillStyle = sheen;
    ctx.fillRect(0, 0, proj.width, proj.height);
  }

  // Painted key / lane
  drawCourtPoly(ctx, proj, [
    { x: HOOP_X - PAINT_HALF_WIDTH, y: 0 },
    { x: HOOP_X + PAINT_HALF_WIDTH, y: 0 },
    { x: HOOP_X + PAINT_HALF_WIDTH, y: FT_LINE_Y },
    { x: HOOP_X - PAINT_HALF_WIDTH, y: FT_LINE_Y },
  ]);
  ctx.fillStyle = isPark ? 'rgba(234, 88, 12, 0.62)' : 'rgba(153, 27, 27, 0.78)';
  ctx.fill();

  // Midcourt Campbell United crest stamp
  const mid = proj.project(25, 42.5);
  ctx.save();
  ctx.translate(mid.x, mid.y);
  ctx.scale(1, proj.cameraMode === 'broadcast_25d' ? 0.56 : 1);
  ctx.beginPath();
  ctx.arc(0, 0, mid.scale * 4.4, 0, Math.PI * 2);
  ctx.fillStyle = isPark ? 'rgba(249, 115, 22, 0.22)' : 'rgba(185, 28, 28, 0.28)';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = isPark ? 'rgba(251, 191, 36, 0.6)' : 'rgba(255, 255, 255, 0.48)';
  ctx.stroke();
  ctx.fillStyle = isPark ? 'rgba(255, 247, 237, 0.78)' : 'rgba(255, 255, 255, 0.68)';
  ctx.font = `800 ${Math.max(10, Math.round(mid.scale * 2.1))}px "Barlow Condensed", sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(isPark ? 'CP' : 'CU', 0, 1);
  ctx.restore();

  // Subtle dashed Deep Range arcs (27 ft & 30 ft Logo Range!)
  if (showDeepRings) {
    const deepAngle = 0.22;
    ctx.save();
    ctx.setLineDash([7, 7]);
    // 26ft+ Deep Zone subtle wash band
    drawCourtPolyline(
      ctx,
      proj,
      arcPoints(HOOP_X, HOOP_Y, DEEP_THREE_THRESHOLD, deepAngle, Math.PI - deepAngle, 48)
    );
    ctx.strokeStyle = isPark ? 'rgba(251, 191, 36, 0.52)' : 'rgba(245, 158, 11, 0.58)';
    ctx.lineWidth = 1.6;
    ctx.stroke();

    drawCourtPolyline(
      ctx,
      proj,
      arcPoints(HOOP_X, HOOP_Y, LOGO_THREE_THRESHOLD, 0.48, Math.PI - 0.48, 44)
    );
    ctx.strokeStyle = isPark ? 'rgba(248, 250, 252, 0.35)' : 'rgba(251, 113, 133, 0.48)';
    ctx.lineWidth = 1.3;
    ctx.stroke();
    ctx.restore();

    // Small floor range callouts
    const l26 = proj.project(25, HOOP_Y + DEEP_THREE_THRESHOLD + 0.65);
    ctx.save();
    ctx.font = `700 ${Math.max(9, Math.round(l26.scale * 0.95))}px "JetBrains Mono", monospace`;
    ctx.textAlign = 'center';
    ctx.fillStyle = isPark ? 'rgba(254, 243, 199, 0.72)' : 'rgba(254, 215, 170, 0.78)';
    ctx.fillText('26 FT DEEP', l26.x, l26.y);

    const l30 = proj.project(25, HOOP_Y + LOGO_THREE_THRESHOLD + 0.65);
    ctx.fillStyle = isPark ? 'rgba(241, 245, 249, 0.65)' : 'rgba(253, 164, 175, 0.75)';
    ctx.fillText('30 FT LOGO', l30.x, l30.y);
    ctx.restore();
  }

  // Court lines (crisp white in Majestic, warm chalk-cream in Campbell Park)
  const lineCol = isPark ? 'rgba(254, 249, 231, 0.86)' : 'rgba(255, 255, 255, 0.90)';
  ctx.strokeStyle = lineCol;
  ctx.lineWidth = isPark ? 2.4 : 2.3;

  // Lane outline
  drawCourtPoly(ctx, proj, [
    { x: HOOP_X - PAINT_HALF_WIDTH, y: 0 },
    { x: HOOP_X + PAINT_HALF_WIDTH, y: 0 },
    { x: HOOP_X + PAINT_HALF_WIDTH, y: FT_LINE_Y },
    { x: HOOP_X - PAINT_HALF_WIDTH, y: FT_LINE_Y },
  ]);
  ctx.stroke();

  // Free throw circle (bottom solid, top dashed)
  drawCourtPolyline(ctx, proj, arcPoints(HOOP_X, FT_LINE_Y, FT_CIRCLE_RADIUS, 0, Math.PI, 32));
  ctx.stroke();
  ctx.save();
  ctx.setLineDash([5, 5]);
  drawCourtPolyline(ctx, proj, arcPoints(HOOP_X, FT_LINE_Y, FT_CIRCLE_RADIUS, Math.PI, Math.PI * 2, 32));
  ctx.stroke();
  ctx.restore();

  // Restricted area arc
  drawCourtPolyline(ctx, proj, arcPoints(HOOP_X, HOOP_Y, RESTRICTED_ARC_RADIUS, 0, Math.PI, 24));
  ctx.stroke();

  // Official 3PT line (corners + arc)
  const leftJoinAngle = Math.atan2(CORNER_THREE_JOIN_Y - HOOP_Y, -CORNER_THREE_X_DIST);
  const rightJoinAngle = Math.atan2(CORNER_THREE_JOIN_Y - HOOP_Y, CORNER_THREE_X_DIST);
  drawCourtPolyline(ctx, proj, [
    { x: HOOP_X - CORNER_THREE_X_DIST, y: 0 },
    { x: HOOP_X - CORNER_THREE_X_DIST, y: CORNER_THREE_JOIN_Y },
  ]);
  ctx.stroke();
  drawCourtPolyline(ctx, proj, [
    { x: HOOP_X + CORNER_THREE_X_DIST, y: 0 },
    { x: HOOP_X + CORNER_THREE_X_DIST, y: CORNER_THREE_JOIN_Y },
  ]);
  ctx.stroke();
  drawCourtPolyline(
    ctx,
    proj,
    arcPoints(HOOP_X, HOOP_Y, THREE_ARC_RADIUS, rightJoinAngle, leftJoinAngle, 56)
  );
  ctx.stroke();

  ctx.restore();

  // Outer sideline/baseline stroke
  drawCourtPoly(ctx, proj, courtBounds);
  ctx.strokeStyle = lineCol;
  ctx.lineWidth = 2.6;
  ctx.stroke();

  // Baseline text
  const baseText = proj.project(25, 0.9);
  ctx.save();
  ctx.font = `800 ${Math.max(9, Math.round(baseText.scale * 1.1))}px "Barlow Condensed", sans-serif`;
  ctx.fillStyle = isPark ? 'rgba(255, 237, 213, 0.72)' : 'rgba(254, 202, 202, 0.78)';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(isPark ? 'CAMPBELL PARK • OUTDOOR COURTS' : 'CAMPBELL UNITED • MAJESTIC LEAGUE', baseText.x, baseText.y - 10);
  ctx.restore();
}

function drawGravityOverlays(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  engine: BasketballSimEngine
): void {
  for (let i = 0; i < engine.offense.length; i++) {
    const off = engine.offense[i];
    const def = engine.defense.find((d) => d.assignmentIdx === off.slotIndex) ?? engine.defense[i];
    const grav = computePlayerGravity(off.roster.attributes, off.pos);

    if (grav.gravity < 0.25) continue;

    // Translucent radial gravity ring under shooter
    const sp = proj.project(off.pos.x, off.pos.y, 0);
    const rx = sp.scale * grav.gravityRadiusFt * 0.62;
    const ry = rx * (proj.cameraMode === 'broadcast_25d' ? 0.50 : 1.0);

    const grad = ctx.createRadialGradient(sp.x, sp.y, rx * 0.12, sp.x, sp.y, rx);
    const high = grav.gravity >= 0.68;
    grad.addColorStop(0, high ? 'rgba(245, 158, 11, 0.30)' : 'rgba(56, 189, 248, 0.18)');
    grad.addColorStop(0.7, high ? 'rgba(245, 158, 11, 0.10)' : 'rgba(56, 189, 248, 0.05)');
    grad.addColorStop(1, 'rgba(245, 158, 11, 0)');

    ctx.save();
    ctx.beginPath();
    ctx.ellipse(sp.x, sp.y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();

    // Dashed tether line connecting high-gravity shooter to pulled defender
    if (def && high) {
      const dp = proj.project(def.pos.x, def.pos.y, 0);
      ctx.beginPath();
      ctx.setLineDash([4, 4]);
      ctx.moveTo(sp.x, sp.y);
      ctx.lineTo(dp.x, dp.y);
      ctx.strokeStyle = 'rgba(251, 191, 36, 0.45)';
      ctx.lineWidth = 1.4;
      ctx.stroke();
    }
    ctx.restore();
  }
}

function drawDrivingLaneCorridor(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  engine: BasketballSimEngine
): void {
  const lane = engine.drivingLane;
  if (!lane.bestCorridorPoints || lane.bestCorridorPoints.length < 2) return;

  const pct = lane.opennessPct;
  const color =
    pct >= 62
      ? 'rgba(34, 197, 94, 0.32)'
      : pct >= 42
        ? 'rgba(245, 158, 11, 0.28)'
        : 'rgba(239, 68, 68, 0.28)';
  const edge =
    pct >= 62
      ? 'rgba(74, 222, 128, 0.72)'
      : pct >= 42
        ? 'rgba(251, 191, 36, 0.68)'
        : 'rgba(248, 113, 113, 0.68)';

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Wide corridor ribbon
  drawCourtPolyline(ctx, proj, lane.bestCorridorPoints);
  ctx.strokeStyle = color;
  ctx.lineWidth = Math.max(18, proj.project(25, 18).scale * 3.2);
  ctx.stroke();

  // Animated directional dashes
  ctx.setLineDash([10, 9]);
  ctx.lineDashOffset = -engine.simTime * 28;
  drawCourtPolyline(ctx, proj, lane.bestCorridorPoints);
  ctx.strokeStyle = edge;
  ctx.lineWidth = 2.6;
  ctx.stroke();

  // Small pill label at midpoint
  const mid = lane.bestCorridorPoints[lane.bestCorridorPoints.length === 3 ? 1 : 0];
  const target = lane.bestCorridorPoints[lane.bestCorridorPoints.length - 1];
  const lp = proj.project((mid.x + target.x) * 0.5, (mid.y + target.y) * 0.5, 0.2);
  ctx.setLineDash([]);
  ctx.fillStyle = 'rgba(15, 23, 42, 0.85)';
  ctx.beginPath();
  ctx.roundRect(lp.x - 36, lp.y - 10, 72, 20, 10);
  ctx.fill();
  ctx.strokeStyle = edge;
  ctx.lineWidth = 1.2;
  ctx.stroke();
  ctx.fillStyle = '#f8fafc';
  ctx.font = '700 10px "JetBrains Mono", monospace';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(`LANE ${pct}%`, lp.x, lp.y + 0.5);
  ctx.restore();
}

function actionColor(action: PlayActionType): string {
  switch (action) {
    case 'deep_spot':
    case 'pop':
    case 'flare':
      return '#f59e0b';
    case 'screen':
      return '#38bdf8';
    case 'drive':
    case 'roll':
      return '#4ade80';
    case 'cut':
      return '#e879f9';
    default:
      return '#f8fafc';
  }
}

function drawPlayArt(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  engine: BasketballSimEngine,
  selectedEditSlot: number | null | undefined,
  editMode: boolean
): void {
  const play = engine.activePlay;
  ctx.save();
  for (const track of play.tracks) {
    const isSelected = editMode && selectedEditSlot === track.slotIndex;
    const alpha = editMode ? (isSelected ? 1.0 : 0.62) : 0.72;
    ctx.globalAlpha = alpha;

    let prev = track.startPos;
    for (let i = 0; i < track.waypoints.length; i++) {
      const wp = track.waypoints[i];
      const p1 = proj.project(prev.x, prev.y, 0.05);
      const p2 = proj.project(wp.pos.x, wp.pos.y, 0.05);
      const col = actionColor(wp.action);

      ctx.beginPath();
      if (wp.action === 'flare' || wp.action === 'pop' || wp.action === 'spot' || wp.action === 'deep_spot') {
        ctx.setLineDash([6, 5]);
      } else {
        ctx.setLineDash([]);
      }
      ctx.moveTo(p1.x, p1.y);
      ctx.lineTo(p2.x, p2.y);
      ctx.strokeStyle = col;
      ctx.lineWidth = isSelected ? 3.2 : 2.1;
      ctx.stroke();

      // End symbol: T-bar for screen, arrow for movement
      ctx.setLineDash([]);
      const angle = Math.atan2(p2.y - p1.y, p2.x - p1.x);
      if (wp.action === 'screen') {
        const bar = 11;
        ctx.beginPath();
        ctx.moveTo(p2.x - Math.sin(angle) * bar, p2.y + Math.cos(angle) * bar);
        ctx.lineTo(p2.x + Math.sin(angle) * bar, p2.y - Math.cos(angle) * bar);
        ctx.strokeStyle = col;
        ctx.lineWidth = 3.5;
        ctx.stroke();
      } else if (dist2D(prev, wp.pos) > 1.2) {
        const ah = 8;
        ctx.beginPath();
        ctx.moveTo(p2.x, p2.y);
        ctx.lineTo(p2.x - Math.cos(angle - 0.5) * ah, p2.y - Math.sin(angle - 0.5) * ah);
        ctx.lineTo(p2.x - Math.cos(angle + 0.5) * ah, p2.y - Math.sin(angle + 0.5) * ah);
        ctx.closePath();
        ctx.fillStyle = col;
        ctx.fill();
      }

      if (editMode) {
        ctx.beginPath();
        ctx.arc(p2.x, p2.y, isSelected ? 8 : 5.5, 0, Math.PI * 2);
        ctx.fillStyle = '#0f172a';
        ctx.fill();
        ctx.strokeStyle = col;
        ctx.lineWidth = 2.2;
        ctx.stroke();
        if (wp.label) {
          ctx.fillStyle = '#f8fafc';
          ctx.font = '600 9px "Inter", sans-serif';
          ctx.textAlign = 'center';
          ctx.fillText(wp.label, p2.x, p2.y - 12);
        }
      }

      prev = wp.pos;
    }

    if (editMode) {
      const sp = proj.project(track.startPos.x, track.startPos.y, 0.05);
      ctx.beginPath();
      ctx.arc(sp.x, sp.y, isSelected ? 10 : 7, 0, Math.PI * 2);
      ctx.strokeStyle = isSelected ? '#fef08a' : '#ffffff';
      ctx.lineWidth = isSelected ? 2.8 : 1.6;
      ctx.stroke();
    }
  }
  ctx.restore();
}

function drawShotChartOverlay(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  points: ShotChartPoint[]
): void {
  ctx.save();
  for (const s of points) {
    const p = proj.project(s.x, s.y, 0.08);
    if (s.made) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, s.isDeepThree ? 5.2 : 4.2, 0, Math.PI * 2);
      ctx.fillStyle = s.isDeepThree ? 'rgba(251, 191, 36, 0.86)' : 'rgba(34, 197, 94, 0.82)';
      ctx.fill();
      ctx.strokeStyle = 'rgba(15, 23, 42, 0.75)';
      ctx.lineWidth = 1;
      ctx.stroke();
    } else {
      const r = 3.5;
      ctx.beginPath();
      ctx.moveTo(p.x - r, p.y - r);
      ctx.lineTo(p.x + r, p.y + r);
      ctx.moveTo(p.x + r, p.y - r);
      ctx.lineTo(p.x - r, p.y + r);
      ctx.strokeStyle = s.isDeepThree ? 'rgba(249, 115, 22, 0.75)' : 'rgba(239, 68, 68, 0.70)';
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }
  }
  ctx.restore();
}

function drawHoop(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  engine: BasketballSimEngine,
  isPark: boolean
): void {
  const shake = engine.rimShakeTimer > 0 ? Math.sin(engine.rimShakeTimer * 55) * 2.8 : 0;
  const basePole = proj.project(HOOP_X, BACKBOARD_Y - 1.2, 0);
  const topPole = proj.project(HOOP_X, BACKBOARD_Y - 0.3, RIM_Z + 1.8);

  // Stanchion pole (curved grey gooseneck outdoor pole in Campbell Park!)
  ctx.save();
  ctx.strokeStyle = isPark ? '#64748b' : '#334155';
  ctx.lineWidth = Math.max(5, basePole.scale * 0.65);
  ctx.beginPath();
  if (isPark) {
    const midBend = proj.project(HOOP_X, BACKBOARD_Y - 1.5, RIM_Z + 0.6);
    ctx.moveTo(basePole.x, basePole.y);
    ctx.quadraticCurveTo(midBend.x, midBend.y - 8, topPole.x, topPole.y);
  } else {
    ctx.moveTo(basePole.x, basePole.y);
    ctx.lineTo(topPole.x, topPole.y);
  }
  ctx.stroke();

  // Backboard (fan-shaped outdoor steel/fiberglass backboard in Campbell Park)
  const bbL = proj.project(HOOP_X - 3.0, BACKBOARD_Y, RIM_Z + 2.8);
  const bbR = proj.project(HOOP_X + 3.0, BACKBOARD_Y, RIM_Z + 2.8);
  const bbBL = proj.project(HOOP_X - 3.0, BACKBOARD_Y, RIM_Z - 0.3);
  const bbBR = proj.project(HOOP_X + 3.0, BACKBOARD_Y, RIM_Z - 0.3);

  ctx.beginPath();
  if (isPark) {
    const bbApex = proj.project(HOOP_X, BACKBOARD_Y, RIM_Z + 3.45);
    ctx.moveTo(bbBL.x + shake, bbBL.y);
    ctx.lineTo(bbL.x + shake, bbL.y + 6);
    ctx.quadraticCurveTo(bbApex.x + shake, bbApex.y - 4, bbR.x + shake, bbR.y + 6);
    ctx.lineTo(bbBR.x + shake, bbBR.y);
  } else {
    ctx.moveTo(bbL.x + shake, bbL.y);
    ctx.lineTo(bbR.x + shake, bbR.y);
    ctx.lineTo(bbBR.x + shake, bbBR.y);
    ctx.lineTo(bbBL.x + shake, bbBL.y);
  }
  ctx.closePath();
  ctx.fillStyle = isPark ? 'rgba(226, 232, 240, 0.80)' : 'rgba(226, 232, 240, 0.28)';
  ctx.fill();
  ctx.strokeStyle = isPark ? '#1e293b' : '#f8fafc';
  ctx.lineWidth = 2.4;
  ctx.stroke();

  // Shooter's square
  const sqL = proj.project(HOOP_X - 0.9, BACKBOARD_Y, RIM_Z + 1.3);
  const sqR = proj.project(HOOP_X + 0.9, BACKBOARD_Y, RIM_Z + 1.3);
  const sqBL = proj.project(HOOP_X - 0.9, BACKBOARD_Y, RIM_Z);
  const sqBR = proj.project(HOOP_X + 0.9, BACKBOARD_Y, RIM_Z);
  ctx.beginPath();
  ctx.moveTo(sqL.x + shake, sqL.y);
  ctx.lineTo(sqR.x + shake, sqR.y);
  ctx.lineTo(sqBR.x + shake, sqBR.y);
  ctx.lineTo(sqBL.x + shake, sqBL.y);
  ctx.closePath();
  ctx.strokeStyle = isPark ? '#f97316' : '#ef4444';
  ctx.lineWidth = 1.6;
  ctx.stroke();

  // Rim
  const rim = proj.project(HOOP_X, HOOP_Y, RIM_Z);
  const rimRx = rim.scale * RIM_RADIUS_FT * 1.45;
  const rimRy = rimRx * (proj.cameraMode === 'broadcast_25d' ? 0.56 : 0.92);

  // Net mesh (nylon in Majestic, silver chain-net in Campbell Park!)
  const swish = engine.netSwishTimer > 0 ? Math.sin(engine.netSwishTimer * 28) * 5.0 * (engine.netSwishTimer / 0.72) : 0;
  const netH = rim.scale * 1.75;
  ctx.strokeStyle = isPark ? 'rgba(203, 213, 225, 0.88)' : 'rgba(255, 255, 255, 0.82)';
  ctx.lineWidth = isPark ? 1.35 : 1.1;
  for (let i = -3; i <= 3; i++) {
    const topX = rim.x + shake + (i / 3) * rimRx * 0.92;
    const botX = rim.x + shake + swish + (i / 3) * rimRx * 0.52;
    ctx.beginPath();
    ctx.moveTo(topX, rim.y);
    ctx.lineTo(botX, rim.y + netH);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(rim.x + shake - rimRx * 0.72 + swish * 0.4, rim.y + netH * 0.52);
  ctx.lineTo(rim.x + shake + rimRx * 0.72 + swish * 0.4, rim.y + netH * 0.52);
  ctx.stroke();

  ctx.beginPath();
  ctx.ellipse(rim.x + shake, rim.y, rimRx, rimRy, 0, 0, Math.PI * 2);
  ctx.strokeStyle = '#ea580c';
  ctx.lineWidth = 3.0;
  ctx.stroke();
  ctx.restore();
}

function drawPlayer(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  p: CourtPlayerState,
  engine: BasketballSimEngine,
  opts: RenderOptions
): void {
  const ground = proj.project(p.pos.x, p.pos.y, 0);
  const s = ground.scale;
  const isOff = p.team === 'offense';
  const isCtrl = engine.mode === 'playable' && engine.controlledPlayerId === p.id;
  const hasBall = engine.ball.holderId === p.id;
  const jerseyCol = isOff ? '#b91c1c' : opts.opponentPrimaryColor;
  const trimCol = isOff ? '#fef3c7' : opts.opponentAccentColor;

  ctx.save();

  // Floor contact shadow
  ctx.beginPath();
  ctx.ellipse(
    ground.x,
    ground.y + 1,
    s * 1.15,
    s * (proj.cameraMode === 'broadcast_25d' ? 0.52 : 0.95),
    0,
    0,
    Math.PI * 2
  );
  ctx.fillStyle = 'rgba(0, 0, 0, 0.36)';
  ctx.fill();

  // Controlled / Ball-handler / Selected Edit ring
  if (isCtrl || hasBall || (opts.editMode && opts.selectedEditSlot === p.slotIndex && isOff)) {
    const pulse = isCtrl ? 1 + Math.sin(engine.simTime * 8) * 0.06 : 1;
    ctx.beginPath();
    ctx.ellipse(
      ground.x,
      ground.y,
      s * 1.85 * pulse,
      s * (proj.cameraMode === 'broadcast_25d' ? 0.85 : 1.55) * pulse,
      0,
      0,
      Math.PI * 2
    );
    ctx.strokeStyle = isCtrl ? '#facc15' : '#ffffff';
    ctx.lineWidth = isCtrl ? 2.8 : 1.8;
    ctx.stroke();
  }

  // Screen active shield indicator
  if (p.screenActive) {
    ctx.beginPath();
    ctx.ellipse(
      ground.x,
      ground.y,
      s * 2.1,
      s * (proj.cameraMode === 'broadcast_25d' ? 1.0 : 1.8),
      0,
      0,
      Math.PI * 2
    );
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2.6;
    ctx.setLineDash([5, 4]);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Player body in 2.5D upright OR 2D top-down avatar disc
  if (proj.cameraMode === 'tactical_2d') {
    const r = Math.max(12, s * 1.38);
    const avatarImg = getCachedPlayerAvatar(p.roster, !isOff);
    ctx.beginPath();
    ctx.arc(ground.x, ground.y, r, 0, Math.PI * 2);
    ctx.fillStyle = jerseyCol;
    ctx.fill();

    if (avatarImg) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(ground.x, ground.y, r - 1.5, 0, Math.PI * 2);
      ctx.clip();
      ctx.drawImage(avatarImg, ground.x - r, ground.y - r, r * 2, r * 2);
      ctx.restore();
    } else {
      ctx.fillStyle = '#ffffff';
      ctx.font = `800 ${Math.max(10, Math.round(r * 0.92))}px "Barlow Condensed", sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(p.roster.jersey, ground.x, ground.y + 0.5);
    }

    ctx.beginPath();
    ctx.arc(ground.x, ground.y, r, 0, Math.PI * 2);
    ctx.lineWidth = isCtrl ? 2.8 : 2.1;
    ctx.strokeStyle = isCtrl ? '#facc15' : trimCol;
    ctx.stroke();

    // Small jersey number badge on rim when portrait is drawn
    if (avatarImg) {
      ctx.fillStyle = jerseyCol;
      ctx.beginPath();
      ctx.roundRect(ground.x + r * 0.25, ground.y + r * 0.25, 16, 12, 4);
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.font = '800 8px "JetBrains Mono", monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(p.roster.jersey, ground.x + r * 0.25 + 8, ground.y + r * 0.25 + 6.5);
    }
  } else {
    const bio = p.roster.biometrics;
    // Authentic custom height & build proportions (5'9" guard vs 6'4" big!)
    const hScale = Math.max(0.82, Math.min(1.22, 0.85 + ((bio.heightInches - 68) / 14) * 0.30));
    const wScale =
      bio.buildType === 'power'
        ? 1.14
        : bio.buildType === 'stocky'
          ? 1.12
          : bio.buildType === 'lean'
            ? 0.92
            : 1.0;

    const lift = p.jumpHeight * s * 0.96;
    const baseY = ground.y - lift;
    const bob = Math.abs(Math.sin(p.stridePhase)) * s * 0.22;
    const legSwing = Math.sin(p.stridePhase) * s * 0.36;

    // Legs & signature sneakers
    const footY = baseY;
    const hipY = baseY - s * 2.1 * hScale;
    ctx.lineCap = 'round';
    ctx.lineWidth = Math.max(3, s * 0.44 * wScale);
    ctx.strokeStyle = bio.skinTone;

    ctx.beginPath();
    ctx.moveTo(ground.x - s * 0.42 * wScale, hipY);
    ctx.lineTo(ground.x - s * 0.48 * wScale - legSwing * 0.4, footY - s * 0.25);
    ctx.moveTo(ground.x + s * 0.42 * wScale, hipY);
    ctx.lineTo(ground.x + s * 0.48 * wScale + legSwing * 0.4, footY - s * 0.25);
    ctx.stroke();

    // Signature sleeves / knee braces grounded in CU player biometrics
    const acc = bio.accessoryTag;
    if (acc === 'blue_sleeves') {
      ctx.strokeStyle = '#2563eb';
      ctx.lineWidth = Math.max(3.4, s * 0.48 * wScale);
      ctx.beginPath();
      ctx.moveTo(ground.x - s * 0.44 * wScale, hipY + s * 0.55 * hScale);
      ctx.lineTo(ground.x - s * 0.46 * wScale, hipY + s * 1.15 * hScale);
      ctx.moveTo(ground.x + s * 0.44 * wScale, hipY + s * 0.55 * hScale);
      ctx.lineTo(ground.x + s * 0.46 * wScale, hipY + s * 1.15 * hScale);
      ctx.stroke();
    } else if (acc === 'white_left_sleeve') {
      ctx.strokeStyle = '#f8fafc';
      ctx.lineWidth = Math.max(3.4, s * 0.48 * wScale);
      ctx.beginPath();
      ctx.moveTo(ground.x - s * 0.44 * wScale, hipY + s * 0.45 * hScale);
      ctx.lineTo(ground.x - s * 0.46 * wScale, hipY + s * 1.25 * hScale);
      ctx.stroke();
    } else if (acc === 'black_right_brace') {
      ctx.strokeStyle = '#0f172a';
      ctx.lineWidth = Math.max(3.6, s * 0.50 * wScale);
      ctx.beginPath();
      ctx.moveTo(ground.x + s * 0.44 * wScale, hipY + s * 0.65 * hScale);
      ctx.lineTo(ground.x + s * 0.46 * wScale, hipY + s * 1.20 * hScale);
      ctx.stroke();
    }

    // Shoes
    ctx.fillStyle = bio.shoeColor;
    ctx.beginPath();
    ctx.ellipse(ground.x - s * 0.5 * wScale - legSwing * 0.4, footY, s * 0.36, s * 0.19, 0, 0, Math.PI * 2);
    ctx.ellipse(ground.x + s * 0.5 * wScale + legSwing * 0.4, footY, s * 0.36, s * 0.19, 0, 0, Math.PI * 2);
    ctx.fill();

    // Shorts (Archer ink outline)
    ctx.fillStyle = isOff ? '#111827' : '#0f172a';
    ctx.beginPath();
    ctx.roundRect(
      ground.x - s * 0.82 * wScale,
      hipY - s * 0.65 * hScale - bob,
      s * 1.64 * wScale,
      s * 1.05 * hScale,
      3
    );
    ctx.fill();
    ctx.strokeStyle = '#0b1120';
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Jersey torso (Archer ink outline + trim stripe)
    const torsoH = s * 2.05 * hScale;
    const torsoW = s * 1.76 * wScale;
    const torsoTop = hipY - s * 2.55 * hScale - bob;
    ctx.fillStyle = jerseyCol;
    ctx.beginPath();
    ctx.roundRect(ground.x - torsoW * 0.5, torsoTop, torsoW, torsoH, 4);
    ctx.fill();
    ctx.strokeStyle = '#0b1120';
    ctx.lineWidth = 1.3;
    ctx.stroke();
    ctx.strokeStyle = trimCol;
    ctx.lineWidth = 0.9;
    ctx.beginPath();
    ctx.moveTo(ground.x - torsoW * 0.5 + 1.5, torsoTop + 2);
    ctx.lineTo(ground.x - torsoW * 0.5 + 1.5, torsoTop + torsoH - 2);
    ctx.moveTo(ground.x + torsoW * 0.5 - 1.5, torsoTop + 2);
    ctx.lineTo(ground.x + torsoW * 0.5 - 1.5, torsoTop + torsoH - 2);
    ctx.stroke();

    // Shooting / contest arms — visually raises dominant hand higher on jumper follow-through!
    const armsUp = p.moveType === 'jumpshot' || p.moveType === 'pullup' || p.moveType === 'contest' || p.jumpHeight > 0.4;
    const isLefty = bio.dominantHand === 'L';
    ctx.strokeStyle = bio.skinTone;
    ctx.lineWidth = Math.max(2.6, s * 0.36 * wScale);
    ctx.beginPath();
    if (armsUp) {
      const leftRaise = isLefty ? s * 1.65 * hScale : s * 1.12 * hScale;
      const rightRaise = isLefty ? s * 1.12 * hScale : s * 1.65 * hScale;
      ctx.moveTo(ground.x - torsoW * 0.52, torsoTop + s * 0.3);
      ctx.lineTo(ground.x - (isLefty ? s * 0.36 : s * 0.66), torsoTop - leftRaise);
      ctx.moveTo(ground.x + torsoW * 0.52, torsoTop + s * 0.3);
      ctx.lineTo(ground.x + (isLefty ? s * 0.66 : s * 0.36), torsoTop - rightRaise);
    } else {
      ctx.moveTo(ground.x - torsoW * 0.52, torsoTop + s * 0.35);
      ctx.lineTo(ground.x - torsoW * 0.66, torsoTop + s * 1.45 * hScale);
      ctx.moveTo(ground.x + torsoW * 0.52, torsoTop + s * 0.35);
      ctx.lineTo(ground.x + torsoW * 0.66, torsoTop + s * 1.45 * hScale);
    }
    ctx.stroke();

    // Jersey number
    ctx.fillStyle = '#ffffff';
    ctx.font = `800 ${Math.max(9, Math.round(s * 1.02 * Math.min(1.12, hScale)))}px "Barlow Condensed", sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(p.roster.jersey, ground.x, torsoTop + torsoH * 0.52);

    // Head (with Archer cel ink outline)
    const headR = Math.max(4.5, s * 0.68);
    const headY = torsoTop - s * 0.72;
    ctx.beginPath();
    ctx.arc(ground.x, headY, headR, 0, Math.PI * 2);
    ctx.fillStyle = bio.skinTone;
    ctx.fill();
    ctx.strokeStyle = '#0b1120';
    ctx.lineWidth = 1.25;
    ctx.stroke();

    // Hair style
    ctx.fillStyle = bio.hairColor;
    if (bio.hairStyle === 'bald') {
      ctx.fillStyle = 'rgba(255,255,255,0.28)';
      ctx.beginPath();
      ctx.ellipse(ground.x - headR * 0.25, headY - headR * 0.35, headR * 0.32, headR * 0.16, -0.3, 0, Math.PI * 2);
      ctx.fill();
    } else if (bio.hairStyle === 'curly') {
      // Natural tapered crown curly silhouette (zero side-ear bubbles!)
      ctx.beginPath();
      ctx.moveTo(ground.x - headR * 0.88, headY - headR * 0.18);
      ctx.bezierCurveTo(
        ground.x - headR * 0.92,
        headY - headR * 0.95,
        ground.x - headR * 0.42,
        headY - headR * 1.18,
        ground.x,
        headY - headR * 1.06
      );
      ctx.bezierCurveTo(
        ground.x + headR * 0.42,
        headY - headR * 1.18,
        ground.x + headR * 0.92,
        headY - headR * 0.95,
        ground.x + headR * 0.88,
        headY - headR * 0.18
      );
      ctx.quadraticCurveTo(ground.x, headY - headR * 0.52, ground.x - headR * 0.88, headY - headR * 0.18);
      ctx.closePath();
      ctx.fill();
      ctx.strokeStyle = '#0b1120';
      ctx.lineWidth = 1.1;
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.arc(ground.x, headY - s * 0.16, Math.max(4.2, s * 0.64), Math.PI, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = '#0b1120';
      ctx.lineWidth = 1.1;
      ctx.stroke();
      if (bio.hairStyle === 'bun') {
        ctx.beginPath();
        ctx.arc(ground.x, headY - s * 0.78, Math.max(2.2, s * 0.28), 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
    }

    // Beard rendering
    const beard = bio.beardStyle ?? (bio.hairStyle === 'beard_full' ? 'full' : 'none');
    if (beard === 'full' || beard === 'trimmed') {
      ctx.fillStyle = bio.hairColor;
      ctx.beginPath();
      ctx.arc(
        ground.x,
        headY + headR * 0.25,
        headR * (beard === 'full' ? 0.72 : 0.60),
        0.15,
        Math.PI - 0.15
      );
      ctx.fill();
    }

    // Sports glasses (e.g., Donnie!) — crisp silver rims & light lens tint pop on dark skin
    if (bio.glasses) {
      const lw = Math.max(2.6, headR * 0.48);
      const lh = Math.max(1.8, headR * 0.34);
      const gy = headY - lh * 0.45;
      ctx.strokeStyle = '#cbd5e1';
      ctx.fillStyle = 'rgba(186, 230, 253, 0.42)';
      ctx.lineWidth = Math.max(1.2, s * 0.14);
      ctx.beginPath();
      ctx.rect(ground.x - lw - headR * 0.08, gy, lw, lh);
      ctx.rect(ground.x + headR * 0.08, gy, lw, lh);
      ctx.fill();
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(ground.x - headR * 0.08, gy + lh * 0.45);
      ctx.lineTo(ground.x + headR * 0.08, gy + lh * 0.45);
      ctx.stroke();
    }
  }

  // Name & Icon-Pass Slot tag
  if (opts.overlays.showPlayerNames && isOff) {
    const labelY = ground.y + (proj.cameraMode === 'tactical_2d' ? 19 : 13);
    const hot = p.hotStreak >= 2;
    ctx.font = '700 10px "Inter", sans-serif';
    const text = engine.mode === 'playable' ? `${p.slotIndex + 1}·${p.roster.shortName}` : p.roster.shortName;
    const tw = ctx.measureText(text).width + 10;
    ctx.fillStyle = isCtrl ? 'rgba(245, 158, 11, 0.92)' : hot ? 'rgba(220, 38, 38, 0.92)' : 'rgba(15, 23, 42, 0.78)';
    ctx.beginPath();
    ctx.roundRect(ground.x - tw * 0.5, labelY - 7, tw, 14, 6);
    ctx.fill();
    ctx.fillStyle = isCtrl ? '#0f172a' : '#f8fafc';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, ground.x, labelY);
  }

  // Frozen / Ankle-breaker star tag
  if (p.frozenTimer > 0) {
    const fy = proj.project(p.pos.x, p.pos.y, 7.2);
    ctx.fillStyle = '#fb923c';
    ctx.font = '800 10px "Barlow Condensed", sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('STUNNED', fy.x, fy.y);
  }

  ctx.restore();
}

function drawBall(ctx: CanvasRenderingContext2D, proj: CourtProjection, engine: BasketballSimEngine): void {
  const b = engine.ball;
  const shadow = proj.project(b.pos.x, b.pos.y, 0);
  const ballP = proj.project(b.pos.x, b.pos.y, b.pos.z);
  const r = Math.max(4.5, ballP.scale * 0.46 * (1 + Math.min(0.28, b.pos.z * 0.018)));

  ctx.save();
  // Ground shadow shrinks with height
  const shScale = Math.max(0.35, 1 - b.pos.z / 28);
  ctx.beginPath();
  ctx.ellipse(shadow.x, shadow.y, r * 1.05 * shScale, r * 0.55 * shScale, 0, 0, Math.PI * 2);
  ctx.fillStyle = `rgba(0, 0, 0, ${0.38 * shScale})`;
  ctx.fill();

  // Basketball sphere
  const grad = ctx.createRadialGradient(ballP.x - r * 0.3, ballP.y - r * 0.3, r * 0.1, ballP.x, ballP.y, r);
  grad.addColorStop(0, '#fb923c');
  grad.addColorStop(0.55, '#ea580c');
  grad.addColorStop(1, '#9a3412');
  ctx.beginPath();
  ctx.arc(ballP.x, ballP.y, r, 0, Math.PI * 2);
  ctx.fillStyle = grad;
  ctx.fill();

  // Seam lines
  ctx.strokeStyle = 'rgba(28, 12, 4, 0.72)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(ballP.x - r, ballP.y);
  ctx.lineTo(ballP.x + r, ballP.y);
  ctx.moveTo(ballP.x, ballP.y - r);
  ctx.lineTo(ballP.x, ballP.y + r);
  ctx.stroke();
  ctx.restore();
}

function drawShotMeter(
  ctx: CanvasRenderingContext2D,
  proj: CourtProjection,
  engine: BasketballSimEngine
): void {
  const m = engine.shotMeter;
  if (!m.active && m.feedbackTimer <= 0) return;

  const anchor = proj.project(m.shooterPos.x, m.shooterPos.y, 8.2);
  const cx = anchor.x + 34;
  const cy = anchor.y - 12;

  ctx.save();
  if (m.active) {
    const h = 68;
    const w = 13;
    const top = cy - h * 0.5;

    // Glass capsule track
    ctx.fillStyle = 'rgba(15, 23, 42, 0.90)';
    ctx.beginPath();
    ctx.roundRect(cx - w * 0.5, top, w, h, 7);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.65)';
    ctx.lineWidth = 1.6;
    ctx.stroke();

    // Dynamic green release window
    const gw = Math.max(5, m.greenWidth * h);
    const gCenterY = top + (1 - m.greenCenter) * h;
    ctx.fillStyle = 'rgba(34, 197, 94, 0.88)';
    ctx.beginPath();
    ctx.roundRect(cx - w * 0.5 + 2, gCenterY - gw * 0.5, w - 4, gw, 3);
    ctx.fill();

    // Fill progress bar
    const fillH = Math.min(1, m.progress) * h;
    ctx.fillStyle = m.isDeepThree ? 'rgba(251, 191, 36, 0.88)' : 'rgba(248, 250, 252, 0.85)';
    ctx.beginPath();
    ctx.roundRect(cx - w * 0.5 + 3, top + h - fillH, w - 6, fillH, 3);
    ctx.fill();

    // Indicator notch
    const ny = top + (1 - Math.min(1, m.progress)) * h;
    ctx.fillStyle = '#fef08a';
    ctx.fillRect(cx - w * 0.5 - 3, ny - 1.5, w + 6, 3);

    // Distance & make probability micro tag
    ctx.fillStyle = 'rgba(15, 23, 42, 0.88)';
    ctx.beginPath();
    ctx.roundRect(cx + 12, cy - 16, 62, 32, 6);
    ctx.fill();
    ctx.fillStyle = m.isDeepThree ? '#fbbf24' : '#f8fafc';
    ctx.font = '700 10px "JetBrains Mono", monospace';
    ctx.textAlign = 'left';
    ctx.fillText(`${m.distanceFt} FT`, cx + 17, cy - 4);
    ctx.fillStyle = '#4ade80';
    ctx.fillText(`${m.estimatedMakePct}% EST`, cx + 17, cy + 9);
  } else if (m.feedbackTimer > 0 && m.feedbackText) {
    const col =
      m.releaseQuality === 'green'
        ? '#4ade80'
        : m.releaseQuality === 'good'
          ? '#fbbf24'
          : '#f87171';
    ctx.globalAlpha = Math.min(1, m.feedbackTimer * 1.4);
    ctx.fillStyle = 'rgba(15, 23, 42, 0.9)';
    ctx.font = '800 12px "Barlow Condensed", sans-serif';
    const tw = ctx.measureText(m.feedbackText).width + 16;
    ctx.beginPath();
    ctx.roundRect(cx - tw * 0.5, cy - 22, tw, 22, 11);
    ctx.fill();
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.fillStyle = col;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(m.feedbackText, cx, cy - 11);
  }
  ctx.restore();
}

function drawVfx(ctx: CanvasRenderingContext2D, proj: CourtProjection, engine: BasketballSimEngine): void {
  ctx.save();
  for (const pt of engine.particles) {
    const sp = proj.project(pt.pos.x, pt.pos.y, pt.pos.z);
    ctx.globalAlpha = Math.max(0, pt.timer / pt.maxTimer);
    ctx.fillStyle = pt.color;
    ctx.beginPath();
    ctx.arc(sp.x, sp.y, pt.size, 0, Math.PI * 2);
    ctx.fill();
  }

  for (const c of engine.callouts) {
    const sp = proj.project(c.pos.x, c.pos.y, c.z);
    const alpha = Math.min(1, (c.timer / c.maxTimer) * 1.8);
    ctx.globalAlpha = alpha;
    ctx.font = '800 16px "Barlow Condensed", sans-serif';
    ctx.textAlign = 'center';
    ctx.lineWidth = 4;
    ctx.strokeStyle = 'rgba(9, 13, 22, 0.9)';
    ctx.strokeText(c.text, sp.x, sp.y);
    ctx.fillStyle = c.color;
    ctx.fillText(c.text, sp.x, sp.y);
    if (c.subtext) {
      ctx.font = '600 10px "Inter", sans-serif';
      ctx.strokeText(c.subtext, sp.x, sp.y + 13);
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(c.subtext, sp.x, sp.y + 13);
    }
  }
  ctx.restore();
}

export function renderFrame(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  engine: BasketballSimEngine,
  opts: RenderOptions
): CourtProjection {
  const proj = new CourtProjection(width, height, opts.cameraMode, opts.bottomInsetPx ?? 0);
  const isPark = engine.venueTheme === 'campbell_park';

  drawArenaBackdrop(ctx, width, height, isPark);
  drawCourtSurface(ctx, proj, isPark, opts.overlays.showDeepRings || Boolean(opts.highlightDeepRangeArc));

  if (opts.overlays.showShotChart && opts.shotChartPoints && opts.shotChartPoints.length > 0) {
    drawShotChartOverlay(ctx, proj, opts.shotChartPoints);
  }
  if (opts.overlays.showGravity) {
    drawGravityOverlays(ctx, proj, engine);
  }
  if (opts.overlays.showDrivingLane) {
    drawDrivingLaneCorridor(ctx, proj, engine);
  }
  if (opts.overlays.showPlayArt || opts.editMode) {
    drawPlayArt(ctx, proj, engine, opts.selectedEditSlot, Boolean(opts.editMode));
  }

  // Depth-sort hoop & all 10 players by y (top of screen -> bottom of screen)
  const drawList: { y: number; draw: () => void }[] = [
    { y: HOOP_Y - 0.5, draw: () => drawHoop(ctx, proj, engine, isPark) },
  ];

  for (const p of [...engine.offense, ...engine.defense]) {
    drawList.push({
      y: p.pos.y,
      draw: () => drawPlayer(ctx, proj, p, engine, opts),
    });
  }

  drawList.sort((a, b) => a.y - b.y);
  for (const item of drawList) item.draw();

  drawBall(ctx, proj, engine);
  drawShotMeter(ctx, proj, engine);
  drawVfx(ctx, proj, engine);

  return proj;
}

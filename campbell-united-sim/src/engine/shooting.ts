import {
  HOOP_POS,
  HOOP_X,
  HOOP_Y,
  LOGO_THREE_THRESHOLD,
  clamp,
  classifyShotZone,
  dist2D,
  distanceToHoop,
  isThreePointer,
  lerpVec2,
  normalizeVec2,
} from './court';
import type {
  CourtPlayerState,
  DefenseScheme,
  Handedness,
  PlayerAttributes,
  RulesMode,
  ShotGrade,
  ShotProfile,
  Vec2,
} from './types';

/**
 * Maximum comfortable shooting range in feet.
 * 50 -> 24.0 ft, 75 -> 28.1 ft, 85 -> 29.7 ft, 95 -> 31.3 ft, 99 -> 32.0 ft.
 */
export function getEffectiveRangeFt(attrs: PlayerAttributes): number {
  return clamp(24.0 + ((attrs.deepRange - 50) / 49) * 8.0, 20.0, 32.5);
}

/**
 * Intrinsic perimeter gravity (0..99) independent of current court position.
 */
export function getPlayerGravityRating(attrs: PlayerAttributes): number {
  return Math.round(clamp(attrs.threePoint * 0.56 + attrs.deepRange * 0.44, 25, 99));
}

export interface GravityInfo {
  gravity: number; // 0..1 active pull at this exact court location
  gravityRadiusFt: number; // visual aura radius in feet
  effectiveRangeFt: number;
}

/**
 * Computes active defensive gravity for a player standing at `pos`.
 * A high-deepRange shooter standing at 28 ft keeps massive gravity (~0.85+)
 * and forces their defender away from the paint. A low-deepRange player at
 * the same 28 ft spot decays rapidly, inviting defenders to sag into the key.
 */
export function computePlayerGravity(attrs: PlayerAttributes, pos: Vec2): GravityInfo {
  const effectiveRangeFt = getEffectiveRangeFt(attrs);
  const d = distanceToHoop(pos);

  const baseThreat = clamp(
    ((attrs.threePoint - 38) / 58) * 0.58 + ((attrs.deepRange - 38) / 58) * 0.42,
    0.05,
    1.0
  );

  let rangeFactor = 1.0;
  if (d > effectiveRangeFt + 1.2) {
    // Exponential drop-off beyond shooter's comfortable range.
    const over = d - (effectiveRangeFt + 1.2);
    rangeFactor = Math.exp(-0.24 * over);
  } else if (d > 23.0) {
    // Reward elite deepRange right in the 26-30ft band.
    const deepBonus = clamp((attrs.deepRange - 68) / 30, 0, 1);
    const excess = (d - 23.0) / Math.max(1.5, effectiveRangeFt - 22.0);
    rangeFactor = clamp(1.0 - (1 - deepBonus) * 0.35 * excess, 0.45, 1.05);
  } else if (d < 16.0) {
    // Inside the arc, rim threat still pulls defenders slightly differently.
    rangeFactor = clamp(0.45 + (attrs.driveFinish - 50) / 110, 0.35, 0.85);
  }

  const gravity = clamp(baseThreat * rangeFactor, 0.06, 1.0);
  const gravityRadiusFt = 2.0 + gravity * 8.2;

  return {
    gravity,
    gravityRadiusFt,
    effectiveRangeFt,
  };
}

/**
 * Computes where a defender wants to position themselves based on scheme,
 * ball location, and the assigned offender's active defensive gravity.
 */
export function computeDefenderTarget(
  offender: CourtPlayerState,
  defender: CourtPlayerState,
  ballHandler: CourtPlayerState,
  allOffense: CourtPlayerState[],
  scheme: DefenseScheme
): Vec2 {
  const offPos = offender.pos;
  const distToHoop = distanceToHoop(offPos);
  const toHoop = normalizeVec2({ x: HOOP_X - offPos.x, y: HOOP_Y - offPos.y });
  const isOnBall = offender.id === ballHandler.id;
  const gravInfo = computePlayerGravity(offender.roster.attributes, offPos);

  if (scheme === 'zone_23') {
    const spots: Vec2[] = [
      { x: 17.5, y: 21.5 }, // top-left guard
      { x: 32.5, y: 21.5 }, // top-right guard
      { x: 14.0, y: 10.5 }, // low-left wing
      { x: 36.0, y: 10.5 }, // low-right wing
      { x: 25.0, y: 10.0 }, // anchor middle
    ];
    const base = spots[defender.slotIndex] ?? spots[4];
    // Shift zone slightly toward the ball.
    const ballShiftX = clamp((ballHandler.pos.x - 25) * 0.28, -5.0, 5.0);
    const ballShiftY = clamp((ballHandler.pos.y - 20) * 0.16, -2.5, 3.2);
    // High-gravity deep shooters pull zone top guards slightly higher.
    const highGravStretch =
      defender.slotIndex <= 1 && gravInfo.gravity > 0.65
        ? Math.min(4.2, (gravInfo.gravity - 0.5) * 8.0)
        : 0;
    let tx = base.x + ballShiftX;
    let ty = base.y + ballShiftY + (defender.slotIndex <= 1 ? highGravStretch : 0);
    if (isOnBall && dist2D(base, ballHandler.pos) < 12.5) {
      return lerpVec2(base, { x: ballHandler.pos.x + toHoop.x * 3.1, y: ballHandler.pos.y + toHoop.y * 3.1 }, 0.62);
    }
    return { x: clamp(tx, 5.5, 44.5), y: clamp(ty, 5.0, 31.5) };
  }

  if (isOnBall) {
    // Check if an offensive screener is hovering right beside the handler.
    const nearScreen = allOffense.some(
      (p) => p.id !== offender.id && p.screenActive && dist2D(p.pos, offPos) < 5.0
    );

    let cushion = 2.7;
    if (scheme === 'drop_pack') {
      // Drop/pack sits back on non-deep handlers and even further if screener sets up.
      cushion = distToHoop > 25 ? 4.4 - gravInfo.gravity * 1.4 : 3.7;
      if (nearScreen) cushion += 1.8;
    } else if (scheme === 'switch_pressure') {
      cushion = 2.0 + (1 - gravInfo.gravity) * 0.9;
    } else if (scheme === 'park_crew') {
      cushion = 2.2 + (1 - gravInfo.gravity) * 1.1;
    } else {
      // man_balanced
      cushion = 2.8 + (1 - gravInfo.gravity) * 1.5;
      if (nearScreen) cushion += 0.9;
    }

    // If beat on a drive or crossover, defender slightly trails.
    if (offender.moveType === 'drive' && offender.moveTimer > 0) {
      cushion = Math.max(1.8, cushion - 0.6);
    }

    return {
      x: clamp(offPos.x + toHoop.x * cushion, 3.0, 47.0),
      y: clamp(offPos.y + toHoop.y * cushion, 3.5, 39.0),
    };
  }

  // OFF-BALL DEFENDER: blend between tight face-guarding man and paint/gap help
  // strictly modulated by the shooter's active `gravity`!
  const nailHelpPoint = lerpVec2(
    lerpVec2(offPos, HOOP_POS, 0.56),
    { x: ballHandler.pos.x, y: Math.min(ballHandler.pos.y, 17) },
    0.26
  );

  // High gravity (0.90) -> sagWeight near 0.08 (hugged out at 26-28ft).
  // Low gravity (0.20)  -> sagWeight near 0.72 (sagged into the paint as free helper).
  let sagWeight = 0;
  if (scheme === 'man_balanced') {
    sagWeight = clamp(0.62 - gravInfo.gravity * 0.54, 0.08, 0.58);
  } else if (scheme === 'park_crew') {
    sagWeight = clamp(0.58 - gravInfo.gravity * 0.52, 0.06, 0.52);
  } else if (scheme === 'drop_pack') {
    // Drop packs harder on non-shooters & drops the big (slot 4), while respecting deep snipers.
    const isBig = offender.slotIndex === 4 || defender.slotIndex === 4;
    sagWeight = clamp(0.74 - gravInfo.gravity * (isBig ? 0.46 : 0.56), isBig ? 0.22 : 0.12, 0.68);
  } else {
    // switch_pressure hugs shooters aggressively to deny 3s.
    sagWeight = clamp(0.45 - gravInfo.gravity * 0.42, 0.04, 0.38);
  }

  // Stronger help when ball handler is driving downhill inside 20 ft.
  const handlerDist = distanceToHoop(ballHandler.pos);
  if (handlerDist < 16.5 && offPos.y > 14.0) {
    const collapseAmount = ((16.5 - handlerDist) / 16.5) * (1.0 - gravInfo.gravity * 0.55) * 0.28;
    sagWeight = clamp(sagWeight + collapseAmount, 0.05, 0.88);
  }

  // Also keep defender slightly on hoop side of their man.
  const tightPos = {
    x: offPos.x + toHoop.x * (scheme === 'switch_pressure' ? 1.9 : 2.5),
    y: offPos.y + toHoop.y * (scheme === 'switch_pressure' ? 1.9 : 2.5),
  };

  // Extra drop anchor for the big in drop_pack when defending a pick & pop/roll.
  if (scheme === 'drop_pack' && defender.slotIndex === 4 && offPos.y > 18.0) {
    const dropAnchor: Vec2 = {
      x: clamp(25 + (ballHandler.pos.x - 25) * 0.35, 19.0, 31.0),
      y: clamp(12.2 + gravInfo.gravity * 6.8, 11.2, 20.5),
    };
    return lerpVec2(dropAnchor, tightPos, clamp(gravInfo.gravity * 0.55, 0.15, 0.58));
  }

  const target = lerpVec2(tightPos, nailHelpPoint, sagWeight);
  return {
    x: clamp(target.x, 3.0, 47.0),
    y: clamp(target.y, 3.5, 38.0),
  };
}

/**
 * Computes contest percentage (0..1) based on defender proximity, defensive ratings,
 * and height mismatch (taller defenders bother shorter shooters significantly more).
 */
export function computeShotContest(
  shooterPos: Vec2,
  defenders: CourtPlayerState[],
  shooterHeightInches = 74
): number {
  const isThree = isThreePointer(shooterPos);
  const toHoop = normalizeVec2({ x: HOOP_X - shooterPos.x, y: HOOP_Y - shooterPos.y });

  let maxContest = 0;
  for (const def of defenders) {
    const d = dist2D(def.pos, shooterPos);
    if (d > 8.0) continue;

    // Defenders between shooter and hoop contest more effectively.
    const toDef = normalizeVec2({ x: def.pos.x - shooterPos.x, y: def.pos.y - shooterPos.y });
    const dot = toDef.x * toHoop.x + toDef.y * toHoop.y; // 1 = directly in front
    const angleMult = dot > 0.25 ? 1.12 : dot > -0.25 ? 0.85 : 0.52;

    const rating = isThree ? def.roster.attributes.perimeterDef : def.roster.attributes.interiorDef;
    const ratingMult = 0.72 + (rating / 100) * 0.48;
    const heightDiff = def.roster.biometrics.heightInches - shooterHeightInches;
    const heightMult = clamp(1 + heightDiff * 0.022, 0.80, 1.24);
    const frozenMult = def.frozenTimer > 0 ? 0.32 : 1.0;
    const jumpMult = def.moveType === 'contest' || def.jumpHeight > 0.6 ? 1.24 : 1.0;

    const raw = clamp((1 - (d - 1.2) / 5.4), 0, 1);
    const contest = clamp(raw * angleMult * ratingMult * heightMult * frozenMult * jumpMult * 0.85, 0, 0.88);
    if (contest > maxContest) maxContest = contest;
  }

  return maxContest;
}

export interface ShotEvaluationContext {
  rhythmCombo?: number;
  isPullUp?: boolean;
  isCatchAndShoot?: boolean;
  hotStreak?: number;
  stamina?: number;
  rulesMode?: RulesMode;
  shooterHeightInches?: number;
  dominantHand?: Handedness;
  activeHand?: 'R' | 'L';
  velX?: number;
}

export function getShotPoints(pos: Vec2, rulesMode: RulesMode = 'majestic_2_3'): number {
  const three = isThreePointer(pos);
  if (rulesMode === 'park_1_2') {
    return three ? 2 : 1;
  }
  return three ? 3 : 2;
}

/**
 * Evaluates shot probability, green window width, distance decay beyond effective range,
 * expected points, and shot quality grade for both the shot meter and AI tendencies.
 */
export function evaluateShotProfile(
  attrs: PlayerAttributes,
  pos: Vec2,
  defenders: CourtPlayerState[],
  context: ShotEvaluationContext = {}
): ShotProfile {
  const distanceFt = distanceToHoop(pos);
  const zone = classifyShotZone(pos);
  const effectiveRangeFt = getEffectiveRangeFt(attrs);
  const contest = computeShotContest(pos, defenders, context.shooterHeightInches ?? 74);
  const isThree = zone === 'three' || zone === 'deep_three';
  const isDeepThree = zone === 'deep_three';
  const isLogoThree = isThree && distanceFt >= LOGO_THREE_THRESHOLD;
  const isPullUp = Boolean(context.isPullUp);
  const isCatchAndShoot = Boolean(context.isCatchAndShoot);
  const rhythmCombo = context.rhythmCombo ?? 0;
  const hotStreak = Math.min(3, context.hotStreak ?? 0);
  const stamina = context.stamina ?? 100;
  const rulesMode = context.rulesMode ?? 'majestic_2_3';

  let baseProb = 0.4;
  if (zone === 'rim') {
    baseProb = 0.54 + ((attrs.driveFinish - 50) / 50) * 0.22;
  } else if (zone === 'paint') {
    baseProb = 0.42 + ((attrs.driveFinish * 0.6 + attrs.midPullUp * 0.4 - 50) / 50) * 0.20;
  } else if (zone === 'midrange') {
    baseProb = 0.35 + ((attrs.midPullUp - 50) / 50) * 0.20;
  } else {
    // 3PT and Deep 3PT (realistic Majestic/NBA percentages ~30-46% wide open)
    baseProb = 0.24 + ((attrs.threePoint - 50) / 49) * 0.22;
  }

  // Realistic distance decay for deep 3s beyond effectiveRangeFt.
  if (isThree && distanceFt > 23.75) {
    if (distanceFt <= effectiveRangeFt) {
      const frac = (distanceFt - 23.75) / Math.max(1.5, effectiveRangeFt - 23.75);
      baseProb -= frac * 0.06;
    } else {
      const over = distanceFt - effectiveRangeFt;
      baseProb -= 0.06 + over * 0.055 + Math.min(0.20, over * over * 0.009);
    }
  }

  // Tactical modifiers: rhythm pull-up, catch-and-shoot, contest, fatigue, hot hand.
  if (isCatchAndShoot && zone !== 'rim') {
    baseProb += 0.04;
  }
  if (isPullUp && (zone === 'midrange' || isThree)) {
    baseProb += 0.018 + ((attrs.midPullUp - 70) / 100) * 0.04;
  }
  baseProb += Math.min(3, rhythmCombo) * 0.016;
  baseProb += hotStreak * 0.02;
  if (stamina < 40) {
    baseProb -= ((40 - stamina) / 40) * 0.08;
  }

  // Handedness physics: strong-hand finishes/pull-ups boost comfort; contested weak-hand dips.
  const domHand = context.dominantHand;
  if (domHand && (zone === 'rim' || zone === 'paint' || isPullUp)) {
    if (domHand === 'Ambi') {
      if (distanceFt <= 18.0) baseProb += 0.018;
    } else {
      const velX = context.velX ?? 0;
      const onRightSide = velX > 2.2 ? true : velX < -2.2 ? false : pos.x > HOOP_X + 1.5;
      const onLeftSide = velX < -2.2 ? true : velX > 2.2 ? false : pos.x < HOOP_X - 1.5;
      const isStrongSide = (domHand === 'R' && onRightSide) || (domHand === 'L' && onLeftSide);
      const isWeakSide = (domHand === 'R' && onLeftSide) || (domHand === 'L' && onRightSide);
      if (isStrongSide) {
        baseProb += 0.032;
      } else if (isWeakSide && contest > 0.25) {
        baseProb -= 0.032 * clamp((100 - attrs.ballHandle) / 35, 0.4, 1.2);
      }
    }
  }

  // Contest impact scales by zone (finishing at the rim & pull-ups tolerate contact better).
  const contestScale = zone === 'rim' ? 0.24 : zone === 'paint' ? 0.30 : isThree ? 0.42 : 0.34;
  baseProb -= contest * contestScale;
  baseProb = clamp(baseProb, 0.12, 0.84);

  const points = getShotPoints(pos, rulesMode);
  const expectedPoints = +(baseProb * points).toFixed(2);

  // Dynamic green window width (full width of meter in 0..1 space).
  const greenWindowWidth = clamp(
    0.045 + (baseProb - 0.18) * 0.175 + (isCatchAndShoot ? 0.015 : 0) - contest * 0.045,
    0.032,
    0.165
  );

  // Letter grade normalized by scoring system.
  const ptsScale = rulesMode === 'park_1_2' ? expectedPoints * 1.5 : expectedPoints;
  let grade: ShotGrade = 'C';
  if (ptsScale >= 1.35) grade = 'A+';
  else if (ptsScale >= 1.18) grade = 'A';
  else if (ptsScale >= 1.02) grade = 'B';
  else if (ptsScale >= 0.86) grade = 'C';
  else if (ptsScale >= 0.68) grade = 'D';
  else grade = 'F';

  return {
    zone,
    distanceFt: +distanceFt.toFixed(1),
    effectiveRangeFt: +effectiveRangeFt.toFixed(1),
    contestPct: Math.round(contest * 100),
    baseMakeProb: +baseProb.toFixed(3),
    greenWindowWidth: +greenWindowWidth.toFixed(3),
    expectedPoints,
    grade,
    isDeepThree,
    isLogoThree,
    isPullUp,
    isCatchAndShoot,
  };
}

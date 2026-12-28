import type { CourtPlayer3D, RosterPlayer } from '../engine3d/types';
import { BONE_COUNT, BONE_IDX } from './SkinnedHumanBuilder';

export type SignatureStyle =
  | 'lefty_park_sniper'
  | 'lefty_scoop_runner'
  | 'deep_quick_trigger'
  | 'shifty_slasher'
  | 'power_anchor';

/** Assigns a real film-inspired signature movement style per Campbell Park & CU player. */
export function getPlayerSignatureStyle(roster: RosterPlayer): SignatureStyle {
  const id = roster.id;
  if (id === 'pk_15_josh' || id === 'cu_10_aaron') return 'lefty_park_sniper';
  if (id === 'pk_23_pastorwill' || id === 'pk_50_john') return 'lefty_scoop_runner';
  if (roster.biometrics.dominantHand === 'L') {
    return roster.attributes.driveFinish > roster.attributes.threePoint
      ? 'lefty_scoop_runner'
      : 'lefty_park_sniper';
  }
  if (
    id === 'cu_4_adam' ||
    id === 'cu_7_nick' ||
    id === 'cu_44_christian' ||
    id === 'pk_8_kenny'
  ) {
    return 'deep_quick_trigger';
  }
  if (roster.biometrics.buildType === 'power' || roster.biometrics.buildType === 'stocky') {
    return 'power_anchor';
  }
  return 'shifty_slasher';
}

export interface BonePoseTarget {
  euler: [number, number, number][]; // length = BONE_COUNT (17)
  hipsOffset: [number, number, number];
}

function createNeutralPose(): BonePoseTarget {
  const euler: [number, number, number][] = [];
  for (let i = 0; i < BONE_COUNT; i++) euler.push([0, 0, 0]);
  return { euler, hipsOffset: [0, 0, 0] };
}

function setB(pose: BonePoseTarget, idx: number, rx: number, ry = 0, rz = 0): void {
  pose.euler[idx] = [rx, ry, rz];
}

function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

function smooth(t: number): number {
  const c = clamp01(t);
  return c * c * (3 - 2 * c);
}

/**
 * Right-handed +Z-facing abduction helper:
 * Anatomical LEFT (+X) has sideSign = +1 -> outward away from torso is +Z rotation (rz > 0).
 * Anatomical RIGHT (-X) has sideSign = -1 -> outward away from torso is -Z rotation (rz < 0).
 */
function outZ(sideSign: number, amt: number): number {
  return sideSign * amt;
}

/** Normalizes a yaw angle difference into [-PI, +PI]. */
export function wrapAngle(a: number): number {
  let out = a;
  while (out > Math.PI) out -= Math.PI * 2;
  while (out < -Math.PI) out += Math.PI * 2;
  return out;
}

/** Shared exact dribble bounce curve used by MotionClips3D, game3d, and ThreeCourtStage! */
export function computeDribbleBounce(dribblePhase: number): number {
  return Math.pow(Math.abs(Math.sin(dribblePhase)), 0.72);
}

/**
 * Evaluates full 17-bone basketball kinematics with genuine low athletic center of gravity,
 * 36°–52° forward attack lean, staggered knee-flexed footwork, 100% in-phase dribble hand waves,
 * live size-up sway, and real signature moves (hesi, crossover, between-the-legs, behind-the-back,
 * in-and-out, eurostep, spin, stepback, moving layup/floater/dunk, and 5-stage jumper)!
 *
 * Coordinate convention: Rest pose faces +Z. Anatomical LEFT is +X (sign = +1), RIGHT is -X (sign = -1).
 */
export function evaluateBasketballPose(
  state: CourtPlayer3D,
  simTime: number,
  hasBall: boolean,
  isUserDefense: boolean
): BonePoseTarget {
  const pose = createNeutralPose();
  const style = getPlayerSignatureStyle(state.roster);
  const isLefty = state.roster.biometrics.dominantHand === 'L';
  const domSign = isLefty ? 1 : -1;
  const domSh = isLefty ? BONE_IDX.shoulderL : BONE_IDX.shoulderR;
  const domFo = isLefty ? BONE_IDX.forearmL : BONE_IDX.forearmR;
  const domHa = isLefty ? BONE_IDX.handL : BONE_IDX.handR;
  const offSh = isLefty ? BONE_IDX.shoulderR : BONE_IDX.shoulderL;
  const offFo = isLefty ? BONE_IDX.forearmR : BONE_IDX.forearmL;
  const offHa = isLefty ? BONE_IDX.handR : BONE_IDX.handL;
  const domTh = isLefty ? BONE_IDX.thighL : BONE_IDX.thighR;
  const domKn = isLefty ? BONE_IDX.shinL : BONE_IDX.shinR;
  const offTh = isLefty ? BONE_IDX.thighR : BONE_IDX.thighL;
  const offKn = isLefty ? BONE_IDX.shinR : BONE_IDX.shinL;

  const dribHandSign = state.activeDribbleHand === 'L' ? 1 : -1;
  const actSh = state.activeDribbleHand === 'L' ? BONE_IDX.shoulderL : BONE_IDX.shoulderR;
  const actFo = state.activeDribbleHand === 'L' ? BONE_IDX.forearmL : BONE_IDX.forearmR;
  const actHa = state.activeDribbleHand === 'L' ? BONE_IDX.handL : BONE_IDX.handR;
  const grdSh = state.activeDribbleHand === 'L' ? BONE_IDX.shoulderR : BONE_IDX.shoulderL;
  const grdFo = state.activeDribbleHand === 'L' ? BONE_IDX.forearmR : BONE_IDX.forearmL;

  const speed = Math.hypot(state.vel.x, state.vel.y);
  const moving = speed > 1.0;
  const phase = state.stridePhase;
  const bounce = computeDribbleBounce(state.dribblePhase);
  const moveT =
    state.moveDuration > 0.01 ? clamp01(1 - state.moveTimer / state.moveDuration) : 0;
  const headLookYaw = Math.max(-0.68, Math.min(0.68, wrapAngle(state.facing - state.bodyFacing)));

  // 0a. SUPER-STRONG ENFORCER KNOCKDOWN (Kevin / Omar foul -> buckle, roll onto back & smooth get-up!)
  if (state.moveType === 'knockdown') {
    if (moveT < 0.34) {
      const fall = smooth(moveT / 0.34);
      pose.hipsOffset = [0, -2.52 * fall, -0.82 * fall];
      setB(pose, BONE_IDX.hips, -1.42 * fall, domSign * 0.14 * fall, 0);
      setB(pose, BONE_IDX.spine, 0.24 * (1 - 0.5 * fall), 0, 0);
      setB(pose, BONE_IDX.chest, 0.18, 0, 0);
      setB(pose, BONE_IDX.head, 0.54 * fall, headLookYaw * 0.35, 0);
      setB(pose, BONE_IDX.thighL, -0.78 * fall, 0.16 * fall, outZ(1, 0.24 * fall));
      setB(pose, BONE_IDX.shinL, 1.22 * fall, 0, 0);
      setB(pose, BONE_IDX.footL, -0.24 * fall, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.56 * fall, -0.14 * fall, outZ(-1, 0.26 * fall));
      setB(pose, BONE_IDX.shinR, 0.96 * fall, 0, 0);
      setB(pose, BONE_IDX.footR, -0.20 * fall, 0, 0);
      setB(pose, BONE_IDX.shoulderL, -1.25 + 0.7 * fall, 0, outZ(1, 0.95 * fall));
      setB(pose, BONE_IDX.forearmL, -0.55, 0, 0);
      setB(pose, BONE_IDX.shoulderR, -0.85 + 0.4 * fall, 0, outZ(-1, 1.05 * fall));
      setB(pose, BONE_IDX.forearmR, -0.45, 0, 0);
    } else if (moveT < 0.64) {
      // Sprawled on back on the asphalt catching breath
      pose.hipsOffset = [0, -2.52, -0.82];
      setB(pose, BONE_IDX.hips, -1.44, 0, 0);
      setB(pose, BONE_IDX.spine, 0.08, 0, 0);
      setB(pose, BONE_IDX.chest, 0.14, 0, 0);
      setB(pose, BONE_IDX.head, 0.56, headLookYaw * 0.2, 0);
      setB(pose, BONE_IDX.thighL, -0.68, 0.18, outZ(1, 0.28));
      setB(pose, BONE_IDX.shinL, 1.18, 0, 0);
      setB(pose, BONE_IDX.footL, -0.22, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.44, -0.16, outZ(-1, 0.30));
      setB(pose, BONE_IDX.shinR, 0.88, 0, 0);
      setB(pose, BONE_IDX.footR, -0.20, 0, 0);
      setB(pose, BONE_IDX.shoulderL, -0.55, 0, outZ(1, 0.98));
      setB(pose, BONE_IDX.forearmL, -0.42, 0, 0);
      setB(pose, BONE_IDX.shoulderR, -0.45, 0, outZ(-1, 1.08));
      setB(pose, BONE_IDX.forearmR, -0.38, 0, 0);
    } else {
      // Smooth sit-up -> plant hand -> rise back into ready athletic stance (36% = 0.52s)
      const up = smooth((moveT - 0.64) / 0.36);
      pose.hipsOffset = [0, -2.52 + 2.02 * up, -0.82 * (1 - up)];
      setB(pose, BONE_IDX.hips, -1.44 + 1.64 * up, 0, 0);
      setB(pose, BONE_IDX.spine, 0.08 + 0.18 * up, 0, 0);
      setB(pose, BONE_IDX.chest, 0.14 - 0.02 * up, 0, 0);
      setB(pose, BONE_IDX.head, 0.56 - 0.88 * up, headLookYaw * 0.4, 0);
      setB(pose, BONE_IDX.thighL, -0.68 + 0.04 * up, 0.18 * (1 - up), outZ(1, 0.28 - 0.10 * up));
      setB(pose, BONE_IDX.shinL, 1.18 - 0.12 * up, 0, 0);
      setB(pose, BONE_IDX.footL, -0.26, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.44 - 0.16 * up, -0.16 * (1 - up), outZ(-1, 0.30 - 0.12 * up));
      setB(pose, BONE_IDX.shinR, 0.88 + 0.12 * up, 0, 0);
      setB(pose, BONE_IDX.footR, -0.26, 0, 0);
      setB(pose, BONE_IDX.shoulderL, -0.55 - 0.27 * up, 0, outZ(1, 0.98 - 0.68 * up));
      setB(pose, BONE_IDX.forearmL, -0.42 - 0.58 * up, 0, 0);
      setB(pose, BONE_IDX.shoulderR, -0.45 - 0.37 * up, 0, outZ(-1, 1.08 - 0.78 * up));
      setB(pose, BONE_IDX.forearmR, -0.38 - 0.62 * up, 0, 0);
    }
    return pose;
  }

  // 0a2. ENFORCER FOUL SHOVE (Kevin / Omar physical two-hand chest/forearm bump lunge)
  if (state.moveType === 'foul_shove') {
    const shove = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [0, -0.50, 0.26 * shove];
    setB(pose, BONE_IDX.hips, 0.22, 0, 0);
    setB(pose, BONE_IDX.spine, 0.30 * shove + 0.12, 0, 0);
    setB(pose, BONE_IDX.chest, 0.14 * shove, 0, 0);
    setB(pose, BONE_IDX.head, -0.38, headLookYaw * 0.4, 0);
    setB(pose, BONE_IDX.thighL, -0.82 * shove - 0.32, 0.08, outZ(1, 0.28));
    setB(pose, BONE_IDX.shinL, 1.12 * shove + 0.42, 0, 0);
    setB(pose, BONE_IDX.footL, -0.30, 0, 0);
    setB(pose, BONE_IDX.thighR, 0.28 * shove - 0.28, -0.08, outZ(-1, 0.28));
    setB(pose, BONE_IDX.shinR, 0.56 * shove + 0.40, 0, 0);
    setB(pose, BONE_IDX.footR, 0.18 * shove, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -1.45 * shove - 0.38, 0, outZ(1, 0.12));
    setB(pose, BONE_IDX.forearmL, -0.25 - 0.75 * (1 - shove), 0, 0);
    setB(pose, BONE_IDX.shoulderR, -1.45 * shove - 0.38, 0, outZ(-1, 0.12));
    setB(pose, BONE_IDX.forearmR, -0.25 - 0.75 * (1 - shove), 0, 0);
    return pose;
  }

  // 0b. REGULAR FOUL STUMBLE ("OOF!" / "AH!" recoil & ribs clutch)
  if (state.moveType === 'fouled_stumble') {
    const j = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [domSign * 0.20 * j, -0.52 - 0.18 * j, -0.24 * j];
    setB(pose, BONE_IDX.hips, -0.22 * j, domSign * 0.24 * j, -domSign * 0.14 * j);
    setB(pose, BONE_IDX.spine, 0.32 * j + 0.12, -domSign * 0.18 * j, 0);
    setB(pose, BONE_IDX.chest, 0.14 * j, -domSign * 0.16 * j, 0);
    setB(pose, BONE_IDX.head, 0.28 * j - 0.18, headLookYaw * 0.5, domSign * 0.16 * j);
    setB(pose, BONE_IDX.thighL, -0.82, 0.18, outZ(1, 0.30));
    setB(pose, BONE_IDX.shinL, 1.24, 0, 0);
    setB(pose, BONE_IDX.footL, -0.32, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.44, -0.18, outZ(-1, 0.32));
    setB(pose, BONE_IDX.shinR, 0.84, 0, 0);
    setB(pose, BONE_IDX.footR, -0.26, 0, 0);
    setB(pose, domSh, -0.78, 0, outZ(domSign, -0.22));
    setB(pose, domFo, -1.42, 0, 0);
    setB(pose, offSh, -0.68 - 0.28 * j, 0, outZ(-domSign, 0.85));
    setB(pose, offFo, -0.45, 0, 0);
    return pose;
  }

  // 1. FROZEN / ANKLE-BREAKER STUMBLE
  if (state.moveType === 'frozen' || state.frozenTimer > 0) {
    const wob = Math.sin(simTime * 14);
    pose.hipsOffset = [wob * 0.24, -0.58, -0.22];
    setB(pose, BONE_IDX.hips, -0.18, wob * 0.26, wob * 0.14);
    setB(pose, BONE_IDX.spine, -0.14, -wob * 0.22, -wob * 0.10);
    setB(pose, BONE_IDX.chest, -0.08, -wob * 0.18, 0);
    setB(pose, BONE_IDX.head, 0.22, headLookYaw * 0.6, wob * 0.15);
    setB(pose, BONE_IDX.thighL, -0.78, 0.22, outZ(1, 0.34));
    setB(pose, BONE_IDX.shinL, 1.18, 0, 0);
    setB(pose, BONE_IDX.footL, -0.34, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.36, -0.22, outZ(-1, 0.36));
    setB(pose, BONE_IDX.shinR, 0.72, 0, 0);
    setB(pose, BONE_IDX.footR, -0.28, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -0.88 + wob * 0.35, 0, outZ(1, 0.78));
    setB(pose, BONE_IDX.forearmL, -0.55, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -0.68 - wob * 0.35, 0, outZ(-1, 0.82));
    setB(pose, BONE_IDX.forearmR, -0.45, 0, 0);
    return pose;
  }

  // 2. HANG-DRIBBLE HESITATION ("HESI") -> EXPLOSIVE LOW BLOW-BY!
  if (state.moveType === 'hesi') {
    if (moveT < 0.56) {
      // Phase A: Hang & Freeze! Rise slightly out of crouch, float ball high on palm, eyes sell pull-up!
      const rise = smooth(moveT / 0.28);
      pose.hipsOffset = [dribHandSign * 0.12 * rise, -0.62 + 0.36 * rise, 0.06 * rise];
      setB(pose, BONE_IDX.hips, 0.20 - 0.14 * rise, dribHandSign * -0.18 * rise, 0);
      setB(pose, BONE_IDX.spine, 0.24 - 0.18 * rise, 0, 0);
      setB(pose, BONE_IDX.chest, 0.16 - 0.14 * rise, dribHandSign * -0.10 * rise, 0);
      setB(pose, BONE_IDX.head, -0.34 + 0.14 * rise, headLookYaw * 0.25, 0);
      // Staggered coiled base ready to explode
      setB(pose, BONE_IDX.thighL, -0.68 + 0.32 * rise, 0, outZ(1, 0.22));
      setB(pose, BONE_IDX.shinL, 1.12 - 0.54 * rise, 0, 0);
      setB(pose, BONE_IDX.footL, -0.28, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.52 + 0.28 * rise, 0, outZ(-1, 0.22));
      setB(pose, BONE_IDX.shinR, 0.92 - 0.44 * rise, 0, 0);
      setB(pose, BONE_IDX.footR, -0.24, 0, 0);
      // High floating palm-up pocket hang selling the jumper!
      setB(pose, actSh, -1.28, 0, outZ(dribHandSign, 0.18));
      setB(pose, actFo, -1.18, 0, 0);
      setB(pose, actHa, -0.38, 0, 0);
      // Guide hand creeps close toward the ball to complete the pull-up fake!
      setB(pose, grdSh, -1.04, 0, outZ(-dribHandSign, -0.12));
      setB(pose, grdFo, -1.22, 0, 0);
    } else {
      // Phase B: Sudden ultra-low downhill shoulder drop blow-by!
      const dip = smooth((moveT - 0.56) / 0.22);
      pose.hipsOffset = [dribHandSign * -0.18 * dip, -0.26 - 0.52 * dip, 0.18 * dip];
      setB(pose, BONE_IDX.hips, 0.24 + 0.14 * dip, dribHandSign * 0.22 * dip, -dribHandSign * 0.16 * dip);
      setB(pose, BONE_IDX.spine, 0.34 * dip + 0.10, 0, 0);
      setB(pose, BONE_IDX.chest, 0.26 * dip + 0.08, dribHandSign * 0.18 * dip, 0);
      setB(pose, BONE_IDX.head, -0.58 * dip - 0.20, headLookYaw * 0.35, 0);
      setB(pose, BONE_IDX.thighL, -0.96 * dip - 0.20, 0, outZ(1, 0.22));
      setB(pose, BONE_IDX.shinL, 1.32 * dip + 0.25, 0, 0);
      setB(pose, BONE_IDX.footL, -0.32, 0, 0);
      setB(pose, BONE_IDX.thighR, 0.36 * dip - 0.20, 0, outZ(-1, 0.22));
      setB(pose, BONE_IDX.shinR, 0.88 * dip + 0.25, 0, 0);
      setB(pose, BONE_IDX.footR, 0.28, 0, 0);
      // Hard downward pound dribble driving into the lane!
      setB(pose, actSh, -0.68, 0, outZ(dribHandSign, 0.28));
      setB(pose, actFo, -0.46, 0, 0);
      setB(pose, actHa, 0.45, 0, 0);
      setB(pose, grdSh, -0.78, 0, outZ(-dribHandSign, 0.62));
      setB(pose, grdFo, -0.95, 0, 0);
    }
    return pose;
  }

  // 3. IN-AND-OUT SHOULDER FAKE
  if (state.moveType === 'in_and_out') {
    const fake = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [-dribHandSign * 0.24 * fake, -0.66 - 0.12 * fake, 0.06 * fake];
    setB(pose, BONE_IDX.hips, 0.22, -dribHandSign * 0.28 * fake, dribHandSign * 0.18 * fake);
    setB(pose, BONE_IDX.spine, 0.28, dribHandSign * 0.16 * fake, -dribHandSign * 0.16 * fake);
    setB(pose, BONE_IDX.chest, 0.20, dribHandSign * 0.24 * fake, -dribHandSign * 0.24 * fake);
    setB(pose, BONE_IDX.head, -0.46, headLookYaw * 0.35 + dribHandSign * 0.22 * fake, 0);
    setB(pose, BONE_IDX.thighL, -0.74, 0, outZ(1, 0.30));
    setB(pose, BONE_IDX.shinL, 1.22, 0, 0);
    setB(pose, BONE_IDX.footL, -0.34, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.74, 0, outZ(-1, 0.30));
    setB(pose, BONE_IDX.shinR, 1.22, 0, 0);
    setB(pose, BONE_IDX.footR, -0.34, 0, 0);
    // Curl dribbling hand across midline then snap back out!
    setB(pose, actSh, -0.92, dribHandSign * -0.42 * fake, outZ(dribHandSign, -0.35 * fake + 0.18));
    setB(pose, actFo, -1.08, 0, 0);
    setB(pose, grdSh, -0.65, 0, outZ(-dribHandSign, 0.56));
    setB(pose, grdFo, -0.98, 0, 0);
    return pose;
  }

  // 4. BEHIND-THE-BACK WRAP CROSSOVER
  if (state.moveType === 'behind_back') {
    const dir = state.moveDir >= 0 ? 1 : -1;
    const d = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [dir * 0.20 * d, -0.70 - 0.10 * d, 0.10 * d];
    setB(pose, BONE_IDX.hips, 0.26, dir * 0.32 * d, -dir * 0.14 * d);
    setB(pose, BONE_IDX.spine, 0.32, -dir * 0.26 * d, 0);
    setB(pose, BONE_IDX.chest, 0.22, -dir * 0.28 * d, dir * 0.12 * d);
    setB(pose, BONE_IDX.head, -0.52, headLookYaw * 0.4, 0);
    setB(pose, BONE_IDX.thighL, -0.82, 0, outZ(1, 0.26));
    setB(pose, BONE_IDX.shinL, 1.24, 0, 0);
    setB(pose, BONE_IDX.footL, -0.34, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.48, 0, outZ(-1, 0.26));
    setB(pose, BONE_IDX.shinR, 1.02, 0, 0);
    setB(pose, BONE_IDX.footR, -0.28, 0, 0);
    // Wrap outgoing arm behind the hip/glutes while receiving hand opens low in front!
    const fromSh = state.prevDribbleHand === 'L' ? BONE_IDX.shoulderL : BONE_IDX.shoulderR;
    const fromFo = state.prevDribbleHand === 'L' ? BONE_IDX.forearmL : BONE_IDX.forearmR;
    const fromSign = state.prevDribbleHand === 'L' ? 1 : -1;
    const toSh = state.prevDribbleHand === 'L' ? BONE_IDX.shoulderR : BONE_IDX.shoulderL;
    const toFo = state.prevDribbleHand === 'L' ? BONE_IDX.forearmR : BONE_IDX.forearmL;
    setB(pose, fromSh, 0.56 * d - 0.15, fromSign * 0.38 * d, outZ(fromSign, 0.14));
    setB(pose, fromFo, -0.96, 0, 0);
    setB(pose, toSh, -0.78, 0, outZ(-fromSign, 0.28));
    setB(pose, toFo, -0.84, 0, 0);
    return pose;
  }

  // 5. RIM-RATTLING TOMAHAWK DUNK
  if (state.moveType === 'dunk') {
    if (state.followThroughTimer > 0 || moveT > 0.58) {
      const slam = smooth((moveT - 0.52) / 0.32);
      pose.hipsOffset = [0, 0.08, 0];
      setB(pose, BONE_IDX.spine, 0.24 * slam, domSign * -0.18, 0);
      setB(pose, BONE_IDX.chest, 0.26 * slam, domSign * -0.24, 0);
      setB(pose, BONE_IDX.head, -0.30, headLookYaw * 0.3, 0);
      setB(pose, domSh, -2.55 + slam * 0.95, 0, outZ(domSign, 0.14));
      setB(pose, domFo, -0.12 - slam * 0.18, 0, 0);
      setB(pose, domHa, 0.85 * slam, 0, 0);
      setB(pose, offSh, -0.45, 0, outZ(-domSign, 0.65));
      setB(pose, offFo, -0.78, 0, 0);
      setB(pose, domTh, -0.48, 0, outZ(domSign, 0.16));
      setB(pose, domKn, 0.86, 0, 0);
      setB(pose, offTh, -0.72, 0, outZ(-domSign, 0.18));
      setB(pose, offKn, 1.24, 0, 0);
    } else {
      const cock = smooth(state.gatherProgress > 0 ? state.gatherProgress : moveT / 0.52);
      pose.hipsOffset = [0, -0.42 * (1 - cock), 0];
      setB(pose, BONE_IDX.spine, -0.20 * cock, domSign * 0.26 * cock, 0);
      setB(pose, BONE_IDX.chest, -0.26 * cock, domSign * 0.32 * cock, -domSign * 0.12);
      setB(pose, BONE_IDX.head, -0.22, headLookYaw * 0.3, 0);
      setB(pose, domSh, -1.2 - 1.92 * cock, 0, outZ(domSign, 0.22));
      setB(pose, domFo, -0.82 + 0.35 * cock, 0, 0);
      setB(pose, domHa, -0.35, 0, 0);
      setB(pose, offSh, -0.85 * cock, 0, outZ(-domSign, 0.55));
      setB(pose, offFo, -0.65, 0, 0);
      setB(pose, domTh, -0.92 * cock, 0, outZ(domSign, 0.12));
      setB(pose, domKn, 1.42 * cock, 0, 0);
      setB(pose, offTh, 0.32 * cock, 0, outZ(-domSign, 0.14));
      setB(pose, offKn, 0.90 * cock, 0, 0);
    }
    return pose;
  }

  // 6. MOVING 1-2 DRIVING LAYUP / SCOOP FINGER-ROLL
  if (state.moveType === 'layup') {
    const scoop = style === 'lefty_scoop_runner';
    const g = state.followThroughTimer > 0 ? 1 : clamp01(state.gatherProgress || moveT);
    const ext = smooth(g);
    pose.hipsOffset = [0, -0.36 * (1 - ext), 0.12 * ext];
    setB(pose, BONE_IDX.hips, 0.14 * (1 - ext), domSign * -0.16 * ext, 0);
    setB(pose, BONE_IDX.spine, 0.18 * (1 - ext) - 0.05 * ext, 0, 0);
    setB(pose, BONE_IDX.chest, 0.10 * (1 - ext) - 0.06 * ext, domSign * -0.14 * ext, 0);
    setB(pose, BONE_IDX.head, -0.28, headLookYaw * 0.3, 0);
    // 135° scissor split: shooting-side knee drives high, inside takeoff leg extends back
    setB(pose, domTh, -0.30 - 1.18 * ext, 0, outZ(domSign, 0.08));
    setB(pose, domKn, 0.45 + 1.22 * ext, 0, 0);
    setB(pose, isLefty ? BONE_IDX.footL : BONE_IDX.footR, -0.24, 0, 0);
    setB(pose, offTh, 0.12 + 0.56 * ext, 0, outZ(-domSign, 0.08));
    setB(pose, offKn, 0.16, 0, 0);
    setB(pose, isLefty ? BONE_IDX.footR : BONE_IDX.footL, 0.48 * ext, 0, 0);
    // Short two-hand gather -> high front-of-face one-hand finger-roll; off-arm tucks down
    if (g < 0.18) {
      const gt = smooth(g / 0.18);
      setB(pose, domSh, -0.86 - 0.24 * gt, 0, outZ(domSign, -0.18));
      setB(pose, domFo, -1.18, 0, 0);
      setB(pose, domHa, -0.25, 0, 0);
      setB(pose, offSh, -0.82 - 0.18 * gt, 0, outZ(-domSign, -0.22));
      setB(pose, offFo, -1.16, 0, 0);
    } else {
      const rt = smooth((g - 0.18) / 0.68);
      setB(pose, domSh, -1.10 - (scoop ? 1.05 : 1.18) * rt, 0, outZ(domSign, -0.14));
      setB(pose, domFo, -1.18 + 0.94 * rt, 0, 0);
      setB(pose, domHa, -0.25 - 0.30 * rt, 0, 0);
      setB(pose, offSh, -1.00 + 0.62 * rt, 0, outZ(-domSign, -0.22 + 0.36 * rt));
      setB(pose, offFo, -1.16 + 0.30 * rt, 0, 0);
    }
    return pose;
  }

  // 7. COMPACT LANE TEARDROP FLOATER
  if (state.moveType === 'floater') {
    const ext = state.followThroughTimer > 0 ? 1 : smooth(state.gatherProgress || moveT);
    pose.hipsOffset = [0, -0.34 * (1 - ext), 0.06 * ext];
    setB(pose, BONE_IDX.spine, 0.16 * (1 - ext) - 0.04 * ext, domSign * -0.10, 0);
    setB(pose, BONE_IDX.chest, 0.08 * (1 - ext) - 0.08 * ext, domSign * -0.12, 0);
    setB(pose, BONE_IDX.head, -0.26, headLookYaw * 0.3, 0);
    setB(pose, domTh, -1.02 * ext, 0, outZ(domSign, 0.06));
    setB(pose, domKn, 1.28 * ext, 0, 0);
    setB(pose, offTh, 0.34 * ext, 0, outZ(-domSign, 0.06));
    setB(pose, offKn, 0.20, 0, 0);
    setB(pose, domSh, -0.85 - 1.32 * ext, 0, outZ(domSign, -0.16));
    setB(pose, domFo, -1.15 + 0.72 * ext, 0, 0);
    setB(pose, domHa, 0.52 * ext, 0, 0);
    setB(pose, offSh, -0.78 * (1 - 0.4 * ext), 0, outZ(-domSign, -0.16 + 0.28 * ext));
    setB(pose, offFo, -1.02, 0, 0);
    return pose;
  }

  // 8. 5-STAGE SIGNATURE JUMP SHOT & PULL-UP (Deep Knee Dip -> Set-Point -> Gooseneck!)
  if (
    state.moveType === 'jumpshot' ||
    state.moveType === 'pullup' ||
    state.followThroughTimer > 0
  ) {
    const quick = style === 'deep_quick_trigger' || style === 'lefty_park_sniper';
    const released = state.followThroughTimer > 0;
    const g = released ? 1.0 : clamp01(state.gatherProgress);
    const alignYaw = domSign * -0.24;

    if (!released && g < 0.34) {
      const d = smooth(g / 0.34);
      pose.hipsOffset = [0, -0.58 * d, -0.08 * d];
      setB(pose, BONE_IDX.hips, 0.22 * d, alignYaw * d, 0);
      setB(pose, BONE_IDX.spine, 0.26 * d, 0, 0);
      setB(pose, BONE_IDX.chest, 0.12 * d, alignYaw * 0.5 * d, 0);
      setB(pose, BONE_IDX.head, -0.34 * d, headLookYaw * 0.25 - alignYaw * 0.9 * d, 0);
      setB(pose, BONE_IDX.thighL, -0.82 * d, 0.06, outZ(1, 0.14));
      setB(pose, BONE_IDX.shinL, 1.28 * d, 0, 0);
      setB(pose, BONE_IDX.footL, -0.36 * d, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.82 * d, -0.06, outZ(-1, 0.14));
      setB(pose, BONE_IDX.shinR, 1.28 * d, 0, 0);
      setB(pose, BONE_IDX.footR, -0.36 * d, 0, 0);
      setB(pose, domSh, -0.88 * d, 0, outZ(domSign, -0.18 * d));
      setB(pose, domFo, -1.32 * d, 0, 0);
      setB(pose, domHa, -0.35 * d, 0, 0);
      setB(pose, offSh, -0.84 * d, 0, outZ(-domSign, -0.24 * d));
      setB(pose, offFo, -1.24 * d, 0, 0);
    } else if (!released) {
      const r = smooth((g - 0.34) / 0.56);
      pose.hipsOffset = [0, -0.58 * (1 - r), 0];
      setB(pose, BONE_IDX.hips, 0.14 * (1 - r), alignYaw, 0);
      setB(pose, BONE_IDX.spine, 0.14 * (1 - r) - 0.06 * r, 0, 0);
      setB(pose, BONE_IDX.chest, -0.10 * r, alignYaw * 0.5, 0);
      setB(pose, BONE_IDX.head, -0.26, headLookYaw * 0.25 - alignYaw * 1.1, 0);
      setB(pose, BONE_IDX.thighL, -0.78 * (1 - r) - 0.14 * r, 0, outZ(1, 0.10));
      setB(pose, BONE_IDX.shinL, 1.24 * (1 - r) + 0.18 * r, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.78 * (1 - r) - 0.10 * r, 0, outZ(-1, 0.10));
      setB(pose, BONE_IDX.shinR, 1.24 * (1 - r) + 0.18 * r, 0, 0);
      setB(pose, domSh, -0.88 - 1.32 * r, 0, outZ(domSign, 0.04));
      setB(pose, domFo, -1.32 + 0.38 * r, 0, 0);
      setB(pose, domHa, -0.52, 0, 0);
      setB(pose, offSh, -0.84 - 1.19 * r, 0, outZ(-domSign, -0.22));
      setB(pose, offFo, -1.24 + 0.42 * r, 0, 0);
    } else {
      const sway = state.jumpZ > 0.1 ? 1.0 : 0.35;
      pose.hipsOffset = [0, state.jumpZ <= 0.05 ? -0.28 : 0, 0];
      setB(pose, BONE_IDX.hips, -0.06 * sway, alignYaw, 0);
      setB(pose, BONE_IDX.spine, -0.08 * sway, 0, 0);
      setB(pose, BONE_IDX.chest, -0.12 * sway, alignYaw * 0.45, 0);
      setB(pose, BONE_IDX.head, -0.26, headLookYaw * 0.25 - alignYaw * 1.1, 0);
      setB(pose, domSh, quick ? -2.48 : -2.62, 0, outZ(domSign, 0.05));
      setB(pose, domFo, -0.06, 0, 0);
      setB(pose, domHa, 0.78, 0, 0);
      setB(pose, offSh, -1.88, 0, outZ(-domSign, 0.22));
      setB(pose, offFo, -0.45, 0, 0);
      setB(pose, offHa, -0.18, 0, 0);
      setB(pose, BONE_IDX.thighL, -0.26 * sway, 0, outZ(1, 0.08));
      setB(pose, BONE_IDX.shinL, 0.36 * sway, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.20 * sway, 0, outZ(-1, 0.08));
      setB(pose, BONE_IDX.shinR, 0.34 * sway, 0, 0);
      setB(pose, BONE_IDX.footL, 0.42 * sway, 0, 0);
      setB(pose, BONE_IDX.footR, 0.42 * sway, 0, 0);
    }
    return pose;
  }

  // 9. KILLER CROSSOVER (Deep Coiled Hip Drop -> Aggressive Cross Whip -> Downhill Dip!)
  if (state.moveType === 'crossover') {
    const dir = state.moveDir >= 0 ? 1 : -1;
    const drop = Math.sin(moveT * Math.PI);
    const twist = Math.sin((moveT - 0.14) * Math.PI * 1.35);
    pose.hipsOffset = [dir * drop * 0.28, -0.58 - 0.24 * drop, 0.10 * drop];
    setB(pose, BONE_IDX.hips, 0.28 + 0.10 * drop, dir * 0.34 * twist, -dir * 0.18 * drop);
    setB(pose, BONE_IDX.spine, 0.32 + 0.12 * drop, dir * -0.26 * twist, dir * 0.16 * drop);
    setB(pose, BONE_IDX.chest, 0.22 + 0.08 * drop, dir * -0.32 * twist, dir * 0.24 * drop);
    setB(pose, BONE_IDX.head, -0.52 - 0.12 * drop, headLookYaw * 0.35, -dir * 0.14 * drop);
    setB(pose, BONE_IDX.thighL, -0.78 - 0.26 * drop, 0.16, outZ(1, 0.34));
    setB(pose, BONE_IDX.shinL, 1.24 + 0.28 * drop, 0, 0);
    setB(pose, BONE_IDX.footL, -0.38, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.64 - 0.24 * drop, -0.16, outZ(-1, 0.34));
    setB(pose, BONE_IDX.shinR, 1.12 + 0.26 * drop, 0, 0);
    setB(pose, BONE_IDX.footR, -0.34, 0, 0);
    // Low whipping cross-body arm sweep!
    setB(pose, actSh, -0.88, dribHandSign * -0.45 * drop, outZ(dribHandSign, -0.28 * drop + 0.16));
    setB(pose, actFo, -1.04 + drop * 0.42, 0, 0);
    setB(pose, grdSh, -0.72, 0, outZ(-dribHandSign, 0.56));
    setB(pose, grdFo, -0.96, 0, 0);
    return pose;
  }

  // 10. BETWEEN-THE-LEGS COMBO (Deep split-lunge threading dribble under lead knee!)
  if (state.moveType === 'between_legs') {
    const dir = state.moveDir >= 0 ? 1 : -1;
    const d = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [dir * 0.18 * d, -0.62 - 0.22 * d, 0.14 * d];
    setB(pose, BONE_IDX.hips, 0.30 + 0.12 * d, dir * 0.38 * d, 0);
    setB(pose, BONE_IDX.spine, 0.36 + 0.10 * d, dir * -0.24 * d, dir * 0.12 * d);
    setB(pose, BONE_IDX.chest, 0.22, dir * -0.28 * d, 0);
    setB(pose, BONE_IDX.head, -0.58, headLookYaw * 0.4, 0);
    const leadTh = dir > 0 ? BONE_IDX.thighL : BONE_IDX.thighR;
    const leadKn = dir > 0 ? BONE_IDX.shinL : BONE_IDX.shinR;
    const trailTh = dir > 0 ? BONE_IDX.thighR : BONE_IDX.thighL;
    const trailKn = dir > 0 ? BONE_IDX.shinR : BONE_IDX.shinL;
    setB(pose, leadTh, -1.12 * d - 0.24, 0, outZ(dir, 0.26));
    setB(pose, leadKn, 1.28 * d + 0.24, 0, 0);
    setB(pose, trailTh, 0.36 * d - 0.22, 0, outZ(-dir, 0.26));
    setB(pose, trailKn, 0.96 * d + 0.22, 0, 0);
    setB(pose, BONE_IDX.footL, -0.34, 0, 0);
    setB(pose, BONE_IDX.footR, -0.30, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -1.08 * d - 0.20, 0, outZ(1, -0.18 * d + 0.14));
    setB(pose, BONE_IDX.forearmL, -0.92, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -1.08 * d - 0.20, 0, outZ(-1, -0.18 * d + 0.14));
    setB(pose, BONE_IDX.forearmR, -0.92, 0, 0);
    return pose;
  }

  // 11. 1-2 EURO-STEP
  if (state.moveType === 'eurostep') {
    const dir = state.moveDir >= 0 ? 1 : -1;
    const sideWave = moveT < 0.45 ? smooth(moveT / 0.45) : 1 - 2 * smooth((moveT - 0.45) / 0.55);
    const stepLift = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [dir * sideWave * 0.36, -0.52 - 0.18 * stepLift, 0.10 * stepLift];
    setB(pose, BONE_IDX.hips, 0.22, dir * sideWave * 0.30, -dir * sideWave * 0.20);
    setB(pose, BONE_IDX.spine, 0.24, -dir * sideWave * 0.18, -dir * sideWave * 0.16);
    setB(pose, BONE_IDX.chest, 0.16, -dir * sideWave * 0.26, -dir * sideWave * 0.24);
    setB(pose, BONE_IDX.head, -0.38, headLookYaw * 0.35, dir * sideWave * 0.16);
    setB(pose, BONE_IDX.shoulderL, -1.55 - 0.45 * stepLift, 0, outZ(1, sideWave * -0.45));
    setB(pose, BONE_IDX.forearmL, -1.25, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -1.55 - 0.45 * stepLift, 0, outZ(-1, sideWave * 0.45));
    setB(pose, BONE_IDX.forearmR, -1.25, 0, 0);
    setB(pose, BONE_IDX.thighL, sideWave * -0.88 - 0.26, 0, outZ(1, 0.30));
    setB(pose, BONE_IDX.shinL, 0.92 + Math.max(0, sideWave) * 0.55, 0, 0);
    setB(pose, BONE_IDX.thighR, sideWave * 0.88 - 0.26, 0, outZ(-1, 0.30));
    setB(pose, BONE_IDX.shinR, 0.92 + Math.max(0, -sideWave) * 0.55, 0, 0);
    return pose;
  }

  // 12. 360 PRO SPIN MOVE
  if (state.moveType === 'spin_move') {
    const dir = state.moveDir >= 0 ? 1 : -1;
    const spin = moveT * Math.PI * 2 * dir;
    pose.hipsOffset = [0, -0.56 - 0.16 * Math.sin(moveT * Math.PI), 0];
    setB(pose, BONE_IDX.hips, 0.24, spin, 0);
    setB(pose, BONE_IDX.spine, 0.28, 0.18 * dir, 0);
    setB(pose, BONE_IDX.chest, 0.18, 0.22 * dir, 0);
    setB(pose, BONE_IDX.head, -0.34, -0.35 * dir, 0);
    setB(pose, BONE_IDX.thighL, -0.78, 0, outZ(1, 0.26));
    setB(pose, BONE_IDX.shinL, 1.24, 0, 0);
    setB(pose, BONE_IDX.footL, -0.34, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.54, 0, outZ(-1, 0.26));
    setB(pose, BONE_IDX.shinR, 0.96, 0, 0);
    setB(pose, BONE_IDX.footR, -0.30, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -1.04, 0, outZ(1, -0.22));
    setB(pose, BONE_IDX.forearmL, -1.42, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -1.04, 0, outZ(-1, -0.22));
    setB(pose, BONE_IDX.forearmR, -1.42, 0, 0);
    return pose;
  }

  // 13. RHYTHM STEPBACK
  if (state.moveType === 'stepback') {
    const hop = moveT < 0.26 ? -smooth(moveT / 0.26) : smooth((moveT - 0.26) / 0.45);
    pose.hipsOffset = [0, -0.58 + 0.14 * Math.abs(hop), -0.20 * hop];
    setB(pose, BONE_IDX.hips, 0.18 - 0.18 * Math.max(0, hop), domSign * -0.20, 0);
    setB(pose, BONE_IDX.spine, 0.28 * (1 - Math.max(0, hop) * 0.5), 0, 0);
    setB(pose, BONE_IDX.chest, 0.12 - 0.14 * Math.max(0, hop), domSign * -0.14, 0);
    setB(pose, BONE_IDX.head, -0.32, headLookYaw * 0.35, 0);
    setB(pose, BONE_IDX.thighL, -0.72, 0, outZ(1, 0.22));
    setB(pose, BONE_IDX.shinL, 1.16, 0, 0);
    setB(pose, BONE_IDX.footL, -0.32, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.82, 0, outZ(-1, 0.22));
    setB(pose, BONE_IDX.shinR, 1.24, 0, 0);
    setB(pose, BONE_IDX.footR, -0.34, 0, 0);
    setB(pose, domSh, -0.86, 0, outZ(domSign, -0.16));
    setB(pose, domFo, -1.32, 0, 0);
    setB(pose, offSh, -0.80, 0, outZ(-domSign, -0.24));
    setB(pose, offFo, -1.24, 0, 0);
    return pose;
  }

  // 14. VERTICAL ONE-HAND SHOT CONTEST / TWO-HAND REBOUND
  if (state.moveType === 'contest' || state.moveType === 'rebound') {
    const both = state.moveType === 'rebound';
    setB(pose, BONE_IDX.spine, -0.12, 0, 0);
    setB(pose, BONE_IDX.chest, -0.16, 0, 0);
    setB(pose, BONE_IDX.head, -0.30, headLookYaw * 0.35, 0);
    if (both) {
      setB(pose, domSh, -2.82, 0, outZ(domSign, 0.12));
      setB(pose, domFo, -0.10, 0, 0);
      setB(pose, offSh, -2.78, 0, outZ(-domSign, 0.14));
      setB(pose, offFo, -0.14, 0, 0);
      setB(pose, BONE_IDX.thighL, -0.28, 0, outZ(1, 0.12));
      setB(pose, BONE_IDX.shinL, 0.44, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.22, 0, outZ(-1, 0.12));
      setB(pose, BONE_IDX.shinR, 0.36, 0, 0);
    } else {
      // Disciplined one-hand vertical contest; off-arm stays low
      setB(pose, domSh, -2.68, 0, outZ(domSign, 0.06));
      setB(pose, domFo, -0.12, 0, 0);
      setB(pose, offSh, -0.52, 0, outZ(-domSign, 0.28));
      setB(pose, offFo, -0.88, 0, 0);
      setB(pose, BONE_IDX.thighL, -0.24, 0, outZ(1, 0.12));
      setB(pose, BONE_IDX.shinL, 0.38, 0, 0);
      setB(pose, BONE_IDX.thighR, -0.16, 0, outZ(-1, 0.12));
      setB(pose, BONE_IDX.shinR, 0.28, 0, 0);
    }
    return pose;
  }

  // 15. LUNGE STEAL SWIPE
  if (state.moveType === 'steal') {
    const l = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [0, -0.64 - 0.14 * l, 0.22 * l];
    setB(pose, BONE_IDX.spine, 0.38 * l + 0.18, domSign * -0.45 * l, 0);
    setB(pose, BONE_IDX.chest, 0.26 * l + 0.10, domSign * -0.42 * l, 0);
    setB(pose, BONE_IDX.head, -0.52 * l - 0.20, headLookYaw * 0.45, 0);
    setB(pose, domSh, -1.68 * l - 0.35, 0, 0);
    setB(pose, domFo, -0.18, 0, 0);
    setB(pose, offSh, -0.48, 0, outZ(-domSign, 0.72));
    setB(pose, offFo, -0.78, 0, 0);
    setB(pose, domTh, -0.92 * l - 0.30, 0, outZ(domSign, 0.22));
    setB(pose, domKn, 1.24 * l + 0.35, 0, 0);
    setB(pose, offTh, 0.24 * l - 0.24, 0, outZ(-domSign, 0.24));
    setB(pose, offKn, 0.72 * l + 0.35, 0, 0);
    return pose;
  }

  // 16. CHEST / OUTLET PASS WHIP
  if (state.moveType === 'pass') {
    const ext = Math.sin(moveT * Math.PI);
    pose.hipsOffset = [0, -0.42, 0.10 * ext];
    setB(pose, BONE_IDX.hips, 0.16, 0, 0);
    setB(pose, BONE_IDX.spine, 0.24 * ext + 0.16, 0, 0);
    setB(pose, BONE_IDX.head, -0.32, headLookYaw * 0.5, 0);
    setB(pose, BONE_IDX.thighL, -0.58, 0, outZ(1, 0.18));
    setB(pose, BONE_IDX.shinL, 0.96, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.42, 0, outZ(-1, 0.18));
    setB(pose, BONE_IDX.shinR, 0.76, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -1.35 * ext - 0.35, 0, outZ(1, 0.12));
    setB(pose, BONE_IDX.forearmL, -0.15 - 0.95 * (1 - ext), 0, 0);
    setB(pose, BONE_IDX.shoulderR, -1.35 * ext - 0.35, 0, outZ(-1, 0.12));
    setB(pose, BONE_IDX.forearmR, -0.15 - 0.95 * (1 - ext), 0, 0);
    return pose;
  }

  // 17. SOLID PHYSICAL SCREEN SET
  if (state.screenActive || state.moveType === 'screen') {
    pose.hipsOffset = [0, -0.46, 0];
    setB(pose, BONE_IDX.hips, 0.16, 0, 0);
    setB(pose, BONE_IDX.spine, 0.18, 0, 0);
    setB(pose, BONE_IDX.head, -0.26, headLookYaw * 0.4, 0);
    setB(pose, BONE_IDX.thighL, -0.56, 0, outZ(1, 0.30));
    setB(pose, BONE_IDX.shinL, 0.96, 0, 0);
    setB(pose, BONE_IDX.footL, -0.32, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.56, 0, outZ(-1, 0.30));
    setB(pose, BONE_IDX.shinR, 0.96, 0, 0);
    setB(pose, BONE_IDX.footR, -0.32, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -0.82, 0, outZ(1, -0.32));
    setB(pose, BONE_IDX.forearmL, -1.68, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -0.82, 0, outZ(-1, -0.32));
    setB(pose, BONE_IDX.forearmR, -1.68, 0, 0);
    return pose;
  }

  // 17b. PICKUP CHECK-UP / TRIPLE-THREAT HOLD (both hands grip ball, zero phantom dribble!)
  if (state.moveType === 'check_hold') {
    const scan = Math.sin(simTime * 2.3 + state.slotIndex);
    pose.hipsOffset = [scan * 0.04, -0.48, 0];
    setB(pose, BONE_IDX.hips, 0.18, scan * 0.08, 0);
    setB(pose, BONE_IDX.spine, 0.20, 0, 0);
    setB(pose, BONE_IDX.chest, 0.12, 0, 0);
    setB(pose, BONE_IDX.head, -0.34, headLookYaw + scan * 0.16, 0);
    setB(pose, BONE_IDX.thighL, -0.64, 0, outZ(1, 0.22));
    setB(pose, BONE_IDX.shinL, 1.04, 0, 0);
    setB(pose, BONE_IDX.footL, -0.30, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.50, 0, outZ(-1, 0.22));
    setB(pose, BONE_IDX.shinR, 0.90, 0, 0);
    setB(pose, BONE_IDX.footR, -0.26, 0, 0);
    if (hasBall) {
      setB(pose, BONE_IDX.shoulderL, -0.86, 0, outZ(1, -0.18));
      setB(pose, BONE_IDX.forearmL, -1.24, 0, 0);
      setB(pose, BONE_IDX.shoulderR, -0.86, 0, outZ(-1, -0.18));
      setB(pose, BONE_IDX.forearmR, -1.24, 0, 0);
    } else {
      // Top defender hands ready to receive/check or contest pass-in
      setB(pose, BONE_IDX.shoulderL, -0.78, 0, outZ(1, 0.42));
      setB(pose, BONE_IDX.forearmL, -0.82, 0, 0);
      setB(pose, BONE_IDX.shoulderR, -0.78, 0, outZ(-1, 0.42));
      setB(pose, BONE_IDX.forearmR, -0.82, 0, 0);
    }
    return pose;
  }

  // 18. DEEP WIDE DEFENSIVE LOCK-UP STANCE
  const isOnDefense = state.team === 'defense' || (isUserDefense && state.id.startsWith('home_'));
  if (isOnDefense && !hasBall) {
    const shuf = moving ? Math.sin(phase) * 0.44 : Math.sin(simTime * 3.1 + state.slotIndex) * 0.10;
    const bob = moving ? Math.abs(Math.sin(phase)) * 0.10 : Math.sin(simTime * 2.5 + state.slotIndex) * 0.04;
    pose.hipsOffset = [shuf * 0.08, -0.64 + bob, 0];
    setB(pose, BONE_IDX.hips, 0.24, shuf * 0.18, state.leanAngle * 0.5);
    setB(pose, BONE_IDX.spine, 0.28, -shuf * 0.14, 0);
    setB(pose, BONE_IDX.chest, 0.16, 0, 0);
    setB(pose, BONE_IDX.head, -0.46, headLookYaw, 0);
    setB(pose, BONE_IDX.thighL, -0.82 + shuf * 0.34, 0.20, outZ(1, 0.36));
    setB(pose, BONE_IDX.shinL, 1.30 + Math.max(0, -shuf) * 0.24, 0, 0);
    setB(pose, BONE_IDX.footL, -0.40, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.82 - shuf * 0.34, -0.20, outZ(-1, 0.36));
    setB(pose, BONE_IDX.shinR, 1.30 + Math.max(0, shuf) * 0.24, 0, 0);
    setB(pose, BONE_IDX.footR, -0.40, 0, 0);
    // Low ball-hawk hand + high passing-lane contest hand!
    setB(pose, domSh, -1.32, 0, outZ(domSign, 0.68));
    setB(pose, domFo, -0.52, 0, 0);
    setB(pose, offSh, -0.58, 0, outZ(-domSign, 0.86));
    setB(pose, offFo, -0.68, 0, 0);
    return pose;
  }

  // 19. AGGRESSIVE LOW-SHOULDER 3D DRIVE / SPRINT / IN-PHASE DRIBBLE
  if (moving) {
    const sprintNorm = clamp01(speed / 13.5);
    const swing = Math.sin(phase);
    const cos2 = Math.cos(phase * 2);
    const baseDrop = hasBall ? -0.58 - (1 - bounce) * 0.08 : -0.34;
    pose.hipsOffset = [0, baseDrop + Math.abs(cos2) * 0.14 * sprintNorm, 0];
    setB(pose, BONE_IDX.hips, hasBall ? 0.24 + 0.08 * sprintNorm : 0.18 + 0.08 * sprintNorm, swing * 0.18 * sprintNorm, state.leanAngle * 0.75);
    setB(pose, BONE_IDX.spine, hasBall ? 0.28 + 0.10 * sprintNorm : 0.20 + 0.08 * sprintNorm, -swing * 0.18 * sprintNorm, -state.leanAngle * 0.35);
    setB(pose, BONE_IDX.chest, hasBall ? 0.16 + 0.08 * sprintNorm : 0.12 + 0.06 * sprintNorm, -swing * 0.22 * sprintNorm, hasBall ? -dribHandSign * 0.10 : 0);
    setB(pose, BONE_IDX.head, hasBall ? -0.54 : -0.38, headLookYaw, 0);

    const legAmp = 0.46 + 0.36 * sprintNorm;
    setB(pose, BONE_IDX.thighL, swing * legAmp - (hasBall ? 0.48 : 0.28), 0, outZ(1, hasBall ? 0.16 : 0.08));
    setB(pose, BONE_IDX.shinL, (hasBall ? 0.68 : 0.44) + Math.max(0, -swing) * 1.05 * (0.65 + 0.35 * sprintNorm), 0, 0);
    setB(pose, BONE_IDX.footL, swing < 0 ? 0.34 * sprintNorm : -0.28, 0, 0);

    setB(pose, BONE_IDX.thighR, -swing * legAmp - (hasBall ? 0.48 : 0.28), 0, outZ(-1, hasBall ? 0.16 : 0.08));
    setB(pose, BONE_IDX.shinR, (hasBall ? 0.68 : 0.44) + Math.max(0, swing) * 1.05 * (0.65 + 0.35 * sprintNorm), 0, 0);
    setB(pose, BONE_IDX.footR, swing > 0 ? 0.34 * sprintNorm : -0.28, 0, 0);

    if (hasBall) {
      // 100% IN-PHASE dribble hand wave: bounce=1 -> palm UP cupping ball at waist; bounce=0 -> elbow extends DOWN pushing ball!
      setB(pose, actSh, -0.76 + bounce * 0.32, 0, outZ(dribHandSign, 0.28));
      setB(pose, actFo, -0.52 - bounce * 0.84, 0, 0);
      setB(pose, actHa, 0.46 - bounce * 0.72, 0, 0);
      // Active protective off-arm guard bar
      setB(pose, grdSh, -0.68 - swing * dribHandSign * 0.12, 0, outZ(-dribHandSign, 0.56));
      setB(pose, grdFo, -1.16, 0, 0);
    } else {
      const armAmp = 0.46 + 0.34 * sprintNorm;
      setB(pose, BONE_IDX.shoulderL, -swing * armAmp, 0, outZ(1, 0.10));
      setB(pose, BONE_IDX.forearmL, -0.84 - Math.max(0, swing) * 0.30, 0, 0);
      setB(pose, BONE_IDX.shoulderR, swing * armAmp, 0, outZ(-1, 0.10));
      setB(pose, BONE_IDX.forearmR, -0.84 - Math.max(0, -swing) * 0.30, 0, 0);
    }
    return pose;
  }

  // 20. ALIVE COILED IDLE (Live Size-Up Rhythm with Ball / Ready Wing Stance!)
  const breath = Math.sin(simTime * 2.4 + state.slotIndex * 1.3);
  const sz = Math.sin(state.sizeupPhase || simTime * 1.9 + state.slotIndex);
  if (hasBall) {
    // Deep coiled triple-threat / live size-up crouch with rhythmic lateral sway & shoulder jabs!
    pose.hipsOffset = [sz * 0.14, -0.54 - (1 - bounce) * 0.08 + breath * 0.025, 0.04 * Math.abs(sz)];
    setB(pose, BONE_IDX.hips, 0.22, sz * 0.16, -sz * 0.08);
    setB(pose, BONE_IDX.spine, 0.26 + breath * 0.02, -sz * 0.14, sz * 0.08);
    setB(pose, BONE_IDX.chest, 0.16, -sz * 0.18, sz * 0.12);
    setB(pose, BONE_IDX.head, -0.44, headLookYaw + sz * 0.10, -sz * 0.08);

    // Wide staggered basketball base
    const leadTh = dribHandSign > 0 ? BONE_IDX.thighR : BONE_IDX.thighL;
    const leadKn = dribHandSign > 0 ? BONE_IDX.shinR : BONE_IDX.shinL;
    const leadFt = dribHandSign > 0 ? BONE_IDX.footR : BONE_IDX.footL;
    const trailTh = dribHandSign > 0 ? BONE_IDX.thighL : BONE_IDX.thighR;
    const trailKn = dribHandSign > 0 ? BONE_IDX.shinL : BONE_IDX.shinR;
    const trailFt = dribHandSign > 0 ? BONE_IDX.footL : BONE_IDX.footR;
    setB(pose, leadTh, -0.78 - (1 - bounce) * 0.08, 0, outZ(-dribHandSign, 0.24));
    setB(pose, leadKn, 1.22 + (1 - bounce) * 0.10, 0, 0);
    setB(pose, leadFt, -0.34, 0, 0);
    setB(pose, trailTh, -0.52 - (1 - bounce) * 0.06, 0, outZ(dribHandSign, 0.26));
    setB(pose, trailKn, 0.96 + (1 - bounce) * 0.08, 0, 0);
    setB(pose, trailFt, -0.30, 0, 0);

    // 100% IN-PHASE dribble push/cushion!
    setB(pose, actSh, -0.74 + bounce * 0.30, 0, outZ(dribHandSign, 0.26));
    setB(pose, actFo, -0.50 - bounce * 0.86, 0, 0);
    setB(pose, actHa, 0.48 - bounce * 0.72, 0, 0);
    setB(pose, grdSh, -0.62 + sz * 0.08, 0, outZ(-dribHandSign, 0.48));
    setB(pose, grdFo, -1.16, 0, 0);
  } else {
    // Ready catch-and-shoot off-ball athletic crouch
    pose.hipsOffset = [sz * 0.05, -0.34 + breath * 0.025, 0];
    setB(pose, BONE_IDX.hips, 0.16, sz * 0.08, 0);
    setB(pose, BONE_IDX.spine, 0.18 + breath * 0.02, 0, 0);
    setB(pose, BONE_IDX.chest, 0.10, 0, 0);
    setB(pose, BONE_IDX.head, -0.30, headLookYaw, 0);
    setB(pose, BONE_IDX.thighL, -0.46, 0, outZ(1, 0.18));
    setB(pose, BONE_IDX.shinL, 0.80, 0, 0);
    setB(pose, BONE_IDX.footL, -0.26, 0, 0);
    setB(pose, BONE_IDX.thighR, -0.38, 0, outZ(-1, 0.18));
    setB(pose, BONE_IDX.shinR, 0.72, 0, 0);
    setB(pose, BONE_IDX.footR, -0.24, 0, 0);
    setB(pose, BONE_IDX.shoulderL, -0.54 + breath * 0.04, 0, outZ(1, 0.22));
    setB(pose, BONE_IDX.forearmL, -0.96, 0, 0);
    setB(pose, BONE_IDX.shoulderR, -0.54 + breath * 0.04, 0, outZ(-1, 0.22));
    setB(pose, BONE_IDX.forearmR, -0.96, 0, 0);
  }
  return pose;
}

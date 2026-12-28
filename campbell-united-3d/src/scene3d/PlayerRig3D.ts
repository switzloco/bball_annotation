import * as THREE from 'three';
import type { CourtPlayer3D, RosterPlayer } from '../engine3d/types';
import { courtToWorld } from './CampbellPark3D';
import {
  addSkinnedPart,
  BONE_COUNT,
  BONE_IDX,
  buildArmGeo,
  buildCrewSockGeo,
  buildLegGeo,
  buildLegSleeveGeo,
  buildParkSleeveGeo,
  buildShortsLegGeo,
  buildShortsPelvisGeo,
  buildTorsoJerseyGeo,
  createHumanBones,
} from './SkinnedHumanBuilder';
import { evaluateBasketballPose, wrapAngle } from './MotionClips3D';

let sharedToonGrad: THREE.DataTexture | null = null;
export function getToonGradient(): THREE.DataTexture {
  if (sharedToonGrad) return sharedToonGrad;
  const data = new Uint8Array([
    144, 150, 166, 255,
    198, 202, 214, 255,
    238, 240, 246, 255,
    255, 255, 255, 255,
  ]);
  const tex = new THREE.DataTexture(data, 4, 1, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  sharedToonGrad = tex;
  return tex;
}

let sharedInkMat: THREE.MeshBasicMaterial | null = null;
export function getInkOutlineMaterial(): THREE.MeshBasicMaterial {
  if (sharedInkMat) return sharedInkMat;
  sharedInkMat = new THREE.MeshBasicMaterial({
    color: '#0b1120',
    side: THREE.BackSide,
  });
  return sharedInkMat;
}

let sharedContactShadowTex: THREE.CanvasTexture | null = null;
function getContactShadowTexture(): THREE.CanvasTexture | null {
  if (typeof document === 'undefined') return null;
  if (sharedContactShadowTex) return sharedContactShadowTex;
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext('2d');
  if (!ctx) return null;
  const g = ctx.createRadialGradient(64, 64, 8, 64, 64, 60);
  g.addColorStop(0, 'rgba(7, 13, 24, 0.56)');
  g.addColorStop(0.55, 'rgba(7, 13, 24, 0.24)');
  g.addColorStop(1, 'rgba(7, 13, 24, 0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  sharedContactShadowTex = tex;
  return tex;
}

function isLightHex(hex: string): boolean {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return false;
  const n = parseInt(clean, 16);
  const r = (n >> 16) & 255;
  const g = (n >> 8) & 255;
  const b = n & 255;
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62;
}

function shadeHex(hex: string, delta: number): string {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return hex;
  const n = parseInt(clean, 16);
  const r = Math.max(0, Math.min(255, ((n >> 16) & 255) + delta));
  const g = Math.max(0, Math.min(255, ((n >> 8) & 255) + delta));
  const b = Math.max(0, Math.min(255, (n & 255) + delta));
  return `#${((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)}`;
}

/** Static-part ink outline helper for rigid head hair / sneakers attached directly to bones. */
function addWithInk(
  parent: THREE.Object3D,
  geo: THREE.BufferGeometry,
  mat: THREE.Material,
  pos: [number, number, number],
  scale: [number, number, number] = [1, 1, 1],
  inkPad: [number, number, number] = [1.055, 1.032, 1.055],
  castShadow = true,
  rot?: [number, number, number]
): THREE.Mesh {
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(pos[0], pos[1], pos[2]);
  mesh.scale.set(scale[0], scale[1], scale[2]);
  if (rot) mesh.rotation.set(rot[0], rot[1], rot[2]);
  mesh.castShadow = castShadow;
  mesh.receiveShadow = false;
  parent.add(mesh);

  const ink = new THREE.Mesh(geo, getInkOutlineMaterial());
  ink.position.set(pos[0], pos[1], pos[2]);
  ink.scale.set(scale[0] * inkPad[0], scale[1] * inkPad[1], scale[2] * inkPad[2]);
  if (rot) ink.rotation.set(rot[0], rot[1], rot[2]);
  parent.add(ink);

  return mesh;
}

/**
 * Generates a 512x512 athletic jersey texture mapped onto our lofted skinned torso:
 * u=0.5 (x=256) faces +Z (FRONT), u=0.0/1.0 (x=0/512) wraps seamlessly at -Z (BACK).
 */
function makeJerseyTexture(
  jersey: string,
  primary: string,
  trim: string,
  isPark: boolean
): THREE.CanvasTexture | null {
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = primary;
  ctx.fillRect(0, 0, 512, 512);

  // Subtle athletic mesh vertical shading folds for cel depth
  const shade = shadeHex(primary, -22);
  ctx.fillStyle = shade;
  ctx.globalAlpha = 0.24;
  ctx.fillRect(0, 390, 512, 122);
  ctx.fillRect(108, 0, 40, 512);
  ctx.fillRect(364, 0, 40, 512);
  ctx.globalAlpha = 1;

  // Bold side racing panels & thin ink borders
  ctx.fillStyle = trim;
  ctx.fillRect(116, 0, 24, 512);
  ctx.fillRect(372, 0, 24, 512);
  ctx.fillStyle = '#0b1120';
  ctx.fillRect(113, 0, 3, 512);
  ctx.fillRect(140, 0, 3, 512);
  ctx.fillRect(369, 0, 3, 512);
  ctx.fillRect(396, 0, 3, 512);

  // Bottom hem ink band
  ctx.fillStyle = '#0b1120';
  ctx.fillRect(0, 492, 512, 20);
  ctx.fillStyle = trim;
  ctx.fillRect(0, 476, 512, 16);

  // Front V-neck collar (centered at x=256)
  ctx.fillStyle = trim;
  ctx.beginPath();
  ctx.moveTo(198, 0);
  ctx.lineTo(256, 78);
  ctx.lineTo(314, 0);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = '#0b1120';
  ctx.lineWidth = 6;
  ctx.stroke();

  ctx.fillStyle = shadeHex(primary, -34);
  ctx.beginPath();
  ctx.moveTo(212, 0);
  ctx.lineTo(256, 56);
  ctx.lineTo(300, 0);
  ctx.closePath();
  ctx.fill();

  const lightKit = isLightHex(primary);
  ctx.fillStyle = lightKit ? '#0f766e' : isPark ? '#fef9c3' : '#fde68a';
  ctx.font = '800 32px "Barlow Condensed", Impact, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(isPark ? 'CAMPBELL' : 'UNITED', 256, 128);

  // Front bold outlined jersey number (x=256)
  ctx.font = '900 205px "Barlow Condensed", Impact, sans-serif';
  ctx.lineWidth = 14;
  ctx.strokeStyle = '#0b1120';
  ctx.strokeText(jersey, 256, 294);
  ctx.fillStyle = lightKit ? '#0f766e' : '#ffffff';
  ctx.fillText(jersey, 256, 294);

  // Back bold outlined jersey number wrapped across UV seam (x=0 and x=512)
  ctx.font = '900 218px "Barlow Condensed", Impact, sans-serif';
  ctx.lineWidth = 14;
  for (const bx of [0, 512]) {
    ctx.strokeText(jersey, bx, 286);
    ctx.fillText(jersey, bx, 286);
  }
  ctx.fillStyle = trim;
  ctx.fillRect(0, 0, 52, 22);
  ctx.fillRect(460, 0, 52, 22);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

/**
 * True GPU-skinned ("FX Archer × NBA 2K Street") 17-bone basketball athlete!
 * - Zero Lego joint rings: continuous normal-extruded comic ink SkinnedMesh silhouettes!
 * - Full spine/chest counter-twist, ankle push-off, 60 FPS quaternion slerp blending!
 * - Exposes live 3D hand bone world positions for exact hand-synced basketball gathers/layups/dunks!
 */
export class PlayerRig3D {
  readonly root = new THREE.Group();
  readonly body = new THREE.Group();
  readonly ringMesh: THREE.Mesh;
  readonly rosterId: string;
  readonly bones: THREE.Bone[];
  readonly skeleton: THREE.Skeleton;

  private hipsRestPos: THREE.Vector3;
  private currentQuats: THREE.Quaternion[] = [];
  private tmpQuat = new THREE.Quaternion();
  private tmpEuler = new THREE.Euler(0, 0, 0, 'YXZ');
  private smoothedYaw = 0;
  private yawInitialized = false;

  private handLAnchor = new THREE.Object3D();
  private handRAnchor = new THREE.Object3D();
  private isLeftyPlayer: boolean;

  private contactShadowMesh: THREE.Mesh;
  private jerseyTex: THREE.CanvasTexture | null;
  private bioKey: string;
  private nameCanvas: HTMLCanvasElement | null = null;
  private nameTex: THREE.CanvasTexture | null = null;
  readonly nameSprite: THREE.Sprite | null = null;
  private lastBadgeKey = '';
  private displayJersey: string;
  private displayName: string;
  private isHomeTeam: boolean;
  private baseHeightScale: number;

  constructor(player: RosterPlayer, jerseyPrimary: string, jerseyTrim: string, isHomeTeam = true) {
    this.rosterId = player.id;
    this.displayJersey = player.jersey;
    this.displayName = player.shortName;
    this.isHomeTeam = isHomeTeam;
    const isParkJersey =
      isHomeTeam &&
      (jerseyPrimary.toLowerCase() === '#f8fafc' || jerseyPrimary.toLowerCase() === '#0f766e');
    const bio = player.biometrics;
    this.isLeftyPlayer = bio.dominantHand === 'L';
    this.bioKey = `${player.jersey}|${jerseyPrimary}|${bio.skinTone}|${bio.hairColor}|${bio.hairStyle}|${bio.beardStyle ?? ''}|${bio.glasses ? 1 : 0}|${bio.heightInches}|${bio.buildType}|${bio.dominantHand}|${bio.shoeColor}`;

    const grad = getToonGradient();
    const inkMat = getInkOutlineMaterial();
    const skinMat = new THREE.MeshToonMaterial({ color: bio.skinTone, gradientMap: grad });
    const skinDarkMat = new THREE.MeshToonMaterial({ color: shadeHex(bio.skinTone, -26), gradientMap: grad });
    const hairMat = new THREE.MeshToonMaterial({ color: bio.hairColor, gradientMap: grad });
    const hairShadowMat = new THREE.MeshToonMaterial({ color: shadeHex(bio.hairColor, -22), gradientMap: grad });
    const hairHiMat = new THREE.MeshToonMaterial({ color: shadeHex(bio.hairColor, 18), gradientMap: grad });
    this.jerseyTex = makeJerseyTexture(player.jersey, jerseyPrimary, jerseyTrim, isParkJersey);
    const jerseyMat = this.jerseyTex
      ? new THREE.MeshToonMaterial({ map: this.jerseyTex, gradientMap: grad })
      : new THREE.MeshToonMaterial({ color: jerseyPrimary, gradientMap: grad });
    const jerseySolidMat = new THREE.MeshToonMaterial({ color: jerseyPrimary, gradientMap: grad });
    const shortsColor = isParkJersey
      ? '#0f766e'
      : isHomeTeam
        ? '#7f1d1d'
        : '#334155';
    const shortsMat = new THREE.MeshToonMaterial({ color: shortsColor, gradientMap: grad });
    const sockMat = new THREE.MeshToonMaterial({ color: isHomeTeam ? '#f8fafc' : '#1e293b', gradientMap: grad });
    const soleMat = new THREE.MeshToonMaterial({ color: '#f1f5f9', gradientMap: grad });
    const shoeMat = new THREE.MeshToonMaterial({ color: bio.shoeColor, gradientMap: grad });
    const shoeAccentMat = new THREE.MeshToonMaterial({ color: shadeHex(bio.shoeColor, -34), gradientMap: grad });
    const inkFlatMat = new THREE.MeshBasicMaterial({ color: '#0b1120' });
    const scleraMat = new THREE.MeshBasicMaterial({ color: '#f8fafc' });
    const catchlightMat = new THREE.MeshBasicMaterial({ color: '#ffffff' });

    this.baseHeightScale = Math.max(0.86, Math.min(1.18, bio.heightInches / 73));
    const heightScale = this.baseHeightScale;
    const widthScale =
      bio.buildType === 'power'
        ? 1.13
        : bio.buildType === 'stocky'
          ? 1.12
          : bio.buildType === 'lean'
            ? 0.90
            : 1.0;

    // Soft radial contact shadow grounded beneath feet
    const shadowTex = getContactShadowTexture();
    const shadowMatParams: THREE.MeshBasicMaterialParameters = {
      color: shadowTex ? '#ffffff' : '#0b1120',
      transparent: true,
      opacity: shadowTex ? 0.9 : 0.35,
      depthWrite: false,
    };
    if (shadowTex) shadowMatParams.map = shadowTex;
    this.contactShadowMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(2.75, 2.75),
      new THREE.MeshBasicMaterial(shadowMatParams)
    );
    this.contactShadowMesh.rotation.x = -Math.PI * 0.5;
    this.contactShadowMesh.position.y = 0.035;
    this.root.add(this.contactShadowMesh);

    // Selection / Controlled Player halo ring on floor
    this.ringMesh = new THREE.Mesh(
      new THREE.RingGeometry(1.06, 1.38, 32),
      new THREE.MeshBasicMaterial({ color: '#facc15', side: THREE.DoubleSide, transparent: true, opacity: 0.92 })
    );
    this.ringMesh.rotation.x = -Math.PI * 0.5;
    this.ringMesh.position.y = 0.055;
    this.ringMesh.visible = false;
    this.root.add(this.ringMesh);

    // === BUILD 17-BONE SKELETON IN CLEAN UNSCALED REST POSE FIRST ===
    const rigBones = createHumanBones();
    this.bones = rigBones.bones;
    this.skeleton = rigBones.skeleton;
    this.hipsRestPos = rigBones.hipsRestPos;
    this.currentQuats = this.bones.map((b) => b.quaternion.clone());

    this.root.add(this.body);
    this.body.add(this.bones[BONE_IDX.hips]);
    this.body.updateMatrixWorld(true);

    // === BIND CONTINUOUS GPU-SKINNED ATHLETE PARTS (side=+1 is LEFT/+X, side=-1 is RIGHT/-X!) ===
    addSkinnedPart(this.body, this.skeleton, buildTorsoJerseyGeo(), jerseyMat, inkMat, 0.026, true, 'torso_jersey');
    addSkinnedPart(this.body, this.skeleton, buildShortsPelvisGeo(), shortsMat, inkMat, 0.024, true, 'shorts_pelvis');
    addSkinnedPart(this.body, this.skeleton, buildShortsLegGeo(1), shortsMat, inkMat, 0.022, true, 'shorts_leg_L');
    addSkinnedPart(this.body, this.skeleton, buildShortsLegGeo(-1), shortsMat, inkMat, 0.022, true, 'shorts_leg_R');

    addSkinnedPart(this.body, this.skeleton, buildArmGeo(1), skinMat, inkMat, 0.020, true, 'arm_L');
    addSkinnedPart(this.body, this.skeleton, buildArmGeo(-1), skinMat, inkMat, 0.020, true, 'arm_R');
    if (isParkJersey) {
      addSkinnedPart(this.body, this.skeleton, buildParkSleeveGeo(1), jerseySolidMat, inkMat, 0.020, false, 'sleeve_L');
      addSkinnedPart(this.body, this.skeleton, buildParkSleeveGeo(-1), jerseySolidMat, inkMat, 0.020, false, 'sleeve_R');
    }

    addSkinnedPart(this.body, this.skeleton, buildLegGeo(1), skinMat, inkMat, 0.020, true, 'leg_L');
    addSkinnedPart(this.body, this.skeleton, buildLegGeo(-1), skinMat, inkMat, 0.020, true, 'leg_R');
    addSkinnedPart(this.body, this.skeleton, buildCrewSockGeo(1), sockMat, inkMat, 0.016, false, 'sock_L');
    addSkinnedPart(this.body, this.skeleton, buildCrewSockGeo(-1), sockMat, inkMat, 0.016, false, 'sock_R');

    // Signature leg sleeves / knee braces skinned cleanly across knee!
    if (bio.accessoryTag === 'blue_sleeves') {
      const slMat = new THREE.MeshToonMaterial({ color: '#2563eb', gradientMap: grad });
      addSkinnedPart(this.body, this.skeleton, buildLegSleeveGeo(1, 2.04, 1.18), slMat, inkMat, 0.015, false);
      addSkinnedPart(this.body, this.skeleton, buildLegSleeveGeo(-1, 2.04, 1.18), slMat, inkMat, 0.015, false);
    } else if (bio.accessoryTag === 'white_left_sleeve') {
      const slMat = new THREE.MeshToonMaterial({ color: '#f8fafc', gradientMap: grad });
      addSkinnedPart(this.body, this.skeleton, buildLegSleeveGeo(1, 2.08, 1.14), slMat, inkMat, 0.015, false);
    } else if (bio.accessoryTag === 'black_right_brace') {
      const slMat = new THREE.MeshToonMaterial({ color: '#0f172a', gradientMap: grad });
      addSkinnedPart(this.body, this.skeleton, buildLegSleeveGeo(-1, 2.02, 1.32), slMat, inkMat, 0.016, false);
    }

    // === ATTACH DOMINANT WRISTBAND & HAND BALL ANCHORS ===
    const domFoBone = this.bones[this.isLeftyPlayer ? BONE_IDX.forearmL : BONE_IDX.forearmR];
    const wbMat = new THREE.MeshToonMaterial({
      color: isParkJersey ? '#fef08a' : '#f8fafc',
      gradientMap: grad,
    });
    const wb = new THREE.Mesh(new THREE.CylinderGeometry(0.118, 0.116, 0.16, 10), wbMat);
    wb.position.set(0, -0.78, 0);
    domFoBone.add(wb);

    this.handLAnchor.position.set(0, -0.22, 0.12);
    this.handRAnchor.position.set(0, -0.22, 0.12);
    this.bones[BONE_IDX.handL].add(this.handLAnchor);
    this.bones[BONE_IDX.handR].add(this.handRAnchor);

    // === ATTACH 3-PART SCULPTED SNEAKERS TO FOOT BONES (local y=0 corresponds to world y=0.28) ===
    const midsoleGeo = new THREE.BoxGeometry(0.35, 0.11, 0.72);
    const upperShoeGeo = new THREE.CylinderGeometry(0.155, 0.185, 0.22, 12);
    const toeBoxGeo = new THREE.SphereGeometry(0.185, 10, 8);
    const heelGeo = new THREE.BoxGeometry(0.32, 0.28, 0.24);
    for (const footBoneIdx of [BONE_IDX.footL, BONE_IDX.footR]) {
      const shoeGrp = new THREE.Group();
      shoeGrp.position.set(0, -0.13, 0.13);
      addWithInk(shoeGrp, midsoleGeo, soleMat, [0, -0.095, 0.04], [1, 1, 1], [1.06, 1.16, 1.05]);
      addWithInk(shoeGrp, upperShoeGeo, shoeMat, [0, 0.06, -0.02], [1.02, 1.0, 1.66], [1.06, 1.08, 1.05]);
      addWithInk(shoeGrp, toeBoxGeo, shoeAccentMat, [0, 0.01, 0.27], [0.92, 0.58, 0.88], [1.08, 1.12, 1.08]);
      addWithInk(shoeGrp, heelGeo, shoeMat, [0, 0.10, -0.20], [1, 1, 1], [1.08, 1.08, 1.08]);
      this.bones[footBoneIdx].add(shoeGrp);
    }

    // === ATTACH NECK & SCULPTED HEAD + FACE + HAIR TO HEAD BONE (world head bone = (0, 5.50, 0)) ===
    const neckMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.185, 0.23, 0.44, 12), skinDarkMat);
    neckMesh.position.set(0, 0.14, 0);
    this.bones[BONE_IDX.neck].add(neckMesh);

    // Offset head features relative to head bone (world y=5.50 -> head center y=5.84 is local y=+0.34)
    const headGrp = new THREE.Group();
    headGrp.position.set(0, -5.50, 0);
    this.bones[BONE_IDX.head].add(headGrp);

    const headGeo = new THREE.SphereGeometry(0.49, 22, 16);
    addWithInk(headGrp, headGeo, skinMat, [0, 5.84, 0], [0.92, 1.06, 0.96], [1.052, 1.048, 1.052]);

    const earGeo = new THREE.SphereGeometry(0.088, 10, 8);
    addWithInk(headGrp, earGeo, skinDarkMat, [-0.435, 5.82, -0.02], [0.55, 1.25, 0.80], [1.14, 1.12, 1.14], false);
    addWithInk(headGrp, earGeo, skinMat, [0.435, 5.82, -0.02], [0.55, 1.25, 0.80], [1.14, 1.12, 1.14], false);

    const nose = new THREE.Mesh(new THREE.BoxGeometry(0.068, 0.145, 0.08), skinDarkMat);
    nose.position.set(0, 5.79, 0.462);
    nose.rotation.x = -0.18;
    headGrp.add(nose);

    const browGeo = new THREE.BoxGeometry(0.155, 0.036, 0.03);
    const eyeWhiteGeo = new THREE.SphereGeometry(0.068, 10, 8);
    const pupilGeo = new THREE.SphereGeometry(0.038, 8, 8);
    const catchGeo = new THREE.SphereGeometry(0.015, 6, 6);
    for (const side of [-1, 1]) {
      const brow = new THREE.Mesh(browGeo, inkFlatMat);
      brow.position.set(side * 0.155, 5.95, 0.435);
      brow.rotation.z = side * -0.10;
      brow.rotation.y = side * 0.24;
      headGrp.add(brow);

      const sclera = new THREE.Mesh(eyeWhiteGeo, scleraMat);
      sclera.position.set(side * 0.152, 5.865, 0.422);
      sclera.scale.set(1.18, 0.72, 0.48);
      sclera.rotation.y = side * 0.22;
      headGrp.add(sclera);

      const pupil = new THREE.Mesh(pupilGeo, inkFlatMat);
      pupil.position.set(side * 0.150, 5.865, 0.448);
      pupil.scale.set(0.95, 0.95, 0.50);
      headGrp.add(pupil);

      const catchDot = new THREE.Mesh(catchGeo, catchlightMat);
      catchDot.position.set(side * 0.150 + 0.015, 5.880, 0.465);
      headGrp.add(catchDot);
    }

    const beard = bio.beardStyle ?? (bio.hairStyle === 'beard_full' ? 'full' : 'none');
    if (beard !== 'full') {
      const mouth = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.024, 0.022), inkFlatMat);
      mouth.position.set(0, 5.635, 0.440);
      headGrp.add(mouth);
    }

    // === 3D HAIRSTYLES (NATURAL TAPERED CURLY TOP FOR JOSH — ZERO SIDE BULGE!) ===
    if (bio.hairStyle === 'curly') {
      const capGeo = new THREE.SphereGeometry(0.495, 18, 12, 0, Math.PI * 2, 0, Math.PI * 0.48);
      addWithInk(headGrp, capGeo, hairShadowMat, [0, 5.89, -0.025], [0.945, 1.04, 0.975], [1.026, 1.024, 1.026], false);
      const tufts: [number, number, number, number, number, number, number][] = [
        [0.00, 6.32, -0.02, 0.185, 1.25, 0.66, 1.25],
        [-0.17, 6.27, 0.06, 0.150, 1.08, 0.65, 1.15],
        [0.17, 6.27, 0.06, 0.150, 1.08, 0.65, 1.15],
        [-0.08, 6.30, 0.20, 0.135, 1.05, 0.62, 1.05],
        [0.09, 6.29, 0.21, 0.135, 1.05, 0.62, 1.05],
        [-0.22, 6.20, -0.10, 0.140, 0.95, 0.68, 1.10],
        [0.22, 6.20, -0.10, 0.140, 0.95, 0.68, 1.10],
        [0.00, 6.23, -0.24, 0.165, 1.22, 0.72, 1.02],
        [-0.15, 6.18, -0.26, 0.135, 1.02, 0.70, 1.02],
        [0.15, 6.18, -0.26, 0.135, 1.02, 0.70, 1.02],
        [-0.02, 6.20, 0.30, 0.105, 1.15, 0.60, 0.85],
        [0.14, 6.17, 0.28, 0.095, 1.05, 0.58, 0.80],
        [-0.18, 6.16, 0.25, 0.092, 0.98, 0.56, 0.80],
      ];
      const tuftGeo = new THREE.SphereGeometry(1, 10, 8);
      tufts.forEach(([tx, ty, tz, tr, sx, sy, sz], i) => {
        const mat = i % 4 === 0 ? hairHiMat : i % 3 === 0 ? hairShadowMat : hairMat;
        addWithInk(headGrp, tuftGeo, mat, [tx, ty, tz], [tr * sx, tr * sy, tr * sz], [1.07, 1.08, 1.07], false);
      });
    } else if (bio.hairStyle === 'bun') {
      const capGeo = new THREE.SphereGeometry(0.505, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.52);
      addWithInk(headGrp, capGeo, hairMat, [0, 5.90, -0.025], [0.945, 1.04, 0.97], [1.026, 1.024, 1.026], false);
      addWithInk(headGrp, new THREE.SphereGeometry(0.20, 12, 10), hairMat, [0, 6.38, -0.24], [1.0, 0.92, 1.05], [1.08, 1.08, 1.08], false);
      const tie = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.025, 6, 12), inkFlatMat);
      tie.position.set(0, 6.26, -0.18);
      tie.rotation.x = Math.PI * 0.35;
      headGrp.add(tie);
    } else if (bio.hairStyle === 'buzz') {
      const buzzMesh = new THREE.Mesh(
        new THREE.SphereGeometry(0.498, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.44),
        new THREE.MeshToonMaterial({ color: bio.hairColor, gradientMap: grad, transparent: true, opacity: 0.92 })
      );
      buzzMesh.position.set(0, 5.90, -0.02);
      buzzMesh.scale.set(0.928, 1.045, 0.962);
      headGrp.add(buzzMesh);
    } else if (bio.hairStyle === 'bald') {
      const shine = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 10, 8),
        new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.22 })
      );
      shine.position.set(-0.14, 6.24, 0.14);
      shine.scale.set(1.2, 0.35, 0.72);
      shine.rotation.z = 0.25;
      headGrp.add(shine);
    } else {
      const capGeo = new THREE.SphereGeometry(0.505, 18, 12, 0, Math.PI * 2, 0, Math.PI * 0.49);
      addWithInk(headGrp, capGeo, hairMat, [0, 5.90, -0.028], [0.95, 1.04, 0.975], [1.026, 1.024, 1.026], false);
      addWithInk(headGrp, new THREE.SphereGeometry(0.19, 12, 8), hairHiMat, [0.02, 6.24, 0.20], [1.45, 0.48, 0.85], [1.07, 1.09, 1.07], false);
    }

    // === SCULPTED 3D JAWLINE BEARD ===
    if (beard === 'full' || beard === 'trimmed' || beard === 'stubble') {
      const bScale = beard === 'full' ? 1.0 : beard === 'trimmed' ? 0.84 : 0.68;
      const bGeo = new THREE.SphereGeometry(0.425, 14, 10, 0, Math.PI * 2, Math.PI * 0.45, Math.PI * 0.50);
      const bMat = beard === 'stubble'
        ? new THREE.MeshToonMaterial({ color: bio.hairColor, gradientMap: grad, transparent: true, opacity: 0.46 })
        : hairMat;
      const bMesh = new THREE.Mesh(bGeo, bMat);
      bMesh.position.set(0, 5.71, 0.105);
      bMesh.scale.set(0.92 * bScale, 0.90 * bScale, 0.88 * bScale);
      headGrp.add(bMesh);
      if (beard === 'full') {
        const inkBeard = new THREE.Mesh(bGeo, inkMat);
        inkBeard.position.copy(bMesh.position);
        inkBeard.scale.set(bMesh.scale.x * 1.05, bMesh.scale.y * 1.05, bMesh.scale.z * 1.05);
        headGrp.add(inkBeard);
        const stache = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.048, 0.06), hairMat);
        stache.position.set(0, 5.665, 0.445);
        headGrp.add(stache);
      }
    }

    // === HIGH-CONTRAST 3D ATHLETIC GLASSES WITH TEMPLE ARMS FOR DONNIE (#5) ===
    if (bio.glasses) {
      const rimMat = new THREE.MeshStandardMaterial({ color: '#e2e8f0', metalness: 0.72, roughness: 0.25 });
      const lensMat = new THREE.MeshBasicMaterial({ color: '#bae6fd', transparent: true, opacity: 0.42 });
      const frameGeo = new THREE.BoxGeometry(0.24, 0.025, 0.032);
      const sideBarGeo = new THREE.BoxGeometry(0.025, 0.14, 0.032);
      const templeGeo = new THREE.BoxGeometry(0.022, 0.024, 0.49);
      for (const side of [-1, 1]) {
        const cx = side * 0.165;
        const top = new THREE.Mesh(frameGeo, rimMat);
        top.position.set(cx, 5.93, 0.468);
        headGrp.add(top);
        const bot = new THREE.Mesh(frameGeo, rimMat);
        bot.position.set(cx, 5.80, 0.468);
        headGrp.add(bot);
        const inner = new THREE.Mesh(sideBarGeo, rimMat);
        inner.position.set(cx - side * 0.11, 5.865, 0.468);
        headGrp.add(inner);
        const outer = new THREE.Mesh(sideBarGeo, rimMat);
        outer.position.set(cx + side * 0.11, 5.865, 0.468);
        headGrp.add(outer);

        const lens = new THREE.Mesh(new THREE.PlaneGeometry(0.21, 0.115), lensMat);
        lens.position.set(cx, 5.865, 0.465);
        headGrp.add(lens);

        const temple = new THREE.Mesh(templeGeo, rimMat);
        temple.position.set(side * 0.435, 5.885, 0.22);
        temple.rotation.y = side * -0.30;
        headGrp.add(temple);
      }
      const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.028, 0.03), rimMat);
      bridge.position.set(0, 5.885, 0.478);
      headGrp.add(bridge);
    }

    // Apply height & athletic build scaling AFTER binding skeleton so boneInverses stay pure!
    this.body.scale.set(widthScale, heightScale, widthScale);

    // Compact sleek floating nameplate pill (browser only)
    if (typeof document !== 'undefined') {
      this.nameCanvas = document.createElement('canvas');
      this.nameCanvas.width = 256;
      this.nameCanvas.height = 56;
      this.nameTex = new THREE.CanvasTexture(this.nameCanvas);
      this.nameTex.colorSpace = THREE.SRGBColorSpace;
      const spMat = new THREE.SpriteMaterial({
        map: this.nameTex,
        transparent: true,
        depthTest: false,
      });
      this.nameSprite = new THREE.Sprite(spMat);
      this.nameSprite.position.set(0, 7.12 * heightScale, 0);
      this.nameSprite.scale.set(3.25, 0.72, 1.0);
      this.nameSprite.renderOrder = 10;
      this.root.add(this.nameSprite);
    }
  }

  private redrawNameplate(
    isControlled: boolean,
    hasBall: boolean,
    isHot: boolean,
    isUserDefense: boolean
  ): void {
    if (!this.nameCanvas || !this.nameTex) return;
    const ctx = this.nameCanvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, 256, 56);

    const accent = hasBall
      ? isControlled || this.isHomeTeam ? '#facc15' : '#fb923c'
      : isControlled
        ? isUserDefense ? '#22d3ee' : '#facc15'
        : this.isHomeTeam ? '#34d399' : '#f87171';
    const label = `#${this.displayJersey} ${this.displayName}${isHot ? ' 🔥' : ''}`;

    ctx.font = hasBall
      ? '800 26px "Barlow Condensed", Impact, system-ui, sans-serif'
      : '800 24px "Barlow Condensed", Impact, system-ui, sans-serif';
    const pad = hasBall ? 48 : 42;
    const tw = Math.min(244, Math.max(100, ctx.measureText(label).width + pad));
    const x = (256 - tw) * 0.5;
    const pillTop = hasBall ? 7 : 10;
    const pillH = hasBall ? 42 : 36;

    ctx.fillStyle = hasBall
      ? 'rgba(11, 17, 32, 0.96)'
      : isControlled
        ? 'rgba(11, 17, 32, 0.94)'
        : 'rgba(11, 17, 32, 0.78)';
    ctx.beginPath();
    ctx.roundRect(x, pillTop, tw, pillH, pillH * 0.5);
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = hasBall ? 4 : isControlled ? 3.5 : 2;
    ctx.stroke();

    if (hasBall) {
      // Mini orange basketball indicator on the ball-handler's nameplate!
      const bx = x + 19;
      const by = 28;
      ctx.fillStyle = '#ea580c';
      ctx.beginPath();
      ctx.arc(bx, by, 7.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = '#0f172a';
      ctx.lineWidth = 1.6;
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(bx - 7.2, by);
      ctx.lineTo(bx + 7.2, by);
      ctx.moveTo(bx, by - 7.2);
      ctx.lineTo(bx, by + 7.2);
      ctx.stroke();
    } else {
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(x + 16, 28, 5, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.fillStyle = hasBall ? '#fef08a' : isControlled ? '#fef08a' : '#f8fafc';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, 128 + (hasBall ? 9 : 6), 29);
    this.nameTex.needsUpdate = true;
  }

  getKey(): string {
    return this.bioKey;
  }

  /** Returns live world-space positions of both hands so the basketball locks cleanly into them! */
  getHandWorldPositions(): { left: THREE.Vector3; right: THREE.Vector3; dominant: THREE.Vector3 } {
    this.root.updateMatrixWorld(true);
    const left = new THREE.Vector3();
    const right = new THREE.Vector3();
    this.handLAnchor.getWorldPosition(left);
    this.handRAnchor.getWorldPosition(right);
    return {
      left,
      right,
      dominant: this.isLeftyPlayer ? left : right,
    };
  }

  update(
    state: CourtPlayer3D,
    isControlled: boolean,
    hasBall: boolean,
    isUserDefense: boolean,
    showNameplates = true,
    dt = 0.016,
    simTime = 0,
    isPlayTarget = false
  ): void {
    const wp = courtToWorld(state.pos.x, state.pos.y, state.jumpZ);
    this.root.position.copy(wp);

    // Keep soft contact shadow planted on floor even during soaring dunks/layups!
    const jumpFactor = Math.max(0.42, 1 - state.jumpZ * 0.08);
    this.contactShadowMesh.position.y = -state.jumpZ + 0.035;
    this.contactShadowMesh.scale.set(jumpFactor, jumpFactor, 1);
    (this.contactShadowMesh.material as THREE.MeshBasicMaterial).opacity = jumpFactor * 0.9;

    this.ringMesh.position.y = -state.jumpZ + 0.055;
    this.ringMesh.visible = isControlled || hasBall || isPlayTarget;
    if (this.ringMesh.visible) {
      const mat = this.ringMesh.material as THREE.MeshBasicMaterial;
      mat.color.set(
        isControlled
          ? isUserDefense ? '#22d3ee' : '#facc15'
          : isPlayTarget && !hasBall
            ? '#34d399'
            : '#ffffff'
      );
    }

    if (this.nameSprite) {
      this.nameSprite.visible = showNameplates;
      if (showNameplates) {
        if (hasBall) {
          this.nameSprite.scale.set(4.05, 0.90, 1.0);
          this.nameSprite.position.set(0, 7.24 * this.baseHeightScale, 0);
        } else {
          this.nameSprite.scale.set(3.25, 0.72, 1.0);
          this.nameSprite.position.set(0, 7.12 * this.baseHeightScale, 0);
        }
        const isHot = state.hotStreak >= 2;
        const bKey = `${isControlled}|${hasBall}|${isHot}|${isUserDefense}`;
        if (bKey !== this.lastBadgeKey) {
          this.lastBadgeKey = bKey;
          this.redrawNameplate(isControlled, hasBall, isHot, isUserDefense);
        }
      }
    }

    // Smooth angular yaw blend using decoupled locomotion facing (no more foosball turret locking!)
    const targetYaw = state.bodyFacing;
    if (!this.yawInitialized) {
      this.smoothedYaw = targetYaw;
      this.yawInitialized = true;
    } else {
      const inShotPose =
        state.followThroughTimer > 0 ||
        state.moveType === 'jumpshot' ||
        state.moveType === 'pullup' ||
        state.moveType === 'layup' ||
        state.moveType === 'floater' ||
        state.moveType === 'dunk';
      const yawLerp = 1 - Math.exp(-(inShotPose ? 26 : 14) * Math.max(0.001, dt));
      this.smoothedYaw += wrapAngle(targetYaw - this.smoothedYaw) * yawLerp;
    }
    this.body.rotation.y = this.smoothedYaw;

    // Evaluate full 17-bone basketball pose & blend smoothly via Quaternion Slerp!
    const targetPose = evaluateBasketballPose(state, simTime, hasBall, isUserDefense);
    const blend = 1 - Math.exp(-20 * Math.max(0.001, dt));

    const hipsBone = this.bones[BONE_IDX.hips];
    hipsBone.position.set(
      THREE.MathUtils.lerp(hipsBone.position.x, this.hipsRestPos.x + targetPose.hipsOffset[0], blend),
      THREE.MathUtils.lerp(hipsBone.position.y, this.hipsRestPos.y + targetPose.hipsOffset[1], blend),
      THREE.MathUtils.lerp(hipsBone.position.z, this.hipsRestPos.z + targetPose.hipsOffset[2], blend)
    );

    for (let i = 0; i < BONE_COUNT; i++) {
      const [rx, ry, rz] = targetPose.euler[i];
      this.tmpEuler.set(rx, ry, rz, 'YXZ');
      this.tmpQuat.setFromEuler(this.tmpEuler);
      this.currentQuats[i].slerp(this.tmpQuat, blend);
      this.bones[i].quaternion.copy(this.currentQuats[i]);
    }
  }

  dispose(): void {
    this.jerseyTex?.dispose();
    this.nameTex?.dispose();
    if (this.nameSprite) (this.nameSprite.material as THREE.SpriteMaterial).dispose();
    (this.contactShadowMesh.material as THREE.MeshBasicMaterial).dispose();
  }
}

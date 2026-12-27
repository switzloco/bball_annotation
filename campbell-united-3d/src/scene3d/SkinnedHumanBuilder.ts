import * as THREE from 'three';

/**
 * 17-Bone humanoid skeleton indices for continuous GPU-skinned basketball athletes.
 * Rest pose faces +Z with feet planted at y = 0.
 */
export const BONE_IDX = {
  hips: 0,
  spine: 1,
  chest: 2,
  neck: 3,
  head: 4,
  shoulderL: 5,
  forearmL: 6,
  handL: 7,
  shoulderR: 8,
  forearmR: 9,
  handR: 10,
  thighL: 11,
  shinL: 12,
  footL: 13,
  thighR: 14,
  shinR: 15,
  footR: 16,
} as const;

export const BONE_COUNT = 17;

export interface LoftRing {
  cx: number;
  cy: number;
  cz: number;
  rx: number;
  rz: number;
  v: number;
  b0: number;
  b1: number;
  w1: number; // weight of b1; weight of b0 is (1 - w1)
}

export interface HumanRigBones {
  bones: THREE.Bone[];
  skeleton: THREE.Skeleton;
  bindQuats: THREE.Quaternion[];
  hipsRestPos: THREE.Vector3;
}

/** Creates the 17-bone hierarchy in clean unscaled rest pose (must bind meshes BEFORE scaling body!). */
export function createHumanBones(): HumanRigBones {
  const makeBone = (name: string, x: number, y: number, z: number): THREE.Bone => {
    const b = new THREE.Bone();
    b.name = name;
    b.position.set(x, y, z);
    return b;
  };

  const hips = makeBone('hips', 0, 3.02, 0);
  const spine = makeBone('spine', 0, 0.58, 0); // world 3.60
  const chest = makeBone('chest', 0, 0.68, 0); // world 4.28
  const neck = makeBone('neck', 0, 0.88, 0); // world 5.16
  const head = makeBone('head', 0, 0.34, 0); // world 5.50

  // Right-handed +Z-facing humanoid: anatomical LEFT (L) is +X, anatomical RIGHT (R) is -X!
  // From behind in 2k_low facing the -Z hoop: Left arm/leg = screen LEFT (-X), Right = screen RIGHT (+X).
  const shoulderL = makeBone('shoulderL', 0.74, 0.68, 0); // world (+0.74, 4.96, 0)
  const forearmL = makeBone('forearmL', 0.02, -0.96, 0); // world (+0.76, 4.00, 0)
  const handL = makeBone('handL', 0.01, -0.90, 0); // world (+0.77, 3.10, 0)

  const shoulderR = makeBone('shoulderR', -0.74, 0.68, 0);
  const forearmR = makeBone('forearmR', -0.02, -0.96, 0);
  const handR = makeBone('handR', -0.01, -0.90, 0);

  const thighL = makeBone('thighL', 0.30, -0.04, 0); // world (+0.30, 2.98, 0)
  const shinL = makeBone('shinL', 0, -1.26, 0); // world (+0.30, 1.72, 0)
  const footL = makeBone('footL', 0, -1.44, 0.02); // world (+0.30, 0.28, 0.02)

  const thighR = makeBone('thighR', -0.30, -0.04, 0);
  const shinR = makeBone('shinR', 0, -1.26, 0);
  const footR = makeBone('footR', 0, -1.44, 0.02);

  hips.add(spine);
  spine.add(chest);
  chest.add(neck);
  neck.add(head);

  chest.add(shoulderL);
  shoulderL.add(forearmL);
  forearmL.add(handL);

  chest.add(shoulderR);
  shoulderR.add(forearmR);
  forearmR.add(handR);

  hips.add(thighL);
  thighL.add(shinL);
  shinL.add(footL);

  hips.add(thighR);
  thighR.add(shinR);
  shinR.add(footR);

  const bones: THREE.Bone[] = [
    hips,
    spine,
    chest,
    neck,
    head,
    shoulderL,
    forearmL,
    handL,
    shoulderR,
    forearmR,
    handR,
    thighL,
    shinL,
    footL,
    thighR,
    shinR,
    footR,
  ];
  const skeleton = new THREE.Skeleton(bones);
  const bindQuats = bones.map((b) => b.quaternion.clone());

  return {
    bones,
    skeleton,
    bindQuats,
    hipsRestPos: hips.position.clone(),
  };
}

/**
 * Generates a continuous smooth vertex-skinned lofted tube BufferGeometry with UVs where
 * u=0.5 faces +Z (front) and u=0/1 wraps at -Z (back), matching makeJerseyTexture()!
 */
export function buildSkinnedLoftTube(
  rings: LoftRing[],
  radialSegs: number,
  capBottom = true,
  capTop = true
): THREE.BufferGeometry {
  const ringCount = rings.length;
  const cols = radialSegs + 1;
  const positions: number[] = [];
  const uvs: number[] = [];
  const skinIndices: number[] = [];
  const skinWeights: number[] = [];
  const indices: number[] = [];

  for (let r = 0; r < ringCount; r++) {
    const ring = rings[r];
    const w1 = Math.max(0, Math.min(1, ring.w1));
    const w0 = 1 - w1;
    for (let s = 0; s <= radialSegs; s++) {
      const u = s / radialSegs;
      // theta=PI at u=0.5 => x = -sin(PI)=0, z = -cos(PI)=+rz (+Z FRONT!)
      // theta=0 / 2PI at u=0/1 => x = 0, z = -rz (-Z BACK!)
      const theta = u * Math.PI * 2;
      const px = ring.cx - Math.sin(theta) * ring.rx;
      const py = ring.cy;
      const pz = ring.cz - Math.cos(theta) * ring.rz;
      positions.push(px, py, pz);
      uvs.push(u, ring.v);
      skinIndices.push(ring.b0, ring.b1, 0, 0);
      skinWeights.push(w0, w1, 0, 0);
    }
  }

  for (let r = 0; r < ringCount - 1; r++) {
    for (let s = 0; s < radialSegs; s++) {
      const a = r * cols + s;
      const b = a + 1;
      const c = (r + 1) * cols + s;
      const d = c + 1;
      // Outward CCW winding: (b-a) x (d-a) points radially outward along normal!
      indices.push(a, b, d);
      indices.push(a, d, c);
    }
  }

  if (capBottom && ringCount > 0) {
    const r0 = rings[0];
    const centerIdx = positions.length / 3;
    positions.push(r0.cx, r0.cy, r0.cz);
    uvs.push(0.5, r0.v);
    skinIndices.push(r0.b0, r0.b1, 0, 0);
    skinWeights.push(1 - r0.w1, r0.w1, 0, 0);
    for (let s = 0; s < radialSegs; s++) {
      indices.push(centerIdx, s + 1, s);
    }
  }

  if (capTop && ringCount > 0) {
    const rt = rings[ringCount - 1];
    const start = (ringCount - 1) * cols;
    const centerIdx = positions.length / 3;
    positions.push(rt.cx, rt.cy, rt.cz);
    uvs.push(0.5, rt.v);
    skinIndices.push(rt.b0, rt.b1, 0, 0);
    skinWeights.push(1 - rt.w1, rt.w1, 0, 0);
    for (let s = 0; s < radialSegs; s++) {
      indices.push(centerIdx, start + s, start + s + 1);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(skinIndices, 4));
  geo.setAttribute('skinWeight', new THREE.Float32BufferAttribute(skinWeights, 4));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/**
 * Clones a skinned geometry and pushes every vertex outward along its bind-pose normal
 * to create a seamless Archer comic-ink outer hull with ZERO internal joint seam rings!
 */
export function buildNormalExtrudedInkGeo(
  baseGeo: THREE.BufferGeometry,
  thickness = 0.025
): THREE.BufferGeometry {
  const geo = baseGeo.clone();
  const posAttr = geo.getAttribute('position') as THREE.BufferAttribute;
  const normAttr = geo.getAttribute('normal') as THREE.BufferAttribute;
  for (let i = 0; i < posAttr.count; i++) {
    posAttr.setXYZ(
      i,
      posAttr.getX(i) + normAttr.getX(i) * thickness,
      posAttr.getY(i) + normAttr.getY(i) * thickness,
      posAttr.getZ(i) + normAttr.getZ(i) * thickness
    );
  }
  posAttr.needsUpdate = true;
  return geo;
}

/** Helper to attach a base SkinnedMesh + seamless normal-extruded BackSide ink SkinnedMesh. */
export function addSkinnedPart(
  parent: THREE.Object3D,
  skeleton: THREE.Skeleton,
  geo: THREE.BufferGeometry,
  mat: THREE.Material,
  inkMat: THREE.Material,
  inkThickness = 0.024,
  castShadow = true,
  name?: string
): { mesh: THREE.SkinnedMesh; inkMesh: THREE.SkinnedMesh } {
  const mesh = new THREE.SkinnedMesh(geo, mat);
  if (name) mesh.name = name;
  mesh.castShadow = castShadow;
  mesh.receiveShadow = false;
  mesh.frustumCulled = false;
  mesh.bind(skeleton);
  parent.add(mesh);

  const inkGeo = buildNormalExtrudedInkGeo(geo, inkThickness);
  const inkMesh = new THREE.SkinnedMesh(inkGeo, inkMat);
  inkMesh.castShadow = false;
  inkMesh.receiveShadow = false;
  inkMesh.frustumCulled = false;
  inkMesh.bind(skeleton);
  parent.add(inkMesh);

  return { mesh, inkMesh };
}

/** Athletic V-taper torso jersey (y=3.14..5.20), weighted hips -> spine -> chest. */
export function buildTorsoJerseyGeo(): THREE.BufferGeometry {
  const rings: LoftRing[] = [
    { cx: 0, cy: 3.12, cz: 0.00, rx: 0.50, rz: 0.31, v: 0.02, b0: BONE_IDX.hips, b1: BONE_IDX.spine, w1: 0.15 },
    { cx: 0, cy: 3.30, cz: 0.01, rx: 0.53, rz: 0.33, v: 0.10, b0: BONE_IDX.hips, b1: BONE_IDX.spine, w1: 0.45 },
    { cx: 0, cy: 3.55, cz: 0.01, rx: 0.55, rz: 0.34, v: 0.22, b0: BONE_IDX.spine, b1: BONE_IDX.chest, w1: 0.10 },
    { cx: 0, cy: 3.82, cz: 0.02, rx: 0.58, rz: 0.36, v: 0.36, b0: BONE_IDX.spine, b1: BONE_IDX.chest, w1: 0.38 },
    { cx: 0, cy: 4.10, cz: 0.02, rx: 0.63, rz: 0.38, v: 0.49, b0: BONE_IDX.spine, b1: BONE_IDX.chest, w1: 0.72 },
    { cx: 0, cy: 4.38, cz: 0.03, rx: 0.69, rz: 0.41, v: 0.63, b0: BONE_IDX.chest, b1: BONE_IDX.chest, w1: 0.0 },
    { cx: 0, cy: 4.66, cz: 0.02, rx: 0.73, rz: 0.41, v: 0.76, b0: BONE_IDX.chest, b1: BONE_IDX.chest, w1: 0.0 },
    { cx: 0, cy: 4.92, cz: 0.01, rx: 0.71, rz: 0.38, v: 0.88, b0: BONE_IDX.chest, b1: BONE_IDX.chest, w1: 0.0 },
    { cx: 0, cy: 5.08, cz: 0.00, rx: 0.52, rz: 0.31, v: 0.95, b0: BONE_IDX.chest, b1: BONE_IDX.neck, w1: 0.35 },
    { cx: 0, cy: 5.20, cz: 0.00, rx: 0.25, rz: 0.22, v: 1.00, b0: BONE_IDX.chest, b1: BONE_IDX.neck, w1: 0.85 },
  ];
  return buildSkinnedLoftTube(rings, 20, true, true);
}

/** Smooth athletic shorts pelvis (y=2.66..3.26), weighted to hips with slight spine blend at waistband. */
export function buildShortsPelvisGeo(): THREE.BufferGeometry {
  const rings: LoftRing[] = [
    { cx: 0, cy: 2.66, cz: -0.01, rx: 0.55, rz: 0.35, v: 0.00, b0: BONE_IDX.hips, b1: BONE_IDX.hips, w1: 0 },
    { cx: 0, cy: 2.86, cz: -0.02, rx: 0.59, rz: 0.38, v: 0.35, b0: BONE_IDX.hips, b1: BONE_IDX.hips, w1: 0 },
    { cx: 0, cy: 3.06, cz: -0.01, rx: 0.57, rz: 0.36, v: 0.70, b0: BONE_IDX.hips, b1: BONE_IDX.hips, w1: 0 },
    { cx: 0, cy: 3.24, cz: 0.00, rx: 0.54, rz: 0.33, v: 1.00, b0: BONE_IDX.hips, b1: BONE_IDX.spine, w1: 0.22 },
  ];
  return buildSkinnedLoftTube(rings, 18, true, true);
}

/** Flared basketball shorts leg (side=+1 is anatomical LEFT/+X, side=-1 is RIGHT/-X). */
export function buildShortsLegGeo(side: -1 | 1): THREE.BufferGeometry {
  const cx = side * 0.30;
  const bThigh = side === 1 ? BONE_IDX.thighL : BONE_IDX.thighR;
  const rings: LoftRing[] = [
    { cx, cy: 1.84, cz: 0.00, rx: 0.255, rz: 0.275, v: 0.00, b0: bThigh, b1: bThigh, w1: 0.0 },
    { cx, cy: 2.08, cz: 0.00, rx: 0.268, rz: 0.285, v: 0.22, b0: bThigh, b1: bThigh, w1: 0.0 },
    { cx, cy: 2.40, cz: 0.00, rx: 0.278, rz: 0.295, v: 0.52, b0: BONE_IDX.hips, b1: bThigh, w1: 0.85 },
    { cx, cy: 2.74, cz: 0.00, rx: 0.285, rz: 0.302, v: 0.78, b0: BONE_IDX.hips, b1: bThigh, w1: 0.52 },
    { cx, cy: 3.04, cz: 0.00, rx: 0.272, rz: 0.288, v: 1.00, b0: BONE_IDX.hips, b1: bThigh, w1: 0.14 },
  ];
  return buildSkinnedLoftTube(rings, 14, true, true);
}

/** Continuous skinned arm (side=+1 is anatomical LEFT/+X, side=-1 is RIGHT/-X). */
export function buildArmGeo(side: -1 | 1): THREE.BufferGeometry {
  const bSh = side === 1 ? BONE_IDX.shoulderL : BONE_IDX.shoulderR;
  const bFo = side === 1 ? BONE_IDX.forearmL : BONE_IDX.forearmR;
  const bHa = side === 1 ? BONE_IDX.handL : BONE_IDX.handR;
  const s = side;
  const rings: LoftRing[] = [
    // Bottom fingertips/hand cap up to deltoid top
    { cx: s * 0.77, cy: 2.70, cz: 0.03, rx: 0.095, rz: 0.055, v: 0.00, b0: bHa, b1: bHa, w1: 0 },
    { cx: s * 0.77, cy: 2.86, cz: 0.03, rx: 0.135, rz: 0.072, v: 0.07, b0: bHa, b1: bHa, w1: 0 },
    { cx: s * 0.77, cy: 3.02, cz: 0.02, rx: 0.115, rz: 0.088, v: 0.14, b0: bFo, b1: bHa, w1: 0.75 },
    { cx: s * 0.77, cy: 3.16, cz: 0.01, rx: 0.105, rz: 0.096, v: 0.20, b0: bFo, b1: bHa, w1: 0.25 },
    { cx: s * 0.768, cy: 3.42, cz: 0.00, rx: 0.125, rz: 0.118, v: 0.31, b0: bFo, b1: bFo, w1: 0 },
    { cx: s * 0.765, cy: 3.74, cz: 0.00, rx: 0.145, rz: 0.138, v: 0.44, b0: bFo, b1: bFo, w1: 0 },
    // Elbow smooth blend zone [shoulder, forearm]
    { cx: s * 0.76, cy: 3.92, cz: -0.01, rx: 0.138, rz: 0.132, v: 0.51, b0: bSh, b1: bFo, w1: 0.75 },
    { cx: s * 0.76, cy: 4.02, cz: -0.01, rx: 0.136, rz: 0.132, v: 0.56, b0: bSh, b1: bFo, w1: 0.50 },
    { cx: s * 0.758, cy: 4.14, cz: 0.00, rx: 0.148, rz: 0.142, v: 0.61, b0: bSh, b1: bFo, w1: 0.22 },
    // Bicep swell
    { cx: s * 0.752, cy: 4.46, cz: 0.00, rx: 0.168, rz: 0.164, v: 0.74, b0: bSh, b1: bSh, w1: 0 },
    { cx: s * 0.745, cy: 4.78, cz: 0.00, rx: 0.192, rz: 0.184, v: 0.87, b0: bSh, b1: bSh, w1: 0 },
    // Deltoid shoulder blend into chest so arm never separates during jumpshots!
    { cx: s * 0.72, cy: 4.98, cz: 0.00, rx: 0.205, rz: 0.192, v: 0.95, b0: BONE_IDX.chest, b1: bSh, w1: 0.72 },
    { cx: s * 0.64, cy: 5.10, cz: 0.00, rx: 0.165, rz: 0.155, v: 1.00, b0: BONE_IDX.chest, b1: bSh, w1: 0.25 },
  ];
  return buildSkinnedLoftTube(rings, 12, true, true);
}

/** Optional short-sleeve cap for outdoor Campbell Park tee/jersey look, weighted to shoulder bone. */
export function buildParkSleeveGeo(side: -1 | 1): THREE.BufferGeometry {
  const bSh = side === 1 ? BONE_IDX.shoulderL : BONE_IDX.shoulderR;
  const s = side;
  const rings: LoftRing[] = [
    { cx: s * 0.748, cy: 4.56, cz: 0.00, rx: 0.196, rz: 0.192, v: 0.0, b0: bSh, b1: bSh, w1: 0 },
    { cx: s * 0.742, cy: 4.82, cz: 0.00, rx: 0.222, rz: 0.212, v: 0.5, b0: BONE_IDX.chest, b1: bSh, w1: 0.88 },
    { cx: s * 0.68, cy: 5.04, cz: 0.00, rx: 0.218, rz: 0.204, v: 1.0, b0: BONE_IDX.chest, b1: bSh, w1: 0.45 },
  ];
  return buildSkinnedLoftTube(rings, 12, false, true);
}

/** Continuous skinned leg (side=+1 is anatomical LEFT/+X, side=-1 is RIGHT/-X). */
export function buildLegGeo(side: -1 | 1): THREE.BufferGeometry {
  const cx = side * 0.30;
  const bTh = side === 1 ? BONE_IDX.thighL : BONE_IDX.thighR;
  const bSh = side === 1 ? BONE_IDX.shinL : BONE_IDX.shinR;
  const rings: LoftRing[] = [
    { cx, cy: 0.52, cz: 0.00, rx: 0.112, rz: 0.118, v: 0.00, b0: bSh, b1: bSh, w1: 0 },
    { cx, cy: 0.72, cz: -0.01, rx: 0.122, rz: 0.128, v: 0.12, b0: bSh, b1: bSh, w1: 0 },
    { cx, cy: 1.04, cz: -0.02, rx: 0.158, rz: 0.168, v: 0.30, b0: bSh, b1: bSh, w1: 0 },
    { cx, cy: 1.28, cz: -0.02, rx: 0.186, rz: 0.194, v: 0.44, b0: bSh, b1: bSh, w1: 0 },
    // Knee smooth bend zone [thigh, shin]
    { cx, cy: 1.54, cz: 0.01, rx: 0.174, rz: 0.176, v: 0.59, b0: bTh, b1: bSh, w1: 0.78 },
    { cx, cy: 1.72, cz: 0.02, rx: 0.168, rz: 0.172, v: 0.70, b0: bTh, b1: bSh, w1: 0.50 },
    { cx, cy: 1.90, cz: 0.01, rx: 0.186, rz: 0.188, v: 0.81, b0: bTh, b1: bSh, w1: 0.22 },
    { cx, cy: 2.24, cz: 0.00, rx: 0.218, rz: 0.224, v: 1.00, b0: bTh, b1: bTh, w1: 0 },
  ];
  return buildSkinnedLoftTube(rings, 12, true, true);
}

/** Crew sock sleeve smoothly bridging shin and foot ankle bone. */
export function buildCrewSockGeo(side: -1 | 1): THREE.BufferGeometry {
  const cx = side * 0.30;
  const bSh = side === 1 ? BONE_IDX.shinL : BONE_IDX.shinR;
  const bFt = side === 1 ? BONE_IDX.footL : BONE_IDX.footR;
  const rings: LoftRing[] = [
    { cx, cy: 0.24, cz: 0.02, rx: 0.125, rz: 0.130, v: 0.0, b0: bSh, b1: bFt, w1: 0.88 },
    { cx, cy: 0.42, cz: 0.01, rx: 0.122, rz: 0.126, v: 0.35, b0: bSh, b1: bFt, w1: 0.42 },
    { cx, cy: 0.62, cz: 0.00, rx: 0.130, rz: 0.134, v: 0.70, b0: bSh, b1: bSh, w1: 0 },
    { cx, cy: 0.76, cz: 0.00, rx: 0.138, rz: 0.142, v: 1.0, b0: bSh, b1: bSh, w1: 0 },
  ];
  return buildSkinnedLoftTube(rings, 12, false, false);
}

/** Leg sleeve / knee brace tube skinned across thigh/shin knee joint. */
export function buildLegSleeveGeo(side: -1 | 1, topY: number, botY: number): THREE.BufferGeometry {
  const cx = side * 0.30;
  const bTh = side === 1 ? BONE_IDX.thighL : BONE_IDX.thighR;
  const bSh = side === 1 ? BONE_IDX.shinL : BONE_IDX.shinR;
  const steps = 5;
  const rings: LoftRing[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const cy = botY + (topY - botY) * t;
    const wSh = Math.max(0, Math.min(1, (1.92 - cy) / 0.40));
    const r = cy > 1.72 ? 0.188 + (cy - 1.72) * 0.04 : 0.175 + (cy - 1.2) * 0.025;
    rings.push({ cx, cy, cz: 0.00, rx: r, rz: r + 0.006, v: t, b0: bTh, b1: bSh, w1: wSh });
  }
  return buildSkinnedLoftTube(rings, 12, false, false);
}

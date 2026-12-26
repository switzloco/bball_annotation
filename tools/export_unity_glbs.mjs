/**
 * Headless Node glTF 2.0 binary (.glb) asset pack generator for Unity 6 URP.
 * Uses Three.js geometries (from campbell-united-3d/node_modules/three) and writes
 * spec-compliant binary .glb files directly — zero browser Blob/FileReader quirks!
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const THREE = require('c:/dev/bball_annotation/campbell-united-3d/node_modules/three');

const ROSTER_PATH = 'c:/dev/bball_annotation/campbell-united-unity/Assets/_Project/Resources/CampbellRoster.json';
const OUT_DIR = 'c:/dev/bball_annotation/campbell-united-unity/Assets/_Project/Models';
fs.mkdirSync(OUT_DIR, { recursive: true });

function hexToRgbaLinear(hex, alpha = 1) {
  const c = new THREE.Color(hex);
  return [c.r, c.g, c.b, alpha];
}

/**
 * Serializes a Three.js Group/Mesh hierarchy to a valid glTF 2.0 binary (.glb) Buffer.
 */
function exportGroupToGlb(rootGroup, assetName) {
  rootGroup.updateMatrixWorld(true);

  const nodes = [];
  const meshes = [];
  const materials = [];
  const matCache = new Map();
  const accessors = [];
  const bufferViews = [];
  const binChunks = [];
  let byteOffset = 0;

  function pushBuffer(typedArray, target) {
    const raw = Buffer.from(typedArray.buffer, typedArray.byteOffset, typedArray.byteLength);
    const pad = (4 - (raw.length % 4)) % 4;
    const chunk = pad ? Buffer.concat([raw, Buffer.alloc(pad)]) : raw;
    const bvIdx = bufferViews.length;
    bufferViews.push({
      buffer: 0,
      byteOffset,
      byteLength: raw.length,
      ...(target ? { target } : {}),
    });
    binChunks.push(chunk);
    byteOffset += chunk.length;
    return bvIdx;
  }

  function getOrCreateMat(mat) {
    const hex = mat?.color ? '#' + mat.color.getHexString() : '#cccccc';
    const rough = typeof mat?.roughness === 'number' ? mat.roughness : 0.72;
    const metal = typeof mat?.metalness === 'number' ? mat.metalness : 0.05;
    const opacity = typeof mat?.opacity === 'number' ? mat.opacity : 1;
    const key = `${hex}|${rough.toFixed(2)}|${metal.toFixed(2)}|${opacity.toFixed(2)}`;
    if (matCache.has(key)) return matCache.get(key);

    const idx = materials.length;
    const pbr = {
      baseColorFactor: hexToRgbaLinear(hex, opacity),
      roughnessFactor: rough,
      metallicFactor: metal,
    };
    const mObj = { name: `Mat_${hex.slice(1)}`, pbrMetallicRoughness: pbr };
    if (opacity < 0.99) mObj.alphaMode = 'BLEND';
    materials.push(mObj);
    matCache.set(key, idx);
    return idx;
  }

  function addMeshPrimitive(threeMesh) {
    const g = threeMesh.geometry;
    if (!g || !g.attributes?.position) return -1;
    const posAttr = g.attributes.position;
    let normAttr = g.attributes.normal;
    if (!normAttr) {
      g.computeVertexNormals();
      normAttr = g.attributes.normal;
    }

    const posArr = new Float32Array(posAttr.array);
    const normArr = new Float32Array(normAttr.array);

    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < posArr.length; i += 3) {
      for (let k = 0; k < 3; k++) {
        if (posArr[i + k] < min[k]) min[k] = posArr[i + k];
        if (posArr[i + k] > max[k]) max[k] = posArr[i + k];
      }
    }

    const posBv = pushBuffer(posArr, 34962);
    const posAcc = accessors.length;
    accessors.push({
      bufferView: posBv,
      componentType: 5126,
      count: posArr.length / 3,
      type: 'VEC3',
      min,
      max,
    });

    const normBv = pushBuffer(normArr, 34962);
    const normAcc = accessors.length;
    accessors.push({
      bufferView: normBv,
      componentType: 5126,
      count: normArr.length / 3,
      type: 'VEC3',
    });

    const prim = {
      attributes: { POSITION: posAcc, NORMAL: normAcc },
      material: getOrCreateMat(Array.isArray(threeMesh.material) ? threeMesh.material[0] : threeMesh.material),
    };

    if (g.index) {
      const idxRaw = g.index.array;
      const use32 = idxRaw.length > 65535 || Math.max(...idxRaw) > 65535;
      const idxArr = use32 ? new Uint32Array(idxRaw) : new Uint16Array(idxRaw);
      const idxBv = pushBuffer(idxArr, 34963);
      const idxAcc = accessors.length;
      accessors.push({
        bufferView: idxBv,
        componentType: use32 ? 5125 : 5123,
        count: idxArr.length,
        type: 'SCALAR',
      });
      prim.indices = idxAcc;
    }

    const meshIdx = meshes.length;
    meshes.push({ name: threeMesh.name || `Mesh_${meshIdx}`, primitives: [prim] });
    return meshIdx;
  }

  function visitNode(obj) {
    const nodeIdx = nodes.length;
    const node = {
      name: obj.name || `Node_${nodeIdx}`,
      translation: [obj.position.x, obj.position.y, obj.position.z],
      rotation: [obj.quaternion.x, obj.quaternion.y, obj.quaternion.z, obj.quaternion.w],
      scale: [obj.scale.x, obj.scale.y, obj.scale.z],
    };
    nodes.push(node);

    if (obj.isMesh) {
      const mIdx = addMeshPrimitive(obj);
      if (mIdx >= 0) node.mesh = mIdx;
    }

    const childIndices = [];
    for (const child of obj.children) {
      childIndices.push(visitNode(child));
    }
    if (childIndices.length > 0) node.children = childIndices;
    return nodeIdx;
  }

  const rootIdx = visitNode(rootGroup);
  const gltf = {
    asset: { version: '2.0', generator: `CampbellUnitedGlbExporter (${assetName})` },
    scene: 0,
    scenes: [{ name: assetName, nodes: [rootIdx] }],
    nodes,
    meshes,
    materials,
    accessors,
    bufferViews,
    buffers: [{ byteLength: byteOffset }],
  };

  let jsonBuf = Buffer.from(JSON.stringify(gltf), 'utf8');
  const jsonPad = (4 - (jsonBuf.length % 4)) % 4;
  if (jsonPad) jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jsonPad, 0x20)]);

  const binBuf = Buffer.concat(binChunks);
  const totalLen = 12 + 8 + jsonBuf.length + 8 + binBuf.length;

  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0); // "glTF"
  header.writeUInt32LE(2, 4);          // version 2
  header.writeUInt32LE(totalLen, 8);

  const jsonChunkHdr = Buffer.alloc(8);
  jsonChunkHdr.writeUInt32LE(jsonBuf.length, 0);
  jsonChunkHdr.writeUInt32LE(0x4e4f534a, 4); // "JSON"

  const binChunkHdr = Buffer.alloc(8);
  binChunkHdr.writeUInt32LE(binBuf.length, 0);
  binChunkHdr.writeUInt32LE(0x004e4942, 4); // "BIN\0"

  return Buffer.concat([header, jsonChunkHdr, jsonBuf, binChunkHdr, binBuf]);
}

function addBox(parent, name, w, h, d, x, y, z, color, rough = 0.72, metal = 0.05) {
  const m = new THREE.Mesh(
    new THREE.BoxGeometry(w, h, d),
    new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal })
  );
  m.name = name;
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}

function buildTree(name, x, z, scale, palette) {
  const g = new THREE.Group();
  g.name = name;
  const trunkMat = new THREE.MeshStandardMaterial({ color: palette === 'redwood' ? '#5c2f1b' : '#4a3525', roughness: 0.9 });
  if (palette === 'redwood') {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.55 * scale, 1.0 * scale, 22 * scale, 8), trunkMat);
    t.name = `${name}_Trunk`; t.position.y = 11 * scale; g.add(t);
    const lMat = new THREE.MeshStandardMaterial({ color: '#1b5e36', roughness: 0.88 });
    for (let i = 0; i < 4; i++) {
      const c = new THREE.Mesh(new THREE.ConeGeometry((6.0 - i * 1.1) * scale, 7.2 * scale, 8), lMat);
      c.name = `${name}_Canopy_${i}`; c.position.y = (11.5 + i * 4.5) * scale; g.add(c);
    }
  } else {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.6 * scale, 0.95 * scale, 8.5 * scale, 7), trunkMat);
    t.name = `${name}_Trunk`; t.position.y = 4.25 * scale; g.add(t);
    const col = palette === 'autumn' ? '#d97706' : '#166534';
    const b = new THREE.Mesh(new THREE.DodecahedronGeometry(5.2 * scale, 1), new THREE.MeshStandardMaterial({ color: col, roughness: 0.88 }));
    b.name = `${name}_Crown`; b.position.y = 10.6 * scale; g.add(b);
  }
  g.position.set(x, 0, z);
  return g;
}

function buildCampbellParkCourt() {
  const root = new THREE.Group();
  root.name = 'CampbellParkOutdoor3D';

  addBox(root, 'ParkGrassLawn', 140, 0.2, 140, 0, -0.25, 0, '#3f7d3a', 0.96);
  addBox(root, 'DecomposedGranitePath', 92, 0.1, 9, 0, -0.14, -36, '#cbb38a', 0.95);
  addBox(root, 'ConcreteApron', 59, 0.16, 57, 0, -0.09, 0, '#a8b0b8', 0.88);
  addBox(root, 'CourtAsphaltEmerald', 50, 0.04, 47, 0, 0, 0, '#276b59', 0.82);
  addBox(root, 'PaintedKeyTerracotta', 16, 0.05, 19, 0, 0.015, -14, '#c2410c', 0.78);

  // Fence posts & top rail
  for (let x = -33; x <= 33; x += 11) {
    const p = new THREE.Mesh(
      new THREE.CylinderGeometry(0.16, 0.16, 12.6, 8),
      new THREE.MeshStandardMaterial({ color: '#94a3b8', metalness: 0.65, roughness: 0.35 })
    );
    p.name = `FencePost_${x}`; p.position.set(x, 6.3, -28.3); root.add(p);
  }
  addBox(root, 'FenceTopRail', 66, 0.22, 0.22, 0, 12.5, -28.3, '#94a3b8', 0.35, 0.65);

  // Benches & blue cooler
  for (const bx of [-28.2, 28.2]) {
    addBox(root, `ParkBench_${bx}`, 1.8, 0.3, 8, bx, 1.5, -6, '#854d27', 0.85);
    addBox(root, `ParkBenchBack_${bx}`, 0.25, 1.3, 8, bx + (bx < 0 ? -0.8 : 0.8), 2.4, -6, '#854d27', 0.85);
  }
  const cooler = new THREE.Mesh(
    new THREE.CylinderGeometry(0.95, 0.9, 2.1, 12),
    new THREE.MeshStandardMaterial({ color: '#0284c7', roughness: 0.4 })
  );
  cooler.name = 'WaterCooler'; cooler.position.set(28.2, 1.05, -1.5); root.add(cooler);

  // Trees
  [
    [-40, -36, 1.2, 'redwood'], [-24, -42, 1.1, 'autumn'], [-6, -44, 1.15, 'oak'],
    [12, -45, 1.2, 'redwood'], [28, -42, 1.15, 'autumn'], [40, -36, 1.25, 'oak'],
    [-42, -10, 1.05, 'oak'], [42, -10, 1.1, 'autumn'],
  ].forEach(([tx, tz, sc, pal], i) => root.add(buildTree(`Tree_${i}_${pal}`, tx, tz, sc, pal)));

  // Curved steel gooseneck pole + fan backboard + orange rim
  const boardZ = -19.5;
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0, boardZ - 2.6),
    new THREE.Vector3(0, 8.2, boardZ - 2.6),
    new THREE.Vector3(0, 11.4, boardZ - 2.2),
    new THREE.Vector3(0, 11.6, boardZ - 0.12),
  ]);
  const pole = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 14, 0.28, 10, false),
    new THREE.MeshStandardMaterial({ color: '#cbd5e1', metalness: 0.72, roughness: 0.34 })
  );
  pole.name = 'GooseneckPole'; root.add(pole);

  const fanShape = new THREE.Shape();
  fanShape.moveTo(-2.7, -0.35);
  fanShape.lineTo(2.7, -0.35);
  fanShape.lineTo(2.9, 1.55);
  fanShape.quadraticCurveTo(0, 3.65, -2.9, 1.55);
  fanShape.closePath();
  const fanBb = new THREE.Mesh(
    new THREE.ExtrudeGeometry(fanShape, { depth: 0.16, bevelEnabled: false }),
    new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.42 })
  );
  fanBb.name = 'FanBackboard'; fanBb.position.set(0, 9.95, boardZ - 0.16); root.add(fanBb);

  addBox(root, 'ShootersSquareTop', 1.85, 0.1, 0.08, 0, 11.38, boardZ + 0.04, '#ea580c');
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(0.75, 0.075, 10, 24),
    new THREE.MeshStandardMaterial({ color: '#ea580c', metalness: 0.5, roughness: 0.35 })
  );
  rim.name = 'RimTorus'; rim.rotation.x = Math.PI * 0.5; rim.position.set(0, 10.0, -18.25); root.add(rim);

  return root;
}

function buildMajesticArena() {
  const root = new THREE.Group();
  root.name = 'Majestic2KArena3D';

  addBox(root, 'ArenaApron', 66, 0.2, 63, 0, -0.11, 0, '#171717', 0.45, 0.25);
  addBox(root, 'MapleHardwoodFloor', 50, 0.04, 47, 0, 0, 0, '#c78c4e', 0.24, 0.14);
  addBox(root, 'CrimsonKey', 16, 0.05, 19, 0, 0.015, -14, '#991b1b', 0.26, 0.1);
  addBox(root, 'BackBleacher', 92, 16, 12, 0, 8, -42, '#1e293b', 0.9);
  addBox(root, 'RedRibbon', 84, 1.3, 0.4, 0, 12.2, -35.8, '#dc2626', 0.4);
  addBox(root, 'StanchionBase', 2.0, 5.6, 2.2, 0, 2.8, -23.7, '#111827', 0.6);
  const bb = new THREE.Mesh(
    new THREE.BoxGeometry(6.0, 3.5, 0.14),
    new THREE.MeshStandardMaterial({ color: '#e2e8f0', roughness: 0.1, transparent: true, opacity: 0.45 })
  );
  bb.name = 'GlassBackboard'; bb.position.set(0, 11.35, -19.57); root.add(bb);
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(0.75, 0.075, 10, 24),
    new THREE.MeshStandardMaterial({ color: '#ea580c', metalness: 0.55, roughness: 0.25 })
  );
  rim.name = 'RimTorus'; rim.rotation.x = Math.PI * 0.5; rim.position.set(0, 10.0, -18.25); root.add(rim);
  return root;
}

function buildPlayerRig(player, jerseyHex) {
  const bio = player.biometrics;
  const hScale = Math.max(0.86, Math.min(1.18, bio.heightInches / 73));
  const wScale = bio.buildType === 'power' ? 1.15 : bio.buildType === 'stocky' ? 1.14 : bio.buildType === 'lean' ? 0.90 : 1.0;

  const root = new THREE.Group();
  root.name = `Player_${player.id}`;
  const body = new THREE.Group();
  body.name = 'Body';
  body.scale.set(wScale, hScale, wScale);
  root.add(body);

  const skinMat = new THREE.MeshStandardMaterial({ color: bio.skinTone, roughness: 0.65 });
  const hairMat = new THREE.MeshStandardMaterial({ color: bio.hairColor, roughness: 0.85 });
  const jerseyMat = new THREE.MeshStandardMaterial({ color: jerseyHex, roughness: 0.55 });
  const shortsMat = new THREE.MeshStandardMaterial({ color: '#111827', roughness: 0.65 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: bio.shoeColor || '#f8fafc', roughness: 0.45 });

  // Pelvis & Torso
  const pelvis = new THREE.Mesh(new THREE.BoxGeometry(1.18, 0.72, 0.72), shortsMat);
  pelvis.name = 'Pelvis'; pelvis.position.set(0, 3.05, 0); body.add(pelvis);
  const torso = new THREE.Mesh(new THREE.BoxGeometry(1.36, 1.9, 0.76), jerseyMat);
  torso.name = 'Torso'; torso.position.set(0, 4.25, 0); body.add(torso);

  // Pivoted Limbs for Unity Humanoid / Animator control
  for (const [side, label] of [[-1, 'LeftLegPivot'], [1, 'RightLegPivot']]) {
    const pv = new THREE.Group(); pv.name = label; pv.position.set(side * 0.36, 3.05, 0);
    const up = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.2, 1.35, 10), shortsMat);
    up.position.y = -0.68; pv.add(up);
    const calf = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.14, 1.45, 10), skinMat);
    calf.position.y = -1.95; pv.add(calf);
    const shoe = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.28, 0.76), shoeMat);
    shoe.position.set(0, -2.86, 0.16); pv.add(shoe);
    body.add(pv);
  }
  for (const [side, label] of [[-1, 'LeftArmPivot'], [1, 'RightArmPivot']]) {
    const pv = new THREE.Group(); pv.name = label; pv.position.set(side * 0.85, 5.02, 0);
    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.13, 2.05, 10), skinMat);
    arm.position.y = -1.0; pv.add(arm);
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.16, 8, 8), skinMat);
    hand.position.y = -2.08; pv.add(hand);
    body.add(pv);
  }

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.56, 14, 12), skinMat);
  head.name = 'Head'; head.position.set(0, 5.88, 0); body.add(head);

  if (bio.hairStyle === 'curly') {
    const hg = new THREE.Group(); hg.name = 'Hair';
    [[0, 6.32, -0.05, 0.34], [-0.36, 6.18, 0.02, 0.28], [0.36, 6.18, 0.02, 0.28], [0, 6.16, -0.35, 0.32]].forEach(([x, y, z, r]) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 8, 8), hairMat);
      m.position.set(x, y, z); hg.add(m);
    });
    body.add(hg);
  } else if (bio.hairStyle !== 'bald') {
    const cap = new THREE.Mesh(new THREE.SphereGeometry(0.58, 12, 10, 0, Math.PI * 2, 0, Math.PI * 0.54), hairMat);
    cap.name = 'Hair'; cap.position.set(0, 5.93, -0.02); body.add(cap);
  }

  const beard = bio.beardStyle || 'none';
  if (beard === 'full' || beard === 'trimmed' || beard === 'stubble') {
    const bs = beard === 'full' ? 1.0 : beard === 'trimmed' ? 0.78 : 0.62;
    const bm = new THREE.Mesh(new THREE.SphereGeometry(0.45, 10, 8), hairMat);
    bm.name = 'Beard'; bm.position.set(0, 5.72, 0.14); bm.scale.set(0.95 * bs, 0.85 * bs, 0.75 * bs);
    body.add(bm);
  }

  if (bio.glasses) {
    const gg = new THREE.Group(); gg.name = 'Glasses';
    const rimMat = new THREE.MeshStandardMaterial({ color: '#cbd5e1', metalness: 0.5, roughness: 0.25 });
    for (const side of [-1, 1]) {
      const f = new THREE.Mesh(new THREE.TorusGeometry(0.155, 0.025, 6, 14), rimMat);
      f.position.set(side * 0.19, 5.92, 0.52); gg.add(f);
    }
    const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.04, 0.04), rimMat);
    bridge.position.set(0, 5.93, 0.53); gg.add(bridge);
    body.add(gg);
  }

  return root;
}

const rosterData = JSON.parse(fs.readFileSync(ROSTER_PATH, 'utf8'));
const byId = new Map(rosterData.roster.map((p) => [p.id, p]));

const targets = [
  ['campbell_park_outdoor_3d.glb', buildCampbellParkCourt()],
  ['majestic_2k_arena_3d.glb', buildMajesticArena()],
  ['pk_15_josh_lefty.glb', buildPlayerRig(byId.get('pk_15_josh'), '#0f766e')],
  ['pk_5_donnie_glasses.glb', buildPlayerRig(byId.get('pk_5_donnie'), '#0f766e')],
  ['pk_2_skinny_mo.glb', buildPlayerRig(byId.get('pk_2_mo'), '#0f766e')],
  ['pk_22_stocky_mo.glb', buildPlayerRig(byId.get('pk_22_mohammed'), '#0f766e')],
  ['pk_10_spider.glb', buildPlayerRig(byId.get('pk_10_spider'), '#0f766e')],
  ['pk_18_kevin.glb', buildPlayerRig(byId.get('pk_18_kevin'), '#0f766e')],
  ['cu_44_christian.glb', buildPlayerRig(byId.get('cu_44_christian'), '#b91c1c')],
  ['cu_4_adam.glb', buildPlayerRig(byId.get('cu_4_adam'), '#b91c1c')],
  ['cu_31_evan.glb', buildPlayerRig(byId.get('cu_31_evan'), '#b91c1c')],
  ['cu_7_nick.glb', buildPlayerRig(byId.get('cu_7_nick'), '#b91c1c')],
];

for (const [filename, grp] of targets) {
  const buf = exportGroupToGlb(grp, filename.replace('.glb', ''));
  fs.writeFileSync(path.join(OUT_DIR, filename), buf);
  console.log(`Wrote ${filename} (${(buf.length / 1024).toFixed(1)} KB)`);
}

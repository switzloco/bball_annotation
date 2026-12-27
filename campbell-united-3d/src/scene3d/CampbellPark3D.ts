import * as THREE from 'three';
import {
  BACKBOARD_Y,
  COURT_LENGTH,
  COURT_WIDTH,
  FT_LINE_Y,
  HOOP_X,
  HOOP_Y,
  PAINT_HALF_WIDTH,
  RIM_RADIUS_FT,
  RIM_Z,
} from '../engine3d/physics3d';

/**
 * Coordinate helper: Engine court coords are (x: 0..50, y: 0 baseline..47 midcourt, z: height).
 * Three.js world uses Y-up centered at mid-width: X = x - 25, Y = z, Z = y - 23.5
 */
export function courtToWorld(x: number, y: number, z = 0): THREE.Vector3 {
  return new THREE.Vector3(x - COURT_WIDTH * 0.5, z, y - COURT_LENGTH * 0.5);
}

let sharedEnvToonGrad: THREE.DataTexture | null = null;
function getEnvToonGradient(): THREE.DataTexture {
  if (sharedEnvToonGrad) return sharedEnvToonGrad;
  const data = new Uint8Array([88, 92, 106, 255, 178, 182, 192, 255, 255, 255, 255, 255]);
  const tex = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  sharedEnvToonGrad = tex;
  return tex;
}

const envInkMat = new THREE.MeshBasicMaterial({ color: '#0b1120', side: THREE.BackSide });

function addInkedProp(
  parent: THREE.Object3D,
  geo: THREE.BufferGeometry,
  mat: THREE.Material,
  pos: [number, number, number],
  scale: [number, number, number] = [1, 1, 1],
  inkPad = 1.035,
  castShadow = true
): THREE.Mesh {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(pos[0], pos[1], pos[2]);
  m.scale.set(scale[0], scale[1], scale[2]);
  m.castShadow = castShadow;
  parent.add(m);

  const ink = new THREE.Mesh(geo, envInkMat);
  ink.position.copy(m.position);
  ink.scale.set(scale[0] * inkPad, scale[1] * inkPad, scale[2] * inkPad);
  parent.add(ink);
  return m;
}

function createCourtBumpTexture(isPark: boolean): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, 256, 256);

  if (isPark) {
    for (let i = 0; i < 6500; i++) {
      const rx = (i * 73.17) % 256;
      const ry = (i * 197.43) % 256;
      const v = i % 3 === 0 ? 156 : i % 3 === 1 ? 104 : 138;
      ctx.fillStyle = `rgb(${v},${v},${v})`;
      ctx.fillRect(rx, ry, 2, 2);
    }
  } else {
    // Subtle hardwood plank joints & grain streaks
    for (let x = 0; x < 256; x += 16) {
      ctx.fillStyle = '#606060';
      ctx.fillRect(x, 0, 1, 256);
      ctx.fillStyle = x % 32 === 0 ? '#8a8a8a' : '#787878';
      ctx.fillRect(x + 1, 0, 15, 256);
    }
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(isPark ? 8 : 6, isPark ? 8 : 6);
  return tex;
}

function createCourtCanvasTexture(isPark: boolean): THREE.CanvasTexture {
  const w = 1536;
  const h = Math.round((COURT_LENGTH / COURT_WIDTH) * w);
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d')!;

  const px = (fx: number) => (fx / COURT_WIDTH) * w;
  const py = (fy: number) => (fy / COURT_LENGTH) * h;

  if (isPark) {
    // Rich sunlit Campbell Park forest-emerald outdoor acrylic asphalt
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, '#2d7e68');
    g.addColorStop(0.5, '#246856');
    g.addColorStop(1, '#1a5244');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);

    // Acrylic court grit speckle + subtle slab seam joints
    for (let i = 0; i < 9000; i++) {
      const rx = (i * 197.31) % w;
      const ry = (i * 353.77) % h;
      ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.036)' : 'rgba(0,0,0,0.045)';
      ctx.fillRect(rx, ry, 2, 2);
    }
    ctx.strokeStyle = 'rgba(11, 28, 24, 0.14)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(w * 0.5, 0);
    ctx.lineTo(w * 0.5, h);
    ctx.moveTo(0, h * 0.45);
    ctx.lineTo(w, h * 0.45);
    ctx.stroke();

    // Soft dappled California oak shadow across top-left corner for lived-in park depth
    const sh = ctx.createRadialGradient(w * 0.08, h * 0.14, 30, w * 0.14, h * 0.22, w * 0.42);
    sh.addColorStop(0, 'rgba(10, 24, 22, 0.22)');
    sh.addColorStop(1, 'rgba(10, 24, 22, 0)');
    ctx.fillStyle = sh;
    ctx.fillRect(0, 0, w, h);

    // Terracotta painted key
    ctx.fillStyle = '#c2410c';
    ctx.fillRect(px(HOOP_X - PAINT_HALF_WIDTH), 0, px(PAINT_HALF_WIDTH * 2), py(FT_LINE_Y));
    ctx.fillStyle = 'rgba(255,255,255,0.05)';
    ctx.fillRect(px(HOOP_X - PAINT_HALF_WIDTH), 0, px(PAINT_HALF_WIDTH * 2), py(4.5));
  } else {
    // Majestic 2K warm polished maple hardwood planks
    ctx.fillStyle = '#c78c4e';
    ctx.fillRect(0, 0, w, h);
    const plankW = 24;
    for (let x = 0; x < w; x += plankW) {
      const shade = ((x * 37) % 21) - 10;
      ctx.fillStyle = `rgb(${202 + shade}, ${142 + Math.round(shade * 0.72)}, ${78 + Math.round(shade * 0.55)})`;
      ctx.fillRect(x, 0, plankW - 1, h);
      // Staggered plank butt seams
      const offset = ((x / plankW) * 193) % 280;
      ctx.fillStyle = 'rgba(72,38,10,0.18)';
      ctx.fillRect(x + plankW - 1, 0, 1.5, h);
      for (let y = offset; y < h; y += 280) {
        ctx.fillRect(x, y, plankW, 1.5);
      }
    }
    ctx.fillStyle = '#991b1b';
    ctx.fillRect(px(HOOP_X - PAINT_HALF_WIDTH), 0, px(PAINT_HALF_WIDTH * 2), py(FT_LINE_Y));
  }

  // Painted court lines (crisp cream-white on outdoor acrylic, bright white on hardwood)
  ctx.strokeStyle = isPark ? '#fefce8' : '#ffffff';
  ctx.lineWidth = 9;
  ctx.strokeRect(5, 5, w - 10, h - 10);
  ctx.strokeRect(px(HOOP_X - PAINT_HALF_WIDTH), 0, px(PAINT_HALF_WIDTH * 2), py(FT_LINE_Y));

  // Lane hash marks
  for (const hy of [7, 8, 11, 14]) {
    const bw = hy === 7 ? 1.2 : 0.85;
    ctx.beginPath();
    ctx.moveTo(px(HOOP_X - PAINT_HALF_WIDTH - bw), py(hy));
    ctx.lineTo(px(HOOP_X - PAINT_HALF_WIDTH), py(hy));
    ctx.moveTo(px(HOOP_X + PAINT_HALF_WIDTH), py(hy));
    ctx.lineTo(px(HOOP_X + PAINT_HALF_WIDTH + bw), py(hy));
    ctx.stroke();
  }

  // FT circle
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(FT_LINE_Y), px(6), 0, Math.PI);
  ctx.stroke();
  ctx.save();
  ctx.setLineDash([18, 18]);
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(FT_LINE_Y), px(6), Math.PI, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  // Restricted arc
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(HOOP_Y), px(4), 0, Math.PI);
  ctx.stroke();

  // Official 3PT arc + corners (+ subtle double line accent matching pk_card_01_park_syndicate.png!)
  const cornerX = 22.0;
  const r3 = 23.75;
  const joinY = HOOP_Y + Math.sqrt(r3 * r3 - cornerX * cornerX);
  const aL = Math.atan2(joinY - HOOP_Y, -cornerX);
  const aR = Math.atan2(joinY - HOOP_Y, cornerX);
  ctx.beginPath();
  ctx.moveTo(px(HOOP_X - cornerX), 0);
  ctx.lineTo(px(HOOP_X - cornerX), py(joinY));
  ctx.moveTo(px(HOOP_X + cornerX), 0);
  ctx.lineTo(px(HOOP_X + cornerX), py(joinY));
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(HOOP_Y), px(r3), aR, aL);
  ctx.stroke();
  if (isPark) {
    ctx.strokeStyle = 'rgba(254, 252, 232, 0.42)';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(px(HOOP_X), py(HOOP_Y), px(r3 - 0.65), aR, aL);
    ctx.stroke();
  }

  // Dashed 26ft Deep & 30ft Logo range rings!
  ctx.save();
  ctx.setLineDash([20, 18]);
  ctx.lineWidth = 6;
  ctx.strokeStyle = isPark ? 'rgba(253, 224, 71, 0.78)' : 'rgba(245, 158, 11, 0.76)';
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(HOOP_Y), px(26.0), 0.22, Math.PI - 0.22);
  ctx.stroke();
  ctx.strokeStyle = isPark ? 'rgba(255,255,255,0.58)' : 'rgba(251, 113, 133, 0.64)';
  ctx.beginPath();
  ctx.arc(px(HOOP_X), py(HOOP_Y), px(29.5), 0.45, Math.PI - 0.45);
  ctx.stroke();
  ctx.restore();

  // Half-court crest
  ctx.save();
  ctx.translate(px(25), py(42.5));
  ctx.beginPath();
  ctx.arc(0, 0, px(4.6), 0, Math.PI * 2);
  ctx.fillStyle = isPark ? 'rgba(234, 88, 12, 0.38)' : 'rgba(185, 28, 28, 0.44)';
  ctx.fill();
  ctx.lineWidth = 8;
  ctx.strokeStyle = isPark ? '#fde047' : '#ffffff';
  ctx.stroke();
  ctx.fillStyle = '#ffffff';
  ctx.font = '900 84px "Barlow Condensed", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(isPark ? 'CP' : 'CU', 0, 3);
  ctx.restore();

  // Baseline text
  ctx.fillStyle = isPark ? 'rgba(254, 249, 195, 0.90)' : 'rgba(254, 226, 226, 0.88)';
  ctx.font = '800 42px "Barlow Condensed", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(isPark ? 'CAMPBELL PARK • OUTDOOR COURTS' : 'CAMPBELL UNITED • MAJESTIC 2K', px(25), py(1.85));

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function makeChainFenceTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const ctx = c.getContext('2d')!;
  ctx.clearRect(0, 0, 64, 64);
  ctx.strokeStyle = 'rgba(226, 232, 240, 0.72)';
  ctx.lineWidth = 2.8;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(64, 64);
  ctx.moveTo(64, 0);
  ctx.lineTo(0, 64);
  ctx.moveTo(0, 32);
  ctx.lineTo(32, 0);
  ctx.lineTo(64, 32);
  ctx.lineTo(32, 64);
  ctx.closePath();
  ctx.stroke();
  const t = new THREE.CanvasTexture(c);
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(24, 3.6);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function buildSkyDomeFallbackTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0.0, '#055a8c');
  grad.addColorStop(0.32, '#38bdf8');
  grad.addColorStop(0.49, '#bae6fd');
  grad.addColorStop(0.55, '#fef3c7');
  grad.addColorStop(0.66, '#3b7a44');
  grad.addColorStop(1.0, '#1e4625');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);
  // Crisp Archer graphic cloud bands
  ctx.fillStyle = 'rgba(255,255,255,0.88)';
  for (const [cx, cy, rw, rh] of [
    [90, 96, 68, 12],
    [130, 88, 42, 11],
    [290, 108, 86, 13],
    [410, 90, 64, 11],
  ]) {
    ctx.beginPath();
    ctx.ellipse(cx, cy, rw, rh, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function buildParkTree(
  x: number,
  z: number,
  scale: number,
  palette: 'oak' | 'autumn' | 'redwood'
): THREE.Group {
  const g = new THREE.Group();
  const grad = getEnvToonGradient();
  const trunkMat = new THREE.MeshToonMaterial({
    color: palette === 'redwood' ? '#5c2f1b' : '#4a3525',
    gradientMap: grad,
  });

  if (palette === 'redwood') {
    addInkedProp(
      g,
      new THREE.CylinderGeometry(0.48 * scale, 1.05 * scale, 22 * scale, 10),
      trunkMat,
      [0, 11 * scale, 0],
      [1, 1, 1],
      1.04
    );
    const reds = ['#14532d', '#166534', '#1b5e36', '#15803d'];
    for (let i = 0; i < 5; i++) {
      const mat = new THREE.MeshToonMaterial({ color: reds[i % reds.length], gradientMap: grad });
      addInkedProp(
        g,
        new THREE.ConeGeometry((6.4 - i * 1.05) * scale, 6.8 * scale, 10),
        mat,
        [0, (10.5 + i * 4.0) * scale, 0],
        [1, 1, 1],
        1.032
      );
    }
  } else {
    // Flaring trunk + forked primary branches with Archer comic ink!
    addInkedProp(
      g,
      new THREE.CylinderGeometry(0.54 * scale, 0.96 * scale, 8.6 * scale, 9),
      trunkMat,
      [0, 4.3 * scale, 0],
      [1, 1, 1],
      1.045
    );
    for (const side of [-1, 1]) {
      const br = addInkedProp(
        g,
        new THREE.CylinderGeometry(0.28 * scale, 0.42 * scale, 4.6 * scale, 7),
        trunkMat,
        [side * 1.5 * scale, 7.6 * scale, side * 0.4 * scale],
        [1, 1, 1],
        1.045
      );
      br.rotation.z = side * -0.58;
    }

    // Layered Archer cel-shaded foliage clusters matching pk_card_01_park_syndicate.png!
    const colors =
      palette === 'autumn'
        ? ['#d97706', '#f59e0b', '#b45309', '#ca8a04', '#ea580c']
        : ['#166534', '#15803d', '#2f7a3e', '#3f6212', '#14532d'];
    const blobs: [number, number, number, number][] = [
      [0, 10.8, 0, 5.1],
      [-3.4, 9.1, 1.6, 3.8],
      [3.5, 9.4, -1.5, 3.7],
      [1.4, 12.9, 1.6, 3.6],
      [-1.9, 12.3, -1.8, 3.5],
      [2.6, 11.2, 2.2, 2.9],
      [-2.8, 11.0, -0.5, 2.8],
    ];
    const puffGeo = new THREE.SphereGeometry(1, 11, 9);
    blobs.forEach(([bx, by, bz, br], i) => {
      const leafMat = new THREE.MeshToonMaterial({ color: colors[i % colors.length], gradientMap: grad });
      addInkedProp(
        g,
        puffGeo,
        leafMat,
        [bx * scale, by * scale, bz * scale],
        [br * scale * 1.08, br * scale * 0.88, br * scale * 1.02],
        1.032
      );
    });
  }
  g.position.set(x, 0, z);
  return g;
}

export interface VenueBuildResult {
  group: THREE.Group;
  rimGroup: THREE.Group;
  sunLight: THREE.DirectionalLight;
  dispose: () => void;
}

export function buildCampbellPark3D(): VenueBuildResult {
  const group = new THREE.Group();
  const disposables: { dispose: () => void }[] = [];
  const grad = getEnvToonGradient();

  // Upper Archer Sky Dome — instant procedural fallback, seamlessly upgraded by Nano Banana panorama texture!
  const fallbackSkyTex = buildSkyDomeFallbackTexture();
  disposables.push(fallbackSkyTex);
  const skyDomeMat = new THREE.MeshBasicMaterial({ map: fallbackSkyTex, side: THREE.BackSide, fog: false });
  const skyDome = new THREE.Mesh(new THREE.SphereGeometry(220, 36, 20), skyDomeMat);
  group.add(skyDome);

  // Seamless upper panorama cylinder mapped with our AI-illustrated park_archer_sky.jpg!
  const skyLoader = new THREE.TextureLoader();
  const skyBannerGeo = new THREE.CylinderGeometry(208, 208, 138, 40, 1, true);
  const skyBannerMat = new THREE.MeshBasicMaterial({
    color: '#ffffff',
    side: THREE.BackSide,
    transparent: true,
    opacity: 0,
    fog: false,
  });
  const skyBanner = new THREE.Mesh(skyBannerGeo, skyBannerMat);
  skyBanner.position.y = 67.5;
  group.add(skyBanner);
  skyLoader.load(
    '/textures/park_archer_sky.jpg',
    (tex) => {
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      skyBannerMat.map = tex;
      skyBannerMat.opacity = 1;
      skyBannerMat.needsUpdate = true;
      disposables.push(tex);
    },
    undefined,
    () => {
      // Fallback canvas sky stays seamlessly visible
    }
  );

  // Warm golden sun disc
  const sunDisc = new THREE.Mesh(
    new THREE.SphereGeometry(8.5, 16, 16),
    new THREE.MeshBasicMaterial({ color: '#fef9c3', fog: false })
  );
  sunDisc.position.set(-68, 56, -120);
  group.add(sunDisc);

  // Distant cel-shaded Santa Cruz Mountains / foothills silhouette
  const hillMat = new THREE.MeshToonMaterial({ color: '#3b6b59', gradientMap: grad });
  const hills: [number, number, number, number][] = [
    [-86, -128, 76, 24],
    [8, -142, 98, 30],
    [102, -124, 72, 22],
  ];
  for (const [hx, hz, hr, hh] of hills) {
    const hill = new THREE.Mesh(new THREE.ConeGeometry(hr, hh * 2, 18), hillMat);
    hill.position.set(hx, hh * 0.25, hz);
    hill.scale.set(1.85, 0.62, 0.8);
    group.add(hill);
  }

  // Expansive lush Campbell Park green grass lawn
  const lawn = new THREE.Mesh(
    new THREE.PlaneGeometry(380, 380),
    new THREE.MeshToonMaterial({ color: '#3f7d3a', gradientMap: grad })
  );
  lawn.rotation.x = -Math.PI * 0.5;
  lawn.position.y = -0.18;
  lawn.receiveShadow = true;
  group.add(lawn);

  // Decomposed granite walking path behind fence
  const pathMat = new THREE.MeshToonMaterial({ color: '#cbb38a', gradientMap: grad });
  const backPath = new THREE.Mesh(new THREE.BoxGeometry(96, 0.08, 9), pathMat);
  backPath.position.set(0, -0.12, -COURT_LENGTH * 0.5 - 12.5);
  backPath.receiveShadow = true;
  group.add(backPath);

  // Concrete apron around court with dark ink bevel edge
  const apron = new THREE.Mesh(
    new THREE.BoxGeometry(COURT_WIDTH + 9.2, 0.16, COURT_LENGTH + 10.2),
    new THREE.MeshStandardMaterial({ color: '#9ca8b4', roughness: 0.88 })
  );
  apron.position.set(0, -0.09, 0);
  apron.receiveShadow = true;
  group.add(apron);

  // Main emerald Campbell Park court slab + procedural grit bump map
  const courtTex = createCourtCanvasTexture(true);
  const bumpTex = createCourtBumpTexture(true);
  disposables.push(courtTex, bumpTex);
  const courtMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(COURT_WIDTH, COURT_LENGTH),
    new THREE.MeshStandardMaterial({
      map: courtTex,
      bumpMap: bumpTex,
      bumpScale: 0.06,
      roughness: 0.78,
      metalness: 0.04,
    })
  );
  courtMesh.rotation.x = -Math.PI * 0.5;
  courtMesh.position.y = 0.01;
  courtMesh.receiveShadow = true;
  group.add(courtMesh);

  // Galvanized chain-link park perimeter fence behind baseline & partial wings
  const fenceTex = makeChainFenceTexture();
  disposables.push(fenceTex);
  const fenceMat = new THREE.MeshBasicMaterial({
    map: fenceTex,
    transparent: true,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const backFence = new THREE.Mesh(new THREE.PlaneGeometry(66, 12.5), fenceMat);
  backFence.position.set(0, 6.25, -COURT_LENGTH * 0.5 - 4.8);
  group.add(backFence);

  const postMat = new THREE.MeshStandardMaterial({ color: '#94a3b8', metalness: 0.65, roughness: 0.35 });
  for (let x = -33; x <= 33; x += 11) {
    addInkedProp(
      group,
      new THREE.CylinderGeometry(0.16, 0.16, 12.8, 8),
      postMat,
      [x, 6.4, -COURT_LENGTH * 0.5 - 4.8],
      [1, 1, 1],
      1.09
    );
  }
  const topRail = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 66, 8), postMat);
  topRail.rotation.z = Math.PI * 0.5;
  topRail.position.set(0, 12.6, -COURT_LENGTH * 0.5 - 4.8);
  group.add(topRail);
  const midRail = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 66, 8), postMat);
  midRail.rotation.z = Math.PI * 0.5;
  midRail.position.set(0, 6.2, -COURT_LENGTH * 0.5 - 4.8);
  group.add(midRail);

  // Side fences (short wing returns)
  for (const side of [-1, 1]) {
    const sFence = new THREE.Mesh(new THREE.PlaneGeometry(24, 10.5), fenceMat);
    sFence.rotation.y = Math.PI * 0.5;
    sFence.position.set(side * 33, 5.25, -COURT_LENGTH * 0.5 + 7.2);
    group.add(sFence);
  }

  // Park benches, duffel bags & blue water cooler on sideline
  const woodMat = new THREE.MeshToonMaterial({ color: '#8f5228', gradientMap: grad });
  const ironMat = new THREE.MeshToonMaterial({ color: '#1e293b', gradientMap: grad });
  for (const bx of [-1, 1]) {
    for (const bz of [-8, 6]) {
      const bench = new THREE.Group();
      addInkedProp(bench, new THREE.BoxGeometry(1.8, 0.25, 7.5), woodMat, [0, 1.5, 0], [1, 1, 1], 1.03);
      addInkedProp(bench, new THREE.BoxGeometry(0.22, 1.4, 7.5), woodMat, [bx * 0.85, 2.5, 0], [1, 1, 1], 1.03);
      for (const lz of [-2.8, 2.8]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.5, 0.28), ironMat);
        leg.position.set(0, 0.75, lz);
        bench.add(leg);
      }
      bench.position.set(bx * (COURT_WIDTH * 0.5 + 3.2), 0, bz);
      group.add(bench);
    }
  }
  // Gym duffel bags by sideline bench for authentic pickup detail
  addInkedProp(
    group,
    new THREE.BoxGeometry(1.2, 0.9, 2.3),
    new THREE.MeshToonMaterial({ color: '#b91c1c', gradientMap: grad }),
    [-(COURT_WIDTH * 0.5 + 3.0), 0.45, -1.5],
    [1, 1, 1],
    1.045
  );
  addInkedProp(
    group,
    new THREE.CylinderGeometry(0.95, 0.9, 2.1, 14),
    new THREE.MeshToonMaterial({ color: '#0284c7', gradientMap: grad }),
    [COURT_WIDTH * 0.5 + 3.2, 1.05, -2.2],
    [1, 1, 1],
    1.045
  );

  // Iconic arched twin-head dark park lampposts (matching pk_card_01_park_syndicate.png!)
  for (const lx of [-28, 28]) {
    const dir = lx < 0 ? 1 : -1;
    addInkedProp(
      group,
      new THREE.CylinderGeometry(0.20, 0.34, 21, 8),
      ironMat,
      [lx, 10.5, -COURT_LENGTH * 0.5 - 8.0],
      [1, 1, 1],
      1.07
    );
    const arm = new THREE.Mesh(new THREE.BoxGeometry(3.8, 0.26, 0.26), ironMat);
    arm.position.set(lx + dir * 1.4, 21.0, -COURT_LENGTH * 0.5 - 8.0);
    arm.rotation.z = dir * 0.16;
    group.add(arm);
    for (const offX of [0.2, 2.6]) {
      const lamp = new THREE.Mesh(
        new THREE.SphereGeometry(0.55, 10, 8),
        new THREE.MeshBasicMaterial({ color: '#fef9c3' })
      );
      lamp.position.set(lx + dir * offX, 20.6, -COURT_LENGTH * 0.5 - 8.0);
      group.add(lamp);
    }
  }

  // Lush Archer-inked California oak, redwood & autumn sycamore park trees wrapping the court!
  const treeSpecs: [number, number, number, 'oak' | 'autumn' | 'redwood'][] = [
    [-42, -38, 1.25, 'redwood'],
    [-28, -44, 1.15, 'autumn'],
    [-12, -46, 1.12, 'oak'],
    [8, -47, 1.22, 'redwood'],
    [26, -44, 1.18, 'autumn'],
    [42, -37, 1.32, 'oak'],
    [-44, -18, 1.08, 'oak'],
    [-46, 4, 1.18, 'autumn'],
    [-44, 24, 1.15, 'redwood'],
    [64, -18, 1.12, 'oak'],
    [68, 6, 1.24, 'oak'],
    [64, 25, 1.16, 'autumn'],
    [-58, -48, 1.45, 'oak'],
    [56, -50, 1.5, 'redwood'],
    [-22, -62, 1.4, 'oak'],
    [24, -64, 1.45, 'oak'],
  ];
  for (const [tx, tz, ts, pal] of treeSpecs) {
    group.add(buildParkTree(tx, tz, ts, pal));
  }

  // Classic Campbell Park Galvanized Gooseneck Pole + Ribbed Fan Backboard + Rim + 12 Hooks!
  const rimGroup = new THREE.Group();
  const baseZ = -COURT_LENGTH * 0.5 + BACKBOARD_Y - 2.6;
  const boardZ = -COURT_LENGTH * 0.5 + BACKBOARD_Y;
  const rimZ = -COURT_LENGTH * 0.5 + HOOP_Y;

  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0, baseZ),
    new THREE.Vector3(0, 8.2, baseZ),
    new THREE.Vector3(0, 11.4, baseZ + 0.4),
    new THREE.Vector3(0, 11.6, boardZ - 0.12),
  ]);
  const poleMat = new THREE.MeshStandardMaterial({ color: '#cbd5e1', metalness: 0.65, roughness: 0.34 });
  const poleGeo = new THREE.TubeGeometry(curve, 18, 0.28, 10, false);
  const goosePole = new THREE.Mesh(poleGeo, poleMat);
  goosePole.castShadow = true;
  group.add(goosePole);
  const gooseInk = new THREE.Mesh(poleGeo, envInkMat);
  gooseInk.scale.set(1.06, 1.005, 1.06);
  group.add(gooseInk);

  // Diagonal twin rear support struts
  for (const side of [-1, 1]) {
    const strut = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 2.8, 6), ironMat);
    strut.position.set(side * 1.15, 10.6, boardZ - 1.25);
    strut.rotation.x = 0.72;
    strut.rotation.z = side * -0.45;
    group.add(strut);
  }

  // Fan-shaped white outdoor steel/fiberglass backboard with bold dark ink frame
  const fanShape = new THREE.Shape();
  fanShape.moveTo(-2.75, -0.35);
  fanShape.lineTo(2.75, -0.35);
  fanShape.lineTo(2.95, 1.55);
  fanShape.quadraticCurveTo(0, 3.72, -2.95, 1.55);
  fanShape.closePath();

  const fanGeo = new THREE.ExtrudeGeometry(fanShape, {
    depth: 0.16,
    bevelEnabled: true,
    bevelThickness: 0.04,
    bevelSize: 0.04,
  });
  const fanMesh = addInkedProp(
    group,
    fanGeo,
    new THREE.MeshToonMaterial({ color: '#f8fafc', gradientMap: grad }),
    [0, RIM_Z - 0.05, boardZ - 0.16],
    [1, 1, 1],
    1.032
  );
  fanMesh.castShadow = true;

  // Painted orange shooter's square + radial steel rib lines on fan backboard
  const sqMat = new THREE.MeshBasicMaterial({ color: '#ea580c' });
  const sqBars: [number, number, number, number][] = [
    [0, RIM_Z + 1.38, 1.85, 0.11],
    [0, RIM_Z + 0.06, 1.85, 0.11],
    [-0.88, RIM_Z + 0.72, 0.11, 1.4],
    [0.88, RIM_Z + 0.72, 0.11, 1.4],
  ];
  for (const [bx, by, bw, bh] of sqBars) {
    const bar = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, 0.06), sqMat);
    bar.position.set(bx, by, boardZ + 0.05);
    group.add(bar);
  }
  const ribMat = new THREE.MeshBasicMaterial({ color: '#94a3b8' });
  for (const ang of [-0.62, -0.32, 0.32, 0.62]) {
    const rib = new THREE.Mesh(new THREE.BoxGeometry(0.05, 1.85, 0.025), ribMat);
    rib.position.set(Math.sin(ang) * 1.35, RIM_Z + 1.7 + Math.cos(ang) * 0.45, boardZ + 0.042);
    rib.rotation.z = -ang;
    group.add(rib);
  }

  // Rim mount, orange double-spring outdoor rim & 12 metallic chain hooks!
  rimGroup.position.set(0, RIM_Z, rimZ);
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(RIM_RADIUS_FT, 0.075, 12, 28),
    new THREE.MeshStandardMaterial({ color: '#ea580c', metalness: 0.45, roughness: 0.35 })
  );
  rim.rotation.x = Math.PI * 0.5;
  rim.castShadow = true;
  rimGroup.add(rim);

  const hookMat = new THREE.MeshBasicMaterial({ color: '#0b1120' });
  const hookGeo = new THREE.BoxGeometry(0.045, 0.09, 0.045);
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const hook = new THREE.Mesh(hookGeo, hookMat);
    hook.position.set(Math.cos(a) * RIM_RADIUS_FT, -0.09, Math.sin(a) * RIM_RADIUS_FT);
    rimGroup.add(hook);
  }

  const bracket = new THREE.Mesh(
    new THREE.BoxGeometry(0.68, 0.38, 0.72),
    new THREE.MeshStandardMaterial({ color: '#c2410c', metalness: 0.5, roughness: 0.4 })
  );
  bracket.position.set(0, -0.04, boardZ - rimZ + 0.3);
  rimGroup.add(bracket);
  group.add(rimGroup);

  // Golden-hour California lighting: bright fill + crisp sun key + strong front/back readability!
  const hemi = new THREE.HemisphereLight('#bae6fd', '#64748b', 1.24);
  group.add(hemi);

  const sunLight = new THREE.DirectionalLight('#fffbeb', 1.92);
  sunLight.position.set(-28, 42, -16);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.set(2048, 2048);
  sunLight.shadow.camera.near = 5;
  sunLight.shadow.camera.far = 135;
  sunLight.shadow.camera.left = -40;
  sunLight.shadow.camera.right = 40;
  sunLight.shadow.camera.top = 40;
  sunLight.shadow.camera.bottom = -40;
  sunLight.shadow.bias = -0.0005;
  group.add(sunLight);

  // Camera-side fill/rim light so both front- and back-facing players read sharply on phone screens
  const rimLight = new THREE.DirectionalLight('#fef9c3', 1.18);
  rimLight.position.set(18, 28, 38);
  group.add(rimLight);

  return {
    group,
    rimGroup,
    sunLight,
    dispose: () => {
      for (const d of disposables) d.dispose();
    },
  };
}

export function buildMajesticCourtTexture(): THREE.CanvasTexture {
  return createCourtCanvasTexture(false);
}

export function buildMajesticCourtBumpTexture(): THREE.CanvasTexture {
  return createCourtBumpTexture(false);
}

export { HOOP_X };

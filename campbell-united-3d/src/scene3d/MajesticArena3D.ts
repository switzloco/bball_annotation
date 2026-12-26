import * as THREE from 'three';
import {
  BACKBOARD_Y,
  COURT_LENGTH,
  COURT_WIDTH,
  HOOP_Y,
  RIM_RADIUS_FT,
  RIM_Z,
} from '../engine3d/physics3d';
import {
  buildMajesticCourtBumpTexture,
  buildMajesticCourtTexture,
  type VenueBuildResult,
} from './CampbellPark3D';

function makeScorerTableTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 96;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#090d16';
  ctx.fillRect(0, 0, 512, 96);
  ctx.fillStyle = '#dc2626';
  ctx.fillRect(0, 0, 512, 8);
  ctx.fillRect(0, 88, 512, 8);
  ctx.fillStyle = '#fef08a';
  ctx.font = '800 34px "Barlow Condensed", Impact, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('CAMPBELL UNITED  •  MAJESTIC 2K', 256, 48);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function buildMajesticArena3D(): VenueBuildResult {
  const group = new THREE.Group();
  const disposables: { dispose: () => void }[] = [];

  // Rich indoor stadium backdrop shell
  const shell = new THREE.Mesh(
    new THREE.SphereGeometry(150, 24, 16),
    new THREE.MeshBasicMaterial({ color: '#090d16', side: THREE.BackSide })
  );
  group.add(shell);

  // Dark glossy court apron
  const apron = new THREE.Mesh(
    new THREE.BoxGeometry(COURT_WIDTH + 16, 0.2, COURT_LENGTH + 16),
    new THREE.MeshStandardMaterial({ color: '#14171f', roughness: 0.36, metalness: 0.28 })
  );
  apron.position.y = -0.11;
  apron.receiveShadow = true;
  group.add(apron);

  // High-gloss polished maple hardwood floor + woodgrain bump texture
  const courtTex = buildMajesticCourtTexture();
  const bumpTex = buildMajesticCourtBumpTexture();
  disposables.push(courtTex, bumpTex);
  const courtMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(COURT_WIDTH, COURT_LENGTH),
    new THREE.MeshStandardMaterial({
      map: courtTex,
      bumpMap: bumpTex,
      bumpScale: 0.03,
      roughness: 0.19,
      metalness: 0.14,
    })
  );
  courtMesh.rotation.x = -Math.PI * 0.5;
  courtMesh.position.y = 0.01;
  courtMesh.receiveShadow = true;
  group.add(courtMesh);

  // Glowing courtside LED scorer's table along back baseline apron
  const tableTex = makeScorerTableTexture();
  disposables.push(tableTex);
  const ledTable = new THREE.Mesh(
    new THREE.BoxGeometry(16, 2.4, 1.4),
    new THREE.MeshBasicMaterial({ map: tableTex })
  );
  ledTable.position.set(14.5, 1.2, -COURT_LENGTH * 0.5 - 3.6);
  group.add(ledTable);

  // Tiered Majestic League arena bowl seating + subtle crowd color rhythm
  const seatMat = new THREE.MeshStandardMaterial({ color: '#1a2232', roughness: 0.92 });
  const redRibbonMat = new THREE.MeshBasicMaterial({ color: '#ef4444' });
  const crowdDots = ['#475569', '#64748b', '#991b1b', '#f8fafc', '#1e3a8a'];
  for (let tier = 0; tier < 3; tier++) {
    const backStand = new THREE.Mesh(new THREE.BoxGeometry(92, 6.2, 6), seatMat);
    backStand.position.set(0, 3.1 + tier * 5.2, -COURT_LENGTH * 0.5 - 12 - tier * 6);
    group.add(backStand);
    for (let cx = -34; cx <= 34; cx += 6.5) {
      const fan = new THREE.Mesh(
        new THREE.BoxGeometry(1.1, 1.8, 1.0),
        new THREE.MeshBasicMaterial({ color: crowdDots[Math.abs(Math.round(cx + tier * 7)) % crowdDots.length] })
      );
      fan.position.set(cx, 6.9 + tier * 5.2, -COURT_LENGTH * 0.5 - 10.2 - tier * 6);
      group.add(fan);
    }
    for (const side of [-1, 1]) {
      const sideStand = new THREE.Mesh(new THREE.BoxGeometry(6, 5.8, 72), seatMat);
      sideStand.position.set(side * (COURT_WIDTH * 0.5 + 12 + tier * 5.5), 2.9 + tier * 4.8, 0);
      group.add(sideStand);
    }
  }
  const ribbon = new THREE.Mesh(new THREE.BoxGeometry(84, 1.15, 0.4), redRibbonMat);
  ribbon.position.set(0, 12.2, -COURT_LENGTH * 0.5 - 14.5);
  group.add(ribbon);

  // Overhead truss arena spotlight fixtures (subtle bloom emitters!)
  for (const lx of [-18, 0, 18]) {
    const lamp = new THREE.Mesh(
      new THREE.BoxGeometry(4.2, 0.6, 1.2),
      new THREE.MeshBasicMaterial({ color: '#fef9c3' })
    );
    lamp.position.set(lx, 32, -4);
    group.add(lamp);
  }

  // Pro arena stanchion & padded base
  const boardZ = -COURT_LENGTH * 0.5 + BACKBOARD_Y;
  const rimZ = -COURT_LENGTH * 0.5 + HOOP_Y;
  const padMat = new THREE.MeshStandardMaterial({ color: '#111827', roughness: 0.55 });
  const stanchion = new THREE.Mesh(new THREE.BoxGeometry(2.0, 5.6, 2.2), padMat);
  stanchion.position.set(0, 2.8, boardZ - 4.2);
  stanchion.castShadow = true;
  group.add(stanchion);

  const neck = new THREE.Mesh(new THREE.BoxGeometry(0.9, 1.1, 4.4), padMat);
  neck.position.set(0, 10.6, boardZ - 2.2);
  neck.rotation.x = -0.35;
  group.add(neck);

  // Tempered glass pro backboard + overhead shot clock box
  const bb = new THREE.Mesh(
    new THREE.BoxGeometry(6.0, 3.5, 0.14),
    new THREE.MeshPhysicalMaterial({
      color: '#e2e8f0',
      transparent: true,
      opacity: 0.34,
      roughness: 0.08,
      metalness: 0.12,
    })
  );
  bb.position.set(0, RIM_Z + 1.35, boardZ - 0.07);
  group.add(bb);

  const clockBox = new THREE.Mesh(new THREE.BoxGeometry(1.7, 1.15, 0.72), padMat);
  clockBox.position.set(0, RIM_Z + 3.85, boardZ - 0.15);
  group.add(clockBox);
  const clockGlow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.3, 0.78),
    new THREE.MeshBasicMaterial({ color: '#ef4444' })
  );
  clockGlow.position.set(0, RIM_Z + 3.85, boardZ + 0.22);
  group.add(clockGlow);

  // White/LED frame + shooter's square
  const frameMat = new THREE.MeshBasicMaterial({ color: '#ffffff' });
  const redSqMat = new THREE.MeshBasicMaterial({ color: '#ef4444' });
  const frameBars: [number, number, number, number, THREE.Material][] = [
    [0, RIM_Z + 3.1, 6.1, 0.16, frameMat],
    [0, RIM_Z - 0.4, 6.1, 0.16, frameMat],
    [-3.0, RIM_Z + 1.35, 0.16, 3.6, frameMat],
    [3.0, RIM_Z + 1.35, 0.16, 3.6, frameMat],
    [0, RIM_Z + 1.38, 1.85, 0.10, redSqMat],
    [0, RIM_Z + 0.05, 1.85, 0.10, redSqMat],
    [-0.88, RIM_Z + 0.72, 0.10, 1.4, redSqMat],
    [0.88, RIM_Z + 0.72, 0.10, 1.4, redSqMat],
  ];
  for (const [bx, by, bw, bh, mat] of frameBars) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, 0.18), mat);
    m.position.set(bx, by, boardZ - 0.02);
    group.add(m);
  }

  const rimGroup = new THREE.Group();
  rimGroup.position.set(0, RIM_Z, rimZ);
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(RIM_RADIUS_FT, 0.075, 12, 28),
    new THREE.MeshStandardMaterial({ color: '#ea580c', metalness: 0.55, roughness: 0.25 })
  );
  rim.rotation.x = Math.PI * 0.5;
  rimGroup.add(rim);
  group.add(rimGroup);

  // Indoor arena spotlighting + subtle crimson back-rim
  const hemi = new THREE.HemisphereLight('#f8fafc', '#1e293b', 0.72);
  group.add(hemi);

  const sunLight = new THREE.DirectionalLight('#fff7ed', 2.05);
  sunLight.position.set(14, 40, 18);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.set(2048, 2048);
  sunLight.shadow.camera.near = 4;
  sunLight.shadow.camera.far = 120;
  sunLight.shadow.camera.left = -36;
  sunLight.shadow.camera.right = 36;
  sunLight.shadow.camera.top = 36;
  sunLight.shadow.camera.bottom = -36;
  group.add(sunLight);

  const backRim = new THREE.DirectionalLight('#fda4af', 0.48);
  backRim.position.set(-18, 16, -34);
  group.add(backRim);

  return {
    group,
    rimGroup,
    sunLight,
    dispose: () => {
      for (const d of disposables) d.dispose();
    },
  };
}

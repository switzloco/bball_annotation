import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { BALL_RADIUS_FT, HOOP_X, HOOP_Y, RIM_Z } from '../engine3d/physics3d';
import type { Game3DEngine } from '../engine3d/game3d';
import { OPPONENT_SQUADS } from '../engine3d/roster';
import type { Camera3DMode, VenueTheme } from '../engine3d/types';
import { buildCampbellPark3D, courtToWorld, type VenueBuildResult } from './CampbellPark3D';
import { buildMajesticArena3D } from './MajesticArena3D';
import { updateCamera3D } from './Cameras3D';
import { getInkOutlineMaterial, PlayerRig3D } from './PlayerRig3D';
import { computeDribbleBounce } from './MotionClips3D';
import { exportObjectToGlb } from './gltfExport';

function makeBasketballTextures(): { map: THREE.CanvasTexture; bump: THREE.CanvasTexture } {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#ea580c';
  ctx.fillRect(0, 0, 512, 256);

  // Subtle leather warm shading bands
  for (let i = 0; i < 4800; i++) {
    const rx = (i * 97.3) % 512;
    const ry = (i * 53.7) % 256;
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255,210,160,0.12)' : 'rgba(124,45,18,0.18)';
    ctx.fillRect(rx, ry, 2, 2);
  }

  // Authentic curved 8-panel basketball black ribs
  ctx.strokeStyle = '#18181b';
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.moveTo(0, 128);
  ctx.lineTo(512, 128);
  ctx.moveTo(128, 0);
  ctx.lineTo(128, 256);
  ctx.moveTo(384, 0);
  ctx.lineTo(384, 256);
  ctx.stroke();

  ctx.beginPath();
  ctx.ellipse(256, 128, 128, 86, 0, 0, Math.PI * 2);
  ctx.stroke();

  const b = document.createElement('canvas');
  b.width = 256;
  b.height = 128;
  const bctx = b.getContext('2d')!;
  bctx.fillStyle = '#808080';
  bctx.fillRect(0, 0, 256, 128);
  for (let i = 0; i < 3600; i++) {
    const rx = (i * 61.1) % 256;
    const ry = (i * 43.3) % 128;
    bctx.fillStyle = i % 2 === 0 ? '#a8a8a8' : '#585858';
    bctx.fillRect(rx, ry, 2, 2);
  }

  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(b);
  return { map, bump };
}

function makeBallShadowTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const ctx = c.getContext('2d')!;
  const g = ctx.createRadialGradient(32, 32, 4, 32, 32, 30);
  g.addColorStop(0, 'rgba(0,0,0,0.52)');
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export class ThreeCourtStage {
  readonly renderer: THREE.WebGLRenderer;
  readonly scene = new THREE.Scene();
  readonly camera: THREE.PerspectiveCamera;
  private composer: EffectComposer | null = null;
  private bloomPass: UnrealBloomPass | null = null;
  private venueObj: VenueBuildResult | null = null;
  private currentVenue: VenueTheme | null = null;

  private playerRigs = new Map<string, PlayerRig3D>();
  private ballGroup = new THREE.Group();
  private ballMesh: THREE.Mesh;
  private ballShadowMesh: THREE.Mesh;
  private ballTex: THREE.CanvasTexture;
  private ballBump: THREE.CanvasTexture;
  private ballShadowTex: THREE.CanvasTexture;
  private netLines: THREE.LineSegments;
  private netPositions: Float32Array;
  private raycaster = new THREE.Raycaster();
  private cameraSnappedKey = '';

  constructor(private container: HTMLElement, opts: { preserveDrawingBuffer?: boolean } = {}) {
    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: 'high-performance',
      preserveDrawingBuffer: Boolean(opts.preserveDrawingBuffer),
    });
    this.renderer.info.autoReset = false;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.06;
    this.container.appendChild(this.renderer.domElement);

    this.camera = new THREE.PerspectiveCamera(54, 1, 0.5, 420);
    this.camera.position.set(0, 14, 34);

    // Sculpted pebbled leather basketball + Archer comic ink rim + dynamic ground shadow decal!
    const bt = makeBasketballTextures();
    this.ballTex = bt.map;
    this.ballBump = bt.bump;
    const ballGeo = new THREE.SphereGeometry(BALL_RADIUS_FT * 1.18, 22, 16);
    this.ballMesh = new THREE.Mesh(
      ballGeo,
      new THREE.MeshStandardMaterial({
        map: this.ballTex,
        bumpMap: this.ballBump,
        bumpScale: 0.04,
        roughness: 0.58,
      })
    );
    this.ballMesh.castShadow = true;
    this.ballGroup.add(this.ballMesh);

    const ballInk = new THREE.Mesh(ballGeo, getInkOutlineMaterial());
    ballInk.scale.setScalar(1.075);
    this.ballGroup.add(ballInk);
    this.scene.add(this.ballGroup);

    this.ballShadowTex = makeBallShadowTexture();
    this.ballShadowMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(1.5, 1.5),
      new THREE.MeshBasicMaterial({ map: this.ballShadowTex, transparent: true, depthWrite: false })
    );
    this.ballShadowMesh.rotation.x = -Math.PI * 0.5;
    this.ballShadowMesh.position.y = 0.04;
    this.scene.add(this.ballShadowMesh);

    // Dynamic 36-node Verlet net LineSegments
    const maxSegs = 128;
    this.netPositions = new Float32Array(maxSegs * 2 * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(this.netPositions, 3));
    this.netLines = new THREE.LineSegments(
      geo,
      new THREE.LineBasicMaterial({ color: '#e2e8f0' })
    );
    this.scene.add(this.netLines);

    // Setup subtle mobile-friendly post-processing bloom + ACES OutputPass
    try {
      const w = Math.max(240, this.container.clientWidth);
      const h = Math.max(240, this.container.clientHeight);
      const composer = new EffectComposer(this.renderer);
      composer.addPass(new RenderPass(this.scene, this.camera));
      const bloom = new UnrealBloomPass(new THREE.Vector2(w, h), 0.16, 0.38, 0.90);
      composer.addPass(bloom);
      composer.addPass(new OutputPass());
      this.composer = composer;
      this.bloomPass = bloom;
    } catch {
      this.composer = null;
      this.bloomPass = null;
    }

    this.resize();
  }

  resize(): void {
    const w = Math.max(240, this.container.clientWidth);
    const h = Math.max(240, this.container.clientHeight);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
    if (this.composer) {
      this.composer.setSize(w, h);
    }
    if (this.bloomPass) {
      this.bloomPass.setSize(w, h);
    }
  }

  private ensureVenue(venue: VenueTheme): void {
    if (this.currentVenue === venue && this.venueObj) return;
    if (this.venueObj) {
      this.scene.remove(this.venueObj.group);
      this.venueObj.dispose();
    }
    this.currentVenue = venue;
    this.venueObj = venue === 'campbell_park' ? buildCampbellPark3D() : buildMajesticArena3D();
    this.scene.add(this.venueObj.group);
    this.scene.fog =
      venue === 'campbell_park'
        ? new THREE.Fog('#bae6fd', 85, 225)
        : new THREE.Fog('#090d16', 68, 160);

    // Metallic chain-link net tint in Campbell Park vs white nylon in Majestic 2K!
    (this.netLines.material as THREE.LineBasicMaterial).color.set(
      venue === 'campbell_park' ? '#e2e8f0' : '#ffffff'
    );
  }

  render(engine: Game3DEngine, cameraMode: Camera3DMode, dt: number, showNameplates = true): void {
    this.ensureVenue(engine.venueTheme);

    // Sync rim shake
    if (this.venueObj) {
      const shake = engine.rimShakeTimer > 0 ? Math.sin(engine.rimShakeTimer * 52) * 0.14 : 0;
      const rimZ = -47 * 0.5 + HOOP_Y;
      this.venueObj.rimGroup.position.set(shake, RIM_Z, rimZ);
    }

    // Sync articulated player rigs
    const activeIds = new Set<string>();
    const opp = OPPONENT_SQUADS[engine.defenseScheme];
    const isPark = engine.venueTheme === 'campbell_park';

    for (const p of engine.getAllPlayers()) {
      activeIds.add(p.id);
      const isHome = p.id.startsWith('home_');
      const primary = isHome ? (isPark ? '#f8fafc' : '#b91c1c') : opp.primaryColor;
      const trim = isHome ? (isPark ? '#0d9488' : '#fef3c7') : opp.accentColor;

      let rig = this.playerRigs.get(p.id);
      const expectedBio = `${p.roster.jersey}|${primary}|${p.roster.biometrics.skinTone}|${p.roster.biometrics.hairColor}|${p.roster.biometrics.hairStyle}|${p.roster.biometrics.beardStyle ?? ''}|${p.roster.biometrics.glasses ? 1 : 0}|${p.roster.biometrics.heightInches}|${p.roster.biometrics.buildType}|${p.roster.biometrics.dominantHand}|${p.roster.biometrics.shoeColor}`;
      if (!rig || rig.getKey() !== expectedBio) {
        if (rig) {
          this.scene.remove(rig.root);
          rig.dispose();
        }
        rig = new PlayerRig3D(p.roster, primary, trim, isHome);
        this.playerRigs.set(p.id, rig);
        this.scene.add(rig.root);
      }

      rig.update(
        p,
        p.id === engine.controlledPlayerId,
        p.id === engine.ball.holderId,
        engine.phase === 'user_defense',
        showNameplates,
        dt,
        engine.simTime,
        p.id === engine.getPlayTargetId()
      );
    }

    // Cleanup removed players
    for (const [id, rig] of this.playerRigs.entries()) {
      if (!activeIds.has(id)) {
        this.scene.remove(rig.root);
        rig.dispose();
        this.playerRigs.delete(id);
      }
    }

    // Sync basketball & dynamic altitude-scaled contact shadow — HAND-LOCKED on EVERY held ball state!
    let bw = courtToWorld(engine.ball.pos.x, engine.ball.pos.y, engine.ball.pos.z);
    if (engine.ball.holderId) {
      const holder = engine.findPlayer(engine.ball.holderId);
      const holderRig = this.playerRigs.get(engine.ball.holderId);
      if (holder && holderRig) {
        const hands = holderRig.getHandWorldPositions();
        const actHand = holder.activeDribbleHand === 'L' ? hands.left : hands.right;
        const mode = engine.ball.ballMode ?? 'dribble';

        if (mode === 'dribble') {
          // Exact hand-to-floor-to-hand bounce locked underneath actual 3D hand bone!
          const bounce = computeDribbleBounce(holder.dribblePhase);
          const floorY = BALL_RADIUS_FT * 1.05;
          const palmY = Math.max(floorY + 0.15, actHand.y - 0.32);
          const by = bounce >= 0.78 ? palmY : floorY + (palmY - floorY) * (bounce / 0.78);
          bw.set(actHand.x, by, actHand.z);
        } else if (mode === 'hesi_hang') {
          // Floating hang-dribble glued straight to dribbling palm during freeze!
          bw.set(actHand.x, Math.max(BALL_RADIUS_FT, actHand.y - 0.18), actHand.z);
        } else if (mode === 'cross_whip') {
          // Diagonal whip from old hand -> low court bounce -> new hand!
          const t = Math.max(0, Math.min(1, engine.ball.crossProgress ?? 0.5));
          const fromH = engine.ball.crossFromHand === 'L' ? hands.left : hands.right;
          const toH = engine.ball.crossToHand === 'L' ? hands.left : hands.right;
          const midFloor = fromH.clone().add(toH).multiplyScalar(0.5);
          midFloor.y = BALL_RADIUS_FT * 1.08;
          if (holder.moveType === 'behind_back') {
            midFloor.x -= Math.sin(holder.bodyFacing) * 0.65;
            midFloor.z -= Math.cos(holder.bodyFacing) * 0.65;
          } else if (holder.moveType === 'crossover') {
            midFloor.x += Math.sin(holder.bodyFacing) * 0.55;
            midFloor.z += Math.cos(holder.bodyFacing) * 0.55;
          }
          if (t < 0.48) {
            bw.copy(fromH).lerp(midFloor, t / 0.48);
          } else {
            bw.copy(midFloor).lerp(toH, (t - 0.48) / 0.52);
          }
        } else if (mode === 'in_and_out') {
          const mid = hands.left.clone().add(hands.right).multiplyScalar(0.5);
          const s = Math.sin(Math.max(0, Math.min(1, engine.ball.crossProgress ?? 0.5)) * Math.PI);
          bw.copy(actHand).lerp(mid, s * 0.72);
          bw.y = Math.max(BALL_RADIUS_FT, bw.y - 0.24);
        } else if (mode === 'gather_pocket') {
          bw = hands.left.clone().add(hands.right).multiplyScalar(0.5);
        } else if (mode === 'set_point') {
          bw = hands.dominant.clone().lerp(hands.left.clone().add(hands.right).multiplyScalar(0.5), 0.35);
          bw.y += 0.25;
        } else if (mode === 'layup_scoop' || mode === 'dunk_cock') {
          bw = hands.dominant.clone();
          bw.y += mode === 'layup_scoop' ? 0.16 : 0.08;
        }
      }
    }
    this.ballGroup.position.copy(bw);
    this.ballMesh.rotation.x += dt * (engine.ball.inFlight ? 9.5 : 3.2);
    this.ballMesh.rotation.z += dt * 1.6;

    const bsScale = Math.max(0.32, 1.0 - Math.max(0, bw.y) / 28);
    this.ballShadowMesh.position.set(bw.x, 0.04, bw.z);
    this.ballShadowMesh.scale.set(bsScale, bsScale, 1);
    (this.ballShadowMesh.material as THREE.MeshBasicMaterial).opacity = bsScale * 0.85;

    // Sync 36-node spring-Verlet net mesh
    let write = 0;
    const springs = engine.net.springs;
    for (let i = 0; i < springs.length && write < this.netPositions.length - 6; i++) {
      const s = springs[i];
      const na = courtToWorld(engine.net.nodes[s.a].pos.x, engine.net.nodes[s.a].pos.y, engine.net.nodes[s.a].pos.z);
      const nb = courtToWorld(engine.net.nodes[s.b].pos.x, engine.net.nodes[s.b].pos.y, engine.net.nodes[s.b].pos.z);
      this.netPositions[write++] = na.x;
      this.netPositions[write++] = na.y;
      this.netPositions[write++] = na.z;
      this.netPositions[write++] = nb.x;
      this.netPositions[write++] = nb.y;
      this.netPositions[write++] = nb.z;
    }
    this.netLines.geometry.setDrawRange(0, write / 3);
    (this.netLines.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true;

    // Camera focuses smoothly between active player, ball handler (on defense), and rim
    const focusP = engine.findPlayer(engine.controlledPlayerId) ?? engine.homeTeam[0];
    const ballHandler = engine.findPlayer(engine.ball.holderId);
    let focusX = focusP.pos.x;
    let focusY = focusP.pos.y;
    let separationFt = 0;
    if (engine.ball.inFlight) {
      focusX = engine.ball.pos.x * 0.45 + HOOP_X * 0.55;
      focusY = Math.max(8, engine.ball.pos.y * 0.5 + 10);
    } else if (engine.phase === 'user_defense' && ballHandler) {
      separationFt = Math.hypot(focusP.pos.x - ballHandler.pos.x, focusP.pos.y - ballHandler.pos.y);
      focusX = Math.max(4, Math.min(46, (focusP.pos.x + ballHandler.pos.x) * 0.5));
      focusY = Math.max(5, Math.min(42, (focusP.pos.y + ballHandler.pos.y) * 0.5));
    }
    const snapKey = `${cameraMode}|${engine.venueTheme}`;
    const shouldSnap = this.cameraSnappedKey !== snapKey || engine.simTime < 0.05;
    this.cameraSnappedKey = snapKey;
    updateCamera3D(this.camera, cameraMode, focusX, focusY, this.camera.aspect, dt, shouldSnap, separationFt);

    if (this.composer) {
      this.renderer.info.reset();
      this.composer.render();
    } else {
      this.renderer.info.reset();
      this.renderer.render(this.scene, this.camera);
    }
  }

  /** Draw calls and triangles for the last rendered frame (all passes). */
  getPerfInfo(): { drawCalls: number; triangles: number } {
    return {
      drawCalls: this.renderer.info.render.calls,
      triangles: this.renderer.info.render.triangles,
    };
  }

  /** Converts screen-space thumbstick / WASD input into camera-relative court XZ vector. */
  transformScreenMoveToCourt(moveX: number, moveY: number): { x: number; y: number } {
    const mag = Math.hypot(moveX, moveY);
    if (mag < 0.01) return { x: 0, y: 0 };
    const fwd = new THREE.Vector3();
    this.camera.getWorldDirection(fwd);
    fwd.y = 0;
    if (fwd.lengthSq() < 1e-6) return { x: moveX, y: moveY };
    fwd.normalize();
    const rx = -fwd.z;
    const rz = fwd.x;
    const forwardPush = -moveY;
    return {
      x: rx * moveX + fwd.x * forwardPush,
      y: rz * moveX + fwd.z * forwardPush,
    };
  }

  /** Raycasts tap/click onto teammates to support icon-pass in 3D space. */
  pickHomeSlotAtClientPos(clientX: number, clientY: number, engine: Game3DEngine): number | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1
    );
    this.raycaster.setFromCamera(ndc, this.camera);
    let bestSlot: number | null = null;
    let bestDist = 4.2;
    for (const p of engine.homeTeam) {
      if (p.id === engine.ball.holderId) continue;
      const wp = courtToWorld(p.pos.x, p.pos.y, 3.2);
      const d = this.raycaster.ray.distanceToPoint(wp);
      if (d < bestDist) {
        bestDist = d;
        bestSlot = p.slotIndex;
      }
    }
    return bestSlot;
  }

  async exportActiveCourtGlb(venue: VenueTheme): Promise<void> {
    if (!this.venueObj) return;
    await exportObjectToGlb(
      this.venueObj.group,
      venue === 'campbell_park' ? 'campbell_park_court_3d.glb' : 'majestic_2k_arena_3d.glb'
    );
  }

  async exportPlayerGlb(playerId: string): Promise<boolean> {
    const rig = this.playerRigs.get(playerId);
    if (!rig) return false;
    await exportObjectToGlb(rig.root, `${playerId}_rig_3d.glb`);
    return true;
  }

  dispose(): void {
    this.venueObj?.dispose();
    this.ballTex.dispose();
    this.ballBump.dispose();
    this.ballShadowTex.dispose();
    (this.ballShadowMesh.material as THREE.MeshBasicMaterial).dispose();
    this.composer?.dispose();
    for (const r of this.playerRigs.values()) r.dispose();
    this.renderer.dispose();
    if (this.renderer.domElement.parentNode === this.container) {
      this.container.removeChild(this.renderer.domElement);
    }
  }
}

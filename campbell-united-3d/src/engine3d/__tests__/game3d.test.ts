import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { CAMPBELL_UNITED_BASE_ROSTER, OPPONENT_SQUADS } from '../roster';
import { HOOP_X, HOOP_Y, RIM_Z, VerletNet3D, stepBallPhysics3D } from '../physics3d';
import { EMPTY_INPUT_3D, Game3DEngine } from '../game3d';
import { PlayerRig3D } from '../../scene3d/PlayerRig3D';
import { evaluateBasketballPose } from '../../scene3d/MotionClips3D';
import type { PlayerMoveType } from '../types';

describe('Campbell United 3D roster ground truth', () => {
  it('applies exact user-confirmed biometrics and handedness', () => {
    const donnie = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_5_donnie')!;
    const spider = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_10_spider')!;
    const skinnyMo = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_2_mo')!;
    const stockyMo = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_22_mohammed')!;
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const kevin = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_18_kevin')!;

    expect(donnie.biometrics.skinTone).toBe('#6b422b');
    expect(donnie.biometrics.glasses).toBe(true);
    expect(spider.biometrics.skinTone).toBe('#5c3722');
    expect(kevin.biometrics.skinTone).toBe('#663d26');
    expect(skinnyMo.biometrics.skinTone).toBe('#633c26');
    expect(skinnyMo.biometrics.buildType).toBe('lean');
    expect(stockyMo.biometrics.skinTone).toBe('#d2a179');
    expect(stockyMo.biometrics.buildType).toBe('stocky');
    expect(stockyMo.biometrics.beardStyle).toBe('full');
    expect(josh.biometrics.dominantHand).toBe('L');
    expect(josh.biometrics.hairStyle).toBe('curly');
  });
});

describe('3D physics & Verlet net', () => {
  it('detects clean downward swish and displaces Verlet net nodes', () => {
    const net = new VerletNet3D();
    const restZ = net.nodes[15].pos.z;
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    engine.ball.holderId = null;
    engine.ball.inFlight = true;
    engine.ball.flightType = 'shot';
    engine.ball.pos = { x: HOOP_X, y: HOOP_Y, z: RIM_Z + 0.15 };
    engine.ball.prevZ = RIM_Z + 0.25;
    engine.ball.vel = { x: 0, y: 0, z: -12 };

    let sounds: string[] = [];
    const res = stepBallPhysics3D(
      engine.ball,
      0.04,
      1,
      true,
      net,
      () => {},
      (ev) => sounds.push(ev.type)
    );
    expect(res.scoredBasket).toBe(true);
    expect(sounds).toContain('chain_swish');
    net.step(0.02, engine.ball.pos, engine.ball.vel, 0);
    expect(net.nodes[15].pos.z).not.toBe(restZ);
  });

  it('supports two-way 5v5 offense/defense start and defensive switching', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      twoWayMode: true,
    });
    expect(engine.phase).toBe('user_offense');
    engine.startPossession(false);
    expect(engine.phase).toBe('user_defense');
    engine.step(0.016, { ...EMPTY_INPUT_3D, switchDefPressed: true });
    expect(engine.controlledPlayerId?.startsWith('home_')).toBe(true);
  });

  it('exposes park_ogs and campbell_united opponent squads with verified roster members', () => {
    expect(OPPONENT_SQUADS.park_ogs).toBeDefined();
    expect(OPPONENT_SQUADS.campbell_united).toBeDefined();
    const ogKevin = OPPONENT_SQUADS.park_ogs.players.find((p) => p.shortName === 'Kevin')!;
    expect(ogKevin.biometrics.skinTone).toBe('#663d26');
    expect(OPPONENT_SQUADS.campbell_united.players.some((p) => p.shortName === 'Christian')).toBe(true);
    expect(OPPONENT_SQUADS.campbell_united.players.some((p) => p.shortName === 'Evan')).toBe(true);
    expect(OPPONENT_SQUADS.campbell_united.players.some((p) => p.shortName === 'Adam')).toBe(true);
  });

  it('triggers game_over on win-by-2 target score, tracks box score & MVP, and keeps user control on CPU pass', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      defenseScheme: 'park_ogs',
      venueTheme: 'campbell_park',
      rulesMode: 'park_1_2',
      targetScore: 11,
      homeTeamName: 'Campbell Park Crew',
    });

    // Simulate home leading 9-7 -> game point -> walk-off 2PT dagger!
    engine.offenseScore = 9;
    engine.defenseScore = 7;
    expect(engine.getTelemetry().isGamePoint).toBe(true);

    // Put ball in flight dropping cleanly downward through rim
    engine.userHasBallTeam = true;
    engine.phase = 'user_offense';
    engine.ball.holderId = null;
    engine.ball.inFlight = true;
    engine.ball.flightType = 'shot';
    engine.ball.shotPoints = 2;
    engine.ball.shotDistanceFt = 25.0;
    engine.ball.shotResolved = false;
    engine.ball.hasPassedRimPlane = false;
    engine.ball.pos = { x: HOOP_X, y: HOOP_Y, z: RIM_Z + 0.15 };
    engine.ball.prevZ = RIM_Z + 0.25;
    engine.ball.vel = { x: 0, y: 0, z: -12 };

    // Record shooter at release by launching a brief step or manual stat check
    engine.step(0.04, EMPTY_INPUT_3D);
    expect(engine.phase).toBe('game_over');
    expect(engine.winnerSide).toBe('home');
    expect(engine.offenseScore).toBe(11);
    expect(engine.getTelemetry().mvpStat).not.toBeNull();

    // Verify CPU pass while user is on defense never hijacks controlledPlayerId away from home_
    engine.resetScore();
    engine.startPossession(false);
    expect(engine.phase).toBe('user_defense');
    expect(engine.controlledPlayerId?.startsWith('home_')).toBe(true);
    engine.ball.holderId = null;
    engine.ball.inFlight = true;
    engine.ball.flightType = 'pass';
    engine.ball.passerId = engine.awayTeam[0].id;
    engine.ball.targetId = engine.awayTeam[1].id;
    engine.ball.passTime = 0.99;
    engine.ball.passDuration = 0.5;
    engine.step(0.016, EMPTY_INPUT_3D);
    expect(engine.controlledPlayerId?.startsWith('home_')).toBe(true);
  });
});

describe('GPU-skinned athlete rig & root-motion basketball moves', () => {
  it('applies smooth multi-frame root-motion on crossover and stepback (zero 1-frame teleport)', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const pg = engine.homeTeam[0];
    const startX = pg.pos.x;
    const startY = pg.pos.y;

    // Trigger crossover on frame 1
    engine.step(0.016, { ...EMPTY_INPUT_3D, crossoverPressed: true });
    const firstTickMove = Math.hypot(pg.pos.x - startX, pg.pos.y - startY);
    expect(firstTickMove).toBeLessThan(0.6);

    for (let i = 0; i < 28; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
    }
    const totalCrossMove = Math.hypot(pg.pos.x - startX, pg.pos.y - startY);
    expect(totalCrossMove).toBeGreaterThan(2.0);

    // Trigger stepback and confirm smooth multi-frame separation
    const sbStartX = pg.pos.x;
    const sbStartY = pg.pos.y;
    engine.step(0.016, { ...EMPTY_INPUT_3D, stepbackPressed: true });
    expect(Math.hypot(pg.pos.x - sbStartX, pg.pos.y - sbStartY)).toBeLessThan(0.6);
    for (let i = 0; i < 28; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
    }
    expect(Math.hypot(pg.pos.x - sbStartX, pg.pos.y - sbStartY)).toBeGreaterThan(2.0);
  });

  it('keeps driving forward and lifts ball smoothly during layup gather', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const pg = engine.homeTeam[0];
    pg.pos = { x: 29.0, y: 14.5 };
    pg.vel = { x: -2.0, y: -9.5 };
    const startDist = Math.hypot(pg.pos.x - HOOP_X, pg.pos.y - HOOP_Y);

    engine.step(0.016, {
      ...EMPTY_INPUT_3D,
      moveX: -0.2,
      moveY: -1.0,
      shootHeld: true,
      shootJustPressed: true,
    });
    expect(['layup', 'floater', 'dunk']).toContain(pg.moveType);

    for (let i = 0; i < 18; i++) {
      engine.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true });
    }
    const afterDist = Math.hypot(pg.pos.x - HOOP_X, pg.pos.y - HOOP_Y);
    expect(afterDist).toBeLessThan(startDist - 1.0);
    expect(engine.ball.pos.z).toBeGreaterThan(4.5);
  });

  it('builds valid SkinnedMesh rigs with normalized skinWeights and finite hand anchors across all move types', () => {
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const donnie = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_5_donnie')!;
    const moves: PlayerMoveType[] = [
      'idle', 'drive', 'hesi', 'crossover', 'between_legs', 'behind_back', 'in_and_out',
      'eurostep', 'spin_move', 'stepback', 'screen', 'cut', 'pullup', 'jumpshot',
      'layup', 'floater', 'dunk', 'pass', 'contest', 'steal', 'rebound', 'frozen',
    ];

    for (const player of [josh, donnie]) {
      const rig = new PlayerRig3D(player, '#0f766e', '#fdba74', true);
      let skinnedCount = 0;
      rig.root.traverse((obj) => {
        if ((obj as THREE.SkinnedMesh).isSkinnedMesh) {
          skinnedCount += 1;
          const sm = obj as THREE.SkinnedMesh;
          const w = sm.geometry.getAttribute('skinWeight');
          for (let i = 0; i < w.count; i += 7) {
            const sum = w.getX(i) + w.getY(i) + w.getZ(i) + w.getW(i);
            expect(sum).toBeCloseTo(1.0, 3);
          }
        }
      });
      expect(skinnedCount).toBeGreaterThanOrEqual(12);

      const engine = new Game3DEngine({ lineup: [player, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 4)] });
      const state = engine.homeTeam[0];
      for (const mv of moves) {
        state.moveType = mv;
        state.moveDuration = 0.5;
        state.moveTimer = 0.25;
        state.gatherProgress = 0.65;
        state.followThroughTimer = mv === 'jumpshot' ? 0.4 : 0;
        rig.update(state, true, true, false, false, 0.016, 1.25);
        const hands = rig.getHandWorldPositions();
        expect(Number.isFinite(hands.left.x) && Number.isFinite(hands.left.y) && Number.isFinite(hands.left.z)).toBe(true);
        expect(Number.isFinite(hands.right.x) && Number.isFinite(hands.right.y) && Number.isFinite(hands.right.z)).toBe(true);
        expect(Number.isFinite(hands.dominant.x) && Number.isFinite(hands.dominant.y) && Number.isFinite(hands.dominant.z)).toBe(true);
      }
      rig.dispose();
    }
  });

  it('enforces low athletic crouch posture, true HESI hang-to-burst, 4-move combo bag, and anatomical L/R alignment', () => {
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const donnie = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_5_donnie')!;
    const engine = new Game3DEngine({
      lineup: [josh, donnie, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 3)],
      venueTheme: 'campbell_park',
    });
    const pg = engine.homeTeam[0];

    // 1. Low athletic crouch check across core ball-handler states
    for (const [mv, spd, mt] of [
      ['idle', 0, 0],
      ['drive', 11.5, 0],
      ['crossover', 12.0, 0.2],
      ['hesi', 10.0, 0.45],
    ] as [PlayerMoveType, number, number][]) {
      pg.moveType = mv;
      pg.vel = { x: 0, y: -spd };
      pg.moveDuration = 0.5;
      pg.moveTimer = 0.5 - mt;
      const pose = evaluateBasketballPose(pg, 1.0, true, false);
      expect(pose.hipsOffset[1]).toBeLessThanOrEqual(-0.45);
      const torsoPitch = pose.euler[0][0] + pose.euler[1][0] + pose.euler[2][0];
      expect(torsoPitch).toBeGreaterThan(0.35);
    }

    // 2. HESI hang phase -> explosive downhill blow-by burst
    engine.startPossession(true);
    engine.step(0.016, { ...EMPTY_INPUT_3D, hesiPressed: true });
    expect(pg.moveType).toBe('hesi');
    expect(engine.ball.ballMode).toBe('hesi_hang');
    let maxHangSpeed = Math.hypot(pg.vel.x, pg.vel.y);
    for (let i = 0; i < 12; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
      maxHangSpeed = Math.max(maxHangSpeed, Math.hypot(pg.vel.x, pg.vel.y));
    }
    let maxBurstSpeed = 0;
    for (let i = 0; i < 24; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
      maxBurstSpeed = Math.max(maxBurstSpeed, Math.hypot(pg.vel.x, pg.vel.y));
    }
    expect(maxBurstSpeed).toBeGreaterThan(maxHangSpeed * 2.5);

    // 3. 4-move perimeter combo bag (crossover -> between_legs -> behind_back -> in_and_out)
    engine.startPossession(true);
    const seen: string[] = [];
    for (let k = 0; k < 4; k++) {
      engine.step(0.016, { ...EMPTY_INPUT_3D, crossoverPressed: true });
      seen.push(pg.moveType);
      if (k < 3) {
        expect(engine.ball.ballMode).toBe('cross_whip');
        expect(engine.ball.crossFromHand).not.toBe(engine.ball.crossToHand);
      }
      for (let f = 0; f < 4; f++) engine.step(0.016, EMPTY_INPUT_3D);
    }
    expect(seen).toEqual(['crossover', 'between_legs', 'behind_back', 'in_and_out']);

    // 4. Anatomical Left/Right check facing hoop (-Z, bodyFacing = Math.PI)
    const joshRig = new PlayerRig3D(josh, '#0f766e', '#fdba74', true);
    const donnieRig = new PlayerRig3D(donnie, '#0f766e', '#fdba74', true);
    const st = engine.homeTeam[0];
    st.pos = { x: 25, y: 25 };
    st.bodyFacing = Math.PI;
    st.facing = Math.PI;
    st.moveType = 'idle';
    joshRig.update(st, true, true, false, false, 0.5, 0);
    donnieRig.update(st, true, true, false, false, 0.5, 0);
    // In 2k_low looking toward -Z hoop: screen LEFT is world X < 0, screen RIGHT is world X > 0
    expect(joshRig.getHandWorldPositions().dominant.x).toBeLessThan(0);
    expect(donnieRig.getHandWorldPositions().dominant.x).toBeGreaterThan(0);
    joshRig.dispose();
    donnieRig.dispose();
  });
});

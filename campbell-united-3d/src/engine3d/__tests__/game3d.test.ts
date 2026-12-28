import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { CAMPBELL_UNITED_BASE_ROSTER, OPPONENT_SQUADS } from '../roster';
import { BACKBOARD_Y, HOOP_X, HOOP_Y, RIM_Z, VerletNet3D, check3DShotBlock, stepBallPhysics3D } from '../physics3d';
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
    engine.skipCheckBall();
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
    engine.skipCheckBall();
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
      'check_hold', 'fouled_stumble', 'knockdown', 'foul_shove',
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
    engine.skipCheckBall();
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
    engine.skipCheckBall();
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

  it('triggers shot contests ONLY for proximate defenders and resets contest timer cleanly', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    engine.startPossession(true);
    engine.skipCheckBall();
    const pg = engine.homeTeam[0];
    pg.pos = { x: 25, y: 29 };
    pg.vel = { x: 0, y: 0 };
    // Put defender 0 close (4.2 ft toward rim); keep defenders 1..4 far away on wings/corners
    engine.awayTeam[0].pos = { x: 25, y: 24.8 };
    engine.awayTeam[1].pos = { x: 37, y: 20 };
    engine.awayTeam[2].pos = { x: 13, y: 20 };
    engine.awayTeam[3].pos = { x: 9, y: 10 };
    engine.awayTeam[4].pos = { x: 41, y: 10 };

    // Start and release a top-of-key jumper
    engine.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true, shootJustPressed: true });
    for (let i = 0; i < 12; i++) engine.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true });
    engine.step(0.016, { ...EMPTY_INPUT_3D, shootJustReleased: true });

    let maxContesters = 0;
    for (let i = 0; i < 20; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
      const contesters = engine.awayTeam.filter((d) => d.moveType === 'contest' || d.jumpZ > 0.05);
      maxContesters = Math.max(maxContesters, contesters.length);
      for (const farIdx of [1, 2, 3, 4]) {
        expect(engine.awayTeam[farIdx].jumpZ).toBe(0);
        expect(engine.awayTeam[farIdx].moveType).not.toBe('contest');
      }
    }
    expect(maxContesters).toBeLessThanOrEqual(1);

    // Confirm contesting defender resets cleanly back to idle within 0.7s
    for (let i = 0; i < 45; i++) engine.step(0.016, EMPTY_INPUT_3D);
    expect(engine.awayTeam[0].moveType).not.toBe('contest');
  });

  it('prevents standing/midrange hook-shot spam while keeping downhill driving layups', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const pg = engine.homeTeam[0];
    const classify = (x: number, y: number, vx: number, vy: number, sprint = false) => {
      pg.pos = { x, y };
      pg.vel = { x: vx, y: vy };
      return (engine as unknown as {
        classifyShotType: (p: typeof pg, v: { x: number; y: number }, s: boolean) => string;
      }).classifyShotType(pg, pg.vel, sprint);
    };

    // Stationary or lateral shots at 7.5 ft, 10.0 ft, and 13.5 ft must NOT become layup/floater
    expect(['jumpshot', 'pullup']).toContain(classify(25, HOOP_Y + 7.5, 0, 0));
    expect(['jumpshot', 'pullup']).toContain(classify(32.5, HOOP_Y, 0, 0));
    expect(['jumpshot', 'pullup']).toContain(classify(25, HOOP_Y + 10.0, 5.0, 0));
    expect(['jumpshot', 'pullup']).toContain(classify(25, HOOP_Y + 13.5, 0, -8.5));

    // Downhill sprint inside 9.0 ft becomes layup or dunk
    expect(['layup', 'dunk']).toContain(classify(27.5, HOOP_Y + 8.0, -3.0, -11.0, true));
  });

  it('preserves airborne forward glide on driving layup and evaluates one-foot scissor layup + one-hand contest poses', () => {
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const engine = new Game3DEngine({
      lineup: [josh, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 4)],
      venueTheme: 'campbell_park',
    });
    engine.skipCheckBall();
    const pg = engine.homeTeam[0];
    pg.pos = { x: 28.5, y: 12.5 };
    pg.vel = { x: -3.5, y: -12.0 };
    pg.facing = Math.atan2(HOOP_X - pg.pos.x, HOOP_Y - pg.pos.y);

    // Initiate & release a driving layup
    engine.step(0.016, { ...EMPTY_INPUT_3D, moveX: -0.3, moveY: -0.95, sprint: true, shootHeld: true, shootJustPressed: true });
    expect(pg.moveType).toBe('layup');
    for (let i = 0; i < 16; i++) engine.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true });
    engine.step(0.016, { ...EMPTY_INPUT_3D, shootJustReleased: true });

    const yAtRelease = pg.pos.y;
    for (let i = 0; i < 6; i++) engine.step(0.016, EMPTY_INPUT_3D);
    expect(pg.jumpZ).toBeGreaterThan(0);
    expect(pg.pos.y).toBeLessThan(yAtRelease - 0.5);

    // Pose check: one-foot scissor leg split & single-arm high extension on layup release
    pg.moveType = 'layup';
    pg.gatherProgress = 1.0;
    pg.followThroughTimer = 0.4;
    const layupPose = evaluateBasketballPose(pg, 1.0, false, false);
    const thighSplit = Math.abs(layupPose.euler[11][0] - layupPose.euler[14][0]);
    const armSplit = Math.abs(layupPose.euler[5][0] - layupPose.euler[8][0]);
    expect(thighSplit).toBeGreaterThan(1.4);
    expect(armSplit).toBeGreaterThan(1.0);

    // Pose check: contest raises ONLY dominant hand, keeping off-arm low
    pg.moveType = 'contest';
    pg.followThroughTimer = 0;
    const contestPose = evaluateBasketballPose(pg, 1.0, false, true);
    expect(Math.abs(contestPose.euler[5][0] - contestPose.euler[8][0])).toBeGreaterThan(1.5);
  });

  it('keeps driving layup arc below backboard top, stays in front of glass, and triggers gather-time contest', () => {
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const engine = new Game3DEngine({
      lineup: [josh, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 4)],
      venueTheme: 'campbell_park',
    });
    engine.setSeed(13379);
    engine.startPossession(true);
    engine.skipCheckBall();
    engine.suppressAutoFoulsForDrill();
    const pg = engine.homeTeam[0];
    pg.pos = { x: 28.5, y: 12.0 };
    pg.vel = { x: -3.0, y: -12.0 };
    pg.facing = Math.atan2(HOOP_X - pg.pos.x, HOOP_Y - pg.pos.y);

    // Place primary defender directly in front of the drive within contest proximity
    const def0 = engine.awayTeam[0];
    def0.pos = { x: 27.6, y: 8.6 };
    for (let i = 1; i < 5; i++) {
      engine.awayTeam[i].pos = { x: i % 2 === 0 ? 6 : 44, y: 24 };
    }

    // Gather for 18 ticks (~0.3s) and release
    engine.step(1 / 60, { ...EMPTY_INPUT_3D, moveX: -0.25, moveY: -0.95, sprint: true, shootHeld: true, shootJustPressed: true });
    expect(pg.moveType).toBe('layup');
    for (let i = 0; i < 18; i++) {
      engine.step(1 / 60, { ...EMPTY_INPUT_3D, shootHeld: true });
    }
    const zBeforeRelease = engine.ball.pos.z;
    const defContestedBeforeOrAtRelease = def0.moveType === 'contest' || def0.jumpZ > 0;
    engine.step(1 / 60, { ...EMPTY_INPUT_3D, shootJustReleased: true });
    expect(Math.abs(engine.ball.pos.z - zBeforeRelease)).toBeLessThan(0.8);

    let maxBallZ = engine.ball.pos.z;
    let minShooterY = pg.pos.y;
    let defContestedPromptly = defContestedBeforeOrAtRelease;
    for (let i = 0; i < 90; i++) {
      engine.step(1 / 60, EMPTY_INPUT_3D);
      if (engine.ball.pos.z > maxBallZ) maxBallZ = engine.ball.pos.z;
      if (pg.pos.y < minShooterY) minShooterY = pg.pos.y;
      if (i < 5 && (def0.moveType === 'contest' || def0.jumpZ > 0)) defContestedPromptly = true;
    }
    expect(maxBallZ).toBeLessThan(12.6);
    expect(minShooterY).toBeGreaterThanOrEqual(BACKBOARD_Y + 0.6);
    expect(defContestedPromptly).toBe(true);
  });

  it('requires real vertical leap, front alignment, and hand-height proximity for check3DShotBlock', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const def = engine.awayTeam[0];
    engine.ball.blockChecked = false;
    engine.ball.flightType = 'shot';
    engine.ball.shooterId = engine.homeTeam[0].id;
    engine.ball.pos = { x: HOOP_X, y: 12.0, z: 9.2 };
    engine.ball.vel = { x: 0, y: -8, z: 6 };

    // Wide defender (2.0 ft off) must NOT auto-block
    def.pos = { x: HOOP_X + 2.0, y: 11.1 };
    def.jumpZ = 1.6;
    expect(check3DShotBlock(engine.ball, [def], engine.homeTeam[0].id)).toBeNull();

    // Low defender (jumpZ=0.5) directly in front must NOT auto-block
    def.pos = { x: HOOP_X, y: 11.1 };
    def.jumpZ = 0.5;
    expect(check3DShotBlock(engine.ball, [def], engine.homeTeam[0].id)).toBeNull();

    // High-leaping front defender right at hand height MUST block
    def.pos = { x: HOOP_X, y: 11.1 };
    def.jumpZ = 1.6;
    expect(check3DShotBlock(engine.ball, [def], engine.homeTeam[0].id)).toBe(def);
  });

  it('runs continuous off-ball motion on both user and CPU offense with zero 1-frame teleports on PLAY/SCREEN', () => {
    const cuIds = ['cu_31_evan', 'cu_4_adam', 'cu_7_nick', 'cu_44_christian', 'cu_16_chris'];
    const lineup = cuIds.map((id) => CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id)!);
    const engine = new Game3DEngine({ lineup, venueTheme: 'campbell_park' });
    engine.setSeed(13379);

    // 1. User offense off-ball auto-motion (3.5s)
    engine.startPossession(true);
    engine.skipCheckBall();
    const startUser = engine.homeTeam.map((p) => ({ x: p.pos.x, y: p.pos.y }));
    let maxStep = 0;
    for (let f = 0; f < 210; f++) {
      const prev = engine.homeTeam.map((p) => ({ x: p.pos.x, y: p.pos.y }));
      const inp =
        f === 10
          ? { ...EMPTY_INPUT_3D, callPlayPressed: true }
          : f === 160
            ? { ...EMPTY_INPUT_3D, callScreenPressed: true }
            : EMPTY_INPUT_3D;
      engine.step(1 / 60, inp);
      for (let i = 0; i < 5; i++) {
        maxStep = Math.max(maxStep, Math.hypot(engine.homeTeam[i].pos.x - prev[i].x, engine.homeTeam[i].pos.y - prev[i].y));
      }
    }
    const movedUser = engine.homeTeam.slice(1).filter((p, idx) => Math.hypot(p.pos.x - startUser[idx + 1].x, p.pos.y - startUser[idx + 1].y) >= 5.5).length;
    expect(movedUser).toBeGreaterThanOrEqual(2);
    expect(maxStep).toBeLessThan(0.7);

    // 2. CPU offense off-ball auto-motion (3.5s)
    engine.startPossession(false);
    engine.skipCheckBall();
    const startCpu = engine.awayTeam.map((p) => ({ x: p.pos.x, y: p.pos.y }));
    for (let f = 0; f < 210; f++) {
      engine.step(1 / 60, EMPTY_INPUT_3D);
    }
    const movedCpu = engine.awayTeam.slice(1).filter((p, idx) => Math.hypot(p.pos.x - startCpu[idx + 1].x, p.pos.y - startCpu[idx + 1].y) >= 5.5).length;
    expect(movedCpu).toBeGreaterThanOrEqual(2);
  });

  it('transitions smoothly with zero teleport (<= 1.0 ft/frame) after both makes and rebounds (T-0110)', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      twoWayMode: true,
    });
    engine.setSeed(13379);

    // 1. Made basket transition (simulate clean downward drop through hoop plane)
    engine.startPossession(true);
    engine.homeTeam[3].pos = { x: HOOP_X + 3, y: 7.5 };
    engine.ball.holderId = null;
    engine.ball.inFlight = true;
    engine.ball.flightType = 'shot';
    engine.ball.shotPoints = 1;
    engine.ball.shotResolved = false;
    engine.ball.hasPassedRimPlane = false;
    engine.ball.pos = { x: HOOP_X, y: HOOP_Y, z: 10.6 };
    engine.ball.prevZ = 10.6;
    engine.ball.vel = { x: 0, y: 0, z: -12 };

    let sawReset = false;
    let maxStepMake = 0;
    for (let f = 0; f < 180; f++) {
      const prev = engine.getAllPlayers().map((p) => ({ x: p.pos.x, y: p.pos.y }));
      engine.step(1 / 60, EMPTY_INPUT_3D);
      const after = engine.getAllPlayers();
      for (let i = 0; i < after.length; i++) {
        maxStepMake = Math.max(maxStepMake, Math.hypot(after[i].pos.x - prev[i].x, after[i].pos.y - prev[i].y));
      }
      if (engine.phase === 'resetting') sawReset = true;
      if (sawReset && engine.phase === 'user_defense') break;
    }
    expect(sawReset).toBe(true);
    expect(engine.phase).toBe('user_defense');
    expect(engine.offenseScore).toBe(1);
    expect(maxStepMake).toBeLessThanOrEqual(1.0);

    // 2. Defensive rebound transition
    engine.startPossession(false);
    engine.phase = 'loose_rebound';
    engine.ball.holderId = null;
    engine.ball.inFlight = true;
    engine.ball.flightType = 'rebound';
    engine.ball.pos = { x: engine.homeTeam[4].pos.x, y: engine.homeTeam[4].pos.y, z: 6.0 };
    engine.ball.vel = { x: 0, y: 0, z: -2.0 };
    let sawRebReset = false;
    let maxStepReb = 0;
    for (let f = 0; f < 180; f++) {
      const prev = engine.getAllPlayers().map((p) => ({ x: p.pos.x, y: p.pos.y }));
      engine.step(1 / 60, EMPTY_INPUT_3D);
      const after = engine.getAllPlayers();
      for (let i = 0; i < after.length; i++) {
        maxStepReb = Math.max(maxStepReb, Math.hypot(after[i].pos.x - prev[i].x, after[i].pos.y - prev[i].y));
      }
      const curPhase = engine.phase as string;
      if (curPhase === 'resetting') sawRebReset = true;
      if (sawRebReset && curPhase === 'user_offense') break;
    }
    expect(sawRebReset).toBe(true);
    expect(engine.phase).toBe('user_offense');
    expect(maxStepReb).toBeLessThanOrEqual(1.0);
  });
});

describe('T-0203: Check-up & pass-in, Kevin & Omar knockdowns, vocal oof/ah fouls, and nameplate pop', () => {
  it('enforces pickup check-up and pass-in before allowing dribble or shot', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      twoWayMode: true,
    });
    expect(engine.checkState).toBe('defender_check');
    expect(engine.ball.holderId).toBe(engine.awayTeam[0].id);
    expect(engine.shotClock).toBe(24);

    // Step until defender checks toss to PG
    for (let f = 0; f < 45 && engine.checkState === 'defender_check'; f++) {
      engine.step(1 / 60, EMPTY_INPUT_3D);
    }
    expect(engine.checkState).toBe('await_pass_in');
    expect(engine.ball.holderId).toBe(engine.homeTeam[0].id);
    expect(engine.ball.ballMode).toBe('gather_pocket');

    const startX = engine.homeTeam[0].pos.x;
    const startY = engine.homeTeam[0].pos.y;
    const startDribPhase = engine.homeTeam[0].dribblePhase;

    // Attempting to dribble or shoot during check must be blocked with shot clock paused at 24
    for (let f = 0; f < 18; f++) {
      engine.step(1 / 60, {
        ...EMPTY_INPUT_3D,
        moveY: -1.0,
        sprint: true,
        shootHeld: true,
        shootJustPressed: f === 0,
      });
    }
    expect(engine.checkState).toBe('await_pass_in');
    expect(engine.shotMeter.active).toBe(false);
    expect(engine.shotClock).toBe(24);
    expect(Math.hypot(engine.homeTeam[0].pos.x - startX, engine.homeTeam[0].pos.y - startY)).toBeLessThan(0.3);
    expect(engine.homeTeam[0].dribblePhase).toBe(startDribPhase);

    // Passing in unlocks live play!
    engine.step(1 / 60, { ...EMPTY_INPUT_3D, passPressed: true });
    expect(engine.checkState).toBe('none');
    expect(engine.ball.flightType).toBe('pass');
  });

  it('knocks players flat onto their back when fouled by Kevin or Omar, and plays vocal oof/ah stumble on regular fouls', () => {
    const kevin = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_18_kevin')!;
    const omar = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_28_omar')!;
    const donnie = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_5_donnie')!;
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;

    expect(kevin.biometrics.buildType).toBe('power');
    expect(omar.biometrics.buildType).toBe('power');
    expect(kevin.quirk?.knockdownFouls).toBe(true);
    expect(omar.quirk?.knockdownFouls).toBe(true);

    const engine = new Game3DEngine({
      lineup: [josh, donnie, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 3)],
      venueTheme: 'campbell_park',
    });
    engine.skipCheckBall();
    const victim = engine.homeTeam[0];

    // Kevin knockdown
    engine.awayTeam[0].roster = { ...kevin, id: 'opp_test_kevin' };
    engine.commitFoul(engine.awayTeam[0], victim);
    expect(victim.moveType).toBe('knockdown');
    expect(engine.totalFouls).toBe(1);
    let sounds = engine.drainSounds().map((s) => s.type);
    expect(sounds).toContain('whistle');
    expect(sounds).toContain('foul_knockdown');

    // Verify mid-fall pose drops hips to court & pitches torso backward onto back
    victim.moveDuration = 1.35;
    victim.moveTimer = 1.35 * 0.5;
    const fallPose = evaluateBasketballPose(victim, 1.0, false, false);
    expect(fallPose.hipsOffset[1]).toBeLessThan(-2.0);
    expect(fallPose.euler[0][0]).toBeLessThan(-1.1);

    // Omar knockdown
    engine.awayTeam[1].roster = { ...omar, id: 'opp_test_omar' };
    engine.commitFoul(engine.awayTeam[1], victim);
    expect(victim.moveType).toBe('knockdown');
    sounds = engine.drainSounds().map((s) => s.type);
    expect(sounds).toContain('whistle');
    expect(sounds).toContain('foul_knockdown');
    expect(engine.activeCallout?.text).toContain('OMAR');

    // Regular non-enforcer foul -> stumble + vocal oof/ah
    engine.awayTeam[2].roster = { ...donnie, id: 'opp_test_donnie' };
    engine.commitFoul(engine.awayTeam[2], victim);
    expect(victim.moveType).toBe('fouled_stumble');
    sounds = engine.drainSounds().map((s) => s.type);
    expect(sounds).toContain('whistle');
    expect(sounds.some((t) => t === 'vocal_oof' || t === 'vocal_ah')).toBe(true);
  });

  it('scales ball-handler nameplate larger than compact off-ball nameplates', () => {
    const fakeCtx = {
      clearRect: () => {},
      fillRect: () => {},
      strokeRect: () => {},
      strokeText: () => {},
      measureText: () => ({ width: 100 }),
      beginPath: () => {},
      closePath: () => {},
      roundRect: () => {},
      fill: () => {},
      stroke: () => {},
      arc: () => {},
      moveTo: () => {},
      lineTo: () => {},
      fillText: () => {},
      createRadialGradient: () => ({ addColorStop: () => {} }),
      createLinearGradient: () => ({ addColorStop: () => {} }),
      font: '',
      fillStyle: '',
      strokeStyle: '',
      lineWidth: 1,
      globalAlpha: 1,
      textAlign: 'center',
      textBaseline: 'middle',
    };
    const origDoc = (globalThis as { document?: unknown }).document;
    (globalThis as { document?: unknown }).document = {
      createElement: () => ({
        width: 256,
        height: 56,
        getContext: () => fakeCtx,
      }),
    };
    try {
      const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
      const engine = new Game3DEngine({ lineup: [josh, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 4)] });
      const rig = new PlayerRig3D(josh, '#f8fafc', '#0d9488', true);
      expect(rig.nameSprite).not.toBeNull();

      rig.update(engine.homeTeam[0], false, false, false, true, 0.016, 0.5);
      expect(rig.nameSprite!.scale.x).toBeCloseTo(3.25, 2);

      rig.update(engine.homeTeam[0], true, true, false, true, 0.016, 0.5);
      expect(rig.nameSprite!.scale.x).toBeGreaterThan(3.9);
      rig.dispose();
    } finally {
      (globalThis as { document?: unknown }).document = origDoc;
    }
  });

  it('keeps user shooter facing the hoop through release and follow-through even with stick held away (miss & make)', () => {
    const wrapAngle = (a: number) => {
      let d = a;
      while (d > Math.PI) d -= Math.PI * 2;
      while (d < -Math.PI) d += Math.PI * 2;
      return d;
    };

    // Case 1: Green make transitioning into 'resetting' while followThroughTimer > 0
    const engineMake = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    engineMake.setSeed(42);
    engineMake.startPossession(true);
    engineMake.skipCheckBall();
    engineMake.suppressAutoFoulsForDrill();
    const pgMake = engineMake.homeTeam[0];
    pgMake.pos = { x: 14, y: 19 }; // left wing inside DEFENSE_HOME_SPOTS depth
    pgMake.vel = { x: 0, y: 0 };
    engineMake.awayTeam[0].pos = { x: 40, y: 10 }; // open look

    // Sprint laterally right along the wing, then pull up
    for (let i = 0; i < 12; i++) {
      engineMake.step(0.016, { ...EMPTY_INPUT_3D, moveX: 1, moveY: 0, sprint: true });
    }
    engineMake.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true, shootJustPressed: true });
    for (let i = 0; i < 60 && engineMake.shotMeter.progress < engineMake.shotMeter.greenCenter; i++) {
      engineMake.step(0.016, { ...EMPTY_INPUT_3D, shootHeld: true });
    }
    engineMake.step(0.016, { ...EMPTY_INPUT_3D, shootJustReleased: true });
    expect(engineMake.shotMeter.releaseQuality).toBe('green');

    let maxBodyErrMake = 0;
    let maxFaceErrMake = 0;
    for (let i = 0; i < 150; i++) {
      engineMake.step(0.016, { ...EMPTY_INPUT_3D, moveX: 1, moveY: 1, sprint: true });
      if (pgMake.followThroughTimer > 0) {
        const rimYaw = Math.atan2(HOOP_X - pgMake.pos.x, HOOP_Y - pgMake.pos.y);
        maxBodyErrMake = Math.max(maxBodyErrMake, Math.abs(wrapAngle(pgMake.bodyFacing - rimYaw)));
        maxFaceErrMake = Math.max(maxFaceErrMake, Math.abs(wrapAngle(pgMake.facing - rimYaw)));
      }
    }
    expect(maxBodyErrMake).toBeLessThan(0.2);
    expect(maxFaceErrMake).toBeLessThan(0.1);
    expect(engineMake.offenseScore).toBeGreaterThan(0);

    // Case 1b: Reset transition overlaps followThroughTimer > 0 (e.g. dunk/layup inside DEFENSE_HOME_SPOTS depth)
    const engineReset = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      rulesMode: 'majestic_2_3',
    });
    engineReset.setSeed(13);
    engineReset.startPossession(true);
    engineReset.skipCheckBall();
    engineReset.suppressAutoFoulsForDrill();
    const pgReset = engineReset.homeTeam[0];
    pgReset.pos = { x: 25, y: 10.5 };
    pgReset.vel = { x: 0, y: -6.0 };
    const evReset = engineReset.evaluateShot(pgReset, engineReset.awayTeam);
    (
      engineReset as unknown as {
        launchShot: (
          s: typeof pgReset,
          q: 'green' | 'good' | 'early' | 'late' | 'ai',
          e: typeof evReset,
          t?: 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk'
        ) => void;
      }
    ).launchShot(pgReset, 'ai', evReset, 'dunk');
    let sawFollowThroughInReset = false;
    let maxBodyErrReset = 0;
    let maxFaceErrReset = 0;
    for (let i = 0; i < 60; i++) {
      engineReset.step(0.016, { ...EMPTY_INPUT_3D, moveX: 1, moveY: 1, sprint: true });
      if (pgReset.followThroughTimer > 0 && engineReset.phase === 'resetting') {
        sawFollowThroughInReset = true;
        const rimYaw = Math.atan2(HOOP_X - pgReset.pos.x, HOOP_Y - pgReset.pos.y);
        maxBodyErrReset = Math.max(maxBodyErrReset, Math.abs(wrapAngle(pgReset.bodyFacing - rimYaw)));
        maxFaceErrReset = Math.max(maxFaceErrReset, Math.abs(wrapAngle(pgReset.facing - rimYaw)));
      }
    }
    expect(sawFollowThroughInReset).toBe(true);
    expect(maxBodyErrReset).toBeLessThan(0.2);
    expect(maxFaceErrReset).toBeLessThan(0.1);

    // Case 2: Miss entering 'loose_rebound' while stick is held laterally/backward
    const engineMiss = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    engineMiss.setSeed(7);
    engineMiss.startPossession(true);
    engineMiss.skipCheckBall();
    engineMiss.suppressAutoFoulsForDrill();
    const pgMiss = engineMiss.homeTeam[0];
    pgMiss.pos = { x: 35, y: 20 };
    pgMiss.vel = { x: 9.0, y: 0 };
    pgMiss.bodyFacing = Math.PI / 2;
    const evMiss = { ...engineMiss.evaluateShot(pgMiss, engineMiss.awayTeam), makeProb: 0.0 };
    (
      engineMiss as unknown as {
        launchShot: (
          s: typeof pgMiss,
          q: 'green' | 'good' | 'early' | 'late' | 'ai',
          e: typeof evMiss,
          t?: 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk'
        ) => void;
      }
    ).launchShot(pgMiss, 'early', evMiss, 'pullup');
    const rimMissAtRelease = Math.atan2(HOOP_X - pgMiss.pos.x, HOOP_Y - pgMiss.pos.y);
    expect(Math.abs(wrapAngle(pgMiss.bodyFacing - rimMissAtRelease))).toBeLessThan(0.05);

    let maxBodyErrMiss = 0;
    let maxFaceErrMiss = 0;
    for (let i = 0; i < 60; i++) {
      engineMiss.step(0.016, { ...EMPTY_INPUT_3D, moveX: 1, moveY: 1, sprint: true });
      if (pgMiss.followThroughTimer > 0) {
        const rimYaw = Math.atan2(HOOP_X - pgMiss.pos.x, HOOP_Y - pgMiss.pos.y);
        maxBodyErrMiss = Math.max(maxBodyErrMiss, Math.abs(wrapAngle(pgMiss.bodyFacing - rimYaw)));
        maxFaceErrMiss = Math.max(maxFaceErrMiss, Math.abs(wrapAngle(pgMiss.facing - rimYaw)));
      }
    }
    expect(maxBodyErrMiss).toBeLessThan(0.2);
    expect(maxFaceErrMiss).toBeLessThan(0.1);

    // Also verify stepLooseRebound specifically locks facing while followThroughTimer > 0
    for (let i = 0; i < 90 && engineMiss.phase !== 'loose_rebound'; i++) {
      engineMiss.step(0.016, EMPTY_INPUT_3D);
    }
    expect(engineMiss.phase).toBe('loose_rebound');
    pgMiss.followThroughTimer = 0.4;
    let maxBodyErrLoose = 0;
    let maxFaceErrLoose = 0;
    for (let i = 0; i < 15 && engineMiss.phase === 'loose_rebound'; i++) {
      const lockedBeforeStep = pgMiss.followThroughTimer > 0.25;
      engineMiss.step(0.016, { ...EMPTY_INPUT_3D, moveX: 1, moveY: 1, sprint: true });
      if (lockedBeforeStep && pgMiss.followThroughTimer > 0.25) {
        const rimYaw = Math.atan2(HOOP_X - pgMiss.pos.x, HOOP_Y - pgMiss.pos.y);
        maxBodyErrLoose = Math.max(maxBodyErrLoose, Math.abs(wrapAngle(pgMiss.bodyFacing - rimYaw)));
        maxFaceErrLoose = Math.max(maxFaceErrLoose, Math.abs(wrapAngle(pgMiss.facing - rimYaw)));
      }
    }
    expect(maxBodyErrLoose).toBeLessThan(0.2);
    expect(maxFaceErrLoose).toBeLessThan(0.1);
  });

  it('squares CPU shooter immediately on lateral pull-up via real AI path with zero double-integration', () => {
    const wrapAngle = (a: number) => {
      let d = a;
      while (d > Math.PI) d -= Math.PI * 2;
      while (d < -Math.PI) d += Math.PI * 2;
      return d;
    };

    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      twoWayMode: true,
    });
    engine.setSeed(19);
    engine.startPossession(false);
    engine.skipCheckBall();
    engine.suppressAutoFoulsForDrill();

    // Use off[1] (!== off[0]) to explicitly guard against stepOffBallOffense + stepUserDefense double-integration!
    const cpuShooter = engine.awayTeam[1];
    engine.ball.holderId = cpuShooter.id;
    cpuShooter.pos = { x: 18, y: 20 };
    cpuShooter.vel = { x: 8.5, y: 0 };
    cpuShooter.bodyFacing = Math.PI / 2;
    for (const d of engine.homeTeam) d.pos = { x: 45, y: 38 };
    const eInternal = engine as unknown as {
      aiDecisionTimer: number;
      aiShotDelay: number;
      passCountThisPossession: number;
    };
    eInternal.aiDecisionTimer = 0;
    eInternal.aiShotDelay = 0;
    eInternal.passCountThisPossession = 4;

    engine.step(0.016, EMPTY_INPUT_3D);
    expect(engine.ball.flightType).toBe('shot');
    expect(engine.ball.shooterId).toBe(cpuShooter.id);

    const rimAtRelease = Math.atan2(HOOP_X - cpuShooter.pos.x, HOOP_Y - cpuShooter.pos.y);
    expect(Math.abs(wrapAngle(cpuShooter.bodyFacing - rimAtRelease))).toBeLessThan(0.1);
    expect(Math.abs(wrapAngle(cpuShooter.facing - rimAtRelease))).toBeLessThan(0.1);

    let maxErr = 0;
    let maxStepFt = 0;
    for (let i = 0; i < 45; i++) {
      const prevX = cpuShooter.pos.x;
      const prevY = cpuShooter.pos.y;
      engine.step(0.016, EMPTY_INPUT_3D);
      const stepDist = Math.hypot(cpuShooter.pos.x - prevX, cpuShooter.pos.y - prevY);
      if (stepDist > maxStepFt) maxStepFt = stepDist;
      if (engine.ball.flightType === 'shot' || cpuShooter.followThroughTimer > 0) {
        const rimYaw = Math.atan2(HOOP_X - cpuShooter.pos.x, HOOP_Y - cpuShooter.pos.y);
        maxErr = Math.max(
          maxErr,
          Math.abs(wrapAngle(cpuShooter.bodyFacing - rimYaw)),
          Math.abs(wrapAngle(cpuShooter.facing - rimYaw))
        );
      }
    }
    expect(maxErr).toBeLessThan(0.1);
    expect(maxStepFt).toBeLessThanOrEqual(0.25);
  });

  it('downgrades instant CPU dunk from 6.7 ft to layup (no 5+ ft ball teleport) while close dunks score cleanly', () => {
    const cpuEngine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      twoWayMode: true,
    });
    cpuEngine.setSeed(23);
    cpuEngine.startPossession(false);
    cpuEngine.skipCheckBall();
    cpuEngine.suppressAutoFoulsForDrill();

    const cpuDriver = cpuEngine.awayTeam[1];
    cpuDriver.roster = {
      ...cpuDriver.roster,
      biometrics: { ...cpuDriver.roster.biometrics, heightInches: 78 },
      attributes: { ...cpuDriver.roster.attributes, driveFinish: 92 },
    };
    cpuEngine.ball.holderId = cpuDriver.id;
    cpuDriver.pos = { x: 29.0, y: 10.6 }; // ~6.7 ft from rim
    cpuDriver.vel = { x: -4.0, y: -9.5 };
    for (const d of cpuEngine.homeTeam) d.pos = { x: 4, y: 38 };
    const ceInternal = cpuEngine as unknown as {
      aiDecisionTimer: number;
      aiShotDelay: number;
      passCountThisPossession: number;
    };
    ceInternal.aiDecisionTimer = 0;
    ceInternal.aiShotDelay = 0;
    ceInternal.passCountThisPossession = 4;

    cpuEngine.step(0.016, EMPTY_INPUT_3D);
    expect(cpuEngine.ball.flightType).toBe('shot');
    expect(cpuDriver.moveType).toBe('layup');
    const ballGapFt = Math.hypot(cpuEngine.ball.pos.x - cpuDriver.pos.x, cpuEngine.ball.pos.y - cpuDriver.pos.y);
    expect(ballGapFt).toBeLessThan(1.6);

    // Close dunk (<= 3.2 ft) still slams cleanly through inner rim without clanking
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
      rulesMode: 'majestic_2_3',
    });
    engine.setSeed(11);
    engine.startPossession(true);
    engine.skipCheckBall();
    engine.suppressAutoFoulsForDrill();

    const dunker = engine.homeTeam[0];
    dunker.pos = { x: 26.5, y: 7.6 }; // ~2.8 ft from rim (25, 5.25)
    dunker.vel = { x: -2.0, y: -4.0 };
    const ev = engine.evaluateShot(dunker, engine.awayTeam);
    (
      engine as unknown as {
        launchShot: (
          s: typeof dunker,
          q: 'green' | 'good' | 'early' | 'late' | 'ai',
          e: typeof ev,
          t?: 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk'
        ) => void;
      }
    ).launchShot(dunker, 'ai', ev, 'dunk');

    let everHitRim = false;
    for (let i = 0; i < 35; i++) {
      engine.step(0.016, EMPTY_INPUT_3D);
      if (engine.ball.hasHitRim) everHitRim = true;
    }
    expect(everHitRim).toBe(false);
    expect(engine.offenseScore).toBeGreaterThan(0);
  });
});

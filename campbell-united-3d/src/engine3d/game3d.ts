import {
  BACKBOARD_Y,
  BALL_RADIUS_FT,
  COURT_LENGTH,
  COURT_WIDTH,
  DEEP_THREE_THRESHOLD,
  GRAVITY_FT_S2,
  HOOP_X,
  HOOP_Y,
  LOGO_THREE_THRESHOLD,
  RIM_Z,
  VerletNet3D,
  check3DShotBlock,
  clamp,
  dist2D,
  getStandingReachFt,
  isThreePointer,
  solveBallisticShot,
  stepBallPhysics3D,
} from './physics3d';
import { OPPONENT_SQUADS, computePlayerOvr, getPlayerQuirk, isKnockdownEnforcer } from './roster';
import { advanceStrideByDistance, stepPlayerVelocity } from './locomotion';
import { computeAvoidanceSteer, resolvePlayerCollisions } from './collision';
import type {
  Ball3DState,
  Callout3D,
  CheckBallState,
  CourtPlayer3D,
  DefenseScheme,
  GameTelemetry3D,
  HumanInput3D,
  PlayerMatchStat,
  PossessionPhase,
  RosterPlayer,
  RulesMode,
  ShotMeter3D,
  SoundEvent3D,
  VenueTheme,
  Vec2,
} from './types';

export const EMPTY_INPUT_3D: HumanInput3D = {
  moveX: 0,
  moveY: 0,
  sprint: false,
  shootHeld: false,
  shootJustPressed: false,
  shootJustReleased: false,
  hesiPressed: false,
  crossoverPressed: false,
  stepbackPressed: false,
  passPressed: false,
  iconPassSlot: null,
  callScreenPressed: false,
  callPlayPressed: false,
  blockPressed: false,
  stealPressed: false,
  switchDefPressed: false,
  reboundPressed: false,
};

const OFFENSE_SPOTS: Vec2[] = [
  { x: 25.0, y: 29.8 }, // PG top deep
  { x: 40.5, y: 23.0 }, // SG right wing
  { x: 9.5, y: 23.0 },  // SF left wing
  { x: 4.5, y: 7.5 },   // PF left corner
  { x: 44.5, y: 7.5 },  // C right corner
];

const DEFENSE_HOME_SPOTS: Vec2[] = [
  { x: 25.0, y: 23.5 },
  { x: 36.5, y: 19.0 },
  { x: 13.5, y: 19.0 },
  { x: 9.5, y: 9.5 },
  { x: 40.5, y: 9.5 },
];

export interface ShotEval3D {
  distanceFt: number;
  isThree: boolean;
  isDeepThree: boolean;
  isLogoThree: boolean;
  contestPct: number;
  makeProb: number;
  greenWidth: number;
  grade: 'A+' | 'A' | 'B' | 'C' | 'D' | 'F';
}

export class Game3DEngine {
  venueTheme: VenueTheme;
  rulesMode: RulesMode;
  defenseScheme: DefenseScheme;
  twoWayMode = true;

  homeTeam: CourtPlayer3D[] = [];
  awayTeam: CourtPlayer3D[] = [];
  ball: Ball3DState;
  net: VerletNet3D = new VerletNet3D();
  shotMeter: ShotMeter3D;

  phase: PossessionPhase = 'user_offense';
  userHasBallTeam = true; // true = home (user) is on offense, false = away is on offense
  controlledPlayerId: string | null = null;

  offenseScore = 0; // Home / User team
  defenseScore = 0; // Away / CPU team
  shotClock = 24;
  possession = 1;
  simTime = 0;
  resetTimer = 0;
  aiShotDelay = 0;
  rimShakeTimer = 0;
  defensiveBlocks = 0;
  defensiveSteals = 0;
  totalRebounds = 0;
  totalFouls = 0;
  checkState: CheckBallState = 'none';
  requireCheckUp = true;
  targetScore = 11;
  winByTwo = true;
  winnerSide: 'home' | 'away' | null = null;
  walkOffText = '';
  homeTeamName = 'Campbell Park Crew';
  lastOutcome = 'Campbell Park Run to 11 — Check Up!';
  activeCallout: Callout3D | null = null;

  private statsMap = new Map<string, PlayerMatchStat>();
  private lastPasserId: string | null = null;
  private assistTimer = 0;
  private aiDecisionTimer = 1.1;
  private passCountThisPossession = 0;
  private announcedGamePoint = false;
  private activeShotType: 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk' = 'jumpshot';
  private activeShotMoveDir = 1;
  private lastCrossTriggerAt = -10;
  private crossComboCount = 0;
  private prevMoveDir: Vec2 = { x: 0, y: 0 };
  private wasSprinting = false;
  private autoMoveCooldown = 0;
  private aiMoveTimer = 1.4;
  private shotGlideTarget: Vec2 | null = null;
  private euroBonusActive = false;

  private soundQueue: SoundEvent3D[] = [];
  private nextCalloutId = 1;
  private rngState = 13379;
  private shooterAtRelease: CourtPlayer3D | null = null;
  private shotSeq = 0;
  private currentShotId = 0;
  private shotReleasedAt = -10;
  private loosePickupCooldown = 0;
  private contestedShotMap = new Map<string, number>();
  private offBallAction: {
    type: 'none' | 'post_away' | 'backdoor_45' | 'pindown_flare' | 'ball_screen';
    elapsed: number;
    duration: number;
    ballSide: 1 | -1;
    cutterId: string | null;
    screenerId: string | null;
    announcedOpen: boolean;
  } = {
    type: 'none',
    elapsed: 0,
    duration: 0,
    ballSide: 1,
    cutterId: null,
    screenerId: null,
    announcedOpen: false,
  };
  private offBallCooldown = 0.95;
  private offBallCycleIdx = 0;
  private playTargetId: string | null = null;
  private postSealGraceMap = new Map<string, number>();
  private pendingHomeHasBall = true;
  private transitionElapsed = 0;
  private checkTimer = 0;
  private isCheckTossInFlight = false;
  private checkPromptCooldown = 0;
  private foulCooldown = 0;
  private aiFoulCheckTimer = 0.55;
  private foulReactionTimer = 0;
  private pendingResetAfterFoul: { homeHasBall: boolean; duration: number } | null = null;
  private autoFoulsSuppressed = false;
  private lastShotShooterId: string | null = null;
  private lastShotWasDeep = false;

  constructor(opts: {
    lineup: RosterPlayer[];
    defenseScheme?: DefenseScheme;
    venueTheme?: VenueTheme;
    rulesMode?: RulesMode;
    twoWayMode?: boolean;
    targetScore?: number;
    homeTeamName?: string;
    requireCheckUp?: boolean;
  }) {
    this.venueTheme = opts.venueTheme ?? 'campbell_park';
    this.rulesMode = opts.rulesMode ?? 'park_1_2';
    this.defenseScheme = opts.defenseScheme ?? 'park_ogs';
    this.twoWayMode = opts.twoWayMode ?? true;
    this.targetScore = opts.targetScore ?? 11;
    this.homeTeamName = opts.homeTeamName ?? 'Campbell Park Crew';
    this.requireCheckUp = opts.requireCheckUp ?? true;

    this.ball = this.createEmptyBall();
    this.shotMeter = this.createEmptyMeter();

    this.homeTeam = this.buildTeam(opts.lineup, 'offense', 'home');
    this.awayTeam = this.buildTeam(
      OPPONENT_SQUADS[this.defenseScheme].players,
      'defense',
      'away'
    );
    this.initStats();
    this.startPossession(true);
  }

  private initStats(): void {
    this.statsMap.clear();
    for (const p of this.homeTeam) {
      this.statsMap.set(p.id, {
        playerId: p.id,
        shortName: p.roster.shortName,
        jersey: p.roster.jersey,
        team: 'home',
        pts: 0,
        fgm: 0,
        fga: 0,
        deepFgm: 0,
        deepFga: 0,
        ast: 0,
        reb: 0,
        stl: 0,
        blk: 0,
        pf: 0,
      });
    }
    for (const p of this.awayTeam) {
      this.statsMap.set(p.id, {
        playerId: p.id,
        shortName: p.roster.shortName,
        jersey: p.roster.jersey,
        team: 'away',
        pts: 0,
        fgm: 0,
        fga: 0,
        deepFgm: 0,
        deepFga: 0,
        ast: 0,
        reb: 0,
        stl: 0,
        blk: 0,
        pf: 0,
      });
    }
  }

  private ensureStat(p: CourtPlayer3D | null | undefined): PlayerMatchStat | null {
    if (!p) return null;
    let st = this.statsMap.get(p.id);
    if (!st) {
      st = {
        playerId: p.id,
        shortName: p.roster.shortName,
        jersey: p.roster.jersey,
        team: p.id.startsWith('home_') ? 'home' : 'away',
        pts: 0,
        fgm: 0,
        fga: 0,
        deepFgm: 0,
        deepFga: 0,
        ast: 0,
        reb: 0,
        stl: 0,
        blk: 0,
        pf: 0,
      };
      this.statsMap.set(p.id, st);
    }
    return st;
  }

  private rand(): number {
    this.rngState = (this.rngState * 1664525 + 1013904223) >>> 0;
    return this.rngState / 4294967296;
  }

  /** Reseeds the deterministic RNG (used by QA scenarios and seeded tests). */
  setSeed(seed: number): void {
    this.rngState = (seed >>> 0) || 13379;
  }

  private createEmptyBall(): Ball3DState {
    return {
      holderId: null,
      pos: { x: HOOP_X, y: 29.8, z: 3.5 },
      vel: { x: 0, y: 0, z: 0 },
      spin: { x: 0, y: 0, z: 0 },
      inFlight: false,
      flightType: 'none',
      shooterId: null,
      passerId: null,
      targetId: null,
      passStartPos: { x: 25, y: 29.8, z: 3.5 },
      passTargetPos: { x: 25, y: 29.8, z: 3.5 },
      passTime: 0,
      passDuration: 0.35,
      shotDistanceFt: 24,
      shotPoints: 3,
      shotIsDeepThree: false,
      shotContestPct: 0,
      shotReleaseQuality: 'ai',
      shotResolved: false,
      hasHitRim: false,
      hasPassedRimPlane: false,
      prevZ: 3.5,
      lastRimBounceAt: -10,
      blockChecked: false,
      ballMode: 'dribble',
      crossProgress: 0,
      crossFromHand: 'R',
      crossToHand: 'L',
    };
  }

  private createEmptyMeter(): ShotMeter3D {
    return {
      active: false,
      progress: 0,
      speed: 1.25,
      greenCenter: 0.78,
      greenWidth: 0.14,
      releaseQuality: 'none',
      feedbackText: '',
      feedbackTimer: 0,
      distanceFt: 24,
      isDeepThree: false,
      isLogoThree: false,
      estimatedMakePct: 45,
    };
  }

  private buildTeam(
    players: RosterPlayer[],
    teamSide: 'offense' | 'defense',
    prefix: string
  ): CourtPlayer3D[] {
    return players.slice(0, 5).map((r, i) => ({
      id: `${prefix}_${i}_${r.id}`,
      slotIndex: i,
      team: teamSide,
      roster: r,
      pos: { ...OFFENSE_SPOTS[i] },
      vel: { x: 0, y: 0 },
      facing: 0,
      bodyFacing: 0,
      leanAngle: 0,
      stamina: 100,
      rhythmCombo: 0,
      rhythmTimer: 0,
      moveTimer: 0,
      moveDuration: 0,
      moveDir: 1,
      moveBurstVel: { x: 0, y: 0 },
      moveType: 'idle',
      gatherProgress: 0,
      followThroughTimer: 0,
      frozenTimer: 0,
      catchAndShootTimer: 0,
      jumpZ: 0,
      jumpVel: 0,
      stridePhase: 0,
      dribblePhase: i * 0.7,
      sizeupPhase: i * 1.1,
      activeDribbleHand: r.biometrics.dominantHand === 'L' ? 'L' : 'R',
      prevDribbleHand: r.biometrics.dominantHand === 'L' ? 'L' : 'R',
      screenActive: false,
      assignmentIdx: i,
      hotStreak: 0,
      stealCooldown: 0,
      plantTimer: 0,
    }));
  }

  setLineup(lineup: RosterPlayer[]): void {
    const prevHome = this.homeTeam;
    this.homeTeam = lineup.slice(0, 5).map((r, i) => {
      const existing = prevHome[i];
      if (!existing) {
        return this.buildTeam([r], 'offense', 'home')[0];
      }
      return {
        ...existing,
        id: `home_${i}_${r.id}`,
        roster: r,
        activeDribbleHand: r.biometrics.dominantHand === 'L' ? 'L' : 'R',
        prevDribbleHand: r.biometrics.dominantHand === 'L' ? 'L' : 'R',
      };
    });
    if (this.ball.holderId?.startsWith('home_')) {
      const idx = prevHome.findIndex((p) => p.id === this.ball.holderId);
      if (idx >= 0) this.ball.holderId = this.homeTeam[idx].id;
    }
    if (this.controlledPlayerId?.startsWith('home_')) {
      const idx = prevHome.findIndex((p) => p.id === this.controlledPlayerId);
      if (idx >= 0) this.controlledPlayerId = this.homeTeam[idx].id;
    }
    this.initStats();
  }

  setDefenseScheme(scheme: DefenseScheme): void {
    if (this.defenseScheme === scheme) return;
    this.defenseScheme = scheme;
    this.awayTeam = this.buildTeam(OPPONENT_SQUADS[scheme].players, 'defense', 'away');
    this.resetScore();
  }

  resetScore(): void {
    this.offenseScore = 0;
    this.defenseScore = 0;
    this.possession = 1;
    this.defensiveBlocks = 0;
    this.defensiveSteals = 0;
    this.totalRebounds = 0;
    this.totalFouls = 0;
    this.foulCooldown = 0;
    this.foulReactionTimer = 0;
    this.pendingResetAfterFoul = null;
    this.autoFoulsSuppressed = false;
    this.winnerSide = null;
    this.walkOffText = '';
    this.announcedGamePoint = false;
    this.lastOutcome =
      this.targetScore > 0
        ? `Game to ${this.targetScore} (${this.rulesMode === 'park_1_2' ? '1s & 2s' : '2s & 3s'}) — Check Up!`
        : 'Scrimmage Run — Check Up!';
    this.initStats();
    this.startPossession(true);
  }

  private computeIsGamePoint(): boolean {
    if (this.targetScore <= 0) return false;
    const maxShot = this.rulesMode === 'park_1_2' ? 2 : 3;
    const homeCanWin =
      this.offenseScore + maxShot >= this.targetScore &&
      (!this.winByTwo || this.offenseScore + maxShot - this.defenseScore >= 2);
    const awayCanWin =
      this.defenseScore + maxShot >= this.targetScore &&
      (!this.winByTwo || this.defenseScore + maxShot - this.offenseScore >= 2);
    return homeCanWin || awayCanWin;
  }

  private computeMvp(): PlayerMatchStat | null {
    const poolTeam = this.winnerSide ?? 'home';
    const list = Array.from(this.statsMap.values()).filter((s) =>
      this.winnerSide ? s.team === poolTeam : true
    );
    if (list.length === 0) return null;
    const score = (s: PlayerMatchStat) =>
      s.pts + 1.2 * s.reb + 1.5 * s.ast + 2.0 * s.stl + 2.0 * s.blk - 0.45 * (s.fga - s.fgm);
    list.sort((a, b) => {
      const ds = score(b) - score(a);
      if (Math.abs(ds) > 0.001) return ds;
      if (b.pts !== a.pts) return b.pts - a.pts;
      if (b.fgm !== a.fgm) return b.fgm - a.fgm;
      return b.ast - a.ast;
    });
    return list[0];
  }

  getOffensiveTeam(): CourtPlayer3D[] {
    return this.userHasBallTeam ? this.homeTeam : this.awayTeam;
  }

  getDefensiveTeam(): CourtPlayer3D[] {
    return this.userHasBallTeam ? this.awayTeam : this.homeTeam;
  }

  getAllPlayers(): CourtPlayer3D[] {
    return [...this.homeTeam, ...this.awayTeam];
  }

  findPlayer(id: string | null): CourtPlayer3D | null {
    if (!id) return null;
    return this.getAllPlayers().find((p) => p.id === id) ?? null;
  }

  /** Bypasses pickup check-up so mid-possession drills and targeted unit tests start live. */
  skipCheckBall(): void {
    const off = this.getOffensiveTeam();
    const def = this.getDefensiveTeam();
    this.checkState = 'none';
    this.isCheckTossInFlight = false;
    this.checkTimer = 0;
    this.offBallCooldown = this.userHasBallTeam ? 1.65 : 0.65;
    this.ball.holderId = off[0].id;
    this.ball.inFlight = false;
    this.ball.flightType = 'none';
    this.ball.ballMode = 'dribble';
    this.ball.pos = { x: off[0].pos.x, y: off[0].pos.y, z: 3.4 };
    if (off[0].moveType === 'check_hold') off[0].moveType = 'idle';
    if (def[0].moveType === 'check_hold') def[0].moveType = 'idle';
    if (this.activeCallout?.text.startsWith('CHECK BALL')) this.activeCallout = null;
  }

  private getRimYaw(p: CourtPlayer3D): number {
    const dx = HOOP_X - p.pos.x;
    const dy = HOOP_Y - p.pos.y;
    return Math.hypot(dx, dy) > 0.65 ? Math.atan2(dx, dy) : p.bodyFacing;
  }

  /** Suppresses random AI body-up fouls for scripted clean animation drills. */
  suppressAutoFoulsForDrill(): void {
    this.autoFoulsSuppressed = true;
  }

  startPossession(homeHasBall: boolean): void {
    this.userHasBallTeam = this.twoWayMode ? homeHasBall : true;
    this.phase = this.userHasBallTeam ? 'user_offense' : 'user_defense';
    this.shotClock = 24;
    this.resetTimer = 0;
    this.foulReactionTimer = 0;
    this.pendingResetAfterFoul = null;
    this.foulCooldown = 0;
    this.aiFoulCheckTimer = 0.55;
    this.autoFoulsSuppressed = false;
    this.aiShotDelay = 3.2 + this.rand() * 2.2;
    this.aiDecisionTimer = 1.0 + this.rand() * 0.7;
    this.passCountThisPossession = 0;
    this.lastPasserId = null;
    this.assistTimer = 0;
    this.crossComboCount = 0;
    this.autoMoveCooldown = 0;
    this.aiMoveTimer = 1.2 + this.rand() * 0.9;
    this.shotMeter.active = false;
    this.isCheckTossInFlight = false;
    this.checkPromptCooldown = 0;

    if (this.computeIsGamePoint() && !this.announcedGamePoint) {
      this.announcedGamePoint = true;
      this.pushCallout('GAME POINT!', '#fbbf24', { x: HOOP_X, y: 18, z: 9.5 }, `To ${this.targetScore} (Win by 2)`);
    }

    const off = this.getOffensiveTeam();
    const def = this.getDefensiveTeam();

    for (let i = 0; i < 5; i++) {
      off[i].team = 'offense';
      off[i].pos = { ...OFFENSE_SPOTS[i] };
      off[i].vel = { x: 0, y: 0 };
      off[i].jumpZ = 0;
      off[i].jumpVel = 0;
      off[i].moveType = 'idle';
      off[i].moveTimer = 0;
      off[i].moveDuration = 0;
      off[i].moveBurstVel = { x: 0, y: 0 };
      off[i].gatherProgress = 0;
      off[i].followThroughTimer = 0;
      off[i].leanAngle = 0;
      off[i].frozenTimer = 0;
      off[i].screenActive = false;
      off[i].plantTimer = 0;
      off[i].rhythmCombo = 0;
      off[i].catchAndShootTimer = 0;
      off[i].facing = Math.atan2(HOOP_X - off[i].pos.x, HOOP_Y - off[i].pos.y);
      off[i].bodyFacing = off[i].facing;

      def[i].team = 'defense';
      def[i].assignmentIdx = i;
      // Place each defender between offense player and rim
      const ox = OFFENSE_SPOTS[i].x;
      const oy = OFFENSE_SPOTS[i].y;
      const dx = HOOP_X - ox;
      const dy = HOOP_Y - oy;
      const len = Math.max(1, Math.hypot(dx, dy));
      const guardGap = i === 0 ? (this.requireCheckUp ? 4.6 : 5.0) : 4.2;
      def[i].pos = {
        x: clamp(ox + (dx / len) * guardGap, 3, COURT_WIDTH - 3),
        y: clamp(oy + (dy / len) * guardGap, 3, COURT_LENGTH - 3),
      };
      def[i].vel = { x: 0, y: 0 };
      def[i].jumpZ = 0;
      def[i].jumpVel = 0;
      def[i].moveType = 'idle';
      def[i].moveTimer = 0;
      def[i].moveDuration = 0;
      def[i].moveBurstVel = { x: 0, y: 0 };
      def[i].gatherProgress = 0;
      def[i].followThroughTimer = 0;
      def[i].leanAngle = 0;
      def[i].frozenTimer = 0;
      def[i].screenActive = false;
      def[i].plantTimer = 0;
      def[i].facing = Math.atan2(ox - def[i].pos.x, oy - def[i].pos.y);
      def[i].bodyFacing = def[i].facing;
    }

    const pg = off[0];
    const topDef = def[0];
    this.ball = this.createEmptyBall();
    if (this.requireCheckUp) {
      this.checkState = 'defender_check';
      this.checkTimer = 0.26;
      this.ball.holderId = topDef.id;
      this.ball.pos = { x: topDef.pos.x, y: topDef.pos.y, z: 3.6 };
      this.ball.ballMode = 'gather_pocket';
      topDef.moveType = 'check_hold';
      pg.moveType = 'check_hold';
      if (!this.announcedGamePoint) {
        this.pushCallout(
          'CHECK BALL!',
          '#38bdf8',
          { x: HOOP_X, y: 27.5, z: 7.6 },
          this.userHasBallTeam ? 'Pass in to start play' : 'Defend the check'
        );
      }
    } else {
      this.checkState = 'none';
      this.checkTimer = 0;
      this.ball.holderId = pg.id;
      this.ball.pos = { x: pg.pos.x, y: pg.pos.y, z: 3.4 };
      this.ball.ballMode = 'dribble';
    }
    this.controlledPlayerId = this.homeTeam[0].id;
    this.shooterAtRelease = null;
    this.shotGlideTarget = null;
    this.euroBonusActive = false;
    this.loosePickupCooldown = 0;
    this.contestedShotMap.clear();
    this.offBallAction = {
      type: 'none',
      elapsed: 0,
      duration: 0,
      ballSide: 1,
      cutterId: null,
      screenerId: null,
      announcedOpen: false,
    };
    this.offBallCooldown = this.requireCheckUp ? 0.45 : (homeHasBall ? 2.8 : 0.65);
    this.playTargetId = null;
    this.postSealGraceMap.clear();
    this.pendingHomeHasBall = this.userHasBallTeam;
    this.transitionElapsed = 0;
    resolvePlayerCollisions(this.getAllPlayers(), this.ball.holderId, COURT_WIDTH, COURT_LENGTH);
  }

  /**
   * Transitions smoothly into a live or check-ball possession WITHOUT teleporting any player position.
   * Used when the park clear/check jog completes after a make, rebound, steal, foul, or violation.
   */
  private beginLivePossessionFromCurrentPositions(homeHasBall: boolean): void {
    this.possession += 1;
    this.userHasBallTeam = this.twoWayMode ? homeHasBall : true;
    this.phase = this.userHasBallTeam ? 'user_offense' : 'user_defense';
    this.shotClock = 24;
    this.resetTimer = 0;
    this.transitionElapsed = 0;
    this.aiShotDelay = 3.2 + this.rand() * 2.2;
    this.aiDecisionTimer = 1.0 + this.rand() * 0.7;
    this.passCountThisPossession = 0;
    this.lastPasserId = null;
    this.assistTimer = 0;
    this.crossComboCount = 0;
    this.autoMoveCooldown = 0;
    this.aiMoveTimer = 1.2 + this.rand() * 0.9;
    this.shotMeter.active = false;
    this.isCheckTossInFlight = false;
    this.checkPromptCooldown = 0;

    if (this.computeIsGamePoint() && !this.announcedGamePoint) {
      this.announcedGamePoint = true;
      this.pushCallout('GAME POINT!', '#fbbf24', { x: HOOP_X, y: 18, z: 9.5 }, `To ${this.targetScore} (Win by 2)`);
    }

    const off = this.getOffensiveTeam();
    const def = this.getDefensiveTeam();
    for (let i = 0; i < 5; i++) {
      off[i].team = 'offense';
      off[i].moveType = 'idle';
      off[i].moveTimer = 0;
      off[i].moveDuration = 0;
      off[i].moveBurstVel = { x: 0, y: 0 };
      off[i].gatherProgress = 0;
      off[i].followThroughTimer = 0;
      off[i].leanAngle = 0;
      off[i].frozenTimer = 0;
      off[i].screenActive = false;
      off[i].plantTimer = 0;
      off[i].rhythmCombo = 0;
      off[i].catchAndShootTimer = 0;

      def[i].team = 'defense';
      def[i].assignmentIdx = i;
      def[i].moveType = 'idle';
      def[i].moveTimer = 0;
      def[i].moveDuration = 0;
      def[i].moveBurstVel = { x: 0, y: 0 };
      def[i].gatherProgress = 0;
      def[i].followThroughTimer = 0;
      def[i].leanAngle = 0;
      def[i].frozenTimer = 0;
      def[i].screenActive = false;
      def[i].plantTimer = 0;
    }

    const pg = off[0];
    const topDef = def[0];
    this.ball.inFlight = false;
    this.ball.flightType = 'none';
    if (this.requireCheckUp) {
      this.checkState = 'defender_check';
      this.checkTimer = 0.26;
      this.ball.holderId = topDef.id;
      this.ball.ballMode = 'gather_pocket';
      topDef.moveType = 'check_hold';
      pg.moveType = 'check_hold';
      this.pushCallout(
        'CHECK BALL!',
        '#38bdf8',
        { x: topDef.pos.x, y: topDef.pos.y, z: 7.6 },
        this.userHasBallTeam ? 'Pass in to start play' : 'Defend the check'
      );
    } else {
      this.checkState = 'none';
      this.checkTimer = 0;
      this.ball.holderId = pg.id;
      this.ball.ballMode = 'dribble';
    }
    this.controlledPlayerId = this.homeTeam[0].id;
    this.shooterAtRelease = null;
    this.shotGlideTarget = null;
    this.euroBonusActive = false;
    this.loosePickupCooldown = 0;
    this.contestedShotMap.clear();
    this.offBallAction = {
      type: 'none',
      elapsed: 0,
      duration: 0,
      ballSide: 1,
      cutterId: null,
      screenerId: null,
      announcedOpen: false,
    };
    this.offBallCooldown = this.requireCheckUp ? 0.45 : (homeHasBall ? 2.8 : 0.65);
    this.playTargetId = null;
    this.postSealGraceMap.clear();
  }

  private enterResetTransition(nextHomeHasBall: boolean, maxDurationSec: number): void {
    this.phase = 'resetting';
    this.pendingHomeHasBall = this.twoWayMode ? nextHomeHasBall : true;
    this.resetTimer = maxDurationSec;
    this.transitionElapsed = 0;
    this.shotMeter.active = false;
    this.shotGlideTarget = null;
    this.playTargetId = null;
    this.offBallAction.type = 'none';
    for (const p of this.getAllPlayers()) {
      p.screenActive = false;
    }
  }

  private stepResetTransition(dt: number): void {
    this.resetTimer -= dt;
    this.transitionElapsed += dt;

    const newOff = this.pendingHomeHasBall ? this.homeTeam : this.awayTeam;
    const newDef = this.pendingHomeHasBall ? this.awayTeam : this.homeTeam;
    const checkCarrier = this.requireCheckUp ? newDef[0] : newOff[0];
    const ball2D = { x: this.ball.pos.x, y: this.ball.pos.y };
    const allResetPlayers = [...newDef, ...newOff];
    const settledPlayers = allResetPlayers.filter((p) => p.jumpZ <= 0.05 && p.followThroughTimer <= 0.05);
    const grabCandidates = settledPlayers.length > 0 ? settledPlayers : allResetPlayers;
    const freeBallGrabber =
      this.ball.holderId === null && this.ball.flightType !== 'pass'
        ? grabCandidates.sort((a, b) => dist2D(a.pos, ball2D) - dist2D(b.pos, ball2D))[0]
        : null;

    // Smoothly jog all 10 players toward their upcoming clear/check positions (zero freeze/teleport, no mid-air pull or follow-through whip!)
    for (let i = 0; i < 5; i++) {
      const o = newOff[i];
      if (o.jumpZ > 0.05 || o.followThroughTimer > 0) {
        if (o.jumpZ > 0.05) {
          const drag = Math.exp(-2.0 * dt);
          o.vel.x *= drag;
          o.vel.y *= drag;
          const nextX = clamp(o.pos.x + o.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          let minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.2;
          if (Math.abs(nextX - HOOP_X) < 3.0 && o.pos.y >= HOOP_Y + 0.35) {
            minY = Math.max(minY, HOOP_Y + 0.35);
          }
          o.pos.x = nextX;
          o.pos.y = clamp(o.pos.y + o.vel.y * dt, minY, COURT_LENGTH - 1.8);
        } else {
          stepPlayerVelocity(o, 0, 0, 0, dt);
          const px = o.pos.x;
          const py = o.pos.y;
          const nextX = clamp(o.pos.x + o.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          let minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.2;
          if (Math.abs(nextX - HOOP_X) < 3.0 && o.pos.y >= HOOP_Y + 0.35) {
            minY = Math.max(minY, HOOP_Y + 0.35);
          }
          o.pos.x = nextX;
          o.pos.y = clamp(o.pos.y + o.vel.y * dt, minY, COURT_LENGTH - 1.8);
          advanceStrideByDistance(o, px, py);
        }
        const rYaw = this.getRimYaw(o);
        o.facing = rYaw;
        o.bodyFacing = rYaw;
      } else {
        const oTarget = freeBallGrabber?.id === o.id ? ball2D : OFFENSE_SPOTS[i];
        const odx = oTarget.x - o.pos.x;
        const ody = oTarget.y - o.pos.y;
        const od = Math.hypot(odx, ody);
        if (od > 0.75) {
          const spd =
            freeBallGrabber?.id === o.id
              ? 12.2
              : od < 2.5 ? Math.max(2.6, 10.5 * (od / 2.5)) : 10.5;
          stepPlayerVelocity(o, odx / od, ody / od, spd, dt, { accelScale: 1.25, turnPenalty: false });
          const px = o.pos.x;
          const py = o.pos.y;
          o.pos.x = clamp(o.pos.x + o.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          o.pos.y = clamp(o.pos.y + o.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(o, px, py);
          o.bodyFacing = Math.hypot(o.vel.x, o.vel.y) > 0.8 ? Math.atan2(o.vel.x, o.vel.y) : o.bodyFacing;
        } else {
          stepPlayerVelocity(o, 0, 0, 0, dt);
          const px = o.pos.x;
          const py = o.pos.y;
          o.pos.x = clamp(o.pos.x + o.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          o.pos.y = clamp(o.pos.y + o.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(o, px, py);
          o.bodyFacing = Math.atan2(HOOP_X - o.pos.x, HOOP_Y - o.pos.y);
        }
        o.facing = Math.atan2(HOOP_X - o.pos.x, HOOP_Y - o.pos.y);
      }

      const d = newDef[i];
      if (d.jumpZ > 0.05 || d.followThroughTimer > 0) {
        if (d.jumpZ > 0.05) {
          const drag = Math.exp(-2.0 * dt);
          d.vel.x *= drag;
          d.vel.y *= drag;
          const nextX = clamp(d.pos.x + d.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          let minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.2;
          if (Math.abs(nextX - HOOP_X) < 3.0 && d.pos.y >= HOOP_Y + 0.35) {
            minY = Math.max(minY, HOOP_Y + 0.35);
          }
          d.pos.x = nextX;
          d.pos.y = clamp(d.pos.y + d.vel.y * dt, minY, COURT_LENGTH - 1.8);
        } else {
          stepPlayerVelocity(d, 0, 0, 0, dt);
          const px = d.pos.x;
          const py = d.pos.y;
          const nextX = clamp(d.pos.x + d.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          let minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.2;
          if (Math.abs(nextX - HOOP_X) < 3.0 && d.pos.y >= HOOP_Y + 0.35) {
            minY = Math.max(minY, HOOP_Y + 0.35);
          }
          d.pos.x = nextX;
          d.pos.y = clamp(d.pos.y + d.vel.y * dt, minY, COURT_LENGTH - 1.8);
          advanceStrideByDistance(d, px, py);
        }
        const rYaw = this.getRimYaw(d);
        d.facing = rYaw;
        d.bodyFacing = rYaw;
      } else {
        const dBaseTarget =
          i === 0 && this.requireCheckUp
            ? { x: 25.0, y: 25.2 }
            : DEFENSE_HOME_SPOTS[i];
        const dTarget = freeBallGrabber?.id === d.id ? ball2D : dBaseTarget;
        const ddx = dTarget.x - d.pos.x;
        const ddy = dTarget.y - d.pos.y;
        const dd = Math.hypot(ddx, ddy);
        if (dd > 0.75) {
          const spd =
            freeBallGrabber?.id === d.id
              ? 12.2
              : dd < 2.5 ? Math.max(2.6, 10.2 * (dd / 2.5)) : 10.2;
          stepPlayerVelocity(d, ddx / dd, ddy / dd, spd, dt, { accelScale: 1.25, turnPenalty: false });
          const px = d.pos.x;
          const py = d.pos.y;
          d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(d, px, py);
          d.bodyFacing = Math.hypot(d.vel.x, d.vel.y) > 0.8 ? Math.atan2(d.vel.x, d.vel.y) : d.bodyFacing;
        } else {
          stepPlayerVelocity(d, 0, 0, 0, dt);
          const px = d.pos.x;
          const py = d.pos.y;
          d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(d, px, py);
          d.bodyFacing = Math.atan2(o.pos.x - d.pos.x, o.pos.y - d.pos.y);
        }
        d.facing = Math.atan2(o.pos.x - d.pos.x, o.pos.y - d.pos.y);
      }
    }

    // Smoothly scoop & outlet the ball to checkCarrier (newDef[0] for Check-Up, newOff[0] otherwise)
    const ballFreeAfterDead =
      this.ball.holderId === null &&
      this.transitionElapsed >= 0.30 &&
      this.ball.flightType !== 'pass';
    if (ballFreeAfterDead && freeBallGrabber) {
      const dGrab = dist2D(freeBallGrabber.pos, ball2D);
      if (dGrab <= 3.2 || this.transitionElapsed >= 1.65) {
        this.ball.holderId = freeBallGrabber.id;
        this.ball.inFlight = false;
        this.ball.flightType = 'none';
        if (freeBallGrabber.id !== checkCarrier.id) {
          this.initiatePass(freeBallGrabber, checkCarrier);
        }
      }
    } else if (
      !this.ball.inFlight &&
      this.ball.holderId !== null &&
      this.ball.holderId !== checkCarrier.id &&
      this.transitionElapsed >= 0.25
    ) {
      const holder = this.findPlayer(this.ball.holderId);
      if (holder) {
        this.initiatePass(holder, checkCarrier);
      } else if (freeBallGrabber) {
        this.ball.holderId = freeBallGrabber.id;
        if (freeBallGrabber.id !== checkCarrier.id) {
          this.initiatePass(freeBallGrabber, checkCarrier);
        }
      }
    }

    resolvePlayerCollisions(this.getAllPlayers(), this.ball.holderId, COURT_WIDTH, COURT_LENGTH);
    this.stepPhysicsAndNet(dt);

    const carrierSpot = this.requireCheckUp ? { x: 25.0, y: 25.2 } : OFFENSE_SPOTS[0];
    const carrierReady =
      this.ball.holderId === checkCarrier.id &&
      !this.ball.inFlight &&
      dist2D(checkCarrier.pos, carrierSpot) < 3.2 &&
      dist2D(newOff[0].pos, OFFENSE_SPOTS[0]) < 3.8;
    if (carrierReady || (this.resetTimer <= 0 && !this.ball.inFlight) || this.resetTimer <= -0.9) {
      this.beginLivePossessionFromCurrentPositions(this.pendingHomeHasBall);
    }
  }

  getPlayTargetId(): string | null {
    return this.playTargetId;
  }

  private pickPostAwayActors(
    off: CourtPlayer3D[],
    holderId: string | null
  ): { cutter: CourtPlayer3D | null; screener: CourtPlayer3D | null } {
    const elig = off.filter((p) => p.id !== holderId);
    if (elig.length === 0) return { cutter: null, screener: null };
    const christian = elig.find((p) => p.roster.id.includes('cu_44_christian'));
    const cutter =
      christian ??
      [...elig].sort(
        (a, b) =>
          b.roster.attributes.driveFinish +
          b.roster.attributes.speed * 0.25 -
          (a.roster.attributes.driveFinish + a.roster.attributes.speed * 0.25)
      )[0];
    const rest = elig.filter((p) => p.id !== cutter.id);
    const screener =
      rest.length > 0
        ? [...rest].sort(
            (a, b) =>
              b.roster.attributes.rebounding +
              b.roster.attributes.interiorDef -
              (a.roster.attributes.rebounding + a.roster.attributes.interiorDef)
          )[0]
        : null;
    return { cutter, screener };
  }

  private startOffBallAction(
    type: 'post_away' | 'backdoor_45' | 'pindown_flare' | 'ball_screen',
    off: CourtPlayer3D[],
    holder: CourtPlayer3D,
    announceCallout: boolean
  ): void {
    for (const p of off) {
      p.screenActive = false;
      if (p.moveType === 'screen') p.moveType = 'idle';
    }
    const ballSide: 1 | -1 = holder.pos.x >= HOOP_X - 1.5 ? 1 : -1;
    let cutterId: string | null = null;
    let screenerId: string | null = null;
    let duration = 3.0;

    if (type === 'post_away') {
      const { cutter, screener } = this.pickPostAwayActors(off, holder.id);
      cutterId = cutter?.id ?? null;
      screenerId = screener?.id ?? null;
      duration = 4.2;
      if (announceCallout && cutter) {
        this.pushCallout(
          'PLAY: POST AWAY!',
          '#34d399',
          { x: cutter.pos.x, y: cutter.pos.y, z: 7.8 },
          `Screen for #${cutter.roster.jersey} ${cutter.roster.shortName}`
        );
      }
    } else if (type === 'backdoor_45') {
      const weakWing = off.find((p) => p.id !== holder.id && (ballSide > 0 ? p.slotIndex === 2 : p.slotIndex === 1))
        ?? off.find((p) => p.id !== holder.id);
      cutterId = weakWing?.id ?? null;
      duration = 2.7;
    } else if (type === 'pindown_flare') {
      const weakBig = off.find((p) => p.id !== holder.id && (ballSide > 0 ? p.slotIndex === 3 : p.slotIndex === 4))
        ?? off.find((p) => p.id !== holder.id);
      const weakWing = off.find((p) => p.id !== holder.id && p.id !== weakBig?.id && (ballSide > 0 ? p.slotIndex === 2 : p.slotIndex === 1))
        ?? off.find((p) => p.id !== holder.id && p.id !== weakBig?.id);
      screenerId = weakBig?.id ?? null;
      cutterId = weakWing?.id ?? null;
      duration = 2.9;
      if (announceCallout) {
        this.pushCallout('PLAY: PIN-DOWN!', '#38bdf8', { x: holder.pos.x, y: holder.pos.y, z: 7.6 });
      }
    } else if (type === 'ball_screen') {
      const big = off[4].id !== holder.id ? off[4] : off.find((p) => p.id !== holder.id) ?? null;
      screenerId = big?.id ?? null;
      duration = 3.0;
      if (announceCallout && big) {
        this.pushCallout('SCREEN!', '#38bdf8', { x: big.pos.x, y: big.pos.y, z: 7.5 });
      }
    }

    this.playTargetId = null;
    this.offBallAction = {
      type,
      elapsed: 0,
      duration,
      ballSide,
      cutterId,
      screenerId,
      announcedOpen: false,
    };
  }

  private getActivePlayLabel(): string {
    switch (this.offBallAction.type) {
      case 'post_away': return 'POST AWAY';
      case 'backdoor_45': return '45 CUT';
      case 'pindown_flare': return 'PIN-DOWN';
      case 'ball_screen': return 'SCREEN';
      default: return '';
    }
  }

  private pushCallout(text: string, color: string, pos: { x: number; y: number; z: number }, subtext?: string): void {
    this.activeCallout = {
      id: this.nextCalloutId++,
      text,
      subtext,
      color,
      pos: { ...pos },
      timer: 1.5,
      maxTimer: 1.5,
    };
  }

  evaluateShot(shooter: CourtPlayer3D, defenders: CourtPlayer3D[]): ShotEval3D {
    const dFt = Math.hypot(shooter.pos.x - HOOP_X, shooter.pos.y - HOOP_Y);
    const is3 = isThreePointer(shooter.pos);
    const isDeep = is3 && dFt >= DEEP_THREE_THRESHOLD;
    const isLogo = is3 && dFt >= LOGO_THREE_THRESHOLD;

    let maxContest = 0;
    const sReach = getStandingReachFt(shooter.roster.biometrics.heightInches) + shooter.jumpZ;
    for (const d of defenders) {
      const dd = dist2D(shooter.pos, d.pos);
      if (dd > 9.5) continue;
      const dReach = getStandingReachFt(d.roster.biometrics.heightInches) + d.jumpZ;
      const heightAdj = clamp((dReach - sReach) * 0.14, -0.18, 0.28);
      const proximity = clamp(1 - dd / 8.5, 0, 1);
      const jumpBoost = d.jumpZ > 0.4 ? 0.26 : d.moveType === 'contest' ? 0.16 : 0;
      const stunPenalty = d.frozenTimer > 0 ? 0.22 : 1.0;
      const defAttr = d.roster.attributes.perimeterDef / 100;
      const c = clamp((proximity * (0.68 + defAttr * 0.35) + jumpBoost + heightAdj) * stunPenalty, 0, 1);
      if (c > maxContest) maxContest = c;
    }

    const attrs = shooter.roster.attributes;
    let base = 0.46;
    if (dFt <= 6.5) {
      base = 0.48 + (attrs.driveFinish - 65) * 0.0085;
    } else if (!is3) {
      base = 0.36 + (attrs.midPullUp - 65) * 0.0072;
    } else {
      const effRange = 23.0 + ((attrs.deepRange - 55) / 44) * 9.5;
      const over = Math.max(0, dFt - effRange);
      const skill = attrs.threePoint * 0.6 + attrs.deepRange * 0.4;
      base = 0.29 + (skill - 65) * 0.0068 - over * 0.042;
    }

    if (shooter.catchAndShootTimer > 0) base += 0.055;
    if (shooter.rhythmCombo > 0) base += Math.min(0.08, shooter.rhythmCombo * 0.032);
    if (shooter.hotStreak >= 2) base += 0.05;

    const contestPct = Math.round(maxContest * 100);
    const prob = clamp(base * (1 - maxContest * 0.48), 0.08, 0.90);
    const greenWidth = clamp(0.11 + (prob - 0.35) * 0.16 - maxContest * 0.05, 0.055, 0.22);

    const grade: ShotEval3D['grade'] =
      prob >= 0.62 ? 'A+' : prob >= 0.50 ? 'A' : prob >= 0.41 ? 'B' : prob >= 0.32 ? 'C' : prob >= 0.23 ? 'D' : 'F';

    return {
      distanceFt: Math.round(dFt * 10) / 10,
      isThree: is3,
      isDeepThree: isDeep,
      isLogoThree: isLogo,
      contestPct,
      makeProb: prob,
      greenWidth,
      grade,
    };
  }

  private classifyShotType(
    shooter: CourtPlayer3D,
    moveVel: Vec2,
    sprinting: boolean
  ): 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk' {
    const dxH = HOOP_X - shooter.pos.x;
    const dyH = HOOP_Y - shooter.pos.y;
    const dFt = Math.hypot(dxH, dyH);
    const speed = Math.hypot(moveVel.x, moveVel.y);
    const dotToHoop =
      speed > 0.5 && dFt > 0.5 ? (moveVel.x * dxH + moveVel.y * dyH) / (speed * dFt) : 0;

    const defenders = this.getDefensiveTeam();
    let nearestDefDist = Infinity;
    for (const d of defenders) {
      if (d.frozenTimer > 0) continue;
      const dd = dist2D(shooter.pos, d.pos);
      if (dd < nearestDefDist) nearestDefDist = dd;
    }
    const verticalPostBoom =
      shooter.roster.attributes.driveFinish >= 88 &&
      dFt <= 6.8 &&
      nearestDefDist >= 2.9 &&
      (speed <= 3.0 || dotToHoop > 0.12);

    if (
      verticalPostBoom ||
      (dFt <= 8.8 &&
        dotToHoop > 0.40 &&
        speed > 7.2 &&
        (sprinting || shooter.roster.biometrics.heightInches >= 75) &&
        (shooter.roster.biometrics.heightInches >= 73 || shooter.roster.attributes.driveFinish >= 84))
    ) {
      return 'dunk';
    }
    if ((dFt <= 9.5 && dotToHoop > 0.38 && speed > 4.5) || dFt <= 5.5) {
      return 'layup';
    }
    if (
      dFt > 7.5 &&
      dFt <= 11.8 &&
      Math.abs(shooter.pos.x - HOOP_X) <= 6.5 &&
      shooter.pos.y >= HOOP_Y + 3.5 &&
      dotToHoop > 0.62 &&
      speed > 7.5
    ) {
      return 'floater';
    }
    if (speed > 6.2 && shooter.moveType !== 'stepback') {
      return 'pullup';
    }
    return 'jumpshot';
  }

  private getCrossHint(active: CourtPlayer3D, moveVel: Vec2): 'CROSS' | 'EURO' | 'SPIN' {
    const dxH = HOOP_X - active.pos.x;
    const dyH = HOOP_Y - active.pos.y;
    const dFt = Math.hypot(dxH, dyH);
    const speed = Math.hypot(moveVel.x, moveVel.y);
    const dotToHoop =
      speed > 0.5 && dFt > 0.5 ? (moveVel.x * dxH + moveVel.y * dyH) / (speed * dFt) : 0;
    if (dFt <= 16.5 && speed > 6.5 && dotToHoop > 0.25) {
      if (
        active.roster.attributes.ballHandle >= 80 ||
        active.roster.biometrics.buildType === 'lean' ||
        active.roster.biometrics.buildType === 'athletic'
      ) {
        return 'EURO';
      }
      return 'SPIN';
    }
    return 'CROSS';
  }

  private launchShot(
    shooter: CourtPlayer3D,
    quality: 'green' | 'good' | 'early' | 'late' | 'ai',
    evalInfo: ShotEval3D,
    shotType?: 'jumpshot' | 'pullup' | 'layup' | 'floater' | 'dunk'
  ): void {
    const resolvedType = shotType ?? this.classifyShotType(shooter, shooter.vel, false);
    const rimYaw = this.getRimYaw(shooter);
    shooter.facing = rimYaw;
    shooter.bodyFacing = rimYaw;
    shooter.leanAngle = 0;

    const topLayupZ = getStandingReachFt(shooter.roster.biometrics.heightInches) - 0.55 + shooter.jumpZ;
    const pocketRefZ = 3.2 + shooter.jumpZ;
    const gLift = clamp((shooter.gatherProgress || 1) / 0.65, 0.35, 1.0);
    const layupLiftSmooth = gLift * gLift * (3 - 2 * gLift);
    const startZ =
      resolvedType === 'dunk'
        ? Math.max(RIM_Z + 0.35, getStandingReachFt(shooter.roster.biometrics.heightInches) - 0.25 + shooter.jumpZ)
        : resolvedType === 'layup'
          ? pocketRefZ + (topLayupZ - pocketRefZ) * layupLiftSmooth
          : (shooter.roster.biometrics.heightInches / 12) + 1.15 + shooter.jumpZ * 0.85;
    const isLefty = shooter.roster.biometrics.dominantHand === 'L';
    // For facing f = atan2(vx, vy): forward is (+sin(f), +cos(f)), anatomical LEFT is (+cos(f), -sin(f))
    const fwdOffset = resolvedType === 'layup' ? 1.10 : resolvedType === 'floater' ? 0.90 : 0.68;
    const handSide = isLefty ? 0.28 : -0.28;
    const start = {
      x: shooter.pos.x + Math.sin(shooter.facing) * fwdOffset + Math.cos(shooter.facing) * handSide,
      y: shooter.pos.y + Math.cos(shooter.facing) * fwdOffset - Math.sin(shooter.facing) * handSide,
      z: startZ,
    };

    let makeBoost = 0;
    if (quality === 'green') makeBoost = 0.44;
    else if (quality === 'good') makeBoost = 0.14;
    else if (quality === 'early' || quality === 'late') makeBoost = -0.20;
    if (this.euroBonusActive && (resolvedType === 'layup' || resolvedType === 'floater' || resolvedType === 'dunk')) {
      makeBoost += 0.10;
    }

    const finalProb = clamp(evalInfo.makeProb + makeBoost, 0.08, 0.99);
    const shouldMake = resolvedType === 'dunk' ? true : quality === 'green' || this.rand() < finalProb;

    let vel: { x: number; y: number; z: number };
    const useBankGlass =
      resolvedType === 'layup' &&
      shouldMake &&
      Math.abs(shooter.pos.x - HOOP_X) >= 1.6 &&
      shooter.pos.y >= BACKBOARD_Y + 0.8;

    if (resolvedType === 'dunk' && shouldMake) {
      // Ferocious straight-down slam cleanly inside the inner rim cylinder (<= 0.10 ft radial offset << 0.27 ft clearance)!
      const dRimX = start.x - HOOP_X;
      const dRimY = start.y - HOOP_Y;
      const dRim = Math.hypot(dRimX, dRimY);
      const dunkOffset = Math.min(0.10, dRim * 0.06);
      start.x = dRim > 0.01 ? HOOP_X + (dRimX / dRim) * dunkOffset : HOOP_X;
      start.y = dRim > 0.01 ? HOOP_Y + (dRimY / dRim) * dunkOffset : HOOP_Y;
      start.z = RIM_Z + 0.55;
      vel = {
        x: (HOOP_X - start.x) * 4.5,
        y: (HOOP_Y - start.y) * 4.5,
        z: -14.5,
      };
      this.rimShakeTimer = 0.42;
      this.soundQueue.push({ type: 'rim', intensity: 1.0 });
      this.pushCallout('SLAM!', '#facc15', { x: HOOP_X, y: HOOP_Y, z: RIM_Z + 1.8 }, `${shooter.roster.shortName} JAM`);
    } else if (useBankGlass) {
      // Exact closed-form Newtonian off-glass bank shot matching stepBallPhysics3D restitution (0.58 Y / 0.84 X / 0.82 Z)!
      const bankY = BACKBOARD_Y + BALL_RADIUS_FT + 0.02;
      const distY = Math.max(0.8, start.y - bankY);
      const tFly = clamp(distY / 11.2, 0.20, 0.42);
      const vyAfter = 0.58 * (distY / tFly);
      const tDrop = clamp((HOOP_Y - bankY) / Math.max(0.5, vyAfter), 0.14, 0.36);
      const r = tDrop / tFly;
      const bankX = clamp((HOOP_X + 0.84 * r * start.x) / (1 + 0.84 * r), HOOP_X - 1.4, HOOP_X + 1.4);
      const bankZ = clamp(
        (RIM_Z + 0.5 * GRAVITY_FT_S2 * tDrop * tDrop + 0.82 * r * start.z + 0.41 * GRAVITY_FT_S2 * tFly * tDrop) /
          (1 + 0.82 * r),
        RIM_Z + 0.35,
        RIM_Z + 1.55
      );
      vel = {
        x: (bankX - start.x) / tFly,
        y: (bankY - start.y) / tFly,
        z: (bankZ - start.z + 0.5 * GRAVITY_FT_S2 * tFly * tFly) / tFly,
      };
      const quirk = getPlayerQuirk(shooter.roster);
      const isGlassQuirk = shooter.roster.id.includes('pk_5_donnie') || shooter.roster.id.includes('pk_23_pastorwill');
      this.pushCallout(
        isGlassQuirk && quirk?.callout ? quirk.callout : isLefty ? 'GLASS • LEFTY!' : 'OFF THE GLASS!',
        '#38bdf8',
        { x: shooter.pos.x, y: shooter.pos.y, z: 8.6 }
      );
    } else {
      let targetX = HOOP_X;
      let targetY = HOOP_Y;
      if (!shouldMake) {
        const missAngle = (this.rand() - 0.5) * Math.PI * 1.4;
        const rimBias = 0.72 + this.rand() * 0.24;
        targetX = HOOP_X + Math.sin(missAngle) * rimBias;
        targetY = HOOP_Y + Math.cos(missAngle) * rimBias;
      } else {
        targetX = HOOP_X + (this.rand() - 0.5) * 0.16;
        targetY = HOOP_Y + (this.rand() - 0.5) * 0.14;
      }
      const apexFt =
        resolvedType === 'layup'
          ? clamp(Math.max(start.z + 0.75, RIM_Z + 1.15 + evalInfo.distanceFt * 0.08), 11.0, 12.1)
          : resolvedType === 'floater'
            ? clamp(14.6 + evalInfo.distanceFt * 0.14, 14.5, 17.6)
            : clamp(14.5 + evalInfo.distanceFt * 0.26, 15.0, 23.5);
      vel = solveBallisticShot(start, { x: targetX, y: targetY, z: RIM_Z }, apexFt);
      if (resolvedType === 'floater') {
        this.pushCallout('FLOATER!', '#fbbf24', { x: shooter.pos.x, y: shooter.pos.y, z: 8.4 });
      }
    }

    this.ball.holderId = null;
    this.ball.ballMode = 'dribble';
    this.ball.inFlight = true;
    this.ball.flightType = 'shot';
    this.ball.shooterId = shooter.id;
    this.ball.pos = { ...start };
    this.ball.vel = vel;
    this.ball.spin = { x: (this.rand() - 0.5) * 0.5, y: 0.9, z: 0 };
    this.ball.shotDistanceFt = evalInfo.distanceFt;
    this.ball.shotPoints = evalInfo.isThree
      ? this.rulesMode === 'park_1_2' ? 2 : 3
      : this.rulesMode === 'park_1_2' ? 1 : 2;
    this.ball.shotIsDeepThree = evalInfo.isDeepThree;
    this.ball.shotContestPct = evalInfo.contestPct;
    this.ball.shotReleaseQuality = quality;
    this.ball.shotResolved = false;
    this.ball.hasHitRim = false;
    this.ball.hasPassedRimPlane = false;
    this.ball.blockChecked = false;

    if (shooter.jumpZ <= 0.05 && shooter.jumpVel <= 0) {
      const boomDunk =
        resolvedType === 'dunk' &&
        shooter.roster.biometrics.heightInches <= 75 &&
        shooter.roster.attributes.driveFinish >= 88;
      shooter.jumpVel = boomDunk
        ? 13.8
        : resolvedType === 'dunk' ? 13.2 : resolvedType === 'layup' ? 11.4 : resolvedType === 'floater' ? 9.8 : 9.2;
    }
    shooter.moveType = resolvedType;
    shooter.moveDuration = resolvedType === 'dunk' ? 0.68 : 0.72;
    shooter.moveTimer = shooter.moveDuration;
    shooter.followThroughTimer = resolvedType === 'dunk' ? 0.55 : 0.68;
    shooter.gatherProgress = 1.0;
    this.shooterAtRelease = shooter;
    this.lastShotShooterId = shooter.id;
    this.lastShotWasDeep = evalInfo.isThree;
    this.currentShotId = ++this.shotSeq;
    this.shotReleasedAt = this.simTime;
    this.shotGlideTarget = null;
    this.euroBonusActive = false;

    const sst = this.ensureStat(shooter);
    if (sst) {
      sst.fga += 1;
      if (evalInfo.isThree) sst.deepFga += 1;
    }

    if (quality === 'green' && resolvedType !== 'dunk' && !useBankGlass) {
      this.soundQueue.push({ type: 'green', intensity: 1 });
      const shooterQuirk = getPlayerQuirk(shooter.roster);
      const greenTitle =
        evalInfo.distanceFt >= 26.5 && shooterQuirk?.callout
          ? shooterQuirk.callout
          : evalInfo.isLogoThree
            ? 'GREEN • LOGO!'
            : evalInfo.isDeepThree
              ? 'GREEN • DEEP!'
              : 'GREEN!';
      this.pushCallout(
        greenTitle,
        '#4ade80',
        { x: shooter.pos.x, y: shooter.pos.y, z: 8.5 },
        `${evalInfo.distanceFt} ft`
      );
    }
  }

  /**
   * Calls a live pickup foul. Super-strong enforcers (#18 Kevin & #28 Omar) knock the
   * victim flat onto their back; regular defenders trigger an "Oof!" / "Ah!" stumble.
   * Offense retains possession and checks up at the top of the key.
   */
  commitFoul(fouler: CourtPlayer3D, victim: CourtPlayer3D): void {
    this.totalFouls += 1;
    const fst = this.ensureStat(fouler);
    if (fst) fst.pf += 1;
    this.foulCooldown = 2.4;
    this.checkState = 'none';
    this.isCheckTossInFlight = false;

    // Wipe aborted shooting attempt if whistle beat the release
    if (this.shotMeter.active) {
      this.shotMeter.active = false;
    } else if (
      this.ball.flightType === 'shot' &&
      !this.ball.shotResolved &&
      this.simTime - this.shotReleasedAt <= 0.18 &&
      this.lastShotShooterId === victim.id
    ) {
      const vst = this.ensureStat(victim);
      if (vst && vst.fga > 0) {
        vst.fga -= 1;
        if (this.lastShotWasDeep && vst.deepFga > 0) vst.deepFga -= 1;
      }
      this.ball.shotResolved = true;
    }

    const dx = victim.pos.x - fouler.pos.x;
    const dy = victim.pos.y - fouler.pos.y;
    const len = Math.hypot(dx, dy);
    const kx = len > 0.05 ? dx / len : 0;
    const ky = len > 0.05 ? dy / len : 1;

    const knockdown = isKnockdownEnforcer(fouler.roster);
    if (knockdown) {
      victim.moveType = 'knockdown';
      victim.moveDuration = 1.45;
      victim.moveTimer = 1.45;
      victim.followThroughTimer = 0;
      victim.gatherProgress = 0;
      victim.jumpZ = 0;
      victim.jumpVel = 0;
      victim.vel = { x: kx * 9.2, y: ky * 9.2 };

      fouler.moveType = 'foul_shove';
      fouler.moveDuration = 0.62;
      fouler.moveTimer = 0.62;
      fouler.vel = { x: 0, y: 0 };
      fouler.facing = Math.atan2(victim.pos.x - fouler.pos.x, victim.pos.y - fouler.pos.y);
      fouler.bodyFacing = fouler.facing;

      const perpX = -ky;
      const perpY = kx;
      this.ball.holderId = null;
      this.ball.inFlight = true;
      this.ball.flightType = 'loose';
      this.ball.shotResolved = true;
      this.ball.pos = { x: victim.pos.x + perpX * 0.85, y: victim.pos.y + perpY * 0.85, z: 3.1 };
      this.ball.vel = { x: kx * 3.2 + perpX * 4.6, y: ky * 3.2 + perpY * 4.6, z: 4.6 };

      this.soundQueue.push({ type: 'whistle', intensity: 1.0 });
      this.soundQueue.push({ type: 'foul_knockdown', intensity: 1.0 });

      const isOmar =
        fouler.roster.shortName.toLowerCase().includes('omar') ||
        fouler.roster.id.includes('omar');
      this.pushCallout(
        isOmar ? '🚜 BULLDOZED! FOUL ON OMAR!' : '💥 TIMBER! FOUL ON KEVIN!',
        '#fb923c',
        { x: victim.pos.x, y: victim.pos.y, z: 8.4 },
        `#${victim.roster.jersey} ${victim.roster.shortName} hit the deck — Check ball top!`
      );
      this.lastOutcome = `${fouler.roster.shortName} TRUCKED ${victim.roster.shortName}! Foul — Check ball!`;
      this.foulReactionTimer = 1.48;
      this.pendingResetAfterFoul = { homeHasBall: this.userHasBallTeam, duration: 2.35 };
    } else {
      const vocal = this.rand() < 0.5 ? 'oof' : 'ah';
      victim.moveType = 'fouled_stumble';
      victim.moveDuration = 0.72;
      victim.moveTimer = 0.72;
      victim.followThroughTimer = 0;
      victim.gatherProgress = 0;
      victim.vel = { x: kx * 5.2, y: ky * 5.2 };

      this.soundQueue.push({ type: 'whistle', intensity: 0.85 });
      this.soundQueue.push({ type: vocal === 'oof' ? 'vocal_oof' : 'vocal_ah', intensity: 0.95 });

      const excl = vocal === 'oof' ? 'OOF!' : 'AH!';
      this.pushCallout(
        `FOUL ON ${fouler.roster.shortName.toUpperCase()} — "${excl}"`,
        '#fbbf24',
        { x: victim.pos.x, y: victim.pos.y, z: 8.0 },
        'Check ball at the top!'
      );
      this.lastOutcome = `Foul on ${fouler.roster.shortName} ("${excl}") — Check ball!`;
      this.foulReactionTimer = 0.62;
      this.pendingResetAfterFoul = { homeHasBall: this.userHasBallTeam, duration: 1.95 };
    }
  }

  private stepFoulReaction(dt: number): void {
    this.foulReactionTimer -= dt;
    for (const p of this.getAllPlayers()) {
      const decel = p.moveType === 'knockdown' ? 0.55 : 1.0;
      stepPlayerVelocity(p, 0, 0, 0, dt, { decelScale: decel, turnPenalty: false });
      const px = p.pos.x;
      const py = p.pos.y;
      p.pos.x = clamp(p.pos.x + p.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
      p.pos.y = clamp(p.pos.y + p.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
      if (p.moveType !== 'knockdown' && p.moveType !== 'fouled_stumble') {
        advanceStrideByDistance(p, px, py);
      }
    }
    resolvePlayerCollisions(this.getAllPlayers(), this.ball.holderId, COURT_WIDTH, COURT_LENGTH);
    this.stepPhysicsAndNet(dt);

    if (this.foulReactionTimer <= 0 && this.pendingResetAfterFoul) {
      const pending = this.pendingResetAfterFoul;
      this.pendingResetAfterFoul = null;
      this.enterResetTransition(pending.homeHasBall, pending.duration);
    }
  }

  private stepCheckBall(dt: number, input: HumanInput3D): void {
    const off = this.getOffensiveTeam();
    const def = this.getDefensiveTeam();
    const pg = off[0];
    const topDef = def[0];
    this.shotClock = 24;

    if (this.checkState === 'defender_check') {
      for (const p of this.getAllPlayers()) {
        stepPlayerVelocity(p, 0, 0, 0, dt, { turnPenalty: false });
        p.pos.x = clamp(p.pos.x + p.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        p.pos.y = clamp(p.pos.y + p.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
      }
      pg.facing = Math.atan2(HOOP_X - pg.pos.x, HOOP_Y - pg.pos.y);
      pg.bodyFacing = pg.facing;
      topDef.facing = Math.atan2(pg.pos.x - topDef.pos.x, pg.pos.y - topDef.pos.y);
      topDef.bodyFacing = topDef.facing;

      if (!this.isCheckTossInFlight) {
        pg.moveType = 'check_hold';
        topDef.moveType = 'check_hold';
        this.ball.ballMode = 'gather_pocket';
        this.checkTimer -= dt;
        if (this.checkTimer <= 0) {
          this.isCheckTossInFlight = true;
          this.ball.holderId = null;
          this.ball.inFlight = true;
          this.ball.flightType = 'pass';
          this.ball.passerId = topDef.id;
          this.ball.targetId = pg.id;
          this.ball.passStartPos = { x: topDef.pos.x, y: topDef.pos.y, z: 3.8 };
          this.ball.passTargetPos = { x: pg.pos.x, y: pg.pos.y, z: 3.8 };
          this.ball.passTime = 0;
          this.ball.passDuration = 0.22;
          topDef.moveType = 'pass';
          topDef.moveDuration = 0.24;
          topDef.moveTimer = 0.24;
          this.soundQueue.push({ type: 'pass', intensity: 0.7 });
        }
      }
      return;
    }

    // await_pass_in: offense holds triple-threat at top of key and MUST pass in (no dribble-in/shot!)
    stepPlayerVelocity(pg, 0, 0, 0, dt, { turnPenalty: false });
    pg.moveType = 'check_hold';
    this.ball.ballMode = 'gather_pocket';
    pg.facing = Math.atan2(HOOP_X - pg.pos.x, HOOP_Y - pg.pos.y);
    pg.bodyFacing = pg.facing;

    if (this.phase === 'user_offense') {
      this.controlledPlayerId = pg.id;
      if (input.callPlayPressed) {
        this.startOffBallAction(
          this.offBallAction.type === 'post_away' && this.offBallAction.elapsed < 2.2
            ? 'pindown_flare'
            : 'post_away',
          off,
          pg,
          true
        );
      }
      if (input.callScreenPressed) {
        this.startOffBallAction('ball_screen', off, pg, true);
      }
      this.stepOffBallOffense(off, def, pg, dt, true);
      this.stepAIDefenders(def, off, dt);

      const mag = Math.hypot(input.moveX, input.moveY);
      if (input.iconPassSlot !== null && off[input.iconPassSlot] && off[input.iconPassSlot].id !== pg.id) {
        pg.moveType = 'pass';
        this.checkState = 'none';
        if (this.activeCallout?.text.startsWith('CHECK BALL')) this.activeCallout = null;
        this.initiatePass(pg, off[input.iconPassSlot]);
        return;
      }
      if (input.passPressed) {
        const others = off.filter((p) => p.id !== pg.id);
        let best = others[0];
        let bestScore = -999;
        for (const m of others) {
          const d = dist2D(pg.pos, m.pos);
          const dirBonus =
            mag > 0.2
              ? ((m.pos.x - pg.pos.x) * input.moveX + (m.pos.y - pg.pos.y) * input.moveY) / Math.max(1, d) * 6
              : 0;
          const ev = this.evaluateShot(m, def);
          const playBonus = m.id === this.playTargetId && ev.contestPct < 45 ? 9.0 : 0;
          const score = ev.makeProb * 10 + dirBonus + playBonus - d * 0.08;
          if (score > bestScore) {
            bestScore = score;
            best = m;
          }
        }
        if (best) {
          pg.moveType = 'pass';
          this.checkState = 'none';
          if (this.activeCallout?.text.startsWith('CHECK BALL')) this.activeCallout = null;
          this.initiatePass(pg, best);
          return;
        }
      }

      if (
        this.checkPromptCooldown <= 0 &&
        (input.shootJustPressed ||
          input.hesiPressed ||
          input.crossoverPressed ||
          input.stepbackPressed ||
          mag > 0.55)
      ) {
        this.checkPromptCooldown = 1.1;
        this.pushCallout(
          'CHECK BALL — PASS IN!',
          '#fbbf24',
          { x: pg.pos.x, y: pg.pos.y, z: 7.8 },
          'Tap PASS or tap a teammate (no dribble-in)'
        );
      }
    } else {
      // CPU offense awaits check pass-in while user defender can move/switch
      if (!this.controlledPlayerId || !this.controlledPlayerId.startsWith('home_')) {
        this.controlledPlayerId = def[0].id;
      }
      if (input.switchDefPressed) {
        let best = def[0];
        let bestD = 999;
        for (const p of def) {
          const dd = dist2D(p.pos, pg.pos);
          if (dd < bestD) {
            bestD = dd;
            best = p;
          }
        }
        this.controlledPlayerId = best.id;
      }
      const activeDef = this.findPlayer(this.controlledPlayerId) ?? def[0];
      const dMag = Math.hypot(input.moveX, input.moveY);
      if (dMag > 0.06) {
        const sp = (11.4 + (activeDef.roster.attributes.speed - 65) * 0.14) * (input.sprint ? 1.24 : 1.0);
        stepPlayerVelocity(activeDef, input.moveX / Math.max(1, dMag), input.moveY / Math.max(1, dMag), sp, dt, {
          sprinting: input.sprint,
          turnPenalty: true,
        });
        const px = activeDef.pos.x;
        const py = activeDef.pos.y;
        activeDef.pos.x = clamp(activeDef.pos.x + activeDef.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        activeDef.pos.y = clamp(activeDef.pos.y + activeDef.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
        advanceStrideByDistance(activeDef, px, py);
      } else {
        stepPlayerVelocity(activeDef, 0, 0, 0, dt);
      }
      activeDef.facing = Math.atan2(pg.pos.x - activeDef.pos.x, pg.pos.y - activeDef.pos.y);
      activeDef.bodyFacing = activeDef.facing;

      for (const d of def) {
        if (d.id === activeDef.id) continue;
        const targetOff = off[d.assignmentIdx] ?? off[0];
        stepPlayerVelocity(d, 0, 0, 0, dt);
        d.facing = Math.atan2(targetOff.pos.x - d.pos.x, targetOff.pos.y - d.pos.y);
        d.bodyFacing = d.facing;
      }
      this.stepOffBallOffense(off, def, pg, dt, false);

      this.checkTimer -= dt;
      if (this.checkTimer <= 0) {
        const others = off.filter((p) => p.id !== pg.id);
        const bestMate = [...others].sort((a, b) => {
          const minA = Math.min(...def.map((d) => dist2D(a.pos, d.pos)));
          const minB = Math.min(...def.map((d) => dist2D(b.pos, d.pos)));
          return this.evaluateShot(b, def).makeProb * 4 + minB - (this.evaluateShot(a, def).makeProb * 4 + minA);
        })[0];
        if (bestMate) {
          pg.moveType = 'pass';
          this.checkState = 'none';
          if (this.activeCallout?.text.startsWith('CHECK BALL')) this.activeCallout = null;
          this.initiatePass(pg, bestMate);
        }
      }
    }
  }

  private initiatePass(passer: CourtPlayer3D, target: CourtPlayer3D): void {
    const start = {
      x: passer.pos.x,
      y: passer.pos.y,
      z: (passer.roster.biometrics.heightInches / 12) * 0.78 + passer.jumpZ,
    };
    const end = {
      x: target.pos.x,
      y: target.pos.y,
      z: (target.roster.biometrics.heightInches / 12) * 0.75,
    };
    const dist = dist2D(passer.pos, target.pos);
    const speed = 42 + (passer.roster.attributes.passing - 60) * 0.35;
    this.ball.holderId = null;
    this.ball.ballMode = 'dribble';
    this.ball.inFlight = true;
    this.ball.flightType = 'pass';
    this.ball.passerId = passer.id;
    this.ball.targetId = target.id;
    this.ball.passStartPos = start;
    this.ball.passTargetPos = end;
    this.ball.passTime = 0;
    this.ball.passDuration = clamp(dist / speed, 0.16, 0.56);
    passer.moveType = 'pass';
    passer.moveDuration = 0.28;
    passer.moveTimer = 0.28;
    this.lastPasserId = passer.id;
    this.passCountThisPossession += 1;
    if (target.id === this.playTargetId) {
      this.postSealGraceMap.set(target.id, 1.35);
    }
    this.soundQueue.push({ type: 'pass', intensity: 0.9 });
  }

  step(rawDt: number, input: HumanInput3D): void {
    const dt = Math.min(0.05, Math.max(0.001, rawDt));
    this.simTime += dt;

    if (this.rimShakeTimer > 0) this.rimShakeTimer = Math.max(0, this.rimShakeTimer - dt);
    if (this.assistTimer > 0) this.assistTimer = Math.max(0, this.assistTimer - dt);
    if (this.autoMoveCooldown > 0) this.autoMoveCooldown = Math.max(0, this.autoMoveCooldown - dt);
    if (this.loosePickupCooldown > 0) this.loosePickupCooldown = Math.max(0, this.loosePickupCooldown - dt);
    if (this.checkPromptCooldown > 0) this.checkPromptCooldown = Math.max(0, this.checkPromptCooldown - dt);
    if (this.foulCooldown > 0) this.foulCooldown = Math.max(0, this.foulCooldown - dt);
    for (const [id, rem] of this.postSealGraceMap.entries()) {
      const next = rem - dt;
      if (next <= 0) this.postSealGraceMap.delete(id);
      else this.postSealGraceMap.set(id, next);
    }
    if (this.shotMeter.feedbackTimer > 0) {
      this.shotMeter.feedbackTimer = Math.max(0, this.shotMeter.feedbackTimer - dt);
    }
    if (this.activeCallout) {
      this.activeCallout.timer -= dt;
      this.activeCallout.pos.z += dt * 1.1;
      if (this.activeCallout.timer <= 0) this.activeCallout = null;
    }

    if (this.phase === 'game_over') {
      this.stepPhysicsAndNet(dt);
      return;
    }

    // Update jump physics & timers for all 10 players
    for (const p of this.getAllPlayers()) {
      if (p.jumpZ > 0 || p.jumpVel !== 0) {
        p.jumpVel -= GRAVITY_FT_S2 * 0.85 * dt;
        p.jumpZ += p.jumpVel * dt;
        if (p.jumpZ <= 0) {
          p.jumpZ = 0;
          p.jumpVel = 0;
        }
      }
      if (p.moveTimer > 0) {
        p.moveTimer -= dt;
        if (p.moveTimer <= 0) {
          p.moveType = 'idle';
          p.moveDuration = 0;
          p.moveBurstVel = { x: 0, y: 0 };
        }
      }
      if (p.followThroughTimer > 0) {
        p.followThroughTimer = Math.max(0, p.followThroughTimer - dt);
      }
      if (p.frozenTimer > 0) p.frozenTimer = Math.max(0, p.frozenTimer - dt);
      if (p.catchAndShootTimer > 0) p.catchAndShootTimer = Math.max(0, p.catchAndShootTimer - dt);
      if (p.rhythmTimer > 0) {
        p.rhythmTimer -= dt;
        if (p.rhythmTimer <= 0) p.rhythmCombo = 0;
      }
      if (p.stealCooldown > 0) p.stealCooldown = Math.max(0, p.stealCooldown - dt);
    }

    // Dead-ball foul reaction beat (knockdown fall or oof/ah stumble before players jog back!)
    if (this.foulReactionTimer > 0) {
      this.stepFoulReaction(dt);
      return;
    }

    // Smooth clear/check jog transition between baskets / stops / fouls (zero freeze/teleport!)
    if (this.phase === 'resetting') {
      this.stepResetTransition(dt);
      return;
    }

    // Authentic pickup check-up & pass-in (shot clock paused at 24.0 until ball passed in!)
    if (
      this.checkState !== 'none' &&
      (this.phase === 'user_offense' || this.phase === 'user_defense')
    ) {
      this.stepCheckBall(dt, input);
      resolvePlayerCollisions(this.getAllPlayers(), this.ball.holderId, COURT_WIDTH, COURT_LENGTH);
      this.stepPhysicsAndNet(dt);
      return;
    }

    // Shot clock tick
    if (this.phase === 'user_offense' || this.phase === 'user_defense') {
      this.shotClock = Math.max(0, this.shotClock - dt);
      if (this.shotClock <= 0 && !this.ball.inFlight) {
        this.soundQueue.push({ type: 'buzzer', intensity: 1 });
        this.lastOutcome = 'Shot Clock Violation!';
        this.pushCallout('VIOLATION', '#fb923c', { x: HOOP_X, y: HOOP_Y + 4, z: 9 });
        this.enterResetTransition(!this.userHasBallTeam || !this.twoWayMode, 1.65);
        return;
      }
    }

    if (this.phase === 'user_offense') {
      this.stepUserOffense(dt, input);
    } else if (this.phase === 'user_defense') {
      this.stepUserDefense(dt, input);
    } else if (this.phase === 'loose_rebound') {
      this.stepLooseRebound(dt, input);
    }

    if (
      this.phase === 'user_offense' ||
      this.phase === 'user_defense' ||
      this.phase === 'loose_rebound'
    ) {
      resolvePlayerCollisions(
        this.getAllPlayers(),
        this.ball.holderId,
        COURT_WIDTH,
        COURT_LENGTH,
        (handler, defender) => {
          this.soundQueue.push({ type: 'squeak', intensity: 0.6 });
          if (
            !this.autoFoulsSuppressed &&
            this.checkState === 'none' &&
            this.foulCooldown <= 0 &&
            this.foulReactionTimer <= 0 &&
            this.phase === 'user_offense' &&
            handler.team === 'offense' &&
            defender.team === 'defense'
          ) {
            const pFoul = isKnockdownEnforcer(defender.roster) ? 0.52 : 0.14;
            if (this.rand() < pFoul) {
              this.commitFoul(defender, handler);
            } else {
              this.foulCooldown = 0.35;
            }
          }
        }
      );
    }

    this.stepPhysicsAndNet(dt);
  }

  private stepUserOffense(dt: number, input: HumanInput3D): void {
    const off = this.homeTeam;
    const def = this.awayTeam;
    const holder = this.findPlayer(this.ball.holderId);
    const active = holder?.id.startsWith('home_') ? holder : this.findPlayer(this.controlledPlayerId) ?? off[0];
    this.controlledPlayerId = active.id;

    // 1. Movement & Decoupled Locomotion Facing + Smooth Root-Motion Move Bursts!
    const speedFt = 11.2 + (active.roster.attributes.speed - 65) * 0.14;
    const sprintMult = input.sprint ? 1.24 : 1.0;
    const mag = Math.hypot(input.moveX, input.moveY);
    const inRootMove =
      active.moveTimer > 0 &&
      active.moveDuration > 0.01 &&
      (active.moveType === 'hesi' ||
        active.moveType === 'crossover' ||
        active.moveType === 'between_legs' ||
        active.moveType === 'behind_back' ||
        active.moveType === 'in_and_out' ||
        active.moveType === 'eurostep' ||
        active.moveType === 'spin_move' ||
        active.moveType === 'stepback');

    const rimYaw = this.getRimYaw(active);
    active.facing = rimYaw;

    const wrapDiff = (a: number, b: number) => {
      let d = a - b;
      while (d > Math.PI) d -= Math.PI * 2;
      while (d < -Math.PI) d += Math.PI * 2;
      return d;
    };

    const triggerHesi = () => {
      const rimLen = Math.max(1, Math.hypot(HOOP_X - active.pos.x, HOOP_Y - active.pos.y));
      const fx = (HOOP_X - active.pos.x) / rimLen;
      const fy = (HOOP_Y - active.pos.y) / rimLen;
      active.moveType = 'hesi';
      active.moveDuration = 0.56;
      active.moveTimer = 0.56;
      active.moveBurstVel = { x: fx * 19.5, y: fy * 19.5 };
      active.rhythmCombo = Math.min(3, active.rhythmCombo + 1);
      active.rhythmTimer = 3.2;
      this.autoMoveCooldown = 0.72;
      this.soundQueue.push({ type: 'squeak', intensity: 0.9 });
      const onBall = def.reduce((best, d) =>
        dist2D(d.pos, active.pos) < dist2D(best.pos, active.pos) ? d : best, def[0]
      );
      if (onBall && dist2D(onBall.pos, active.pos) < 7.6 && this.rand() < 0.48 + active.roster.attributes.ballHandle * 0.002) {
        onBall.frozenTimer = 0.95;
        onBall.moveType = 'frozen';
        this.pushCallout('HESI FREEZE!', '#34d399', { x: onBall.pos.x, y: onBall.pos.y, z: 7.5 });
      }
    };

    const triggerComboMove = (forceDir?: number) => {
      const hint = this.getCrossHint(active, active.vel);
      const rimLen = Math.max(1, Math.hypot(HOOP_X - active.pos.x, HOOP_Y - active.pos.y));
      const fx = (HOOP_X - active.pos.x) / rimLen;
      const fy = (HOOP_Y - active.pos.y) / rimLen;
      // Anatomical left = (+fy, -fx) when forward is (fx, fy)
      const leftX = fy;
      const leftY = -fx;
      const nextHand: 'L' | 'R' = active.activeDribbleHand === 'L' ? 'R' : 'L';
      const nextDir = forceDir ?? (nextHand === 'L' ? 1 : -1);
      active.moveDir = nextDir;
      active.prevDribbleHand = active.activeDribbleHand;

      if (hint === 'EURO' && !forceDir) {
        active.moveType = 'eurostep';
        active.moveDuration = 0.48;
        active.moveTimer = 0.48;
        this.euroBonusActive = true;
        this.soundQueue.push({ type: 'squeak', intensity: 1 });
        this.pushCallout('EURO STEP!', '#fbbf24', { x: active.pos.x, y: active.pos.y, z: 7.8 });
      } else if (hint === 'SPIN' && !forceDir) {
        active.moveType = 'spin_move';
        active.moveDuration = 0.44;
        active.moveTimer = 0.44;
        active.moveBurstVel = { x: fx * 13.5 + leftX * nextDir * 8.0, y: fy * 13.5 + leftY * nextDir * 8.0 };
        this.euroBonusActive = true;
        this.soundQueue.push({ type: 'crossover', intensity: 1 });
        this.pushCallout('PRO SPIN!', '#38bdf8', { x: active.pos.x, y: active.pos.y, z: 7.8 });
      } else {
        const isChain = this.simTime - this.lastCrossTriggerAt < 1.35;
        this.crossComboCount = isChain ? (this.crossComboCount + 1) % 4 : 0;
        const seq: ('crossover' | 'between_legs' | 'behind_back' | 'in_and_out')[] = [
          'crossover',
          'between_legs',
          'behind_back',
          'in_and_out',
        ];
        const chosen = seq[this.crossComboCount];
        active.moveType = chosen;
        active.moveDuration = chosen === 'behind_back' ? 0.42 : chosen === 'in_and_out' ? 0.36 : 0.39;
        active.moveTimer = active.moveDuration;
        active.moveBurstVel = {
          x: leftX * nextDir * (chosen === 'in_and_out' ? 12.5 : 15.8) + fx * (chosen === 'behind_back' ? 6.5 : 4.5),
          y: leftY * nextDir * (chosen === 'in_and_out' ? 12.5 : 15.8) + fy * (chosen === 'behind_back' ? 6.5 : 4.5),
        };
        if (chosen !== 'in_and_out') {
          this.ball.crossFromHand = active.prevDribbleHand;
          this.ball.crossToHand = nextHand;
        } else {
          this.ball.crossFromHand = active.activeDribbleHand;
          this.ball.crossToHand = active.activeDribbleHand;
        }
        this.lastCrossTriggerAt = this.simTime;
        this.soundQueue.push({ type: 'crossover', intensity: 1 });
      }

      active.rhythmCombo = Math.min(3, active.rhythmCombo + 1);
      active.rhythmTimer = 3.2;
      this.autoMoveCooldown = 0.62;
      const onBall = def.reduce((best, d) =>
        dist2D(d.pos, active.pos) < dist2D(best.pos, active.pos) ? d : best, def[0]
      );
      if (onBall && dist2D(onBall.pos, active.pos) < 6.8 && this.rand() < 0.34 + active.roster.attributes.ballHandle * 0.002) {
        onBall.frozenTimer = 1.2;
        onBall.moveType = 'frozen';
        this.pushCallout('ANKLES!', '#38bdf8', { x: onBall.pos.x, y: onBall.pos.y, z: 7.5 });
      }
    };

    const inShotFollowThrough =
      active.followThroughTimer > 0 ||
      (active.jumpZ > 0.05 &&
        (active.moveType === 'jumpshot' ||
          active.moveType === 'pullup' ||
          active.moveType === 'layup' ||
          active.moveType === 'floater' ||
          active.moveType === 'dunk'));

    if (inRootMove) {
      const t = clamp(1 - active.moveTimer / active.moveDuration, 0, 1);
      let vx = 0;
      let vy = 0;
      if (active.moveType === 'hesi') {
        if (t < 0.54) {
          // Hang-dribble pace slowdown selling jumper
          vx = active.moveBurstVel.x * 0.14;
          vy = active.moveBurstVel.y * 0.14;
        } else {
          // Explosive downhill blow-by burst!
          const burst = Math.sin(((t - 0.54) / 0.46) * Math.PI * 0.85);
          vx = active.moveBurstVel.x * (0.45 + burst * 0.85);
          vy = active.moveBurstVel.y * (0.45 + burst * 0.85);
        }
      } else if (
        active.moveType === 'crossover' ||
        active.moveType === 'between_legs' ||
        active.moveType === 'behind_back'
      ) {
        const bell = Math.sin(t * Math.PI);
        vx = active.moveBurstVel.x * bell;
        vy = active.moveBurstVel.y * bell;
        if (t >= 0.45 && t - dt / active.moveDuration < 0.45) {
          active.activeDribbleHand = active.activeDribbleHand === 'R' ? 'L' : 'R';
        }
      } else if (active.moveType === 'in_and_out') {
        const fake = Math.sin(t * Math.PI * 2);
        vx = active.moveBurstVel.x * (fake * 0.55 + 0.35);
        vy = active.moveBurstVel.y * (fake * 0.55 + 0.35);
      } else if (active.moveType === 'eurostep') {
        const lat = t < 0.46 ? -active.moveDir * 12.0 : active.moveDir * 16.0;
        const rimLen = Math.max(1, Math.hypot(HOOP_X - active.pos.x, HOOP_Y - active.pos.y));
        const fx = (HOOP_X - active.pos.x) / rimLen;
        const fy = (HOOP_Y - active.pos.y) / rimLen;
        const rx = -fy;
        const ry = fx;
        vx = fx * 11.5 + rx * lat;
        vy = fy * 11.5 + ry * lat;
      } else if (active.moveType === 'spin_move') {
        const bell = Math.sin(t * Math.PI) * 1.15;
        vx = active.moveBurstVel.x * bell;
        vy = active.moveBurstVel.y * bell;
      } else if (active.moveType === 'stepback') {
        const hop = t < 0.22 ? 0 : Math.sin(((t - 0.22) / 0.78) * Math.PI);
        vx = active.moveBurstVel.x * hop;
        vy = active.moveBurstVel.y * hop;
      }
      const vMag = Math.hypot(vx, vy);
      stepPlayerVelocity(
        active,
        vMag > 0.01 ? vx / vMag : 0,
        vMag > 0.01 ? vy / vMag : 0,
        vMag,
        dt,
        { accelScale: 2.8, decelScale: 2.4, turnPenalty: false }
      );
      const prevX = active.pos.x;
      const prevY = active.pos.y;
      active.pos.x = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
      active.pos.y = clamp(active.pos.y + active.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
      advanceStrideByDistance(active, prevX, prevY);
      const moveYaw = Math.hypot(vx, vy) > 2.0 ? Math.atan2(vx, vy) : rimYaw;
      active.bodyFacing =
        active.moveType === 'stepback' || active.moveType === 'hesi'
          ? rimYaw
          : active.bodyFacing + wrapDiff(moveYaw, active.bodyFacing) * (1 - Math.exp(-10 * dt));
      active.leanAngle = clamp(wrapDiff(moveYaw, active.bodyFacing) * 0.4, -0.35, 0.35);
    } else if (!this.shotMeter.active && !inShotFollowThrough && mag > 0.06) {
      const nx = input.moveX / Math.max(1, mag);
      const ny = input.moveY / Math.max(1, mag);
      const prevMag = Math.hypot(this.prevMoveDir.x, this.prevMoveDir.y);
      const prevSpeed = Math.hypot(active.vel.x, active.vel.y);
      const stickDot = prevMag > 0.4 ? (nx * this.prevMoveDir.x + ny * this.prevMoveDir.y) / prevMag : 1;

      // Auto 2K-style stick reversal crossover when changing direction hard!
      if (holder?.id === active.id && this.autoMoveCooldown <= 0 && prevSpeed > 7.5 && stickDot < -0.35) {
        const revDir = nx * Math.cos(rimYaw) - ny * Math.sin(rimYaw) >= 0 ? 1 : -1;
        triggerComboMove(revDir);
        this.prevMoveDir = { x: nx, y: ny };
      } else if (
        holder?.id === active.id &&
        this.autoMoveCooldown <= 0 &&
        this.wasSprinting &&
        !input.sprint &&
        prevSpeed > 10.5 &&
        def.some((d) => dist2D(d.pos, active.pos) < 7.8)
      ) {
        // Auto hesitation change-of-pace when easing off sprint near defender!
        triggerHesi();
        this.prevMoveDir = { x: nx, y: ny };
      } else {
        let resist = 1.0;
        const dotToHoop = (nx * (HOOP_X - active.pos.x) + ny * (HOOP_Y - active.pos.y)) /
          Math.max(1, Math.hypot(HOOP_X - active.pos.x, HOOP_Y - active.pos.y));
        if (dotToHoop > 0.35 && holder?.id === active.id) {
          const blocker = def.find(
            (d) => d.frozenTimer <= 0 && !d.screenActive && dist2D(d.pos, active.pos) < 2.35 &&
              Math.hypot(d.pos.x - HOOP_X, d.pos.y - HOOP_Y) < Math.hypot(active.pos.x - HOOP_X, active.pos.y - HOOP_Y)
          );
          if (blocker) resist = 0.56;
        }
        stepPlayerVelocity(active, nx, ny, speedFt * sprintMult * resist, dt, {
          sprinting: input.sprint,
          turnPenalty: true,
        });
        const prevX = active.pos.x;
        const prevY = active.pos.y;
        const nextX = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        const minDriveY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.0;
        active.pos.x = nextX;
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, minDriveY, COURT_LENGTH - 1.8);
        advanceStrideByDistance(active, prevX, prevY);
        if (!input.sprint) active.stamina = Math.max(15, active.stamina - dt * 1.5);
        if (input.sprint && active.moveType === 'idle') active.moveType = 'drive';
        const moveYaw = Math.atan2(active.vel.x, active.vel.y);
        const targetBodyYaw = input.sprint ? moveYaw : rimYaw + wrapDiff(moveYaw, rimYaw) * 0.52;
        const turnDiff = wrapDiff(targetBodyYaw, active.bodyFacing);
        active.bodyFacing += turnDiff * (1 - Math.exp(-12 * dt));
        active.leanAngle = clamp(turnDiff * 0.35, -0.28, 0.28);
        this.prevMoveDir = { x: nx, y: ny };
      }
      this.wasSprinting = input.sprint;
    } else if (!this.shotMeter.active) {
      if (
        active.jumpZ > 0.05 &&
        (active.moveType === 'layup' || active.moveType === 'dunk' || active.moveType === 'floater')
      ) {
        const drag = Math.exp(-1.5 * dt);
        active.vel.x *= drag;
        active.vel.y *= drag;
        const nextX = clamp(active.pos.x + active.vel.x * dt, 2.0, COURT_WIDTH - 2.0);
        let minFinishY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.8;
        if (Math.abs(nextX - HOOP_X) < 3.0 && active.pos.y >= HOOP_Y + 0.35) {
          minFinishY = Math.max(minFinishY, HOOP_Y + 0.35);
        }
        active.pos.x = nextX;
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, minFinishY, COURT_LENGTH - 1.8);
      } else {
        stepPlayerVelocity(active, 0, 0, 0, dt);
        const prevX = active.pos.x;
        const prevY = active.pos.y;
        const nextX = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        let minFinishY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.0;
        if (inShotFollowThrough && Math.abs(nextX - HOOP_X) < 3.0 && active.pos.y >= HOOP_Y + 0.35) {
          minFinishY = Math.max(minFinishY, HOOP_Y + 0.35);
        }
        active.pos.x = nextX;
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, minFinishY, COURT_LENGTH - 1.8);
        advanceStrideByDistance(active, prevX, prevY);
      }
      active.stamina = Math.min(100, active.stamina + dt * 6);
      active.sizeupPhase += dt * 3.1;
      const faceRate = inShotFollowThrough ? 20 : 10;
      active.bodyFacing += wrapDiff(rimYaw, active.bodyFacing) * (1 - Math.exp(-faceRate * dt));
      active.leanAngle *= 0.82;
      this.wasSprinting = false;
    }

    // 2. Signature Root-Motion Ball-Handler Move Buttons
    if (holder?.id === active.id && !this.shotMeter.active && !inShotFollowThrough) {
      if (input.hesiPressed) {
        triggerHesi();
      }
      if (input.crossoverPressed) {
        triggerComboMove();
      }

      if (input.stepbackPressed) {
        const bx = active.pos.x - HOOP_X;
        const by = active.pos.y - HOOP_Y;
        const len = Math.max(1, Math.hypot(bx, by));
        active.moveType = 'stepback';
        active.moveDuration = 0.44;
        active.moveTimer = 0.44;
        active.moveBurstVel = { x: (bx / len) * 16.5, y: (by / len) * 16.5 };
        active.jumpVel = Math.max(active.jumpVel, 5.2);
        active.rhythmCombo = Math.min(3, active.rhythmCombo + 1);
        active.rhythmTimer = 3.0;
        this.soundQueue.push({ type: 'squeak', intensity: 1 });
      }

      if (input.callPlayPressed) {
        if (this.offBallAction.type === 'post_away' && this.offBallAction.elapsed < 2.2) {
          this.startOffBallAction('pindown_flare', off, active, true);
        } else {
          this.startOffBallAction('post_away', off, active, true);
        }
      }

      if (input.callScreenPressed) {
        this.startOffBallAction('ball_screen', off, active, true);
      }

      // Pass (smart or icon tap)
      if (input.iconPassSlot !== null && off[input.iconPassSlot] && off[input.iconPassSlot].id !== active.id) {
        this.initiatePass(active, off[input.iconPassSlot]);
      } else if (input.passPressed) {
        const others = off.filter((p) => p.id !== active.id);
        let best = others[0];
        let bestScore = -999;
        for (const m of others) {
          const d = dist2D(active.pos, m.pos);
          const dirBonus = mag > 0.2 ? ((m.pos.x - active.pos.x) * input.moveX + (m.pos.y - active.pos.y) * input.moveY) / Math.max(1, d) * 6 : 0;
          const ev = this.evaluateShot(m, def);
          const playBonus = m.id === this.playTargetId && ev.contestPct < 45 ? 9.0 : 0;
          const score = ev.makeProb * 10 + dirBonus + playBonus - d * 0.08;
          if (score > bestScore) {
            bestScore = score;
            best = m;
          }
        }
        if (best) this.initiatePass(active, best);
      }

      // Dynamic Moving Shot / Layup / Floater / Dunk Gather!
      if (input.shootJustPressed) {
        const ev = this.evaluateShot(active, def);
        const shotType = this.classifyShotType(active, active.vel, input.sprint);
        this.activeShotType = shotType;
        this.activeShotMoveDir = active.pos.x >= HOOP_X ? 1 : -1;
        this.shotMeter.active = true;
        this.shotMeter.progress = 0;
        this.shotMeter.speed =
          shotType === 'dunk' || shotType === 'layup'
            ? 1.72
            : shotType === 'floater'
              ? 1.56
              : ev.isDeepThree
                ? 1.18
                : 1.32;
        this.shotMeter.greenCenter = shotType === 'layup' || shotType === 'dunk' ? 0.72 : 0.78;
        this.shotMeter.greenWidth = shotType === 'layup' || shotType === 'dunk' ? Math.max(0.20, ev.greenWidth) : ev.greenWidth;
        this.shotMeter.distanceFt = ev.distanceFt;
        this.shotMeter.isDeepThree = ev.isDeepThree;
        this.shotMeter.isLogoThree = ev.isLogoThree;
        this.shotMeter.estimatedMakePct = Math.round(ev.makeProb * 100);
        active.moveType = shotType;
        active.moveDuration = 0.75;
        active.moveTimer = 0.75;
        active.gatherProgress = 0;

        // Compute ideal moving takeoff spot toward the hoop (keep wing glass angle & in front of backboard!)
        if (shotType === 'layup' || shotType === 'dunk') {
          const boomDunk =
            shotType === 'dunk' &&
            active.roster.biometrics.heightInches <= 75 &&
            active.roster.attributes.driveFinish >= 88;
          this.shotGlideTarget = {
            x: clamp(HOOP_X + this.activeShotMoveDir * (boomDunk ? 0.75 : shotType === 'dunk' ? 0.9 : 2.5), 18, 32),
            y: clamp(
              boomDunk ? HOOP_Y + 1.2 : Math.min(active.pos.y, HOOP_Y + (shotType === 'dunk' ? 1.5 : 2.2)),
              BACKBOARD_Y + 0.85,
              11.5
            ),
          };
        } else if (shotType === 'floater') {
          const dH = Math.max(1, Math.hypot(HOOP_X - active.pos.x, HOOP_Y - active.pos.y));
          this.shotGlideTarget = {
            x: clamp(active.pos.x + ((HOOP_X - active.pos.x) / dH) * 2.8, 12, 38),
            y: clamp(active.pos.y + ((HOOP_Y - active.pos.y) / dH) * 2.8, 7.5, 16.0),
          };
        } else {
          this.shotGlideTarget = null;
        }
      }
    }

    if (this.shotMeter.active && holder?.id === active.id) {
      this.shotMeter.progress += dt * this.shotMeter.speed;
      active.gatherProgress = clamp(this.shotMeter.progress / this.shotMeter.greenCenter, 0, 1);

      // Moving gather glide toward rim & airborne takeoff leap!
      const isFinishing =
        this.activeShotType === 'layup' ||
        this.activeShotType === 'dunk' ||
        this.activeShotType === 'floater';
      if (isFinishing && this.shotGlideTarget) {
        const gx = this.shotGlideTarget.x - active.pos.x;
        const gy = this.shotGlideTarget.y - active.pos.y;
        const gd = Math.hypot(gx, gy);
        if (gd > 0.35) {
          const gSpd = this.activeShotType === 'dunk' ? 14.5 : this.activeShotType === 'layup' ? 12.2 : 8.8;
          stepPlayerVelocity(active, gx / gd, gy / gd, gSpd, dt, {
            accelScale: 2.2,
            decelScale: 2.0,
            turnPenalty: false,
          });
          const nextX = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
          const minFinishY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.8;
          const prevX = active.pos.x;
          const prevY = active.pos.y;
          active.pos.x = nextX;
          active.pos.y = clamp(active.pos.y + active.vel.y * dt, minFinishY, COURT_LENGTH - 1.8);
          advanceStrideByDistance(active, prevX, prevY);
          active.bodyFacing = rimYaw;
        }
        // Trigger early soaring takeoff so driver is airborne before release!
        const takeoffAt = this.activeShotType === 'layup' || this.activeShotType === 'dunk' ? 0.08 : 0.24;
        if (this.shotMeter.progress >= takeoffAt && active.jumpZ === 0 && active.jumpVel === 0) {
          const boomDunk =
            this.activeShotType === 'dunk' &&
            active.roster.biometrics.heightInches <= 75 &&
            active.roster.attributes.driveFinish >= 88;
          active.jumpVel = boomDunk
            ? 13.8
            : this.activeShotType === 'dunk' ? 13.2 : this.activeShotType === 'layup' ? 11.8 : 9.4;
        }
      } else {
        stepPlayerVelocity(active, 0, 0, 0, dt);
        const prevX = active.pos.x;
        const prevY = active.pos.y;
        const nextX = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        const minDriveY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.0;
        active.pos.x = nextX;
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, minDriveY, COURT_LENGTH - 1.8);
        advanceStrideByDistance(active, prevX, prevY);
        active.bodyFacing += wrapDiff(rimYaw, active.bodyFacing) * (1 - Math.exp(-24 * dt));
      }

      if (
        input.shootJustReleased ||
        (!input.shootHeld && this.shotMeter.progress > 0.12) ||
        this.shotMeter.progress >= 1.0
      ) {
        const ev = this.evaluateShot(active, def);
        const diff = Math.abs(this.shotMeter.progress - this.shotMeter.greenCenter);
        let q: 'green' | 'good' | 'early' | 'late' = 'late';
        if (diff <= this.shotMeter.greenWidth * 0.5) q = 'green';
        else if (diff <= this.shotMeter.greenWidth * 1.15) q = 'good';
        else if ((this.activeShotType === 'layup' || this.activeShotType === 'dunk') && this.shotMeter.progress < 0.35) {
          // Generous quick-tap mobile layup/dunk finish instead of punishing quick taps!
          q = 'good';
        } else if (this.shotMeter.progress < this.shotMeter.greenCenter) q = 'early';

        this.shotMeter.active = false;
        this.shotMeter.releaseQuality = q;
        this.shotMeter.feedbackText =
          q === 'green' ? 'GREEN!' : q === 'good' ? 'GOOD' : q === 'early' ? 'EARLY' : 'LATE';
        this.shotMeter.feedbackTimer = 1.25;
        this.launchShot(active, q, ev, this.activeShotType);
      }
    }

    // 3. Coordinated off-ball motion offense & screens
    this.stepOffBallOffense(off, def, active, dt, true);

    // 4. AI Defenders
    this.stepAIDefenders(def, off, dt);
  }

  private stepOffBallOffense(
    off: CourtPlayer3D[],
    _def: CourtPlayer3D[],
    holder: CourtPlayer3D,
    dt: number,
    isUserOffense: boolean
  ): void {
    const holderSpeed = Math.hypot(holder.vel.x, holder.vel.y);
    const holderRimDist = Math.hypot(holder.pos.x - HOOP_X, holder.pos.y - HOOP_Y);
    const dotDrive =
      holderSpeed > 1
        ? (holder.vel.x * (HOOP_X - holder.pos.x) + holder.vel.y * (HOOP_Y - holder.pos.y)) /
          (holderSpeed * Math.max(1, holderRimDist))
        : 0;
    const handlerDrivingPaint =
      (holderSpeed > 6.5 && dotDrive > 0.35 && holderRimDist < 19.0) ||
      (isUserOffense && this.shotMeter.active);

    if (this.offBallAction.type === 'none' && !this.ball.inFlight) {
      if (!handlerDrivingPaint) {
        this.offBallCooldown -= dt;
        if (this.offBallCooldown <= 0) {
          const hasChristian = off.some((p) => p.roster.id.includes('cu_44_christian'));
          const seq: ('post_away' | 'pindown_flare' | 'backdoor_45')[] = hasChristian
            ? ['post_away', 'pindown_flare', 'post_away', 'backdoor_45']
            : ['post_away', 'backdoor_45', 'pindown_flare'];
          const next = seq[this.offBallCycleIdx % seq.length];
          this.offBallCycleIdx += 1;
          this.startOffBallAction(next, off, holder, false);
        }
      }
    } else if (
      this.offBallAction.type !== 'none' &&
      this.offBallAction.type !== 'ball_screen' &&
      handlerDrivingPaint &&
      this.offBallAction.elapsed < 0.5
    ) {
      this.offBallAction.type = 'none';
      this.playTargetId = null;
      this.offBallCooldown = 0.85;
      for (const p of off) p.screenActive = false;
    }

    const act = this.offBallAction;
    if (this.ball.flightType === 'shot') {
      this.playTargetId = null;
    }
    if (act.type !== 'none') {
      act.elapsed += dt;
      if (act.elapsed >= act.duration) {
        act.type = 'none';
        act.cutterId = null;
        act.screenerId = null;
        this.playTargetId = null;
        this.offBallCooldown = isUserOffense ? 1.8 : 1.0;
        for (const p of off) {
          p.screenActive = false;
          if (p.moveType === 'screen') p.moveType = 'idle';
        }
      }
    }

    const bSide = act.ballSide;
    const spacers = off.filter(
      (p) => p.id !== holder.id && p.id !== act.cutterId && p.id !== act.screenerId
    );

    for (let i = 0; i < off.length; i++) {
      const m = off[i];
      if (m.id === holder.id) continue;

      const base = OFFENSE_SPOTS[i];
      let targetX = clamp(
        base.x + (holder.pos.x - HOOP_X) * 0.14 + Math.sin(this.simTime * 1.35 + i * 1.9) * 1.4,
        3.0,
        COURT_WIDTH - 3.0
      );
      let targetY = clamp(
        base.y + (handlerDrivingPaint ? -1.4 : 0) + Math.cos(this.simTime * 1.1 + i * 2.1) * 1.1,
        5.0,
        33.5
      );
      let moveSpd = 6.8;
      let wantsScreen = false;
      let wantsCut = false;

      if (act.type === 'post_away') {
        const cutter = m.id === act.cutterId;
        const screener = m.id === act.screenerId;
        const screenerObj = off.find((p) => p.id === act.screenerId);
        const screenSpotX = clamp(HOOP_X - bSide * 3.8, 12, 38);
        const screenSpotY = 10.4;
        const postTargetX = clamp(HOOP_X + bSide * 4.4, 16, 34);
        const postTargetY = 7.0;
        const screenerDist = screenerObj
          ? dist2D(screenerObj.pos, { x: screenSpotX, y: screenSpotY })
          : 0;
        const screenerReady = screenerDist < 3.8 || act.elapsed >= 1.65;
        if (cutter) {
          if (!screenerReady && act.elapsed < 2.2) {
            targetX = clamp(HOOP_X - bSide * 8.2, 8, 42);
            targetY = 8.4;
            moveSpd = 10.5;
            wantsCut = true;
          } else {
            targetX = postTargetX;
            targetY = postTargetY;
            moveSpd = act.elapsed < 2.85 ? 13.4 : 9.0;
            wantsCut = act.elapsed < 2.85;
            if (!this.ball.inFlight && act.elapsed >= 1.6) {
              this.playTargetId = m.id;
              if (!act.announcedOpen && dist2D(m.pos, { x: postTargetX, y: postTargetY }) < 5.0) {
                act.announcedOpen = true;
                this.pushCallout(
                  `#${m.roster.jersey} POST OPEN!`,
                  '#34d399',
                  { x: m.pos.x, y: m.pos.y, z: 7.8 },
                  'Post Away Seal'
                );
              }
            }
          }
        } else if (screener) {
          if (act.elapsed < 2.9) {
            targetX = screenSpotX;
            targetY = screenSpotY;
            moveSpd = 14.5;
            wantsScreen = dist2D(m.pos, { x: screenSpotX, y: screenSpotY }) < 1.8;
          } else {
            targetX = clamp(HOOP_X - bSide * 12.5, 6, 44);
            targetY = 15.0;
            moveSpd = 9.6;
          }
        } else {
          const sIdx = spacers.indexOf(m);
          targetX = clamp(HOOP_X + (sIdx === 0 ? bSide * 18.0 : -bSide * 17.0), 4.5, 45.5);
          targetY = sIdx === 0 ? 24.5 : 25.0;
          moveSpd = 7.4;
        }
      } else if (act.type === 'backdoor_45') {
        if (m.id === act.cutterId) {
          if (act.elapsed < 1.35) {
            targetX = clamp(HOOP_X - bSide * 3.0, 14, 36);
            targetY = 7.6;
            moveSpd = 12.6;
            wantsCut = true;
            this.playTargetId = m.id;
          } else {
            targetX = clamp(HOOP_X - bSide * 19.5, 4.0, 46.0);
            targetY = 8.0;
            moveSpd = 9.6;
          }
        } else if (i === (bSide > 0 ? 3 : 4)) {
          targetX = clamp(HOOP_X - bSide * 16.0, 4.5, 45.5);
          targetY = 23.5;
          moveSpd = 7.8;
        }
      } else if (act.type === 'pindown_flare') {
        if (m.id === act.screenerId) {
          targetX = clamp(HOOP_X - bSide * 12.0, 6, 44);
          targetY = 15.2;
          moveSpd = 10.6;
          wantsScreen = act.elapsed >= 0.65 && act.elapsed < 1.85;
        } else if (m.id === act.cutterId) {
          targetX = clamp(HOOP_X - bSide * 15.5, 5, 45);
          targetY = 24.8;
          moveSpd = 11.4;
          wantsCut = act.elapsed < 2.1;
          if (act.elapsed >= 1.2 && act.elapsed < 2.7) this.playTargetId = m.id;
        }
      } else if (act.type === 'ball_screen' && m.id === act.screenerId) {
        if (act.elapsed < 1.95) {
          targetX = clamp(holder.pos.x + (holder.activeDribbleHand === 'L' ? -2.4 : 2.4), 4, 46);
          targetY = clamp(holder.pos.y - 1.8, 6, 38);
          moveSpd = 13.0;
          wantsScreen = dist2D(m.pos, { x: targetX, y: targetY }) < 1.8;
        } else {
          targetX = clamp(HOOP_X + bSide * 2.5, 14, 36);
          targetY = 7.8;
          moveSpd = 12.2;
          wantsCut = true;
          this.playTargetId = m.id;
        }
      }

      m.screenActive = wantsScreen;
      const steer = wantsScreen
        ? { tx: targetX, ty: targetY }
        : computeAvoidanceSteer(m, targetX, targetY, this.getAllPlayers());
      const dx = steer.tx - m.pos.x;
      const dy = steer.ty - m.pos.y;
      const d = Math.hypot(dx, dy);
      if (d > 0.45 && !wantsScreen) {
        const arriveSpd = d < 2.4 ? Math.max(2.2, moveSpd * (d / 2.4)) : moveSpd;
        stepPlayerVelocity(m, dx / d, dy / d, arriveSpd, dt, { accelScale: 1.2 });
        const prevX = m.pos.x;
        const prevY = m.pos.y;
        m.pos.x = clamp(m.pos.x + m.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        m.pos.y = clamp(m.pos.y + m.vel.y * dt, 4.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(m, prevX, prevY);
        m.bodyFacing =
          this.ball.flightType === 'shot' && Math.hypot(m.vel.x, m.vel.y) < 2.6
            ? this.getRimYaw(m)
            : Math.hypot(m.vel.x, m.vel.y) > 0.8
              ? Math.atan2(m.vel.x, m.vel.y)
              : m.bodyFacing;
        if (m.moveTimer <= 0) m.moveType = d > 2.2 && moveSpd >= 11 ? 'cut' : 'idle';
      } else {
        stepPlayerVelocity(m, 0, 0, 0, dt);
        const prevX = m.pos.x;
        const prevY = m.pos.y;
        m.pos.x = clamp(m.pos.x + m.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        m.pos.y = clamp(m.pos.y + m.vel.y * dt, 4.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(m, prevX, prevY);
        m.bodyFacing =
          this.ball.flightType === 'shot'
            ? this.getRimYaw(m)
            : Math.atan2(holder.pos.x - m.pos.x, holder.pos.y - m.pos.y);
        if (wantsScreen) m.moveType = 'screen';
        else if (wantsCut) m.moveType = 'cut';
        else if (m.moveTimer <= 0 && m.moveType === 'screen') m.moveType = 'idle';
      }
      m.facing = this.getRimYaw(m);
    }
  }

  private applyScreenImpedance(
    d: CourtPlayer3D,
    targetOff: CourtPlayer3D,
    off: CourtPlayer3D[]
  ): number {
    if ((this.postSealGraceMap.get(targetOff.id) ?? 0) > 0) return 0.32;
    let slow = 1.0;
    for (const s of off) {
      if (!s.screenActive || s.id === targetOff.id) continue;
      const dx = d.pos.x - s.pos.x;
      const dy = d.pos.y - s.pos.y;
      const distS = Math.hypot(dx, dy);
      if (distS < 3.4) {
        slow = Math.min(slow, 0.18);
        if (distS < 2.05) {
          const nx = distS > 0.01 ? dx / distS : 1;
          const ny = distS > 0.01 ? dy / distS : 0;
          d.pos.x = clamp(s.pos.x + nx * 2.05, 1.8, COURT_WIDTH - 1.8);
          d.pos.y = clamp(s.pos.y + ny * 2.05, 4.2, COURT_LENGTH - 1.8);
        }
      }
    }
    return slow;
  }

  private stepUserDefense(dt: number, input: HumanInput3D): void {
    const off = this.awayTeam;
    const def = this.homeTeam;
    const holder =
      this.findPlayer(this.ball.holderId) ??
      (this.ball.flightType === 'shot' &&
      this.shooterAtRelease &&
      off.some((p) => p.id === this.shooterAtRelease?.id)
        ? this.shooterAtRelease
        : off[0]);

    // Auto-select closest defender if none selected
    if (!this.controlledPlayerId || !this.controlledPlayerId.startsWith('home_')) {
      this.controlledPlayerId = def[0].id;
    }

    if (input.switchDefPressed) {
      let best = def[0];
      let bestD = 999;
      for (const p of def) {
        const dd = dist2D(p.pos, holder.pos);
        if (dd < bestD) {
          bestD = dd;
          best = p;
        }
      }
      this.controlledPlayerId = best.id;
    }

    const activeDef = this.findPlayer(this.controlledPlayerId) ?? def[0];

    // User moves active defender!
    const speedFt = 11.4 + (activeDef.roster.attributes.speed - 65) * 0.14;
    const sprintMult = input.sprint ? 1.24 : 1.0;
    const mag = Math.hypot(input.moveX, input.moveY);
    if (mag > 0.06) {
      const nx = input.moveX / Math.max(1, mag);
      const ny = input.moveY / Math.max(1, mag);
      stepPlayerVelocity(activeDef, nx, ny, speedFt * sprintMult, dt, {
        sprinting: input.sprint,
        turnPenalty: true,
      });
      const prevX = activeDef.pos.x;
      const prevY = activeDef.pos.y;
      activeDef.pos.x = clamp(activeDef.pos.x + activeDef.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
      activeDef.pos.y = clamp(activeDef.pos.y + activeDef.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
      advanceStrideByDistance(activeDef, prevX, prevY);
    } else {
      stepPlayerVelocity(activeDef, 0, 0, 0, dt);
      const prevX = activeDef.pos.x;
      const prevY = activeDef.pos.y;
      activeDef.pos.x = clamp(activeDef.pos.x + activeDef.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
      activeDef.pos.y = clamp(activeDef.pos.y + activeDef.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
      advanceStrideByDistance(activeDef, prevX, prevY);
    }
    if (this.ball.flightType === 'shot') {
      activeDef.facing = this.getRimYaw(activeDef);
      activeDef.bodyFacing =
        mag > 0.06 && Math.hypot(activeDef.vel.x, activeDef.vel.y) > 1.2
          ? Math.atan2(activeDef.vel.x, activeDef.vel.y)
          : activeDef.facing;
    } else {
      activeDef.facing = Math.atan2(holder.pos.x - activeDef.pos.x, holder.pos.y - activeDef.pos.y);
      activeDef.bodyFacing = activeDef.facing;
    }

    // Block / vertical contest leap!
    if ((input.blockPressed || input.shootJustPressed) && activeDef.jumpZ === 0) {
      const distToHolder = dist2D(activeDef.pos, holder.pos);
      const holderSpeed = Math.hypot(holder.vel.x, holder.vel.y);
      if (
        this.foulCooldown <= 0 &&
        !this.ball.inFlight &&
        distToHolder < 2.35 &&
        (holderSpeed > 6.5 || holder.moveType === 'layup' || holder.moveType === 'dunk' || holder.moveType === 'jumpshot')
      ) {
        const crashChance = isKnockdownEnforcer(activeDef.roster) ? 0.48 : 0.24;
        if (this.rand() < crashChance) {
          this.commitFoul(activeDef, holder);
          return;
        }
      }
      activeDef.jumpVel = 12.0 + (activeDef.roster.attributes.interiorDef - 65) * 0.07;
      activeDef.moveType = 'contest';
      activeDef.moveTimer = 0.65;
      this.soundQueue.push({ type: 'squeak', intensity: 0.7 });
    }

    // Steal swipe (with real reach-in foul risk — Kevin & Omar send drivers flying!)
    if (input.stealPressed && activeDef.stealCooldown <= 0 && !this.ball.inFlight) {
      activeDef.stealCooldown = 0.9;
      activeDef.moveType = 'steal';
      activeDef.moveTimer = 0.35;
      const d = dist2D(activeDef.pos, holder.pos);
      if (d < 4.6) {
        const stealChance = clamp(0.18 + (activeDef.roster.attributes.perimeterDef - holder.roster.attributes.ballHandle) * 0.01 + 0.14, 0.12, 0.55);
        if (this.rand() < stealChance) {
          this.defensiveSteals += 1;
          const ds = this.ensureStat(activeDef);
          if (ds) ds.stl += 1;
          this.soundQueue.push({ type: 'steal', intensity: 1 });
          const isMoAtef = activeDef.roster.id.includes('pk_22_mohammed');
          this.lastOutcome = `${activeDef.roster.shortName} RIPPED THE BALL!`;
          this.pushCallout(
            isMoAtef ? 'MO ATEF: "GAME 7!!"' : 'STEAL!',
            '#22d3ee',
            { x: activeDef.pos.x, y: activeDef.pos.y, z: 8 }
          );
          this.ball.holderId = activeDef.id;
          this.ball.inFlight = false;
          this.ball.flightType = 'none';
          this.enterResetTransition(activeDef.id.startsWith('home_') || !this.twoWayMode, 1.65);
          return;
        }
        if (this.foulCooldown <= 0 && d < 3.6) {
          const foulProb = isKnockdownEnforcer(activeDef.roster) ? 0.55 : d < 2.5 ? 0.42 : 0.28;
          if (this.rand() < foulProb) {
            this.commitFoul(activeDef, holder);
            return;
          }
        }
      }
      this.soundQueue.push({ type: 'pass', intensity: 0.45 });
    }

    // AI teammates guard their assignments
    for (const d of def) {
      if (d.id === activeDef.id) continue;
      const targetOff = off[d.assignmentIdx] ?? off[0];
      const dx = HOOP_X - targetOff.pos.x;
      const dy = HOOP_Y - targetOff.pos.y;
      const len = Math.max(1, Math.hypot(dx, dy));
      const tx = targetOff.pos.x + (dx / len) * 4.4;
      const ty = targetOff.pos.y + (dy / len) * 4.4;
      const steer = computeAvoidanceSteer(
        d,
        tx,
        ty,
        [...off, ...def],
        new Set([targetOff.id])
      );
      const mx = steer.tx - d.pos.x;
      const my = steer.ty - d.pos.y;
      const md = Math.hypot(mx, my);
      if (md > 0.6) {
        const spdMult = this.applyScreenImpedance(d, targetOff, off);
        stepPlayerVelocity(d, mx / md, my / md, 8.5 * spdMult, dt, { accelScale: 1.15 });
        const prevX = d.pos.x;
        const prevY = d.pos.y;
        d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(d, prevX, prevY);
      } else {
        stepPlayerVelocity(d, 0, 0, 0, dt);
        const prevX = d.pos.x;
        const prevY = d.pos.y;
        d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(d, prevX, prevY);
      }
      if (this.ball.flightType === 'shot') {
        d.facing = this.getRimYaw(d);
        if (Math.hypot(d.vel.x, d.vel.y) < 1.2) {
          d.bodyFacing = d.facing;
        }
      } else {
        d.facing = Math.atan2(targetOff.pos.x - d.pos.x, targetOff.pos.y - d.pos.y);
        d.bodyFacing = d.facing;
      }
    }
    this.stepAIShotContests(def, activeDef.id);

    // Coordinated CPU off-ball motion offense & screens
    this.stepOffBallOffense(off, def, holder, dt, false);

    // AI Opponent Offense attacks with live hesis, crossovers & drive-and-kick passing reads!
    if (!this.ball.inFlight) {
      this.aiShotDelay -= dt;
      this.aiDecisionTimer -= dt;
      this.aiMoveTimer -= dt;
      holder.sizeupPhase += dt * 2.8;

      if (this.aiMoveTimer <= 0 && holder.moveTimer <= 0) {
        this.aiMoveTimer = 1.3 + this.rand() * 1.1;
        const rMove = this.rand();
        const nextHand: 'L' | 'R' = holder.activeDribbleHand === 'L' ? 'R' : 'L';
        holder.prevDribbleHand = holder.activeDribbleHand;
        if (rMove < 0.38) {
          holder.moveType = 'hesi';
          holder.moveDuration = 0.56;
          holder.moveTimer = 0.56;
        } else if (rMove < 0.72) {
          holder.moveType = rMove < 0.55 ? 'crossover' : 'between_legs';
          holder.moveDuration = 0.40;
          holder.moveTimer = 0.40;
          holder.moveDir = nextHand === 'L' ? 1 : -1;
          this.ball.crossFromHand = holder.prevDribbleHand;
          this.ball.crossToHand = nextHand;
        } else {
          holder.moveType = 'stepback';
          holder.moveDuration = 0.44;
          holder.moveTimer = 0.44;
        }
      }

      if (
        (holder.moveType === 'crossover' || holder.moveType === 'between_legs') &&
        holder.moveDuration > 0.01
      ) {
        const mt = clamp(1 - holder.moveTimer / holder.moveDuration, 0, 1);
        if (mt >= 0.45 && mt - dt / holder.moveDuration < 0.45) {
          holder.activeDribbleHand = holder.activeDribbleHand === 'R' ? 'L' : 'R';
        }
      }

      const driveDir = this.simTime % 3.6 < 1.8 ? -1 : 1;
      const openLane = dist2D(activeDef.pos, holder.pos) > 4.4 || activeDef.frozenTimer > 0;
      const wantsDrive =
        openLane &&
        (holder.roster.attributes.driveFinish >= holder.roster.attributes.threePoint + 4 ||
          this.aiShotDelay < 1.8);
      const tx = wantsDrive
        ? clamp(HOOP_X + driveDir * 1.35, 21, 29)
        : clamp(HOOP_X + driveDir * 11.5, 7, COURT_WIDTH - 7);
      const ty = wantsDrive
        ? HOOP_Y + 1.35
        : clamp(18.5 + Math.sin(this.simTime * 0.8) * 5.5, 14.5, 26.5);
      const dmx = tx - holder.pos.x;
      const dmy = ty - holder.pos.y;
      const dl = Math.hypot(dmx, dmy);
      const aiSpd = holder.moveType === 'hesi' ? 2.6 : wantsDrive ? 9.6 : 6.2;
      if (dl > 1.2) {
        stepPlayerVelocity(holder, dmx / dl, dmy / dl, aiSpd, dt, { turnPenalty: true });
        const prevX = holder.pos.x;
        const prevY = holder.pos.y;
        holder.pos.x = clamp(holder.pos.x + holder.vel.x * dt, 2.5, COURT_WIDTH - 2.5);
        holder.pos.y = clamp(holder.pos.y + holder.vel.y * dt, 4.0, COURT_LENGTH - 3.0);
        advanceStrideByDistance(holder, prevX, prevY);
        holder.bodyFacing = Math.hypot(holder.vel.x, holder.vel.y) > 0.8 ? Math.atan2(holder.vel.x, holder.vel.y) : holder.bodyFacing;
      }
      holder.facing = Math.atan2(HOOP_X - holder.pos.x, HOOP_Y - holder.pos.y);

      if (this.playTargetId && this.passCountThisPossession < 4) {
        const pt = off.find((p) => p.id === this.playTargetId && p.id !== holder.id);
        if (pt) {
          const minD = Math.min(...def.map((dd) => dist2D(pt.pos, dd.pos)));
          if (minD >= 3.6) this.aiDecisionTimer = Math.min(this.aiDecisionTimer, 0.25);
        }
      }
      if (this.aiDecisionTimer <= 0) {
        const holderEv = this.evaluateShot(holder, def);
        let bestMate: CourtPlayer3D | null = null;
        let bestMateEv = holderEv;
        for (const m of off) {
          if (m.id === holder.id) continue;
          const evM = this.evaluateShot(m, def);
          const isPlayOpen =
            m.id === this.playTargetId &&
            Math.min(...def.map((dd) => dist2D(m.pos, dd.pos))) >= 3.6;
          if (isPlayOpen || evM.makeProb > bestMateEv.makeProb) {
            bestMate = m;
            bestMateEv = evM;
            if (isPlayOpen) break;
          }
        }
        const hitOpenPlay =
          bestMate !== null &&
          bestMate.id === this.playTargetId &&
          Math.min(...def.map((dd) => dist2D(bestMate.pos, dd.pos))) >= 3.6;
        if (
          bestMate &&
          this.passCountThisPossession < 4 &&
          (hitOpenPlay ||
            bestMateEv.makeProb > holderEv.makeProb + 0.09 ||
            (holderEv.contestPct >= 48 && bestMateEv.contestPct < 28))
        ) {
          this.initiatePass(holder, bestMate);
          this.aiDecisionTimer = 1.15 + this.rand() * 0.65;
        } else if (holderEv.makeProb >= 0.36 || this.shotClock < 6 || this.aiShotDelay <= 0) {
          let aiType = this.classifyShotType(holder, holder.vel, holderEv.distanceFt < 10.5);
          if (aiType === 'dunk' && holderEv.distanceFt > 3.4) {
            aiType = 'layup';
          }
          this.launchShot(holder, 'ai', holderEv, aiType);
          this.aiShotDelay = 3.2 + this.rand() * 2.0;
          this.aiDecisionTimer = 1.4;
        } else {
          this.aiDecisionTimer = 0.8 + this.rand() * 0.5;
        }
      }
    } else {
      // stepOffBallOffense already integrated every off-ball teammate !== holder, so only integrate holder here!
      if (holder.jumpZ > 0.05) {
        const drag = Math.exp(-1.8 * dt);
        holder.vel.x *= drag;
        holder.vel.y *= drag;
        const nextX = clamp(holder.pos.x + holder.vel.x * dt, 2.0, COURT_WIDTH - 2.0);
        const minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.5;
        holder.pos.x = nextX;
        holder.pos.y = clamp(holder.pos.y + holder.vel.y * dt, minY, COURT_LENGTH - 1.8);
      } else {
        stepPlayerVelocity(holder, 0, 0, 0, dt);
        const prevX = holder.pos.x;
        const prevY = holder.pos.y;
        const nextX = clamp(holder.pos.x + holder.vel.x * dt, 2.0, COURT_WIDTH - 2.0);
        const minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.5;
        holder.pos.x = nextX;
        holder.pos.y = clamp(holder.pos.y + holder.vel.y * dt, minY, COURT_LENGTH - 1.8);
        advanceStrideByDistance(holder, prevX, prevY);
      }
      if (this.ball.flightType === 'shot' || holder.followThroughTimer > 0) {
        const rYaw = this.getRimYaw(holder);
        holder.facing = rYaw;
        holder.bodyFacing = rYaw;
        holder.leanAngle *= 0.8;
      }
      if (
        this.shooterAtRelease &&
        this.shooterAtRelease.id !== holder.id &&
        this.shooterAtRelease.followThroughTimer > 0 &&
        off.some((p) => p.id === this.shooterAtRelease?.id)
      ) {
        const rYaw = this.getRimYaw(this.shooterAtRelease);
        this.shooterAtRelease.facing = rYaw;
        this.shooterAtRelease.bodyFacing = rYaw;
        this.shooterAtRelease.leanAngle *= 0.8;
      }
    }
  }

  private stepLooseRebound(dt: number, input: HumanInput3D): void {
    const active = this.findPlayer(this.controlledPlayerId) ?? this.homeTeam[0];
    const mag = Math.hypot(input.moveX, input.moveY);
    const ballDx = this.ball.pos.x - active.pos.x;
    const ballDy = this.ball.pos.y - active.pos.y;
    const ballYaw = Math.hypot(ballDx, ballDy) > 0.4 ? Math.atan2(ballDx, ballDy) : this.getRimYaw(active);
    if (active.followThroughTimer > 0.25) {
      stepPlayerVelocity(active, 0, 0, 0, dt);
      const prevX = active.pos.x;
      const prevY = active.pos.y;
      const nextX = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
      const minY = Math.abs(nextX - HOOP_X) < 4.5 ? BACKBOARD_Y + 0.65 : 2.0;
      active.pos.x = nextX;
      active.pos.y = clamp(active.pos.y + active.vel.y * dt, minY, COURT_LENGTH - 1.8);
      advanceStrideByDistance(active, prevX, prevY);
      const rYaw = this.getRimYaw(active);
      active.facing = rYaw;
      active.bodyFacing = rYaw;
    } else {
      if (mag > 0.06) {
        const sp = 12.2;
        stepPlayerVelocity(active, input.moveX / Math.max(1, mag), input.moveY / Math.max(1, mag), sp, dt);
        const prevX = active.pos.x;
        const prevY = active.pos.y;
        active.pos.x = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
        advanceStrideByDistance(active, prevX, prevY);
      } else {
        stepPlayerVelocity(active, 0, 0, 0, dt);
        const prevX = active.pos.x;
        const prevY = active.pos.y;
        active.pos.x = clamp(active.pos.x + active.vel.x * dt, 1.5, COURT_WIDTH - 1.5);
        active.pos.y = clamp(active.pos.y + active.vel.y * dt, 2.0, COURT_LENGTH - 1.8);
        advanceStrideByDistance(active, prevX, prevY);
      }
      active.facing = ballYaw;
      active.bodyFacing =
        mag > 0.06 && Math.hypot(active.vel.x, active.vel.y) > 1.2
          ? Math.atan2(active.vel.x, active.vel.y)
          : ballYaw;
    }
    if ((input.reboundPressed || input.blockPressed || input.shootJustPressed) && active.jumpZ === 0) {
      active.jumpVel = 12.5;
      active.moveType = 'rebound';
      active.moveTimer = 0.65;
    }

    // Proximity-only spaced rebound crashing (closest 2 AI per team within 16.5 ft)
    const all = this.getAllPlayers();
    const ballPos2D = { x: this.ball.pos.x, y: this.ball.pos.y };
    const homeCrashers = this.homeTeam
      .filter((p) => p.id !== active.id)
      .sort((a, b) => dist2D(a.pos, ballPos2D) - dist2D(b.pos, ballPos2D))
      .slice(0, 2)
      .filter((p) => dist2D(p.pos, ballPos2D) <= 16.5)
      .map((p) => p.id);
    const awayCrashers = this.awayTeam
      .filter((p) => p.id !== active.id)
      .sort((a, b) => dist2D(a.pos, ballPos2D) - dist2D(b.pos, ballPos2D))
      .slice(0, 2)
      .filter((p) => dist2D(p.pos, ballPos2D) <= 16.5)
      .map((p) => p.id);
    const crashSet = new Set([...homeCrashers, ...awayCrashers]);
    let airborneAI = all.filter((q) => q.id !== active.id && q.jumpZ > 0.1).length;

    for (const p of all) {
      if (p.id === active.id) continue;
      const dBall = dist2D(p.pos, ballPos2D);
      if (crashSet.has(p.id)) {
        const angle = p.slotIndex * 1.25 + (p.id.startsWith('home_') ? 0.2 : 0.85);
        const targetX = clamp(this.ball.pos.x + Math.cos(angle) * 1.65, 2.0, COURT_WIDTH - 2.0);
        const targetY = clamp(this.ball.pos.y + Math.sin(angle) * 1.65, 2.5, COURT_LENGTH - 2.0);
        const dx = targetX - p.pos.x;
        const dy = targetY - p.pos.y;
        const d = Math.hypot(dx, dy);
        if (d > 0.6) {
          const sp = 8.4 + (p.roster.attributes.rebounding - 60) * 0.08;
          stepPlayerVelocity(p, dx / d, dy / d, sp, dt);
          const prevX = p.pos.x;
          const prevY = p.pos.y;
          p.pos.x = clamp(p.pos.x + p.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
          p.pos.y = clamp(p.pos.y + p.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(p, prevX, prevY);
          p.bodyFacing = Math.hypot(p.vel.x, p.vel.y) > 0.8 ? Math.atan2(p.vel.x, p.vel.y) : p.bodyFacing;
        } else {
          stepPlayerVelocity(p, 0, 0, 0, dt);
          const prevX = p.pos.x;
          const prevY = p.pos.y;
          p.pos.x = clamp(p.pos.x + p.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
          p.pos.y = clamp(p.pos.y + p.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
          advanceStrideByDistance(p, prevX, prevY);
        }
        p.facing =
          p.followThroughTimer > 0
            ? this.getRimYaw(p)
            : Math.atan2(this.ball.pos.x - p.pos.x, this.ball.pos.y - p.pos.y);
        if (p.followThroughTimer > 0 || d <= 2.2) {
          p.bodyFacing = p.facing;
        }

        if (
          airborneAI < 2 &&
          this.ball.vel.z <= 2.0 &&
          this.ball.pos.z <= 10.6 &&
          this.ball.pos.z >= 5.2 &&
          dBall <= 3.5 &&
          p.jumpZ === 0 &&
          this.rand() < 0.14 + Math.max(0, p.roster.attributes.rebounding - 70) * 0.003
        ) {
          p.jumpVel = 10.5;
          p.moveType = 'rebound';
          p.moveDuration = 0.56;
          p.moveTimer = 0.56;
          airborneAI += 1;
        }
      } else {
        stepPlayerVelocity(p, 0, 0, 0, dt);
        const prevX = p.pos.x;
        const prevY = p.pos.y;
        p.pos.x = clamp(p.pos.x + p.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        p.pos.y = clamp(p.pos.y + p.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(p, prevX, prevY);
        p.facing =
          p.followThroughTimer > 0
            ? this.getRimYaw(p)
            : Math.atan2(this.ball.pos.x - p.pos.x, this.ball.pos.y - p.pos.y);
        p.bodyFacing = p.facing;
      }
    }

    // Grab loose rebound once within vertical reach (after post-block pickup cooldown)!
    if (this.loosePickupCooldown <= 0 && this.ball.pos.z < 11.2 && this.ball.vel.z < 5.0) {
      let winner: CourtPlayer3D | null = null;
      let bestScore = 999;
      for (const p of all) {
        const reach = getStandingReachFt(p.roster.biometrics.heightInches) + p.jumpZ;
        const dd = dist2D(p.pos, { x: this.ball.pos.x, y: this.ball.pos.y });
        if (dd < 2.6 && this.ball.pos.z <= reach + 1.0) {
          const score = dd - p.jumpZ * 0.35 - (p.roster.attributes.rebounding - 70) * 0.025;
          if (score < bestScore) {
            bestScore = score;
            winner = p;
          }
        }
      }
      if (winner) {
        this.totalRebounds += 1;
        const ws = this.ensureStat(winner);
        if (ws) ws.reb += 1;
        const homeWon = winner.id.startsWith('home_');
        const isSpider = winner.roster.id.includes('pk_10_spider');
        this.lastOutcome = isSpider
          ? `${winner.roster.shortName} SNATCHED IT!`
          : `${winner.roster.shortName} Board!`;
        this.pushCallout(
          isSpider ? '🕷️ SPIDER ON THE GLASS!' : 'BOARD!',
          homeWon ? '#38bdf8' : '#fbbf24',
          { x: winner.pos.x, y: winner.pos.y, z: 8 }
        );
        this.ball.holderId = winner.id;
        this.ball.inFlight = false;
        this.ball.flightType = 'none';
        this.enterResetTransition(homeWon || !this.twoWayMode, 1.65);
      }
    }
  }

  private stepAIDefenders(def: CourtPlayer3D[], off: CourtPlayer3D[], dt: number): void {
    const scheme = this.defenseScheme;
    for (let i = 0; i < def.length; i++) {
      const d = def[i];
      if (d.frozenTimer > 0) continue;
      const targetOff = off[d.assignmentIdx] ?? off[i];
      const home = DEFENSE_HOME_SPOTS[i];
      const gap = scheme === 'drop_pack' ? (i === 4 ? 10.0 : 6.2) : scheme === 'switch_pressure' ? 3.2 : 4.5;
      let tx = targetOff.pos.x;
      let ty = targetOff.pos.y;
      const dxR = HOOP_X - tx;
      const dyR = HOOP_Y - ty;
      const len = Math.max(1, Math.hypot(dxR, dyR));
      tx += (dxR / len) * gap;
      ty += (dyR / len) * gap;

      if (scheme === 'zone_23') {
        tx = home.x * 0.6 + tx * 0.4;
        ty = home.y * 0.6 + ty * 0.4;
      }

      const steer = computeAvoidanceSteer(
        d,
        tx,
        ty,
        [...off, ...def],
        new Set([targetOff.id])
      );
      const mx = steer.tx - d.pos.x;
      const my = steer.ty - d.pos.y;
      const md = Math.hypot(mx, my);
      if (md > 0.5) {
        const spdMult = this.applyScreenImpedance(d, targetOff, off);
        const sp = (7.4 + (d.roster.attributes.speed - 65) * 0.08) * spdMult;
        stepPlayerVelocity(d, mx / md, my / md, sp, dt, { accelScale: 1.15 });
        const prevX = d.pos.x;
        const prevY = d.pos.y;
        d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(d, prevX, prevY);
      } else {
        stepPlayerVelocity(d, 0, 0, 0, dt);
        const prevX = d.pos.x;
        const prevY = d.pos.y;
        d.pos.x = clamp(d.pos.x + d.vel.x * dt, 1.8, COURT_WIDTH - 1.8);
        d.pos.y = clamp(d.pos.y + d.vel.y * dt, 2.2, COURT_LENGTH - 1.8);
        advanceStrideByDistance(d, prevX, prevY);
      }
      if (this.ball.flightType === 'shot') {
        d.facing = this.getRimYaw(d);
        if (Math.hypot(d.vel.x, d.vel.y) < 1.2) {
          d.bodyFacing = d.facing;
        }
      } else {
        d.facing = Math.atan2(targetOff.pos.x - d.pos.x, targetOff.pos.y - d.pos.y);
        d.bodyFacing = d.facing;
      }
    }

    // Physical AI body-up / hack fouls on hard drives (Kevin & Omar knock players over!)
    if (!this.autoFoulsSuppressed && this.foulCooldown <= 0 && !this.ball.inFlight && this.ball.holderId) {
      this.aiFoulCheckTimer -= dt;
      if (this.aiFoulCheckTimer <= 0) {
        this.aiFoulCheckTimer = 0.22;
        const holder = this.findPlayer(this.ball.holderId);
        if (holder && holder.team === 'offense') {
          const hSpeed = Math.hypot(holder.vel.x, holder.vel.y);
          const hRimDist = Math.hypot(holder.pos.x - HOOP_X, holder.pos.y - HOOP_Y);
          const activeDriveOrGather =
            (hSpeed > 6.2 && hRimDist < 24.0) ||
            this.shotMeter.active ||
            holder.moveType === 'crossover' ||
            holder.moveType === 'hesi' ||
            holder.moveType === 'eurostep' ||
            holder.moveType === 'spin_move';
          if (activeDriveOrGather) {
            const closeDef = def
              .filter((d) => d.frozenTimer <= 0 && dist2D(d.pos, holder.pos) <= 2.65)
              .sort((a, b) => dist2D(a.pos, holder.pos) - dist2D(b.pos, holder.pos))[0];
            if (closeDef) {
              const pFoul = isKnockdownEnforcer(closeDef.roster) ? 0.38 : 0.12;
              if (this.rand() < pFoul) {
                this.commitFoul(closeDef, holder);
                return;
              }
            }
          }
        }
      }
    }

    this.stepAIShotContests(def, null);
  }

  private stepAIShotContests(defenders: CourtPlayer3D[], excludeId: string | null): void {
    let shooter: CourtPlayer3D | null = null;
    let shotKey = 0;
    let pendingKey = 0;

    if (this.shotMeter.active && this.shotMeter.progress >= 0.30 && this.ball.holderId !== null) {
      // Case A: Active gather contest so defenders meet the shooter in mid-air before release
      shooter = this.findPlayer(this.ball.holderId);
      shotKey = -(this.shotSeq + 1);
      pendingKey = shotKey;
    } else if (
      this.ball.flightType === 'shot' &&
      !this.ball.shotResolved &&
      this.shooterAtRelease !== null
    ) {
      // Case B: Post-release reaction for AI / quick-release shots
      const since = this.simTime - this.shotReleasedAt;
      if (since < 0 || since > 0.24) return;
      shooter = this.shooterAtRelease;
      shotKey = this.currentShotId;
      pendingKey = -this.currentShotId;
    } else {
      return;
    }
    if (!shooter) return;

    const shooterRimDist = Math.hypot(shooter.pos.x - HOOP_X, shooter.pos.y - HOOP_Y);
    const maxContesters = shooterRimDist <= 7.5 ? 2 : 1;

    let alreadyContesting = 0;
    for (const d of defenders) {
      const prev = this.contestedShotMap.get(d.id);
      if (
        prev === shotKey ||
        prev === pendingKey ||
        (d.id === excludeId && (d.moveType === 'contest' || d.jumpZ > 0.1))
      ) {
        alreadyContesting += 1;
      }
    }
    if (alreadyContesting >= maxContesters) return;

    const candidates = defenders
      .filter((d) => {
        if (d.id === excludeId || d.frozenTimer > 0 || d.jumpZ !== 0) return false;
        const prev = this.contestedShotMap.get(d.id);
        if (prev === shotKey || prev === pendingKey) return false;
        const distShooter = dist2D(d.pos, shooter!.pos);
        const onBallProx = distShooter <= 4.8;
        const rimHelpProx =
          shooterRimDist <= 7.5 &&
          Math.hypot(d.pos.x - HOOP_X, d.pos.y - HOOP_Y) <= 4.5 &&
          distShooter <= 5.5;
        return onBallProx || rimHelpProx;
      })
      .sort((a, b) => dist2D(a.pos, shooter!.pos) - dist2D(b.pos, shooter!.pos));

    const slotsLeft = maxContesters - alreadyContesting;
    for (let i = 0; i < Math.min(slotsLeft, candidates.length); i++) {
      const d = candidates[i];
      this.contestedShotMap.set(d.id, shotKey);
      d.jumpVel = 7.8 + (d.roster.attributes.interiorDef - 65) * 0.05;
      d.moveType = 'contest';
      d.moveDuration = 0.56;
      d.moveTimer = 0.56;
      d.facing = Math.atan2(shooter.pos.x - d.pos.x, shooter.pos.y - d.pos.y);
      d.bodyFacing = d.facing;
    }
  }

  private stepPhysicsAndNet(dt: number): void {
    const isPark = this.venueTheme === 'campbell_park';

    if (this.ball.holderId) {
      const h = this.findPlayer(this.ball.holderId);
      if (h) {
        const isGather = this.shotMeter.active || h.moveType === 'eurostep' || h.moveType === 'spin_move' || h.moveType === 'stepback';
        const isLefty = h.activeDribbleHand === 'L';

        if (this.shotMeter.active) {
          const g = h.gatherProgress;
          if (this.activeShotType === 'dunk') {
            this.ball.ballMode = 'dunk_cock';
          } else if (this.activeShotType === 'layup' || this.activeShotType === 'floater') {
            this.ball.ballMode = g < 0.18 ? 'gather_pocket' : 'layup_scoop';
          } else {
            this.ball.ballMode = g < 0.38 ? 'gather_pocket' : 'set_point';
          }
          const pocketZ = 3.2 + h.jumpZ;
          const topZ =
            this.activeShotType === 'layup'
              ? getStandingReachFt(h.roster.biometrics.heightInches) - 0.55 + h.jumpZ
              : (h.roster.biometrics.heightInches / 12) + 1.15 + h.jumpZ * 0.95;
          const fwdOffset =
            this.activeShotType === 'layup' ? 1.10 : this.activeShotType === 'floater' ? 0.90 : 0.68;
          const handSide = isLefty ? 0.28 : -0.28;
          const liftT =
            this.activeShotType === 'layup'
              ? (() => {
                  const u = clamp(g / 0.65, 0, 1);
                  return u * u * (3 - 2 * u);
                })()
              : clamp(g, 0, 1);
          this.ball.pos.x = h.pos.x + Math.sin(h.facing) * fwdOffset + Math.cos(h.facing) * handSide;
          this.ball.pos.y = h.pos.y + Math.cos(h.facing) * fwdOffset - Math.sin(h.facing) * handSide;
          this.ball.pos.z = pocketZ + (topZ - pocketZ) * liftT;
        } else if (h.moveType === 'hesi' && h.moveDuration > 0.01) {
          const mt = clamp(1 - h.moveTimer / h.moveDuration, 0, 1);
          this.ball.ballMode = mt < 0.58 ? 'hesi_hang' : 'dribble';
          this.ball.pos.x = h.pos.x + Math.cos(h.facing) * (isLefty ? 0.85 : -0.85);
          this.ball.pos.y = h.pos.y - Math.sin(h.facing) * (isLefty ? 0.85 : -0.85);
          this.ball.pos.z = mt < 0.58 ? 4.35 + h.jumpZ : BALL_RADIUS_FT + 1.2;
        } else if (
          (h.moveType === 'crossover' || h.moveType === 'between_legs' || h.moveType === 'behind_back') &&
          h.moveDuration > 0.01
        ) {
          const mt = clamp(1 - h.moveTimer / h.moveDuration, 0, 1);
          this.ball.ballMode = 'cross_whip';
          this.ball.crossProgress = mt;
          this.ball.pos.x = h.pos.x + Math.sin(h.bodyFacing) * 0.7;
          this.ball.pos.y = h.pos.y + Math.cos(h.bodyFacing) * 0.7;
          this.ball.pos.z = BALL_RADIUS_FT + Math.abs(mt - 0.5) * 4.4;
        } else if (h.moveType === 'in_and_out' && h.moveDuration > 0.01) {
          const mt = clamp(1 - h.moveTimer / h.moveDuration, 0, 1);
          this.ball.ballMode = 'in_and_out';
          this.ball.crossProgress = mt;
          this.ball.pos.z = 2.6 + Math.abs(mt - 0.5) * 1.4;
        } else if (this.checkState !== 'none' || h.moveType === 'check_hold') {
          // Stationary check-up hold: keep ball gripped cleanly at chest/hip with zero phantom dribble!
          this.ball.ballMode = 'gather_pocket';
          this.ball.pos.x = h.pos.x + Math.sin(h.bodyFacing) * 0.78;
          this.ball.pos.y = h.pos.y + Math.cos(h.bodyFacing) * 0.78;
          this.ball.pos.z = 3.6 + h.jumpZ;
        } else if (isGather) {
          this.ball.ballMode = 'gather_pocket';
          this.ball.pos.x = h.pos.x + Math.sin(h.bodyFacing) * 0.85;
          this.ball.pos.y = h.pos.y + Math.cos(h.bodyFacing) * 0.85;
          this.ball.pos.z = 3.6 + h.jumpZ;
        } else {
          this.ball.ballMode = 'dribble';
          h.dribblePhase += dt * (Math.hypot(h.vel.x, h.vel.y) > 1.5 ? 10.5 : 6.0);
          const bounce = Math.pow(Math.abs(Math.sin(h.dribblePhase)), 0.72);
          // Anatomical left = (+cos(f), -sin(f)), right = (-cos(f), +sin(f))
          const sideSign = isLefty ? 1.05 : -1.05;
          this.ball.pos.x = h.pos.x + Math.cos(h.facing) * sideSign + Math.sin(h.facing) * 0.9;
          this.ball.pos.y = h.pos.y - Math.sin(h.facing) * sideSign + Math.cos(h.facing) * 0.9;
          this.ball.pos.z = BALL_RADIUS_FT + bounce * 3.15 + h.jumpZ;
          if (bounce < 0.08 && h.jumpZ === 0 && this.simTime % 0.45 < dt) {
            this.soundQueue.push({ type: 'bounce', intensity: 0.4 });
          }
        }
        this.ball.vel.x = h.vel.x;
        this.ball.vel.y = h.vel.y;
        this.ball.vel.z = 0;
      }
    } else if (this.ball.flightType === 'pass') {
      this.ball.passTime += dt;
      const t = clamp(this.ball.passTime / this.ball.passDuration, 0, 1);
      const targetP = this.findPlayer(this.ball.targetId);
      const tx = targetP ? targetP.pos.x : this.ball.passTargetPos.x;
      const ty = targetP ? targetP.pos.y : this.ball.passTargetPos.y;
      const tz = targetP ? (targetP.roster.biometrics.heightInches / 12) * 0.72 : 4.2;
      this.ball.pos.x = this.ball.passStartPos.x + (tx - this.ball.passStartPos.x) * t;
      this.ball.pos.y = this.ball.passStartPos.y + (ty - this.ball.passStartPos.y) * t;
      this.ball.pos.z = this.ball.passStartPos.z + (tz - this.ball.passStartPos.z) * t + Math.sin(t * Math.PI) * 1.4;
      if (t >= 1 && targetP) {
        if (this.isCheckTossInFlight) {
          // Defender check toss received by PG -> await pass-in (no dribbling or shooting yet!)
          this.isCheckTossInFlight = false;
          this.checkState = 'await_pass_in';
          this.checkTimer = 0.36;
          this.ball.holderId = targetP.id;
          this.ball.inFlight = false;
          this.ball.flightType = 'none';
          this.ball.ballMode = 'gather_pocket';
          targetP.moveType = 'check_hold';
          targetP.catchAndShootTimer = 0;
          this.assistTimer = 0;
          this.soundQueue.push({ type: 'bounce', intensity: 0.45 });
        } else {
          this.ball.holderId = targetP.id;
          this.ball.inFlight = false;
          this.ball.flightType = 'none';
          targetP.catchAndShootTimer = 1.6;
          this.assistTimer = 4.5;
          if (targetP.id === this.playTargetId) {
            this.offBallAction.type = 'none';
            this.playTargetId = null;
            this.offBallCooldown = 1.4;
          }
          // CRITICAL: Only move user control on user-team passes; never hijack control on CPU passes!
          if (targetP.id.startsWith('home_')) {
            this.controlledPlayerId = targetP.id;
          }
          this.soundQueue.push({ type: 'bounce', intensity: 0.5 });
        }
      }
    } else if (this.ball.inFlight) {
      // Check live 3D vertical shot block inside real ascending release window!
      const defenders = this.getDefensiveTeam();
      const sinceRelease = this.simTime - this.shotReleasedAt;
      const blocker =
        sinceRelease >= 0.05 && sinceRelease <= 0.24
          ? check3DShotBlock(this.ball, defenders, this.ball.shooterId)
          : null;
      if (blocker) {
        this.defensiveBlocks += 1;
        this.loosePickupCooldown = 0.45;
        const bs = this.ensureStat(blocker);
        if (bs) bs.blk += 1;
        this.ball.vel.x = (blocker.pos.x - HOOP_X) * 0.8 + (this.rand() - 0.5) * 6;
        this.ball.vel.y = 11.5;
        this.ball.vel.z = 3.5;
        this.ball.flightType = 'loose';
        this.ball.shotResolved = true;
        this.soundQueue.push({ type: 'block', intensity: 1 });
        this.lastOutcome = `${blocker.roster.shortName} BLOCKED IT!`;
        const bMoAtef = blocker.roster.id.includes('pk_22_mohammed');
        this.pushCallout(
          bMoAtef ? 'MO ATEF: "GAME 7!!"' : 'SWAT!',
          '#38bdf8',
          { x: blocker.pos.x, y: blocker.pos.y, z: 9.0 }
        );
        this.phase = 'loose_rebound';
      }

      const res = stepBallPhysics3D(
        this.ball,
        dt,
        this.simTime,
        isPark,
        this.net,
        () => {
          this.rimShakeTimer = 0.28;
        },
        (ev) => this.soundQueue.push(ev)
      );

      if (res.scoredBasket && !this.ball.shotResolved) {
        this.ball.shotResolved = true;
        const pts = this.ball.shotPoints;
        const shooter = this.shooterAtRelease;
        if (this.userHasBallTeam) {
          this.offenseScore += pts;
        } else {
          this.defenseScore += pts;
        }
        if (shooter) shooter.hotStreak += 1;

        const sst = this.ensureStat(shooter);
        if (sst) {
          sst.fgm += 1;
          sst.pts += pts;
          if ((this.rulesMode === 'park_1_2' && pts === 2) || (this.rulesMode === 'majestic_2_3' && pts === 3)) {
            sst.deepFgm += 1;
          }
        }
        let assistTag = '';
        if (
          shooter &&
          this.lastPasserId &&
          this.lastPasserId !== shooter.id &&
          this.assistTimer > 0 &&
          this.lastPasserId.startsWith('home_') === shooter.id.startsWith('home_')
        ) {
          const passerP = this.findPlayer(this.lastPasserId);
          const pst = this.ensureStat(passerP);
          if (pst) {
            pst.ast += 1;
            assistTag = ` • DIME ${pst.shortName}`;
          }
        }

        const label = isPark
          ? `CHAIN ${pts === 2 ? '2PT' : '1PT'}!`
          : `SWISH +${pts}!`;
        this.lastOutcome = `${shooter?.roster.shortName ?? 'Bucket'} — ${label} (${this.ball.shotDistanceFt}ft)${assistTag}`;

        const winScore = this.userHasBallTeam ? this.offenseScore : this.defenseScore;
        const loseScore = this.userHasBallTeam ? this.defenseScore : this.offenseScore;
        if (
          this.targetScore > 0 &&
          winScore >= this.targetScore &&
          (!this.winByTwo || winScore - loseScore >= 2)
        ) {
          this.winnerSide = this.userHasBallTeam ? 'home' : 'away';
          this.walkOffText = `${shooter?.roster.shortName ?? 'Clutch'} WALK-OFF DAGGER! (${this.offenseScore}–${this.defenseScore})`;
          this.lastOutcome = this.walkOffText;
          this.soundQueue.push({ type: 'green', intensity: 1 });
          this.pushCallout('GAME!', '#facc15', { x: HOOP_X, y: HOOP_Y + 0.5, z: RIM_Z + 2.2 }, this.walkOffText);
          this.phase = 'game_over';
        } else {
          this.pushCallout(
            label,
            this.ball.shotIsDeepThree ? '#fbbf24' : '#4ade80',
            { x: HOOP_X, y: HOOP_Y + 0.5, z: RIM_Z + 1.8 },
            `${this.ball.shotDistanceFt} ft${assistTag}`
          );
          this.ball.holderId = null;
          this.enterResetTransition(!this.userHasBallTeam || !this.twoWayMode, 1.65);
        }
      } else if (
        this.ball.flightType === 'shot' &&
        !this.ball.shotResolved &&
        this.ball.hasHitRim &&
        this.ball.vel.z > -1.0 &&
        this.ball.pos.z < RIM_Z + 1.6 &&
        Math.hypot(this.ball.pos.x - HOOP_X, this.ball.pos.y - HOOP_Y) > 1.35
      ) {
        this.ball.shotResolved = true;
        this.ball.flightType = 'rebound';
        this.phase = 'loose_rebound';
        if (this.shooterAtRelease) this.shooterAtRelease.hotStreak = 0;
        this.lastOutcome = 'Miss off the iron — Crash the glass!';
        if (this.ball.shotDistanceFt <= 6.5 && this.shooterAtRelease) {
          const sameTeam = this.shooterAtRelease.id.startsWith('home_') ? this.homeTeam : this.awayTeam;
          const robin = sameTeam.find((p) => p.roster.id.includes('pk_11_robin'));
          if (robin) {
            this.pushCallout(
              `ROBIN: "NO SMOKED LAYUPS!!"`,
              '#fb7185',
              { x: robin.pos.x, y: robin.pos.y, z: 7.8 },
              `Missed from ${this.ball.shotDistanceFt} ft`
            );
          }
        }
      } else if (
        this.ball.flightType === 'shot' &&
        !this.ball.shotResolved &&
        this.ball.pos.z < 5.5 &&
        this.ball.vel.z < 0
      ) {
        this.ball.shotResolved = true;
        this.ball.flightType = 'rebound';
        this.phase = 'loose_rebound';
      }
    }

    // Step 36-node 3D Verlet chain/nylon net physics (with gentle California outdoor breeze in Park mode!)
    const windX = isPark ? Math.sin(this.simTime * 1.4) * 1.15 : 0;
    this.net.step(dt, this.ball.pos, this.ball.vel, windX);
  }

  drainSounds(): SoundEvent3D[] {
    if (this.soundQueue.length === 0) return [];
    const out = this.soundQueue;
    this.soundQueue = [];
    return out;
  }

  getTelemetry(): GameTelemetry3D {
    const active =
      this.findPlayer(this.controlledPlayerId) ??
      this.findPlayer(this.ball.holderId) ??
      this.homeTeam[0];
    const opp = this.userHasBallTeam ? this.awayTeam : this.homeTeam;
    const ev = this.evaluateShot(active, opp);

    return {
      offenseScore: this.offenseScore,
      defenseScore: this.defenseScore,
      shotClock: this.shotClock,
      possession: this.possession,
      phase: this.phase,
      userHasBallTeam: this.userHasBallTeam,
      controlledPlayerId: active.id,
      controlledJersey: active.roster.jersey,
      controlledName: active.roster.shortName,
      controlledHeightLabel: active.roster.biometrics.heightLabel,
      controlledHand: active.roster.biometrics.dominantHand,
      controlledOvr: computePlayerOvr(active.roster.attributes),
      controlledStamina: Math.round(active.stamina),
      controlledRhythm: active.rhythmCombo,
      controlledRoleText: this.userHasBallTeam ? 'OFFENSE' : 'DEFENSE',
      activePlayLabel: this.getActivePlayLabel(),
      playTargetId: this.playTargetId,
      actionHint:
        this.userHasBallTeam
          ? this.classifyShotType(active, active.vel, Math.hypot(active.vel.x, active.vel.y) > 12.2) === 'jumpshot' ||
            this.classifyShotType(active, active.vel, Math.hypot(active.vel.x, active.vel.y) > 12.2) === 'pullup'
            ? 'SHOOT'
            : (this.classifyShotType(active, active.vel, Math.hypot(active.vel.x, active.vel.y) > 12.2).toUpperCase() as 'LAYUP' | 'FLOATER' | 'DUNK')
          : 'SHOOT',
      crossHint: this.userHasBallTeam ? this.getCrossHint(active, active.vel) : 'CROSS',
      distanceFt: ev.distanceFt,
      isThree: ev.isThree,
      isDeepThree: ev.isDeepThree,
      isLogoThree: ev.isLogoThree,
      contestPct: ev.contestPct,
      estimatedMakePct: Math.round(ev.makeProb * 100),
      grade: ev.grade,
      shotMeter: { ...this.shotMeter },
      lastOutcome: this.lastOutcome,
      calloutText: this.activeCallout?.text ?? '',
      calloutColor: this.activeCallout?.color ?? '#4ade80',
      calloutSubtext: this.activeCallout?.subtext ?? '',
      calloutVisible: Boolean(this.activeCallout),
      defensiveBlocks: this.defensiveBlocks,
      defensiveSteals: this.defensiveSteals,
      totalRebounds: this.totalRebounds,
      totalFouls: this.totalFouls,
      checkState: this.checkState,
      controlledQuirkBadge: getPlayerQuirk(active.roster)?.badge,
      targetScore: this.targetScore,
      isGamePoint: this.computeIsGamePoint(),
      winnerSide: this.winnerSide,
      walkOffText: this.walkOffText,
      homeTeamName: this.homeTeamName,
      homeStats: this.homeTeam.map((p) => ({ ...(this.ensureStat(p)!) })),
      awayStats: this.awayTeam.map((p) => ({ ...(this.ensureStat(p)!) })),
      mvpStat: this.computeMvp(),
    };
  }
}

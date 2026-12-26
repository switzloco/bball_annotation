import {
  COURT_WIDTH,
  HOOP_POS,
  HOOP_X,
  HOOP_Y,
  RIM_Z,
  clamp,
  clampToCourt,
  computeDrivingLaneOpenness,
  dist2D,
  distanceToHoop,
  isThreePointer,
  normalizeVec2,
} from './court';
import { STARTER_PLAYS } from './playbook';
import { SeededRNG } from './rng';
import { CAMPBELL_UNITED_BASE_ROSTER, DEFAULT_STARTING_FIVE_IDS, OPPONENT_SQUADS } from './roster';
import { computePlayerOvr } from './roster';
import {
  computeDefenderTarget,
  computePlayerGravity,
  computeShotContest,
  evaluateShotProfile,
  getEffectiveRangeFt,
  getShotPoints,
} from './shooting';
import type {
  BallState,
  CourtPlayerState,
  DefenseScheme,
  DrivingLaneMetrics,
  EngineMode,
  FloatingCallout,
  HumanInputState,
  ParticleVfx,
  PlayDefinition,
  PlayLogEntry,
  PlayerSessionStat,
  PossessionControlMode,
  PossessionTelemetry,
  RosterPlayer,
  RulesMode,
  ShotChartPoint,
  ShotMeterState,
  SoundEvent,
  TeamSide,
  Vec2,
  VenueTheme,
} from './types';

export interface EngineOptions {
  mode?: EngineMode;
  lineup?: RosterPlayer[];
  defenseScheme?: DefenseScheme;
  activePlay?: PlayDefinition;
  rulesMode?: RulesMode;
  venueTheme?: VenueTheme;
  controlMode?: PossessionControlMode;
  seed?: number;
}

export interface PossessionEndRecord {
  points: number;
  shots: ShotChartPoint[];
  assists: number;
  turnovers: number;
  offRebounds: number;
  opennessSum: number;
  opennessSamples: number;
  defenderDistSum: number;
  gravitySum: number;
  contestSum: number;
  contestSamples: number;
}

export const EMPTY_INPUT: HumanInputState = {
  moveX: 0,
  moveY: 0,
  sprint: false,
  shootHeld: false,
  shootJustPressed: false,
  shootJustReleased: false,
  crossoverPressed: false,
  stepbackPressed: false,
  passPressed: false,
  iconPassSlot: null,
  callScreenPressed: false,
  triggerPlayPressed: false,
};

function speedFtPerSec(speedAttr: number, hasBall: boolean, sprinting: boolean): number {
  const base = 11.2 + ((speedAttr - 50) / 49) * 6.4; // ~11.2 to 17.6 ft/s
  const ballFactor = hasBall ? 0.90 : 1.0;
  const sprintFactor = sprinting ? 1.24 : 1.0;
  return base * ballFactor * sprintFactor;
}

export class BasketballSimEngine {
  mode: EngineMode;
  defenseScheme: DefenseScheme;
  rulesMode: RulesMode;
  venueTheme: VenueTheme;
  controlMode: PossessionControlMode;
  activePlay: PlayDefinition;
  offenseLineup: RosterPlayer[];
  rng: SeededRNG;

  offense: CourtPlayerState[] = [];
  defense: CourtPlayerState[] = [];
  ball!: BallState;
  shotMeter!: ShotMeterState;

  possession = 1;
  shotClock = 24.0;
  offenseScore = 0;
  defenseScore = 0;
  activeTeam: TeamSide = 'offense';
  controlledPlayerId: string | null = null;

  playRunning = true;
  playElapsedSec = 0;
  aiDecisionCooldown = 0.25;
  passCountThisPoss = 0;
  lastPasserId: string | null = null;
  possessionResetTimer = 0;
  isPaused = false;
  simTime = 0;

  netSwishTimer = 0;
  rimShakeTimer = 0;
  lastOutcome = 'Ready — Tip it up!';
  drivingLane: DrivingLaneMetrics = {
    opennessPct: 60,
    bestCorridorPoints: [
      { x: 25, y: 31 },
      { x: 25, y: 6.5 },
    ],
    paintDefenders: 1,
    avgDefenderDistFromRim: 17.5,
    gravityStretchScore: 60,
  };

  callouts: FloatingCallout[] = [];
  particles: ParticleVfx[] = [];
  soundQueue: SoundEvent[] = [];
  playLog: PlayLogEntry[] = [];
  sessionStats: Record<string, PlayerSessionStat> = {};
  shotHistory: ShotChartPoint[] = [];

  private nextCalloutId = 1;
  private nextLogId = 1;
  private prevDribbleSin = 0;
  private shootPressedDuringDrive = false;
  private shotReleaseLocked = false;
  private activeRecord: PossessionEndRecord = this.createEmptyRecord();
  private completedPossession = false;
  private liveScreenCallerId: string | null = null;
  private liveScreenTimer = 0;
  private onBounceTimer = 0;

  constructor(options: EngineOptions = {}) {
    this.mode = options.mode ?? 'playable';
    this.defenseScheme = options.defenseScheme ?? 'man_balanced';
    this.rulesMode = options.rulesMode ?? 'majestic_2_3';
    this.venueTheme = options.venueTheme ?? 'majestic_hardwood';
    this.controlMode = options.controlMode ?? 'offense_drill';
    this.activePlay = options.activePlay ?? STARTER_PLAYS[0];
    this.rng = new SeededRNG(options.seed ?? 20261224);

    if (options.lineup && options.lineup.length === 5) {
      this.offenseLineup = options.lineup;
    } else {
      this.offenseLineup = DEFAULT_STARTING_FIVE_IDS.map((id) => {
        return CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id) ?? CAMPBELL_UNITED_BASE_ROSTER[0];
      });
    }

    this.initSessionStats();
    this.resetPossession(true);
  }

  private createEmptyRecord(): PossessionEndRecord {
    return {
      points: 0,
      shots: [],
      assists: 0,
      turnovers: 0,
      offRebounds: 0,
      opennessSum: 0,
      opennessSamples: 0,
      defenderDistSum: 0,
      gravitySum: 0,
      contestSum: 0,
      contestSamples: 0,
    };
  }

  private initSessionStats(): void {
    this.sessionStats = {};
    for (const p of this.offenseLineup) {
      this.sessionStats[p.id] = {
        playerId: p.id,
        name: p.shortName,
        jersey: p.jersey,
        pts: 0,
        fgm: 0,
        fga: 0,
        threePm: 0,
        threePa: 0,
        deepThreePm: 0,
        deepThreePa: 0,
        ast: 0,
        reb: 0,
        tov: 0,
      };
    }
  }

  setLineup(lineup: RosterPlayer[]): void {
    if (lineup.length !== 5) return;
    this.offenseLineup = lineup;
    for (let i = 0; i < 5; i++) {
      if (this.offense[i]) {
        this.offense[i].roster = lineup[i];
        this.offense[i].id = lineup[i].id;
      }
      if (!this.sessionStats[lineup[i].id]) {
        this.sessionStats[lineup[i].id] = {
          playerId: lineup[i].id,
          name: lineup[i].shortName,
          jersey: lineup[i].jersey,
          pts: 0,
          fgm: 0,
          fga: 0,
          threePm: 0,
          threePa: 0,
          deepThreePm: 0,
          deepThreePa: 0,
          ast: 0,
          reb: 0,
          tov: 0,
        };
      }
    }
    this.updateDrivingLaneMetric();
  }

  setDefenseScheme(scheme: DefenseScheme): void {
    this.defenseScheme = scheme;
    const squad = OPPONENT_SQUADS[scheme];
    for (let i = 0; i < this.defense.length; i++) {
      this.defense[i].roster = squad.players[i];
      this.defense[i].id = squad.players[i].id;
    }
    this.updateDrivingLaneMetric();
  }

  setActivePlay(play: PlayDefinition, resetPositions = false): void {
    this.activePlay = play;
    this.playElapsedSec = 0;
    this.playRunning = true;
    for (const p of this.offense) {
      p.waypointIdx = 0;
      p.waypointWait = 0;
      p.screenActive = false;
      p.hasTriggeredPass = false;
    }
    if (resetPositions) {
      this.resetPossession(true);
    }
  }

  triggerPlayLive(): void {
    this.playRunning = true;
    this.playElapsedSec = 0;
    for (const p of this.offense) {
      p.waypointIdx = 0;
      p.waypointWait = 0;
      p.screenActive = false;
    }
    this.pushLog(`Called play: ${this.activePlay.shortName}`, 'play');
    this.addCallout(`PLAY: ${this.activePlay.shortName.toUpperCase()}`, this.activePlay.spacingNote, { x: 25, y: 24 }, 4.5, '#fbbf24', 1.8);
  }

  resetScore(): void {
    this.offenseScore = 0;
    this.defenseScore = 0;
    this.possession = 1;
    this.playLog = [];
    this.shotHistory = [];
    this.initSessionStats();
    this.resetPossession(true);
  }

  resetPossession(keepOffense = true): void {
    this.activeTeam = keepOffense ? 'offense' : 'defense';
    this.shotClock = 24.0;
    this.playElapsedSec = 0;
    this.playRunning = this.mode !== 'playable' ? true : this.playRunning;
    this.aiDecisionCooldown = this.mode === 'headless_sim' ? 0.14 : 0.35;
    this.passCountThisPoss = 0;
    this.lastPasserId = null;
    this.possessionResetTimer = 0;
    this.liveScreenCallerId = null;
    this.liveScreenTimer = 0;
    this.shotReleaseLocked = false;
    this.completedPossession = false;
    this.activeRecord = this.createEmptyRecord();

    const oppSquad = OPPONENT_SQUADS[this.defenseScheme];
    this.offense = this.offenseLineup.map((roster, slotIndex) => {
      const track = this.activePlay.tracks.find((t) => t.slotIndex === slotIndex) ?? this.activePlay.tracks[slotIndex];
      const startPos = track ? { ...track.startPos } : { x: 10 + slotIndex * 7.5, y: 24 };
      return {
        id: roster.id,
        slotIndex,
        team: 'offense',
        roster,
        pos: startPos,
        vel: { x: 0, y: 0 },
        facing: Math.atan2(HOOP_Y - startPos.y, HOOP_X - startPos.x),
        stamina: 100,
        rhythmCombo: 0,
        rhythmTimer: 0,
        moveTimer: 0,
        moveType: 'idle',
        frozenTimer: 0,
        catchAndShootTimer: 0,
        jumpHeight: 0,
        jumpVel: 0,
        dribblePhase: slotIndex * 0.7,
        stridePhase: 0,
        activeDribbleHand: roster.biometrics.dominantHand === 'L' ? 'L' : 'R',
        screenActive: false,
        assignmentIdx: slotIndex,
        waypointIdx: 0,
        waypointWait: 0,
        hasTriggeredPass: false,
        hotStreak: this.offense[slotIndex]?.hotStreak ?? 0,
      };
    });

    const handlerSlot = clamp(this.activePlay.targetHandlerSlot ?? 0, 0, 4);
    const handler = this.offense[handlerSlot] ?? this.offense[0];

    this.defense = oppSquad.players.map((roster, slotIndex) => {
      const off = this.offense[slotIndex];
      const placeholder: CourtPlayerState = {
        id: roster.id,
        slotIndex,
        team: 'defense',
        roster,
        pos: { x: off.pos.x, y: Math.max(5, off.pos.y - 3.0) },
        vel: { x: 0, y: 0 },
        facing: Math.atan2(off.pos.y - HOOP_Y, off.pos.x - HOOP_X),
        stamina: 100,
        rhythmCombo: 0,
        rhythmTimer: 0,
        moveTimer: 0,
        moveType: 'idle',
        frozenTimer: 0,
        catchAndShootTimer: 0,
        jumpHeight: 0,
        jumpVel: 0,
        dribblePhase: 0,
        stridePhase: 0,
        activeDribbleHand: roster.biometrics.dominantHand === 'L' ? 'L' : 'R',
        screenActive: false,
        assignmentIdx: slotIndex,
        waypointIdx: 0,
        waypointWait: 0,
        hasTriggeredPass: false,
        hotStreak: 0,
      };
      const target = computeDefenderTarget(off, placeholder, handler, this.offense, this.defenseScheme);
      placeholder.pos = target;
      return placeholder;
    });

    this.ball = {
      holderId: handler.id,
      pos: { x: handler.pos.x, y: handler.pos.y, z: 3.1 },
      vel: { x: 0, y: 0, z: 0 },
      inFlight: false,
      flightType: 'none',
      flightTime: 0,
      flightDuration: 0,
      startPos: { x: handler.pos.x, y: handler.pos.y, z: 3.1 },
      targetPos: { x: handler.pos.x, y: handler.pos.y, z: 3.1 },
      arcPeakZ: 3.1,
      shooterId: null,
      passerId: null,
      targetId: null,
      shotDistanceFt: 0,
      shotZone: 'three',
      shotPoints: 3,
      shotIsDeepThree: false,
      shotIsPullUp: false,
      shotIsCatchAndShoot: false,
      shotContestPct: 0,
      shotMakeProb: 0,
      shotWillMake: false,
      shotReleaseQuality: 'ai',
      shotResolved: false,
    };

    this.shotMeter = {
      active: false,
      progress: 0,
      speed: 1.48,
      greenCenter: 0.78,
      greenWidth: 0.09,
      releaseQuality: 'none',
      feedbackText: '',
      feedbackTimer: 0,
      shooterPos: { ...handler.pos },
      estimatedMakePct: 0,
      distanceFt: 0,
      isDeepThree: false,
    };

    // Always default controlled player dynamically by slot (D5 compliance: zero hardcoded name fallback).
    this.controlledPlayerId = this.activeTeam === 'offense' ? handler.id : this.defense[0].id;
    this.updateDrivingLaneMetric();
  }

  getPlayerById(id: string | null): CourtPlayerState | undefined {
    if (!id) return undefined;
    return this.offense.find((p) => p.id === id) ?? this.defense.find((p) => p.id === id);
  }

  getBallHandler(): CourtPlayerState | undefined {
    return this.getPlayerById(this.ball.holderId);
  }

  drainSounds(): SoundEvent[] {
    if (this.soundQueue.length === 0) return [];
    const out = this.soundQueue;
    this.soundQueue = [];
    return out;
  }

  private emitSound(type: SoundEvent['type'], intensity = 1): void {
    if (this.mode === 'headless_sim') return;
    this.soundQueue.push({ type, intensity });
  }

  private addCallout(text: string, subtext: string | undefined, pos: Vec2, z: number, color: string, duration = 1.4): void {
    if (this.mode === 'headless_sim') return;
    this.callouts.push({
      id: this.nextCalloutId++,
      text,
      subtext,
      pos: { ...pos },
      z,
      color,
      timer: duration,
      maxTimer: duration,
    });
  }

  private spawnBurst(pos: Vec2, z: number, color: string, count = 14): void {
    if (this.mode === 'headless_sim') return;
    for (let i = 0; i < count; i++) {
      const angle = (Math.PI * 2 * i) / count + this.rng.range(-0.2, 0.2);
      const speed = this.rng.range(2.5, 8.5);
      this.particles.push({
        pos: { x: pos.x, y: pos.y, z },
        vel: {
          x: Math.cos(angle) * speed,
          y: Math.sin(angle) * speed,
          z: this.rng.range(2.0, 9.0),
        },
        color,
        size: this.rng.range(2.5, 5.5),
        timer: 0.65,
        maxTimer: 0.65,
      });
    }
  }

  private pushLog(text: string, tag: PlayLogEntry['tag']): void {
    if (this.mode === 'headless_sim') return;
    this.playLog.unshift({
      id: this.nextLogId++,
      clockSec: Math.max(0, +this.shotClock.toFixed(1)),
      possession: this.possession,
      text,
      tag,
    });
    if (this.playLog.length > 26) this.playLog.pop();
  }

  getTelemetry(): PossessionTelemetry {
    const handler = this.getBallHandler() ?? this.offense[0];
    const shotProfile =
      handler && handler.team === 'offense'
        ? evaluateShotProfile(handler.roster.attributes, handler.pos, this.defense, {
            rhythmCombo: handler.rhythmCombo,
            isPullUp: handler.moveType === 'drive' && Math.hypot(handler.vel.x, handler.vel.y) > 5,
            isCatchAndShoot: handler.catchAndShootTimer > 0,
            hotStreak: handler.hotStreak,
            stamina: handler.stamina,
            rulesMode: this.rulesMode,
            shooterHeightInches: handler.roster.biometrics.heightInches,
            dominantHand: handler.roster.biometrics.dominantHand,
            activeHand: handler.activeDribbleHand,
            velX: handler.vel.x,
          })
        : null;

    return {
      possession: this.possession,
      shotClock: Math.max(0, +this.shotClock.toFixed(1)),
      offenseScore: this.offenseScore,
      defenseScore: this.defenseScore,
      activeTeam: this.activeTeam,
      activePlayName: this.activePlay.shortName,
      handlerId: handler?.id ?? null,
      handlerName: handler ? handler.roster.shortName : 'None',
      handlerJersey: handler ? handler.roster.jersey : '',
      handlerHeightLabel: handler ? handler.roster.biometrics.heightLabel : '',
      handlerHand: handler ? handler.roster.biometrics.dominantHand : 'R',
      handlerOvr: handler ? computePlayerOvr(handler.roster.attributes) : 0,
      handlerStamina: Math.round(handler?.stamina ?? 100),
      handlerRhythm: handler?.rhythmCombo ?? 0,
      handlerShotProfile: shotProfile,
      drivingLane: this.drivingLane,
      playElapsedSec: +this.playElapsedSec.toFixed(2),
      netSwishTimer: this.netSwishTimer,
      rimShakeTimer: this.rimShakeTimer,
      lastOutcome: this.lastOutcome,
      isPaused: this.isPaused,
    };
  }

  updateDrivingLaneMetric(): void {
    const handler = this.getBallHandler() ?? this.offense[0];
    let gravSum = 0;
    for (const p of this.offense) {
      gravSum += computePlayerGravity(p.roster.attributes, p.pos).gravity;
    }
    const gravAvg = this.offense.length > 0 ? gravSum / this.offense.length : 0.5;
    this.drivingLane = computeDrivingLaneOpenness(handler.pos, this.defense, gravAvg);
  }

  /** Executes a single fixed simulation tick. Returns true if possession completed this step. */
  step(dt: number, input: HumanInputState = EMPTY_INPUT): boolean {
    if (this.isPaused && this.mode !== 'headless_sim') return false;
    const stepDt = Math.min(dt, 0.08);
    this.simTime += stepDt;

    // Timers for visual juice.
    this.netSwishTimer = Math.max(0, this.netSwishTimer - stepDt);
    this.rimShakeTimer = Math.max(0, this.rimShakeTimer - stepDt);
    this.shotMeter.feedbackTimer = Math.max(0, this.shotMeter.feedbackTimer - stepDt);
    this.liveScreenTimer = Math.max(0, this.liveScreenTimer - stepDt);
    if (this.liveScreenTimer <= 0) this.liveScreenCallerId = null;

    if (this.mode !== 'headless_sim') {
      for (let i = this.callouts.length - 1; i >= 0; i--) {
        this.callouts[i].timer -= stepDt;
        this.callouts[i].z += stepDt * 3.0;
        if (this.callouts[i].timer <= 0) this.callouts.splice(i, 1);
      }
      for (let i = this.particles.length - 1; i >= 0; i--) {
        const pt = this.particles[i];
        pt.timer -= stepDt;
        pt.pos.x += pt.vel.x * stepDt;
        pt.pos.y += pt.vel.y * stepDt;
        pt.pos.z += pt.vel.z * stepDt;
        pt.vel.z -= 22.0 * stepDt;
        if (pt.pos.z < 0) {
          pt.pos.z = 0;
          pt.vel.z *= -0.45;
        }
        if (pt.timer <= 0) this.particles.splice(i, 1);
      }
    }

    // Handle post-possession pause before resetting.
    if (this.possessionResetTimer > 0) {
      this.possessionResetTimer -= stepDt;
      this.updateBallFlight(stepDt);
      this.updatePlayerVerticals(stepDt);
      if (this.possessionResetTimer <= 0) {
        this.completedPossession = true;
        if (this.mode !== 'headless_sim') {
          this.possession++;
          this.resetPossession(true);
        }
        return true;
      }
      return false;
    }

    // Advance play & shot clocks.
    if (this.playRunning) {
      this.playElapsedSec += stepDt;
    }
    this.shotClock -= stepDt;
    if (this.shotClock <= 0 && !this.ball.inFlight) {
      this.emitSound('buzzer', 1);
      this.lastOutcome = 'Shot Clock Violation!';
      this.pushLog('24s Shot Clock Violation', 'miss');
      this.addCallout('VIOLATION', '24s Shot Clock', HOOP_POS, 12, '#ef4444', 1.6);
      this.activeRecord.turnovers++;
      const h = this.getBallHandler();
      if (h && this.sessionStats[h.id]) this.sessionStats[h.id].tov++;
      this.possessionResetTimer = this.mode === 'headless_sim' ? 0.01 : 1.1;
      return false;
    }

    // Decay per-player timers.
    for (const p of [...this.offense, ...this.defense]) {
      p.moveTimer = Math.max(0, p.moveTimer - stepDt);
      p.frozenTimer = Math.max(0, p.frozenTimer - stepDt);
      p.catchAndShootTimer = Math.max(0, p.catchAndShootTimer - stepDt);
      p.rhythmTimer = Math.max(0, p.rhythmTimer - stepDt);
      if (p.rhythmTimer <= 0 && p.rhythmCombo > 0) {
        p.rhythmCombo = Math.max(0, p.rhythmCombo - 1);
        p.rhythmTimer = 1.6;
      }
      if (p.moveTimer <= 0 && p.moveType !== 'screen' && p.moveType !== 'idle') {
        p.moveType = 'idle';
      }
    }

    // Handle active shot meter for human shooter.
    if (this.mode === 'playable' && this.shotMeter.active) {
      this.updateShotMeter(stepDt, input);
    } else if (this.mode === 'playable' && input.shootJustPressed && !this.ball.inFlight) {
      const ctrl = this.getPlayerById(this.controlledPlayerId);
      if (ctrl && ctrl.team === 'offense' && this.ball.holderId === ctrl.id) {
        this.startHumanShot(ctrl);
      } else if (ctrl && ctrl.team === 'defense') {
        ctrl.moveType = 'contest';
        ctrl.moveTimer = 0.5;
        ctrl.jumpVel = 11.5;
      }
    }

    // Handle human control inputs when in Playable Mode.
    if (this.mode === 'playable') {
      this.processHumanActions(stepDt, input);
    }

    // Update offensive teammates / AI offense.
    this.updateOffenseAI(stepDt);

    // Update defenders using shared gravity-aware defense targets.
    this.updateDefenseAI(stepDt);

    // Screen contact physics: defenders running into active screens slow down.
    this.applyScreenCollisions();

    // Update player vertical jump arcs & player-to-player soft separation.
    this.updatePlayerVerticals(stepDt);
    this.applySoftSeparation();

    // Update ball position or flight physics.
    if (this.ball.inFlight) {
      this.updateBallFlight(stepDt);
    } else {
      const holder = this.getBallHandler();
      if (holder) {
        this.syncBallToDribbler(holder, stepDt);
      }
    }

    // Live driving lane & spacing telemetry.
    this.updateDrivingLaneMetric();
    this.activeRecord.opennessSum += this.drivingLane.opennessPct;
    this.activeRecord.defenderDistSum += this.drivingLane.avgDefenderDistFromRim;
    this.activeRecord.gravitySum += this.drivingLane.gravityStretchScore;
    this.activeRecord.opennessSamples++;

    // Headless safety cap if possession somehow stalls.
    if (this.mode === 'headless_sim' && this.playElapsedSec > 23.8 && !this.ball.inFlight) {
      const handler = this.getBallHandler() ?? this.offense[0];
      this.launchShot(handler, 'ai');
    }

    return this.completedPossession;
  }

  private processHumanActions(dt: number, input: HumanInputState): void {
    const ctrl = this.getPlayerById(this.controlledPlayerId);
    if (!ctrl || ctrl.team !== 'offense') return;

    if (input.triggerPlayPressed) {
      this.triggerPlayLive();
    }

    if (input.callScreenPressed) {
      // Nearest big (prefer PF/C slots) sets a ball screen beside handler.
      const candidates = this.offense.filter((p) => p.id !== ctrl.id);
      candidates.sort((a, b) => {
        const bigBonusA = a.slotIndex >= 3 ? -6 : 0;
        const bigBonusB = b.slotIndex >= 3 ? -6 : 0;
        return dist2D(a.pos, ctrl.pos) + bigBonusA - (dist2D(b.pos, ctrl.pos) + bigBonusB);
      });
      if (candidates[0]) {
        this.liveScreenCallerId = candidates[0].id;
        this.liveScreenTimer = 3.2;
        this.pushLog(`#${candidates[0].roster.jersey} ${candidates[0].roster.shortName} coming for ball screen`, 'play');
        this.addCallout('SCREEN!', `#${candidates[0].roster.jersey} setting pick`, candidates[0].pos, 7.2, '#38bdf8', 1.1);
      }
    }

    // Passing (directional F or icon 1-5)
    if (!this.shotMeter.active && !this.ball.inFlight && this.ball.holderId === ctrl.id) {
      if (input.iconPassSlot !== null && input.iconPassSlot >= 0 && input.iconPassSlot < 5) {
        const mate = this.offense[input.iconPassSlot];
        if (mate && mate.id !== ctrl.id) {
          this.initiatePass(ctrl, mate, true);
          return;
        }
      }
      if (input.passPressed) {
        const target = this.pickSmartPassTarget(ctrl, { x: input.moveX, y: input.moveY });
        if (target) {
          this.initiatePass(ctrl, target, true);
          return;
        }
      }

      // Rhythm dribble moves: Q (Crossover) / E (Step-Back / Hesitation)
      if (input.crossoverPressed && ctrl.moveTimer <= 0.08 && ctrl.stamina >= 8) {
        this.performDribbleMove(ctrl, 'crossover', { x: input.moveX, y: input.moveY });
      } else if (input.stepbackPressed && ctrl.moveTimer <= 0.08 && ctrl.stamina >= 8) {
        this.performDribbleMove(ctrl, 'stepback', { x: input.moveX, y: input.moveY });
      }
    }

    // Movement (frozen during jump shot meter hold).
    if (this.shotMeter.active) {
      ctrl.vel.x *= 0.7;
      ctrl.vel.y *= 0.7;
      return;
    }

    const inputLen = Math.hypot(input.moveX, input.moveY);
    if (inputLen > 0.05) {
      const dir = { x: input.moveX / inputLen, y: input.moveY / inputLen };
      const canSprint = input.sprint && ctrl.stamina > 6;
      const hasBall = this.ball.holderId === ctrl.id;
      const maxSpd = speedFtPerSec(ctrl.roster.attributes.speed, hasBall, canSprint);

      const moveBurst = ctrl.moveType === 'crossover' ? 1.32 : ctrl.moveType === 'stepback' ? 1.18 : 1.0;
      const targetVx = dir.x * maxSpd * moveBurst;
      const targetVy = dir.y * maxSpd * moveBurst;
      const accel = 11.5 * dt;
      ctrl.vel.x += (targetVx - ctrl.vel.x) * clamp(accel, 0, 1);
      ctrl.vel.y += (targetVy - ctrl.vel.y) * clamp(accel, 0, 1);
      ctrl.facing = Math.atan2(dir.y, dir.x);
      ctrl.stridePhase += dt * Math.hypot(ctrl.vel.x, ctrl.vel.y) * 0.9;

      // Track hard downhill drive for pull-up shots!
      const toHoop = normalizeVec2({ x: HOOP_X - ctrl.pos.x, y: HOOP_Y - ctrl.pos.y });
      const downhill = dir.x * toHoop.x + dir.y * toHoop.y;
      if (hasBall && canSprint && downhill > 0.55) {
        ctrl.moveType = 'drive';
        ctrl.moveTimer = 0.22;
      }

      if (canSprint) {
        ctrl.stamina = Math.max(0, ctrl.stamina - dt * 13.5);
      } else {
        ctrl.stamina = Math.min(100, ctrl.stamina + dt * 5.0);
      }
    } else {
      ctrl.vel.x *= Math.pow(0.01, dt);
      ctrl.vel.y *= Math.pow(0.01, dt);
      ctrl.stamina = Math.min(100, ctrl.stamina + dt * 10.5);
    }

    const nextPos = clampToCourt({
      x: ctrl.pos.x + ctrl.vel.x * dt,
      y: ctrl.pos.y + ctrl.vel.y * dt,
    });
    ctrl.pos = nextPos;
  }

  private performDribbleMove(player: CourtPlayerState, type: 'crossover' | 'stepback', moveDir: Vec2): void {
    player.moveType = type;
    player.moveTimer = 0.34;
    player.stamina = Math.max(0, player.stamina - 8);
    player.rhythmCombo = Math.min(3, player.rhythmCombo + 1);
    player.rhythmTimer = 3.2;

    const toHoop = normalizeVec2({ x: HOOP_X - player.pos.x, y: HOOP_Y - player.pos.y });
    const right = { x: -toHoop.y, y: toHoop.x };

    if (type === 'crossover') {
      player.activeDribbleHand = player.activeDribbleHand === 'R' ? 'L' : 'R';
      const dom = player.roster.biometrics.dominantHand;
      const defaultSide =
        player.activeDribbleHand === 'L' ? -1 : 1;
      const side = Math.abs(moveDir.x) > 0.1 ? Math.sign(moveDir.x) : defaultSide;
      player.vel.x = right.x * side * 19.0 + toHoop.x * 8.0;
      player.vel.y = right.y * side * 19.0 + toHoop.y * 8.0;
      this.emitSound('crossover', 0.9);
      const isStrongCross = dom === 'L' && player.activeDribbleHand === 'L';
      const label = isStrongCross ? 'LEFTY CROSS!' : 'CROSSOVER';
      const sub = player.rhythmCombo >= 2
        ? `Rhythm ×${player.rhythmCombo} • ${player.activeDribbleHand} Hand`
        : `${player.activeDribbleHand} Hand`;
      this.addCallout(label, sub, player.pos, 6.8, '#38bdf8', 0.9);
    } else {
      // Step-back away from hoop for deep 3 or pull-up space.
      player.vel.x = -toHoop.x * 16.5;
      player.vel.y = -toHoop.y * 16.5;
      this.emitSound('squeak', 0.9);
      this.addCallout('STEP-BACK', 'Creating space!', player.pos, 6.8, '#f59e0b', 0.9);
    }

    // Check if primary defender gets shifted/frozen!
    const def = this.defense.find((d) => d.assignmentIdx === player.slotIndex) ?? this.defense[player.slotIndex];
    if (def && dist2D(def.pos, player.pos) < 6.8) {
      const advantage = (player.roster.attributes.ballHandle - def.roster.attributes.perimeterDef) / 100;
      const freezeChance = clamp(0.28 + advantage * 0.85 + player.rhythmCombo * 0.08, 0.12, 0.72);
      if (this.rng.chance(freezeChance)) {
        def.frozenTimer = type === 'stepback' ? 0.65 : 0.78;
        def.moveType = 'frozen';
        this.addCallout('ANKLE BITE!', 'Defender frozen', def.pos, 6.5, '#f97316', 1.1);
        this.pushLog(`#${player.roster.jersey} ${player.roster.shortName} shakes #${def.roster.jersey} with a ${type}!`, 'drive');
      }
    }
  }

  private startHumanShot(player: CourtPlayerState): void {
    const isDriving = player.moveType === 'drive' || Math.hypot(player.vel.x, player.vel.y) > 7.5;
    this.shootPressedDuringDrive = isDriving;
    this.shotReleaseLocked = false;

    const profile = evaluateShotProfile(player.roster.attributes, player.pos, this.defense, {
      rhythmCombo: player.rhythmCombo,
      isPullUp: isDriving,
      isCatchAndShoot: player.catchAndShootTimer > 0,
      hotStreak: player.hotStreak,
      stamina: player.stamina,
      rulesMode: this.rulesMode,
      shooterHeightInches: player.roster.biometrics.heightInches,
      dominantHand: player.roster.biometrics.dominantHand,
      activeHand: player.activeDribbleHand,
      velX: player.vel.x,
    });

    this.shotMeter.active = true;
    this.shotMeter.progress = 0;
    this.shotMeter.speed = profile.isDeepThree ? 1.38 : profile.zone === 'rim' ? 1.85 : 1.52;
    this.shotMeter.greenCenter = 0.78;
    this.shotMeter.greenWidth = profile.greenWindowWidth;
    this.shotMeter.releaseQuality = 'none';
    this.shotMeter.shooterPos = { ...player.pos };
    this.shotMeter.estimatedMakePct = Math.round(profile.baseMakeProb * 100);
    this.shotMeter.distanceFt = profile.distanceFt;
    this.shotMeter.isDeepThree = profile.isDeepThree;

    player.moveType = isDriving ? 'pullup' : 'jumpshot';
    player.moveTimer = 0.65;
    player.jumpVel = profile.zone === 'rim' ? 12.0 : 8.5;
    player.facing = Math.atan2(HOOP_Y - player.pos.y, HOOP_X - player.pos.x);
  }

  private updateShotMeter(dt: number, input: HumanInputState): void {
    const shooter = this.getBallHandler();
    if (!shooter || this.shotReleaseLocked) {
      this.shotMeter.active = false;
      return;
    }

    this.shotMeter.progress += this.shotMeter.speed * dt;
    this.shotMeter.shooterPos = { ...shooter.pos };

    const released = input.shootJustReleased || !input.shootHeld;
    const maxedOut = this.shotMeter.progress >= 1.02;

    if (released || maxedOut) {
      const diff = Math.abs(this.shotMeter.progress - this.shotMeter.greenCenter);
      const halfWindow = this.shotMeter.greenWidth * 0.52;
      let release: 'green' | 'early' | 'late' = 'early';

      if (diff <= halfWindow) {
        release = 'green';
        this.shotMeter.releaseQuality = 'green';
        this.shotMeter.feedbackText = this.shotMeter.isDeepThree
          ? `GREEN! ${this.shotMeter.distanceFt} FT`
          : 'GREEN RELEASE!';
        this.emitSound('green', 1);
      } else if (this.shotMeter.progress < this.shotMeter.greenCenter) {
        release = 'early';
        this.shotMeter.releaseQuality = diff <= halfWindow * 2.1 ? 'good' : 'early';
        this.shotMeter.feedbackText = diff <= halfWindow * 2.1 ? 'SLIGHTLY EARLY' : 'EARLY';
      } else {
        release = 'late';
        this.shotMeter.releaseQuality = diff <= halfWindow * 2.1 ? 'good' : 'late';
        this.shotMeter.feedbackText = maxedOut ? 'VERY LATE' : diff <= halfWindow * 2.1 ? 'SLIGHTLY LATE' : 'LATE';
      }

      this.shotMeter.active = false;
      this.shotMeter.feedbackTimer = 1.45;
      this.shotReleaseLocked = true;
      this.launchShot(shooter, release, this.shootPressedDuringDrive);
    }
  }

  private pickSmartPassTarget(passer: CourtPlayerState, moveDir: Vec2): CourtPlayerState | null {
    const dirLen = Math.hypot(moveDir.x, moveDir.y);
    const hasDir = dirLen > 0.15;
    const desired = hasDir ? { x: moveDir.x / dirLen, y: moveDir.y / dirLen } : { x: 0, y: 0 };

    let best: CourtPlayerState | null = null;
    let bestScore = -999;

    for (const mate of this.offense) {
      if (mate.id === passer.id) continue;
      const toMate = { x: mate.pos.x - passer.pos.x, y: mate.pos.y - passer.pos.y };
      const d = Math.hypot(toMate.x, toMate.y);
      const norm = { x: toMate.x / Math.max(0.1, d), y: toMate.y / Math.max(0.1, d) };

      let score = 0;
      if (hasDir) {
        score += (norm.x * desired.x + norm.y * desired.y) * 2.5;
      }
      const contest = computeShotContest(mate.pos, this.defense);
      score += (1 - contest) * 1.4;
      // Prefer open cutting lanes or shooters in range.
      score -= d * 0.03;
      if (score > bestScore) {
        bestScore = score;
        best = mate;
      }
    }

    return best;
  }

  private initiatePass(passer: CourtPlayerState, target: CourtPlayerState, switchControl: boolean): void {
    const d = dist2D(passer.pos, target.pos);
    const passSpeed = 42.0 + ((passer.roster.attributes.passing - 50) / 50) * 14.0;
    const duration = clamp(d / passSpeed, 0.18, 0.65);

    this.ball.holderId = null;
    this.ball.inFlight = true;
    this.ball.flightType = 'pass';
    this.ball.flightTime = 0;
    this.ball.flightDuration = duration;
    this.ball.startPos = { x: passer.pos.x, y: passer.pos.y, z: 4.5 };
    this.ball.targetPos = { x: target.pos.x, y: target.pos.y, z: 4.4 };
    this.ball.arcPeakZ = 4.8 + Math.min(2.6, d * 0.08);
    this.ball.passerId = passer.id;
    this.ball.targetId = target.id;
    this.lastPasserId = passer.id;
    this.passCountThisPoss++;
    this.emitSound('pass', 0.9);

    passer.facing = Math.atan2(target.pos.y - passer.pos.y, target.pos.x - passer.pos.x);
    if (switchControl && this.mode === 'playable') {
      this.controlledPlayerId = target.id;
    }
  }

  private launchShot(
    shooter: CourtPlayerState,
    releaseQuality: 'green' | 'early' | 'late' | 'ai',
    isPullUpOverride?: boolean
  ): void {
    const isPullUp = isPullUpOverride ?? (shooter.moveType === 'drive' || shooter.moveType === 'pullup');
    const isCatchAndShoot = shooter.catchAndShootTimer > 0 && !isPullUp;
    const profile = evaluateShotProfile(shooter.roster.attributes, shooter.pos, this.defense, {
      rhythmCombo: shooter.rhythmCombo,
      isPullUp,
      isCatchAndShoot,
      hotStreak: shooter.hotStreak,
      stamina: shooter.stamina,
      rulesMode: this.rulesMode,
      shooterHeightInches: shooter.roster.biometrics.heightInches,
      dominantHand: shooter.roster.biometrics.dominantHand,
      activeHand: shooter.activeDribbleHand,
      velX: shooter.vel.x,
    });

    let makeProb = profile.baseMakeProb;
    if (releaseQuality === 'green') {
      // Green release gives huge authentic 2K boost without being 100% on smothered half-court heaves.
      makeProb = clamp(makeProb + 0.34, 0.45, profile.isLogoThree ? 0.88 : 0.94);
    } else if (releaseQuality === 'early' || releaseQuality === 'late') {
      makeProb = clamp(makeProb - 0.14, 0.06, 0.72);
    }

    const willMake = this.rng.chance(makeProb);
    const d = profile.distanceFt;
    const duration = clamp(0.42 + d * 0.025, 0.44, 1.28);

    this.ball.holderId = null;
    this.ball.inFlight = true;
    this.ball.flightType = 'shot';
    this.ball.flightTime = 0;
    this.ball.flightDuration = duration;
    const releaseZ = 5.2 + (shooter.roster.biometrics.heightInches / 12) * 0.34 + shooter.jumpHeight;
    this.ball.startPos = { x: shooter.pos.x, y: shooter.pos.y, z: releaseZ };
    this.ball.targetPos = { x: HOOP_X, y: HOOP_Y, z: RIM_Z };
    this.ball.arcPeakZ = profile.zone === 'rim' ? 12.2 : 14.5 + d * 0.24;
    this.ball.shooterId = shooter.id;
    this.ball.shotDistanceFt = profile.distanceFt;
    this.ball.shotZone = profile.zone;
    this.ball.shotPoints = getShotPoints(shooter.pos, this.rulesMode);
    this.ball.shotIsDeepThree = profile.isDeepThree;
    this.ball.shotIsPullUp = isPullUp;
    this.ball.shotIsCatchAndShoot = isCatchAndShoot;
    this.ball.shotContestPct = profile.contestPct;
    this.ball.shotMakeProb = makeProb;
    this.ball.shotWillMake = willMake;
    this.ball.shotReleaseQuality = releaseQuality;
    this.ball.shotResolved = false;

    this.activeRecord.contestSum += profile.contestPct;
    this.activeRecord.contestSamples++;

    if (shooter.jumpHeight < 0.1) {
      shooter.jumpVel = profile.zone === 'rim' ? 12.0 : 8.5;
    }
    shooter.facing = Math.atan2(HOOP_Y - shooter.pos.y, HOOP_X - shooter.pos.x);

    const shotLabel = profile.isLogoThree
      ? `LOGO 3 (${d} ft)`
      : profile.isDeepThree
        ? `DEEP 3 (${d} ft)`
        : isPullUp && profile.zone === 'midrange'
          ? `PULL-UP (${d} ft)`
          : profile.zone === 'rim'
            ? 'DRIVE FINISH'
            : `${profile.zone.toUpperCase()} (${d} ft)`;

    if (releaseQuality === 'green') {
      this.spawnBurst(shooter.pos, 8.2, '#22c55e', 16);
      this.addCallout('GREEN!', shotLabel, shooter.pos, 9.0, '#4ade80', 1.35);
    } else if (profile.isDeepThree) {
      this.addCallout(`FROM ${d} FT`, isCatchAndShoot ? 'Catch & Shoot' : 'Deep Range Pull-Up', shooter.pos, 8.5, '#f59e0b', 1.1);
    }
  }

  private updateOffenseAI(dt: number): void {
    const handler = this.getBallHandler();
    const humanCtrlId = this.mode === 'playable' ? this.controlledPlayerId : null;

    for (const p of this.offense) {
      p.screenActive = false;

      // Skip human-controlled player movement here.
      if (p.id === humanCtrlId) continue;

      // Live screen requested by player in Play Mode.
      if (this.liveScreenCallerId === p.id && this.liveScreenTimer > 0 && handler && handler.id !== p.id) {
        const handlerDef =
          this.defense.find((d) => d.assignmentIdx === handler.slotIndex) ?? this.defense[handler.slotIndex];
        const sideDir = handler.pos.x < 25 ? 1 : -1;
        const screenSpot = clampToCourt({
          x: (handlerDef ? handlerDef.pos.x : handler.pos.x) + sideDir * 2.1,
          y: (handlerDef ? handlerDef.pos.y : handler.pos.y) + 1.0,
        });
        this.movePlayerToward(p, screenSpot, dt, true);
        if (dist2D(p.pos, screenSpot) < 2.2) {
          p.screenActive = true;
          p.moveType = 'screen';
        }
        continue;
      }

      const track = this.activePlay.tracks.find((t) => t.slotIndex === p.slotIndex);
      if (!track || track.waypoints.length === 0) {
        p.vel.x *= 0.85;
        p.vel.y *= 0.85;
        continue;
      }

      const wp = track.waypoints[Math.min(p.waypointIdx, track.waypoints.length - 1)];
      const distWp = dist2D(p.pos, wp.pos);
      const isBallOwner = this.ball.holderId === p.id;

      // When AI has the ball, blend playbook movement with live decision-making!
      if (isBallOwner && !this.ball.inFlight) {
        this.aiDecisionCooldown -= dt;
        const decided = this.runBallHandlerAI(p, dt);
        if (decided) continue;
      }

      if (distWp > 0.9) {
        const sprint = wp.action === 'cut' || wp.action === 'roll' || wp.action === 'drive' || wp.action === 'flare';
        this.movePlayerToward(p, wp.pos, dt, sprint);
      } else {
        p.vel.x *= 0.65;
        p.vel.y *= 0.65;
        p.facing = Math.atan2(HOOP_Y - p.pos.y, HOOP_X - p.pos.x);
        if (wp.action === 'screen') {
          p.screenActive = true;
          p.moveType = 'screen';
        }
        p.waypointWait += dt;
        const waitTarget = wp.waitSec ?? 1.0;
        if (p.waypointWait >= waitTarget && p.waypointIdx < track.waypoints.length - 1) {
          p.waypointWait = 0;
          p.waypointIdx++;
        }
      }
    }
  }

  private runBallHandlerAI(handler: CourtPlayerState, dt: number): boolean {
    const attrs = handler.roster.attributes;
    const dToHoop = distanceToHoop(handler.pos);
    const isThree = isThreePointer(handler.pos);
    const effRange = getEffectiveRangeFt(attrs);

    const shotEval = evaluateShotProfile(attrs, handler.pos, this.defense, {
      rhythmCombo: handler.rhythmCombo,
      isPullUp: handler.moveType === 'drive',
      isCatchAndShoot: handler.catchAndShootTimer > 0,
      hotStreak: handler.hotStreak,
      stamina: handler.stamina,
      rulesMode: this.rulesMode,
      shooterHeightInches: handler.roster.biometrics.heightInches,
      dominantHand: handler.roster.biometrics.dominantHand,
      activeHand: handler.activeDribbleHand,
      velX: handler.vel.x,
    });

    // If right at the rim, kick out if triple-teamed, otherwise go up strong!
    if (dToHoop <= 6.2 && this.aiDecisionCooldown <= 0.1) {
      if (shotEval.contestPct > 68 && this.shotClock > 6.0 && this.passCountThisPoss < 3) {
        const openKick = this.offense.find(
          (m) =>
            m.id !== handler.id &&
            distanceToHoop(m.pos) > 20 &&
            computeShotContest(m.pos, this.defense, m.roster.biometrics.heightInches) < 0.38
        );
        if (openKick && this.rng.chance(0.62)) {
          this.initiatePass(handler, openKick, false);
          this.aiDecisionCooldown = this.mode === 'headless_sim' ? 0.18 : 0.45;
          return true;
        }
      }
      this.launchShot(handler, 'ai', false);
      return true;
    }

    if (this.aiDecisionCooldown > 0) {
      // Keep driving hard if mid-drive.
      if (handler.moveType === 'drive') {
        this.movePlayerToward(handler, { x: HOOP_X, y: HOOP_Y + 2.0 }, dt, true);
        return true;
      }
      return false;
    }

    // 1. Late shot clock: shoot or attack immediately!
    if (this.shotClock < 3.4) {
      this.launchShot(handler, 'ai', handler.moveType === 'drive');
      return true;
    }

    // 2. Evaluate open driving lane vs. kick-out pass vs. pull-up midrange vs. 3PT shot!
    const lane = computeDrivingLaneOpenness(handler.pos, this.defense);
    const closestDefDist = this.defense.reduce((min, d) => Math.min(min, dist2D(d.pos, handler.pos)), 99);

    // Attack downhill first when a clean driving lane opens up!
    if (lane.opennessPct >= 44 && dToHoop > 6.5 && this.playElapsedSec > 0.55) {
      const driveTendency = clamp(
        0.30 + (lane.opennessPct - 44) * 0.011 + (attrs.driveFinish - attrs.threePoint) * 0.004,
        0.22,
        0.76
      );
      if (this.rng.chance(driveTendency)) {
        handler.moveType = 'drive';
        handler.moveTimer = 0.72;
        this.aiDecisionCooldown = 0.22;
        this.movePlayerToward(handler, { x: HOOP_X, y: HOOP_Y + 1.8 }, dt, true);
        return true;
      }
    }

    // Hard drive into pull-up when defender drops off around free-throw line / elbow.
    if (
      handler.moveType === 'drive' &&
      dToHoop > 8.0 &&
      dToHoop < 18.5 &&
      lane.paintDefenders >= 1 &&
      attrs.midPullUp >= 70
    ) {
      const pullProb = lane.paintDefenders >= 2 ? 0.52 : 0.34;
      if (this.rng.chance(pullProb)) {
        this.launchShot(handler, 'ai', true);
        return true;
      }
    }

    // 3. Catch-and-shoot or rhythm 3PT / Deep 3PT within effective range.
    const deepReadiness = isThree && dToHoop <= effRange + 0.5;
    const catchBonus = handler.catchAndShootTimer > 0 ? 0.14 : 0;
    if (
      deepReadiness &&
      shotEval.contestPct <= 38 &&
      (handler.catchAndShootTimer > 0 || this.playElapsedSec > 1.35)
    ) {
      const deepPenalty = shotEval.isDeepThree ? 0.16 : 0;
      const shootChance = clamp(
        (attrs.threePoint - 60) / 56 +
          (shotEval.isDeepThree ? (attrs.deepRange - 72) / 90 : 0.10) +
          catchBonus -
          deepPenalty -
          (shotEval.contestPct / 100) * 0.72,
        0.04,
        0.58
      );
      if (this.rng.chance(shootChance)) {
        this.launchShot(handler, 'ai', handler.moveType === 'drive');
        return true;
      }
    }

    // Look for an open teammate (reward deep-range stretchers & cutters/rollers!).
    let bestMate: CourtPlayerState | null = null;
    let bestPassValue = -999;
    for (const mate of this.offense) {
      if (mate.id === handler.id) continue;
      if (mate.id === this.lastPasserId && this.shotClock > 6.5) continue;

      const mateEval = evaluateShotProfile(mate.roster.attributes, mate.pos, this.defense, {
        isCatchAndShoot: true,
        rulesMode: this.rulesMode,
        shooterHeightInches: mate.roster.biometrics.heightInches,
        dominantHand: mate.roster.biometrics.dominantHand,
        activeHand: mate.activeDribbleHand,
        velX: mate.vel.x,
      });
      const mateOpen = 1 - mateEval.contestPct / 100;
      const mateEff = getEffectiveRangeFt(mate.roster.attributes);
      const inRange = distanceToHoop(mate.pos) <= mateEff + 1.0;

      let value = mateEval.expectedPoints * (0.55 + mateOpen * 0.65);
      if (mateEval.isDeepThree && inRange && mateOpen > 0.68) value += 0.16;
      if (mateEval.zone === 'rim' && mateOpen > 0.45) value += 0.62;
      if (!inRange) value -= 0.45;
      if (mate.moveType === 'cut' || mate.moveType === 'drive') value += 0.20;

      if (value > bestPassValue) {
        bestPassValue = value;
        bestMate = mate;
      }
    }

    // If a teammate has a great open shot or rim cut, kick it!
    const passThreshold = this.passCountThisPoss < 3 ? Math.max(0.88, shotEval.expectedPoints + 0.06) : 1.12;
    if (bestMate && bestPassValue > passThreshold && this.rng.chance(0.56)) {
      this.initiatePass(handler, bestMate, false);
      this.aiDecisionCooldown = this.mode === 'headless_sim' ? 0.22 : 0.48;
      return true;
    }

    // Secondary probe drive only when clock is winding or lane is decent (avoid blind paint barreling).
    if (dToHoop > 11.0 && this.playElapsedSec > 2.2 && lane.paintDefenders <= 1 && this.rng.chance(0.28)) {
      handler.moveType = 'drive';
      handler.moveTimer = 0.55;
      this.aiDecisionCooldown = 0.22;
      this.movePlayerToward(handler, { x: HOOP_X, y: HOOP_Y + 2.2 }, dt, true);
      return true;
    }

    // If jammed in compact traffic with no drive lane, take an open/semi-open jumper or elbow pull-up.
    if (this.shotClock < 10.5 && closestDefDist > 2.2 && this.rng.chance(0.32)) {
      this.launchShot(handler, 'ai', true);
      return true;
    }

    // Small turnover risk when forcing into crowded paint traffic.
    if (closestDefDist < 2.2 && lane.paintDefenders >= 2 && this.playElapsedSec > 1.8) {
      const tovChance = clamp(0.055 - (attrs.ballHandle - 70) * 0.0014, 0.015, 0.075);
      if (this.rng.chance(tovChance)) {
        this.activeRecord.turnovers++;
        if (this.sessionStats[handler.id]) this.sessionStats[handler.id].tov++;
        this.lastOutcome = 'Turnover (stripped in traffic)';
        this.pushLog(`Turnover: #${handler.roster.jersey} stripped in crowded paint`, 'defense');
        this.addCallout('TURNOVER', 'Packed paint strip', handler.pos, 7.0, '#ef4444', 1.3);
        this.possessionResetTimer = this.mode === 'headless_sim' ? 0.01 : 1.05;
        return true;
      }
    }

    // Otherwise wait slightly and continue play timing.
    this.aiDecisionCooldown = this.mode === 'headless_sim' ? 0.24 : 0.45;
    return false;
  }

  private updateDefenseAI(dt: number): void {
    const handler = this.getBallHandler() ?? this.offense[0];
    const humanCtrlId = this.mode === 'playable' ? this.controlledPlayerId : null;

    for (const def of this.defense) {
      if (def.id === humanCtrlId) continue;

      if (def.frozenTimer > 0) {
        def.vel.x *= 0.72;
        def.vel.y *= 0.72;
        continue;
      }

      const assignedOff = this.offense[def.assignmentIdx] ?? this.offense[def.slotIndex];
      const target = computeDefenderTarget(assignedOff, def, handler, this.offense, this.defenseScheme);
      const d = dist2D(def.pos, target);

      if (d > 0.35) {
        const sprint = d > 4.2 || this.ball.inFlight;
        // Defensive lateral agility slightly scaled by perimeterDef.
        const speedMult = 0.86 + (def.roster.attributes.perimeterDef - 65) / 140;
        const maxSpd = speedFtPerSec(def.roster.attributes.speed, false, sprint) * clamp(speedMult, 0.82, 1.12);
        const dir = normalizeVec2({ x: target.x - def.pos.x, y: target.y - def.pos.y });
        def.vel.x += (dir.x * maxSpd - def.vel.x) * clamp(9.5 * dt, 0, 1);
        def.vel.y += (dir.y * maxSpd - def.vel.y) * clamp(9.5 * dt, 0, 1);
        def.pos = clampToCourt({
          x: def.pos.x + def.vel.x * dt,
          y: def.pos.y + def.vel.y * dt,
        });
        def.stridePhase += dt * Math.hypot(def.vel.x, def.vel.y) * 0.85;
      } else {
        def.vel.x *= 0.68;
        def.vel.y *= 0.68;
      }

      def.facing = Math.atan2(assignedOff.pos.y - def.pos.y, assignedOff.pos.x - def.pos.x);

      // Jump to contest if assigned player pulls a shot.
      if (
        this.ball.inFlight &&
        this.ball.flightType === 'shot' &&
        this.ball.shooterId === assignedOff.id &&
        dist2D(def.pos, assignedOff.pos) < 5.2 &&
        def.jumpHeight < 0.1
      ) {
        def.moveType = 'contest';
        def.moveTimer = 0.45;
        def.jumpVel = 10.5;
      }
    }
  }

  private movePlayerToward(p: CourtPlayerState, target: Vec2, dt: number, sprint: boolean): void {
    const dir = normalizeVec2({ x: target.x - p.pos.x, y: target.y - p.pos.y });
    const maxSpd = speedFtPerSec(p.roster.attributes.speed, this.ball.holderId === p.id, sprint);
    p.vel.x += (dir.x * maxSpd - p.vel.x) * clamp(10.0 * dt, 0, 1);
    p.vel.y += (dir.y * maxSpd - p.vel.y) * clamp(10.0 * dt, 0, 1);
    p.pos = clampToCourt({
      x: p.pos.x + p.vel.x * dt,
      y: p.pos.y + p.vel.y * dt,
    });
    p.facing = Math.atan2(dir.y, dir.x);
    p.stridePhase += dt * Math.hypot(p.vel.x, p.vel.y) * 0.9;
  }

  private applyScreenCollisions(): void {
    for (const scr of this.offense) {
      if (!scr.screenActive) continue;
      for (const def of this.defense) {
        const d = dist2D(def.pos, scr.pos);
        if (d < 2.6 && def.frozenTimer <= 0) {
          def.frozenTimer = 0.55;
          def.moveType = 'frozen';
          def.vel.x *= 0.25;
          def.vel.y *= 0.25;
          const push = normalizeVec2({ x: def.pos.x - scr.pos.x, y: def.pos.y - scr.pos.y });
          def.pos = clampToCourt({
            x: def.pos.x + push.x * 0.55,
            y: def.pos.y + push.y * 0.55,
          });
        }
      }
    }
  }

  private applySoftSeparation(): void {
    const all = [...this.offense, ...this.defense];
    const minDist = 1.95;
    for (let i = 0; i < all.length; i++) {
      for (let j = i + 1; j < all.length; j++) {
        const a = all[i];
        const b = all[j];
        const dx = b.pos.x - a.pos.x;
        const dy = b.pos.y - a.pos.y;
        const d = Math.hypot(dx, dy);
        if (d > 0.01 && d < minDist) {
          const overlap = (minDist - d) * 0.42;
          const nx = dx / d;
          const ny = dy / d;
          a.pos = clampToCourt({ x: a.pos.x - nx * overlap, y: a.pos.y - ny * overlap });
          b.pos = clampToCourt({ x: b.pos.x + nx * overlap, y: b.pos.y + ny * overlap });
        }
      }
    }
  }

  private updatePlayerVerticals(dt: number): void {
    for (const p of [...this.offense, ...this.defense]) {
      if (p.jumpHeight > 0 || p.jumpVel > 0) {
        p.jumpHeight += p.jumpVel * dt;
        p.jumpVel -= 32.0 * dt;
        if (p.jumpHeight <= 0) {
          p.jumpHeight = 0;
          p.jumpVel = 0;
        }
      }
    }
  }

  private syncBallToDribbler(holder: CourtPlayerState, dt: number): void {
    const moving = Math.hypot(holder.vel.x, holder.vel.y) > 2.0;
    holder.dribblePhase += dt * (moving ? 9.5 : 6.2);
    const bounceWave = Math.abs(Math.sin(holder.dribblePhase));
    const currentSin = Math.sin(holder.dribblePhase);

    if (this.prevDribbleSin * currentSin < 0 && bounceWave < 0.25) {
      this.onBounceTimer += 1;
      if (this.mode === 'playable' && this.onBounceTimer % 2 === 0) {
        this.emitSound('bounce', moving ? 0.55 : 0.35);
      }
    }
    this.prevDribbleSin = currentSin;

    const handOffset = 1.15;
    const handAngle =
      holder.activeDribbleHand === 'L'
        ? holder.facing - Math.PI / 2
        : holder.facing + Math.PI / 2;
    this.ball.pos = {
      x: holder.pos.x + Math.cos(handAngle) * handOffset + Math.cos(holder.facing) * 0.45,
      y: holder.pos.y + Math.sin(handAngle) * handOffset + Math.sin(holder.facing) * 0.45,
      z: holder.jumpHeight > 0.2 ? 6.8 + holder.jumpHeight : 0.5 + bounceWave * 3.1,
    };
  }

  private updateBallFlight(dt: number): void {
    if (!this.ball.inFlight) return;
    this.ball.flightTime += dt;
    const t = clamp(this.ball.flightTime / Math.max(0.05, this.ball.flightDuration), 0, 1);

    const start = this.ball.startPos;
    const end = this.ball.targetPos;
    const x = start.x + (end.x - start.x) * t;
    const y = start.y + (end.y - start.y) * t;
    // Smooth parabolic arc peaking near t = 0.5
    const baseZ = start.z + (end.z - start.z) * t;
    const arcBoost = Math.sin(Math.PI * t) * Math.max(0, this.ball.arcPeakZ - (start.z + end.z) * 0.5);
    this.ball.pos = { x, y, z: baseZ + arcBoost };

    if (t >= 1) {
      if (this.ball.flightType === 'pass') {
        const target = this.getPlayerById(this.ball.targetId);
        this.ball.inFlight = false;
        this.ball.flightType = 'none';
        if (target) {
          this.ball.holderId = target.id;
          target.catchAndShootTimer = 1.45;
          target.rhythmCombo = Math.min(3, target.rhythmCombo + 1);
          target.rhythmTimer = 2.6;
        }
      } else if (this.ball.flightType === 'shot' && !this.ball.shotResolved) {
        this.resolveShotAtRim();
      } else if (this.ball.flightType === 'rebound') {
        this.ball.inFlight = false;
        this.ball.flightType = 'none';
      }
    }
  }

  private resolveShotAtRim(): void {
    this.ball.shotResolved = true;
    const shooter = this.getPlayerById(this.ball.shooterId);
    const made = this.ball.shotWillMake;
    const pts = this.ball.shotPoints;
    const isThree = this.ball.shotZone === 'three' || this.ball.shotZone === 'deep_three';
    const isDeep = this.ball.shotIsDeepThree;

    const shotPoint: ShotChartPoint = {
      x: this.ball.startPos.x,
      y: this.ball.startPos.y,
      made,
      zone: this.ball.shotZone,
      distanceFt: this.ball.shotDistanceFt,
      isDeepThree: isDeep,
      shooterId: this.ball.shooterId ?? 'unknown',
      contestPct: this.ball.shotContestPct,
      points: pts,
    };
    this.shotHistory.push(shotPoint);
    this.activeRecord.shots.push(shotPoint);

    const shooterStat = shooter ? this.sessionStats[shooter.id] : undefined;
    if (shooterStat) {
      shooterStat.fga++;
      if (isThree) shooterStat.threePa++;
      if (isDeep) shooterStat.deepThreePa++;
    }

    if (made) {
      this.offenseScore += pts;
      this.activeRecord.points += pts;
      this.netSwishTimer = 0.72;
      this.emitSound(this.venueTheme === 'campbell_park' ? 'chain_swish' : 'swish', 1);
      this.spawnBurst(HOOP_POS, RIM_Z - 0.5, isDeep ? '#f59e0b' : '#4ade80', isDeep ? 22 : 14);

      if (shooter) shooter.hotStreak = Math.min(4, shooter.hotStreak + 1);
      if (shooterStat) {
        shooterStat.pts += pts;
        shooterStat.fgm++;
        if (isThree) shooterStat.threePm++;
        if (isDeep) shooterStat.deepThreePm++;
      }

      // Attribute assist if pass led directly to basket.
      if (this.lastPasserId && this.lastPasserId !== this.ball.shooterId) {
        const passerStat = this.sessionStats[this.lastPasserId];
        if (passerStat) passerStat.ast++;
        this.activeRecord.assists++;
      }

      const headline = isDeep
        ? `SPLASH! ${this.ball.shotDistanceFt} FT`
        : this.ball.shotIsPullUp
          ? 'PULL-UP BUCKET!'
          : this.ball.shotZone === 'rim'
            ? 'TOUGH FINISH!'
            : 'SWISH!';
      this.lastOutcome = `${shooter?.roster.shortName ?? 'CU'} ${headline} (+${pts})`;
      this.addCallout(
        headline,
        `#${shooter?.roster.jersey ?? ''} ${shooter?.roster.shortName ?? ''} +${pts}`,
        HOOP_POS,
        12.2,
        isDeep ? '#fbbf24' : '#4ade80',
        1.55
      );
      this.pushLog(
        `#${shooter?.roster.jersey ?? ''} ${shooter?.roster.shortName ?? ''} makes ${this.ball.shotDistanceFt}ft ${isDeep ? 'DEEP 3' : this.ball.shotZone} (+${pts})`,
        isDeep ? 'deep' : 'make'
      );

      // Drop ball straight through net.
      this.ball.flightType = 'rebound';
      this.ball.flightTime = 0;
      this.ball.flightDuration = 0.55;
      this.ball.startPos = { x: HOOP_X, y: HOOP_Y, z: RIM_Z };
      this.ball.targetPos = { x: HOOP_X + this.rng.range(-1.5, 1.5), y: HOOP_Y + 2.2, z: 0.6 };
      this.ball.arcPeakZ = RIM_Z;
      this.possessionResetTimer = this.mode === 'headless_sim' ? 0.01 : 1.35;
    } else {
      // Missed shot: rim bounce + rebound battle!
      this.rimShakeTimer = 0.4;
      this.emitSound('rim', 1);
      if (shooter) shooter.hotStreak = 0;

      const bounceAngle = this.rng.range(0.18, Math.PI - 0.18);
      const bounceDist = isThree ? this.rng.range(6.5, 14.5) : this.rng.range(3.5, 8.5);
      const landSpot = clampToCourt({
        x: clamp(HOOP_X + Math.cos(bounceAngle) * bounceDist, 3, COURT_WIDTH - 3),
        y: clamp(HOOP_Y + Math.sin(bounceAngle) * bounceDist, 3, 28),
      });

      this.lastOutcome = `${shooter?.roster.shortName ?? 'CU'} miss (${this.ball.shotDistanceFt} ft, ${this.ball.shotContestPct}% contest)`;
      this.pushLog(
        `#${shooter?.roster.jersey ?? ''} ${shooter?.roster.shortName ?? ''} misses ${this.ball.shotDistanceFt}ft ${isDeep ? 'DEEP 3' : this.ball.shotZone} (${this.ball.shotContestPct}% contested)`,
        'miss'
      );

      // Determine offensive vs defensive rebound using rebounding ratings + distance to landing spot.
      let offScore = 0;
      let defScore = 0;
      let bestOff: CourtPlayerState | null = null;
      let bestOffVal = -999;

      for (const p of this.offense) {
        const heightBonus = (p.roster.biometrics.heightInches - 73) * 1.8;
        const val = p.roster.attributes.rebounding * 0.5 + heightBonus - dist2D(p.pos, landSpot) * 2.4;
        if (val > bestOffVal) {
          bestOffVal = val;
          bestOff = p;
        }
        offScore = Math.max(offScore, val);
      }
      for (const p of this.defense) {
        const heightBonus = (p.roster.biometrics.heightInches - 73) * 1.8;
        const val = p.roster.attributes.rebounding * 0.62 + heightBonus - dist2D(p.pos, landSpot) * 2.2 + 8;
        defScore = Math.max(defScore, val);
      }

      const offRebProb = clamp(0.24 + (offScore - defScore) * 0.008, 0.12, 0.42);
      const gotOffReb = this.rng.chance(offRebProb) && this.activeRecord.offRebounds < 2;

      this.ball.flightType = 'rebound';
      this.ball.flightTime = 0;
      this.ball.flightDuration = 0.6;
      this.ball.startPos = { x: HOOP_X, y: HOOP_Y, z: RIM_Z };
      this.ball.targetPos = { x: landSpot.x, y: landSpot.y, z: 3.4 };
      this.ball.arcPeakZ = RIM_Z + 3.8;

      if (gotOffReb && bestOff) {
        this.activeRecord.offRebounds++;
        if (this.sessionStats[bestOff.id]) this.sessionStats[bestOff.id].reb++;
        this.ball.inFlight = false;
        this.ball.flightType = 'none';
        this.ball.holderId = bestOff.id;
        this.shotClock = 14.0;
        this.lastPasserId = null;
        this.aiDecisionCooldown = 0.25;
        this.addCallout('OFF REBOUND!', `#${bestOff.roster.jersey} second chance`, bestOff.pos, 7.5, '#38bdf8', 1.1);
        this.pushLog(`OFF REB by #${bestOff.roster.jersey} ${bestOff.roster.shortName} (14s reset)`, 'play');
        if (this.mode === 'playable') {
          this.controlledPlayerId = bestOff.id;
        }
      } else {
        this.addCallout('MISS', 'Board secured', HOOP_POS, 11.5, '#f87171', 1.25);
        this.possessionResetTimer = this.mode === 'headless_sim' ? 0.01 : 1.2;
      }
    }
  }

  getLastPossessionRecord(): PossessionEndRecord {
    return this.activeRecord;
  }
}

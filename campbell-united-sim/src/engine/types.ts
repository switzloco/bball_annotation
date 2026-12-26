export interface Vec2 {
  x: number;
  y: number;
}

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export type TeamSide = 'offense' | 'defense';
export type SlotRole = 'PG' | 'SG' | 'SF' | 'PF' | 'C';
export type ShotZone = 'rim' | 'paint' | 'midrange' | 'three' | 'deep_three';
export type ShotGrade = 'A+' | 'A' | 'B' | 'C' | 'D' | 'F';

export type DefenseScheme =
  | 'man_balanced'
  | 'drop_pack'
  | 'switch_pressure'
  | 'zone_23'
  | 'park_crew';

export type RosterSquadTag = 'campbell_united' | 'campbell_park' | 'custom';

export type VenueTheme = 'majestic_hardwood' | 'campbell_park';
export type RulesMode = 'majestic_2_3' | 'park_1_2';
export type CameraMode = 'broadcast_25d' | 'tactical_2d';
export type EngineMode = 'playable' | 'play_runner' | 'headless_sim';
export type PossessionControlMode = 'offense_drill' | 'two_way';

export interface PlayerAttributes {
  ballHandle: number;
  speed: number;
  driveFinish: number;
  midPullUp: number;
  threePoint: number;
  deepRange: number;
  passing: number;
  perimeterDef: number;
  interiorDef: number;
  rebounding: number;
}

export type Handedness = 'R' | 'L' | 'Ambi';
export type BuildType = 'lean' | 'athletic' | 'stocky' | 'power';

export interface PlayerBiometrics {
  heightInches: number; // 65..84 (e.g., 69 = 5'9", 76 = 6'4")
  heightLabel: string;
  buildType: BuildType;
  dominantHand: Handedness;
  skinTone: string;
  hairColor: string;
  hairStyle: 'short' | 'bun' | 'buzz' | 'beard_full' | 'curly' | 'bald';
  beardStyle?: 'none' | 'stubble' | 'trimmed' | 'full';
  shoeColor: string;
  accessoryTag: 'blue_sleeves' | 'white_left_sleeve' | 'black_right_brace' | 'none';
  glasses?: boolean;
  customImageUrl?: string;
}

export interface PlayerCareerStats {
  gp: number;
  mpg: number;
  ppg: number;
  rpg: number;
  apg: number;
  threepmPg: number;
  threeRatePct: number;
  threePctFilm: number | null;
  fgPctFilm: number | null;
  gameScore: number;
  rings: number;
  activeHoliday26: boolean;
  highlightBadge?: string;
}

export interface RosterPlayer {
  id: string;
  name: string;
  shortName: string;
  jersey: string;
  role: string;
  defaultSlot: SlotRole;
  traits: string;
  squad?: RosterSquadTag;
  isCustomPlayer?: boolean;
  attributes: PlayerAttributes;
  biometrics: PlayerBiometrics;
  careerStats: PlayerCareerStats;
}

export interface SavedLineupPreset {
  id: string;
  name: string;
  badge: string;
  playerIds: [string, string, string, string, string];
  isBuiltIn?: boolean;
}

export interface OpponentSquad {
  id: DefenseScheme;
  name: string;
  shortName: string;
  description: string;
  primaryColor: string;
  accentColor: string;
  players: RosterPlayer[];
}

export type PlayerMoveType =
  | 'idle'
  | 'crossover'
  | 'stepback'
  | 'drive'
  | 'screen'
  | 'cut'
  | 'pullup'
  | 'jumpshot'
  | 'contest'
  | 'steal'
  | 'frozen';

export interface CourtPlayerState {
  id: string;
  slotIndex: number;
  team: TeamSide;
  roster: RosterPlayer;
  pos: Vec2;
  vel: Vec2;
  facing: number;
  stamina: number; // 0..100
  rhythmCombo: number; // 0..3
  rhythmTimer: number;
  moveTimer: number;
  moveType: PlayerMoveType;
  frozenTimer: number; // ankle-breaker / screen stun
  catchAndShootTimer: number;
  jumpHeight: number;
  jumpVel: number;
  dribblePhase: number;
  stridePhase: number;
  activeDribbleHand: 'R' | 'L';
  screenActive: boolean;
  assignmentIdx: number; // defensive man index
  waypointIdx: number;
  waypointWait: number;
  hasTriggeredPass: boolean;
  hotStreak: number; // consecutive makes
}

export interface BallState {
  holderId: string | null;
  pos: Vec3;
  vel: Vec3;
  inFlight: boolean;
  flightType: 'none' | 'pass' | 'shot' | 'rebound';
  flightTime: number;
  flightDuration: number;
  startPos: Vec3;
  targetPos: Vec3;
  arcPeakZ: number;
  shooterId: string | null;
  passerId: string | null;
  targetId: string | null;
  shotDistanceFt: number;
  shotZone: ShotZone;
  shotPoints: number;
  shotIsDeepThree: boolean;
  shotIsPullUp: boolean;
  shotIsCatchAndShoot: boolean;
  shotContestPct: number;
  shotMakeProb: number;
  shotWillMake: boolean;
  shotReleaseQuality: 'green' | 'early' | 'late' | 'ai';
  shotResolved: boolean;
}

export interface ShotMeterState {
  active: boolean;
  progress: number; // 0..1
  speed: number;
  greenCenter: number; // usually ~0.78
  greenWidth: number; // half-width or full width
  releaseQuality: 'none' | 'green' | 'good' | 'early' | 'late';
  feedbackText: string;
  feedbackTimer: number;
  shooterPos: Vec2;
  estimatedMakePct: number;
  distanceFt: number;
  isDeepThree: boolean;
}

export type PlayActionType =
  | 'spot'
  | 'deep_spot'
  | 'cut'
  | 'screen'
  | 'roll'
  | 'pop'
  | 'drive'
  | 'flare';

export interface PlayWaypoint {
  pos: Vec2;
  action: PlayActionType;
  waitSec?: number;
  screenDir?: number; // radians for screen bar
  label?: string;
}

export interface PlayPlayerTrack {
  slotIndex: number; // 0..4
  startPos: Vec2;
  waypoints: PlayWaypoint[];
}

export interface PlayDefinition {
  id: string;
  name: string;
  shortName: string;
  category: 'Spread' | 'PnR' | 'Action' | 'Baseline' | 'Custom';
  description: string;
  spacingNote: string;
  targetHandlerSlot: number;
  tracks: PlayPlayerTrack[];
  isCustom?: boolean;
}

export interface OverlayConfig {
  showGravity: boolean;
  showDrivingLane: boolean;
  showPlayArt: boolean;
  showShotChart: boolean;
  showPlayerNames: boolean;
  showDeepRings: boolean;
}

export interface DrivingLaneMetrics {
  opennessPct: number; // 0..100
  bestCorridorPoints: Vec2[];
  paintDefenders: number;
  avgDefenderDistFromRim: number;
  gravityStretchScore: number; // 0..100
}

export interface ShotProfile {
  zone: ShotZone;
  distanceFt: number;
  effectiveRangeFt: number;
  contestPct: number; // 0..100
  baseMakeProb: number; // 0..1
  greenWindowWidth: number;
  expectedPoints: number;
  grade: ShotGrade;
  isDeepThree: boolean;
  isLogoThree: boolean;
  isPullUp: boolean;
  isCatchAndShoot: boolean;
}

export interface FloatingCallout {
  id: number;
  text: string;
  subtext?: string;
  pos: Vec2;
  z: number;
  color: string;
  timer: number;
  maxTimer: number;
}

export interface ParticleVfx {
  pos: Vec3;
  vel: Vec3;
  color: string;
  size: number;
  timer: number;
  maxTimer: number;
}

export interface SoundEvent {
  type:
    | 'bounce'
    | 'pass'
    | 'squeak'
    | 'swish'
    | 'chain_swish'
    | 'rim'
    | 'green'
    | 'buzzer'
    | 'crossover';
  intensity?: number;
}

export interface PlayLogEntry {
  id: number;
  clockSec: number;
  possession: number;
  text: string;
  tag: 'make' | 'deep' | 'miss' | 'assist' | 'drive' | 'defense' | 'play';
}

export interface PlayerSessionStat {
  playerId: string;
  name: string;
  jersey: string;
  pts: number;
  fgm: number;
  fga: number;
  threePm: number;
  threePa: number;
  deepThreePm: number;
  deepThreePa: number;
  ast: number;
  reb: number;
  tov: number;
}

export interface PossessionTelemetry {
  possession: number;
  shotClock: number;
  offenseScore: number;
  defenseScore: number;
  activeTeam: TeamSide;
  activePlayName: string;
  handlerId: string | null;
  handlerName: string;
  handlerJersey: string;
  handlerHeightLabel: string;
  handlerHand: Handedness;
  handlerOvr: number;
  handlerStamina: number;
  handlerRhythm: number;
  handlerShotProfile: ShotProfile | null;
  drivingLane: DrivingLaneMetrics;
  playElapsedSec: number;
  netSwishTimer: number;
  rimShakeTimer: number;
  lastOutcome: string;
  isPaused: boolean;
}

export interface HumanInputState {
  moveX: number; // -1..1
  moveY: number; // -1..1 (positive = downcourt away from hoop, negative = toward hoop)
  sprint: boolean;
  shootHeld: boolean;
  shootJustPressed: boolean;
  shootJustReleased: boolean;
  crossoverPressed: boolean;
  stepbackPressed: boolean;
  passPressed: boolean;
  iconPassSlot: number | null; // 0..4
  callScreenPressed: boolean;
  triggerPlayPressed: boolean;
}

export interface ShotChartPoint {
  x: number;
  y: number;
  made: boolean;
  zone: ShotZone;
  distanceFt: number;
  isDeepThree: boolean;
  shooterId: string;
  contestPct: number;
  points: number;
}

export interface ZoneBreakdownRow {
  zone: ShotZone;
  label: string;
  attempts: number;
  makes: number;
  sharePct: number;
  fgPct: number;
  ppp: number;
}

export interface PlayerSimBoxScore {
  playerId: string;
  name: string;
  shortName: string;
  jersey: string;
  pts: number;
  fga: number;
  fgm: number;
  threePa: number;
  threePm: number;
  deepThreePa: number;
  deepThreePm: number;
  ast: number;
  reb: number;
  tov: number;
  pp100: number;
  efgPct: number;
}

export interface BatchSimConfig {
  label: string;
  playId: string;
  defenseScheme: DefenseScheme;
  deepRangeModifier: number; // -20..+20
  threePointModifier?: number; // -15..+15
  rulesMode: RulesMode;
  possessions: number;
}

export interface BatchSimSummary {
  config: BatchSimConfig;
  possessions: number;
  totalPoints: number;
  ppp: number;
  fgm: number;
  fga: number;
  fgPct: number;
  efgPct: number;
  threePm: number;
  threePa: number;
  threePct: number;
  threeRatePct: number;
  deepThreePm: number;
  deepThreePa: number;
  deepThreePct: number;
  deepThreeRatePct: number;
  rimRatePct: number;
  midRatePct: number;
  assists: number;
  turnovers: number;
  offRebounds: number;
  avgDrivingLaneOpenness: number;
  avgDefenderDistFromRim: number;
  avgGravityStretch: number;
  avgShotContestPct: number;
  avgShotDistanceFt: number;
  zoneBreakdown: ZoneBreakdownRow[];
  shotChart: ShotChartPoint[];
  playerBoxScore: PlayerSimBoxScore[];
  runtimeMs: number;
}

export interface StrategyComparisonResult {
  a: BatchSimSummary;
  b: BatchSimSummary;
  pppDelta: number; // A - B
  efgDelta: number;
  opennessDelta: number;
  defenderDistDelta: number;
  deep3RateDelta: number;
  rimRateDelta: number;
  contestDelta: number;
  insightHeadline: string;
  insightDetail: string;
}

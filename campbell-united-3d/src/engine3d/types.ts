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
export type Handedness = 'R' | 'L' | 'Ambi';
export type BuildType = 'lean' | 'athletic' | 'stocky' | 'power';
export type VenueTheme = 'campbell_park' | 'majestic_hardwood';
export type RulesMode = 'park_1_2' | 'majestic_2_3';
export type Camera3DMode = '2k_low' | 'broadcast_3d' | 'courtside';
export type DefenseScheme =
  | 'park_ogs'
  | 'campbell_united'
  | 'park_crew'
  | 'man_balanced'
  | 'drop_pack'
  | 'switch_pressure'
  | 'zone_23';
export type RosterSquadTag = 'campbell_united' | 'campbell_park' | 'custom';
export type PossessionPhase =
  | 'user_offense'
  | 'user_defense'
  | 'loose_rebound'
  | 'resetting'
  | 'game_over';

export type CheckBallState = 'none' | 'defender_check' | 'await_pass_in';

export interface PlayerQuirk {
  id: string;
  badge: string;
  summary: string;
  callout?: string;
  knockdownFouls?: boolean;
}

export interface PlayerMatchStat {
  playerId: string;
  shortName: string;
  jersey: string;
  team: 'home' | 'away';
  pts: number;
  fgm: number;
  fga: number;
  deepFgm: number;
  deepFga: number;
  ast: number;
  reb: number;
  stl: number;
  blk: number;
  pf: number;
}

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

export interface PlayerBiometrics {
  heightInches: number;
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
  quirk?: PlayerQuirk;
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
  | 'drive'
  | 'hesi'
  | 'crossover'
  | 'between_legs'
  | 'behind_back'
  | 'in_and_out'
  | 'eurostep'
  | 'spin_move'
  | 'stepback'
  | 'screen'
  | 'cut'
  | 'pullup'
  | 'jumpshot'
  | 'layup'
  | 'floater'
  | 'dunk'
  | 'pass'
  | 'contest'
  | 'steal'
  | 'rebound'
  | 'frozen'
  | 'check_hold'
  | 'fouled_stumble'
  | 'knockdown'
  | 'foul_shove';

export interface CourtPlayer3D {
  id: string;
  slotIndex: number;
  team: TeamSide;
  roster: RosterPlayer;
  pos: Vec2; // Court x (0..50), y (0=baseline..47=midcourt) in feet
  vel: Vec2;
  facing: number; // radians; look/rim target facing (0 = facing +y)
  bodyFacing: number; // smoothed lower-body locomotion yaw
  leanAngle: number; // lateral turn bank (radians)
  stamina: number;
  rhythmCombo: number;
  rhythmTimer: number;
  moveTimer: number;
  moveDuration: number; // total duration of active move (for normalized 0..1 phase)
  moveDir: number; // -1 or +1 direction of active crossover/euro/spin
  moveBurstVel: Vec2; // smooth root-motion velocity curve (zero teleports!)
  moveType: PlayerMoveType;
  gatherProgress: number; // 0..1 gather/elevation curve during shot/layup/dunk
  followThroughTimer: number; // holds gooseneck follow-through cleanly after release
  frozenTimer: number;
  catchAndShootTimer: number;
  jumpZ: number;
  jumpVel: number;
  stridePhase: number;
  dribblePhase: number;
  sizeupPhase: number;
  activeDribbleHand: 'R' | 'L';
  prevDribbleHand: 'R' | 'L';
  screenActive: boolean;
  assignmentIdx: number;
  hotStreak: number;
  stealCooldown: number;
  plantTimer?: number;
}

export interface Ball3DState {
  holderId: string | null;
  pos: Vec3; // x (0..50), y (0=baseline..47=midcourt), z (height above floor) in ft
  vel: Vec3;
  spin: Vec3;
  inFlight: boolean;
  flightType: 'none' | 'pass' | 'shot' | 'loose' | 'rebound';
  shooterId: string | null;
  passerId: string | null;
  targetId: string | null;
  passStartPos: Vec3;
  passTargetPos: Vec3;
  passTime: number;
  passDuration: number;
  shotDistanceFt: number;
  shotPoints: number;
  shotIsDeepThree: boolean;
  shotContestPct: number;
  shotReleaseQuality: 'green' | 'good' | 'early' | 'late' | 'ai';
  shotResolved: boolean;
  hasHitRim: boolean;
  hasPassedRimPlane: boolean;
  prevZ: number;
  lastRimBounceAt: number;
  blockChecked: boolean;
  ballMode?:
    | 'dribble'
    | 'hesi_hang'
    | 'cross_whip'
    | 'in_and_out'
    | 'gather_pocket'
    | 'set_point'
    | 'layup_scoop'
    | 'dunk_cock';
  crossProgress?: number;
  crossFromHand?: 'L' | 'R';
  crossToHand?: 'L' | 'R';
}

export interface ShotMeter3D {
  active: boolean;
  progress: number;
  speed: number;
  greenCenter: number;
  greenWidth: number;
  releaseQuality: 'none' | 'green' | 'good' | 'early' | 'late';
  feedbackText: string;
  feedbackTimer: number;
  distanceFt: number;
  isDeepThree: boolean;
  isLogoThree: boolean;
  estimatedMakePct: number;
}

export interface SoundEvent3D {
  type:
    | 'bounce'
    | 'pass'
    | 'squeak'
    | 'swish'
    | 'chain_swish'
    | 'rim'
    | 'backboard'
    | 'block'
    | 'steal'
    | 'green'
    | 'crossover'
    | 'buzzer'
    | 'whistle'
    | 'vocal_oof'
    | 'vocal_ah'
    | 'foul_knockdown';
  intensity?: number;
}

export interface Callout3D {
  id: number;
  text: string;
  subtext?: string;
  color: string;
  pos: Vec3;
  timer: number;
  maxTimer: number;
}

export interface HumanInput3D {
  moveX: number; // Screen-relative right (+1) / left (-1)
  moveY: number; // Screen-relative down (+1) / up (-1)
  sprint: boolean;
  shootHeld: boolean;
  shootJustPressed: boolean;
  shootJustReleased: boolean;
  hesiPressed: boolean;
  crossoverPressed: boolean;
  stepbackPressed: boolean;
  passPressed: boolean;
  iconPassSlot: number | null;
  callScreenPressed: boolean;
  callPlayPressed?: boolean;
  blockPressed: boolean;
  stealPressed: boolean;
  switchDefPressed: boolean;
  reboundPressed: boolean;
}

export interface GameTelemetry3D {
  offenseScore: number;
  defenseScore: number;
  shotClock: number;
  possession: number;
  phase: PossessionPhase;
  userHasBallTeam: boolean;
  controlledPlayerId: string | null;
  controlledJersey: string;
  controlledName: string;
  controlledHeightLabel: string;
  controlledHand: Handedness;
  controlledOvr: number;
  controlledStamina: number;
  controlledRhythm: number;
  controlledRoleText: string;
  activePlayLabel?: string;
  playTargetId?: string | null;
  actionHint: 'SHOOT' | 'LAYUP' | 'FLOATER' | 'DUNK';
  crossHint: 'CROSS' | 'EURO' | 'SPIN';
  distanceFt: number;
  isThree: boolean;
  isDeepThree: boolean;
  isLogoThree: boolean;
  contestPct: number;
  estimatedMakePct: number;
  grade: 'A+' | 'A' | 'B' | 'C' | 'D' | 'F';
  shotMeter: ShotMeter3D;
  lastOutcome: string;
  calloutText: string;
  calloutColor: string;
  calloutSubtext: string;
  calloutVisible: boolean;
  defensiveBlocks: number;
  defensiveSteals: number;
  totalRebounds: number;
  totalFouls: number;
  checkState: CheckBallState;
  controlledQuirkBadge?: string;
  targetScore: number;
  isGamePoint: boolean;
  winnerSide: 'home' | 'away' | null;
  walkOffText: string;
  homeTeamName: string;
  homeStats: PlayerMatchStat[];
  awayStats: PlayerMatchStat[];
  mvpStat: PlayerMatchStat | null;
}

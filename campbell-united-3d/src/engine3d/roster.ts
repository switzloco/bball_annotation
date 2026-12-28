import type {
  BuildType,
  DefenseScheme,
  Handedness,
  OpponentSquad,
  PlayerAttributes,
  PlayerBiometrics,
  PlayerQuirk,
  RosterPlayer,
  SavedLineupPreset,
} from './types';

export function getPlayerQuirk(roster: RosterPlayer): PlayerQuirk | undefined {
  return roster.quirk;
}

export function isKnockdownEnforcer(roster: RosterPlayer): boolean {
  const shortLower = roster.shortName.toLowerCase();
  return Boolean(
    roster.quirk?.knockdownFouls ||
      roster.id.includes('pk_18_kevin') ||
      roster.id.includes('pk_28_omar') ||
      shortLower === 'kevin' ||
      shortLower === 'omar'
  );
}

export function formatHeightInches(inches: number): string {
  const clamped = Math.round(Math.max(60, Math.min(90, inches)));
  const ft = Math.floor(clamped / 12);
  const rem = clamped % 12;
  return `${ft}'${rem}"`;
}

/**
 * Computes a 2K-style overall skill level (65..98) blending top-4 archetype
 * strengths with all-around two-way balance.
 */
export function computePlayerOvr(attrs: PlayerAttributes): number {
  const vals = [
    attrs.ballHandle,
    attrs.speed,
    attrs.driveFinish,
    attrs.midPullUp,
    attrs.threePoint,
    attrs.deepRange,
    attrs.passing,
    attrs.perimeterDef,
    attrs.interiorDef,
    attrs.rebounding,
  ].sort((a, b) => b - a);
  const top4Avg = (vals[0] + vals[1] + vals[2] + vals[3]) / 4;
  const allAvg = vals.reduce((s, v) => s + v, 0) / vals.length;
  const weighted = top4Avg * 0.52 + allAvg * 0.48;
  return Math.round(Math.max(65, Math.min(98, weighted)));
}

export interface SkillTierInfo {
  label: string;
  colorClass: string;
  badgeBg: string;
}

export function getSkillTierInfo(ovr: number): SkillTierInfo {
  if (ovr >= 88) {
    return {
      label: 'All-Majestic',
      colorClass: 'text-amber-300',
      badgeBg: 'border-amber-400/50 bg-amber-500/20 text-amber-200',
    };
  }
  if (ovr >= 82) {
    return {
      label: 'Starter Core',
      colorClass: 'text-emerald-300',
      badgeBg: 'border-emerald-400/45 bg-emerald-500/15 text-emerald-200',
    };
  }
  if (ovr >= 76) {
    return {
      label: 'Rotation Threat',
      colorClass: 'text-sky-300',
      badgeBg: 'border-sky-400/45 bg-sky-500/15 text-sky-200',
    };
  }
  return {
    label: 'Role Specialist',
    colorClass: 'text-slate-300',
    badgeBg: 'border-slate-600/60 bg-slate-700/40 text-slate-200',
  };
}

function parkStats() {
  return {
    gp: 0,
    mpg: 0,
    ppg: 0,
    rpg: 0,
    apg: 0,
    threepmPg: 0,
    threeRatePct: 0,
    threePctFilm: null,
    fgPctFilm: null,
    gameScore: 0,
    rings: 0,
    activeHoliday26: false,
  };
}

/**
 * Full Campbell United + Campbell Park Pickup Crew roster grounded in
 * data/cu_franchise_roster.json and crew_master_roster.json.
 * Sorted deterministically by competitive metric tier (D1: GameScore / GP / MPG)
 * at the top, followed by CU veterans/alumni and the full Campbell Park crew.
 */
export const CAMPBELL_UNITED_BASE_ROSTER: RosterPlayer[] = [
  {
    id: 'cu_44_christian',
    name: 'Christian Raslowsky',
    shortName: 'Christian',
    jersey: '44',
    role: 'Two-Way Point Forward',
    defaultSlot: 'PF',
    squad: 'campbell_united',
    traits: 'Coast-to-coast drives, double-double glass control, playmaking hub & pull-up 3PT',
    quirk: {
      id: 'christian_elevator',
      badge: '🚀 POCKET ELEVATOR',
      summary: `6'2" playing like 6'8" — seals deep and explodes vertically`,
      callout: 'ELEVATOR UP!',
    },
    attributes: {
      ballHandle: 84,
      speed: 82,
      driveFinish: 90,
      midPullUp: 80,
      threePoint: 78,
      deepRange: 76,
      passing: 88,
      perimeterDef: 82,
      interiorDef: 84,
      rebounding: 93,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#f1c7a5',
      hairColor: '#c9a66b',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#e2e8f0',
      accessoryTag: 'blue_sleeves',
    },
    careerStats: {
      gp: 63,
      mpg: 34.3,
      ppg: 18.8,
      rpg: 9.6,
      apg: 3.7,
      threepmPg: 2.16,
      threeRatePct: 31.1,
      threePctFilm: 35.3,
      fgPctFilm: 41.0,
      gameScore: 27.8,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: 'All-Time PTS/REB/AST Leader',
    },
  },
  {
    id: 'cu_4_adam',
    name: 'Adam Fecteau',
    shortName: 'Adam',
    jersey: '4',
    role: 'Wing Scorer / Rim Protector',
    defaultSlot: 'SG',
    squad: 'campbell_united',
    traits: 'Transition pull-up 3PT, deep right-wing range, slasher & weak-side shot blocker',
    quirk: {
      id: 'adam_weakside_swat',
      badge: '🦅 WEAKSIDE SWAT',
      summary: 'Lurks off-ball to pin layups & pull up in transition',
      callout: 'GET THAT OUT!',
    },
    attributes: {
      ballHandle: 78,
      speed: 84,
      driveFinish: 83,
      midPullUp: 82,
      threePoint: 84,
      deepRange: 84,
      passing: 76,
      perimeterDef: 81,
      interiorDef: 82,
      rebounding: 72,
    },
    biometrics: {
      heightInches: 75,
      heightLabel: `6'3"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#e8bc98',
      hairColor: '#6d4c33',
      hairStyle: 'short',
      beardStyle: 'trimmed',
      shoeColor: '#f8fafc',
      accessoryTag: 'white_left_sleeve',
    },
    careerStats: {
      gp: 80,
      mpg: 29.1,
      ppg: 11.2,
      rpg: 4.2,
      apg: 2.3,
      threepmPg: 1.85,
      threeRatePct: 43.5,
      threePctFilm: 35.8,
      fgPctFilm: 44.6,
      gameScore: 14.9,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: 'All-Time GP & 3PM Leader',
    },
  },
  {
    id: 'cu_31_evan',
    name: 'Evan Kovarik',
    shortName: 'Evan',
    jersey: '31',
    role: 'Guard-Forward / Primary Handler',
    defaultSlot: 'PG',
    squad: 'campbell_united',
    traits: 'Ball-handling rhythm, hard drives into pull-ups, drive-and-kick & 46% film 3PT',
    quirk: {
      id: 'evan_orange_turbo',
      badge: '🧡 ORANGE-SHOE TURBO',
      summary: 'Bright orange kicks pushing the pace off every make or miss',
      callout: 'PUSH THE PACE!',
    },
    attributes: {
      ballHandle: 88,
      speed: 86,
      driveFinish: 84,
      midPullUp: 85,
      threePoint: 85,
      deepRange: 82,
      passing: 85,
      perimeterDef: 82,
      interiorDef: 72,
      rebounding: 78,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#f0c5a0',
      hairColor: '#b56e3a',
      hairStyle: 'short',
      beardStyle: 'trimmed',
      shoeColor: '#f97316',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 66,
      mpg: 26.9,
      ppg: 10.3,
      rpg: 5.8,
      apg: 1.8,
      threepmPg: 0.88,
      threeRatePct: 22.2,
      threePctFilm: 46.3,
      fgPctFilm: 46.1,
      gameScore: 15.4,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: '2× Season Assist Leader',
    },
  },
  {
    id: 'cu_16_chris',
    name: 'Chris',
    shortName: 'Chris',
    jersey: '16',
    role: 'Center-Forward / Interior Anchor',
    defaultSlot: 'C',
    squad: 'campbell_united',
    traits: 'Physical screens, rim wall, elite rebounding & pick-and-pop 3PT stretch',
    quirk: {
      id: 'chris_brick_wall',
      badge: '🧱 BRICK-WALL SCREEN',
      summary: 'Sets screens that rattle fillings in the paint',
      callout: 'BRICK WALL!',
    },
    attributes: {
      ballHandle: 62,
      speed: 70,
      driveFinish: 82,
      midPullUp: 74,
      threePoint: 79,
      deepRange: 72,
      passing: 72,
      perimeterDef: 70,
      interiorDef: 88,
      rebounding: 92,
    },
    biometrics: {
      heightInches: 76,
      heightLabel: `6'4"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#ecc29f',
      hairColor: '#3a2b20',
      hairStyle: 'beard_full',
      beardStyle: 'full',
      shoeColor: '#f1f5f9',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 20,
      mpg: 31.9,
      ppg: 10.8,
      rpg: 8.2,
      apg: 1.6,
      threepmPg: 1.2,
      threeRatePct: 27.0,
      threePctFilm: 40.0,
      fgPctFilm: 44.9,
      gameScore: 14.5,
      rings: 1,
      activeHoliday26: true,
      highlightBadge: 'Fall ’26 Champion',
    },
  },
  {
    id: 'cu_22_matt',
    name: 'Matt Mocherman',
    shortName: 'Matt',
    jersey: '22',
    role: 'Forward-Center / Stretch Big',
    defaultSlot: 'C',
    squad: 'campbell_united',
    traits: '3× season rebound leader, physical box-outs & 46% film pick-and-pop 3PT',
    attributes: {
      ballHandle: 64,
      speed: 71,
      driveFinish: 81,
      midPullUp: 76,
      threePoint: 82,
      deepRange: 74,
      passing: 70,
      perimeterDef: 68,
      interiorDef: 83,
      rebounding: 90,
    },
    biometrics: {
      heightInches: 76,
      heightLabel: `6'4"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#ebbf9b',
      hairColor: '#543c2c',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#94a3b8',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 79,
      mpg: 21.6,
      ppg: 9.2,
      rpg: 6.4,
      apg: 1.2,
      threepmPg: 0.71,
      threeRatePct: 19.1,
      threePctFilm: 46.2,
      fgPctFilm: 49.4,
      gameScore: 13.6,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: '3× Rebound Leader',
    },
  },
  {
    id: 'cu_12_corey',
    name: 'Corey Randolph',
    shortName: 'Corey',
    jersey: '12',
    role: 'Two-Way Guard / Wing',
    defaultSlot: 'SG',
    squad: 'campbell_united',
    traits: '49% film 3PT sniper, crisp spot-up/pull-up guard & passing-lane defender',
    attributes: {
      ballHandle: 79,
      speed: 81,
      driveFinish: 74,
      midPullUp: 80,
      threePoint: 87,
      deepRange: 83,
      passing: 77,
      perimeterDef: 80,
      interiorDef: 66,
      rebounding: 66,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#c88f68',
      hairColor: '#1f1815',
      hairStyle: 'buzz',
      beardStyle: 'stubble',
      shoeColor: '#cbd5e1',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 63,
      mpg: 24.7,
      ppg: 6.7,
      rpg: 3.4,
      apg: 1.3,
      threepmPg: 1.22,
      threeRatePct: 51.3,
      threePctFilm: 49.1,
      fgPctFilm: 51.0,
      gameScore: 9.1,
      rings: 2,
      activeHoliday26: true,
      highlightBadge: '49.1% Film 3PT',
    },
  },
  {
    id: 'cu_7_nick',
    name: 'Nick Switzer',
    shortName: 'Nick',
    jersey: '7',
    role: 'Wing Spacer / Secondary Passer',
    defaultSlot: 'SF',
    squad: 'campbell_united',
    traits: '82% 3PT shot-diet spacer, deep-range floor stretcher & swing passer',
    quirk: {
      id: 'nick_parking_lot',
      badge: '🅿️ PARKING LOT RANGE',
      summary: 'Spots up 4 feet behind the arc just to stretch the zone',
      callout: 'FROM CAMPBELL AVE!',
    },
    attributes: {
      ballHandle: 76,
      speed: 78,
      driveFinish: 68,
      midPullUp: 76,
      threePoint: 86,
      deepRange: 88,
      passing: 81,
      perimeterDef: 75,
      interiorDef: 63,
      rebounding: 62,
    },
    biometrics: {
      heightInches: 69,
      heightLabel: `5'9"`,
      buildType: 'stocky',
      dominantHand: 'R',
      skinTone: '#f2c8a8',
      hairColor: '#c27b48',
      hairStyle: 'bun',
      beardStyle: 'trimmed',
      shoeColor: '#334155',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 63,
      mpg: 27.4,
      ppg: 5.9,
      rpg: 2.9,
      apg: 1.4,
      threepmPg: 1.63,
      threeRatePct: 82.4,
      threePctFilm: 38.7,
      fgPctFilm: 40.9,
      gameScore: 8.5,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: '82.4% 3PT Rate',
    },
  },
  {
    id: 'cu_20_shane',
    name: 'Shane Hoffman',
    shortName: 'Shane',
    jersey: '20',
    role: 'Forward-Wing / Floor Spacer',
    defaultSlot: 'SF',
    squad: 'campbell_united',
    traits: 'Corner/wing catch-and-shoot 3PT (78% 3PT rate), middle cuts & OT game-winner',
    attributes: {
      ballHandle: 67,
      speed: 76,
      driveFinish: 74,
      midPullUp: 73,
      threePoint: 83,
      deepRange: 81,
      passing: 71,
      perimeterDef: 74,
      interiorDef: 70,
      rebounding: 64,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#eabfa0',
      hairColor: '#5c4030',
      hairStyle: 'short',
      beardStyle: 'trimmed',
      shoeColor: '#1e293b',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 62,
      mpg: 23.6,
      ppg: 5.1,
      rpg: 2.4,
      apg: 0.9,
      threepmPg: 1.34,
      threeRatePct: 78.3,
      threePctFilm: 36.2,
      fgPctFilm: 40.0,
      gameScore: 6.7,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: 'OT Game-Winner (G4)',
    },
  },
  {
    id: 'cu_24_george',
    name: 'George',
    shortName: 'George',
    jersey: '24',
    role: 'Power Forward / Screen Anchor',
    defaultSlot: 'C',
    squad: 'campbell_united',
    traits: 'Brick-wall ball screens, 57% paint finishing & glass battles (interior non-shooter)',
    attributes: {
      ballHandle: 56,
      speed: 68,
      driveFinish: 86,
      midPullUp: 62,
      threePoint: 48,
      deepRange: 44,
      passing: 65,
      perimeterDef: 65,
      interiorDef: 86,
      rebounding: 84,
    },
    biometrics: {
      heightInches: 76,
      heightLabel: `6'4"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#e6b896',
      hairColor: '#2d201a',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#7f1d1d',
      accessoryTag: 'black_right_brace',
    },
    careerStats: {
      gp: 67,
      mpg: 22.8,
      ppg: 5.6,
      rpg: 4.4,
      apg: 0.6,
      threepmPg: 0.03,
      threeRatePct: 1.3,
      threePctFilm: 0.0,
      fgPctFilm: 57.4,
      gameScore: 8.2,
      rings: 3,
      activeHoliday26: true,
      highlightBadge: '57.4% Film FG',
    },
  },
  {
    id: 'cu_9_aaron',
    name: 'Aaron',
    shortName: 'Aaron',
    jersey: '9',
    role: 'Two-Way Slashing Wing',
    defaultSlot: 'SG',
    squad: 'campbell_united',
    traits: 'Explosive left-baseline drives, reverse rim finishes & transition leak-outs',
    attributes: {
      ballHandle: 78,
      speed: 89,
      driveFinish: 88,
      midPullUp: 70,
      threePoint: 58,
      deepRange: 52,
      passing: 66,
      perimeterDef: 80,
      interiorDef: 68,
      rebounding: 70,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'athletic',
      dominantHand: 'L',
      skinTone: '#d9a480',
      hairColor: '#231c18',
      hairStyle: 'buzz',
      beardStyle: 'none',
      shoeColor: '#0f172a',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 15,
      mpg: 22.3,
      ppg: 9.9,
      rpg: 4.0,
      apg: 0.5,
      threepmPg: 0.07,
      threeRatePct: 1.5,
      threePctFilm: 33.3,
      fgPctFilm: 49.5,
      gameScore: 10.4,
      rings: 1,
      activeHoliday26: true,
      highlightBadge: 'Lefty Baseline Slasher',
    },
  },
  {
    id: 'cu_8_eugene',
    name: 'Eugene Kim',
    shortName: 'Eugene',
    jersey: '8',
    role: 'Alumni Combo Guard / Deep Sniper',
    defaultSlot: 'PG',
    squad: 'campbell_united',
    traits: 'High-volume deep pull-up 3PT launcher (franchise record 10× 3PM in a game)',
    quirk: {
      id: 'eugene_heat_check',
      badge: '☄️ 41-PT HEAT CHECK',
      summary: 'One make means the next pull-up is coming from 30 feet',
      callout: 'HEAT CHECK!!',
    },
    attributes: {
      ballHandle: 87,
      speed: 85,
      driveFinish: 80,
      midPullUp: 86,
      threePoint: 93,
      deepRange: 95,
      passing: 82,
      perimeterDef: 76,
      interiorDef: 60,
      rebounding: 68,
    },
    biometrics: {
      heightInches: 75,
      heightLabel: `6'3"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#f0c9a5',
      hairColor: '#1b1a19',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#eab308',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 36,
      mpg: 32.2,
      ppg: 16.7,
      rpg: 5.9,
      apg: 2.4,
      threepmPg: 3.47,
      threeRatePct: 56.1,
      threePctFilm: 39.1,
      fgPctFilm: 46.2,
      gameScore: 22.4,
      rings: 2,
      activeHoliday26: false,
      highlightBadge: '10× 3PM Game Record',
    },
  },
  {
    id: 'cu_11_jeff',
    name: 'Jeff Dunnam',
    shortName: 'Jeff',
    jersey: '11',
    role: 'Veteran Wing Spacer',
    defaultSlot: 'SF',
    squad: 'campbell_united',
    traits: '9-season Campbell United original; steady ball-mover & 57.1% film catch-and-shoot 3PT',
    attributes: {
      ballHandle: 72,
      speed: 75,
      driveFinish: 70,
      midPullUp: 75,
      threePoint: 86,
      deepRange: 80,
      passing: 79,
      perimeterDef: 76,
      interiorDef: 65,
      rebounding: 64,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#ecc2a0',
      hairColor: '#5c4030',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#cbd5e1',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 29,
      mpg: 11.7,
      ppg: 4.5,
      rpg: 2.8,
      apg: 1.3,
      threepmPg: 0.83,
      threeRatePct: 52.2,
      threePctFilm: 57.1,
      fgPctFilm: 75.0,
      gameScore: 7.0,
      rings: 1,
      activeHoliday26: false,
      highlightBadge: '9-Season CU Original',
    },
  },
  {
    id: 'cu_30_wes',
    name: 'Wes',
    shortName: 'Wes',
    jersey: '30',
    role: 'Point Guard / Facilitator',
    defaultSlot: 'PG',
    squad: 'campbell_united',
    traits: '8-season Campbell United guard; steady floor general & 60% film spot-up 3PT',
    attributes: {
      ballHandle: 84,
      speed: 82,
      driveFinish: 73,
      midPullUp: 77,
      threePoint: 82,
      deepRange: 75,
      passing: 86,
      perimeterDef: 78,
      interiorDef: 60,
      rebounding: 58,
    },
    biometrics: {
      heightInches: 71,
      heightLabel: `5'11"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#ecc2a0',
      hairColor: '#453227',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#94a3b8',
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 28,
      mpg: 22.6,
      ppg: 5.5,
      rpg: 1.6,
      apg: 1.9,
      threepmPg: 0.46,
      threeRatePct: 20.3,
      threePctFilm: 60.0,
      fgPctFilm: 60.7,
      gameScore: 7.5,
      rings: 2,
      activeHoliday26: false,
      highlightBadge: '2× Champion PG',
    },
  },

  // === Full Campbell Park & Pickup Crew (verified in crew_master_roster.json) ===
  {
    id: 'pk_2_mo',
    name: 'Mo S',
    shortName: 'Mo S',
    jersey: '2',
    role: 'Two-Way Wing Shooter',
    defaultSlot: 'SF',
    squad: 'campbell_park',
    traits: 'Perimeter catch-and-shoot 3s, transition ball-push & weak-side blocks',
    quirk: {
      id: 'mo_s_two_stride',
      badge: '⚡ 2-STRIDE BREAK',
      summary: 'Grabs the rebound and is already at the arc in two strides',
      callout: 'COAST TO COAST!',
    },
    attributes: {
      ballHandle: 82,
      speed: 86,
      driveFinish: 86,
      midPullUp: 82,
      threePoint: 89,
      deepRange: 86,
      passing: 80,
      perimeterDef: 82,
      interiorDef: 80,
      rebounding: 82,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#633c26',
      hairColor: '#14110f',
      hairStyle: 'short',
      beardStyle: 'trimmed',
      shoeColor: '#f8fafc',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Perimeter 3PT & Transition' },
  },
  {
    id: 'pk_22_mohammed',
    name: 'Mo Atef',
    shortName: 'Mo Atef',
    jersey: '22',
    role: 'Physical Two-Way Wing',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Treats Saturday runs like Game 7; physical wing defense, glass battles & spot-up 3s',
    quirk: {
      id: 'mo_atef_game7',
      badge: '🔥 GAME 7 MO',
      summary: 'Treats 3–2 at Campbell Park like NBA Finals Game 7',
      callout: 'GAME 7 DEFENSE!',
    },
    attributes: {
      ballHandle: 74,
      speed: 80,
      driveFinish: 76,
      midPullUp: 75,
      threePoint: 79,
      deepRange: 75,
      passing: 74,
      perimeterDef: 79,
      interiorDef: 72,
      rebounding: 76,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'stocky',
      dominantHand: 'R',
      skinTone: '#d2a179',
      hairColor: '#181412',
      hairStyle: 'short',
      beardStyle: 'full',
      shoeColor: '#cbd5e1',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Saturday Game 7 Motor' },
  },
  {
    id: 'pk_11_robin',
    name: 'Robin',
    shortName: 'Robin',
    jersey: '11',
    role: 'Park Wing / Floor Spacer',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Spot-up wing 3s, steady ball movement & zero patience for smoked layups',
    quirk: {
      id: 'robin_no_smoked',
      badge: '😤 NO SMOKED LAYUPS',
      summary: 'Audibly groans whenever anyone misses inside 6 feet',
      callout: 'NO SMOKED LAYUPS!',
    },
    attributes: {
      ballHandle: 77,
      speed: 78,
      driveFinish: 76,
      midPullUp: 78,
      threePoint: 81,
      deepRange: 77,
      passing: 79,
      perimeterDef: 77,
      interiorDef: 68,
      rebounding: 70,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#d9a480',
      hairColor: '#1f1916',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#e2e8f0',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Park Wing Spacer' },
  },
  {
    id: 'pk_15_josh',
    name: 'Josh',
    shortName: 'Josh',
    jersey: '15',
    role: 'Park Volume 3PT / Lefty Handler',
    defaultSlot: 'PG',
    squad: 'campbell_park',
    traits: 'Lefty pull-up & catch-and-shoot 3s from deep range; primary perimeter handler',
    quirk: {
      id: 'josh_green_light',
      badge: '🎯 GREEN-LIGHT LEFTY',
      summary: `Never met a 28-footer he didn't think was wide open`,
      callout: `SHOOTER'S TOUCH!`,
    },
    attributes: {
      ballHandle: 83,
      speed: 78,
      driveFinish: 75,
      midPullUp: 80,
      threePoint: 88,
      deepRange: 89,
      passing: 80,
      perimeterDef: 72,
      interiorDef: 64,
      rebounding: 68,
    },
    biometrics: {
      heightInches: 71,
      heightLabel: `5'11"`,
      buildType: 'stocky',
      dominantHand: 'L',
      skinTone: '#e9bea0',
      hairColor: '#4e3424',
      hairStyle: 'curly',
      beardStyle: 'stubble',
      shoeColor: '#f8fafc',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Lefty Park 3PT Bomber' },
  },
  {
    id: 'pk_5_donnie',
    name: 'Donnie',
    shortName: 'Donnie',
    jersey: '5',
    role: 'Crafty Guard / Baseline Finisher',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Crafty baseline drives, reverse layups & locks up post-up attempts',
    quirk: {
      id: 'donnie_goggles',
      badge: '🕶️ GOGGLES ENGLISH',
      summary: 'Prescription-goggles baseline spin & reverse glass wizard',
      callout: 'SHADES & GLASS!',
    },
    attributes: {
      ballHandle: 84,
      speed: 82,
      driveFinish: 86,
      midPullUp: 79,
      threePoint: 76,
      deepRange: 72,
      passing: 78,
      perimeterDef: 75,
      interiorDef: 64,
      rebounding: 66,
    },
    biometrics: {
      heightInches: 71,
      heightLabel: `5'11"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#6b422b',
      hairColor: '#14110f',
      hairStyle: 'buzz',
      beardStyle: 'stubble',
      glasses: true,
      shoeColor: '#1d4ed8',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Crafty Reverse Finisher' },
  },
  {
    id: 'pk_10_spider',
    name: 'Spider',
    shortName: 'Spider',
    jersey: '10',
    role: 'High-Motor Glass Cleaner',
    defaultSlot: 'PF',
    squad: 'campbell_park',
    traits: 'High-motor offensive rebounder, second-chance putbacks & transition rim runs',
    quirk: {
      id: 'spider_pogo',
      badge: '🕷️ POGO PUTBACK',
      summary: 'Teleports above the rim for second-chance boards',
      callout: 'MY BOARD!!',
    },
    attributes: {
      ballHandle: 68,
      speed: 84,
      driveFinish: 84,
      midPullUp: 68,
      threePoint: 66,
      deepRange: 58,
      passing: 70,
      perimeterDef: 76,
      interiorDef: 80,
      rebounding: 93,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#5c3722',
      hairColor: '#120f0e',
      hairStyle: 'buzz',
      beardStyle: 'none',
      shoeColor: '#f8fafc',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Putback Specialist' },
  },
  {
    id: 'pk_18_kevin',
    name: 'Kevin',
    shortName: 'Kevin',
    jersey: '18',
    role: 'Super-Strong Lockdown Enforcer',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Super-strong on-ball stopper; physical bumps & hard fouls send ball-handlers flying',
    quirk: {
      id: 'kevin_truck_stick',
      badge: '💪 TRUCK STICK',
      summary: 'Super strong — when Kevin fouls people, they hit the deck!',
      callout: 'KEVIN LOCKS!',
      knockdownFouls: true,
    },
    attributes: {
      ballHandle: 76,
      speed: 85,
      driveFinish: 78,
      midPullUp: 74,
      threePoint: 75,
      deepRange: 69,
      passing: 75,
      perimeterDef: 89,
      interiorDef: 82,
      rebounding: 76,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#663d26',
      hairColor: '#14110f',
      hairStyle: 'buzz',
      beardStyle: 'stubble',
      shoeColor: '#334155',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: '💪 Super-Strong Enforcer' },
  },
  {
    id: 'pk_28_omar',
    name: 'Omar',
    shortName: 'Omar',
    jersey: '28',
    role: 'Bulldozer Forward / Enforcer',
    defaultSlot: 'PF',
    squad: 'campbell_park',
    traits: 'Heavyweight paint & wing bulldozer (36-PT scorer vs CU); bone-rattling fouls knock people flat',
    quirk: {
      id: 'omar_bulldozer',
      badge: '🚜 BULLDOZER',
      summary: 'Heavyweight bruiser — knocks ball-handlers flat on contact fouls!',
      callout: 'OMAR SMASH!',
      knockdownFouls: true,
    },
    attributes: {
      ballHandle: 77,
      speed: 78,
      driveFinish: 90,
      midPullUp: 80,
      threePoint: 82,
      deepRange: 78,
      passing: 74,
      perimeterDef: 84,
      interiorDef: 88,
      rebounding: 89,
    },
    biometrics: {
      heightInches: 75,
      heightLabel: `6'3"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#c89269',
      hairColor: '#1a1614',
      hairStyle: 'short',
      beardStyle: 'full',
      shoeColor: '#166534',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), ppg: 30.0, rpg: 10.5, highlightBadge: '🚜 Bulldozer Enforcer' },
  },
  {
    id: 'pk_34_damien',
    name: 'Damien',
    shortName: 'Damien',
    jersey: '34',
    role: 'Park Rim Anchor / Rebounder',
    defaultSlot: 'C',
    squad: 'campbell_park',
    traits: 'Interior paint anchor, defensive boards & rim protection',
    attributes: {
      ballHandle: 60,
      speed: 69,
      driveFinish: 86,
      midPullUp: 66,
      threePoint: 56,
      deepRange: 48,
      passing: 68,
      perimeterDef: 66,
      interiorDef: 90,
      rebounding: 94,
    },
    biometrics: {
      heightInches: 76,
      heightLabel: `6'4"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#9d6b47',
      hairColor: '#1f1815',
      hairStyle: 'bald',
      beardStyle: 'full',
      shoeColor: '#7f1d1d',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Near Hoop Anchor' },
  },
  {
    id: 'pk_13_kenny',
    name: 'Kenny',
    shortName: 'Kenny',
    jersey: '13',
    role: 'Clutch Wing Sharpshooter',
    defaultSlot: 'SF',
    squad: 'campbell_park',
    traits: 'High-release wing 3-point shooter & transition finisher',
    attributes: {
      ballHandle: 74,
      speed: 79,
      driveFinish: 76,
      midPullUp: 81,
      threePoint: 88,
      deepRange: 86,
      passing: 73,
      perimeterDef: 76,
      interiorDef: 72,
      rebounding: 72,
    },
    biometrics: {
      heightInches: 75,
      heightLabel: `6'3"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#e8c09c',
      hairColor: '#251e1b',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#14b8a6',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Clutch Wing 3PT' },
  },
  {
    id: 'pk_3_timor',
    name: 'Timor',
    shortName: 'Timor',
    jersey: '3',
    role: 'Two-Way Pull-Up Guard',
    defaultSlot: 'PG',
    squad: 'campbell_park',
    traits: 'Quick midrange pull-up jumper & active on-ball steals',
    attributes: {
      ballHandle: 82,
      speed: 85,
      driveFinish: 78,
      midPullUp: 86,
      threePoint: 80,
      deepRange: 74,
      passing: 79,
      perimeterDef: 85,
      interiorDef: 66,
      rebounding: 66,
    },
    biometrics: {
      heightInches: 71,
      heightLabel: `5'11"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#c58f67',
      hairColor: '#1f1916',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#6ee7b7',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Midrange Pull-Up' },
  },
  {
    id: 'pk_32_rock',
    name: 'Rock',
    shortName: 'Rock',
    jersey: '32',
    role: 'Point Forward / Interior Wall',
    defaultSlot: 'PF',
    squad: 'campbell_park',
    traits: 'Physical post defender, active hands & high-post passing',
    attributes: {
      ballHandle: 74,
      speed: 72,
      driveFinish: 80,
      midPullUp: 72,
      threePoint: 68,
      deepRange: 62,
      passing: 85,
      perimeterDef: 82,
      interiorDef: 85,
      rebounding: 82,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'stocky',
      dominantHand: 'R',
      skinTone: '#a87551',
      hairColor: '#1f1815',
      hairStyle: 'bald',
      beardStyle: 'trimmed',
      shoeColor: '#eab308',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Point-Forward Anchor' },
  },
  {
    id: 'pk_6_brian',
    name: 'Brian',
    shortName: 'Brian',
    jersey: '6',
    role: 'Left-Wing Slasher / Runner',
    defaultSlot: 'SF',
    squad: 'campbell_park',
    traits: 'Left-wing slasher & high-arc lane runner',
    attributes: {
      ballHandle: 77,
      speed: 84,
      driveFinish: 85,
      midPullUp: 80,
      threePoint: 74,
      deepRange: 69,
      passing: 73,
      perimeterDef: 76,
      interiorDef: 68,
      rebounding: 72,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#f1c7a5',
      hairColor: '#d4af37',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#e2e8f0',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'High-Arc Runner' },
  },
  {
    id: 'pk_1_vacarl',
    name: 'Vacarl (OG)',
    shortName: 'Vacarl',
    jersey: '1',
    role: 'Park OG / Midrange Maestro',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Campbell Park vet; patient pace, pivots & elbow midrange pull-up',
    quirk: {
      id: 'vacarl_unc_middy',
      badge: '🕰️ UNC MIDDY',
      summary: 'Old-school pivots & automatic 15-foot elbow jumper',
      callout: 'UNC BUCKET!',
    },
    attributes: {
      ballHandle: 82,
      speed: 74,
      driveFinish: 78,
      midPullUp: 90,
      threePoint: 78,
      deepRange: 72,
      passing: 82,
      perimeterDef: 75,
      interiorDef: 70,
      rebounding: 70,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#8f5d3f',
      hairColor: '#1f1b1a',
      hairStyle: 'buzz',
      beardStyle: 'stubble',
      shoeColor: '#e2e8f0',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Campbell Park OG' },
  },
  {
    id: 'pk_21_coachwill',
    name: 'Coach Will',
    shortName: 'Coach Will',
    jersey: '21',
    role: 'Forward / 2-3 Zone Organizer',
    defaultSlot: 'PF',
    squad: 'campbell_park',
    traits: 'Forward/playmaker & defensive communicator organizing 2-3 zone rotations',
    attributes: {
      ballHandle: 72,
      speed: 74,
      driveFinish: 82,
      midPullUp: 74,
      threePoint: 70,
      deepRange: 64,
      passing: 84,
      perimeterDef: 78,
      interiorDef: 83,
      rebounding: 83,
    },
    biometrics: {
      heightInches: 74,
      heightLabel: `6'2"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#7c4d32',
      hairColor: '#181413',
      hairStyle: 'buzz',
      beardStyle: 'trimmed',
      shoeColor: '#0f172a',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Zone Organizer' },
  },
  {
    id: 'pk_23_pastorwill',
    name: 'Pastor Will',
    shortName: 'Pastor Will',
    jersey: '23',
    role: 'Park Lefty Runner / Slasher',
    defaultSlot: 'PF',
    squad: 'campbell_park',
    traits: 'Left-hand off-glass runners driving left & right-wing spot-up jumpers',
    quirk: {
      id: 'pastor_will_bank',
      badge: '🙏 SUNDAY BANK',
      summary: 'Bullies left and banks high runners off the square',
      callout: 'BANK IS OPEN!',
    },
    attributes: {
      ballHandle: 74,
      speed: 73,
      driveFinish: 85,
      midPullUp: 78,
      threePoint: 76,
      deepRange: 68,
      passing: 81,
      perimeterDef: 74,
      interiorDef: 79,
      rebounding: 79,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'stocky',
      dominantHand: 'L',
      skinTone: '#d3a078',
      hairColor: '#1d1b1a',
      hairStyle: 'bald',
      beardStyle: 'stubble',
      shoeColor: '#e2e8f0',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Campbell Park Lefty' },
  },
  {
    id: 'pk_14_john',
    name: 'John',
    shortName: 'John',
    jersey: '14',
    role: 'Coast-to-Coast Wing Slasher',
    defaultSlot: 'SF',
    squad: 'campbell_park',
    traits: 'Transition wing slasher & downhill paint finisher',
    attributes: {
      ballHandle: 78,
      speed: 86,
      driveFinish: 85,
      midPullUp: 74,
      threePoint: 71,
      deepRange: 65,
      passing: 73,
      perimeterDef: 77,
      interiorDef: 70,
      rebounding: 73,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#e8bc9a',
      hairColor: '#3b2c23',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#cbd5e1',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Transition Slasher' },
  },
  {
    id: 'pk_0_jacob',
    name: 'Jacob',
    shortName: 'Jacob',
    jersey: '0',
    role: 'Crafty Handler / Corner 3PT',
    defaultSlot: 'PG',
    squad: 'campbell_park',
    traits: 'Ball-handler, pump-fake corner 3s & active perimeter defense',
    attributes: {
      ballHandle: 83,
      speed: 81,
      driveFinish: 75,
      midPullUp: 78,
      threePoint: 82,
      deepRange: 77,
      passing: 81,
      perimeterDef: 82,
      interiorDef: 64,
      rebounding: 64,
    },
    biometrics: {
      heightInches: 71,
      heightLabel: `5'11"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#ecc29f',
      hairColor: '#4e3424',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#1e293b',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Corner 3PT & D' },
  },
  {
    id: 'pk_40_graham',
    name: 'Graham',
    shortName: 'Graham',
    jersey: '40',
    role: 'Physical Post Scorer',
    defaultSlot: 'C',
    squad: 'campbell_park',
    traits: 'Physical low-block post scorer using angles & seals',
    attributes: {
      ballHandle: 58,
      speed: 68,
      driveFinish: 85,
      midPullUp: 71,
      threePoint: 60,
      deepRange: 52,
      passing: 68,
      perimeterDef: 64,
      interiorDef: 82,
      rebounding: 84,
    },
    biometrics: {
      heightInches: 75,
      heightLabel: `6'3"`,
      buildType: 'power',
      dominantHand: 'R',
      skinTone: '#f0c5a0',
      hairColor: '#6d4c33',
      hairStyle: 'short',
      beardStyle: 'stubble',
      shoeColor: '#334155',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Low-Block Finisher' },
  },
  {
    id: 'pk_33_jeremy',
    name: 'Jeremy',
    shortName: 'Jeremy',
    jersey: '33',
    role: 'Veteran Corner 3PT / Elbow',
    defaultSlot: 'SF',
    squad: 'campbell_park',
    traits: 'Composed elbow pull-ups, corner 3 relocation & passing-lane steals',
    attributes: {
      ballHandle: 74,
      speed: 73,
      driveFinish: 72,
      midPullUp: 84,
      threePoint: 84,
      deepRange: 78,
      passing: 77,
      perimeterDef: 79,
      interiorDef: 69,
      rebounding: 68,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'lean',
      dominantHand: 'R',
      skinTone: '#ecc4a6',
      hairColor: '#9ca3af',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#e2e8f0',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Veteran Corner 3PT' },
  },
  {
    id: 'pk_27_leftyjohn',
    name: 'Lefty John',
    shortName: 'Lefty John',
    jersey: '27',
    role: 'Lefty Wing / Slasher',
    defaultSlot: 'SG',
    squad: 'campbell_park',
    traits: 'Downhill left-handed drives & catch-and-shoot wing 3s',
    attributes: {
      ballHandle: 78,
      speed: 80,
      driveFinish: 82,
      midPullUp: 78,
      threePoint: 80,
      deepRange: 77,
      passing: 75,
      perimeterDef: 76,
      interiorDef: 68,
      rebounding: 72,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'L',
      skinTone: '#e5ba96',
      hairColor: '#2d221c',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#f8fafc',
      accessoryTag: 'white_left_sleeve',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Natural Lefty Wing' },
  },
  {
    id: 'pk_25_paulkim',
    name: 'Paul Kim',
    shortName: 'Paul Kim',
    jersey: '25',
    role: 'High-Assist Connector',
    defaultSlot: 'PG',
    squad: 'campbell_park',
    traits: 'Ball-moving point guard, swing passes & passing-lane steals',
    attributes: {
      ballHandle: 82,
      speed: 82,
      driveFinish: 74,
      midPullUp: 75,
      threePoint: 79,
      deepRange: 73,
      passing: 89,
      perimeterDef: 83,
      interiorDef: 66,
      rebounding: 68,
    },
    biometrics: {
      heightInches: 72,
      heightLabel: `6'0"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#f0c9a5',
      hairColor: '#1b1a19',
      hairStyle: 'short',
      beardStyle: 'none',
      shoeColor: '#cbd5e1',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: '4–7 APG Connector' },
  },
];

/** Default balanced starting 5 slots [PG, SG, SF, PF, C] using active Holiday '26 core. */
export const DEFAULT_STARTING_FIVE_IDS: [string, string, string, string, string] = [
  'cu_31_evan',
  'cu_4_adam',
  'cu_7_nick',
  'cu_44_christian',
  'cu_16_chris',
];

export const BUILT_IN_LINEUP_PRESETS: SavedLineupPreset[] = [
  {
    id: 'preset_cu_core',
    name: 'Campbell United Core',
    badge: 'CU',
    playerIds: ['cu_31_evan', 'cu_4_adam', 'cu_7_nick', 'cu_44_christian', 'cu_16_chris'],
    isBuiltIn: true,
  },
  {
    id: 'preset_cp_syndicate',
    name: 'Campbell Park Crew',
    badge: 'PARK',
    playerIds: ['pk_15_josh', 'pk_5_donnie', 'pk_2_mo', 'pk_10_spider', 'pk_22_mohammed'],
    isBuiltIn: true,
  },
  {
    id: 'preset_cp_bigs_shooters',
    name: 'Park Snipers & Bigs',
    badge: 'PARK2',
    playerIds: ['pk_0_jacob', 'pk_13_kenny', 'pk_6_brian', 'pk_21_coachwill', 'pk_34_damien'],
    isBuiltIn: true,
  },
  {
    id: 'preset_cp_ogs_lockdown',
    name: 'Park OGs & Lockdown',
    badge: 'OG',
    playerIds: ['pk_3_timor', 'pk_18_kevin', 'pk_1_vacarl', 'pk_23_pastorwill', 'pk_32_rock'],
    isBuiltIn: true,
  },
  {
    id: 'preset_mos_bombers',
    name: 'Double-Mo & Snipers',
    badge: '3PT',
    playerIds: ['pk_15_josh', 'cu_8_eugene', 'pk_2_mo', 'pk_22_mohammed', 'pk_13_kenny'],
    isBuiltIn: true,
  },
  {
    id: 'preset_park_bruisers',
    name: 'Park Bruisers (Kevin & Omar)',
    badge: '💥',
    playerIds: ['pk_15_josh', 'pk_18_kevin', 'pk_22_mohammed', 'pk_28_omar', 'pk_34_damien'],
    isBuiltIn: true,
  },
];

function slotDefaultHeight(slot: RosterPlayer['defaultSlot']): { inches: number; build: BuildType } {
  switch (slot) {
    case 'PG':
      return { inches: 72, build: 'athletic' };
    case 'SG':
      return { inches: 73, build: 'lean' };
    case 'SF':
      return { inches: 74, build: 'athletic' };
    case 'PF':
      return { inches: 75, build: 'power' };
    default:
      return { inches: 77, build: 'power' };
  }
}

function makeDefender(
  id: string,
  name: string,
  jersey: string,
  slot: RosterPlayer['defaultSlot'],
  perimDef: number,
  intDef: number,
  speed: number,
  reb: number,
  skinTone: string,
  shoeColor: string,
  dominantHand: Handedness = slot === 'SG' ? 'L' : 'R'
): RosterPlayer {
  const { inches, build } = slotDefaultHeight(slot);
  return {
    id,
    name,
    shortName: name.split(' ')[0],
    jersey,
    role: 'Majestic Defender',
    defaultSlot: slot,
    squad: 'custom',
    traits: 'Balanced opponent defender',
    attributes: {
      ballHandle: 74,
      speed,
      driveFinish: 74,
      midPullUp: 72,
      threePoint: 72,
      deepRange: 64,
      passing: 72,
      perimeterDef: perimDef,
      interiorDef: intDef,
      rebounding: reb,
    },
    biometrics: {
      heightInches: inches,
      heightLabel: formatHeightInches(inches),
      buildType: build,
      dominantHand,
      skinTone,
      hairColor: '#1f2937',
      hairStyle: 'short',
      beardStyle: slot === 'C' ? 'trimmed' : 'none',
      shoeColor,
      accessoryTag: 'none',
    },
    careerStats: {
      gp: 10,
      mpg: 28,
      ppg: 10.5,
      rpg: 5.0,
      apg: 2.0,
      threepmPg: 1.2,
      threeRatePct: 35,
      threePctFilm: 34,
      fgPctFilm: 44,
      gameScore: 10,
      rings: 0,
      activeHoliday26: true,
    },
  };
}

function cloneAsOpponent(sourceId: string, prefix: string): RosterPlayer {
  const src = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === sourceId) ?? CAMPBELL_UNITED_BASE_ROSTER[0];
  return {
    ...src,
    id: `${prefix}_${src.id}`,
    quirk: src.quirk ? { ...src.quirk } : undefined,
    attributes: { ...src.attributes },
    biometrics: { ...src.biometrics },
    careerStats: { ...src.careerStats },
  };
}

export const OPPONENT_SQUADS: Record<DefenseScheme, OpponentSquad> = {
  man_balanced: {
    id: 'man_balanced',
    name: 'Calabreezees',
    shortName: 'CAL',
    description: 'Balanced man-to-man defense with moderate gap help off non-ball wings.',
    primaryColor: '#1d4ed8',
    accentColor: '#93c5fd',
    players: [
      makeDefender('opp_m1', 'CAL Guard', '1', 'PG', 78, 62, 81, 60, '#e0b08a', '#f8fafc'),
      makeDefender('opp_m2', 'CAL Wing', '10', 'SG', 77, 65, 79, 64, '#b8825a', '#cbd5e1', 'L'),
      makeDefender('opp_m3', 'CAL Forward', '23', 'SF', 76, 72, 77, 70, '#ecc3a0', '#60a5fa'),
      makeDefender('opp_m4', 'CAL Big Wing', '14', 'PF', 72, 80, 73, 78, '#d29c72', '#e2e8f0'),
      makeDefender('opp_m5', 'CAL Anchor', '33', 'C', 66, 84, 69, 84, '#9b6a48', '#1e293b'),
    ],
  },
  drop_pack: {
    id: 'drop_pack',
    name: 'Latto Talent',
    shortName: 'LAT',
    description: 'Deep drop big walls off the paint; dares long 3s while packing driving lanes.',
    primaryColor: '#0f766e',
    accentColor: '#5eead4',
    players: [
      makeDefender('opp_d1', 'LAT Point', '3', 'PG', 77, 64, 80, 62, '#c68d65', '#f8fafc'),
      makeDefender('opp_d2', 'LAT Wing', '11', 'SG', 74, 68, 77, 66, '#ebbf9b', '#2dd4bf', 'L'),
      makeDefender('opp_d3', 'LAT Stopper', '21', 'SF', 75, 75, 76, 72, '#a87451', '#0f172a'),
      makeDefender('opp_d4', 'LAT Helper', '30', 'PF', 68, 84, 71, 82, '#e2b58d', '#cbd5e1'),
      makeDefender('opp_d5', 'LAT Rim Wall', '50', 'C', 60, 90, 65, 88, '#8d5b3e', '#94a3b8'),
    ],
  },
  switch_pressure: {
    id: 'switch_pressure',
    name: 'Misfits',
    shortName: 'MIS',
    description: 'Aggressive perimeter denial & switching; limits deep 3s but can leak cuts/rolls.',
    primaryColor: '#6d28d9',
    accentColor: '#c4b5fd',
    players: [
      makeDefender('opp_s1', 'MIS Hawk', '0', 'PG', 84, 66, 84, 62, '#b9835b', '#f8fafc'),
      makeDefender('opp_s2', 'MIS Lock', '5', 'SG', 83, 70, 82, 66, '#e5ba96', '#a78bfa', 'L'),
      makeDefender('opp_s3', 'MIS Switch', '13', 'SF', 82, 74, 80, 72, '#d49f77', '#1e293b'),
      makeDefender('opp_s4', 'MIS Mobile', '24', 'PF', 78, 78, 77, 76, '#9e6c4b', '#cbd5e1'),
      makeDefender('opp_s5', 'MIS Small 5', '32', 'C', 74, 80, 75, 79, '#edc4a2', '#f8fafc'),
    ],
  },
  zone_23: {
    id: 'zone_23',
    name: 'Treez',
    shortName: 'TRZ',
    description: '2-3 Zone anchored by #28 Omar — protects the paint and knocks down drivers.',
    primaryColor: '#166534',
    accentColor: '#86efac',
    players: [
      makeDefender('opp_z1', 'TRZ Top L', '2', 'PG', 76, 66, 79, 64, '#ecc09c', '#f8fafc'),
      makeDefender('opp_z2', 'TRZ Top R', '6', 'SG', 76, 66, 79, 64, '#c38b63', '#4ade80', 'L'),
      makeDefender('opp_z3', 'TRZ Low L', '15', 'SF', 70, 81, 72, 77, '#a77452', '#cbd5e1'),
      cloneAsOpponent('pk_28_omar', 'opp_z'),
      makeDefender('opp_z5', 'TRZ Middle', '41', 'C', 62, 89, 66, 87, '#8f5d3f', '#e2e8f0'),
    ],
  },
  park_ogs: {
    id: 'park_ogs',
    name: 'Park OGs & Lockdown',
    shortName: 'OGS',
    description: 'All-Park pickup rival squad: Timor, Kevin, Vacarl, Pastor Will & Rock.',
    primaryColor: '#1d4ed8',
    accentColor: '#93c5fd',
    players: [
      cloneAsOpponent('pk_3_timor', 'opp_og'),
      cloneAsOpponent('pk_18_kevin', 'opp_og'),
      cloneAsOpponent('pk_1_vacarl', 'opp_og'),
      cloneAsOpponent('pk_23_pastorwill', 'opp_og'),
      cloneAsOpponent('pk_32_rock', 'opp_og'),
    ],
  },
  campbell_united: {
    id: 'campbell_united',
    name: 'Campbell United',
    shortName: 'CU',
    description: 'Majestic League Campbell United core: Evan, Adam, Nick, Christian & Chris.',
    primaryColor: '#b91c1c',
    accentColor: '#fde68a',
    players: [
      cloneAsOpponent('cu_31_evan', 'opp_cu'),
      cloneAsOpponent('cu_4_adam', 'opp_cu'),
      cloneAsOpponent('cu_7_nick', 'opp_cu'),
      cloneAsOpponent('cu_44_christian', 'opp_cu'),
      cloneAsOpponent('cu_16_chris', 'opp_cu'),
    ],
  },
  park_crew: {
    id: 'park_crew',
    name: 'Campbell Park Crew',
    shortName: 'CPK',
    description: 'Scrappy Campbell Park pickup switching man-to-man featuring Josh, Donnie, Mo S, Spider & Mo Atef.',
    primaryColor: '#065f46',
    accentColor: '#6ee7b7',
    players: [
      cloneAsOpponent('pk_15_josh', 'opp_pk'),
      cloneAsOpponent('pk_5_donnie', 'opp_pk'),
      cloneAsOpponent('pk_2_mo', 'opp_pk'),
      cloneAsOpponent('pk_10_spider', 'opp_pk'),
      cloneAsOpponent('pk_22_mohammed', 'opp_pk'),
    ],
  },
};

export function cloneRoster(roster: RosterPlayer[]): RosterPlayer[] {
  return roster.map((p) => ({
    ...p,
    quirk: p.quirk ? { ...p.quirk } : undefined,
    attributes: { ...p.attributes },
    biometrics: { ...p.biometrics },
    careerStats: { ...p.careerStats },
  }));
}

export function createCustomPlayer(seedIndex: number, template?: RosterPlayer): RosterPlayer {
  const id = `custom_${Date.now()}_${seedIndex}`;
  if (template) {
    return {
      ...template,
      id,
      name: `${template.name} Copy`,
      shortName: `${template.shortName.slice(0, 8)}*`,
      squad: 'custom',
      isCustomPlayer: true,
      attributes: { ...template.attributes },
      biometrics: { ...template.biometrics },
      careerStats: { ...parkStats(), highlightBadge: 'Custom Hooper' },
    };
  }
  return {
    id,
    name: `Custom Hooper ${seedIndex}`,
    shortName: `Player ${seedIndex}`,
    jersey: String(90 + (seedIndex % 9)),
    role: 'Custom Two-Way Wing',
    defaultSlot: 'SF',
    squad: 'custom',
    isCustomPlayer: true,
    traits: 'Custom-built player — tune name, jersey, height, hand, photo & skills',
    attributes: {
      ballHandle: 78,
      speed: 80,
      driveFinish: 78,
      midPullUp: 78,
      threePoint: 80,
      deepRange: 78,
      passing: 76,
      perimeterDef: 76,
      interiorDef: 72,
      rebounding: 72,
    },
    biometrics: {
      heightInches: 73,
      heightLabel: `6'1"`,
      buildType: 'athletic',
      dominantHand: 'R',
      skinTone: '#d9a480',
      hairColor: '#2d201a',
      hairStyle: 'short',
      beardStyle: 'none',
      glasses: false,
      shoeColor: '#f59e0b',
      accessoryTag: 'none',
    },
    careerStats: { ...parkStats(), highlightBadge: 'Custom Player' },
  };
}

const ROSTER_CUSTOM_STORAGE_KEY = 'cu_3d_roster_custom_v1_diffs';
const CUSTOM_PLAYERS_STORAGE_KEY = 'cu_3d_custom_players_v1';
const SAVED_LINEUPS_STORAGE_KEY = 'cu_3d_saved_lineups_v1';

function computePlayerDiff(current: RosterPlayer, base: RosterPlayer): SavedPlayerCustomization | null {
  const diff: SavedPlayerCustomization = {};
  if (current.name !== base.name) diff.name = current.name;
  if (current.shortName !== base.shortName) diff.shortName = current.shortName;
  if (current.jersey !== base.jersey) diff.jersey = current.jersey;
  if (current.role !== base.role) diff.role = current.role;
  if (current.traits !== base.traits) diff.traits = current.traits;

  const attrDiff: Partial<PlayerAttributes> = {};
  for (const k of Object.keys(current.attributes) as (keyof PlayerAttributes)[]) {
    if (current.attributes[k] !== base.attributes[k]) {
      attrDiff[k] = current.attributes[k];
    }
  }
  if (Object.keys(attrDiff).length > 0) diff.attributes = attrDiff;

  const bioDiff: Partial<PlayerBiometrics> = {};
  for (const k of Object.keys(current.biometrics) as (keyof PlayerBiometrics)[]) {
    if (current.biometrics[k] !== base.biometrics[k]) {
      (bioDiff as Record<string, unknown>)[k] = current.biometrics[k];
    }
  }
  if (Object.keys(bioDiff).length > 0) diff.biometrics = bioDiff;

  return Object.keys(diff).length > 0 ? diff : null;
}

interface SavedPlayerCustomization {
  name?: string;
  shortName?: string;
  jersey?: string;
  role?: string;
  traits?: string;
  attributes?: Partial<PlayerAttributes>;
  biometrics?: Partial<PlayerBiometrics>;
}

export function loadRosterWithCustomizations(): RosterPlayer[] {
  const base = cloneRoster(CAMPBELL_UNITED_BASE_ROSTER);
  try {
    if (typeof window === 'undefined' || !window.localStorage) return base;
    const raw = window.localStorage.getItem(ROSTER_CUSTOM_STORAGE_KEY);
    if (raw) {
      const map = JSON.parse(raw) as Record<string, SavedPlayerCustomization>;
      if (map && typeof map === 'object') {
        for (const p of base) {
          const saved = map[p.id];
          if (!saved) continue;
          if (saved.name) p.name = saved.name;
          if (saved.shortName) p.shortName = saved.shortName;
          if (saved.jersey) p.jersey = saved.jersey;
          if (saved.role) p.role = saved.role;
          if (saved.traits) p.traits = saved.traits;
          if (saved.attributes) p.attributes = { ...p.attributes, ...saved.attributes };
          if (saved.biometrics) {
            p.biometrics = { ...p.biometrics, ...saved.biometrics };
            if (typeof saved.biometrics.heightInches === 'number') {
              p.biometrics.heightLabel = formatHeightInches(saved.biometrics.heightInches);
            }
          }
        }
      }
    }

    const rawCustom = window.localStorage.getItem(CUSTOM_PLAYERS_STORAGE_KEY);
    if (rawCustom) {
      const customList = JSON.parse(rawCustom) as RosterPlayer[];
      if (Array.isArray(customList)) {
        for (const cp of customList) {
          if (cp && typeof cp.id === 'string' && cp.attributes && cp.biometrics) {
            base.push({
              ...cp,
              squad: 'custom',
              isCustomPlayer: true,
              biometrics: {
                ...cp.biometrics,
                heightLabel: formatHeightInches(cp.biometrics.heightInches ?? 73),
              },
            });
          }
        }
      }
    }
  } catch {
    // ignore corrupt storage
  }
  return base;
}

export function saveRosterCustomizations(roster: RosterPlayer[]): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    const map: Record<string, SavedPlayerCustomization> = {};
    const customList: RosterPlayer[] = [];
    const baseById = new Map(CAMPBELL_UNITED_BASE_ROSTER.map((bp) => [bp.id, bp]));

    for (const p of roster) {
      if (p.isCustomPlayer) {
        customList.push(p);
      } else {
        const base = baseById.get(p.id);
        if (!base) continue;
        const diff = computePlayerDiff(p, base);
        if (diff) {
          map[p.id] = diff;
        }
      }
    }
    window.localStorage.setItem(ROSTER_CUSTOM_STORAGE_KEY, JSON.stringify(map));
    window.localStorage.setItem(CUSTOM_PLAYERS_STORAGE_KEY, JSON.stringify(customList));
  } catch {
    // ignore storage quota errors
  }
}

export function clearRosterCustomizations(): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    window.localStorage.removeItem(ROSTER_CUSTOM_STORAGE_KEY);
    window.localStorage.removeItem(CUSTOM_PLAYERS_STORAGE_KEY);
  } catch {
    // ignore
  }
}

export function loadSavedLineupPresets(): SavedLineupPreset[] {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return [];
    const raw = window.localStorage.getItem(SAVED_LINEUPS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as SavedLineupPreset[];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (p) => p && typeof p.id === 'string' && Array.isArray(p.playerIds) && p.playerIds.length === 5
    );
  } catch {
    return [];
  }
}

export function saveCustomLineupPresets(presets: SavedLineupPreset[]): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    const customOnly = presets.filter((p) => !p.isBuiltIn);
    window.localStorage.setItem(SAVED_LINEUPS_STORAGE_KEY, JSON.stringify(customOnly));
  } catch {
    // ignore
  }
}

export function exportCustomRosterJson(
  roster: RosterPlayer[],
  customPresets: SavedLineupPreset[],
  startingFiveIds: string[]
): string {
  return JSON.stringify(
    {
      version: 1,
      exportedAt: new Date().toISOString(),
      startingFiveIds,
      customPresets: customPresets.filter((p) => !p.isBuiltIn),
      customPlayers: roster.filter((p) => p.isCustomPlayer),
      overrides: roster
        .filter((p) => !p.isCustomPlayer)
        .map((p) => ({
          id: p.id,
          name: p.name,
          shortName: p.shortName,
          jersey: p.jersey,
          role: p.role,
          traits: p.traits,
          attributes: p.attributes,
          biometrics: p.biometrics,
        })),
    },
    null,
    2
  );
}

export function importCustomRosterJson(jsonStr: string): {
  roster: RosterPlayer[];
  customPresets: SavedLineupPreset[];
  startingFiveIds?: string[];
} {
  const parsed = JSON.parse(jsonStr);
  const roster = cloneRoster(CAMPBELL_UNITED_BASE_ROSTER);

  if (Array.isArray(parsed?.overrides)) {
    for (const ov of parsed.overrides) {
      const target = roster.find((p) => p.id === ov?.id);
      if (!target) continue;
      if (ov.name) target.name = String(ov.name);
      if (ov.shortName) target.shortName = String(ov.shortName);
      if (ov.jersey) target.jersey = String(ov.jersey);
      if (ov.role) target.role = String(ov.role);
      if (ov.traits) target.traits = String(ov.traits);
      if (ov.attributes) target.attributes = { ...target.attributes, ...ov.attributes };
      if (ov.biometrics) {
        target.biometrics = { ...target.biometrics, ...ov.biometrics };
        target.biometrics.heightLabel = formatHeightInches(target.biometrics.heightInches);
      }
    }
  }

  if (Array.isArray(parsed?.customPlayers)) {
    for (const cp of parsed.customPlayers) {
      if (cp && typeof cp.id === 'string' && cp.attributes && cp.biometrics) {
        roster.push({
          ...cp,
          squad: 'custom',
          isCustomPlayer: true,
          biometrics: {
            ...cp.biometrics,
            heightLabel: formatHeightInches(cp.biometrics.heightInches ?? 73),
          },
        });
      }
    }
  }

  const customPresets: SavedLineupPreset[] = Array.isArray(parsed?.customPresets)
    ? parsed.customPresets.filter(
        (pr: SavedLineupPreset) =>
          pr && typeof pr.id === 'string' && Array.isArray(pr.playerIds) && pr.playerIds.length === 5
      )
    : [];

  const validIds = new Set(roster.map((p) => p.id));
  const startingFiveIds =
    Array.isArray(parsed?.startingFiveIds) &&
    parsed.startingFiveIds.length === 5 &&
    parsed.startingFiveIds.every((id: string) => validIds.has(id))
      ? (parsed.startingFiveIds as string[])
      : undefined;

  return { roster, customPresets, startingFiveIds };
}

import { describe, expect, it } from 'vitest';
import {
  HOOP_X,
  HOOP_Y,
  classifyShotZone,
  computeDrivingLaneOpenness,
  distanceToHoop,
  isThreePointer,
} from '../court';
import { BasketballSimEngine } from '../engine';
import { STARTER_PLAYS } from '../playbook';
import {
  BUILT_IN_LINEUP_PRESETS,
  CAMPBELL_UNITED_BASE_ROSTER,
  DEFAULT_STARTING_FIVE_IDS,
  cloneRoster,
  computePlayerOvr,
  createCustomPlayer,
  exportCustomRosterJson,
  formatHeightInches,
  importCustomRosterJson,
} from '../roster';
import {
  computeDefenderTarget,
  computePlayerGravity,
  computeShotContest,
  evaluateShotProfile,
  getEffectiveRangeFt,
} from '../shooting';
import { compareStrategies } from '../simulator';

describe('Court geometry & 3PT classification', () => {
  it('classifies rim, midrange, standard 3PT, deep 3PT, and corner 3PT accurately', () => {
    expect(classifyShotZone({ x: HOOP_X, y: HOOP_Y + 2.0 })).toBe('rim');
    expect(classifyShotZone({ x: HOOP_X, y: HOOP_Y + 15.0 })).toBe('midrange');
    expect(isThreePointer({ x: HOOP_X, y: HOOP_Y + 24.0 })).toBe(true);
    expect(classifyShotZone({ x: HOOP_X, y: HOOP_Y + 24.5 })).toBe('three');
    expect(classifyShotZone({ x: HOOP_X, y: HOOP_Y + 28.0 })).toBe('deep_three');
    // Corner 3 at x=2.5 (22.5 ft from hoop center)
    expect(isThreePointer({ x: 2.5, y: 7.0 })).toBe(true);
    expect(distanceToHoop({ x: 25, y: 33.25 })).toBeCloseTo(28.0, 2);
  });
});

describe('Deep 3-Point Range & Defensive Gravity physics', () => {
  it('gives high-deepRange shooters longer effective range and higher make % at 28 ft', () => {
    const deepSniper = {
      ...CAMPBELL_UNITED_BASE_ROSTER[0].attributes,
      threePoint: 90,
      deepRange: 94,
    };
    const lowRangeBig = {
      ...CAMPBELL_UNITED_BASE_ROSTER[0].attributes,
      threePoint: 50,
      deepRange: 44,
    };

    expect(getEffectiveRangeFt(deepSniper)).toBeGreaterThan(30);
    expect(getEffectiveRangeFt(lowRangeBig)).toBeLessThan(24);

    const deepSpot = { x: 25, y: HOOP_Y + 28.0 };
    const sniperEval = evaluateShotProfile(deepSniper, deepSpot, []);
    const bigEval = evaluateShotProfile(lowRangeBig, deepSpot, []);

    expect(sniperEval.isDeepThree).toBe(true);
    expect(sniperEval.baseMakeProb).toBeGreaterThan(bigEval.baseMakeProb + 0.25);
  });

  it('pulls defenders farther from the paint and opens driving lanes when deep shooters space out', () => {
    const deepLineup = cloneRoster(CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5));
    deepLineup.forEach((p) => {
      p.attributes.threePoint = 90;
      p.attributes.deepRange = 93;
    });

    const sagLineup = cloneRoster(CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5));
    sagLineup.forEach((p, idx) => {
      if (idx > 0) {
        p.attributes.threePoint = 48;
        p.attributes.deepRange = 44;
      }
    });

    const deepPlay = STARTER_PLAYS.find((p) => p.id === 'deep_5_out_logo')!;
    const engDeep = new BasketballSimEngine({
      mode: 'headless_sim',
      lineup: deepLineup,
      defenseScheme: 'man_balanced',
      activePlay: deepPlay,
      seed: 101,
    });
    const engSag = new BasketballSimEngine({
      mode: 'headless_sim',
      lineup: sagLineup,
      defenseScheme: 'man_balanced',
      activePlay: deepPlay,
      seed: 101,
    });

    const deepGrav = computePlayerGravity(engDeep.offense[1].roster.attributes, engDeep.offense[1].pos);
    const sagGrav = computePlayerGravity(engSag.offense[1].roster.attributes, engSag.offense[1].pos);
    expect(deepGrav.gravity).toBeGreaterThan(sagGrav.gravity + 0.45);

    const deepTarget = computeDefenderTarget(
      engDeep.offense[1],
      engDeep.defense[1],
      engDeep.offense[0],
      engDeep.offense,
      'man_balanced'
    );
    const sagTarget = computeDefenderTarget(
      engSag.offense[1],
      engSag.defense[1],
      engSag.offense[0],
      engSag.offense,
      'man_balanced'
    );

    expect(distanceToHoop(deepTarget)).toBeGreaterThan(distanceToHoop(sagTarget) + 5.0);

    const laneDeep = computeDrivingLaneOpenness(engDeep.offense[0].pos, engDeep.defense, deepGrav.gravity);
    const laneSag = computeDrivingLaneOpenness(engSag.offense[0].pos, engSag.defense, sagGrav.gravity);
    expect(laneDeep.avgDefenderDistFromRim).toBeGreaterThan(laneSag.avgDefenderDistFromRim + 3.0);
    expect(laneDeep.opennessPct).toBeGreaterThan(laneSag.opennessPct);
  });
});

describe('Batch Strategy Simulator & A/B Comparison', () => {
  it('runs 200-possession deterministic comparison showing Deep 5-Out stretches drop defense more than Compact 4-1', () => {
    const lineup = DEFAULT_STARTING_FIVE_IDS.map(
      (id) => CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id)!
    );

    const result = compareStrategies(
      {
        label: 'Deep 5-Out Logo',
        playId: 'deep_5_out_logo',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 6,
        rulesMode: 'majestic_2_3',
        possessions: 200,
      },
      {
        label: 'Compact 4-Out-1-In',
        playId: 'compact_4_out_1_in',
        defenseScheme: 'drop_pack',
        deepRangeModifier: -8,
        rulesMode: 'majestic_2_3',
        possessions: 200,
      },
      lineup,
      STARTER_PLAYS,
      424242
    );

    expect(result.a.possessions).toBe(200);
    expect(result.b.possessions).toBe(200);
    expect(Number.isFinite(result.a.ppp)).toBe(true);
    expect(Number.isFinite(result.b.ppp)).toBe(true);
    expect(result.a.avgDefenderDistFromRim).toBeGreaterThan(result.b.avgDefenderDistFromRim);
    expect(result.a.avgDrivingLaneOpenness).toBeGreaterThan(result.b.avgDrivingLaneOpenness);
    expect(result.a.deepThreeRatePct).toBeGreaterThan(result.b.deepThreeRatePct);
    expect(result.a.playerBoxScore.length).toBe(5);
  });
});

describe('Anti-Sycophancy Roster Ordering (D1/D5)', () => {
  it('orders Campbell United franchise top-bill by verified competitive metrics and defaults ball-handler by slot index', () => {
    expect(CAMPBELL_UNITED_BASE_ROSTER[0].jersey).toBe('44'); // #44 Christian (27.8 GmSc all-time leader)
    expect(CAMPBELL_UNITED_BASE_ROSTER[1].jersey).toBe('4');  // #4 Adam (80 GP, #1 3PM)
    expect(CAMPBELL_UNITED_BASE_ROSTER[2].jersey).toBe('31'); // #31 Evan (15.4 GmSc primary handler)

    const eng = new BasketballSimEngine();
    expect(eng.controlledPlayerId).toBe(eng.offense[0].id);
  });
});

describe('Custom heights, handedness & OVR physics', () => {
  it('preserves verified CU roster heights, lefties, Park regulars, and computes sensible OVR ratings', () => {
    const nick = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'cu_7_nick')!;
    const eugene = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'cu_8_eugene')!;
    const george = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'cu_24_george')!;
    const aaron = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'cu_9_aaron')!;
    const pastorWill = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_23_pastorwill')!;

    expect(nick.biometrics.heightInches).toBe(69);
    expect(formatHeightInches(nick.biometrics.heightInches)).toBe(`5'9"`);
    expect(eugene.biometrics.heightInches).toBe(75);
    expect(george.biometrics.heightInches).toBe(76);
    expect(aaron.biometrics.dominantHand).toBe('L');
    expect(pastorWill.biometrics.dominantHand).toBe('L');

    const christianOvr = computePlayerOvr(CAMPBELL_UNITED_BASE_ROSTER[0].attributes);
    expect(christianOvr).toBeGreaterThanOrEqual(84);
    expect(christianOvr).toBeLessThanOrEqual(96);
  });

  it('increases shot contest when a 6\'4" defender guards a 5\'9" shooter vs a 6\'4" shooter', () => {
    const eng = new BasketballSimEngine({ seed: 77 });
    const shooterPos = { x: HOOP_X, y: HOOP_Y + 4.0 };
    const tallDef = { ...eng.defense[4], pos: { x: HOOP_X, y: HOOP_Y + 1.8 } };
    tallDef.roster = { ...tallDef.roster, biometrics: { ...tallDef.roster.biometrics, heightInches: 76 } };

    const shortContest = computeShotContest(shooterPos, [tallDef], 69); // 5'9"
    const tallContest = computeShotContest(shooterPos, [tallDef], 76);  // 6'4"
    expect(shortContest).toBeGreaterThan(tallContest);
  });

  it('rewards strong-hand side finishes/pull-ups and flips activeDribbleHand on crossover', () => {
    const attrs = CAMPBELL_UNITED_BASE_ROSTER[2].attributes; // Evan
    const leftSpot = { x: HOOP_X - 4.0, y: HOOP_Y + 3.0 };
    const rightSpot = { x: HOOP_X + 4.0, y: HOOP_Y + 3.0 };

    const leftyLeft = evaluateShotProfile(attrs, leftSpot, [], { dominantHand: 'L', isPullUp: true });
    const leftyRight = evaluateShotProfile(attrs, rightSpot, [], { dominantHand: 'L', isPullUp: true });
    expect(leftyLeft.baseMakeProb).toBeGreaterThan(leftyRight.baseMakeProb);

    const aaron = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'cu_9_aaron')!;
    const lineup = [aaron, ...CAMPBELL_UNITED_BASE_ROSTER.slice(0, 4)];
    const eng = new BasketballSimEngine({ mode: 'playable', lineup, seed: 55 });
    expect(eng.offense[0].activeDribbleHand).toBe('L');

    eng.step(0.016, {
      moveX: 0,
      moveY: 0,
      sprint: false,
      shootHeld: false,
      shootJustPressed: false,
      shootJustReleased: false,
      crossoverPressed: true,
      stepbackPressed: false,
      passPressed: false,
      iconPassSlot: null,
      callScreenPressed: false,
      triggerPlayPressed: false,
    });
    expect(eng.offense[0].activeDribbleHand).toBe('R');
  });
});

describe('Full Campbell Park crew & custom roster builder', () => {
  it('includes both Mos, Donnie (with glasses), Kevin, Spider, and the full verified Park crew', () => {
    const requiredIds = [
      'pk_2_mo',
      'pk_22_mohammed',
      'pk_5_donnie',
      'pk_18_kevin',
      'pk_10_spider',
      'pk_15_josh',
      'pk_34_damien',
      'pk_13_kenny',
      'pk_3_timor',
      'pk_32_rock',
      'pk_1_vacarl',
      'pk_21_coachwill',
      'pk_23_pastorwill',
      'pk_33_jeremy',
      'pk_27_leftyjohn',
    ];
    for (const id of requiredIds) {
      const found = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id);
      expect(found, `missing ${id}`).toBeDefined();
    }
    const donnie = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_5_donnie')!;
    const spider = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_10_spider')!;
    const skinnyMo = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_2_mo')!;
    const stockyMo = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_22_mohammed')!;
    const josh = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_15_josh')!;
    const kevin = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_18_kevin')!;

    expect(donnie.biometrics.glasses).toBe(true);
    expect(donnie.biometrics.skinTone).toBe('#6b422b');
    expect(spider.biometrics.skinTone).toBe('#5c3722');
    expect(kevin.biometrics.skinTone).toBe('#663d26');
    expect(skinnyMo.biometrics.skinTone).toBe('#633c26');
    expect(skinnyMo.biometrics.buildType).toBe('lean');
    expect(skinnyMo.shortName).toBe('Skinny Mo');
    expect(stockyMo.biometrics.skinTone).toBe('#d2a179');
    expect(stockyMo.biometrics.buildType).toBe('stocky');
    expect(stockyMo.biometrics.beardStyle).toBe('full');
    expect(stockyMo.shortName).toBe('Stocky Mo');
    expect(josh.biometrics.dominantHand).toBe('L');

    const idSet = new Set(CAMPBELL_UNITED_BASE_ROSTER.map((p) => p.id));
    for (const preset of BUILT_IN_LINEUP_PRESETS) {
      expect(preset.playerIds.length).toBe(5);
      expect(new Set(preset.playerIds).size).toBe(5);
      for (const pid of preset.playerIds) {
        expect(idSet.has(pid), `preset ${preset.id} references missing ${pid}`).toBe(true);
      }
    }
  });

  it('creates custom players, round-trips JSON export/import, and simulates vs park_crew defense', () => {
    const custom = createCustomPlayer(1);
    custom.name = 'Park Legend Test';
    custom.biometrics.glasses = true;
    const roster = [...cloneRoster(CAMPBELL_UNITED_BASE_ROSTER), custom];
    const presetIds: [string, string, string, string, string] = [
      'pk_15_josh',
      'pk_5_donnie',
      'pk_2_mo',
      custom.id,
      'pk_34_damien',
    ];
    const savedPreset = {
      id: 'lineup_test',
      name: 'My Custom Park 5',
      badge: 'MINE',
      playerIds: presetIds,
      isBuiltIn: false,
    };

    const json = exportCustomRosterJson(roster, [savedPreset], presetIds);
    const imported = importCustomRosterJson(json);
    expect(imported.roster.find((p) => p.id === custom.id)?.name).toBe('Park Legend Test');
    expect(imported.roster.find((p) => p.id === custom.id)?.biometrics.glasses).toBe(true);
    expect(imported.customPresets[0]?.name).toBe('My Custom Park 5');
    expect(imported.startingFiveIds).toEqual(presetIds);

    const eng = new BasketballSimEngine({
      mode: 'headless_sim',
      defenseScheme: 'park_crew',
      seed: 909,
    });
    for (let i = 0; i < 40; i++) {
      eng.step(0.066);
    }
    expect(eng.defense.length).toBe(5);
    expect(eng.defense.some((d) => d.roster.shortName === 'Spider')).toBe(true);
  });
});

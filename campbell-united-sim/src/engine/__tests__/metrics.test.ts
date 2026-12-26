import { describe, expect, it } from 'vitest';
import { STARTER_PLAYS } from '../playbook';
import { CAMPBELL_UNITED_BASE_ROSTER, DEFAULT_STARTING_FIVE_IDS } from '../roster';
import { compareStrategies } from '../simulator';

describe('Strategy Lab Metric Snapshot', () => {
  it('prints Deep 5-Out vs Compact 4-Out-1-In and Spain vs Horns 250-possession summaries', () => {
    const lineup = DEFAULT_STARTING_FIVE_IDS.map(
      (id) => CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id)!
    );
    const r1 = compareStrategies(
      {
        label: 'Deep 5-Out Logo',
        playId: 'deep_5_out_logo',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 6,
        rulesMode: 'majestic_2_3',
        possessions: 250,
      },
      {
        label: 'Compact 4-Out-1-In',
        playId: 'compact_4_out_1_in',
        defenseScheme: 'drop_pack',
        deepRangeModifier: -8,
        rulesMode: 'majestic_2_3',
        possessions: 250,
      },
      lineup,
      STARTER_PLAYS,
      20261224
    );
    console.log('DEEP_VS_COMPACT:', JSON.stringify({
      headline: r1.insightHeadline,
      pppA: r1.a.ppp, pppB: r1.b.ppp, pppDelta: r1.pppDelta,
      efgA: r1.a.efgPct, efgB: r1.b.efgPct,
      openA: r1.a.avgDrivingLaneOpenness, openB: r1.b.avgDrivingLaneOpenness,
      defDistA: r1.a.avgDefenderDistFromRim, defDistB: r1.b.avgDefenderDistFromRim,
      deep3RateA: r1.a.deepThreeRatePct, deep3RateB: r1.b.deepThreeRatePct,
      deep3PctA: r1.a.deepThreePct, deep3PctB: r1.b.deepThreePct,
      rimRateA: r1.a.rimRatePct, rimRateB: r1.b.rimRatePct,
      contestA: r1.a.avgShotContestPct, contestB: r1.b.avgShotContestPct,
      msTotal: r1.a.runtimeMs + r1.b.runtimeMs,
    }));

    const r2 = compareStrategies(
      {
        label: 'Spain PnR Flare',
        playId: 'spain_pnr_flare',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 4,
        rulesMode: 'majestic_2_3',
        possessions: 250,
      },
      {
        label: 'Horns Deep Pop',
        playId: 'horns_pnr_deep_pop',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 4,
        rulesMode: 'majestic_2_3',
        possessions: 250,
      },
      lineup,
      STARTER_PLAYS,
      20261224
    );
    console.log('SPAIN_VS_HORNS:', JSON.stringify({
      headline: r2.insightHeadline,
      pppA: r2.a.ppp, pppB: r2.b.ppp, pppDelta: r2.pppDelta,
      openA: r2.a.avgDrivingLaneOpenness, openB: r2.b.avgDrivingLaneOpenness,
      deep3RateA: r2.a.deepThreeRatePct, deep3RateB: r2.b.deepThreeRatePct,
      defDistA: r2.a.avgDefenderDistFromRim, defDistB: r2.b.avgDefenderDistFromRim,
      msTotal: r2.a.runtimeMs + r2.b.runtimeMs,
    }));

    expect(r1.a.possessions).toBe(250);
    expect(r2.a.possessions).toBe(250);
  });
});

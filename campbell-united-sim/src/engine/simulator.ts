import { BasketballSimEngine } from './engine';
import { STARTER_PLAYS } from './playbook';
import { cloneRoster } from './roster';
import { clamp } from './court';
import type {
  BatchSimConfig,
  BatchSimSummary,
  PlayDefinition,
  PlayerSimBoxScore,
  RosterPlayer,
  ShotChartPoint,
  ShotZone,
  StrategyComparisonResult,
  ZoneBreakdownRow,
} from './types';

function applyModifiers(lineup: RosterPlayer[], deepMod: number, threeMod = 0): RosterPlayer[] {
  const modified = cloneRoster(lineup);
  for (const p of modified) {
    p.attributes.deepRange = clamp(Math.round(p.attributes.deepRange + deepMod), 40, 99);
    p.attributes.threePoint = clamp(Math.round(p.attributes.threePoint + threeMod), 40, 99);
  }
  return modified;
}

const ZONE_META: { zone: ShotZone; label: string }[] = [
  { zone: 'rim', label: 'Rim (≤5.5 ft)' },
  { zone: 'paint', label: 'Paint / Floater' },
  { zone: 'midrange', label: 'Midrange / Pull-Up' },
  { zone: 'three', label: 'Standard 3PT (22–26 ft)' },
  { zone: 'deep_three', label: 'Deep / Logo 3PT (26+ ft)' },
];

export function runBatchSimulation(
  config: BatchSimConfig,
  baseLineup: RosterPlayer[],
  plays: PlayDefinition[] = STARTER_PLAYS,
  seed = 20261224
): BatchSimSummary {
  const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  const play = plays.find((p) => p.id === config.playId) ?? STARTER_PLAYS[0];
  const moddedLineup = applyModifiers(baseLineup, config.deepRangeModifier, config.threePointModifier ?? 0);

  const engine = new BasketballSimEngine({
    mode: 'headless_sim',
    lineup: moddedLineup,
    defenseScheme: config.defenseScheme,
    activePlay: play,
    rulesMode: config.rulesMode,
    seed,
  });

  const possessions = Math.max(10, Math.min(2000, Math.round(config.possessions)));
  const allShots: ShotChartPoint[] = [];

  let totalPoints = 0;
  let assists = 0;
  let turnovers = 0;
  let offRebounds = 0;
  let opennessSum = 0;
  let defenderDistSum = 0;
  let gravitySum = 0;
  let opennessSamples = 0;
  let contestSum = 0;
  let contestSamples = 0;

  const playerBoxes: Record<string, PlayerSimBoxScore> = {};
  for (const p of moddedLineup) {
    playerBoxes[p.id] = {
      playerId: p.id,
      name: p.name,
      shortName: p.shortName,
      jersey: p.jersey,
      pts: 0,
      fga: 0,
      fgm: 0,
      threePa: 0,
      threePm: 0,
      deepThreePa: 0,
      deepThreePm: 0,
      ast: 0,
      reb: 0,
      tov: 0,
      pp100: 0,
      efgPct: 0,
    };
  }

  const fixedDt = 0.085; // Fast accurate fixed step for headless Monte Carlo batch runs.
  const maxStepsPerPoss = 310; // ~26.3s max guard

  for (let i = 0; i < possessions; i++) {
    engine.resetPossession(true);
    let steps = 0;
    let done = false;
    while (!done && steps < maxStepsPerPoss) {
      done = engine.step(fixedDt);
      steps++;
    }

    const rec = engine.getLastPossessionRecord();
    totalPoints += rec.points;
    assists += rec.assists;
    turnovers += rec.turnovers;
    offRebounds += rec.offRebounds;
    opennessSum += rec.opennessSum;
    defenderDistSum += rec.defenderDistSum;
    gravitySum += rec.gravitySum;
    opennessSamples += rec.opennessSamples;
    contestSum += rec.contestSum;
    contestSamples += rec.contestSamples;

    for (const s of rec.shots) {
      allShots.push(s);
    }
  }

  // Pull aggregated player stats directly from engine.sessionStats.
  for (const p of moddedLineup) {
    const st = engine.sessionStats[p.id];
    const box = playerBoxes[p.id];
    if (!st || !box) continue;
    box.pts = st.pts;
    box.fga = st.fga;
    box.fgm = st.fgm;
    box.threePa = st.threePa;
    box.threePm = st.threePm;
    box.deepThreePa = st.deepThreePa;
    box.deepThreePm = st.deepThreePm;
    box.ast = st.ast;
    box.reb = st.reb;
    box.tov = st.tov;
    box.pp100 = +((st.pts / possessions) * 100).toFixed(1);
    box.efgPct = st.fga > 0 ? +(((st.fgm + 0.5 * st.threePm) / st.fga) * 100).toFixed(1) : 0;
  }

  let fgm = 0;
  let fga = allShots.length;
  let threePm = 0;
  let threePa = 0;
  let deepThreePm = 0;
  let deepThreePa = 0;
  let rimAttempts = 0;
  let midAttempts = 0;
  let distSum = 0;

  const zoneTotals: Record<ShotZone, { att: number; mk: number; pts: number }> = {
    rim: { att: 0, mk: 0, pts: 0 },
    paint: { att: 0, mk: 0, pts: 0 },
    midrange: { att: 0, mk: 0, pts: 0 },
    three: { att: 0, mk: 0, pts: 0 },
    deep_three: { att: 0, mk: 0, pts: 0 },
  };

  for (const s of allShots) {
    distSum += s.distanceFt;
    zoneTotals[s.zone].att++;
    if (s.made) {
      fgm++;
      zoneTotals[s.zone].mk++;
      zoneTotals[s.zone].pts += s.points;
    }
    if (s.zone === 'three' || s.zone === 'deep_three') {
      threePa++;
      if (s.made) threePm++;
    }
    if (s.zone === 'deep_three') {
      deepThreePa++;
      if (s.made) deepThreePm++;
    }
    if (s.zone === 'rim' || s.zone === 'paint') rimAttempts++;
    if (s.zone === 'midrange') midAttempts++;
  }

  const zoneBreakdown: ZoneBreakdownRow[] = ZONE_META.map(({ zone, label }) => {
    const z = zoneTotals[zone];
    return {
      zone,
      label,
      attempts: z.att,
      makes: z.mk,
      sharePct: fga > 0 ? +((z.att / fga) * 100).toFixed(1) : 0,
      fgPct: z.att > 0 ? +((z.mk / z.att) * 100).toFixed(1) : 0,
      ppp: z.att > 0 ? +(z.pts / z.att).toFixed(2) : 0,
    };
  });

  const t1 = typeof performance !== 'undefined' ? performance.now() : Date.now();

  return {
    config,
    possessions,
    totalPoints,
    ppp: +(totalPoints / possessions).toFixed(3),
    fgm,
    fga,
    fgPct: fga > 0 ? +((fgm / fga) * 100).toFixed(1) : 0,
    efgPct: fga > 0 ? +(((fgm + 0.5 * threePm) / fga) * 100).toFixed(1) : 0,
    threePm,
    threePa,
    threePct: threePa > 0 ? +((threePm / threePa) * 100).toFixed(1) : 0,
    threeRatePct: fga > 0 ? +((threePa / fga) * 100).toFixed(1) : 0,
    deepThreePm,
    deepThreePa,
    deepThreePct: deepThreePa > 0 ? +((deepThreePm / deepThreePa) * 100).toFixed(1) : 0,
    deepThreeRatePct: fga > 0 ? +((deepThreePa / fga) * 100).toFixed(1) : 0,
    rimRatePct: fga > 0 ? +((rimAttempts / fga) * 100).toFixed(1) : 0,
    midRatePct: fga > 0 ? +((midAttempts / fga) * 100).toFixed(1) : 0,
    assists,
    turnovers,
    offRebounds,
    avgDrivingLaneOpenness: opennessSamples > 0 ? +(opennessSum / opennessSamples).toFixed(1) : 0,
    avgDefenderDistFromRim: opennessSamples > 0 ? +(defenderDistSum / opennessSamples).toFixed(1) : 0,
    avgGravityStretch: opennessSamples > 0 ? +(gravitySum / opennessSamples).toFixed(1) : 0,
    avgShotContestPct: contestSamples > 0 ? +(contestSum / contestSamples).toFixed(1) : 0,
    avgShotDistanceFt: fga > 0 ? +(distSum / fga).toFixed(1) : 0,
    zoneBreakdown,
    shotChart: allShots.slice(-260),
    playerBoxScore: Object.values(playerBoxes).sort((a, b) => b.pts - a.pts),
    runtimeMs: Math.round(t1 - t0),
  };
}

export function compareStrategies(
  configA: BatchSimConfig,
  configB: BatchSimConfig,
  baseLineup: RosterPlayer[],
  plays: PlayDefinition[] = STARTER_PLAYS,
  seed = 20261224
): StrategyComparisonResult {
  const a = runBatchSimulation(configA, baseLineup, plays, seed);
  const b = runBatchSimulation(configB, baseLineup, plays, seed + 1337);

  const pppDelta = +(a.ppp - b.ppp).toFixed(3);
  const efgDelta = +(a.efgPct - b.efgPct).toFixed(1);
  const opennessDelta = +(a.avgDrivingLaneOpenness - b.avgDrivingLaneOpenness).toFixed(1);
  const defenderDistDelta = +(a.avgDefenderDistFromRim - b.avgDefenderDistFromRim).toFixed(1);
  const deep3RateDelta = +(a.deepThreeRatePct - b.deepThreeRatePct).toFixed(1);
  const rimRateDelta = +(a.rimRatePct - b.rimRatePct).toFixed(1);
  const contestDelta = +(a.avgShotContestPct - b.avgShotContestPct).toFixed(1);

  const winner = pppDelta >= 0 ? configA.label : configB.label;
  const absPpp = Math.abs(pppDelta).toFixed(3);
  const absOpen = Math.abs(opennessDelta).toFixed(1);
  const insightHeadline =
    Math.abs(pppDelta) < 0.025
      ? `Dead Heat (±${absPpp} PPP) — Distinct Shot Profiles`
      : `${winner} leads by +${absPpp} PPP`;

  const insightDetail =
    opennessDelta > 2
      ? `${configA.label} stretches defenders ${Math.abs(defenderDistDelta).toFixed(1)} ft farther from the rim, boosting Driving Lane Openness by +${absOpen}% and generating ${a.deepThreeRatePct}% deep 3PT attempts vs ${b.deepThreeRatePct}%.`
      : opennessDelta < -2
        ? `${configB.label} creates +${absOpen}% clearer driving lanes and pulls defenders ${Math.abs(defenderDistDelta).toFixed(1)} ft farther from the hoop.`
        : `Both setups produced similar lane openness (${a.avgDrivingLaneOpenness}% vs ${b.avgDrivingLaneOpenness}%). Difference driven by contest quality (${a.avgShotContestPct}% vs ${b.avgShotContestPct}%) and 3PT/Deep 3PT efficiency.`;

  return {
    a,
    b,
    pppDelta,
    efgDelta,
    opennessDelta,
    defenderDistDelta,
    deep3RateDelta,
    rimRateDelta,
    contestDelta,
    insightHeadline,
    insightDetail,
  };
}

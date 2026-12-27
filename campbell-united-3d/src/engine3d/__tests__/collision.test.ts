import { describe, expect, it } from 'vitest';
import { CAMPBELL_UNITED_BASE_ROSTER } from '../roster';
import { Game3DEngine } from '../game3d';
import { getPlayerRadiusFt, resolvePlayerCollisions } from '../collision';
import { COURT_LENGTH, COURT_WIDTH } from '../physics3d';

describe('player body collision (T-0102)', () => {
  it('never lets two players driven head-on get closer than sum of radii - 0.05 ft', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const a = engine.homeTeam[0];
    const b = engine.awayTeam[0];
    a.pos = { x: 20, y: 20 };
    b.pos = { x: 26, y: 20 };
    a.screenActive = false;
    b.screenActive = false;
    b.frozenTimer = 0;

    const minAllowed =
      getPlayerRadiusFt(a.roster.biometrics.buildType) +
      getPlayerRadiusFt(b.roster.biometrics.buildType) -
      0.05;

    let bodyUps = 0;
    let closest = Infinity;
    const dt = 1 / 60;
    for (let f = 0; f < 120; f++) {
      a.vel = { x: 14, y: 0 };
      b.vel = { x: -10, y: 0 };
      a.pos.x += a.vel.x * dt;
      b.pos.x += b.vel.x * dt;
      resolvePlayerCollisions([a, b], a.id, COURT_WIDTH, COURT_LENGTH, () => {
        bodyUps += 1;
      });
      const d = Math.hypot(b.pos.x - a.pos.x, b.pos.y - a.pos.y);
      if (d < closest) closest = d;
    }

    expect(closest).toBeGreaterThanOrEqual(minAllowed);
    expect(bodyUps).toBeGreaterThan(0);
  });

  it('anchors active screens with heavier mass so cutters slide around them', () => {
    const engine = new Game3DEngine({
      lineup: CAMPBELL_UNITED_BASE_ROSTER.slice(0, 5),
      venueTheme: 'campbell_park',
    });
    const screener = engine.homeTeam[4];
    const defender = engine.awayTeam[3];
    screener.pos = { x: 25, y: 12 };
    screener.vel = { x: 0, y: 0 };
    screener.screenActive = true;
    defender.pos = { x: 26.2, y: 12 };
    defender.vel = { x: -8, y: 0 };
    defender.screenActive = false;

    const startScrX = screener.pos.x;
    const startDefX = defender.pos.x;
    resolvePlayerCollisions([screener, defender], null, COURT_WIDTH, COURT_LENGTH);

    const scrMoved = Math.abs(screener.pos.x - startScrX);
    const defMoved = Math.abs(defender.pos.x - startDefX);
    expect(defMoved).toBeGreaterThan(scrMoved * 2.5);
  });
});

import { describe, expect, it } from 'vitest';
import { CourtProjection } from '../../canvas/projection';
import { COURT_LENGTH, HOOP_X, HOOP_Y } from '../court';

describe('CourtProjection mobile viewport inset & round-trip accuracy', () => {
  it('keeps midcourt strictly above the 124px touch deck and hoop below top edge on Pixel 10 Pro', () => {
    const width = 412;
    const height = 720;
    const inset = 124;

    const proj25 = new CourtProjection(width, height, 'broadcast_25d', inset);
    const midcourt25 = proj25.project(25, COURT_LENGTH, 0);
    const hoopTop25 = proj25.project(HOOP_X, HOOP_Y, 13);
    expect(midcourt25.y).toBeLessThan(height - inset);
    expect(hoopTop25.y).toBeGreaterThanOrEqual(0);

    // Round-trip accuracy in 2.5D
    const sample = { x: 14.5, y: 27.5 };
    const screen = proj25.project(sample.x, sample.y, 0);
    const back = proj25.unproject(screen.x, screen.y);
    expect(Math.abs(back.x - sample.x)).toBeLessThan(0.25);
    expect(Math.abs(back.y - sample.y)).toBeLessThan(0.25);

    const proj2d = new CourtProjection(width, height, 'tactical_2d', inset);
    const midcourt2d = proj2d.project(25, COURT_LENGTH, 0);
    const back2d = proj2d.unproject(proj2d.project(sample.x, sample.y).x, proj2d.project(sample.x, sample.y).y);
    expect(midcourt2d.y).toBeLessThan(height - inset);
    expect(Math.abs(back2d.x - sample.x)).toBeLessThan(0.25);
    expect(Math.abs(back2d.y - sample.y)).toBeLessThan(0.25);
  });
});

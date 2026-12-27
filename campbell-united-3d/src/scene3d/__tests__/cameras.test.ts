import * as THREE from 'three';
import { describe, expect, it } from 'vitest';
import { updateCamera3D } from '../Cameras3D';
import { getToonGradient } from '../PlayerRig3D';

describe('camera framing and character readability (T-0109)', () => {
  it('lifts toon gradient shadow floor to at least 140 for mobile contrast', () => {
    const grad = getToonGradient();
    const data = grad.image.data as Uint8Array;
    expect(data[0]).toBeGreaterThanOrEqual(140);
    expect(data[1]).toBeGreaterThanOrEqual(140);
    expect(data[2]).toBeGreaterThanOrEqual(140);
  });

  it('frames portrait 2k_low higher and slightly off-axis with immediate snap support', () => {
    const cam = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    cam.position.set(0, 5, 60);
    updateCamera3D(cam, '2k_low', 25, 29, 412 / 915, 1 / 60, true);
    expect(cam.fov).toBe(48);
    expect(cam.position.y).toBeCloseTo(22.0, 2);
    // Subtle off-axis X offset prevents handler eclipsing defender straight along the ray
    expect(Math.abs(cam.position.x)).toBeGreaterThanOrEqual(2.0);
    expect(cam.position.z).toBeGreaterThanOrEqual(24.5);
  });

  it('smoothly lerps when snap is false', () => {
    const cam = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    cam.position.set(0, 0, 50);
    updateCamera3D(cam, '2k_low', 25, 29, 412 / 915, 1 / 60, false);
    expect(cam.position.y).toBeGreaterThan(0.5);
    expect(cam.position.y).toBeLessThan(10.0);
  });
});

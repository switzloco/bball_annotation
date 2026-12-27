import * as THREE from 'three';
import { describe, expect, it } from 'vitest';
import { updateCamera3D } from '../Cameras3D';
import { getToonGradient } from '../PlayerRig3D';
import { buildTorsoJerseyGeo } from '../SkinnedHumanBuilder';

describe('camera framing, outward normals, and readability (T-0109)', () => {
  it('lifts toon gradient shadow floor to at least 140 for mobile contrast', () => {
    const grad = getToonGradient();
    const data = grad.image.data as Uint8Array;
    expect(data[0]).toBeGreaterThanOrEqual(140);
    expect(data[1]).toBeGreaterThanOrEqual(140);
    expect(data[2]).toBeGreaterThanOrEqual(140);
  });

  it('builds skinned lofted torso with outward-pointing normals (never occluded by BackSide ink)', () => {
    const geo = buildTorsoJerseyGeo();
    const pos = geo.getAttribute('position') as THREE.BufferAttribute;
    const norm = geo.getAttribute('normal') as THREE.BufferAttribute;
    let outward = 0;
    let checked = 0;
    for (let i = 0; i < pos.count; i++) {
      const y = pos.getY(i);
      // Sample mid-torso side vertices (skip bottom/top cap centers)
      if (y > 3.3 && y < 4.9) {
        const px = pos.getX(i);
        const pz = pos.getZ(i);
        if (Math.hypot(px, pz) > 0.25) {
          const dot = px * norm.getX(i) + pz * norm.getZ(i);
          if (dot > 0) outward += 1;
          checked += 1;
        }
      }
    }
    expect(checked).toBeGreaterThan(20);
    expect(outward / checked).toBeGreaterThan(0.95);
    geo.dispose();
  });

  it('frames portrait 2k_low continuously (no sign-flip jump) keeping wings and rim in NDC bounds', () => {
    const camNeg = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    const camPos = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    updateCamera3D(camNeg, '2k_low', 24.9, 22, 412 / 915, 1 / 60, true, 0);
    updateCamera3D(camPos, '2k_low', 25.1, 22, 412 / 915, 1 / 60, true, 0);
    expect(Math.abs(camPos.position.x - camNeg.position.x)).toBeLessThan(0.5);

    const cam = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    updateCamera3D(cam, '2k_low', 25, 22, 412 / 915, 1 / 60, true, 24);
    expect(cam.fov).toBe(70);
    cam.updateMatrixWorld(true);

    for (const pt of [
      new THREE.Vector3(-22, 4, -8),
      new THREE.Vector3(22, 4, -8),
      new THREE.Vector3(0, 10, -18.25),
    ]) {
      const ndc = pt.clone().project(cam);
      expect(Math.abs(ndc.x)).toBeLessThan(0.95);
      expect(Math.abs(ndc.y)).toBeLessThan(0.95);
    }
  });

  it('frames portrait broadcast_3d wide enough to keep wings and baseline rim inside viewport', () => {
    const cam = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    updateCamera3D(cam, 'broadcast_3d', 25, 20, 412 / 915, 1 / 60, true);
    expect(cam.fov).toBe(62);
    cam.updateMatrixWorld(true);

    for (const pt of [
      new THREE.Vector3(0, 4, -18.25),
      new THREE.Vector3(-12, 4, 2),
      new THREE.Vector3(12, 4, 2),
    ]) {
      const ndc = pt.clone().project(cam);
      expect(Math.abs(ndc.x)).toBeLessThan(0.95);
    }
  });

  it('smoothly lerps when snap is false', () => {
    const cam = new THREE.PerspectiveCamera(54, 412 / 915, 0.5, 420);
    cam.position.set(0, 0, 50);
    updateCamera3D(cam, '2k_low', 25, 29, 412 / 915, 1 / 60, false);
    expect(cam.position.y).toBeGreaterThan(0.5);
    expect(cam.position.y).toBeLessThan(10.0);
  });
});

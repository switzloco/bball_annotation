import * as THREE from 'three';
import type { Camera3DMode } from '../engine3d/types';
import { courtToWorld } from './CampbellPark3D';

export function updateCamera3D(
  cam: THREE.PerspectiveCamera,
  mode: Camera3DMode,
  focusCourtX: number,
  focusCourtY: number,
  aspect: number,
  dt: number,
  snap = false,
  separationFt = 0
): void {
  const focusWorld = courtToWorld(focusCourtX, focusCourtY, 4.2);
  const rimWorld = courtToWorld(25, 5.25, 10.0);

  const isPortrait = aspect < 0.85;
  const desiredPos = new THREE.Vector3();
  const desiredLook = new THREE.Vector3();

  if (mode === '2k_low') {
    // Elevated smooth off-axis portrait 2K angle: no sign-flip jump, less empty foreground, wide pullback!
    const extraDist = isPortrait ? THREE.MathUtils.clamp((separationFt - 6) * 1.65, 0, 32) : 0;
    const distBack = (isPortrait ? 31.0 : 24.5) + extraDist;
    const height = (isPortrait ? 26.0 : 13.5) + extraDist * 0.45;
    const smoothOffset = isPortrait ? 2.6 + THREE.MathUtils.clamp(focusWorld.x * 0.14, -1.8, 1.8) : 0;
    desiredPos.set(
      THREE.MathUtils.clamp(focusWorld.x * 0.45 + smoothOffset, -12, 12),
      height,
      Math.max(focusWorld.z + distBack, isPortrait ? 31.0 : 27.0)
    );
    desiredLook.set(
      focusWorld.x * 0.28,
      isPortrait ? 5.2 : 6.0,
      isPortrait ? (rimWorld.z * 0.68 + focusWorld.z * 0.32) : (rimWorld.z * 0.72 + focusWorld.z * 0.28)
    );
    cam.fov = isPortrait ? 70 : 52;
  } else if (mode === 'broadcast_3d') {
    // Elevated sideline TV angle looking cleanly over the near chain-link fence
    desiredPos.set(isPortrait ? 52 : 44, isPortrait ? 32 : 20, isPortrait ? -1 : 6);
    desiredLook.set(focusWorld.x * 0.2, isPortrait ? 3.8 : 5.0, isPortrait ? -5.0 : (focusWorld.z + rimWorld.z) * 0.42);
    cam.fov = isPortrait ? 62 : 46;
  } else {
    // Park Courtside wing view
    desiredPos.set(-30, 12.5, 22);
    desiredLook.set(rimWorld.x * 0.2 + focusWorld.x * 0.3, 6.2, rimWorld.z * 0.55 + focusWorld.z * 0.45);
    cam.fov = isPortrait ? 58 : 50;
  }

  cam.updateProjectionMatrix();
  if (snap) {
    cam.position.copy(desiredPos);
  } else {
    const smooth = 1 - Math.exp(-5.2 * dt);
    cam.position.lerp(desiredPos, smooth);
  }
  cam.lookAt(desiredLook);
}

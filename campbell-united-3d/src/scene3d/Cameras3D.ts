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
  snap = false
): void {
  const focusWorld = courtToWorld(focusCourtX, focusCourtY, 4.2);
  const rimWorld = courtToWorld(25, 5.25, 10.0);

  const isPortrait = aspect < 0.85;
  const desiredPos = new THREE.Vector3();
  const desiredLook = new THREE.Vector3();

  if (mode === '2k_low') {
    // Elevated off-axis portrait 2K angle keeps handler, defender, and rim clearly separated!
    const distBack = isPortrait ? 25.5 : 24.5;
    const height = isPortrait ? 22.0 : 13.5;
    const offAxisX = isPortrait ? (focusWorld.x >= 0 ? 2.4 : -2.4) : 0;
    desiredPos.set(
      THREE.MathUtils.clamp(focusWorld.x * 0.52 + offAxisX, -12, 12),
      height,
      Math.max(focusWorld.z + distBack, isPortrait ? 24.5 : 27.0)
    );
    desiredLook.set(
      focusWorld.x * 0.30,
      isPortrait ? 3.0 : 6.0,
      isPortrait ? (rimWorld.z * 0.56 + focusWorld.z * 0.44) : (rimWorld.z * 0.72 + focusWorld.z * 0.28)
    );
    cam.fov = isPortrait ? 48 : 52;
  } else if (mode === 'broadcast_3d') {
    // Sideline TV angle looking across court
    desiredPos.set(isPortrait ? 46 : 44, isPortrait ? 25 : 20, isPortrait ? 5 : 6);
    desiredLook.set(focusWorld.x * 0.35, isPortrait ? 4.2 : 5.0, (focusWorld.z + rimWorld.z) * 0.42);
    cam.fov = isPortrait ? 52 : 46;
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

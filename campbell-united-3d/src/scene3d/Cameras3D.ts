import * as THREE from 'three';
import type { Camera3DMode } from '../engine3d/types';
import { courtToWorld } from './CampbellPark3D';

export function updateCamera3D(
  cam: THREE.PerspectiveCamera,
  mode: Camera3DMode,
  focusCourtX: number,
  focusCourtY: number,
  aspect: number,
  dt: number
): void {
  const focusWorld = courtToWorld(focusCourtX, focusCourtY, 4.2);
  const rimWorld = courtToWorld(25, 5.25, 10.0);

  const isPortrait = aspect < 0.85;
  const desiredPos = new THREE.Vector3();
  const desiredLook = new THREE.Vector3();

  if (mode === '2k_low') {
    // Classic behind-the-offense NBA 2K perspective — shows sky, trees, gooseneck hoop, and players!
    const distBack = isPortrait ? 31.0 : 25.5;
    const height = isPortrait ? 15.5 : 13.0;
    desiredPos.set(
      THREE.MathUtils.clamp(focusWorld.x * 0.42, -11, 11),
      height,
      Math.max(focusWorld.z + distBack, 27.5)
    );
    desiredLook.set(
      focusWorld.x * 0.25,
      isPortrait ? 5.6 : 6.4,
      (rimWorld.z * 0.72 + focusWorld.z * 0.28)
    );
    cam.fov = isPortrait ? 60 : 52;
  } else if (mode === 'broadcast_3d') {
    // Sideline TV angle looking across court
    desiredPos.set(isPortrait ? 48 : 44, isPortrait ? 24 : 20, 6);
    desiredLook.set(focusWorld.x * 0.35, 5.0, (focusWorld.z + rimWorld.z) * 0.42);
    cam.fov = isPortrait ? 56 : 46;
  } else {
    // Park Courtside wing view
    desiredPos.set(-30, 12.5, 22);
    desiredLook.set(rimWorld.x * 0.2 + focusWorld.x * 0.3, 6.2, rimWorld.z * 0.55 + focusWorld.z * 0.45);
    cam.fov = isPortrait ? 58 : 50;
  }

  cam.updateProjectionMatrix();
  const smooth = 1 - Math.exp(-5.2 * dt);
  cam.position.lerp(desiredPos, smooth);
  cam.lookAt(desiredLook);
}

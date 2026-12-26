import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js';
import type * as THREE from 'three';

/**
 * Exports any live 3D court or articulated player rig as a standard .glb file
 * ready for 1:1 drag-and-drop import into Unity 6 URP!
 */
export async function exportObjectToGlb(obj: THREE.Object3D, filename: string): Promise<void> {
  const exporter = new GLTFExporter();
  return new Promise((resolve, reject) => {
    exporter.parse(
      obj,
      (res) => {
        if (res instanceof ArrayBuffer) {
          const blob = new Blob([res], { type: 'model/gltf-binary' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = filename.endsWith('.glb') ? filename : `${filename}.glb`;
          a.click();
          URL.revokeObjectURL(url);
          resolve();
        } else {
          const blob = new Blob([JSON.stringify(res, null, 2)], { type: 'application/json' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = filename.replace(/\.glb$/i, '.gltf');
          a.click();
          URL.revokeObjectURL(url);
          resolve();
        }
      },
      (err) => reject(err),
      { binary: true }
    );
  });
}

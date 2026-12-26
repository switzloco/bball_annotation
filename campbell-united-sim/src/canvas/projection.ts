import { COURT_LENGTH, COURT_WIDTH, clamp } from '../engine/court';
import type { CameraMode, Vec2 } from '../engine/types';

export interface ProjectedPoint {
  x: number;
  y: number;
  scale: number;
}

export class CourtProjection {
  readonly width: number;
  readonly height: number;
  readonly cameraMode: CameraMode;
  readonly bottomInsetPx: number;

  private padX: number;
  private padTop: number;
  private padBottom: number;
  private usableW: number;
  private usableH: number;
  private topWidthFactor: number;

  constructor(width: number, height: number, cameraMode: CameraMode, bottomInsetPx = 0) {
    this.width = width;
    this.height = height;
    this.cameraMode = cameraMode;
    this.bottomInsetPx = Math.max(0, bottomInsetPx);

    const isNarrow = width < 560;
    const activeH = Math.max(160, height - this.bottomInsetPx);

    if (cameraMode === 'broadcast_25d') {
      this.topWidthFactor = isNarrow ? 0.78 : 0.72;
      this.padX = width * (isNarrow ? 0.028 : 0.048);
      // Reserve ample daylight sky, tree canopy & gooseneck backboard headroom above y=0!
      this.padTop = Math.max(isNarrow ? 94 : 88, activeH * 0.19);
      this.padBottom = this.bottomInsetPx + Math.max(12, activeH * 0.042);
    } else {
      this.topWidthFactor = 1;
      this.padX = width * (isNarrow ? 0.03 : 0.06);
      this.padTop = 18;
      this.padBottom = this.bottomInsetPx + 18;
    }

    this.usableW = Math.max(100, width - this.padX * 2);
    this.usableH = Math.max(100, height - this.padTop - this.padBottom);
  }

  /** Projects court coordinates (ft) with optional height z (ft) to canvas pixels. */
  project(x: number, y: number, z = 0): ProjectedPoint {
    const ny = clamp(y / COURT_LENGTH, -0.15, 1.15);

    if (this.cameraMode === 'tactical_2d') {
      const scaleX = this.usableW / COURT_WIDTH;
      const scaleY = this.usableH / COURT_LENGTH;
      const scale = Math.min(scaleX, scaleY);
      const boardW = COURT_WIDTH * scale;
      const boardH = COURT_LENGTH * scale;
      const ox = (this.width - boardW) * 0.5;
      const oy = this.padTop + (this.usableH - boardH) * 0.5;

      return {
        x: ox + x * scale,
        y: oy + y * scale - z * scale * 0.48,
        scale,
      };
    }

    // Broadcast 2.5D perspective: baseline (y=0) at top narrower, midcourt (y=47) at bottom wider.
    const perspY = Math.pow(Math.max(0, ny), 1.10);
    const screenY = this.padTop + (ny < 0 ? ny * this.usableH : perspY * this.usableH);
    const rowWidthFactor = this.topWidthFactor + (1 - this.topWidthFactor) * Math.max(0, perspY);
    const rowWidthPx = this.usableW * rowWidthFactor;
    const rowLeft = (this.width - rowWidthPx) * 0.5;
    const nx = x / COURT_WIDTH;
    const scale = rowWidthPx / COURT_WIDTH;

    return {
      x: rowLeft + nx * rowWidthPx,
      y: screenY - z * scale * 0.96,
      scale,
    };
  }

  /** Inverse maps canvas pixels (sx, sy) back to court floor (z=0) coordinates in feet. */
  unproject(sx: number, sy: number): Vec2 {
    if (this.cameraMode === 'tactical_2d') {
      const scale = Math.min(this.usableW / COURT_WIDTH, this.usableH / COURT_LENGTH);
      const boardW = COURT_WIDTH * scale;
      const boardH = COURT_LENGTH * scale;
      const ox = (this.width - boardW) * 0.5;
      const oy = this.padTop + (this.usableH - boardH) * 0.5;
      return {
        x: clamp((sx - ox) / scale, 0, COURT_WIDTH),
        y: clamp((sy - oy) / scale, 0, COURT_LENGTH),
      };
    }

    const perspY = clamp((sy - this.padTop) / this.usableH, 0, 1);
    const ny = Math.pow(perspY, 1 / 1.10);
    const rowWidthFactor = this.topWidthFactor + (1 - this.topWidthFactor) * perspY;
    const rowWidthPx = this.usableW * rowWidthFactor;
    const rowLeft = (this.width - rowWidthPx) * 0.5;
    const nx = clamp((sx - rowLeft) / rowWidthPx, 0, 1);

    return {
      x: nx * COURT_WIDTH,
      y: ny * COURT_LENGTH,
    };
  }
}

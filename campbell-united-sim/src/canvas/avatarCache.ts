import { generatePlayerSvgDataUri } from '../components/PlayerAvatar';
import type { RosterPlayer } from '../engine/types';

const cache = new Map<string, { img: HTMLImageElement; ready: boolean }>();

/**
 * Returns a cached HTMLImageElement ready for canvas clipping in 2D Tactical mode.
 * Safe in Node/Vitest (returns null if Image is unavailable).
 */
export function getCachedPlayerAvatar(player: RosterPlayer, isOpponent = false): HTMLImageElement | null {
  if (typeof Image === 'undefined') return null;
  const custom = player.biometrics.customImageUrl || '';
  const key = `${player.id}|${player.jersey}|${isOpponent ? 'opp' : player.squad ?? 'cu'}|${player.biometrics.skinTone}|${player.biometrics.hairColor}|${player.biometrics.hairStyle}|${player.biometrics.beardStyle ?? ''}|${player.biometrics.buildType}|${player.biometrics.dominantHand}|${Boolean(player.biometrics.glasses)}|${custom.slice(0, 64)}`;
  const existing = cache.get(key);
  if (existing) {
    return existing.ready ? existing.img : null;
  }

  const img = new Image();
  const entry = { img, ready: false };
  img.crossOrigin = 'anonymous';
  img.onload = () => {
    entry.ready = true;
  };
  img.onerror = () => {
    // Fallback to generated Archer SVG portrait if custom URL fails
    if (custom) {
      img.src = generatePlayerSvgDataUri(player, isOpponent);
    }
  };
  img.src = custom || generatePlayerSvgDataUri(player, isOpponent);
  cache.set(key, entry);
  return null;
}

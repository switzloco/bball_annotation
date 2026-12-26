import { useEffect, useState } from 'react';
import { computePlayerOvr, getSkillTierInfo } from '../engine/roster';
import type { RosterPlayer } from '../engine/types';

function escapeXml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function shadeHex(hex: string, amt: number): string {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return hex;
  const num = parseInt(clean, 16);
  const r = Math.max(0, Math.min(255, ((num >> 16) & 255) + amt));
  const g = Math.max(0, Math.min(255, ((num >> 8) & 255) + amt));
  const b = Math.max(0, Math.min(255, (num & 255) + amt));
  return `#${((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)}`;
}

/**
 * Generates an Archer-inspired bold cel-shaded SVG portrait tailored to
 * each player's height build, skin tone, hair/beard style, jersey & handedness.
 */
export function generatePlayerSvgDataUri(player: RosterPlayer, isOpponent = false): string {
  const bio = player.biometrics;
  const isPark = player.squad === 'campbell_park' || player.id.startsWith('pk_');
  const isCustom = player.squad === 'custom' || Boolean(player.isCustomPlayer);
  const bgTop = isOpponent ? '#1e3a8a' : isPark ? '#134e4a' : isCustom ? '#78350f' : '#7f1d1d';
  const bgBot = isOpponent ? '#0f172a' : isPark ? '#0c2725' : isCustom ? '#1f1609' : '#1f0d10';
  const jerseyFill = isOpponent ? '#2563eb' : isPark ? '#0f766e' : isCustom ? '#d97706' : '#b91c1c';
  const jerseyTrim = isOpponent ? '#93c5fd' : isPark ? '#fdba74' : '#fde68a';
  const skin = bio.skinTone || '#e8bc98';
  const skinShadow = shadeHex(skin, -26);
  const hair = bio.hairColor || '#2a1d17';
  const hairDark = shadeHex(hair, -22);
  const hairHi = shadeHex(hair, 18);

  const shoulderHalf =
    bio.buildType === 'power'
      ? 46
      : bio.buildType === 'stocky'
        ? 44
        : bio.buildType === 'lean'
          ? 36
          : 40;
  const cx = 60;
  const sLeft = cx - shoulderHalf;
  const sRight = cx + shoulderHalf;

  // Hair layer behind/on top of head
  let hairBack = '';
  let hairFront = '';
  if (bio.hairStyle === 'bun') {
    hairBack = `<circle cx="${cx}" cy="20" r="10" fill="${hair}" stroke="#0b1120" stroke-width="2.5" />
      <path d="M${cx - 5.5} 17 Q${cx} 12.5 ${cx + 5.5} 18" fill="none" stroke="${hairDark}" stroke-width="1.8" stroke-linecap="round"/>`;
    hairFront = `<path d="M38.5 45 Q40 24 ${cx} 23 Q80 24 81.5 45 Q73 33 ${cx} 35 Q47 33 38.5 45 Z" fill="${hair}" stroke="#0b1120" stroke-width="2.4" />
      <path d="M46 31 Q${cx} 26 74 31" fill="none" stroke="${hairHi}" stroke-width="1.5" opacity="0.45"/>`;
  } else if (bio.hairStyle === 'curly') {
    // Natural tapered curly-top cut (clean temples hugging skull, volume strictly on crown — matching Archer streetball ref!)
    hairBack = `<path d="M38.5 46 C38 35 40 25 46.5 22.5 C50 18.5 55.5 18 60 19 C64.5 18 70 18.5 73.5 22.5 C80 25 82 35 81.5 46 L78 46 L78 36 L42 36 L42 46 Z" fill="${hairDark}" stroke="#0b1120" stroke-width="2.2" stroke-linejoin="round"/>`;
    hairFront = `<g stroke-linejoin="round" stroke-linecap="round">
      <path d="M38.5 44 C38 34.5 40.5 26 46 23.5 C48.5 19.5 54 18.5 58 20.2 C60 18.2 64.5 18.2 67 20.4 C71 19 74.5 21.5 75.5 24.5 C79.8 27 82 34.5 81.5 44 C78.5 36.5 74.5 33.8 69.5 34.8 C66.2 32.5 62.5 32.8 60 34.6 C56.8 32 52.8 32.2 49.5 34.8 C45 33.6 41.2 36.5 38.5 44 Z" fill="${hair}" stroke="#0b1120" stroke-width="2.3"/>
      <path d="M47 26.5 C50 23.5 54 24.5 55.5 27.5" fill="none" stroke="${hairHi}" stroke-width="1.6" opacity="0.55"/>
      <path d="M61 24 C64 21.5 68 22.5 69.5 25.5" fill="none" stroke="${hairHi}" stroke-width="1.6" opacity="0.55"/>
      <path d="M44 31.5 C47.5 29.2 51 30 52.5 32.2 M56.5 29.5 C59.5 27.6 62.5 28 64 30.2 M66.5 30.2 C69.5 28.5 73 29.4 74.5 31.8" fill="none" stroke="${hairDark}" stroke-width="1.7"/>
      <path d="M51 33.5 C53 35.8 55.5 35.6 56.8 33.6" fill="none" stroke="${hairDark}" stroke-width="1.4"/>
    </g>`;
  } else if (bio.hairStyle === 'bald') {
    hairFront = `<ellipse cx="${cx - 7}" cy="33" rx="9" ry="4.2" fill="rgba(255,255,255,0.24)" transform="rotate(-14 ${cx - 7} 33)" />
      <ellipse cx="${cx - 12}" cy="30" rx="3.2" ry="1.8" fill="rgba(255,255,255,0.30)" transform="rotate(-14 ${cx - 12} 30)" />`;
  } else if (bio.hairStyle === 'buzz') {
    hairFront = `<defs><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${hair}" stop-opacity="0.95"/><stop offset="82%" stop-color="${hair}" stop-opacity="0.78"/><stop offset="100%" stop-color="${hair}" stop-opacity="0.28"/></linearGradient></defs>
      <path d="M39 45 Q40.5 27 ${cx} 26 Q79.5 27 81 45 Q73 35.5 ${cx} 35.5 Q47 35.5 39 45 Z" fill="url(#fade)" stroke="#0b1120" stroke-width="1.8"/>`;
  } else {
    // short / beard_full
    hairFront = `<path d="M38 46 Q39 24.5 ${cx} 22.8 Q81 24.5 82 46 Q76.5 34.5 66 33.5 Q55 31.5 38 46 Z" fill="${hair}" stroke="#0b1120" stroke-width="2.4" stroke-linejoin="round"/>
      <path d="M44 30.5 Q58 25.5 74 31.2" fill="none" stroke="${hairDark}" stroke-width="1.7" stroke-linecap="round"/>
      <path d="M48 26.8 Q60 23.8 71 26.8" fill="none" stroke="${hairHi}" stroke-width="1.4" opacity="0.45" stroke-linecap="round"/>`;
  }

  // Beard layer
  let beardSvg = '';
  const beard = bio.beardStyle ?? (bio.hairStyle === 'beard_full' ? 'full' : 'none');
  if (beard === 'full') {
    beardSvg = `<path d="M41 55 Q40.5 76.5 ${cx} 80.5 Q79.5 76.5 79 55 Q74 67.5 ${cx} 67.5 Q46 67.5 41 55 Z" fill="${hair}" stroke="#0b1120" stroke-width="2.2" stroke-linejoin="round"/>
      <path d="M51 64 Q${cx} 61.5 69 64 Q${cx} 69 51 64 Z" fill="${hairDark}"/>`;
  } else if (beard === 'trimmed') {
    beardSvg = `<path d="M43 58 Q43.5 74 ${cx} 77 Q76.5 74 77 58 Q72 69 ${cx} 69 Q48 69 43 58 Z" fill="${hair}" opacity="0.92" stroke="#0b1120" stroke-width="1.9" stroke-linejoin="round"/>`;
  } else if (beard === 'stubble') {
    beardSvg = `<path d="M44 60 Q45 73 ${cx} 76 Q75 73 76 60 Q71 70 ${cx} 70 Q49 70 44 60 Z" fill="${hair}" opacity="0.34"/>`;
  }

  const jerseySafe = escapeXml(player.jersey);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    <defs>
      <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${bgTop}"/>
        <stop offset="100%" stop-color="${bgBot}"/>
      </linearGradient>
    </defs>
    <rect width="120" height="120" fill="url(#bg)"/>
    <circle cx="${cx}" cy="44" r="38" fill="rgba(255,255,255,0.06)"/>
    <!-- Shoulders & Jersey -->
    <path d="M${sLeft} 122 Q${sLeft + 3} 86 ${cx - 14} 81 L${cx + 14} 81 Q${sRight - 3} 86 ${sRight} 122 Z" fill="${skin}" stroke="#0b1120" stroke-width="2.6"/>
    <path d="M${sLeft + 2} 122 Q${sLeft + 5} 90 ${cx - 14} 84 L${cx - 24} 122 Z" fill="${skinShadow}" opacity="0.34"/>
    <path d="M${cx - 29} 86 Q${cx - 16} 81 ${cx - 12} 81 Q${cx} 96 ${cx + 12} 81 Q${cx + 16} 81 ${cx + 29} 86 L${cx + 34} 122 L${cx - 34} 122 Z" fill="${jerseyFill}" stroke="#0b1120" stroke-width="2.6"/>
    <path d="M${cx - 12} 81 Q${cx} 96 ${cx + 12} 81" fill="none" stroke="${jerseyTrim}" stroke-width="3.2"/>
    <path d="M${cx - 28} 86 L${cx - 21} 122 M${cx + 28} 86 L${cx + 21} 122" fill="none" stroke="${jerseyTrim}" stroke-width="1.6" opacity="0.65"/>
    <text x="${cx}" y="114" font-family="Arial Narrow, Impact, sans-serif" font-weight="900" font-size="22" text-anchor="middle" fill="#ffffff" stroke="#0b1120" stroke-width="1">${jerseySafe}</text>
    <!-- Neck -->
    <rect x="${cx - 10}" y="68" width="20" height="18" rx="6" fill="${skinShadow}" stroke="#0b1120" stroke-width="2.2"/>
    <path d="M${cx - 9} 72 Q${cx} 80 ${cx + 9} 72 L${cx + 9} 79 Q${cx} 83 ${cx - 9} 79 Z" fill="#0b1120" opacity="0.16"/>
    ${hairBack}
    <!-- Ears -->
    <ellipse cx="38.5" cy="52" rx="4.2" ry="6.2" fill="${skinShadow}" stroke="#0b1120" stroke-width="2.2"/>
    <ellipse cx="81.5" cy="52" rx="4.2" ry="6.2" fill="${skin}" stroke="#0b1120" stroke-width="2.2"/>
    <!-- Head -->
    <path d="M39.5 46 Q39.5 27.5 ${cx} 27.5 Q80.5 27.5 80.5 46 Q80.5 73.5 ${cx} 75.5 Q39.5 73.5 39.5 46 Z" fill="${skin}" stroke="#0b1120" stroke-width="2.5"/>
    <!-- Cel shadow left cheek & jawline -->
    <path d="M40.5 46 Q41.5 71.5 ${cx} 74.5 Q49 70 46.5 46 Z" fill="${skinShadow}" opacity="0.40"/>
    <path d="M45 64 Q${cx} 73.8 75 64 Q67 74.8 ${cx} 74.8 Q53 74.8 45 64 Z" fill="${skinShadow}" opacity="0.28"/>
    ${beardSvg}
    <!-- Eyes & Brows -->
    <path d="M45.5 45.2 Q50.5 43.8 55.2 46.4" fill="none" stroke="#0b1120" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M64.8 46.4 Q69.5 43.8 74.5 45.2" fill="none" stroke="#0b1120" stroke-width="2.6" stroke-linecap="round"/>
    <ellipse cx="50.8" cy="51.8" rx="3.4" ry="2.2" fill="#f8fafc" stroke="#0b1120" stroke-width="1.2"/>
    <ellipse cx="69.2" cy="51.8" rx="3.4" ry="2.2" fill="#f8fafc" stroke="#0b1120" stroke-width="1.2"/>
    <circle cx="51.2" cy="51.8" r="1.8" fill="#0b1120"/>
    <circle cx="69.6" cy="51.8" r="1.8" fill="#0b1120"/>
    <circle cx="51.8" cy="51.2" r="0.65" fill="#ffffff"/>
    <circle cx="70.2" cy="51.2" r="0.65" fill="#ffffff"/>
    ${bio.glasses ? `<g>
      <rect x="44" y="47.8" width="13.2" height="8.6" rx="2.4" fill="rgba(186,230,253,0.40)" stroke="#e2e8f0" stroke-width="2.2"/>
      <rect x="62.8" y="47.8" width="13.2" height="8.6" rx="2.4" fill="rgba(186,230,253,0.40)" stroke="#e2e8f0" stroke-width="2.2"/>
      <line x1="57.2" y1="51.2" x2="62.8" y2="51.2" stroke="#e2e8f0" stroke-width="2.1"/>
      <line x1="39.5" y1="50.5" x2="44" y2="50.8" stroke="#e2e8f0" stroke-width="1.8"/>
      <line x1="76" y1="50.8" x2="80.5" y2="50.5" stroke="#e2e8f0" stroke-width="1.8"/>
      <path d="M46.5 49.5 L50.5 49.5" stroke="rgba(255,255,255,0.65)" stroke-width="1.2" stroke-linecap="round"/>
      <path d="M65.5 49.5 L69.5 49.5" stroke="rgba(255,255,255,0.65)" stroke-width="1.2" stroke-linecap="round"/>
    </g>` : ''}
    <!-- Nose & Mouth -->
    <path d="M${cx} 51 L${cx - 2} 58.8 L${cx + 2.2} 59.8" fill="none" stroke="#0b1120" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M53.8 65.8 Q${cx} 69.2 66.2 65.8" fill="none" stroke="#0b1120" stroke-width="2" stroke-linecap="round"/>
    ${hairFront}
  </svg>`;

  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

interface PlayerAvatarProps {
  player: RosterPlayer;
  size?: number;
  className?: string;
  showOvrBadge?: boolean;
  showHandBadge?: boolean;
}

export function PlayerAvatar({
  player,
  size = 40,
  className = '',
  showOvrBadge = false,
  showHandBadge = false,
}: PlayerAvatarProps) {
  const [imgError, setImgError] = useState(false);
  useEffect(() => {
    setImgError(false);
  }, [player.id, player.biometrics.customImageUrl]);
  const customUrl = !imgError ? player.biometrics.customImageUrl : undefined;
  const src = customUrl || generatePlayerSvgDataUri(player);
  const ovr = computePlayerOvr(player.attributes);
  const tier = getSkillTierInfo(ovr);
  const hand = player.biometrics.dominantHand;

  return (
    <div
      className={`relative shrink-0 ${className}`}
      style={{ width: size, height: size }}
    >
      <img
        src={src}
        alt={`#${player.jersey} ${player.name}`}
        onError={() => {
          if (customUrl) setImgError(true);
        }}
        className="h-full w-full rounded-full border-2 border-slate-700/90 bg-slate-900 object-cover shadow-md"
        draggable={false}
      />
      {showOvrBadge && (
        <span
          className={`absolute -bottom-1 -right-1 rounded-md border px-1 py-0 font-mono-num text-[9px] font-extrabold leading-tight shadow ${tier.badgeBg}`}
        >
          {ovr}
        </span>
      )}
      {showHandBadge && (
        <span
          className={`absolute -top-1 -left-1 rounded-full border px-1 font-mono-num text-[8px] font-extrabold leading-tight shadow ${
            hand === 'L'
              ? 'border-sky-400/70 bg-sky-950 text-sky-300'
              : hand === 'Ambi'
                ? 'border-amber-400/70 bg-amber-950 text-amber-300'
                : 'border-slate-600 bg-slate-950 text-slate-300'
          }`}
          title={`Dominant hand: ${hand === 'L' ? 'Left' : hand === 'Ambi' ? 'Ambidextrous' : 'Right'}`}
        >
          {hand === 'Ambi' ? 'A' : hand}
        </span>
      )}
    </div>
  );
}

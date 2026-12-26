import type { PlayDefinition, PlayWaypoint } from './types';

export const STARTER_PLAYS: PlayDefinition[] = [
  {
    id: 'deep_5_out_logo',
    name: 'Deep 5-Out "Logo Spread"',
    shortName: 'Deep 5-Out',
    category: 'Spread',
    description:
      'Stretched five-out spacing with wings pushed to 28.5 ft deep range, vacating the middle driving lane for downhill attacks, pull-ups, and kick-out bombs.',
    spacingNote: 'Stretches off-ball defenders 24–28 ft out, maximizing Driving Lane Openness.',
    targetHandlerSlot: 0,
    tracks: [
      {
        slotIndex: 0, // PG Handler
        startPos: { x: 25, y: 31.8 },
        waypoints: [
          { pos: { x: 22.5, y: 29.0 }, action: 'spot', waitSec: 0.7, label: 'Size-Up' },
          { pos: { x: 24.5, y: 21.8 }, action: 'drive', waitSec: 0.9, label: 'Attack Gap' },
          { pos: { x: 25.0, y: 12.2 }, action: 'drive', waitSec: 0.7, label: 'Rim / Kick' },
        ],
      },
      {
        slotIndex: 1, // SG Deep Right Wing (~28.8 ft)
        startPos: { x: 43.2, y: 27.6 },
        waypoints: [
          { pos: { x: 44.0, y: 27.0 }, action: 'deep_spot', waitSec: 1.5, label: '28ft Gravity' },
          { pos: { x: 42.6, y: 24.8 }, action: 'flare', waitSec: 2.0, label: 'Relocate 3' },
        ],
      },
      {
        slotIndex: 2, // SF Deep Left Wing (~28.5 ft)
        startPos: { x: 6.8, y: 27.6 },
        waypoints: [
          { pos: { x: 6.0, y: 27.0 }, action: 'deep_spot', waitSec: 1.6, label: '28ft Gravity' },
          { pos: { x: 8.2, y: 23.6 }, action: 'flare', waitSec: 2.0, label: 'Lift Swing' },
        ],
      },
      {
        slotIndex: 3, // PF Wide Left Corner Spacer
        startPos: { x: 2.6, y: 9.2 },
        waypoints: [
          { pos: { x: 2.5, y: 7.4 }, action: 'spot', waitSec: 1.8, label: 'Hold Corner' },
          { pos: { x: 14.5, y: 9.0 }, action: 'cut', waitSec: 1.0, label: 'Dunker Cut' },
          { pos: { x: 3.0, y: 8.5 }, action: 'flare', waitSec: 1.5, label: 'Reset Corner' },
        ],
      },
      {
        slotIndex: 4, // C Wide Right Corner / Slot Stretch
        startPos: { x: 47.4, y: 9.2 },
        waypoints: [
          { pos: { x: 47.4, y: 8.0 }, action: 'spot', waitSec: 1.4, label: 'Stretch 5' },
          { pos: { x: 44.2, y: 18.8 }, action: 'pop', waitSec: 1.6, label: 'Wing Pop' },
          { pos: { x: 31.0, y: 9.2 }, action: 'cut', waitSec: 1.2, label: 'Crash Glass' },
        ],
      },
    ],
  },
  {
    id: 'horns_pnr_deep_pop',
    name: 'Horns PnR + Deep Pop',
    shortName: 'Horns Pop',
    category: 'PnR',
    description:
      'Twin high elbows with #44 diving hard to the rim while the stretch 5 pops out to a 27.5 ft top-wing 3PT launch and corners lock help defenders.',
    spacingNote: 'Forces the drop big into a 2-on-1 decision between the rim roll and deep pop.',
    targetHandlerSlot: 0,
    tracks: [
      {
        slotIndex: 0, // PG
        startPos: { x: 25, y: 31.5 },
        waypoints: [
          { pos: { x: 22.8, y: 27.2 }, action: 'spot', waitSec: 0.9, label: 'Wait Screen' },
          { pos: { x: 16.5, y: 22.2 }, action: 'drive', waitSec: 0.8, label: 'Turn Corner' },
          { pos: { x: 19.5, y: 14.5 }, action: 'drive', waitSec: 0.9, label: 'Pull-Up / Hit' },
        ],
      },
      {
        slotIndex: 1, // SG Deep Corner
        startPos: { x: 46.8, y: 8.8 },
        waypoints: [
          { pos: { x: 46.2, y: 11.2 }, action: 'spot', waitSec: 1.5, label: 'Hold Tag' },
          { pos: { x: 43.0, y: 24.8 }, action: 'flare', waitSec: 2.0, label: 'Deep Lift' },
        ],
      },
      {
        slotIndex: 2, // SF Left Corner Spacer
        startPos: { x: 3.2, y: 8.8 },
        waypoints: [
          { pos: { x: 3.4, y: 10.5 }, action: 'spot', waitSec: 1.8, label: 'Corner 3' },
          { pos: { x: 7.5, y: 25.2 }, action: 'flare', waitSec: 1.8, label: 'Deep Drift' },
        ],
      },
      {
        slotIndex: 3, // PF High Left Elbow -> Screener & Rim Roll
        startPos: { x: 18.2, y: 21.0 },
        waypoints: [
          { pos: { x: 21.2, y: 26.8 }, action: 'screen', waitSec: 0.9, screenDir: 0, label: 'Ball Screen' },
          { pos: { x: 24.2, y: 10.4 }, action: 'roll', waitSec: 1.4, label: 'Hard Roll' },
        ],
      },
      {
        slotIndex: 4, // C High Right Elbow -> Deep Pop
        startPos: { x: 31.8, y: 21.0 },
        waypoints: [
          { pos: { x: 33.5, y: 23.0 }, action: 'spot', waitSec: 0.9, label: 'Hold Elbow' },
          { pos: { x: 33.0, y: 31.4 }, action: 'pop', waitSec: 2.2, label: 'Deep Pop 27ft' },
        ],
      },
    ],
  },
  {
    id: 'spain_pnr_flare',
    name: 'Spain PnR (Stack Flare)',
    shortName: 'Spain PnR',
    category: 'Action',
    description:
      'High ball screen coupled with a back-screen on the drop big in the lane. The back-screener flares out to a wide-open 27.5 ft right wing 3PT look.',
    spacingNote: 'Directly punishes Drop / Pack Paint defenses with layered screen gravity.',
    targetHandlerSlot: 0,
    tracks: [
      {
        slotIndex: 0, // PG
        startPos: { x: 21.5, y: 31.2 },
        waypoints: [
          { pos: { x: 20.5, y: 27.2 }, action: 'spot', waitSec: 0.8, label: 'Reject/Wait' },
          { pos: { x: 27.0, y: 23.0 }, action: 'drive', waitSec: 0.9, label: 'Snake Middle' },
          { pos: { x: 25.0, y: 15.0 }, action: 'drive', waitSec: 0.8, label: 'Read Stack' },
        ],
      },
      {
        slotIndex: 1, // SG Stack Back-screener -> Deep Flare
        startPos: { x: 27.5, y: 15.5 },
        waypoints: [
          { pos: { x: 25.2, y: 15.0 }, action: 'screen', waitSec: 1.0, screenDir: 1.57, label: 'Back-Screen' },
          { pos: { x: 42.0, y: 26.8 }, action: 'flare', waitSec: 2.2, label: 'Flare 27.5ft' },
        ],
      },
      {
        slotIndex: 2, // SF Deep Weak-Side Wing
        startPos: { x: 6.2, y: 24.5 },
        waypoints: [
          { pos: { x: 5.5, y: 26.8 }, action: 'deep_spot', waitSec: 2.0, label: 'Deep Wing' },
          { pos: { x: 4.5, y: 13.5 }, action: 'spot', waitSec: 1.5, label: 'Drift Corner' },
        ],
      },
      {
        slotIndex: 3, // PF Corner Spacer
        startPos: { x: 46.8, y: 8.6 },
        waypoints: [
          { pos: { x: 46.5, y: 8.4 }, action: 'spot', waitSec: 2.4, label: 'Pin Low Man' },
          { pos: { x: 35.0, y: 9.0 }, action: 'cut', waitSec: 1.2, label: 'Dunker Read' },
        ],
      },
      {
        slotIndex: 4, // C High Ball Screen -> Rim Dive
        startPos: { x: 28.0, y: 23.0 },
        waypoints: [
          { pos: { x: 23.8, y: 27.2 }, action: 'screen', waitSec: 0.9, screenDir: 0.2, label: 'High Pick' },
          { pos: { x: 25.2, y: 8.6 }, action: 'roll', waitSec: 1.6, label: 'Lob Dive' },
        ],
      },
    ],
  },
  {
    id: 'compact_4_out_1_in',
    name: 'Compact 4-Out-1-In (Control)',
    shortName: 'Compact 4-1',
    category: 'Baseline',
    description:
      'Traditional tighter half-court set with wings hugging the standard arc and a big parked on the low block. Useful as an A/B control against Deep 5-Out.',
    spacingNote: 'Baseline control: tighter wings and low-block big crowd driving corridors.',
    targetHandlerSlot: 0,
    tracks: [
      {
        slotIndex: 0, // PG
        startPos: { x: 25, y: 26.8 },
        waypoints: [
          { pos: { x: 24.0, y: 25.0 }, action: 'spot', waitSec: 0.9, label: 'Entry Look' },
          { pos: { x: 22.0, y: 18.2 }, action: 'drive', waitSec: 0.9, label: 'Probe Lane' },
        ],
      },
      {
        slotIndex: 1, // SG Tight Right Wing
        startPos: { x: 39.2, y: 21.8 },
        waypoints: [
          { pos: { x: 39.0, y: 20.5 }, action: 'spot', waitSec: 2.0, label: 'Arc Wing' },
          { pos: { x: 35.5, y: 17.5 }, action: 'cut', waitSec: 1.2, label: 'Curl Mid' },
        ],
      },
      {
        slotIndex: 2, // SF Tight Left Wing
        startPos: { x: 10.8, y: 21.8 },
        waypoints: [
          { pos: { x: 11.2, y: 20.2 }, action: 'spot', waitSec: 2.0, label: 'Arc Wing' },
          { pos: { x: 13.5, y: 17.5 }, action: 'spot', waitSec: 1.4, label: 'Pinch Slot' },
        ],
      },
      {
        slotIndex: 3, // PF High Elbow / Short Corner
        startPos: { x: 32.5, y: 13.5 },
        waypoints: [
          { pos: { x: 31.2, y: 12.0 }, action: 'spot', waitSec: 1.8, label: 'Short Corner' },
          { pos: { x: 28.5, y: 16.2 }, action: 'pop', waitSec: 1.4, label: 'Mid Elbow' },
        ],
      },
      {
        slotIndex: 4, // C Low Block Post
        startPos: { x: 18.0, y: 8.6 },
        waypoints: [
          { pos: { x: 18.8, y: 8.2 }, action: 'spot', waitSec: 2.2, label: 'Post Seal' },
          { pos: { x: 21.5, y: 9.2 }, action: 'roll', waitSec: 1.6, label: 'Duck-In' },
        ],
      },
    ],
  },
];

const CUSTOM_PLAYS_STORAGE_KEY = 'cu_sim_custom_plays_v1';

export function clonePlay(play: PlayDefinition): PlayDefinition {
  return {
    ...play,
    tracks: play.tracks.map((t) => ({
      slotIndex: t.slotIndex,
      startPos: { ...t.startPos },
      waypoints: t.waypoints.map((w: PlayWaypoint) => ({
        ...w,
        pos: { ...w.pos },
      })),
    })),
  };
}

export function loadCustomPlays(): PlayDefinition[] {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return [];
    const raw = window.localStorage.getItem(CUSTOM_PLAYS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((p) => p && typeof p.id === 'string' && Array.isArray(p.tracks) && p.tracks.length === 5);
  } catch {
    return [];
  }
}

export function saveCustomPlays(plays: PlayDefinition[]): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    window.localStorage.setItem(CUSTOM_PLAYS_STORAGE_KEY, JSON.stringify(plays));
  } catch {
    // ignore storage quota errors
  }
}

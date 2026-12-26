import { useState } from 'react';
import {
  Camera,
  Download,
  ExternalLink,
  Film,
  Shield,
  SlidersHorizontal,
  Sparkles,
  SunMedium,
  Trophy,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { Camera3DMode, DefenseScheme, RulesMode, SavedLineupPreset, VenueTheme } from '../engine3d/types';
import { OPPONENT_SQUADS } from '../engine3d/roster';

export type App3DTab = 'play' | 'roster';

interface TopBar3DProps {
  activeTab: App3DTab;
  onTabChange: (t: App3DTab) => void;
  venueTheme: VenueTheme;
  onVenueChange: (v: VenueTheme) => void;
  cameraMode: Camera3DMode;
  onCameraChange: (c: Camera3DMode) => void;
  rulesMode: RulesMode;
  onRulesChange: (r: RulesMode) => void;
  defenseScheme: DefenseScheme;
  onDefenseChange: (d: DefenseScheme) => void;
  twoWayMode: boolean;
  onToggleTwoWay: () => void;
  lineupPresets: SavedLineupPreset[];
  activeLineupKey: string;
  onLoadPreset: (p: SavedLineupPreset) => void;
  muted: boolean;
  onToggleMute: () => void;
  onExportCourtGlb: () => void;
  targetScore: number;
  onTargetScoreChange: (t: number) => void;
  showNameplates: boolean;
  onToggleNameplates: () => void;
  onSelectFeaturedMatch: (match: 'park_run' | 'park_vs_cu' | 'cu_vs_park') => void;
}

const CAM_CYCLE: Camera3DMode[] = ['2k_low', 'broadcast_3d', 'courtside'];
const CAM_LABEL: Record<Camera3DMode, string> = {
  '2k_low': '2K',
  broadcast_3d: 'TV',
  courtside: 'Park',
};

export function TopBar3D({
  activeTab,
  onTabChange,
  venueTheme,
  onVenueChange,
  cameraMode,
  onCameraChange,
  rulesMode,
  onRulesChange,
  defenseScheme,
  onDefenseChange,
  twoWayMode,
  onToggleTwoWay,
  lineupPresets,
  activeLineupKey,
  onLoadPreset,
  muted,
  onToggleMute,
  onExportCourtGlb,
  targetScore,
  onTargetScoreChange,
  showNameplates,
  onToggleNameplates,
  onSelectFeaturedMatch,
}: TopBar3DProps) {
  const [showDrawer, setShowDrawer] = useState(false);
  const showDevTools =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('dev') === '1';
  const opp = OPPONENT_SQUADS[defenseScheme];

  const cycleCam = () => {
    const idx = CAM_CYCLE.indexOf(cameraMode);
    onCameraChange(CAM_CYCLE[(idx + 1) % CAM_CYCLE.length]);
  };

  return (
    <header className="relative z-30 shrink-0 border-b border-slate-800/90 bg-[#0b1322]/95 backdrop-blur-md">
      {/* Ultra-compact 44px bar shared smoothly on Pixel 10 Pro and desktop */}
      <div className="flex h-11 items-center justify-between gap-1.5 px-2 sm:px-3">
        <div className="flex min-w-0 items-center gap-1.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-gradient-to-br from-emerald-600 to-teal-800 ring-1 ring-amber-300/60">
            <span className="font-display text-xs font-extrabold leading-none text-white">3D</span>
          </div>
          <nav className="flex items-center gap-0.5 rounded-lg border border-slate-800 bg-slate-900/90 p-0.5">
            <button
              onClick={() => onTabChange('play')}
              className={`rounded-md px-2 py-1 text-[11px] font-bold transition ${
                activeTab === 'play' ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Play
            </button>
            <button
              onClick={() => onTabChange('roster')}
              className={`flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-bold transition ${
                activeTab === 'roster' ? 'bg-sky-500 text-slate-950' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Users className="hidden h-3 w-3 sm:inline" />
              <span>Roster</span>
            </button>
          </nav>
        </div>

        {/* Always-Visible Two-Segment Outdoor Park / Indoor 2K Switcher! */}
        <div
          className="flex shrink-0 items-center rounded-lg border border-slate-700 bg-slate-900/95 p-0.5"
          role="group"
          aria-label="Court Venue"
        >
          <button
            onClick={() => onVenueChange('campbell_park')}
            className={`flex h-6 items-center gap-1 rounded-md px-2 text-[10px] font-extrabold transition ${
              venueTheme === 'campbell_park'
                ? 'bg-emerald-500 text-slate-950 shadow-sm shadow-emerald-900/50'
                : 'text-slate-400 hover:text-emerald-200'
            }`}
            title="Outdoor Campbell Park Court (Daylight + Chain Net)"
          >
            <SunMedium className="h-3 w-3" />
            <span>Park</span>
          </button>
          <button
            onClick={() => onVenueChange('majestic_hardwood')}
            className={`flex h-6 items-center gap-1 rounded-md px-2 text-[10px] font-extrabold transition ${
              venueTheme === 'majestic_hardwood'
                ? 'bg-red-600 text-white shadow-sm shadow-red-900/50'
                : 'text-slate-400 hover:text-red-200'
            }`}
            title="Indoor Majestic 2K Arena"
          >
            <Trophy className="h-3 w-3" />
            <span>2K</span>
          </button>
        </div>

        {/* Right Quick Controls */}
        <div className="flex shrink-0 items-center gap-1">
          <button
            onClick={cycleCam}
            className="flex h-7 items-center gap-1 rounded-md border border-slate-700 bg-slate-900/90 px-2 text-[10px] font-bold text-amber-200"
            title="Cycle 3D camera angle (2K Low / Broadcast TV / Park Courtside)"
          >
            <Camera className="h-3 w-3 text-amber-400" />
            <span>{CAM_LABEL[cameraMode]}</span>
          </button>

          <button
            onClick={onToggleMute}
            className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-800 bg-slate-900/90 text-slate-300"
            title={muted ? 'Unmute audio SFX' : 'Mute audio SFX'}
          >
            {muted ? <VolumeX className="h-3.5 w-3.5 text-slate-500" /> : <Volume2 className="h-3.5 w-3.5 text-emerald-400" />}
          </button>

          <button
            onClick={() => setShowDrawer((s) => !s)}
            className={`flex h-7 w-7 items-center justify-center rounded-md border transition ${
              showDrawer
                ? 'border-amber-400/70 bg-amber-500/20 text-amber-200'
                : 'border-slate-800 bg-slate-900/90 text-slate-300'
            }`}
            aria-label="Toggle 3D options"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Collapsible Options Drawer */}
      {showDrawer && (
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 bg-slate-950/95 px-3 py-2 text-[11px]">
          {/* Featured 1-Tap Matchups */}
          <div className="flex w-full flex-wrap items-center gap-1.5 pb-1 border-b border-slate-800/80">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Matchups:</span>
            <button
              onClick={() => {
                onSelectFeaturedMatch('park_run');
                setShowDrawer(false);
              }}
              className="rounded-md border border-emerald-500/50 bg-emerald-600/20 px-2 py-1 font-bold text-emerald-100 hover:bg-emerald-600/35"
            >
              🌳 All-Park 5v5
            </button>
            <button
              onClick={() => {
                onSelectFeaturedMatch('park_vs_cu');
                setShowDrawer(false);
              }}
              className="rounded-md border border-amber-500/50 bg-amber-600/20 px-2 py-1 font-bold text-amber-100 hover:bg-amber-600/35"
            >
              ⚔️ Park Crew vs CU
            </button>
            <button
              onClick={() => {
                onSelectFeaturedMatch('cu_vs_park');
                setShowDrawer(false);
              }}
              className="rounded-md border border-red-500/50 bg-red-600/20 px-2 py-1 font-bold text-red-100 hover:bg-red-600/35"
            >
              🏆 CU vs Park Crew
            </button>
          </div>

          <button
            onClick={onToggleTwoWay}
            className={`rounded-md border px-2 py-1 font-bold ${
              twoWayMode
                ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-200'
                : 'border-slate-700 bg-slate-900 text-slate-300'
            }`}
          >
            {twoWayMode ? 'Two-Way 5v5 ON' : 'Offense Only'}
          </button>

          <button
            onClick={onToggleNameplates}
            className={`rounded-md border px-2 py-1 font-bold ${
              showNameplates
                ? 'border-emerald-400/60 bg-emerald-500/20 text-emerald-200'
                : 'border-slate-700 bg-slate-900 text-slate-400'
            }`}
          >
            Names {showNameplates ? 'ON' : 'OFF'}
          </button>

          <div className="flex items-center gap-0.5 rounded-md border border-slate-700 bg-slate-900 p-0.5">
            <span className="px-1 text-[9px] font-bold text-slate-400">TO:</span>
            {[11, 15, 21, 0].map((val) => (
              <button
                key={val}
                onClick={() => onTargetScoreChange(val)}
                className={`rounded px-1.5 py-0.5 font-mono-num text-[10px] font-bold ${
                  targetScore === val ? 'bg-amber-500 text-slate-950' : 'text-slate-300'
                }`}
              >
                {val === 0 ? '∞' : val}
              </button>
            ))}
          </div>

          <button
            onClick={() => onRulesChange(rulesMode === 'park_1_2' ? 'majestic_2_3' : 'park_1_2')}
            className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono-num font-semibold text-amber-200"
          >
            <Sparkles className="h-3 w-3 text-amber-400" />
            {rulesMode === 'park_1_2' ? 'Park 1s/2s' : '2s/3s'}
          </button>

          <div className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2 py-1">
            <Shield className="h-3.5 w-3.5 shrink-0" style={{ color: opp.accentColor }} />
            <select
              value={defenseScheme}
              onChange={(e) => onDefenseChange(e.target.value as DefenseScheme)}
              className="bg-transparent font-semibold text-slate-200 outline-none"
            >
              <option value="park_ogs" className="bg-slate-900">Park OGs (Timor / Kevin / Vacarl)</option>
              <option value="campbell_united" className="bg-slate-900">Campbell United (Evan / Adam / Christian)</option>
              <option value="park_crew" className="bg-slate-900">Park Crew (Josh / Donnie / Mo / Spider)</option>
              <option value="man_balanced" className="bg-slate-900">Balanced Man (Calabreezees)</option>
              <option value="drop_pack" className="bg-slate-900">Drop Paint (Latto)</option>
              <option value="switch_pressure" className="bg-slate-900">Switch Pressure (Misfits)</option>
              <option value="zone_23" className="bg-slate-900">2-3 Zone (Treez)</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            {lineupPresets.map((p) => {
              const active = p.playerIds.join('|') === activeLineupKey;
              return (
                <button
                  key={p.id}
                  onClick={() => onLoadPreset(p)}
                  className={`rounded-md border px-2 py-1 font-semibold ${
                    active
                      ? 'border-emerald-400/70 bg-emerald-500/20 text-emerald-100'
                      : 'border-slate-800 bg-slate-900 text-slate-300'
                  }`}
                >
                  {p.badge}: {p.name}
                </button>
              );
            })}
          </div>

          {showDevTools && (
            <>
              <button
                onClick={onExportCourtGlb}
                className="flex items-center gap-1 rounded-md border border-indigo-500/45 bg-indigo-600/20 px-2 py-1 font-semibold text-indigo-200 hover:bg-indigo-600/35"
                title="Export live 3D court as .glb for Unity 6 URP"
              >
                <Download className="h-3 w-3" />
                <span>Export Court .glb</span>
              </button>

              <a
                href="https://campbell-united-sim-615717094211.us-central1.run.app"
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-1 font-semibold text-amber-200"
              >
                <ExternalLink className="h-3 w-3" />
                <span>2.5D Sim ↗</span>
              </a>

              <a
                href="https://bball-film-room-615717094211.us-central1.run.app"
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 rounded-md border border-red-500/40 bg-red-600/15 px-2 py-1 font-semibold text-red-200"
              >
                <Film className="h-3 w-3 text-red-400" />
                <span>Film ↗</span>
              </a>
            </>
          )}
        </div>
      )}
    </header>
  );
}

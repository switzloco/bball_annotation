import { useState } from 'react';
import {
  ClipboardList,
  Film,
  Gamepad2,
  Shield,
  SlidersHorizontal,
  Sparkles,
  SunMedium,
  Trophy,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { DefenseScheme, RulesMode, VenueTheme } from '../engine/types';
import { OPPONENT_SQUADS } from '../engine/roster';

export type AppTab = 'play' | 'lab' | 'roster';

interface TopBarProps {
  activeTab: AppTab;
  onTabChange: (tab: AppTab) => void;
  venueTheme: VenueTheme;
  onVenueChange: (v: VenueTheme) => void;
  rulesMode: RulesMode;
  onRulesChange: (r: RulesMode) => void;
  defenseScheme: DefenseScheme;
  onDefenseChange: (d: DefenseScheme) => void;
  muted: boolean;
  onToggleMute: () => void;
}

const DEFENSE_OPTIONS: { id: DefenseScheme; label: string }[] = [
  { id: 'man_balanced', label: 'Balanced Man (Calabreezees)' },
  { id: 'drop_pack', label: 'Drop / Pack Paint (Latto)' },
  { id: 'switch_pressure', label: 'Switch Pressure (Misfits)' },
  { id: 'zone_23', label: '2-3 Zone (Treez)' },
  { id: 'park_crew', label: 'Park Crew (Mo / Donnie / Spider)' },
];

export function TopBar({
  activeTab,
  onTabChange,
  venueTheme,
  onVenueChange,
  rulesMode,
  onRulesChange,
  defenseScheme,
  onDefenseChange,
  muted,
  onToggleMute,
}: TopBarProps) {
  const [showMobileMenu, setShowMobileMenu] = useState(false);
  const opp = OPPONENT_SQUADS[defenseScheme];

  return (
    <header className="border-b border-slate-800/90 bg-[#0b101d]/95 backdrop-blur-md">
      {/* Ultra-compact single row on mobile (< lg) — 44px tall to maximize game space! */}
      <div className="flex h-11 items-center justify-between gap-1.5 px-2 lg:hidden">
        <div className="flex min-w-0 items-center gap-1.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-gradient-to-br from-red-600 to-red-800 ring-1 ring-amber-400/40">
            <span className="font-display text-sm font-extrabold leading-none text-white">CU</span>
          </div>
          <nav className="flex items-center gap-0.5 rounded-lg border border-slate-800 bg-slate-900/90 p-0.5">
            <button
              onClick={() => onTabChange('play')}
              className={`rounded-md px-2 py-1 text-[11px] font-bold transition ${
                activeTab === 'play' ? 'bg-red-600 text-white' : 'text-slate-400'
              }`}
            >
              Play
            </button>
            <button
              onClick={() => onTabChange('lab')}
              className={`rounded-md px-2 py-1 text-[11px] font-bold transition ${
                activeTab === 'lab' ? 'bg-amber-500 text-slate-950' : 'text-slate-400'
              }`}
            >
              Lab
            </button>
            <button
              onClick={() => onTabChange('roster')}
              className={`rounded-md px-2 py-1 text-[11px] font-bold transition ${
                activeTab === 'roster' ? 'bg-sky-500 text-slate-950' : 'text-slate-400'
              }`}
            >
              Roster
            </button>
          </nav>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          <div
            className="flex h-7 items-center rounded-md border border-slate-700 bg-slate-900/95 p-0.5"
            role="group"
            aria-label="Court Venue"
          >
            <button
              onClick={() => onVenueChange('campbell_park')}
              className={`flex h-6 items-center gap-0.5 rounded px-1.5 text-[10px] font-extrabold transition ${
                venueTheme === 'campbell_park'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'text-slate-400 hover:text-emerald-200'
              }`}
              title="Outdoor Campbell Park Court"
            >
              <SunMedium className="h-3 w-3" />
              <span>Park</span>
            </button>
            <button
              onClick={() => onVenueChange('majestic_hardwood')}
              className={`flex h-6 items-center gap-0.5 rounded px-1.5 text-[10px] font-extrabold transition ${
                venueTheme === 'majestic_hardwood'
                  ? 'bg-red-600 text-white'
                  : 'text-slate-400 hover:text-red-200'
              }`}
              title="Indoor Majestic 2K Arena"
            >
              <Trophy className="h-3 w-3" />
              <span>2K</span>
            </button>
          </div>

          <button
            onClick={onToggleMute}
            className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-800 bg-slate-900/90 text-slate-300"
            title={muted ? 'Unmute audio SFX' : 'Mute audio SFX'}
          >
            {muted ? (
              <VolumeX className="h-3.5 w-3.5 text-slate-500" />
            ) : (
              <Volume2 className="h-3.5 w-3.5 text-emerald-400" />
            )}
          </button>

          <button
            onClick={() => setShowMobileMenu((s) => !s)}
            className={`flex h-7 w-7 items-center justify-center rounded-md border transition ${
              showMobileMenu
                ? 'border-amber-400/70 bg-amber-500/20 text-amber-200'
                : 'border-slate-800 bg-slate-900/90 text-slate-300'
            }`}
            aria-label="Toggle game options"
            title="Options (Defense, Rules, Film Room)"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Collapsible Mobile Options Drawer */}
      {showMobileMenu && (
        <div className="flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 bg-slate-950/95 px-2.5 py-2 lg:hidden">
          <button
            onClick={() =>
              onRulesChange(rulesMode === 'majestic_2_3' ? 'park_1_2' : 'majestic_2_3')
            }
            className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 font-mono-num text-[11px] font-semibold text-slate-200"
          >
            <Sparkles className="h-3 w-3 text-amber-400" />
            {rulesMode === 'majestic_2_3' ? '2s/3s' : '1s/2s'}
          </button>

          <div className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2 py-1">
            <Shield className="h-3.5 w-3.5 shrink-0" style={{ color: opp.accentColor }} />
            <select
              value={defenseScheme}
              onChange={(e) => onDefenseChange(e.target.value as DefenseScheme)}
              className="w-full min-w-0 bg-transparent text-[11px] font-medium text-slate-200 outline-none"
              aria-label="Opponent defensive scheme"
            >
              {DEFENSE_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id} className="bg-slate-900 text-slate-100">
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <a
            href="https://bball-film-room-615717094211.us-central1.run.app"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 rounded-md border border-red-500/35 bg-red-600/15 px-2 py-1 text-[11px] font-semibold text-red-200"
          >
            <Film className="h-3.5 w-3.5 text-red-400" />
            <span>Film ↗</span>
          </a>

          <a
            href="https://campbell-united-3d-615717094211.us-central1.run.app"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-600/20 px-2 py-1 text-[11px] font-bold text-emerald-200"
          >
            <span>3D Park ↗</span>
          </a>
        </div>
      )}

      {/* Full Desktop Bar (lg+) */}
      <div className="hidden items-center justify-between gap-3 px-4 py-2.5 lg:flex">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-red-600 to-red-800 shadow-md shadow-red-900/40 ring-1 ring-amber-400/40">
            <span className="font-display text-lg font-extrabold tracking-tight text-white">CU</span>
          </div>
          <div className="leading-tight">
            <div className="flex items-center gap-2">
              <h1 className="font-display text-xl font-extrabold tracking-wide text-white uppercase">
                Campbell United <span className="text-amber-400">Sim</span>
              </h1>
              <span className="rounded-full border border-red-500/35 bg-red-500/15 px-2 py-0.5 font-mono-num text-[10px] font-semibold text-red-300">
                5v5 MOBILE + 2K
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              Majestic 2K Hardwood × Campbell Park Pickup Strategy Engine
            </p>
          </div>
        </div>

        <nav className="flex items-center gap-1 rounded-xl border border-slate-800 bg-slate-900/90 p-1">
          <button
            onClick={() => onTabChange('play')}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
              activeTab === 'play'
                ? 'bg-red-600 text-white shadow-sm shadow-red-900/50'
                : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'
            }`}
          >
            <Gamepad2 className="h-3.5 w-3.5" />
            <span>Play Court</span>
          </button>
          <button
            onClick={() => onTabChange('lab')}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
              activeTab === 'lab'
                ? 'bg-amber-500 text-slate-950 shadow-sm shadow-amber-900/40'
                : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'
            }`}
          >
            <ClipboardList className="h-3.5 w-3.5" />
            <span>Playbook &amp; Sim Lab</span>
          </button>
          <button
            onClick={() => onTabChange('roster')}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
              activeTab === 'roster'
                ? 'bg-sky-500 text-slate-950 shadow-sm shadow-sky-900/40'
                : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'
            }`}
          >
            <Users className="h-3.5 w-3.5" />
            <span>Roster &amp; Ratings</span>
          </button>
        </nav>

        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900/80 p-0.5 text-[11px]">
            <button
              onClick={() => onVenueChange('majestic_hardwood')}
              className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                venueTheme === 'majestic_hardwood'
                  ? 'bg-red-700/90 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Trophy className="h-3 w-3" />
              <span>Majestic 2K</span>
            </button>
            <button
              onClick={() => onVenueChange('campbell_park')}
              className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                venueTheme === 'campbell_park'
                  ? 'bg-emerald-700/90 text-white'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <SunMedium className="h-3 w-3" />
              <span>Campbell Park</span>
            </button>
          </div>

          <button
            onClick={() =>
              onRulesChange(rulesMode === 'majestic_2_3' ? 'park_1_2' : 'majestic_2_3')
            }
            className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 font-mono-num text-[11px] font-semibold text-slate-200 hover:border-slate-700 hover:bg-slate-800"
          >
            <Sparkles className="h-3 w-3 text-amber-400" />
            {rulesMode === 'majestic_2_3' ? '2s / 3s' : 'Park 1s / 2s'}
          </button>

          <div className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2 py-1">
            <Shield className="h-3.5 w-3.5 shrink-0" style={{ color: opp.accentColor }} />
            <select
              value={defenseScheme}
              onChange={(e) => onDefenseChange(e.target.value as DefenseScheme)}
              className="bg-transparent text-[11px] font-medium text-slate-200 outline-none"
              aria-label="Opponent defensive scheme"
            >
              {DEFENSE_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id} className="bg-slate-900 text-slate-100">
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <a
            href="https://campbell-united-3d-615717094211.us-central1.run.app"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 rounded-lg border border-emerald-500/45 bg-emerald-600/20 px-2.5 py-1.5 text-[11px] font-bold text-emerald-200 transition hover:bg-emerald-600/35 hover:text-white"
            title="Launch true 3D Campbell Park & Majestic 2K WebGL Game"
          >
            <span>3D Park ↗</span>
          </a>

          <a
            href="https://bball-film-room-615717094211.us-central1.run.app"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 rounded-lg border border-red-500/35 bg-red-600/15 px-2.5 py-1.5 text-[11px] font-semibold text-red-200 transition hover:border-red-400/60 hover:bg-red-600/25 hover:text-white"
            title="Open Campbell United Film Room & Scouting Hub"
          >
            <Film className="h-3.5 w-3.5 text-red-400" />
            <span>Film Room ↗</span>
          </a>

          <button
            onClick={onToggleMute}
            className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-700 hover:text-white"
            title={muted ? 'Unmute audio SFX' : 'Mute audio SFX'}
          >
            {muted ? (
              <VolumeX className="h-4 w-4 text-slate-500" />
            ) : (
              <Volume2 className="h-4 w-4 text-emerald-400" />
            )}
          </button>
        </div>
      </div>
    </header>
  );
}

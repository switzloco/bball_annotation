import { Activity, Eye, Flame, Play, RotateCcw, Target, Users } from 'lucide-react';
import type {
  CameraMode,
  OverlayConfig,
  PlayDefinition,
  PlayLogEntry,
  PlayerSessionStat,
  PossessionTelemetry,
  SavedLineupPreset,
} from '../engine/types';

interface PlayModeSidebarProps {
  telemetry: PossessionTelemetry;
  plays: PlayDefinition[];
  activePlayId: string;
  onCallPlay: (play: PlayDefinition) => void;
  lineupPresets: SavedLineupPreset[];
  startingFiveIds: string[];
  onLoadLineupPreset: (preset: SavedLineupPreset) => void;
  cameraMode: CameraMode;
  onCameraChange: (m: CameraMode) => void;
  overlays: OverlayConfig;
  onToggleOverlay: (key: keyof OverlayConfig) => void;
  playLog: PlayLogEntry[];
  sessionStats: PlayerSessionStat[];
  onResetScore: () => void;
}

export function PlayModeSidebar({
  telemetry,
  plays,
  activePlayId,
  onCallPlay,
  lineupPresets,
  startingFiveIds,
  onLoadLineupPreset,
  cameraMode,
  onCameraChange,
  overlays,
  onToggleOverlay,
  playLog,
  sessionStats,
  onResetScore,
}: PlayModeSidebarProps) {
  const lane = telemetry.drivingLane;
  const openColor =
    lane.opennessPct >= 62
      ? 'text-emerald-400'
      : lane.opennessPct >= 42
        ? 'text-amber-400'
        : 'text-rose-400';

  const currentKey = startingFiveIds.join('|');

  return (
    <aside className="flex w-full flex-col gap-3 overflow-y-auto lg:w-80 xl:w-[340px]">
      {/* Live Spacing & Gravity Telemetry */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2.5 flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Activity className="h-4 w-4 text-amber-400" />
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              Live Spacing Telemetry
            </h2>
          </div>
          <span className="font-mono-num text-[10px] text-slate-500">REAL-TIME</span>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2 text-center">
            <div className="text-[9px] uppercase tracking-wider text-slate-400">Lane Open</div>
            <div className={`font-mono-num text-lg font-extrabold ${openColor}`}>
              {lane.opennessPct}%
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2 text-center">
            <div className="text-[9px] uppercase tracking-wider text-slate-400">Def Depth</div>
            <div className="font-mono-num text-lg font-extrabold text-sky-300">
              {lane.avgDefenderDistFromRim}
              <span className="text-[10px] font-normal text-slate-400">ft</span>
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2 text-center">
            <div className="text-[9px] uppercase tracking-wider text-slate-400">Gravity</div>
            <div className="font-mono-num text-lg font-extrabold text-amber-400">
              {lane.gravityStretchScore}
            </div>
          </div>
        </div>
        <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
          <span>Paint Defenders: <strong className="text-slate-200">{lane.paintDefenders}</strong></span>
          <span className="max-w-[170px] truncate text-right text-emerald-300/90">
            {telemetry.lastOutcome}
          </span>
        </div>
      </section>

      {/* Active Squad / Custom Roster Switcher */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Users className="h-4 w-4 text-emerald-400" />
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              Active Squad / Roster
            </h2>
          </div>
          <span className="text-[10px] text-slate-500">1-Tap Swap</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {lineupPresets.map((preset) => {
            const isActive = preset.playerIds.join('|') === currentKey;
            return (
              <button
                key={preset.id}
                onClick={() => onLoadLineupPreset(preset)}
                className={`flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold transition ${
                  isActive
                    ? 'border-emerald-400/70 bg-emerald-500/20 text-emerald-100'
                    : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white'
                }`}
              >
                <span className="rounded bg-slate-800/90 px-1 py-0.2 font-mono-num text-[9px] text-amber-300">
                  {preset.badge}
                </span>
                <span className="truncate max-w-[128px]">{preset.name}</span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Quick Play Caller */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Target className="h-4 w-4 text-red-400" />
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              Quick Playbook
            </h2>
          </div>
          <span className="text-[10px] text-slate-500">Press P to run</span>
        </div>
        <div className="grid grid-cols-2 gap-1.5">
          {plays.slice(0, 6).map((play) => {
            const active = play.id === activePlayId;
            return (
              <button
                key={play.id}
                onClick={() => onCallPlay(play)}
                className={`flex items-center justify-between rounded-lg border px-2.5 py-2 text-left transition ${
                  active
                    ? 'border-amber-400/70 bg-amber-500/15 text-amber-200'
                    : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:bg-slate-800/80'
                }`}
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold">{play.shortName}</div>
                  <div className="text-[9px] text-slate-400">{play.category}</div>
                </div>
                <Play className={`h-3 w-3 shrink-0 ${active ? 'text-amber-400' : 'text-slate-500'}`} />
              </button>
            );
          })}
        </div>
      </section>

      {/* Camera & Visual Overlays */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Eye className="h-4 w-4 text-sky-400" />
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              View &amp; Overlays
            </h2>
          </div>
          <div className="flex rounded-md border border-slate-700 bg-slate-950 p-0.5 text-[10px]">
            <button
              onClick={() => onCameraChange('broadcast_25d')}
              className={`rounded px-1.5 py-0.5 font-semibold ${
                cameraMode === 'broadcast_25d' ? 'bg-slate-700 text-white' : 'text-slate-400'
              }`}
            >
              2.5D
            </button>
            <button
              onClick={() => onCameraChange('tactical_2d')}
              className={`rounded px-1.5 py-0.5 font-semibold ${
                cameraMode === 'tactical_2d' ? 'bg-slate-700 text-white' : 'text-slate-400'
              }`}
            >
              2D
            </button>
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['showGravity', 'Gravity Auras'],
              ['showDrivingLane', 'Driving Lane'],
              ['showPlayArt', 'Play Art'],
              ['showDeepRings', '26/30ft Arcs'],
              ['showShotChart', 'Live Shots'],
              ['showPlayerNames', 'Tags'],
            ] as [keyof OverlayConfig, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => onToggleOverlay(key)}
              className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                overlays[key]
                  ? 'border-sky-500/60 bg-sky-500/20 text-sky-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      {/* Session Box Score */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Flame className="h-4 w-4 text-orange-400" />
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              Live Box Score
            </h2>
          </div>
          <button
            onClick={onResetScore}
            className="flex items-center gap-1 rounded-md border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400 hover:text-white"
          >
            <RotateCcw className="h-2.5 w-2.5" />
            Reset
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-slate-800 text-left text-[10px] uppercase tracking-wider text-slate-500">
                <th className="py-1">Player</th>
                <th className="py-1 text-right">PTS</th>
                <th className="py-1 text-right">FG</th>
                <th className="py-1 text-right">3PT</th>
                <th className="py-1 text-right">AST</th>
              </tr>
            </thead>
            <tbody className="font-mono-num">
              {sessionStats.map((st) => (
                <tr key={st.playerId} className="border-b border-slate-800/40 last:border-0">
                  <td className="py-1 font-sans text-slate-200">
                    <span className="mr-1 font-mono-num text-[10px] text-red-400">#{st.jersey}</span>
                    {st.name}
                  </td>
                  <td className="py-1 text-right font-bold text-white">{st.pts}</td>
                  <td className="py-1 text-right text-slate-300">
                    {st.fgm}/{st.fga}
                  </td>
                  <td className="py-1 text-right text-amber-300">
                    {st.threePm}/{st.threePa}
                  </td>
                  <td className="py-1 text-right text-sky-300">{st.ast}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Play-by-Play Feed */}
      <section className="flex-1 rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <h2 className="mb-2 font-display text-sm font-bold uppercase tracking-wider text-slate-200">
          Possession Log
        </h2>
        <div className="max-h-36 space-y-1 overflow-y-auto pr-1 text-[11px]">
          {playLog.length === 0 ? (
            <p className="text-slate-500">
              Drive with Shift+WASD (or push stick into DRIVE ring), shake defenders with Cross/Step, hold Shoot for green meter, or swap to the Campbell Park Crew!
            </p>
          ) : (
            playLog.map((entry) => (
              <div
                key={entry.id}
                className="flex items-start gap-2 rounded-lg bg-slate-950/60 px-2 py-1"
              >
                <span className="font-mono-num text-[10px] text-slate-500">P{entry.possession}</span>
                <span
                  className={
                    entry.tag === 'deep'
                      ? 'font-semibold text-amber-300'
                      : entry.tag === 'make'
                        ? 'text-emerald-300'
                        : entry.tag === 'miss' || entry.tag === 'defense'
                          ? 'text-rose-300'
                          : 'text-slate-300'
                  }
                >
                  {entry.text}
                </span>
              </div>
            ))
          )}
        </div>
      </section>
    </aside>
  );
}

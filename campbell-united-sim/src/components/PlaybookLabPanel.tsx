import { useState } from 'react';
import {
  BarChart3,
  Edit3,
  FastForward,
  FlaskConical,
  Gamepad2,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  TrendingUp,
} from 'lucide-react';
import { clonePlay } from '../engine/playbook';
import type {
  BatchSimConfig,
  DefenseScheme,
  PlayActionType,
  PlayDefinition,
  RulesMode,
  ShotChartPoint,
  StrategyComparisonResult,
} from '../engine/types';

interface PlaybookLabPanelProps {
  plays: PlayDefinition[];
  activePlay: PlayDefinition;
  onSelectPlay: (play: PlayDefinition) => void;
  onSaveCustomPlay: (play: PlayDefinition) => void;
  onDeleteCustomPlay: (playId: string) => void;
  onRunPlayLive: () => void;
  isPaused: boolean;
  onTogglePause: () => void;
  onStepPlay: () => void;
  onResetPlay: () => void;
  playbackSpeed: number;
  onPlaybackSpeedChange: (speed: number) => void;
  editMode: boolean;
  onToggleEditMode: () => void;
  selectedEditSlot: number;
  onSelectEditSlot: (slot: number) => void;
  rulesMode: RulesMode;
  onRunComparison: (configA: BatchSimConfig, configB: BatchSimConfig) => void;
  comparison: StrategyComparisonResult | null;
  shotChartSource: 'none' | 'a' | 'b';
  onShotChartSourceChange: (src: 'none' | 'a' | 'b') => void;
  isSimulating: boolean;
  lineupNames: { slot: string; jersey: string; name: string }[];
  onPlayMutated: (play: PlayDefinition) => void;
}

const DEFENSE_LABELS: { id: DefenseScheme; label: string }[] = [
  { id: 'man_balanced', label: 'Balanced Man' },
  { id: 'drop_pack', label: 'Drop / Pack Paint' },
  { id: 'switch_pressure', label: 'Switch Pressure' },
  { id: 'zone_23', label: '2-3 Zone' },
  { id: 'park_crew', label: 'Park Crew (Mo/Donnie/Spider)' },
];

const ACTION_TAGS: PlayActionType[] = [
  'deep_spot',
  'flare',
  'pop',
  'screen',
  'roll',
  'drive',
  'cut',
  'spot',
];

function formatDelta(val: number, suffix = '', invert = false): { text: string; cls: string } {
  const positive = invert ? val < 0 : val > 0;
  const zero = Math.abs(val) < 0.005;
  const sign = val > 0 ? '+' : '';
  return {
    text: `${sign}${val}${suffix}`,
    cls: zero ? 'text-slate-400' : positive ? 'text-emerald-400' : 'text-rose-400',
  };
}

export function PlaybookLabPanel({
  plays,
  activePlay,
  onSelectPlay,
  onSaveCustomPlay,
  onDeleteCustomPlay,
  onRunPlayLive,
  isPaused,
  onTogglePause,
  onStepPlay,
  onResetPlay,
  playbackSpeed,
  onPlaybackSpeedChange,
  editMode,
  onToggleEditMode,
  selectedEditSlot,
  onSelectEditSlot,
  rulesMode,
  onRunComparison,
  comparison,
  shotChartSource,
  onShotChartSourceChange,
  isSimulating,
  lineupNames,
  onPlayMutated,
}: PlaybookLabPanelProps) {
  const [subTab, setSubTab] = useState<'runner' | 'sim'>('sim');
  const [customPlayName, setCustomPlayName] = useState('');
  const [possessions, setPossessions] = useState(250);

  const [cfgA, setCfgA] = useState<BatchSimConfig>({
    label: 'Deep 5-Out Logo',
    playId: 'deep_5_out_logo',
    defenseScheme: 'drop_pack',
    deepRangeModifier: 6,
    rulesMode,
    possessions: 250,
  });

  const [cfgB, setCfgB] = useState<BatchSimConfig>({
    label: 'Compact 4-Out-1-In',
    playId: 'compact_4_out_1_in',
    defenseScheme: 'drop_pack',
    deepRangeModifier: -8,
    rulesMode,
    possessions: 250,
  });

  const runPreset = (preset: 'deep_vs_compact' | 'logo_gravity' | 'spain_vs_horns') => {
    let nextA: BatchSimConfig;
    let nextB: BatchSimConfig;
    if (preset === 'deep_vs_compact') {
      nextA = {
        label: 'Deep 5-Out Logo',
        playId: 'deep_5_out_logo',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 6,
        rulesMode,
        possessions,
      };
      nextB = {
        label: 'Compact 4-Out-1-In',
        playId: 'compact_4_out_1_in',
        defenseScheme: 'drop_pack',
        deepRangeModifier: -8,
        rulesMode,
        possessions,
      };
    } else if (preset === 'logo_gravity') {
      nextA = {
        label: 'Logo Gravity (+15)',
        playId: activePlay.id,
        defenseScheme: 'man_balanced',
        deepRangeModifier: 15,
        rulesMode,
        possessions,
      };
      nextB = {
        label: 'Standard Arc (-10)',
        playId: activePlay.id,
        defenseScheme: 'man_balanced',
        deepRangeModifier: -10,
        rulesMode,
        possessions,
      };
    } else {
      nextA = {
        label: 'Spain PnR Flare',
        playId: 'spain_pnr_flare',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 4,
        rulesMode,
        possessions,
      };
      nextB = {
        label: 'Horns Deep Pop',
        playId: 'horns_pnr_deep_pop',
        defenseScheme: 'drop_pack',
        deepRangeModifier: 4,
        rulesMode,
        possessions,
      };
    }
    setCfgA(nextA);
    setCfgB(nextB);
    onRunComparison(nextA, nextB);
  };

  const handleSavePlay = () => {
    const base = clonePlay(activePlay);
    const trimmed = customPlayName.trim() || `${activePlay.shortName} Custom`;
    base.id = `custom_${Date.now()}`;
    base.name = trimmed;
    base.shortName = trimmed.slice(0, 14);
    base.category = 'Custom';
    base.isCustom = true;
    onSaveCustomPlay(base);
    setCustomPlayName('');
  };

  const selectedTrack = activePlay.tracks.find((t) => t.slotIndex === selectedEditSlot);

  const handleAddWaypoint = () => {
    if (!selectedTrack) return;
    const clone = clonePlay(activePlay);
    const tr = clone.tracks.find((t) => t.slotIndex === selectedEditSlot);
    if (!tr) return;
    const last = tr.waypoints[tr.waypoints.length - 1]?.pos ?? tr.startPos;
    tr.waypoints.push({
      pos: { x: Math.min(46, Math.max(4, last.x + 3)), y: Math.min(38, Math.max(6, last.y - 3)) },
      action: 'deep_spot',
      waitSec: 1.2,
      label: 'Step',
    });
    onPlayMutated(clone);
  };

  const handleWaypointActionChange = (wpIdx: number, action: PlayActionType) => {
    const clone = clonePlay(activePlay);
    const tr = clone.tracks.find((t) => t.slotIndex === selectedEditSlot);
    if (!tr || !tr.waypoints[wpIdx]) return;
    tr.waypoints[wpIdx].action = action;
    onPlayMutated(clone);
  };

  const handleRemoveWaypoint = (wpIdx: number) => {
    const clone = clonePlay(activePlay);
    const tr = clone.tracks.find((t) => t.slotIndex === selectedEditSlot);
    if (!tr || tr.waypoints.length <= 1) return;
    tr.waypoints.splice(wpIdx, 1);
    onPlayMutated(clone);
  };

  return (
    <aside className="flex w-full flex-col gap-3 overflow-y-auto lg:w-[400px] xl:w-[450px]">
      {/* Sub-navigation */}
      <div className="flex gap-1 rounded-xl border border-slate-800 bg-slate-900/85 p-1">
        <button
          onClick={() => setSubTab('sim')}
          className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-semibold transition ${
            subTab === 'sim'
              ? 'bg-amber-500 text-slate-950'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <FlaskConical className="h-3.5 w-3.5" />
          <span>Strategy A/B Simulator</span>
        </button>
        <button
          onClick={() => setSubTab('runner')}
          className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-semibold transition ${
            subTab === 'runner'
              ? 'bg-sky-500 text-slate-950'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <Edit3 className="h-3.5 w-3.5" />
          <span>Playbook &amp; Editor</span>
        </button>
      </div>

      {/* Play Selector & Runner Transport (always handy at top) */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
            Active Half-Court Set
          </h2>
          <button
            onClick={onRunPlayLive}
            className="flex items-center gap-1 rounded-lg bg-red-600 px-2.5 py-1 text-[11px] font-bold text-white shadow hover:bg-red-500"
          >
            <Gamepad2 className="h-3 w-3" />
            Run Live
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {plays.map((p) => (
            <button
              key={p.id}
              onClick={() => onSelectPlay(p)}
              className={`group flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition ${
                p.id === activePlay.id
                  ? 'border-amber-400/70 bg-amber-500/15 text-amber-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700'
              }`}
            >
              <span>{p.shortName}</span>
              {p.isCustom && (
                <Trash2
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteCustomPlay(p.id);
                  }}
                  className="ml-0.5 h-3 w-3 text-slate-500 hover:text-rose-400"
                />
              )}
            </button>
          ))}
        </div>

        <p className="mt-2 text-[11px] leading-relaxed text-slate-400">{activePlay.description}</p>

        {/* Playback Transport */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-2.5 py-1.5">
          <div className="flex items-center gap-1">
            <button
              onClick={onTogglePause}
              className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-800 text-slate-100 hover:bg-slate-700"
              title={isPaused ? 'Play' : 'Pause'}
            >
              {isPaused ? <Play className="h-3.5 w-3.5 text-emerald-400" /> : <Pause className="h-3.5 w-3.5" />}
            </button>
            <button
              onClick={onStepPlay}
              className="flex items-center gap-1 rounded-md bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-200 hover:bg-slate-700"
              title="Step forward 0.25s"
            >
              <FastForward className="h-3 w-3" />
              +0.25s
            </button>
            <button
              onClick={onResetPlay}
              className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700"
              title="Reset play"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="flex items-center gap-1 text-[10px]">
            {[0.5, 1, 2].map((sp) => (
              <button
                key={sp}
                onClick={() => onPlaybackSpeedChange(sp)}
                className={`rounded px-1.5 py-0.5 font-mono-num font-bold ${
                  playbackSpeed === sp
                    ? 'bg-sky-500/25 text-sky-300'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {sp}×
              </button>
            ))}
          </div>
        </div>
      </section>

      {subTab === 'runner' ? (
        <section className="flex-1 space-y-3 rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
              Court Play Editor
            </h3>
            <button
              onClick={onToggleEditMode}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                editMode
                  ? 'border-amber-400 bg-amber-500 text-slate-950'
                  : 'border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700'
              }`}
            >
              {editMode ? 'Done Editing' : 'Edit on Court'}
            </button>
          </div>

          <div className="grid grid-cols-5 gap-1">
            {lineupNames.map((p, idx) => (
              <button
                key={p.slot}
                onClick={() => onSelectEditSlot(idx)}
                className={`rounded-lg border px-1.5 py-1.5 text-center text-[10px] transition ${
                  selectedEditSlot === idx
                    ? 'border-sky-400 bg-sky-500/20 text-white'
                    : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                }`}
              >
                <div className="font-mono-num font-bold text-amber-400">{p.slot}</div>
                <div className="truncate font-semibold">#{p.jersey}</div>
              </button>
            ))}
          </div>

          {selectedTrack && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold text-slate-200">
                  {lineupNames[selectedEditSlot]?.slot} #{lineupNames[selectedEditSlot]?.jersey}{' '}
                  {lineupNames[selectedEditSlot]?.name} Waypoints
                </span>
                <button
                  onClick={handleAddWaypoint}
                  className="flex items-center gap-0.5 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300 hover:bg-slate-700"
                >
                  <Plus className="h-3 w-3" />
                  Add Step
                </button>
              </div>
              <div className="space-y-1.5">
                {selectedTrack.waypoints.map((wp, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-900/90 px-2 py-1.5 text-[11px]"
                  >
                    <span className="font-mono-num text-[10px] text-slate-400">#{idx + 1}</span>
                    <select
                      value={wp.action}
                      onChange={(e) =>
                        handleWaypointActionChange(idx, e.target.value as PlayActionType)
                      }
                      className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-200 outline-none"
                    >
                      {ACTION_TAGS.map((tag) => (
                        <option key={tag} value={tag}>
                          {tag.replace('_', ' ')}
                        </option>
                      ))}
                    </select>
                    <span className="font-mono-num text-[10px] text-slate-400">
                      ({wp.pos.x.toFixed(0)}, {wp.pos.y.toFixed(0)})
                    </span>
                    <button
                      onClick={() => handleRemoveWaypoint(idx)}
                      disabled={selectedTrack.waypoints.length <= 1}
                      className="text-slate-500 hover:text-rose-400 disabled:opacity-30"
                      title="Remove waypoint"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Save Custom Play */}
          <div className="flex gap-2">
            <input
              type="text"
              value={customPlayName}
              onChange={(e) => setCustomPlayName(e.target.value)}
              placeholder="Save copy as custom play..."
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-amber-400"
            />
            <button
              onClick={handleSavePlay}
              className="flex items-center gap-1 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-amber-400"
            >
              <Save className="h-3.5 w-3.5" />
              Save
            </button>
          </div>
        </section>
      ) : (
        <div className="flex flex-1 flex-col gap-3">
          {/* Batch Strategy Simulator Controls */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <BarChart3 className="h-4 w-4 text-amber-400" />
                <h3 className="font-display text-sm font-bold uppercase tracking-wider text-slate-200">
                  Batch A/B Strategy Lab
                </h3>
              </div>
              <select
                value={possessions}
                onChange={(e) => {
                  const n = Number(e.target.value);
                  setPossessions(n);
                  setCfgA((prev) => ({ ...prev, possessions: n }));
                  setCfgB((prev) => ({ ...prev, possessions: n }));
                }}
                className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-200"
              >
                {[100, 250, 500, 1000].map((n) => (
                  <option key={n} value={n}>
                    {n} poss
                  </option>
                ))}
              </select>
            </div>

            {/* One-Click Experiments */}
            <div className="mb-2.5 flex flex-wrap gap-1">
              <button
                onClick={() => runPreset('deep_vs_compact')}
                className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/20"
              >
                Deep 5-Out vs Compact
              </button>
              <button
                onClick={() => runPreset('logo_gravity')}
                className="rounded-full border border-sky-500/40 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold text-sky-200 hover:bg-sky-500/20"
              >
                Logo Gravity (+15 vs -10)
              </button>
              <button
                onClick={() => runPreset('spain_vs_horns')}
                className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/20"
              >
                Spain vs Horns
              </button>
            </div>

            {/* Strategy A vs B */}
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              {[
                { title: 'STRATEGY A', cfg: cfgA, setCfg: setCfgA, accent: 'border-amber-500/40' },
                { title: 'STRATEGY B', cfg: cfgB, setCfg: setCfgB, accent: 'border-sky-500/40' },
              ].map(({ title, cfg, setCfg, accent }) => (
                <div key={title} className={`rounded-xl border ${accent} bg-slate-950/70 p-2 space-y-1.5`}>
                  <div className="font-mono-num text-[9px] font-bold tracking-wider text-slate-400">
                    {title}
                  </div>
                  <select
                    value={cfg.playId}
                    onChange={(e) => {
                      const pl = plays.find((p) => p.id === e.target.value);
                      setCfg((prev) => ({
                        ...prev,
                        playId: e.target.value,
                        label: pl ? pl.shortName : prev.label,
                      }));
                    }}
                    className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-[11px] text-slate-100"
                  >
                    {plays.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.shortName}
                      </option>
                    ))}
                  </select>
                  <select
                    value={cfg.defenseScheme}
                    onChange={(e) =>
                      setCfg((prev) => ({ ...prev, defenseScheme: e.target.value as DefenseScheme }))
                    }
                    className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-[10px] text-slate-300"
                  >
                    {DEFENSE_LABELS.map((d) => (
                      <option key={d.id} value={d.id}>
                        vs {d.label}
                      </option>
                    ))}
                  </select>
                  <div className="flex items-center justify-between text-[10px] text-slate-400">
                    <span>Deep Range</span>
                    <span className="font-mono-num font-bold text-amber-300">
                      {cfg.deepRangeModifier >= 0 ? `+${cfg.deepRangeModifier}` : cfg.deepRangeModifier}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={-20}
                    max={20}
                    value={cfg.deepRangeModifier}
                    onChange={(e) =>
                      setCfg((prev) => ({ ...prev, deepRangeModifier: Number(e.target.value) }))
                    }
                    className="cu-slider cu-slider-gold w-full"
                  />
                </div>
              ))}
            </div>

            <button
              onClick={() =>
                onRunComparison(
                  { ...cfgA, rulesMode, possessions },
                  { ...cfgB, rulesMode, possessions }
                )
              }
              disabled={isSimulating}
              className="mt-2.5 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 py-2 text-xs font-extrabold uppercase tracking-wider text-slate-950 shadow-lg shadow-amber-900/30 transition hover:brightness-110 disabled:opacity-60"
            >
              <TrendingUp className="h-4 w-4" />
              {isSimulating ? 'Simulating Possessions...' : `Simulate ${possessions} Possessions Each`}
            </button>
          </section>

          {/* Comparison Results */}
          {comparison && (
            <section className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5">
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-display text-sm font-extrabold text-amber-300">
                    {comparison.insightHeadline}
                  </span>
                  <span className="font-mono-num text-[9px] text-slate-400">
                    {comparison.a.runtimeMs + comparison.b.runtimeMs} ms
                  </span>
                </div>
                <p className="mt-1 text-[11px] leading-snug text-slate-200">
                  {comparison.insightDetail}
                </p>
              </div>

              {/* KPI Grid */}
              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                {[
                  {
                    label: 'Points / Poss',
                    a: comparison.a.ppp.toFixed(3),
                    b: comparison.b.ppp.toFixed(3),
                    delta: formatDelta(comparison.pppDelta),
                  },
                  {
                    label: 'Effective FG%',
                    a: `${comparison.a.efgPct}%`,
                    b: `${comparison.b.efgPct}%`,
                    delta: formatDelta(comparison.efgDelta, '%'),
                  },
                  {
                    label: 'Lane Openness',
                    a: `${comparison.a.avgDrivingLaneOpenness}%`,
                    b: `${comparison.b.avgDrivingLaneOpenness}%`,
                    delta: formatDelta(comparison.opennessDelta, '%'),
                  },
                  {
                    label: 'Def Rim Depth',
                    a: `${comparison.a.avgDefenderDistFromRim}ft`,
                    b: `${comparison.b.avgDefenderDistFromRim}ft`,
                    delta: formatDelta(comparison.defenderDistDelta, 'ft'),
                  },
                  {
                    label: 'Deep 3PT Share',
                    a: `${comparison.a.deepThreeRatePct}%`,
                    b: `${comparison.b.deepThreeRatePct}%`,
                    delta: formatDelta(comparison.deep3RateDelta, '%'),
                  },
                  {
                    label: 'Avg Contest',
                    a: `${comparison.a.avgShotContestPct}%`,
                    b: `${comparison.b.avgShotContestPct}%`,
                    delta: formatDelta(comparison.contestDelta, '%', true),
                  },
                ].map((m) => (
                  <div key={m.label} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                    <div className="flex items-center justify-between text-[10px] text-slate-400">
                      <span>{m.label}</span>
                      <span className={`font-mono-num font-bold ${m.delta.cls}`}>
                        {m.delta.text}
                      </span>
                    </div>
                    <div className="mt-1 flex items-baseline justify-between font-mono-num">
                      <span className="font-bold text-amber-300">A: {m.a}</span>
                      <span className="text-sky-300">B: {m.b}</span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Shot Distribution Stacked Bars */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <span>Shot Distribution</span>
                  <div className="flex gap-1">
                    {(['none', 'a', 'b'] as const).map((src) => (
                      <button
                        key={src}
                        onClick={() => onShotChartSourceChange(src)}
                        className={`rounded px-1.5 py-0.5 font-mono-num text-[9px] font-bold ${
                          shotChartSource === src
                            ? 'bg-emerald-500/25 text-emerald-300'
                            : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {src === 'none' ? 'Hide Dots' : `Plot ${src.toUpperCase()}`}
                      </button>
                    ))}
                  </div>
                </div>
                {[
                  { tag: 'A', sum: comparison.a },
                  { tag: 'B', sum: comparison.b },
                ].map(({ tag, sum }) => {
                  const rim = sum.rimRatePct;
                  const mid = sum.midRatePct;
                  const std3 = Math.max(0, +(sum.threeRatePct - sum.deepThreeRatePct).toFixed(1));
                  const deep3 = sum.deepThreeRatePct;
                  return (
                    <div key={tag} className="space-y-0.5">
                      <div className="flex justify-between text-[10px] text-slate-300">
                        <span>
                          <strong>{tag}:</strong> {sum.config.label}
                        </span>
                        <span className="font-mono-num text-slate-400">
                          Rim {rim}% • 3s {sum.threeRatePct}% ({deep3}% deep)
                        </span>
                      </div>
                      <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
                        <div className="bg-emerald-500" style={{ width: `${rim}%` }} title={`Rim/Paint ${rim}%`} />
                        <div className="bg-sky-400" style={{ width: `${mid}%` }} title={`Midrange ${mid}%`} />
                        <div className="bg-violet-400" style={{ width: `${std3}%` }} title={`Standard 3PT ${std3}%`} />
                        <div className="bg-amber-400" style={{ width: `${deep3}%` }} title={`Deep 3PT ${deep3}%`} />
                      </div>
                    </div>
                  );
                })}
                <div className="flex flex-wrap gap-x-3 gap-y-0.5 pt-0.5 text-[9px] text-slate-400">
                  <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-emerald-500" />Rim/Paint</span>
                  <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-sky-400" />Mid Pull-Up</span>
                  <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-violet-400" />Std 3PT</span>
                  <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-amber-400" />Deep 3PT (26+ft)</span>
                </div>
              </div>

              {/* Per-Player Sim Box Score (Strategy A) */}
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Strategy A Leaders ({comparison.a.possessions} poss)
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-[10px]">
                    <thead>
                      <tr className="border-b border-slate-800 text-left text-slate-500">
                        <th className="py-1">Player</th>
                        <th className="py-1 text-right">PP100</th>
                        <th className="py-1 text-right">eFG%</th>
                        <th className="py-1 text-right">3PM/A</th>
                        <th className="py-1 text-right">Deep 3</th>
                        <th className="py-1 text-right">AST</th>
                      </tr>
                    </thead>
                    <tbody className="font-mono-num">
                      {comparison.a.playerBoxScore.map((b) => (
                        <tr key={b.playerId} className="border-b border-slate-800/40 last:border-0">
                          <td className="py-1 font-sans text-slate-200">
                            <span className="mr-1 font-mono-num text-red-400">#{b.jersey}</span>
                            {b.shortName}
                          </td>
                          <td className="py-1 text-right font-bold text-white">{b.pp100}</td>
                          <td className="py-1 text-right text-emerald-300">{b.efgPct}%</td>
                          <td className="py-1 text-right text-slate-300">
                            {b.threePm}/{b.threePa}
                          </td>
                          <td className="py-1 text-right text-amber-300">
                            {b.deepThreePm}/{b.deepThreePa}
                          </td>
                          <td className="py-1 text-right text-sky-300">{b.ast}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </section>
          )}
        </div>
      )}
    </aside>
  );
}

export type { ShotChartPoint };

import { useState } from 'react';
import { Download, Plus, RotateCcw, Trash2, Upload } from 'lucide-react';
import { computePlayerOvr, formatHeightInches } from '../engine3d/roster';
import type {
  BuildType,
  Handedness,
  PlayerAttributes,
  PlayerBiometrics,
  RosterPlayer,
  SavedLineupPreset,
} from '../engine3d/types';
import { PlayerAvatar } from './PlayerAvatar';

interface RosterPanel3DProps {
  roster: RosterPlayer[];
  startingFiveIds: string[];
  presets?: SavedLineupPreset[];
  onSelectPreset?: (preset: SavedLineupPreset) => void;
  onAssignSlot: (slotIndex: number, playerId: string) => void;
  onUpdateAttribute: (playerId: string, key: keyof PlayerAttributes, val: number) => void;
  onUpdateBiometrics: (playerId: string, patch: Partial<PlayerBiometrics>) => void;
  onCreateCustomPlayer: () => RosterPlayer;
  onDeleteCustomPlayer: (id: string) => void;
  onResetDefaults: () => void;
  onExportJson: () => void;
  onImportJson: (json: string) => boolean;
  onExportPlayerGlb: (playerId: string) => void;
}

const SLOTS = ['PG', 'SG', 'SF', 'PF', 'C'];
const SKIN_PRESETS = ['#f2c8a8', '#e8bc98', '#d2a179', '#b8825a', '#8f5d3f', '#6b422b', '#5c3722'];

export function RosterPanel3D({
  roster,
  startingFiveIds,
  presets = [],
  onSelectPreset,
  onAssignSlot,
  onUpdateAttribute,
  onUpdateBiometrics,
  onCreateCustomPlayer,
  onDeleteCustomPlayer,
  onResetDefaults,
  onExportJson,
  onImportJson,
  onExportPlayerGlb,
}: RosterPanel3DProps) {
  const [selectedId, setSelectedId] = useState(startingFiveIds[0] ?? roster[0]?.id);
  const [filter, setFilter] = useState<'all' | 'campbell_park' | 'campbell_united'>('all');
  const showDevTools =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('dev') === '1';
  const selected = roster.find((p) => p.id === selectedId) ?? roster[0];
  const filtered = roster.filter((p) => (filter === 'all' ? true : p.squad === filter));

  return (
    <div className="flex flex-1 flex-col gap-3 overflow-y-auto bg-[#080f1d] p-3 pb-10 lg:flex-row">
      {/* Left: Starting 5 Slots + Filterable Player Pool */}
      <div className="flex flex-col gap-2.5 lg:w-80 xl:w-96">
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-2.5">
          <div className="mb-1.5 flex items-center justify-between">
            <h2 className="font-display text-sm font-bold uppercase tracking-wider text-emerald-300">
              Active 5 on Court
            </h2>
            <button
              onClick={onResetDefaults}
              className="flex items-center gap-1 rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-300"
            >
              <RotateCcw className="h-2.5 w-2.5" /> Reset
            </button>
          </div>
          <div className="grid grid-cols-5 gap-1">
            {startingFiveIds.map((pid, idx) => {
              const p = roster.find((r) => r.id === pid) ?? roster[0];
              return (
                <button
                  key={`${idx}-${pid}`}
                  onClick={() => setSelectedId(p.id)}
                  className={`flex flex-col items-center rounded-lg border p-1 ${
                    selected.id === p.id ? 'border-amber-400 bg-amber-500/15' : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <span className="text-[8px] font-bold text-slate-400">{SLOTS[idx]}</span>
                  <PlayerAvatar player={p} size={30} showHandBadge />
                  <span className="mt-0.5 w-full truncate text-center text-[9px] font-bold text-white">
                    {p.shortName}
                  </span>
                </button>
              );
            })}
          </div>
          {presets.length > 0 && onSelectPreset && (
            <div className="mt-2 flex flex-wrap gap-1">
              {presets.map((pr) => (
                <button
                  key={pr.id}
                  onClick={() => onSelectPreset(pr)}
                  className="rounded border border-slate-700 bg-slate-950/80 px-1.5 py-0.5 text-[9px] font-bold text-slate-200 hover:border-emerald-400 hover:text-emerald-200"
                >
                  {pr.badge} {pr.name}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-1">
          {(['all', 'campbell_park', 'campbell_united'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`rounded-md border px-2 py-1 text-[10px] font-bold ${
                filter === f
                  ? 'border-emerald-400 bg-emerald-500/20 text-emerald-100'
                  : 'border-slate-800 bg-slate-900 text-slate-400'
              }`}
            >
              {f === 'all' ? `All (${roster.length})` : f === 'campbell_park' ? 'Park Crew' : 'CU League'}
            </button>
          ))}
          <button
            onClick={() => {
              const c = onCreateCustomPlayer();
              setSelectedId(c.id);
            }}
            className="ml-auto flex items-center gap-1 rounded-md bg-emerald-600 px-2 py-1 text-[10px] font-bold text-white"
          >
            <Plus className="h-3 w-3" /> New
          </button>
        </div>

        <div className="flex max-h-64 flex-col gap-1 overflow-y-auto pr-1 lg:max-h-none lg:flex-1">
          {filtered.map((p) => (
            <button
              key={p.id}
              onClick={() => setSelectedId(p.id)}
              className={`flex items-center gap-2 rounded-lg border px-2 py-1.5 text-left ${
                selected.id === p.id
                  ? 'border-emerald-400/80 bg-emerald-500/15'
                  : 'border-slate-800/80 bg-slate-900/60 hover:bg-slate-800/70'
              }`}
            >
              <PlayerAvatar player={p} size={32} showOvrBadge showHandBadge />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1">
                  <span className="font-mono-num text-[10px] font-bold text-amber-300">#{p.jersey}</span>
                  <span className="truncate text-xs font-bold text-white">{p.name}</span>
                  {p.quirk && (
                    <span className="ml-auto shrink-0 rounded bg-purple-500/20 px-1 py-0.5 text-[8px] font-extrabold text-purple-200">
                      {p.quirk.badge}
                    </span>
                  )}
                </div>
                <div className="truncate text-[10px] text-slate-400">
                  {p.biometrics.heightLabel} · {p.biometrics.dominantHand === 'L' ? 'Lefty' : p.biometrics.dominantHand === 'Ambi' ? 'Ambi' : 'Right'} · {p.role}
                </div>
              </div>
              <span className="font-mono-num text-xs font-extrabold text-emerald-300">
                {computePlayerOvr(p.attributes)}
              </span>
            </button>
          ))}
        </div>
      </div>

      {/* Right: Selected Player 3D Biometrics & Attribute Editor */}
      {selected && (
        <div className="flex-1 rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-center gap-3">
              <PlayerAvatar player={selected} size={52} showOvrBadge showHandBadge />
              <div>
                <h3 className="font-display text-xl font-extrabold text-white">
                  #{selected.jersey} {selected.name}
                </h3>
                <p className="text-xs text-slate-400">{selected.traits}</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {showDevTools && (
                <>
                  <button
                    onClick={() => onExportPlayerGlb(selected.id)}
                    className="flex items-center gap-1 rounded-md border border-indigo-400/50 bg-indigo-600/20 px-2.5 py-1 text-[11px] font-bold text-indigo-200"
                    title="Export this 3D rigged player to Unity 6 URP (.glb)"
                  >
                    <Download className="h-3 w-3" /> .glb Rig
                  </button>
                  <button
                    onClick={onExportJson}
                    className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] font-semibold text-slate-300"
                  >
                    <Download className="h-3 w-3" /> JSON
                  </button>
                  <label className="flex cursor-pointer items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] font-semibold text-slate-300">
                    <Upload className="h-3 w-3" /> Import
                    <input
                      type="file"
                      accept="application/json"
                      className="hidden"
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        if (f) onImportJson(await f.text());
                      }}
                    />
                  </label>
                </>
              )}
              {selected.isCustomPlayer && (
                <button
                  onClick={() => onDeleteCustomPlayer(selected.id)}
                  className="flex items-center gap-1 rounded-md border border-rose-500/40 bg-rose-500/15 px-2 py-1 text-[11px] font-semibold text-rose-200"
                >
                  <Trash2 className="h-3 w-3" /> Delete
                </button>
              )}
            </div>
          </div>

          {/* Signature Quirk Callout Card */}
          {selected.quirk && (
            <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-purple-400/40 bg-purple-950/35 px-3 py-2">
              <span className="rounded bg-purple-500/30 px-2 py-0.5 text-[10px] font-extrabold text-purple-100">
                {selected.quirk.badge}
              </span>
              <span className="text-xs text-purple-100/90">{selected.quirk.summary}</span>
            </div>
          )}

          {/* Assign to Starting 5 */}
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Put in Lineup:</span>
            {SLOTS.map((sl, i) => (
              <button
                key={sl}
                onClick={() => onAssignSlot(i, selected.id)}
                className={`rounded border px-2 py-0.5 text-[11px] font-bold ${
                  startingFiveIds[i] === selected.id
                    ? 'border-emerald-400 bg-emerald-600 text-white'
                    : 'border-slate-700 bg-slate-950 text-slate-300'
                }`}
              >
                {sl}
              </button>
            ))}
          </div>

          {/* Height, Handedness, Build, Skin Tone, Glasses */}
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="text-[10px] font-bold uppercase text-slate-400">
                Height: <span className="text-white">{selected.biometrics.heightLabel}</span>
              </label>
              <input
                type="range"
                min={65}
                max={82}
                value={selected.biometrics.heightInches}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  onUpdateBiometrics(selected.id, { heightInches: v, heightLabel: formatHeightInches(v) });
                }}
                className="w-full accent-emerald-500"
              />
            </div>

            <div className="flex items-center gap-2">
              {(['L', 'R', 'Ambi'] as Handedness[]).map((h) => (
                <button
                  key={h}
                  onClick={() => onUpdateBiometrics(selected.id, { dominantHand: h })}
                  className={`flex-1 rounded-md border py-1.5 text-xs font-bold ${
                    selected.biometrics.dominantHand === h
                      ? 'border-sky-400 bg-sky-500/25 text-sky-100'
                      : 'border-slate-700 bg-slate-950 text-slate-400'
                  }`}
                >
                  {h === 'L' ? 'Lefty' : h === 'R' ? 'Right' : 'Ambi'}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5">
              {(['lean', 'athletic', 'stocky', 'power'] as BuildType[]).map((b) => (
                <button
                  key={b}
                  onClick={() => onUpdateBiometrics(selected.id, { buildType: b })}
                  className={`flex-1 rounded border py-1 text-[10px] font-bold uppercase ${
                    selected.biometrics.buildType === b
                      ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                      : 'border-slate-700 bg-slate-950 text-slate-400'
                  }`}
                >
                  {b}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5">
              {SKIN_PRESETS.map((tone) => (
                <button
                  key={tone}
                  onClick={() => onUpdateBiometrics(selected.id, { skinTone: tone })}
                  className={`h-6 w-6 rounded-full border-2 ${
                    selected.biometrics.skinTone.toLowerCase() === tone.toLowerCase()
                      ? 'border-white scale-110'
                      : 'border-slate-700'
                  }`}
                  style={{ backgroundColor: tone }}
                  aria-label={`Skin tone ${tone}`}
                />
              ))}
              <button
                onClick={() => onUpdateBiometrics(selected.id, { glasses: !selected.biometrics.glasses })}
                className={`ml-auto rounded border px-2 py-1 text-[10px] font-bold ${
                  selected.biometrics.glasses
                    ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                    : 'border-slate-700 bg-slate-950 text-slate-400'
                }`}
              >
                Glasses
              </button>
            </div>
          </div>

          {/* Core Skill Ratings */}
          <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
            {(Object.keys(selected.attributes) as (keyof PlayerAttributes)[]).map((k) => (
              <div key={k}>
                <div className="flex justify-between text-[10px]">
                  <span className="capitalize text-slate-400">{k.replace(/([A-Z])/g, ' $1')}</span>
                  <span className="font-mono-num font-bold text-white">{selected.attributes[k]}</span>
                </div>
                <input
                  type="range"
                  min={40}
                  max={99}
                  value={selected.attributes[k]}
                  onChange={(e) => onUpdateAttribute(selected.id, k, Number(e.target.value))}
                  className="w-full accent-amber-400"
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

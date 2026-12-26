import { useMemo, useRef, useState } from 'react';
import {
  Award,
  Copy,
  Download,
  ImagePlus,
  Plus,
  RotateCcw,
  Save,
  Search,
  Sparkles,
  Target,
  Trash2,
  Upload,
  Users,
  X,
} from 'lucide-react';
import {
  computePlayerOvr,
  formatHeightInches,
  getSkillTierInfo,
} from '../engine/roster';
import { getEffectiveRangeFt, getPlayerGravityRating } from '../engine/shooting';
import type {
  BuildType,
  Handedness,
  PlayerAttributes,
  PlayerBiometrics,
  RosterPlayer,
  RosterSquadTag,
  SavedLineupPreset,
  SlotRole,
} from '../engine/types';
import { PlayerAvatar } from './PlayerAvatar';

interface RosterPanelProps {
  roster: RosterPlayer[];
  startingFiveIds: string[];
  lineupPresets: SavedLineupPreset[];
  onAssignSlot: (slotIndex: number, playerId: string) => void;
  onUpdateAttribute: (playerId: string, key: keyof PlayerAttributes, value: number) => void;
  onUpdateBiometrics: (playerId: string, patch: Partial<PlayerBiometrics>) => void;
  onUpdateIdentity: (
    playerId: string,
    patch: Partial<Pick<RosterPlayer, 'name' | 'shortName' | 'jersey' | 'role' | 'traits'>>
  ) => void;
  onCreateCustomPlayer: () => RosterPlayer;
  onClonePlayer: (template: RosterPlayer) => RosterPlayer;
  onDeleteCustomPlayer: (playerId: string) => void;
  onLoadLineupPreset: (preset: SavedLineupPreset) => void;
  onSaveLineupPreset: (name: string) => void;
  onDeleteLineupPreset: (presetId: string) => void;
  onExportRosterJson: () => void;
  onImportRosterJson: (jsonStr: string) => boolean;
  onApplyPreset: (preset: 'authentic' | 'campbell_park_deep') => void;
}

const SLOTS: SlotRole[] = ['PG', 'SG', 'SF', 'PF', 'C'];
const HAND_OPTIONS: { id: Handedness; label: string }[] = [
  { id: 'R', label: 'Right' },
  { id: 'L', label: 'Left' },
  { id: 'Ambi', label: 'Ambi' },
];
const BUILD_OPTIONS: { id: BuildType; label: string }[] = [
  { id: 'lean', label: 'Lean' },
  { id: 'athletic', label: 'Athletic' },
  { id: 'stocky', label: 'Stocky' },
  { id: 'power', label: 'Power' },
];
const HAIR_STYLES: PlayerBiometrics['hairStyle'][] = ['short', 'curly', 'bun', 'buzz', 'bald', 'beard_full'];
const BEARD_STYLES: NonNullable<PlayerBiometrics['beardStyle']>[] = ['none', 'stubble', 'trimmed', 'full'];
const SKIN_SWATCHES = ['#f2c8a8', '#e6bc9c', '#d3a078', '#b8825a', '#9d6b47', '#7c4d32'];
const HAIR_SWATCHES = ['#1b1816', '#3a2b20', '#6d4c33', '#c27b48', '#d4af37', '#9ca3af'];

const ATTR_META: { key: keyof PlayerAttributes; label: string; highlight?: boolean }[] = [
  { key: 'deepRange', label: 'Deep 3PT Range (26–32 ft)', highlight: true },
  { key: 'threePoint', label: '3PT Shooting', highlight: true },
  { key: 'ballHandle', label: 'Ball Handle / Rhythm' },
  { key: 'speed', label: 'Speed / First Step' },
  { key: 'driveFinish', label: 'Rim / Drive Finish' },
  { key: 'midPullUp', label: 'Hard Drive → Pull-Up' },
  { key: 'passing', label: 'Passing / Vision' },
  { key: 'perimeterDef', label: 'Perimeter Defense' },
  { key: 'interiorDef', label: 'Interior Defense' },
  { key: 'rebounding', label: 'Rebounding' },
];

/** Center-crops and compresses any uploaded image to 160x160 JPEG for fast localStorage. */
function compressAvatarFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Failed to read image file'));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('Invalid image format'));
      img.onload = () => {
        const size = 160;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        if (!ctx) return reject(new Error('Canvas unavailable'));
        const minSide = Math.min(img.width, img.height);
        const sx = (img.width - minSide) * 0.5;
        const sy = (img.height - minSide) * 0.5;
        ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
        resolve(canvas.toDataURL('image/jpeg', 0.82));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}

export function RosterPanel({
  roster,
  startingFiveIds,
  lineupPresets,
  onAssignSlot,
  onUpdateAttribute,
  onUpdateBiometrics,
  onUpdateIdentity,
  onCreateCustomPlayer,
  onClonePlayer,
  onDeleteCustomPlayer,
  onLoadLineupPreset,
  onSaveLineupPreset,
  onDeleteLineupPreset,
  onExportRosterJson,
  onImportRosterJson,
  onApplyPreset,
}: RosterPanelProps) {
  const [selectedId, setSelectedId] = useState<string>(roster[0]?.id ?? '');
  const [squadFilter, setSquadFilter] = useState<'all' | RosterSquadTag>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [presetNameDraft, setPresetNameDraft] = useState('');
  const [importNotice, setImportNotice] = useState<string | null>(null);
  const [urlDraft, setUrlDraft] = useState('');
  const [showUrlInput, setShowUrlInput] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const importInputRef = useRef<HTMLInputElement>(null);

  const selected = roster.find((p) => p.id === selectedId) ?? roster[0];
  const effRange = selected ? getEffectiveRangeFt(selected.attributes) : 24;
  const gravityRating = selected ? getPlayerGravityRating(selected.attributes) : 60;
  const selectedOvr = selected ? computePlayerOvr(selected.attributes) : 75;
  const selectedTier = getSkillTierInfo(selectedOvr);

  const filteredRoster = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return roster.filter((p) => {
      const sq = p.squad ?? (p.isCustomPlayer ? 'custom' : p.id.startsWith('pk_') ? 'campbell_park' : 'campbell_united');
      if (squadFilter !== 'all' && sq !== squadFilter) return false;
      if (!q) return true;
      return (
        p.name.toLowerCase().includes(q) ||
        p.shortName.toLowerCase().includes(q) ||
        p.jersey.toLowerCase().includes(q) ||
        p.role.toLowerCase().includes(q) ||
        p.traits.toLowerCase().includes(q)
      );
    });
  }, [roster, squadFilter, searchQuery]);

  const counts = useMemo(() => {
    let cu = 0;
    let pk = 0;
    let custom = 0;
    for (const p of roster) {
      if (p.isCustomPlayer || p.squad === 'custom') custom++;
      else if (p.squad === 'campbell_park' || p.id.startsWith('pk_')) pk++;
      else cu++;
    }
    return { all: roster.length, cu, pk, custom };
  }, [roster]);

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selected) return;
    try {
      const dataUrl = await compressAvatarFile(file);
      onUpdateBiometrics(selected.id, { customImageUrl: dataUrl });
    } catch {
      // ignore invalid upload
    } finally {
      e.target.value = '';
    }
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const ok = onImportRosterJson(text);
      setImportNotice(ok ? 'Custom roster imported!' : 'Invalid roster JSON file.');
      setTimeout(() => setImportNotice(null), 2600);
    } catch {
      setImportNotice('Failed to read roster JSON.');
      setTimeout(() => setImportNotice(null), 2600);
    } finally {
      e.target.value = '';
    }
  };

  const handleApplyUrl = () => {
    if (!selected) return;
    const trimmed = urlDraft.trim();
    if (trimmed) {
      onUpdateBiometrics(selected.id, { customImageUrl: trimmed });
      setUrlDraft('');
      setShowUrlInput(false);
    }
  };

  const currentLineupKey = startingFiveIds.join('|');

  return (
    <div className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 gap-3 p-3 sm:gap-4 sm:p-4 lg:grid-cols-12">
      {/* Left: Saved Squad Presets, Starting 5 & Full Roster Browser */}
      <div className="flex flex-col gap-3 sm:gap-4 lg:col-span-7">
        {/* Squad Presets & Custom Roster Saver */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-3.5 sm:p-4">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-red-400" />
              <h2 className="font-display text-base font-bold uppercase tracking-wider text-white">
                Active Squad &amp; Custom Rosters
              </h2>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <input
                ref={importInputRef}
                type="file"
                accept="application/json,.json"
                onChange={handleImportFile}
                className="hidden"
              />
              <button
                type="button"
                onClick={onExportRosterJson}
                className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-200 hover:bg-slate-700"
                title="Export all custom players, edits & saved lineups to JSON"
              >
                <Download className="h-3 w-3" />
                Export JSON
              </button>
              <button
                type="button"
                onClick={() => importInputRef.current?.click()}
                className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-200 hover:bg-slate-700"
                title="Import a saved custom roster JSON"
              >
                <Upload className="h-3 w-3" />
                Import
              </button>
              <button
                type="button"
                onClick={() => onApplyPreset('campbell_park_deep')}
                className="flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/25"
              >
                <Sparkles className="h-3 w-3" />
                Deep +12
              </button>
              <button
                type="button"
                onClick={() => onApplyPreset('authentic')}
                className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-200 hover:bg-slate-700"
              >
                <RotateCcw className="h-3 w-3" />
                Reset
              </button>
            </div>
          </div>

          {importNotice && (
            <div className="mb-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-semibold text-emerald-200">
              {importNotice}
            </div>
          )}

          {/* 1-Tap Squad Presets */}
          <div className="mb-2.5 flex flex-wrap gap-1.5">
            {lineupPresets.map((preset) => {
              const active = preset.playerIds.join('|') === currentLineupKey;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => onLoadLineupPreset(preset)}
                  className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                    active
                      ? 'border-emerald-400/70 bg-emerald-500/20 text-emerald-100'
                      : 'border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-700 hover:text-white'
                  }`}
                >
                  <span className="rounded bg-slate-800 px-1 py-0.2 font-mono-num text-[9px] text-amber-300">
                    {preset.badge}
                  </span>
                  <span>{preset.name}</span>
                  {!preset.isBuiltIn && (
                    <Trash2
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteLineupPreset(preset.id);
                      }}
                      className="h-3 w-3 text-slate-500 hover:text-rose-400"
                    />
                  )}
                </button>
              );
            })}
          </div>

          {/* Save Current 5-Man Roster */}
          <div className="mb-3 flex gap-1.5">
            <input
              type="text"
              value={presetNameDraft}
              onChange={(e) => setPresetNameDraft(e.target.value)}
              placeholder="Name custom 5-man roster..."
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-emerald-400"
            />
            <button
              type="button"
              onClick={() => {
                const label = presetNameDraft.trim();
                onSaveLineupPreset(label || 'Custom Squad');
                setPresetNameDraft('');
              }}
              className="flex shrink-0 items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500"
            >
              <Save className="h-3.5 w-3.5" />
              Save 5
            </button>
          </div>

          {/* Starting 5 Slot Cards */}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {SLOTS.map((slot, slotIdx) => {
              const assignedId = startingFiveIds[slotIdx];
              const assigned = roster.find((p) => p.id === assignedId);
              return (
                <div
                  key={slot}
                  className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-950/80 p-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono-num text-[10px] font-bold text-amber-400">
                      {slot}
                    </span>
                    {assigned && (
                      <span className="font-mono-num text-[10px] text-slate-400">
                        {assigned.biometrics.heightLabel}•{assigned.biometrics.dominantHand}
                      </span>
                    )}
                  </div>
                  {assigned && (
                    <div
                      className="flex cursor-pointer items-center gap-2"
                      onClick={() => setSelectedId(assigned.id)}
                    >
                      <PlayerAvatar player={assigned} size={32} showOvrBadge />
                      <div className="min-w-0 leading-tight">
                        <div className="truncate text-[11px] font-bold text-slate-100">
                          {assigned.shortName}
                        </div>
                        <div className="font-mono-num text-[9px] text-emerald-300">
                          {getEffectiveRangeFt(assigned.attributes).toFixed(0)}ft rng
                        </div>
                      </div>
                    </div>
                  )}
                  <select
                    value={assignedId}
                    onChange={(e) => onAssignSlot(slotIdx, e.target.value)}
                    className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-[10px] font-semibold text-slate-100 outline-none"
                    aria-label={`Select player for ${slot}`}
                  >
                    {roster.map((p) => (
                      <option key={p.id} value={p.id}>
                        #{p.jersey} {p.shortName} ({computePlayerOvr(p.attributes)})
                      </option>
                    ))}
                  </select>
                </div>
              );
            })}
          </div>
        </section>

        {/* Roster Browser with Filters, Search & + New Player */}
        <section className="flex-1 rounded-2xl border border-slate-800 bg-slate-900/80 p-3.5 sm:p-4">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1">
              {(
                [
                  ['all', `All (${counts.all})`],
                  ['campbell_united', `CU (${counts.cu})`],
                  ['campbell_park', `Campbell Park (${counts.pk})`],
                  ['custom', `Custom (${counts.custom})`],
                ] as ['all' | RosterSquadTag, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setSquadFilter(id)}
                  className={`rounded-full border px-2.5 py-1 text-[10px] font-bold transition ${
                    squadFilter === id
                      ? id === 'campbell_park'
                        ? 'border-emerald-400/70 bg-emerald-500/20 text-emerald-200'
                        : id === 'custom'
                          ? 'border-amber-400/70 bg-amber-500/20 text-amber-200'
                          : 'border-red-400/70 bg-red-600/25 text-white'
                      : 'border-slate-700 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => {
                const created = onCreateCustomPlayer();
                setSelectedId(created.id);
                setSquadFilter('all');
              }}
              className="flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11px] font-extrabold text-slate-950 shadow hover:bg-amber-400"
            >
              <Plus className="h-3.5 w-3.5" />
              New Player
            </button>
          </div>

          <div className="relative mb-2">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search Mo, Donnie, Kevin, Spider, #7, lefty..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950/80 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-400"
            />
          </div>

          <div className="max-h-[460px] overflow-auto">
            <table className="w-full min-w-[520px] text-xs">
              <thead className="sticky top-0 z-10 bg-slate-900">
                <tr className="border-b border-slate-800 text-left text-[10px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-2">Player</th>
                  <th className="py-2 text-center">OVR</th>
                  <th className="py-2 text-center">HT</th>
                  <th className="py-2 text-center">Hand</th>
                  <th className="py-2 text-right">3PT</th>
                  <th className="py-2 text-right">Deep</th>
                  <th className="py-2 text-right">Range</th>
                  <th className="py-2 text-right">Grav</th>
                </tr>
              </thead>
              <tbody>
                {filteredRoster.map((p) => {
                  const isSel = p.id === selected?.id;
                  const starterIdx = startingFiveIds.indexOf(p.id);
                  const ovr = computePlayerOvr(p.attributes);
                  const tier = getSkillTierInfo(ovr);
                  const rngFt = getEffectiveRangeFt(p.attributes);
                  const grav = getPlayerGravityRating(p.attributes);
                  const isParkReg = p.squad === 'campbell_park' || p.id.startsWith('pk_');
                  const hand = p.biometrics.dominantHand;
                  return (
                    <tr
                      key={p.id}
                      onClick={() => setSelectedId(p.id)}
                      className={`cursor-pointer border-b border-slate-800/50 transition last:border-0 ${
                        isSel ? 'bg-red-600/15' : 'hover:bg-slate-800/60'
                      }`}
                    >
                      <td className="py-2 pr-2">
                        <div className="flex items-center gap-2.5">
                          <PlayerAvatar player={p} size={34} />
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5 font-semibold text-slate-100">
                              <span className="font-mono-num text-[11px] text-red-400">
                                #{p.jersey}
                              </span>
                              <span>{p.name}</span>
                              {starterIdx >= 0 && (
                                <span className="rounded bg-amber-500/20 px-1 py-0.5 font-mono-num text-[9px] font-bold text-amber-300">
                                  {SLOTS[starterIdx]}
                                </span>
                              )}
                              {p.isCustomPlayer && (
                                <span className="rounded bg-amber-500/20 px-1 py-0.5 text-[9px] font-semibold text-amber-300">
                                  Custom
                                </span>
                              )}
                              {!p.isCustomPlayer && isParkReg && (
                                <span className="rounded bg-emerald-500/20 px-1 py-0.5 text-[9px] font-semibold text-emerald-300">
                                  Park
                                </span>
                              )}
                              {p.biometrics.glasses && (
                                <span className="rounded bg-sky-500/20 px-1 py-0.5 text-[9px] font-semibold text-sky-300">
                                  Glasses
                                </span>
                              )}
                            </div>
                            <div className="text-[10px] text-slate-400">{p.role}</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-2 text-center">
                        <span
                          className={`inline-block rounded border px-1.5 py-0.5 font-mono-num text-[10px] font-extrabold ${tier.badgeBg}`}
                        >
                          {ovr}
                        </span>
                      </td>
                      <td className="py-2 text-center font-mono-num text-slate-200">
                        {p.biometrics.heightLabel}
                      </td>
                      <td className="py-2 text-center">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono-num text-[10px] font-bold ${
                            hand === 'L'
                              ? 'bg-sky-500/20 text-sky-300'
                              : hand === 'Ambi'
                                ? 'bg-amber-500/20 text-amber-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {hand}
                        </span>
                      </td>
                      <td className="py-2 text-right font-mono-num text-sky-300">
                        {p.attributes.threePoint}
                      </td>
                      <td className="py-2 text-right font-mono-num font-bold text-amber-300">
                        {p.attributes.deepRange}
                      </td>
                      <td className="py-2 text-right font-mono-num text-slate-200">
                        {rngFt.toFixed(1)}ft
                      </td>
                      <td className="py-2 text-right font-mono-num font-semibold text-emerald-300">
                        {grav}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Right: Player Customizer, Identity, Appearance, Height/Hand & Skills */}
      {selected && (
        <aside className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/80 p-3.5 sm:p-4 lg:col-span-5">
          {/* Hero Header + Sub In / Clone / Delete */}
          <div className="border-b border-slate-800 pb-3">
            <div className="flex items-start gap-3">
              <PlayerAvatar player={selected} size={74} showOvrBadge showHandBadge />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="rounded bg-red-600 px-2 py-0.5 font-display text-base font-extrabold text-white">
                    #{selected.jersey}
                  </span>
                  <h2 className="font-display text-2xl font-extrabold leading-none tracking-wide text-white">
                    {selected.name}
                  </h2>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className={`rounded-full border px-2 py-0.5 font-mono-num text-[10px] font-bold ${selectedTier.badgeBg}`}>
                    {selectedOvr} OVR • {selectedTier.label}
                  </span>
                  <span className="text-slate-400">
                    {selected.biometrics.heightLabel} • {selected.biometrics.buildType}
                  </span>
                </div>
                {selected.careerStats.highlightBadge && (
                  <div className="mt-1.5 inline-flex items-center gap-1 rounded-full border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200">
                    <Award className="h-3 w-3" />
                    {selected.careerStats.highlightBadge}
                  </div>
                )}

                {/* Quick Actions: Photo / Clone / Delete */}
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/*"
                    onChange={handlePhotoUpload}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="flex items-center gap-1 rounded-md border border-sky-500/40 bg-sky-500/15 px-2 py-1 text-[10px] font-semibold text-sky-200 hover:bg-sky-500/25"
                  >
                    <ImagePlus className="h-3 w-3" />
                    Photo
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowUrlInput((s) => !s)}
                    className="rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-300 hover:text-white"
                  >
                    URL
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const cloned = onClonePlayer(selected);
                      setSelectedId(cloned.id);
                    }}
                    className="flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/25"
                  >
                    <Copy className="h-3 w-3" />
                    Clone
                  </button>
                  {selected.biometrics.customImageUrl && (
                    <button
                      type="button"
                      onClick={() =>
                        onUpdateBiometrics(selected.id, { customImageUrl: undefined })
                      }
                      className="flex items-center gap-0.5 rounded-md border border-rose-500/40 bg-rose-500/15 px-2 py-1 text-[10px] font-semibold text-rose-200"
                    >
                      <X className="h-3 w-3" />
                      Art
                    </button>
                  )}
                  {selected.isCustomPlayer && (
                    <button
                      type="button"
                      onClick={() => {
                        const fallback = roster.find((p) => p.id !== selected.id);
                        onDeleteCustomPlayer(selected.id);
                        if (fallback) setSelectedId(fallback.id);
                      }}
                      className="flex items-center gap-1 rounded-md border border-rose-500/50 bg-rose-600/20 px-2 py-1 text-[10px] font-semibold text-rose-200 hover:bg-rose-600/35"
                    >
                      <Trash2 className="h-3 w-3" />
                      Delete
                    </button>
                  )}
                </div>

                {showUrlInput && (
                  <div className="mt-2 flex gap-1.5">
                    <input
                      type="url"
                      value={urlDraft}
                      onChange={(e) => setUrlDraft(e.target.value)}
                      placeholder="https://... portrait URL"
                      className="min-w-0 flex-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-100 outline-none focus:border-sky-400"
                    />
                    <button
                      type="button"
                      onClick={handleApplyUrl}
                      className="rounded-md bg-sky-500 px-2.5 py-1 text-[10px] font-bold text-slate-950"
                    >
                      Set
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* 1-Tap Sub Into Starting 5 */}
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Sub in at:
              </span>
              {SLOTS.map((slot, idx) => {
                const isHere = startingFiveIds[idx] === selected.id;
                return (
                  <button
                    key={slot}
                    type="button"
                    onClick={() => onAssignSlot(idx, selected.id)}
                    className={`rounded-md border px-2 py-0.5 font-mono-num text-[10px] font-bold transition ${
                      isHere
                        ? 'border-amber-400 bg-amber-500 text-slate-950'
                        : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500 hover:text-white'
                    }`}
                  >
                    {slot}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Identity Fields */}
          <div className="grid grid-cols-12 gap-2 rounded-xl border border-slate-800 bg-slate-950/65 p-2.5 text-[11px]">
            <label className="col-span-6 space-y-0.5">
              <span className="text-[9px] font-semibold uppercase text-slate-400">Full Name</span>
              <input
                type="text"
                value={selected.name}
                onChange={(e) => onUpdateIdentity(selected.id, { name: e.target.value })}
                className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white outline-none focus:border-sky-400"
              />
            </label>
            <label className="col-span-4 space-y-0.5">
              <span className="text-[9px] font-semibold uppercase text-slate-400">Short Tag</span>
              <input
                type="text"
                value={selected.shortName}
                onChange={(e) => onUpdateIdentity(selected.id, { shortName: e.target.value })}
                className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-white outline-none focus:border-sky-400"
              />
            </label>
            <label className="col-span-2 space-y-0.5">
              <span className="text-[9px] font-semibold uppercase text-slate-400">#</span>
              <input
                type="text"
                maxLength={3}
                value={selected.jersey}
                onChange={(e) => onUpdateIdentity(selected.id, { jersey: e.target.value })}
                className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-center font-mono-num text-xs text-white outline-none focus:border-sky-400"
              />
            </label>
            <label className="col-span-12 space-y-0.5">
              <span className="text-[9px] font-semibold uppercase text-slate-400">Role / Archetype</span>
              <input
                type="text"
                value={selected.role}
                onChange={(e) => onUpdateIdentity(selected.id, { role: e.target.value })}
                className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200 outline-none focus:border-sky-400"
              />
            </label>
          </div>

          {/* Physical & Appearance Controls */}
          <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">Height (Contests &amp; Rebounds)</span>
                <span className="font-mono-num font-bold text-sky-300">
                  {formatHeightInches(selected.biometrics.heightInches)} ({selected.biometrics.heightInches}&quot;)
                </span>
              </div>
              <input
                type="range"
                min={65}
                max={84}
                value={selected.biometrics.heightInches}
                onChange={(e) => {
                  const inches = Number(e.target.value);
                  onUpdateBiometrics(selected.id, {
                    heightInches: inches,
                    heightLabel: formatHeightInches(inches),
                  });
                }}
                className="cu-slider w-full"
              />
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Dominant Hand
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {HAND_OPTIONS.map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => onUpdateBiometrics(selected.id, { dominantHand: opt.id })}
                      className={`rounded-md border py-1 text-[10px] font-bold transition ${
                        selected.biometrics.dominantHand === opt.id
                          ? 'border-sky-400 bg-sky-500/25 text-sky-100'
                          : 'border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Body Build
                </div>
                <div className="grid grid-cols-4 gap-1">
                  {BUILD_OPTIONS.map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => onUpdateBiometrics(selected.id, { buildType: opt.id })}
                      className={`rounded-md border py-1 text-[9px] font-bold transition ${
                        selected.biometrics.buildType === opt.id
                          ? 'border-amber-400 bg-amber-500/25 text-amber-100'
                          : 'border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 pt-0.5 text-[10px]">
              <label className="space-y-0.5">
                <span className="uppercase text-slate-400">Hair</span>
                <select
                  value={selected.biometrics.hairStyle}
                  onChange={(e) =>
                    onUpdateBiometrics(selected.id, {
                      hairStyle: e.target.value as PlayerBiometrics['hairStyle'],
                    })
                  }
                  className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-[11px] text-slate-100"
                >
                  {HAIR_STYLES.map((st) => (
                    <option key={st} value={st}>
                      {st.replace('_', ' ')}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-0.5">
                <span className="uppercase text-slate-400">Beard</span>
                <select
                  value={selected.biometrics.beardStyle ?? 'none'}
                  onChange={(e) =>
                    onUpdateBiometrics(selected.id, {
                      beardStyle: e.target.value as NonNullable<PlayerBiometrics['beardStyle']>,
                    })
                  }
                  className="w-full rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-[11px] text-slate-100"
                >
                  {BEARD_STYLES.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </label>

              <div className="space-y-0.5">
                <span className="uppercase text-slate-400">Eyewear</span>
                <button
                  type="button"
                  onClick={() =>
                    onUpdateBiometrics(selected.id, { glasses: !selected.biometrics.glasses })
                  }
                  className={`w-full rounded border px-1.5 py-1 text-[10px] font-bold transition ${
                    selected.biometrics.glasses
                      ? 'border-sky-400 bg-sky-500/25 text-sky-100'
                      : 'border-slate-700 bg-slate-900 text-slate-400'
                  }`}
                >
                  {selected.biometrics.glasses ? 'Glasses ON' : 'No Glasses'}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
              <div className="flex items-center gap-1">
                <span className="mr-1 text-[9px] uppercase text-slate-400">Skin</span>
                {SKIN_SWATCHES.map((hex) => (
                  <button
                    key={hex}
                    type="button"
                    onClick={() => onUpdateBiometrics(selected.id, { skinTone: hex })}
                    className={`h-4 w-4 rounded-full border ${
                      selected.biometrics.skinTone === hex ? 'border-white scale-110' : 'border-slate-700'
                    }`}
                    style={{ backgroundColor: hex }}
                    aria-label={`Skin tone ${hex}`}
                  />
                ))}
              </div>
              <div className="flex items-center gap-1">
                <span className="mr-1 text-[9px] uppercase text-slate-400">Hair</span>
                {HAIR_SWATCHES.map((hex) => (
                  <button
                    key={hex}
                    type="button"
                    onClick={() => onUpdateBiometrics(selected.id, { hairColor: hex })}
                    className={`h-4 w-4 rounded-full border ${
                      selected.biometrics.hairColor === hex ? 'border-white scale-110' : 'border-slate-700'
                    }`}
                    style={{ backgroundColor: hex }}
                    aria-label={`Hair color ${hex}`}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* Live Calculated Range & Gravity Readouts */}
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-2.5">
              <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                <Target className="h-3 w-3" />
                Effective Range
              </div>
              <div className="mt-0.5 font-mono-num text-xl font-extrabold text-white">
                {effRange.toFixed(1)} <span className="text-xs font-normal text-amber-200">ft</span>
              </div>
            </div>

            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-2.5">
              <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                <Sparkles className="h-3 w-3" />
                Defensive Gravity
              </div>
              <div className="mt-0.5 font-mono-num text-xl font-extrabold text-white">
                {gravityRating} <span className="text-xs font-normal text-emerald-200">/ 99</span>
              </div>
            </div>
          </div>

          {/* Attribute Sliders */}
          <div className="space-y-2 pt-1">
            {ATTR_META.map((meta) => {
              const val = selected.attributes[meta.key];
              return (
                <div key={meta.key} className="space-y-0.5">
                  <div className="flex items-center justify-between text-xs">
                    <span
                      className={meta.highlight ? 'font-semibold text-amber-200' : 'text-slate-300'}
                    >
                      {meta.label}
                    </span>
                    <span
                      className={`font-mono-num font-bold ${
                        val >= 88
                          ? 'text-emerald-400'
                          : val >= 78
                            ? 'text-amber-300'
                            : 'text-slate-300'
                      }`}
                    >
                      {val}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={40}
                    max={99}
                    value={val}
                    onChange={(e) =>
                      onUpdateAttribute(selected.id, meta.key, Number(e.target.value))
                    }
                    className={`cu-slider w-full ${meta.highlight ? 'cu-slider-gold' : ''}`}
                  />
                </div>
              );
            })}
          </div>
        </aside>
      )}
    </div>
  );
}

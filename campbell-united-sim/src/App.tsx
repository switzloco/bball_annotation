import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { courtAudio } from './audio/sfx';
import { CourtCanvas } from './components/CourtCanvas';
import { PlayModeSidebar } from './components/PlayModeSidebar';
import { PlaybookLabPanel } from './components/PlaybookLabPanel';
import { RosterPanel } from './components/RosterPanel';
import { TopBar, type AppTab } from './components/TopBar';
import { clamp } from './engine/court';
import { BasketballSimEngine } from './engine/engine';
import { STARTER_PLAYS, clonePlay, loadCustomPlays, saveCustomPlays } from './engine/playbook';
import {
  BUILT_IN_LINEUP_PRESETS,
  CAMPBELL_UNITED_BASE_ROSTER,
  DEFAULT_STARTING_FIVE_IDS,
  clearRosterCustomizations,
  cloneRoster,
  createCustomPlayer,
  exportCustomRosterJson,
  importCustomRosterJson,
  loadRosterWithCustomizations,
  loadSavedLineupPresets,
  saveCustomLineupPresets,
  saveRosterCustomizations,
} from './engine/roster';
import { compareStrategies } from './engine/simulator';
import type {
  BatchSimConfig,
  CameraMode,
  DefenseScheme,
  OverlayConfig,
  PlayDefinition,
  PlayerAttributes,
  PlayerBiometrics,
  PossessionTelemetry,
  RosterPlayer,
  RulesMode,
  SavedLineupPreset,
  SlotRole,
  StrategyComparisonResult,
  VenueTheme,
} from './engine/types';

const SLOT_LABELS: SlotRole[] = ['PG', 'SG', 'SF', 'PF', 'C'];

function getInitialVenue(): VenueTheme {
  if (typeof window === 'undefined') return 'campbell_park';
  const v = new URLSearchParams(window.location.search).get('venue');
  return v === 'majestic' || v === '2k' ? 'majestic_hardwood' : 'campbell_park';
}

export function App() {
  const [activeTab, setActiveTab] = useState<AppTab>('play');
  const [venueTheme, setVenueTheme] = useState<VenueTheme>(getInitialVenue);
  const [rulesMode, setRulesMode] = useState<RulesMode>('majestic_2_3');
  const [defenseScheme, setDefenseScheme] = useState<DefenseScheme>('man_balanced');
  const [cameraMode, setCameraMode] = useState<CameraMode>('broadcast_25d');
  const [muted, setMuted] = useState(false);

  const [roster, setRoster] = useState<RosterPlayer[]>(() => loadRosterWithCustomizations());
  const [startingFiveIds, setStartingFiveIds] = useState<string[]>([...DEFAULT_STARTING_FIVE_IDS]);
  const [customLineups, setCustomLineups] = useState<SavedLineupPreset[]>(() => loadSavedLineupPresets());
  const [customPlays, setCustomPlays] = useState<PlayDefinition[]>(() => loadCustomPlays());

  const allLineupPresets = useMemo(
    () => [...BUILT_IN_LINEUP_PRESETS, ...customLineups],
    [customLineups]
  );

  const allPlays = useMemo(() => [...STARTER_PLAYS, ...customPlays], [customPlays]);
  const [activePlayId, setActivePlayId] = useState<string>(STARTER_PLAYS[0].id);

  const [overlays, setOverlays] = useState<OverlayConfig>({
    showGravity: true,
    showDrivingLane: true,
    showPlayArt: true,
    showShotChart: false,
    showPlayerNames: true,
    showDeepRings: true,
  });

  const [playbackSpeed, setPlaybackSpeed] = useState(1);
  const [editMode, setEditMode] = useState(false);
  const [selectedEditSlot, setSelectedEditSlot] = useState(0);
  const [comparison, setComparison] = useState<StrategyComparisonResult | null>(null);
  const [shotChartSource, setShotChartSource] = useState<'none' | 'a' | 'b'>('none');
  const [isSimulating, setIsSimulating] = useState(false);

  const activeLineup = useMemo(() => {
    return startingFiveIds.map((id) => roster.find((p) => p.id === id) ?? roster[0]);
  }, [startingFiveIds, roster]);

  const activePlay = useMemo(() => {
    return allPlays.find((p) => p.id === activePlayId) ?? STARTER_PLAYS[0];
  }, [allPlays, activePlayId]);

  const engineRef = useRef<BasketballSimEngine | null>(null);
  if (!engineRef.current) {
    engineRef.current = new BasketballSimEngine({
      mode: 'playable',
      lineup: activeLineup,
      defenseScheme,
      activePlay: clonePlay(activePlay),
      rulesMode,
      venueTheme,
    });
  }
  const engine = engineRef.current;

  const [telemetry, setTelemetry] = useState<PossessionTelemetry>(() => engine.getTelemetry());

  // Sync top-level config into shared engine instance.
  useEffect(() => {
    engine.venueTheme = venueTheme;
  }, [engine, venueTheme]);

  useEffect(() => {
    engine.rulesMode = rulesMode;
  }, [engine, rulesMode]);

  useEffect(() => {
    engine.setDefenseScheme(defenseScheme);
    if (defenseScheme === 'park_crew') {
      setVenueTheme('campbell_park');
    }
  }, [engine, defenseScheme]);

  useEffect(() => {
    engine.setLineup(activeLineup);
  }, [engine, activeLineup]);

  useEffect(() => {
    engine.mode = activeTab === 'lab' ? 'play_runner' : 'playable';
    if (activeTab !== 'lab') {
      setEditMode(false);
    }
    if (activeTab === 'lab') {
      engine.playRunning = true;
    }
  }, [engine, activeTab]);

  const handleToggleMute = () => {
    const next = !muted;
    setMuted(next);
    courtAudio.muted = next;
  };

  const handleToggleOverlay = (key: keyof OverlayConfig) => {
    setOverlays((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleSelectPlay = (play: PlayDefinition, triggerNow = false) => {
    setActivePlayId(play.id);
    engine.setActivePlay(clonePlay(play), activeTab === 'lab');
    if (triggerNow) {
      engine.triggerPlayLive();
    }
  };

  const handlePlayEdited = (updated: PlayDefinition) => {
    if (updated.isCustom) {
      const next = customPlays.map((p) => (p.id === updated.id ? clonePlay(updated) : p));
      setCustomPlays(next);
      saveCustomPlays(next);
    }
  };

  const handlePlayMutated = (updated: PlayDefinition) => {
    engine.setActivePlay(clonePlay(updated), false);
    if (updated.isCustom) {
      const next = customPlays.map((p) => (p.id === updated.id ? clonePlay(updated) : p));
      setCustomPlays(next);
      saveCustomPlays(next);
    }
  };

  const handleSaveCustomPlay = (play: PlayDefinition) => {
    const next = [...customPlays, play];
    setCustomPlays(next);
    saveCustomPlays(next);
    setActivePlayId(play.id);
    engine.setActivePlay(clonePlay(play), false);
  };

  const handleDeleteCustomPlay = (playId: string) => {
    const next = customPlays.filter((p) => p.id !== playId);
    setCustomPlays(next);
    saveCustomPlays(next);
    if (activePlayId === playId) {
      setActivePlayId(STARTER_PLAYS[0].id);
      engine.setActivePlay(clonePlay(STARTER_PLAYS[0]), true);
    }
  };

  const handleAssignSlot = (slotIndex: number, playerId: string) => {
    setStartingFiveIds((prev) => {
      const next = [...prev];
      const existingIdx = next.indexOf(playerId);
      if (existingIdx >= 0 && existingIdx !== slotIndex) {
        // Swap cleanly so all 5 court slots stay unique.
        next[existingIdx] = next[slotIndex];
      }
      next[slotIndex] = playerId;
      return next;
    });
  };

  const handleUpdateAttribute = (playerId: string, key: keyof PlayerAttributes, value: number) => {
    setRoster((prev) => {
      const next = prev.map((p) =>
        p.id === playerId
          ? {
              ...p,
              attributes: {
                ...p.attributes,
                [key]: clamp(Math.round(value), 40, 99),
              },
            }
          : p
      );
      saveRosterCustomizations(next);
      return next;
    });
  };

  const handleUpdateBiometrics = (playerId: string, patch: Partial<PlayerBiometrics>) => {
    setRoster((prev) => {
      const next = prev.map((p) =>
        p.id === playerId
          ? {
              ...p,
              biometrics: {
                ...p.biometrics,
                ...patch,
              },
            }
          : p
      );
      saveRosterCustomizations(next);
      return next;
    });
  };

  const handleUpdateIdentity = (
    playerId: string,
    patch: Partial<Pick<RosterPlayer, 'name' | 'shortName' | 'jersey' | 'role' | 'traits'>>
  ) => {
    setRoster((prev) => {
      const next = prev.map((p) => (p.id === playerId ? { ...p, ...patch } : p));
      saveRosterCustomizations(next);
      return next;
    });
  };

  const handleCreateCustomPlayer = (): RosterPlayer => {
    const nextIdx = roster.filter((p) => p.isCustomPlayer).length + 1;
    const created = createCustomPlayer(nextIdx);
    const next = [...roster, created];
    setRoster(next);
    saveRosterCustomizations(next);
    return created;
  };

  const handleClonePlayer = (template: RosterPlayer): RosterPlayer => {
    const nextIdx = roster.filter((p) => p.isCustomPlayer).length + 1;
    const created = createCustomPlayer(nextIdx, template);
    const next = [...roster, created];
    setRoster(next);
    saveRosterCustomizations(next);
    return created;
  };

  const handleDeleteCustomPlayer = (playerId: string) => {
    const nextRoster = roster.filter((p) => p.id !== playerId);
    setRoster(nextRoster);
    saveRosterCustomizations(nextRoster);
    setStartingFiveIds((prev) => {
      if (!prev.includes(playerId)) return prev;
      const used = new Set(prev.filter((id) => id !== playerId));
      const replacement = nextRoster.find((p) => !used.has(p.id))?.id ?? nextRoster[0]?.id;
      return prev.map((id) => (id === playerId && replacement ? replacement : id));
    });
  };

  const handleLoadLineupPreset = (preset: SavedLineupPreset) => {
    const validIds = new Set(roster.map((p) => p.id));
    if (preset.playerIds.every((id) => validIds.has(id))) {
      setStartingFiveIds([...preset.playerIds]);
      if (
        preset.id === 'preset_cp_syndicate' ||
        preset.id === 'preset_cp_ogs_lockdown' ||
        preset.id === 'preset_mos_bombers'
      ) {
        setVenueTheme('campbell_park');
      }
    }
  };

  const handleSaveLineupPreset = (name: string) => {
    const badge = name
      .replace(/[^A-Za-z0-9]/g, '')
      .slice(0, 4)
      .toUpperCase() || 'CSTM';
    const nextPreset: SavedLineupPreset = {
      id: `lineup_${Date.now()}`,
      name,
      badge,
      playerIds: [
        startingFiveIds[0],
        startingFiveIds[1],
        startingFiveIds[2],
        startingFiveIds[3],
        startingFiveIds[4],
      ],
      isBuiltIn: false,
    };
    const next = [...customLineups, nextPreset];
    setCustomLineups(next);
    saveCustomLineupPresets(next);
  };

  const handleDeleteLineupPreset = (presetId: string) => {
    const next = customLineups.filter((p) => p.id !== presetId);
    setCustomLineups(next);
    saveCustomLineupPresets(next);
  };

  const handleExportRosterJson = () => {
    const json = exportCustomRosterJson(roster, customLineups, startingFiveIds);
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'campbell-custom-roster.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportRosterJson = (jsonStr: string): boolean => {
    try {
      const imported = importCustomRosterJson(jsonStr);
      setRoster(imported.roster);
      saveRosterCustomizations(imported.roster);
      setCustomLineups(imported.customPresets);
      saveCustomLineupPresets(imported.customPresets);
      if (imported.startingFiveIds) {
        setStartingFiveIds(imported.startingFiveIds);
      }
      return true;
    } catch {
      return false;
    }
  };

  const handleApplyRosterPreset = (preset: 'authentic' | 'campbell_park_deep') => {
    const base = cloneRoster(CAMPBELL_UNITED_BASE_ROSTER);
    if (preset === 'campbell_park_deep') {
      const customKept = roster.filter((p) => p.isCustomPlayer);
      for (const p of base) {
        p.attributes.deepRange = clamp(p.attributes.deepRange + 12, 40, 99);
        p.attributes.threePoint = clamp(p.attributes.threePoint + 4, 40, 99);
      }
      const next = [...base, ...customKept];
      saveRosterCustomizations(next);
      setRoster(next);
    } else {
      clearRosterCustomizations();
      setCustomLineups([]);
      saveCustomLineupPresets([]);
      setStartingFiveIds([...DEFAULT_STARTING_FIVE_IDS]);
      setRoster(base);
    }
  };

  const handleRunComparison = (cfgA: BatchSimConfig, cfgB: BatchSimConfig) => {
    setIsSimulating(true);
    // Defer slightly so loading state paints cleanly before synchronous Monte Carlo run.
    setTimeout(() => {
      const result = compareStrategies(cfgA, cfgB, activeLineup, allPlays, 20261224);
      setComparison(result);
      setShotChartSource('a');
      setOverlays((prev) => ({ ...prev, showShotChart: true }));
      setIsSimulating(false);
    }, 20);
  };

  const handleTelemetryTick = useCallback((t: PossessionTelemetry) => {
    setTelemetry(t);
  }, []);

  const shotChartPoints =
    activeTab === 'lab'
      ? shotChartSource === 'a'
        ? comparison?.a.shotChart
        : shotChartSource === 'b'
          ? comparison?.b.shotChart
          : undefined
      : engine.shotHistory;

  const labOverlays: OverlayConfig =
    activeTab === 'lab'
      ? {
          ...overlays,
          showShotChart: shotChartSource !== 'none' && Boolean(shotChartPoints?.length),
        }
      : overlays;

  const lineupNames = activeLineup.map((p, i) => ({
    slot: SLOT_LABELS[i],
    jersey: p.jersey,
    name: p.shortName,
  }));

  return (
    <div className="flex min-h-screen flex-col bg-[#090d16] text-slate-100">
      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        venueTheme={venueTheme}
        onVenueChange={setVenueTheme}
        rulesMode={rulesMode}
        onRulesChange={setRulesMode}
        defenseScheme={defenseScheme}
        onDefenseChange={setDefenseScheme}
        muted={muted}
        onToggleMute={handleToggleMute}
      />

      {activeTab === 'roster' ? (
        <RosterPanel
          roster={roster}
          startingFiveIds={startingFiveIds}
          lineupPresets={allLineupPresets}
          onAssignSlot={handleAssignSlot}
          onUpdateAttribute={handleUpdateAttribute}
          onUpdateBiometrics={handleUpdateBiometrics}
          onUpdateIdentity={handleUpdateIdentity}
          onCreateCustomPlayer={handleCreateCustomPlayer}
          onClonePlayer={handleClonePlayer}
          onDeleteCustomPlayer={handleDeleteCustomPlayer}
          onLoadLineupPreset={handleLoadLineupPreset}
          onSaveLineupPreset={handleSaveLineupPreset}
          onDeleteLineupPreset={handleDeleteLineupPreset}
          onExportRosterJson={handleExportRosterJson}
          onImportRosterJson={handleImportRosterJson}
          onApplyPreset={handleApplyRosterPreset}
        />
      ) : (
        <main className="mx-auto flex w-full max-w-[1600px] flex-1 flex-col gap-3 p-0 sm:p-2.5 lg:h-[calc(100vh-61px)] lg:flex-row lg:p-3">
          <CourtCanvas
            engine={engine}
            cameraMode={activeTab === 'lab' && editMode ? 'tactical_2d' : cameraMode}
            overlays={labOverlays}
            playbackSpeed={playbackSpeed}
            shotChartPoints={shotChartPoints}
            editMode={activeTab === 'lab' && editMode}
            selectedEditSlot={selectedEditSlot}
            onSelectEditSlot={setSelectedEditSlot}
            onPlayEdited={handlePlayEdited}
            onTelemetryTick={handleTelemetryTick}
            modeLabel={activeTab === 'lab' ? 'play_runner' : 'playable'}
          />

          <div className="px-2.5 pb-3 sm:px-0 sm:pb-0 lg:flex lg:min-h-0">
          {activeTab === 'play' ? (
            <PlayModeSidebar
              telemetry={telemetry}
              plays={allPlays}
              activePlayId={activePlayId}
              onCallPlay={(p) => handleSelectPlay(p, true)}
              lineupPresets={allLineupPresets}
              startingFiveIds={startingFiveIds}
              onLoadLineupPreset={handleLoadLineupPreset}
              cameraMode={cameraMode}
              onCameraChange={setCameraMode}
              overlays={overlays}
              onToggleOverlay={handleToggleOverlay}
              playLog={engine.playLog}
              sessionStats={Object.values(engine.sessionStats)}
              onResetScore={() => engine.resetScore()}
            />
          ) : (
            <PlaybookLabPanel
              plays={allPlays}
              activePlay={activePlay}
              onSelectPlay={(p) => handleSelectPlay(p, false)}
              onSaveCustomPlay={handleSaveCustomPlay}
              onDeleteCustomPlay={handleDeleteCustomPlay}
              onRunPlayLive={() => {
                setEditMode(false);
                setActiveTab('play');
                engine.mode = 'playable';
                engine.resetPossession(true);
                engine.triggerPlayLive();
              }}
              isPaused={telemetry.isPaused}
              onTogglePause={() => {
                engine.isPaused = !engine.isPaused;
                setTelemetry(engine.getTelemetry());
              }}
              onStepPlay={() => {
                const prev = engine.isPaused;
                engine.isPaused = false;
                engine.step(0.25);
                engine.isPaused = true;
                if (!prev) engine.isPaused = true;
                setTelemetry(engine.getTelemetry());
              }}
              onResetPlay={() => {
                engine.resetPossession(true);
                setTelemetry(engine.getTelemetry());
              }}
              playbackSpeed={playbackSpeed}
              onPlaybackSpeedChange={setPlaybackSpeed}
              editMode={editMode}
              onToggleEditMode={() => {
                setEditMode((e) => !e);
                engine.isPaused = true;
              }}
              selectedEditSlot={selectedEditSlot}
              onSelectEditSlot={setSelectedEditSlot}
              rulesMode={rulesMode}
              onRunComparison={handleRunComparison}
              comparison={comparison}
              shotChartSource={shotChartSource}
              onShotChartSourceChange={setShotChartSource}
              isSimulating={isSimulating}
              lineupNames={lineupNames}
              onPlayMutated={handlePlayMutated}
            />
          )}
          </div>
        </main>
      )}
    </div>
  );
}

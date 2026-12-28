import { useEffect, useMemo, useRef, useState } from 'react';
import { BarChart3, RotateCcw } from 'lucide-react';
import { MatchEndModal3D } from './components/MatchEndModal3D';
import { courtAudio3D } from './engine3d/sfx3d';
import { EMPTY_INPUT_3D, Game3DEngine } from './engine3d/game3d';
import {
  BUILT_IN_LINEUP_PRESETS,
  CAMPBELL_UNITED_BASE_ROSTER,
  clearRosterCustomizations,
  cloneRoster,
  createCustomPlayer,
  exportCustomRosterJson,
  importCustomRosterJson,
  loadRosterWithCustomizations,
  loadSavedLineupPresets,
  saveRosterCustomizations,
} from './engine3d/roster';
import type {
  Camera3DMode,
  DefenseScheme,
  GameTelemetry3D,
  HumanInput3D,
  PlayerAttributes,
  PlayerBiometrics,
  RosterPlayer,
  RulesMode,
  SavedLineupPreset,
  VenueTheme,
} from './engine3d/types';
import { ThreeCourtStage } from './scene3d/ThreeCourtStage';
import { TopBar3D, type App3DTab } from './components/TopBar3D';
import { MobileTouchControls3D, type Touch3DState } from './components/MobileTouchControls3D';
import { RosterPanel3D } from './components/RosterPanel3D';
import { PlayerAvatar } from './components/PlayerAvatar';
import { OPPONENT_SQUADS } from './engine3d/roster';
import { getQaScenario, QA_SCENARIOS } from './qa/scenarios';
import {
  QA_FIXED_DT,
  QA_SAMPLE_EVERY,
  installQaErrorCapture,
  readQaParams,
  sampleEngine,
  scenarioInputAt,
  type HoopsQaApi,
} from './qa/driver';

const PARK_DEFAULT_IDS = ['pk_15_josh', 'pk_5_donnie', 'pk_2_mo', 'pk_10_spider', 'pk_22_mohammed'];
const CU_DEFAULT_IDS = ['cu_31_evan', 'cu_4_adam', 'cu_7_nick', 'cu_44_christian', 'cu_16_chris'];

const VALID_DEFENSES: DefenseScheme[] = [
  'park_ogs',
  'campbell_united',
  'park_crew',
  'man_balanced',
  'drop_pack',
  'switch_pressure',
  'zone_23',
];

function parseInitialConfig() {
  if (typeof window === 'undefined') {
    return {
      venue: 'campbell_park' as VenueTheme,
      rules: 'park_1_2' as RulesMode,
      defense: 'park_ogs' as DefenseScheme,
      targetScore: 11,
      homeIds: [...PARK_DEFAULT_IDS],
      homeTeamName: 'Campbell Park Crew',
      homeShort: 'PARK',
    };
  }
  const sp = new URLSearchParams(window.location.search);
  const match = sp.get('match') || 'park_run';
  const venueParam = sp.get('venue');
  const oppParam = sp.get('opp') as DefenseScheme | null;
  const toParam = sp.get('to');
  const homeParam = sp.get('home');

  let homeIds = [...PARK_DEFAULT_IDS];
  let defense: DefenseScheme = 'park_ogs';
  let homeTeamName = 'Campbell Park Crew';
  let homeShort = 'PARK';
  let venue: VenueTheme = 'campbell_park';
  let rules: RulesMode = 'park_1_2';

  if (match === 'park_vs_cu') {
    homeIds = [...PARK_DEFAULT_IDS];
    defense = 'campbell_united';
    homeTeamName = 'Campbell Park Crew';
    homeShort = 'PARK';
  } else if (match === 'cu_vs_park') {
    homeIds = [...CU_DEFAULT_IDS];
    defense = 'park_crew';
    homeTeamName = 'Campbell United';
    homeShort = 'CU';
  }

  if (venueParam === 'majestic' || venueParam === '2k') {
    venue = 'majestic_hardwood';
    rules = 'majestic_2_3';
  } else if (venueParam === 'park') {
    venue = 'campbell_park';
    rules = 'park_1_2';
  }

  if (oppParam && VALID_DEFENSES.includes(oppParam)) {
    defense = oppParam;
  }

  if (homeParam) {
    const parts = homeParam.split(',').map((s) => s.trim()).filter(Boolean);
    if (parts.length === 5) homeIds = parts;
  }

  const targetParsed = toParam !== null ? parseInt(toParam, 10) : 11;
  const targetScore = [0, 11, 15, 21].includes(targetParsed) ? targetParsed : 11;

  return { venue, rules, defense, targetScore, homeIds, homeTeamName, homeShort };
}

export function App() {
  const initialCfg = useMemo(() => parseInitialConfig(), []);
  const qaParams = useMemo(() => readQaParams(), []);
  const qaScenario = useMemo(
    () => (qaParams.scenarioId ? getQaScenario(qaParams.scenarioId) : null),
    [qaParams]
  );
  const [fpsText, setFpsText] = useState('');
  const [activeTab, setActiveTab] = useState<App3DTab>('play');
  const [venueTheme, setVenueTheme] = useState<VenueTheme>(qaScenario?.venue ?? initialCfg.venue);
  const [cameraMode, setCameraMode] = useState<Camera3DMode>(qaScenario?.camera ?? '2k_low');
  const [rulesMode, setRulesMode] = useState<RulesMode>(initialCfg.rules);
  const [defenseScheme, setDefenseScheme] = useState<DefenseScheme>(initialCfg.defense);
  const [targetScore, setTargetScore] = useState<number>(initialCfg.targetScore);
  const [homeTeamName, setHomeTeamName] = useState<string>(initialCfg.homeTeamName);
  const [homeShort, setHomeShort] = useState<string>(initialCfg.homeShort);
  const [showNameplates, setShowNameplates] = useState<boolean>(true);
  const [showBoxModal, setShowBoxModal] = useState<boolean>(false);
  const [twoWayMode, setTwoWayMode] = useState(true);
  const [muted, setMuted] = useState(false);

  const [roster, setRoster] = useState<RosterPlayer[]>(() => loadRosterWithCustomizations());
  const [startingFiveIds, setStartingFiveIds] = useState<string[]>(() => {
    const valid = new Set(loadRosterWithCustomizations().map((p) => p.id));
    return initialCfg.homeIds.every((id) => valid.has(id)) ? initialCfg.homeIds : [...PARK_DEFAULT_IDS];
  });
  const [customLineups] = useState<SavedLineupPreset[]>(() => loadSavedLineupPresets());

  const allPresets = useMemo(
    () => [...BUILT_IN_LINEUP_PRESETS, ...customLineups],
    [customLineups]
  );

  const activeLineup = useMemo(
    () => startingFiveIds.map((id) => roster.find((p) => p.id === id) ?? roster[0]),
    [startingFiveIds, roster]
  );

  const engineRef = useRef<Game3DEngine | null>(null);
  if (!engineRef.current) {
    engineRef.current = new Game3DEngine({
      lineup: activeLineup,
      defenseScheme,
      venueTheme,
      rulesMode,
      twoWayMode,
      targetScore,
      homeTeamName,
    });
  }
  const engine = engineRef.current;

  const [telemetry, setTelemetry] = useState<GameTelemetry3D>(() => engine.getTelemetry());
  const stageHostRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<ThreeCourtStage | null>(null);
  const keysRef = useRef<Set<string>>(new Set());
  const touchRef = useRef<Touch3DState>({
    moveX: 0,
    moveY: 0,
    sprint: false,
    shootHeld: false,
    shootJustPressed: false,
    shootJustReleased: false,
    hesiPressed: false,
    crossoverPressed: false,
    stepbackPressed: false,
    passPressed: false,
    callScreenPressed: false,
    callPlayPressed: false,
    blockPressed: false,
    stealPressed: false,
    switchDefPressed: false,
    reboundPressed: false,
  });
  const pendingRef = useRef({
    shootJustPressed: false,
    shootJustReleased: false,
    hesiPressed: false,
    crossoverPressed: false,
    stepbackPressed: false,
    passPressed: false,
    iconPassSlot: null as number | null,
    callScreenPressed: false,
    callPlayPressed: false,
    blockPressed: false,
    stealPressed: false,
    switchDefPressed: false,
    reboundPressed: false,
  });

  // Keep engine synced with React controls
  useEffect(() => {
    engine.venueTheme = venueTheme;
  }, [engine, venueTheme]);
  useEffect(() => {
    engine.rulesMode = rulesMode;
  }, [engine, rulesMode]);
  useEffect(() => {
    engine.twoWayMode = twoWayMode;
  }, [engine, twoWayMode]);
  useEffect(() => {
    engine.setLineup(activeLineup);
  }, [engine, activeLineup]);
  useEffect(() => {
    engine.targetScore = targetScore;
  }, [engine, targetScore]);
  useEffect(() => {
    engine.homeTeamName = homeTeamName;
  }, [engine, homeTeamName]);
  useEffect(() => {
    engine.setDefenseScheme(defenseScheme);
    if (defenseScheme === 'park_crew' || defenseScheme === 'park_ogs') {
      setVenueTheme('campbell_park');
    }
  }, [engine, defenseScheme]);

  const cfgRef = useRef({ cameraMode, activeTab, showNameplates });
  cfgRef.current = { cameraMode, activeTab, showNameplates };

  // Keyboard listener
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      courtAudio3D.unlock();
      if (['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.code)) {
        e.preventDefault();
      }
      const was = keysRef.current.has(e.code);
      keysRef.current.add(e.code);
      if (!was) {
        if (e.code === 'Space') pendingRef.current.shootJustPressed = true;
        if (e.code === 'KeyH') pendingRef.current.hesiPressed = true;
        if (e.code === 'KeyQ') pendingRef.current.crossoverPressed = true;
        if (e.code === 'KeyE') pendingRef.current.stepbackPressed = true;
        if (e.code === 'KeyF') pendingRef.current.passPressed = true;
        if (e.code === 'KeyC') pendingRef.current.callScreenPressed = true;
        if (e.code === 'KeyP') pendingRef.current.callPlayPressed = true;
        if (e.code === 'KeyB') pendingRef.current.blockPressed = true;
        if (e.code === 'KeyX') pendingRef.current.stealPressed = true;
        if (e.code === 'KeyV') pendingRef.current.switchDefPressed = true;
        if (e.code === 'KeyR') engine.startPossession(true);
      }
    };
    const up = (e: KeyboardEvent) => {
      keysRef.current.delete(e.code);
      if (e.code === 'Space') pendingRef.current.shootJustReleased = true;
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
    };
  }, [engine]);

  // Mount Three.js WebGL2 Stage & run 60 FPS loop
  useEffect(() => {
    const host = stageHostRef.current;
    if (!host) return;
    const stage = new ThreeCourtStage(host, { preserveDrawingBuffer: Boolean(qaScenario) });
    stageRef.current = stage;

    const onResize = () => stage.resize();
    window.addEventListener('resize', onResize);

    let rafId = 0;
    let last = performance.now();
    let hudTimer = 0;
    let fpsEma = 60;
    let fpsTimer = 0;

    // === QA scenario mode: deterministic fixed-step scripted input (see studio/ARCHITECTURE.md) ===
    let qaApi: HoopsQaApi | null = null;
    if (qaScenario) {
      engine.setSeed(qaParams.seed);
      engine.startPossession(qaScenario.userOffense);
      qaScenario.setup?.(engine);
      const errors: string[] = [];
      installQaErrorCapture(errors);
      const api: HoopsQaApi = {
        version: 1,
        scenario: qaScenario.id,
        ready: false,
        done: false,
        frame: 0,
        durationFrames: Math.round(qaScenario.durationSec / QA_FIXED_DT),
        advance: () => {},
        telemetry: [],
        perf: { fps: 0, drawCalls: 0, triangles: 0, frameMs: 0 },
        errors,
        expect: qaScenario.expect,
        allScenarios: QA_SCENARIOS.map((s) => s.id),
      };
      api.advance = (n: number) => {
        const steps = Math.max(1, Math.floor(n));
        const t0 = performance.now();
        for (let i = 0; i < steps; i++) {
          engine.step(QA_FIXED_DT, scenarioInputAt(qaScenario, api.frame));
          engine.drainSounds();
          api.frame += 1;
          if (api.frame % QA_SAMPLE_EVERY === 0) api.telemetry.push(sampleEngine(engine, api.frame));
        }
        stage.render(engine, cfgRef.current.cameraMode, steps * QA_FIXED_DT, cfgRef.current.showNameplates);
        const perf = stage.getPerfInfo();
        api.perf.drawCalls = perf.drawCalls;
        api.perf.triangles = perf.triangles;
        api.perf.frameMs = Math.round((performance.now() - t0) * 10) / 10;
        if (api.frame >= api.durationFrames) api.done = true;
      };
      qaApi = api;
      window.__HOOPS_QA__ = api;
      // First frame so the page shows the scene before any stepping.
      stage.render(engine, cfgRef.current.cameraMode, QA_FIXED_DT, cfgRef.current.showNameplates);
      api.ready = true;
    }

    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      fpsEma = fpsEma * 0.92 + (1 / dt) * 0.08;
      fpsTimer += dt;
      if (qaParams.showFps && fpsTimer >= 0.5) {
        fpsTimer = 0;
        const pi = stage.getPerfInfo();
        setFpsText(`${Math.round(fpsEma)} fps · ${pi.drawCalls} calls · ${(pi.triangles / 1000).toFixed(0)}k tris`);
      }

      if (qaApi) {
        // Manual mode: the capture script drives frames via advance(n). Auto mode: 1 fixed step per RAF.
        if (!qaParams.manual && !qaApi.done) {
          qaApi.advance(1);
          qaApi.perf.fps = Math.round(fpsEma);
        }
        hudTimer += dt;
        if (hudTimer >= 0.1) {
          hudTimer = 0;
          setTelemetry(engine.getTelemetry());
        }
        rafId = requestAnimationFrame(tick);
        return;
      }

      const k = keysRef.current;
      const p = pendingRef.current;
      const t = touchRef.current;

      const kx = (k.has('KeyD') || k.has('ArrowRight') ? 1 : 0) - (k.has('KeyA') || k.has('ArrowLeft') ? 1 : 0);
      const ky = (k.has('KeyS') || k.has('ArrowDown') ? 1 : 0) - (k.has('KeyW') || k.has('ArrowUp') ? 1 : 0);
      const useTouch = Math.hypot(t.moveX, t.moveY) > 0.05;

      const rawX = useTouch ? t.moveX : kx;
      const rawY = useTouch ? t.moveY : ky;
      const courtMove = stage.transformScreenMoveToCourt(rawX, rawY);

      const input: HumanInput3D = {
        ...EMPTY_INPUT_3D,
        moveX: courtMove.x,
        moveY: courtMove.y,
        sprint: t.sprint || k.has('ShiftLeft') || k.has('ShiftRight'),
        shootHeld: t.shootHeld || k.has('Space'),
        shootJustPressed: p.shootJustPressed || t.shootJustPressed,
        shootJustReleased: p.shootJustReleased || t.shootJustReleased,
        hesiPressed: p.hesiPressed || t.hesiPressed,
        crossoverPressed: p.crossoverPressed || t.crossoverPressed,
        stepbackPressed: p.stepbackPressed || t.stepbackPressed,
        passPressed: p.passPressed || t.passPressed,
        iconPassSlot: p.iconPassSlot,
        callScreenPressed: p.callScreenPressed || t.callScreenPressed,
        callPlayPressed: p.callPlayPressed || t.callPlayPressed,
        blockPressed: p.blockPressed || t.blockPressed,
        stealPressed: p.stealPressed || t.stealPressed,
        switchDefPressed: p.switchDefPressed || t.switchDefPressed,
        reboundPressed: p.reboundPressed || t.reboundPressed,
      };

      p.shootJustPressed = false;
      p.shootJustReleased = false;
      p.hesiPressed = false;
      p.crossoverPressed = false;
      p.stepbackPressed = false;
      p.passPressed = false;
      p.iconPassSlot = null;
      p.callScreenPressed = false;
      p.callPlayPressed = false;
      p.blockPressed = false;
      p.stealPressed = false;
      p.switchDefPressed = false;
      p.reboundPressed = false;

      t.shootJustPressed = false;
      t.shootJustReleased = false;
      t.hesiPressed = false;
      t.crossoverPressed = false;
      t.stepbackPressed = false;
      t.passPressed = false;
      t.callScreenPressed = false;
      t.callPlayPressed = false;
      t.blockPressed = false;
      t.stealPressed = false;
      t.switchDefPressed = false;
      t.reboundPressed = false;

      if (cfgRef.current.activeTab === 'play') {
        engine.step(dt, input);
        courtAudio3D.playEvents(engine.drainSounds());
      }
      stage.render(engine, cfgRef.current.cameraMode, dt, cfgRef.current.showNameplates);

      hudTimer += dt;
      if (hudTimer >= 0.06) {
        hudTimer = 0;
        setTelemetry(engine.getTelemetry());
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', onResize);
      stage.dispose();
      stageRef.current = null;
      if (qaApi && window.__HOOPS_QA__ === qaApi) delete window.__HOOPS_QA__;
    };
  }, [engine, qaScenario, qaParams]);

  const opp = OPPONENT_SQUADS[defenseScheme];
  const controlledRoster =
    engine.findPlayer(telemetry.controlledPlayerId)?.roster ?? activeLineup[0];
  const m = telemetry.shotMeter;

  const handleLoadPreset = (preset: SavedLineupPreset) => {
    setStartingFiveIds([...preset.playerIds]);
    setHomeTeamName(preset.name);
    setHomeShort(
      preset.id.startsWith('preset_cp_') ||
        preset.id === 'preset_mos_bombers' ||
        preset.id === 'preset_park_bruisers'
        ? 'PARK'
        : 'CU'
    );
    if (
      preset.id === 'preset_cp_syndicate' ||
      preset.id === 'preset_cp_bigs_shooters' ||
      preset.id === 'preset_cp_ogs_lockdown' ||
      preset.id === 'preset_mos_bombers' ||
      preset.id === 'preset_park_bruisers'
    ) {
      setVenueTheme('campbell_park');
    }
  };

  const handleSelectFeaturedMatch = (match: 'park_run' | 'park_vs_cu' | 'cu_vs_park') => {
    setVenueTheme('campbell_park');
    setRulesMode('park_1_2');
    setShowBoxModal(false);
    if (match === 'park_run') {
      setStartingFiveIds([...PARK_DEFAULT_IDS]);
      setDefenseScheme('park_ogs');
      setHomeTeamName('Campbell Park Crew');
      setHomeShort('PARK');
    } else if (match === 'park_vs_cu') {
      setStartingFiveIds([...PARK_DEFAULT_IDS]);
      setDefenseScheme('campbell_united');
      setHomeTeamName('Campbell Park Crew');
      setHomeShort('PARK');
    } else {
      setStartingFiveIds([...CU_DEFAULT_IDS]);
      setDefenseScheme('park_crew');
      setHomeTeamName('Campbell United');
      setHomeShort('CU');
    }
    engine.resetScore();
  };

  const shareUrl = useMemo(() => {
    if (typeof window === 'undefined') return 'https://campbell-united-3d-615717094211.us-central1.run.app';
    const base = window.location.origin;
    const matchTag =
      defenseScheme === 'campbell_united'
        ? 'park_vs_cu'
        : defenseScheme === 'park_crew' && homeShort === 'CU'
          ? 'cu_vs_park'
          : 'park_run';
    return `${base}/?match=${matchTag}&to=${targetScore}&venue=${venueTheme === 'campbell_park' ? 'park' : '2k'}`;
  }, [defenseScheme, homeShort, targetScore, venueTheme]);

  return (
    <div className="flex h-[100dvh] w-full flex-col overflow-hidden bg-[#0b1526]">
      <TopBar3D
        activeTab={activeTab}
        onTabChange={setActiveTab}
        venueTheme={venueTheme}
        onVenueChange={setVenueTheme}
        cameraMode={cameraMode}
        onCameraChange={setCameraMode}
        rulesMode={rulesMode}
        onRulesChange={setRulesMode}
        defenseScheme={defenseScheme}
        onDefenseChange={setDefenseScheme}
        twoWayMode={twoWayMode}
        onToggleTwoWay={() => setTwoWayMode((v) => !v)}
        lineupPresets={allPresets}
        activeLineupKey={startingFiveIds.join('|')}
        onLoadPreset={handleLoadPreset}
        muted={muted}
        onToggleMute={() => {
          const next = !muted;
          setMuted(next);
          courtAudio3D.muted = next;
        }}
        onExportCourtGlb={() => {
          stageRef.current?.exportActiveCourtGlb(venueTheme).catch(() => {});
        }}
        targetScore={targetScore}
        onTargetScoreChange={(val) => {
          setTargetScore(val);
          engine.targetScore = val;
        }}
        showNameplates={showNameplates}
        onToggleNameplates={() => setShowNameplates((v) => !v)}
        onSelectFeaturedMatch={handleSelectFeaturedMatch}
      />

      {/* Dedicated Broadcast Strip ABOVE the 3D WebGL Canvas — ZERO HUD overlaps the hoop or court */}
      {activeTab === 'play' && (
        <div className="z-20 flex shrink-0 items-center justify-between gap-1.5 border-b border-slate-800/80 bg-slate-950/95 px-2 py-1.5">
          <div className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-slate-900/90 px-2 py-0.5 font-mono-num text-xs">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            <span className="font-display font-bold text-slate-300">{homeShort}</span>
            <span className="font-extrabold text-white">{telemetry.offenseScore}</span>
            <span className="text-slate-600">|</span>
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: opp.primaryColor }} />
            <span className="font-display font-bold text-slate-400">{opp.shortName}</span>
            <span className="font-extrabold text-slate-200">{telemetry.defenseScore}</span>
            <span className="text-slate-600">|</span>
            {telemetry.isGamePoint ? (
              <span className="animate-pulse rounded bg-amber-500/25 px-1 text-[9px] font-extrabold text-amber-300">
                GP
              </span>
            ) : targetScore > 0 ? (
              <span className="hidden text-[9px] font-bold text-slate-400 sm:inline">TO {targetScore}</span>
            ) : null}
            <span className={`font-bold ${telemetry.shotClock <= 5 ? 'text-rose-400' : 'text-amber-400'}`}>
              {telemetry.shotClock.toFixed(1)}
            </span>
          </div>

          <div className="flex min-w-0 flex-1 items-center justify-center gap-1 overflow-hidden">
            <PlayerAvatar player={controlledRoster} size={22} showHandBadge />
            <span className="shrink-0 rounded bg-emerald-700/80 px-1 font-mono-num text-[9px] font-bold text-white">
              #{telemetry.controlledJersey}
            </span>
            <span className="min-w-[2.75rem] max-w-[7.5rem] truncate font-display text-xs font-extrabold text-white sm:max-w-none sm:text-sm">
              {telemetry.controlledName}
            </span>
            {telemetry.controlledQuirkBadge && telemetry.checkState !== 'await_pass_in' && (
              <>
                <span className="shrink-0 rounded bg-purple-500/20 px-1 py-0.5 text-[10px] leading-none md:hidden">
                  {telemetry.controlledQuirkBadge.split(' ')[0]}
                </span>
                <span className="hidden max-w-[145px] truncate rounded bg-purple-500/20 px-1.5 py-0.5 text-[9px] font-extrabold text-purple-200 md:inline">
                  {telemetry.controlledQuirkBadge}
                </span>
              </>
            )}
            {telemetry.checkState === 'await_pass_in' && telemetry.userHasBallTeam && (
              <span className="shrink-0 animate-pulse rounded bg-emerald-500/25 px-1.5 py-0.5 text-[9px] font-extrabold text-emerald-300">
                CHECK — PASS IN
              </span>
            )}
            <span
              className={`hidden rounded px-1 text-[8px] font-extrabold sm:inline ${
                telemetry.userHasBallTeam
                  ? 'bg-amber-500/20 text-amber-300'
                  : 'bg-cyan-500/20 text-cyan-200'
              }`}
            >
              {telemetry.controlledRoleText}
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <button
              onClick={() => setShowBoxModal(true)}
              className="flex h-7 items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-600/20 px-1.5 text-[10px] font-bold text-emerald-200"
              title="Box Score & Share"
            >
              <BarChart3 className="h-3 w-3" />
              <span className="hidden xs:inline sm:inline">Box</span>
            </button>
            <button
              onClick={() => engine.resetScore()}
              className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-800 bg-slate-900 text-slate-400 hover:text-white"
              title="Reset Score & Possession"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
          </div>
        </div>
      )}

      {/* Main Stage: 3D WebGL2 Canvas */}
      <div
        ref={stageHostRef}
        className={`relative flex-1 overflow-hidden ${activeTab === 'play' ? 'block' : 'hidden'}`}
        onPointerDown={(e) => {
          courtAudio3D.unlock();
          const slot = stageRef.current?.pickHomeSlotAtClientPos(e.clientX, e.clientY, engine);
          if (slot !== null && slot !== undefined && engine.phase === 'user_offense') {
            pendingRef.current.iconPassSlot = slot;
          }
        }}
      >
        {/* 2K Shot Timing Meter Overlay (right side of viewport during hold) */}
        {(m.active || m.feedbackTimer > 0) && (
          <div className="pointer-events-none absolute right-4 top-1/2 z-20 -translate-y-1/2">
            {m.active ? (
              <div className="flex flex-col items-center gap-1 rounded-xl border border-white/25 bg-slate-950/85 p-1.5 backdrop-blur-sm">
                <span className="font-mono-num text-[9px] font-bold text-amber-300">{m.distanceFt}ft</span>
                <div className="relative h-28 w-4 overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="absolute inset-x-0 bg-emerald-400"
                    style={{
                      bottom: `${(m.greenCenter - m.greenWidth * 0.5) * 100}%`,
                      height: `${m.greenWidth * 100}%`,
                    }}
                  />
                  <div
                    className="absolute inset-x-0 bottom-0 bg-white/85"
                    style={{ height: `${Math.min(100, m.progress * 100)}%` }}
                  />
                </div>
                <span className="font-mono-num text-[9px] font-bold text-emerald-300">
                  {m.estimatedMakePct}%
                </span>
              </div>
            ) : (
              <div className="rounded-full border border-emerald-400/80 bg-slate-950/90 px-3 py-1 font-display text-sm font-extrabold text-emerald-300 shadow-lg">
                {m.feedbackText}
              </div>
            )}
          </div>
        )}

        {/* Callout Banner (SWISH / CHAIN 2PT / SWAT / STEAL / ANKLES) */}
        {telemetry.calloutVisible && (
          <div className="pointer-events-none absolute inset-x-0 top-6 z-20 flex justify-center">
            <div
              className="rounded-full border border-white/25 bg-slate-950/80 px-4 py-1 text-center shadow-2xl backdrop-blur-sm"
              style={{ color: telemetry.calloutColor }}
            >
              <div className="font-display text-lg font-extrabold tracking-wider">
                {telemetry.calloutText}
              </div>
              {telemetry.calloutSubtext && (
                <div className="font-mono-num text-[10px] text-slate-200">{telemetry.calloutSubtext}</div>
              )}
            </div>
          </div>
        )}

        {!qaScenario && (
        <MobileTouchControls3D
          touchRef={touchRef}
          phase={telemetry.phase}
          actionHint={telemetry.actionHint}
          crossHint={telemetry.crossHint}
          playActive={Boolean(telemetry.activePlayLabel)}
          hasOpenTarget={Boolean(telemetry.playTargetId)}
          checkState={telemetry.checkState}
          onFirstInteract={() => courtAudio3D.unlock()}
        />
        )}
        {qaParams.showFps && fpsText && (
          <div className="pointer-events-none absolute left-2 top-2 z-30 rounded bg-black/70 px-2 py-0.5 font-mono-num text-[10px] font-bold text-lime-300">
            {fpsText}
          </div>
        )}
      </div>

      {/* Roster Tab */}
      {activeTab === 'roster' && (
        <RosterPanel3D
          roster={roster}
          startingFiveIds={startingFiveIds}
          presets={allPresets}
          onSelectPreset={(preset) => {
            setStartingFiveIds([...preset.playerIds]);
            setHomeTeamName(preset.name);
            setHomeShort(preset.badge.slice(0, 4).toUpperCase());
          }}
          onAssignSlot={(slotIdx, playerId) => {
            setStartingFiveIds((prev) => {
              const next = [...prev];
              const existing = next.indexOf(playerId);
              if (existing >= 0 && existing !== slotIdx) {
                next[existing] = next[slotIdx];
              }
              next[slotIdx] = playerId;
              return next;
            });
          }}
          onUpdateAttribute={(pid, key: keyof PlayerAttributes, val) => {
            setRoster((prev) => {
              const next = prev.map((p) =>
                p.id === pid ? { ...p, attributes: { ...p.attributes, [key]: val } } : p
              );
              saveRosterCustomizations(next);
              return next;
            });
          }}
          onUpdateBiometrics={(pid, patch: Partial<PlayerBiometrics>) => {
            setRoster((prev) => {
              const next = prev.map((p) =>
                p.id === pid ? { ...p, biometrics: { ...p.biometrics, ...patch } } : p
              );
              saveRosterCustomizations(next);
              return next;
            });
          }}
          onCreateCustomPlayer={() => {
            const c = createCustomPlayer(roster.filter((p) => p.isCustomPlayer).length + 1);
            const next = [...roster, c];
            setRoster(next);
            saveRosterCustomizations(next);
            return c;
          }}
          onDeleteCustomPlayer={(pid) => {
            const next = roster.filter((p) => p.id !== pid);
            setRoster(next);
            saveRosterCustomizations(next);
            setStartingFiveIds((prev) =>
              prev.map((id) => (id === pid ? next[0]?.id ?? '' : id))
            );
          }}
          onResetDefaults={() => {
            clearRosterCustomizations();
            setRoster(cloneRoster(CAMPBELL_UNITED_BASE_ROSTER));
          }}
          onExportJson={() => {
            const blob = new Blob(
              [exportCustomRosterJson(roster, customLineups, startingFiveIds)],
              { type: 'application/json' }
            );
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'campbell-united-3d-roster.json';
            a.click();
            URL.revokeObjectURL(url);
          }}
          onImportJson={(txt) => {
            try {
              const parsed = importCustomRosterJson(txt);
              setRoster(parsed.roster);
              saveRosterCustomizations(parsed.roster);
              if (parsed.startingFiveIds) setStartingFiveIds(parsed.startingFiveIds);
              return true;
            } catch {
              return false;
            }
          }}
          onExportPlayerGlb={(pid) => {
            const found = engine.homeTeam.find((p) => p.roster.id === pid);
            if (found) stageRef.current?.exportPlayerGlb(found.id).catch(() => {});
          }}
        />
      )}

      {/* Post-Game Walk-Off Winner & Shareable Box Score Modal */}
      {(telemetry.phase === 'game_over' || showBoxModal) && (
        <MatchEndModal3D
          telemetry={telemetry}
          opponentName={opp.name}
          opponentShortName={opp.shortName}
          venueTheme={venueTheme}
          rulesMode={rulesMode}
          roster={roster}
          shareUrl={shareUrl}
          isGameOver={telemetry.phase === 'game_over'}
          onClose={telemetry.phase === 'game_over' ? undefined : () => setShowBoxModal(false)}
          onRematch={() => {
            setShowBoxModal(false);
            engine.resetScore();
          }}
        />
      )}
    </div>
  );
}

import { useEffect, useRef, useState } from 'react';
import { Gamepad2, Keyboard, Pause, Play, RotateCcw } from 'lucide-react';
import { courtAudio } from '../audio/sfx';
import { CourtProjection } from '../canvas/projection';
import { renderFrame } from '../canvas/renderer';
import { clampToCourt, dist2D } from '../engine/court';
import { BasketballSimEngine, EMPTY_INPUT } from '../engine/engine';
import { OPPONENT_SQUADS } from '../engine/roster';
import { MobileTouchControls, type TouchControlState } from './MobileTouchControls';
import { PlayerAvatar } from './PlayerAvatar';
import type {
  CameraMode,
  HumanInputState,
  OverlayConfig,
  PlayDefinition,
  PossessionTelemetry,
  ShotChartPoint,
} from '../engine/types';

interface CourtCanvasProps {
  engine: BasketballSimEngine;
  cameraMode: CameraMode;
  overlays: OverlayConfig;
  playbackSpeed: number;
  shotChartPoints?: ShotChartPoint[];
  editMode?: boolean;
  selectedEditSlot?: number | null;
  onSelectEditSlot?: (slot: number) => void;
  onPlayEdited?: (play: PlayDefinition) => void;
  onTelemetryTick?: (t: PossessionTelemetry) => void;
  modeLabel: 'playable' | 'play_runner';
}

interface DragState {
  slotIndex: number;
  kind: 'start' | 'waypoint';
  waypointIdx?: number;
}

export function CourtCanvas({
  engine,
  cameraMode,
  overlays,
  playbackSpeed,
  shotChartPoints,
  editMode = false,
  selectedEditSlot = 0,
  onSelectEditSlot,
  onPlayEdited,
  onTelemetryTick,
  modeLabel,
}: CourtCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const projRef = useRef<CourtProjection | null>(null);
  const keysRef = useRef<Set<string>>(new Set());
  const pendingRef = useRef({
    shootJustPressed: false,
    shootJustReleased: false,
    crossoverPressed: false,
    stepbackPressed: false,
    passPressed: false,
    iconPassSlot: null as number | null,
    callScreenPressed: false,
    triggerPlayPressed: false,
  });
  const dragRef = useRef<DragState | null>(null);
  const touchRef = useRef<TouchControlState>({
    moveX: 0,
    moveY: 0,
    sprint: false,
    shootHeld: false,
    shootJustPressed: false,
    shootJustReleased: false,
    crossoverPressed: false,
    stepbackPressed: false,
    passPressed: false,
    callScreenPressed: false,
    triggerPlayPressed: false,
  });

  const [telemetry, setTelemetry] = useState<PossessionTelemetry>(() => engine.getTelemetry());
  const [showControlsHint, setShowControlsHint] = useState(true);
  const [showTouchPad, setShowTouchPad] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    const coarse = window.matchMedia?.('(pointer: coarse)')?.matches ?? false;
    return coarse || navigator.maxTouchPoints > 0 || window.innerWidth < 900;
  });

  const opp = OPPONENT_SQUADS[engine.defenseScheme];
  const sp = telemetry.handlerShotProfile;
  const handlerPlayer = engine.offense.find((o) => o.id === telemetry.handlerId)?.roster ?? engine.offense[0]?.roster;
  const touchActive = modeLabel === 'playable' && !editMode && showTouchPad;
  const bottomInsetPx = touchActive ? 124 : 0;

  // Sync camera/overlays/speed via refs so rAF stays buttery 60fps.
  const renderCfgRef = useRef({
    cameraMode,
    overlays,
    playbackSpeed,
    shotChartPoints,
    editMode,
    selectedEditSlot,
    bottomInsetPx,
  });
  renderCfgRef.current = {
    cameraMode,
    overlays,
    playbackSpeed,
    shotChartPoints,
    editMode,
    selectedEditSlot,
    bottomInsetPx,
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      // Ignore keyboard controls when typing in inputs/selects
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

      courtAudio.unlock();
      const code = e.code;

      if (
        ['Space', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(code) &&
        engine.mode === 'playable'
      ) {
        e.preventDefault();
      }

      const wasDown = keysRef.current.has(code);
      keysRef.current.add(code);

      if (!wasDown) {
        if (code === 'Space') pendingRef.current.shootJustPressed = true;
        if (code === 'KeyQ') pendingRef.current.crossoverPressed = true;
        if (code === 'KeyE') pendingRef.current.stepbackPressed = true;
        if (code === 'KeyF') pendingRef.current.passPressed = true;
        if (code === 'KeyC') pendingRef.current.callScreenPressed = true;
        if (code === 'KeyP') pendingRef.current.triggerPlayPressed = true;
        if (code === 'KeyR') engine.resetPossession(true);
        if (code === 'Digit1') pendingRef.current.iconPassSlot = 0;
        if (code === 'Digit2') pendingRef.current.iconPassSlot = 1;
        if (code === 'Digit3') pendingRef.current.iconPassSlot = 2;
        if (code === 'Digit4') pendingRef.current.iconPassSlot = 3;
        if (code === 'Digit5') pendingRef.current.iconPassSlot = 4;
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      const code = e.code;
      keysRef.current.delete(code);
      if (code === 'Space') pendingRef.current.shootJustReleased = true;
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, [engine]);

  useEffect(() => {
    let rafId = 0;
    let lastTime = performance.now();
    let telemetryTimer = 0;

    const loop = (now: number) => {
      const rawDt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;

      const cfg = renderCfgRef.current;
      const keys = keysRef.current;
      const p = pendingRef.current;
      const t = touchRef.current;

      const keyMoveX =
        (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0) -
        (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0);
      const keyMoveY =
        (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0) -
        (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0);

      const useTouchMove = Math.hypot(t.moveX, t.moveY) > 0.05;

      const input: HumanInputState = {
        ...EMPTY_INPUT,
        moveX: useTouchMove ? t.moveX : keyMoveX,
        moveY: useTouchMove ? t.moveY : keyMoveY,
        sprint: t.sprint || keys.has('ShiftLeft') || keys.has('ShiftRight'),
        shootHeld: t.shootHeld || keys.has('Space'),
        shootJustPressed: p.shootJustPressed || t.shootJustPressed,
        shootJustReleased: p.shootJustReleased || t.shootJustReleased,
        crossoverPressed: p.crossoverPressed || t.crossoverPressed,
        stepbackPressed: p.stepbackPressed || t.stepbackPressed,
        passPressed: p.passPressed || t.passPressed,
        iconPassSlot: p.iconPassSlot,
        callScreenPressed: p.callScreenPressed || t.callScreenPressed,
        triggerPlayPressed: p.triggerPlayPressed || t.triggerPlayPressed,
      };

      // Reset one-shot flags
      p.shootJustPressed = false;
      p.shootJustReleased = false;
      p.crossoverPressed = false;
      p.stepbackPressed = false;
      p.passPressed = false;
      p.iconPassSlot = null;
      p.callScreenPressed = false;
      p.triggerPlayPressed = false;

      t.shootJustPressed = false;
      t.shootJustReleased = false;
      t.crossoverPressed = false;
      t.stepbackPressed = false;
      t.passPressed = false;
      t.callScreenPressed = false;
      t.triggerPlayPressed = false;

      if (!cfg.editMode) {
        engine.step(rawDt * cfg.playbackSpeed, input);
        courtAudio.playEvents(engine.drainSounds());
      }

      // Render canvas at crisp devicePixelRatio
      const canvas = canvasRef.current;
      const container = containerRef.current;
      if (canvas && container) {
        const rect = container.getBoundingClientRect();
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const targetW = Math.max(300, Math.floor(rect.width));
        const targetH = Math.max(260, Math.floor(rect.height));

        if (canvas.width !== targetW * dpr || canvas.height !== targetH * dpr) {
          canvas.width = targetW * dpr;
          canvas.height = targetH * dpr;
        }
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          const opp = OPPONENT_SQUADS[engine.defenseScheme];
          projRef.current = renderFrame(ctx, targetW, targetH, engine, {
            cameraMode: cfg.cameraMode,
            overlays: cfg.overlays,
            shotChartPoints: cfg.shotChartPoints,
            opponentPrimaryColor: opp.primaryColor,
            opponentAccentColor: opp.accentColor,
            selectedEditSlot: cfg.selectedEditSlot,
            editMode: cfg.editMode,
            highlightDeepRangeArc: true,
            bottomInsetPx: cfg.bottomInsetPx,
          });
        }
      }

      // Throttle React telemetry updates to ~10 Hz
      telemetryTimer += rawDt;
      if (telemetryTimer >= 0.095) {
        telemetryTimer = 0;
        const snap = engine.getTelemetry();
        setTelemetry(snap);
        onTelemetryTick?.(snap);
      }

      rafId = requestAnimationFrame(loop);
    };

    rafId = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(rafId);
  }, [engine, onTelemetryTick]);

  const getPointerCourtPos = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    const proj = projRef.current;
    if (!canvas || !proj) return null;
    const rect = canvas.getBoundingClientRect();
    return proj.unproject(e.clientX - rect.left, e.clientY - rect.top);
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    courtAudio.unlock();
    const pos = getPointerCourtPos(e);
    if (!pos) return;

    if (editMode) {
      // Find closest waypoint or startPos in active play
      let best: DragState | null = null;
      let bestDist = 3.2;

      for (const track of engine.activePlay.tracks) {
        const ds = dist2D(pos, track.startPos);
        if (ds < bestDist) {
          bestDist = ds;
          best = { slotIndex: track.slotIndex, kind: 'start' };
        }
        track.waypoints.forEach((wp, idx) => {
          const dw = dist2D(pos, wp.pos);
          if (dw < bestDist) {
            bestDist = dw;
            best = { slotIndex: track.slotIndex, kind: 'waypoint', waypointIdx: idx };
          }
        });
      }

      if (best) {
        dragRef.current = best;
        onSelectEditSlot?.(best.slotIndex);
        (e.target as HTMLElement).setPointerCapture(e.pointerId);
      }
      return;
    }

    // Play Mode: clicking a teammate passes directly to them!
    if (engine.mode === 'playable' && !engine.ball.inFlight) {
      const clickedMate = engine.offense.find((p) => dist2D(p.pos, pos) < 3.4);
      if (clickedMate && clickedMate.id !== engine.ball.holderId) {
        pendingRef.current.iconPassSlot = clickedMate.slotIndex;
      }
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!editMode || !dragRef.current) return;
    const pos = getPointerCourtPos(e);
    if (!pos) return;
    const clamped = clampToCourt(pos, 2.0);
    const drag = dragRef.current;
    const track = engine.activePlay.tracks.find((t) => t.slotIndex === drag.slotIndex);
    if (!track) return;

    if (drag.kind === 'start') {
      track.startPos = clamped;
      const off = engine.offense[drag.slotIndex];
      if (off) off.pos = { ...clamped };
    } else if (drag.kind === 'waypoint' && drag.waypointIdx !== undefined && track.waypoints[drag.waypointIdx]) {
      track.waypoints[drag.waypointIdx].pos = clamped;
    }
    engine.updateDrivingLaneMetric();
    onPlayEdited?.({ ...engine.activePlay });
  };

  const handlePointerUp = () => {
    dragRef.current = null;
  };

  return (
    <div
      className={`flex flex-1 flex-col overflow-hidden border-y border-slate-800/90 bg-[#070b14] shadow-2xl shadow-black/50 sm:rounded-2xl sm:border ${
        modeLabel === 'playable'
          ? 'h-[calc(100dvh-45px)] min-h-[480px] sm:h-[calc(100dvh-64px)]'
          : 'h-[62dvh] min-h-[380px] sm:h-[66dvh]'
      } lg:h-auto lg:min-h-[480px]`}
    >
      {/* Dedicated Top Broadcast Strip — sits ABOVE the canvas so zero HUD overlaps the hoop or court */}
      <div className="flex shrink-0 items-center justify-between gap-1.5 border-b border-slate-800/80 bg-slate-950/95 px-2 py-1.5 sm:px-3">
        {/* Left: Compact Scoreboard & Shot Clock */}
        <div className="flex shrink-0 items-center gap-1.5 rounded-lg border border-white/10 bg-slate-900/90 px-2 py-1 sm:gap-2 sm:px-2.5">
          <div className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-red-500" />
            <span className="font-display text-xs font-bold tracking-wider text-slate-300">CU</span>
            <span className="font-mono-num text-sm font-extrabold text-white sm:text-base">
              {telemetry.offenseScore}
            </span>
          </div>
          <span className="text-slate-700">|</span>
          <div className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: opp.primaryColor }} />
            <span className="font-display text-xs font-bold tracking-wider text-slate-400">
              {opp.shortName}
            </span>
            <span className="font-mono-num text-sm font-extrabold text-slate-300 sm:text-base">
              {telemetry.defenseScore}
            </span>
          </div>
          <span className="text-slate-700">|</span>
          <span
            className={`font-mono-num text-xs font-bold sm:text-sm ${
              telemetry.shotClock <= 5 ? 'text-red-400 animate-pulse' : 'text-amber-400'
            }`}
            title="Shot clock"
          >
            {telemetry.shotClock.toFixed(1)}
          </span>
          <span className="hidden rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[9px] text-slate-300 md:inline">
            P{telemetry.possession}
          </span>
        </div>

        {/* Center: Active Ball-Handler Micro Strip */}
        {!editMode && sp && (
          <div className="flex min-w-0 flex-1 items-center justify-center gap-1.5 overflow-hidden px-1">
            {handlerPlayer && (
              <div className="hidden sm:block">
                <PlayerAvatar player={handlerPlayer} size={26} showHandBadge />
              </div>
            )}
            <div className="min-w-0 leading-tight">
              <div className="flex items-center gap-1">
                <span className="rounded bg-red-600 px-1 py-0.2 font-mono-num text-[9px] font-bold text-white">
                  #{telemetry.handlerJersey}
                </span>
                <span className="truncate font-display text-xs font-bold tracking-wide text-white sm:text-sm">
                  {telemetry.handlerName}
                </span>
                <span className="hidden font-mono-num text-[10px] text-slate-400 md:inline">
                  {telemetry.handlerHeightLabel}·{telemetry.handlerHand}
                </span>
                <span className="hidden rounded border border-amber-400/35 bg-amber-500/15 px-1 font-mono-num text-[9px] font-bold text-amber-200 xl:inline">
                  {telemetry.handlerOvr}
                </span>
                {telemetry.handlerRhythm > 0 && (
                  <span className="rounded bg-sky-500/25 px-1 font-mono-num text-[9px] font-bold text-sky-300">
                    ×{telemetry.handlerRhythm}
                  </span>
                )}
              </div>
              <div className="mt-0.5 h-1 w-full max-w-[96px] overflow-hidden rounded-full bg-slate-800">
                <div
                  className={`h-full transition-all ${
                    telemetry.handlerStamina > 45 ? 'bg-emerald-400' : 'bg-amber-400'
                  }`}
                  style={{ width: `${telemetry.handlerStamina}%` }}
                />
              </div>
            </div>

            <div className="hidden h-5 w-px bg-slate-800 xs:block sm:block" />

            <div className="flex shrink-0 items-center gap-1.5 font-mono-num text-[10px] sm:gap-2 sm:text-xs">
              <span
                className={`font-bold ${
                  sp.isLogoThree
                    ? 'text-rose-400'
                    : sp.isDeepThree
                      ? 'text-amber-400'
                      : 'text-slate-200'
                }`}
              >
                {sp.distanceFt}ft
              </span>
              <span
                className={`font-display text-xs font-extrabold sm:text-sm ${
                  sp.grade === 'A+' || sp.grade === 'A'
                    ? 'text-emerald-400'
                    : sp.grade === 'B'
                      ? 'text-amber-300'
                      : 'text-rose-400'
                }`}
              >
                {sp.grade}
              </span>
              <span className="hidden text-[10px] text-slate-400 sm:inline">
                {Math.round(sp.baseMakeProb * 100)}%
              </span>
            </div>
          </div>
        )}

        {/* Right: Active Set badge & Quick Actions */}
        <div className="flex shrink-0 items-center gap-1">
          <div className="hidden items-center gap-1 rounded-md border border-amber-400/25 bg-slate-900/90 px-2 py-1 lg:flex">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-amber-400">
              {editMode ? 'EDIT' : 'SET'}
            </span>
            <span className="font-display text-xs font-bold text-white">
              {telemetry.activePlayName}
            </span>
          </div>
          {modeLabel === 'playable' && !editMode && (
            <button
              type="button"
              onClick={() => setShowTouchPad((s) => !s)}
              className={`flex h-7 items-center gap-1 rounded-md border px-1.5 text-[10px] font-bold transition sm:px-2 ${
                showTouchPad
                  ? 'border-amber-400/70 bg-amber-500/25 text-amber-200'
                  : 'border-white/15 bg-slate-900 text-slate-300 hover:bg-slate-800'
              }`}
              title="Toggle on-screen mobile touch controls"
            >
              <Gamepad2 className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Touch</span>
            </button>
          )}
          <button
            onClick={() => {
              engine.isPaused = !engine.isPaused;
              setTelemetry(engine.getTelemetry());
            }}
            className="flex h-7 w-7 items-center justify-center rounded-md border border-white/15 bg-slate-900 text-slate-200 hover:bg-slate-800"
            title={telemetry.isPaused ? 'Resume' : 'Pause'}
          >
            {telemetry.isPaused ? <Play className="h-3.5 w-3.5 text-emerald-400" /> : <Pause className="h-3.5 w-3.5" />}
          </button>
          <button
            onClick={() => engine.resetPossession(true)}
            className="flex h-7 w-7 items-center justify-center rounded-md border border-white/15 bg-slate-900 text-slate-200 hover:bg-slate-800"
            title="Reset possession (R)"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Unobstructed Playfield Canvas Stage */}
      <div ref={containerRef} className="relative min-h-0 w-full flex-1 overflow-hidden">
        <canvas
          ref={canvasRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          className={`block h-full w-full touch-none select-none ${editMode ? 'cursor-crosshair' : 'cursor-pointer'}`}
        />

        {/* Mobile Touch Controls anchored in the reserved 124px bottom apron */}
        {touchActive && (
          <MobileTouchControls
            touchRef={touchRef}
            isShootingActive={engine.shotMeter.active}
          />
        )}

        {/* Bottom-Right Collapsible Controls Cheat Sheet (desktop keyboard mode only) */}
        {modeLabel === 'playable' && !touchActive && (
          <div className="absolute bottom-3 right-3 flex flex-col items-end gap-1.5">
            {showControlsHint && (
              <div className="pointer-events-none rounded-xl border border-white/10 bg-slate-950/84 px-2.5 py-2 text-[10px] text-slate-300 backdrop-blur-md">
                <div className="grid grid-cols-2 gap-x-3 gap-y-1">
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-slate-100">WASD</kbd> Move
                  </span>
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-slate-100">Shift</kbd> Drive / Sprint
                  </span>
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-amber-300">Space</kbd> Hold Shoot
                  </span>
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-sky-300">Q / E</kbd> Cross / Step-Back
                  </span>
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-slate-100">F / 1-5</kbd> Pass
                  </span>
                  <span>
                    <kbd className="rounded bg-slate-800 px-1 font-mono-num text-emerald-300">C / P</kbd> Screen / Play
                  </span>
                </div>
              </div>
            )}
            <button
              onClick={() => setShowControlsHint((s) => !s)}
              className="flex items-center gap-1 rounded-lg border border-white/10 bg-slate-950/82 px-2 py-1 text-[10px] font-medium text-slate-300 backdrop-blur-md hover:text-white"
            >
              <Keyboard className="h-3 w-3" />
              <span>{showControlsHint ? 'Hide Keys' : 'Controls'}</span>
            </button>
          </div>
        )}

        {/* Edit mode hint */}
        {editMode && (
          <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-amber-400/50 bg-slate-950/90 px-3.5 py-1 text-[11px] font-semibold text-amber-300 backdrop-blur-md">
            Drag player start circles or action waypoints directly on the court
          </div>
        )}
      </div>
    </div>
  );
}

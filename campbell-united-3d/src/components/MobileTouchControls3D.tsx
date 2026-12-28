import { useRef, useState } from 'react';
import type { CheckBallState, PossessionPhase } from '../engine3d/types';

export interface Touch3DState {
  moveX: number;
  moveY: number;
  sprint: boolean;
  shootHeld: boolean;
  shootJustPressed: boolean;
  shootJustReleased: boolean;
  hesiPressed: boolean;
  crossoverPressed: boolean;
  stepbackPressed: boolean;
  passPressed: boolean;
  callScreenPressed: boolean;
  callPlayPressed: boolean;
  blockPressed: boolean;
  stealPressed: boolean;
  switchDefPressed: boolean;
  reboundPressed: boolean;
}

interface MobileTouchControls3DProps {
  touchRef: React.MutableRefObject<Touch3DState>;
  phase: PossessionPhase;
  actionHint?: 'SHOOT' | 'LAYUP' | 'FLOATER' | 'DUNK';
  crossHint?: 'CROSS' | 'EURO' | 'SPIN';
  playActive?: boolean;
  hasOpenTarget?: boolean;
  checkState?: CheckBallState;
  onFirstInteract?: () => void;
}

export function MobileTouchControls3D({
  touchRef,
  phase,
  actionHint = 'SHOOT',
  crossHint = 'CROSS',
  playActive = false,
  hasOpenTarget = false,
  checkState = 'none',
  onFirstInteract,
}: MobileTouchControls3DProps) {
  const padRef = useRef<HTMLDivElement>(null);
  const pointerIdRef = useRef<number | null>(null);
  const [knob, setKnob] = useState({ x: 0, y: 0, sprinting: false });
  const isDefense = phase === 'user_defense';
  const isRebound = phase === 'loose_rebound';
  const awaitPassIn = !isDefense && !isRebound && checkState === 'await_pass_in';

  const maxR = 40;

  const updateStick = (clientX: number, clientY: number) => {
    const pad = padRef.current;
    if (!pad) return;
    const rect = pad.getBoundingClientRect();
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.5;
    const dx = clientX - cx;
    const dy = clientY - cy;
    const dist = Math.hypot(dx, dy);
    const clamped = Math.min(dist, maxR);
    const angle = Math.atan2(dy, dx);
    const kx = Math.cos(angle) * clamped;
    const ky = Math.sin(angle) * clamped;
    const sprint = dist > maxR * 0.86;
    touchRef.current.moveX = kx / maxR;
    touchRef.current.moveY = ky / maxR;
    touchRef.current.sprint = sprint;
    setKnob({ x: kx, y: ky, sprinting: sprint });
  };

  const resetStick = () => {
    pointerIdRef.current = null;
    touchRef.current.moveX = 0;
    touchRef.current.moveY = 0;
    touchRef.current.sprint = false;
    setKnob({ x: 0, y: 0, sprinting: false });
  };

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-20 flex items-end justify-between px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      {/* Left Virtual Analog Stick with DRIVE Sprint Outer Ring */}
      <div
        ref={padRef}
        className={`pointer-events-auto relative flex h-[106px] w-[106px] touch-none items-center justify-center rounded-full border-2 backdrop-blur-sm transition-colors ${
          knob.sprinting
            ? 'border-amber-400/90 bg-amber-950/30'
            : 'border-white/30 bg-slate-950/35'
        }`}
        onPointerDown={(e) => {
          onFirstInteract?.();
          pointerIdRef.current = e.pointerId;
          (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
          updateStick(e.clientX, e.clientY);
        }}
        onPointerMove={(e) => {
          if (pointerIdRef.current !== e.pointerId) return;
          updateStick(e.clientX, e.clientY);
        }}
        onPointerUp={resetStick}
        onPointerCancel={resetStick}
      >
        <span className="absolute top-1 font-mono-num text-[8px] font-bold tracking-widest text-amber-300/75">
          {knob.sprinting ? 'DRIVE' : 'MOVE'}
        </span>
        <div
          className={`h-11 w-11 rounded-full border-2 shadow-lg ${
            knob.sprinting
              ? 'border-amber-200 bg-amber-400/70'
              : 'border-white/70 bg-white/35'
          }`}
          style={{ transform: `translate(${knob.x}px, ${knob.y}px)` }}
        />
      </div>

      {/* Right Context-Sensitive 2K Action Buttons (Offense / Defense / Rebound) */}
      <div className="pointer-events-auto flex flex-col items-end gap-1.5">
        {isDefense ? (
          <>
            <div className="flex items-center gap-1.5">
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.switchDefPressed = true;
                }}
                className="h-9 rounded-full border border-sky-400/60 bg-sky-950/75 px-3 text-[11px] font-extrabold text-sky-100 active:scale-95"
              >
                SWITCH
              </button>
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.stealPressed = true;
                }}
                className="h-9 rounded-full border border-emerald-400/60 bg-emerald-950/75 px-3 text-[11px] font-extrabold text-emerald-100 active:scale-95"
              >
                STEAL
              </button>
            </div>
            <button
              onPointerDown={() => {
                onFirstInteract?.();
                touchRef.current.blockPressed = true;
              }}
              className="flex h-16 w-16 touch-none items-center justify-center rounded-full border-2 border-cyan-300/90 bg-gradient-to-br from-cyan-500/85 to-blue-700/85 text-xs font-extrabold tracking-wide text-white shadow-lg shadow-cyan-950/60 active:scale-95"
            >
              BLOCK
            </button>
          </>
        ) : isRebound ? (
          <button
            onPointerDown={() => {
              onFirstInteract?.();
              touchRef.current.reboundPressed = true;
            }}
            className="flex h-16 w-20 touch-none items-center justify-center rounded-full border-2 border-amber-300/90 bg-gradient-to-br from-amber-500/90 to-orange-700/90 text-xs font-extrabold tracking-wide text-white shadow-lg active:scale-95"
          >
            BOARD
          </button>
        ) : (
          <>
            <div className="flex items-center gap-1">
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.callPlayPressed = true;
                }}
                className={`h-8 rounded-full border px-2 text-[10px] font-extrabold active:scale-95 ${
                  hasOpenTarget
                    ? 'border-emerald-300 bg-emerald-500/85 text-slate-950 shadow shadow-emerald-950/60'
                    : playActive
                      ? 'border-emerald-400/75 bg-emerald-950/80 text-emerald-200'
                      : 'border-emerald-400/55 bg-slate-950/70 text-emerald-200'
                }`}
              >
                {hasOpenTarget ? 'OPEN!' : 'PLAY'}
              </button>
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.callScreenPressed = true;
                }}
                className="h-8 rounded-full border border-sky-400/55 bg-slate-950/70 px-2 text-[10px] font-extrabold text-sky-200 active:scale-95"
              >
                SCRN
              </button>
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.hesiPressed = true;
                }}
                className={`h-8 rounded-full border border-emerald-400/60 bg-emerald-950/75 px-2 text-[10px] font-extrabold text-emerald-200 active:scale-95 ${
                  awaitPassIn ? 'opacity-40' : ''
                }`}
              >
                HESI
              </button>
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.crossoverPressed = true;
                }}
                className={`h-8 rounded-full border border-white/30 bg-slate-900/80 px-2 text-[10px] font-extrabold text-white active:scale-95 ${
                  awaitPassIn ? 'opacity-40' : ''
                }`}
              >
                {crossHint}
              </button>
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.stepbackPressed = true;
                }}
                className={`h-8 rounded-full border border-amber-400/55 bg-amber-950/75 px-2 text-[10px] font-extrabold text-amber-200 active:scale-95 ${
                  awaitPassIn ? 'opacity-40' : ''
                }`}
              >
                STEP
              </button>
            </div>
            <div className="flex items-end gap-2">
              <button
                onPointerDown={() => {
                  onFirstInteract?.();
                  touchRef.current.passPressed = true;
                }}
                className={
                  awaitPassIn
                    ? 'h-12 animate-pulse rounded-full border-2 border-emerald-300 bg-emerald-500 px-5 text-xs font-extrabold text-slate-950 shadow-lg shadow-emerald-950/70 active:scale-95'
                    : 'h-11 rounded-full border border-white/40 bg-slate-900/85 px-4 text-xs font-extrabold text-white shadow active:scale-95'
                }
              >
                {awaitPassIn ? 'PASS IN!' : 'PASS'}
              </button>
              <button
                onPointerDown={(e) => {
                  onFirstInteract?.();
                  (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
                  touchRef.current.shootHeld = true;
                  touchRef.current.shootJustPressed = true;
                }}
                onPointerUp={() => {
                  touchRef.current.shootHeld = false;
                  touchRef.current.shootJustReleased = true;
                }}
                onPointerCancel={() => {
                  touchRef.current.shootHeld = false;
                  touchRef.current.shootJustReleased = true;
                }}
                className={`flex h-[68px] w-[68px] touch-none flex-col items-center justify-center rounded-full border-2 border-amber-200 bg-gradient-to-br from-orange-500 to-red-600 text-xs font-extrabold leading-tight text-white shadow-lg shadow-orange-950/60 active:scale-95 ${
                  awaitPassIn ? 'opacity-40' : ''
                }`}
              >
                <span>{actionHint === 'FLOATER' ? 'FLOAT' : actionHint}</span>
                <span className="text-[8px] font-semibold text-amber-100">
                  {actionHint === 'LAYUP' || actionHint === 'DUNK' ? 'TAP/HOLD' : 'HOLD'}
                </span>
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

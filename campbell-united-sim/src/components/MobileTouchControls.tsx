import { useRef, useState } from 'react';

export interface TouchControlState {
  moveX: number;
  moveY: number;
  sprint: boolean;
  shootHeld: boolean;
  shootJustPressed: boolean;
  shootJustReleased: boolean;
  crossoverPressed: boolean;
  stepbackPressed: boolean;
  passPressed: boolean;
  callScreenPressed: boolean;
  triggerPlayPressed: boolean;
}

interface MobileTouchControlsProps {
  touchRef: React.MutableRefObject<TouchControlState>;
  isShootingActive: boolean;
}

const STICK_RADIUS = 38;

/**
 * Compact 124px bottom-deck mobile controller sitting strictly inside the
 * court projection's reserved bottomInsetPx apron so thumbs never block the hoop.
 */
export function MobileTouchControls({ touchRef, isShootingActive }: MobileTouchControlsProps) {
  const stickZoneRef = useRef<HTMLDivElement>(null);
  const stickPointerId = useRef<number | null>(null);
  const shootPointerId = useRef<number | null>(null);

  const [knobOffset, setKnobOffset] = useState({ x: 0, y: 0 });
  const [isSprinting, setIsSprinting] = useState(false);
  const [shootPressedUi, setShootPressedUi] = useState(false);

  const updateStickFromEvent = (e: React.PointerEvent<HTMLDivElement>) => {
    const zone = stickZoneRef.current;
    if (!zone) return;
    const rect = zone.getBoundingClientRect();
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.5;
    const dx = e.clientX - cx;
    const dy = e.clientY - cy;
    const dist = Math.hypot(dx, dy);
    const clampedDist = Math.min(dist, STICK_RADIUS);
    const angle = Math.atan2(dy, dx);
    const ox = dist > 0.5 ? Math.cos(angle) * clampedDist : 0;
    const oy = dist > 0.5 ? Math.sin(angle) * clampedDist : 0;

    const mag = clampedDist / STICK_RADIUS;
    const deadzone = 0.14;
    if (mag < deadzone) {
      touchRef.current.moveX = 0;
      touchRef.current.moveY = 0;
      touchRef.current.sprint = false;
      setIsSprinting(false);
    } else {
      const scaled = (mag - deadzone) / (1 - deadzone);
      touchRef.current.moveX = Math.cos(angle) * scaled;
      touchRef.current.moveY = Math.sin(angle) * scaled;
      const drive = mag >= 0.75;
      touchRef.current.sprint = drive;
      setIsSprinting(drive);
    }
    setKnobOffset({ x: ox, y: oy });
  };

  const resetStick = () => {
    stickPointerId.current = null;
    touchRef.current.moveX = 0;
    touchRef.current.moveY = 0;
    touchRef.current.sprint = false;
    setIsSprinting(false);
    setKnobOffset({ x: 0, y: 0 });
  };

  const handleStickDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    stickPointerId.current = e.pointerId;
    e.currentTarget.setPointerCapture(e.pointerId);
    updateStickFromEvent(e);
  };

  const handleStickMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (stickPointerId.current !== e.pointerId) return;
    e.stopPropagation();
    updateStickFromEvent(e);
  };

  const handleStickUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (stickPointerId.current !== e.pointerId) return;
    e.stopPropagation();
    resetStick();
  };

  const handleShootDown = (e: React.PointerEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    e.preventDefault();
    shootPointerId.current = e.pointerId;
    e.currentTarget.setPointerCapture(e.pointerId);
    touchRef.current.shootHeld = true;
    touchRef.current.shootJustPressed = true;
    setShootPressedUi(true);
  };

  const handleShootUp = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (shootPointerId.current !== e.pointerId) return;
    e.stopPropagation();
    shootPointerId.current = null;
    touchRef.current.shootHeld = false;
    touchRef.current.shootJustReleased = true;
    setShootPressedUi(false);
  };

  const fireOneShot = (
    key: 'crossoverPressed' | 'stepbackPressed' | 'passPressed' | 'callScreenPressed' | 'triggerPlayPressed'
  ) => (e: React.PointerEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    e.preventDefault();
    touchRef.current[key] = true;
  };

  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20 flex h-[124px] items-center justify-between border-t border-slate-800/70 bg-gradient-to-t from-[#070b14] via-[#070b14]/92 to-[#070b14]/65 px-2.5 select-none">
      {/* Left Virtual Analog Joystick (push past 75% ring to Drive/Sprint) */}
      <div className="flex flex-col items-center">
        <div
          ref={stickZoneRef}
          onPointerDown={handleStickDown}
          onPointerMove={handleStickMove}
          onPointerUp={handleStickUp}
          onPointerCancel={handleStickUp}
          className={`pointer-events-auto relative flex h-[102px] w-[102px] touch-none items-center justify-center rounded-full border-2 backdrop-blur-sm transition-colors ${
            isSprinting
              ? 'border-amber-400/90 bg-amber-500/15 shadow-[0_0_16px_rgba(245,158,11,0.35)]'
              : 'border-white/25 bg-slate-900/65'
          }`}
        >
          <div
            className={`pointer-events-none absolute h-[74px] w-[74px] rounded-full border border-dashed ${
              isSprinting ? 'border-amber-300/80' : 'border-white/20'
            }`}
          />
          {isSprinting && (
            <span className="pointer-events-none absolute -top-2.5 rounded-full bg-amber-500/95 px-1.5 py-0 font-mono-num text-[8px] font-extrabold tracking-wider text-slate-950 shadow">
              DRIVE
            </span>
          )}
          <div
            className={`pointer-events-none h-[42px] w-[42px] rounded-full border-2 shadow-lg transition-transform duration-75 ${
              isSprinting
                ? 'border-amber-200 bg-amber-400/85'
                : 'border-white/70 bg-slate-200/35'
            }`}
            style={{
              transform: `translate(${knobOffset.x}px, ${knobOffset.y}px)`,
            }}
          />
        </div>
      </div>

      {/* Right Thumb Action Cluster */}
      <div className="pointer-events-auto flex items-center gap-2 touch-none">
        <div className="flex flex-col items-end gap-1.5">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onPointerDown={fireOneShot('callScreenPressed')}
              className="h-7 rounded-full border border-sky-400/50 bg-slate-900/90 px-2.5 font-display text-[10px] font-bold tracking-wide text-sky-200 active:scale-95 active:bg-sky-500/35"
            >
              SCREEN
            </button>
            <button
              type="button"
              onPointerDown={fireOneShot('triggerPlayPressed')}
              className="h-7 rounded-full border border-emerald-400/50 bg-slate-900/90 px-2.5 font-display text-[10px] font-bold tracking-wide text-emerald-200 active:scale-95 active:bg-emerald-500/35"
            >
              PLAY
            </button>
          </div>
          <div className="flex gap-1.5">
            <button
              type="button"
              onPointerDown={fireOneShot('crossoverPressed')}
              className="flex h-9 w-[50px] items-center justify-center rounded-xl border border-sky-400/55 bg-sky-950/85 font-display text-[10px] font-extrabold tracking-wide text-sky-100 active:scale-95 active:bg-sky-500/60"
            >
              CROSS
            </button>
            <button
              type="button"
              onPointerDown={fireOneShot('stepbackPressed')}
              className="flex h-9 w-[50px] items-center justify-center rounded-xl border border-amber-400/55 bg-amber-950/85 font-display text-[10px] font-extrabold tracking-wide text-amber-100 active:scale-95 active:bg-amber-500/60"
            >
              STEP
            </button>
          </div>
          <button
            type="button"
            onPointerDown={fireOneShot('passPressed')}
            className="flex h-9 w-[106px] items-center justify-center rounded-xl border border-slate-300/45 bg-slate-900/90 font-display text-xs font-extrabold tracking-wider text-white active:scale-95 active:bg-slate-600/80"
          >
            PASS
          </button>
        </div>

        <button
          type="button"
          onPointerDown={handleShootDown}
          onPointerUp={handleShootUp}
          onPointerCancel={handleShootUp}
          className={`flex h-[78px] w-[78px] flex-col items-center justify-center rounded-full border-2 font-display text-sm font-extrabold tracking-wider text-white shadow-xl transition-transform ${
            shootPressedUi || isShootingActive
              ? 'scale-95 border-emerald-300 bg-emerald-500/90 shadow-emerald-500/40'
              : 'border-amber-300/90 bg-gradient-to-br from-red-600 to-amber-600 shadow-red-900/50 active:scale-95'
          }`}
        >
          <span>SHOOT</span>
          <span className="font-mono-num text-[8px] font-semibold uppercase tracking-widest text-amber-100/90">
            {shootPressedUi || isShootingActive ? 'RELEASE' : 'HOLD'}
          </span>
        </button>
      </div>
    </div>
  );
}

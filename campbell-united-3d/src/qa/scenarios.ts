import type { Game3DEngine } from '../engine3d/game3d';
import { CAMPBELL_UNITED_BASE_ROSTER } from '../engine3d/roster';
import type { Camera3DMode, HumanInput3D, VenueTheme } from '../engine3d/types';

/** Input held over a time window (seconds). moveX/moveY are COURT space: +x right sideline, -y toward the hoop. */
export interface QaHold {
  from: number;
  to: number;
  input: Partial<HumanInput3D>;
}

/** One-frame press at time t (seconds), e.g. { crossoverPressed: true }. */
export interface QaTap {
  t: number;
  input: Partial<HumanInput3D>;
}

export interface QaScenario {
  id: string;
  description: string;
  /** What a reviewer should see happen. The Gemini critique judges the video against this text. */
  expect: string;
  durationSec: number;
  venue: VenueTheme;
  camera: Camera3DMode;
  /** true = user team on offense, false = user team on defense. */
  userOffense: boolean;
  setup?: (engine: Game3DEngine) => void;
  holds: QaHold[];
  taps: QaTap[];
}

function placeHandler(engine: Game3DEngine, x: number, y: number): void {
  engine.skipCheckBall();
  engine.suppressAutoFoulsForDrill();
  const pg = engine.homeTeam[0];
  pg.pos = { x, y };
  pg.vel = { x: 0, y: 0 };
  engine.ball.holderId = pg.id;
  engine.controlledPlayerId = pg.id;
  // Keep the on-ball defender a realistic 5 ft toward the rim.
  const d = engine.awayTeam[0];
  const dx = 25 - x;
  const dy = 5.25 - y;
  const len = Math.max(1, Math.hypot(dx, dy));
  d.pos = { x: x + (dx / len) * 5, y: y + (dy / len) * 5 };
}

export const QA_SCENARIOS: QaScenario[] = [
  {
    id: 'idle_sizeup',
    description: 'Ball handler holds the ball at the top of the key with no input.',
    expect:
      'Ball handler stays in a low athletic crouch with a live dribble that meets his hand, ' +
      'sways/sizes up the defender, and never stands straight up or freezes. Defender is in a low stance.',
    durationSec: 4,
    venue: 'campbell_park',
    camera: '2k_low',
    userOffense: true,
    setup: (e) => placeHandler(e, 25, 29),
    holds: [],
    taps: [],
  },
  {
    id: 'drive_right_layup',
    description: 'Sprint drive from the right wing into a layup, filmed from the sideline camera.',
    expect:
      'Player accelerates downhill from the right wing with a forward lean and legs that match ground speed ' +
      '(no foot sliding), gathers, leaps off one foot, and releases a layup from his hand toward the rim. ' +
      'Defenders should not pass through his body.',
    durationSec: 4.5,
    venue: 'campbell_park',
    camera: 'broadcast_3d',
    userOffense: true,
    setup: (e) => placeHandler(e, 34, 23),
    holds: [
      { from: 0.2, to: 1.55, input: { moveX: -0.45, moveY: -0.9, sprint: true } },
      { from: 1.48, to: 1.78, input: { shootHeld: true } },
    ],
    taps: [
      { t: 1.48, input: { shootJustPressed: true } },
      { t: 1.78, input: { shootJustReleased: true } },
    ],
  },
  {
    id: 'hesi_blowby',
    description: 'Attack from the top, hesitation, then explode toward the rim.',
    expect:
      'Handler attacks, then clearly HESITATES (rises slightly, ball hangs high on the palm, pace slows) ' +
      'for about half a second, then drops low and bursts past the defender toward the rim.',
    durationSec: 4,
    venue: 'campbell_park',
    camera: '2k_low',
    userOffense: true,
    setup: (e) => placeHandler(e, 25, 31),
    holds: [
      { from: 0.1, to: 1.0, input: { moveY: -0.8, sprint: true } },
      { from: 1.0, to: 3.4, input: { moveY: -1.0, sprint: true } },
    ],
    taps: [{ t: 1.0, input: { hesiPressed: true } }],
  },
  {
    id: 'cross_combo',
    description: 'Four dribble-move presses in a row while attacking slowly.',
    expect:
      'Four distinct dribble moves in sequence: crossover, between-the-legs, behind-the-back, in-and-out. ' +
      'The ball should visibly travel from one hand to the other through a low bounce on each cross; ' +
      'body drops low and shifts laterally on each move.',
    durationSec: 4.5,
    venue: 'campbell_park',
    camera: '2k_low',
    userOffense: true,
    setup: (e) => placeHandler(e, 25, 28),
    holds: [{ from: 0, to: 4.5, input: { moveY: -0.35 } }],
    taps: [
      { t: 0.6, input: { crossoverPressed: true } },
      { t: 1.35, input: { crossoverPressed: true } },
      { t: 2.1, input: { crossoverPressed: true } },
      { t: 2.85, input: { crossoverPressed: true } },
    ],
  },
  {
    id: 'stepback_three',
    description: 'Drive in from deep, stepback, then a held-meter jump shot.',
    expect:
      'Handler drives a step, plants, hops back to create space, gathers the ball into a shooting pocket, ' +
      'dips, rises into a jump shot and releases from the hand at the top with a follow-through. ' +
      'The ball should leave the hand, not appear from elsewhere.',
    durationSec: 4.5,
    venue: 'campbell_park',
    camera: '2k_low',
    userOffense: true,
    setup: (e) => placeHandler(e, 25, 30),
    holds: [
      { from: 0.1, to: 0.8, input: { moveY: -1.0 } },
      { from: 1.45, to: 2.05, input: { shootHeld: true } },
    ],
    taps: [
      { t: 0.85, input: { stepbackPressed: true } },
      { t: 1.45, input: { shootJustPressed: true } },
      { t: 2.05, input: { shootJustReleased: true } },
    ],
  },
  {
    id: 'defense_slide',
    description: 'User on defense sliding side to side while the CPU handler attacks.',
    expect:
      'User defender stays in a low, wide defensive stance and slides laterally without crossing his feet ' +
      'or sliding unnaturally; the CPU ball handler dribbles and throws moves (hesi/crossover).',
    durationSec: 5,
    venue: 'campbell_park',
    camera: '2k_low',
    userOffense: false,
    setup: (e) => {
      e.skipCheckBall();
      e.suppressAutoFoulsForDrill();
    },
    holds: [
      { from: 0.2, to: 1.3, input: { moveX: 0.8 } },
      { from: 1.3, to: 2.5, input: { moveX: -0.8 } },
      { from: 2.5, to: 3.7, input: { moveX: 0.8 } },
      { from: 3.7, to: 4.9, input: { moveX: -0.8 } },
    ],
    taps: [],
  },
  {
    id: 'cpu_possession',
    description: 'No user input on defense: watch the CPU offense and both teams\u2019 AI for 6 seconds.',
    expect:
      'CPU offense moves the ball with purpose (drives, passes, a shot). Off-ball players move. ' +
      'Defenders react. Nobody walks through anybody; nobody freezes in a T-pose.',
    durationSec: 6,
    venue: 'campbell_park',
    camera: 'broadcast_3d',
    userOffense: false,
    holds: [],
    taps: [],
  },
  {
    id: 'post_away_christian',
    description: 'Post Away cross-screen frees #44 Christian down low for a vertical catch-and-explode dunk.',
    expect:
      'Off-ball big (#16 Chris) sprints across the paint to set a low-post away screen. #44 Christian flashes off ' +
      'the screen across the lane to the ball-side block wide open, catches the entry pass from #31 Evan, ' +
      'and explodes vertically off two feet for a rim-rattling dunk.',
    durationSec: 5.5,
    venue: 'campbell_park',
    camera: 'broadcast_3d',
    userOffense: true,
    setup: (e) => {
      const cuIds = ['cu_31_evan', 'cu_4_adam', 'cu_7_nick', 'cu_44_christian', 'cu_16_chris'];
      const lineup = cuIds.map((id) => CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === id)!);
      e.setLineup(lineup);
      e.startPossession(true);
      placeHandler(e, 30, 27);
    },
    holds: [{ from: 3.4, to: 3.72, input: { shootHeld: true } }],
    taps: [
      { t: 0.2, input: { callPlayPressed: true } },
      { t: 2.95, input: { passPressed: true } },
      { t: 3.4, input: { shootJustPressed: true } },
      { t: 3.72, input: { shootJustReleased: true } },
    ],
  },
  {
    id: 'check_up_and_fouls',
    description: 'Full pickup check-up toss, blocked dribble/shot until pass-in, drive into Omar/Kevin knockdown foul with full get-up, reset jog, and second check pass-in.',
    expect:
      'Possession begins with a stationary check-up toss at the top of the key (no dribble-in) followed by a pass-in ' +
      'to make play live. When the ball-handler drives into super-strong defender Omar or Kevin, the defender shoves him, ' +
      'a foul is called, the fouled player falls backward onto the court and pushes back up cleanly, players jog back to ' +
      'check up again, and play resumes cleanly after a second pass-in.',
    durationSec: 7.0,
    venue: 'campbell_park',
    camera: 'broadcast_3d',
    userOffense: true,
    setup: (e) => {
      // Put #28 Omar at top check defender (awayTeam[0]) and #18 Kevin on right wing (awayTeam[1])
      const omar = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_28_omar')!;
      const kevin = CAMPBELL_UNITED_BASE_ROSTER.find((p) => p.id === 'pk_18_kevin')!;
      e.awayTeam[0].roster = { ...omar, id: `opp_chk_${omar.id}` };
      e.awayTeam[1].roster = { ...kevin, id: `opp_chk_${kevin.id}` };
      // Tighten Omar/Kevin guard gap cleanly for a lively drive-into-contact foul read
      e.awayTeam[1].pos = { x: 37.5, y: 20.5 };
    },
    holds: [
      { from: 1.25, to: 3.4, input: { moveX: -0.78, moveY: -0.62, sprint: true } },
      { from: 6.25, to: 6.95, input: { moveY: -0.85, sprint: true } },
    ],
    taps: [
      { t: 0.70, input: { shootJustPressed: true } },
      { t: 0.95, input: { iconPassSlot: 1 } },
      { t: 1.95, input: { crossoverPressed: true } },
      { t: 6.0, input: { passPressed: true } },
    ],
  },
];

export function getQaScenario(id: string): QaScenario | null {
  return QA_SCENARIOS.find((s) => s.id === id) ?? null;
}

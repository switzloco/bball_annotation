# Campbell United "Sim" — Architecture & Simulation Design

**Campbell United "Sim"** blends authentic **Majestic League** 5v5 squad data with **Campbell Park** pickup court vibes inside one unified **React + TypeScript + HTML5 Canvas** engine.

## 1. Unified Core Principle

Both **Playable Court Mode ("Majestic 2K" + Campbell Park)** and the **Playbook & Strategy Lab (Play Runner + Batch Monte Carlo Simulator)** execute the **exact same DOM-free simulation kernel** (`src/engine/`).

```text
src/engine/ (Zero React / Zero DOM dependencies)
├── types.ts        # Shared data contracts, attributes, plays, telemetry, box scores
├── rng.ts          # Deterministic SeededRNG (Mulberry32) for reproducible A/B runs
├── court.ts        # 50x47 ft coordinates, 3PT arc, deep zones, driving lane openness
├── roster.ts       # Real Campbell United roster (D1 sorted by verified Majestic stats)
├── shooting.ts     # Deep 3PT range decay, gravity radius, defensive pull, shot evaluation
├── playbook.ts     # Starter half-court sets + custom play cloning & validation
├── engine.ts       # BasketballSimEngine (playable, play_runner, headless_sim modes)
└── simulator.ts    # Batch Monte Carlo runner & A/B strategy comparison aggregator

src/canvas/
├── projection.ts   # Dual camera mapping (2.5D Broadcast perspective & 2D Tactical top-down)
└── renderer.ts     # Majestic hardwood / Campbell Park asphalt, gravity auras, shot meter, VFX

src/audio/
└── sfx.ts          # Procedural Web Audio synthesizer (swish, chain-net, bounce, green chime)

src/components/
├── TopBar.tsx
├── CourtCanvas.tsx
├── PlayModeSidebar.tsx
├── PlaybookLabPanel.tsx
└── RosterPanel.tsx
```

## 2. Half-Court Coordinate System

All physics, spacing, gravity, and playbook waypoints operate in **real-world basketball feet**:

| Landmark | Coordinate / Measure |
|---|---|
| Court Width (`x`) | `0 .. 50 ft` |
| Half-Court Length (`y`) | `0` (baseline) `.. 47 ft` (midcourt) |
| Hoop Center | `(25, 5.25)`, Rim height `z = 10 ft` |
| Paint / Lane | `x ∈ [17, 33]`, `y ∈ [0, 19]` (`16 ft` wide) |
| Corner 3PT Line | `|x - 25| >= 22 ft` (for `y <= 14.08 ft`) |
| 3PT Arc | `23.75 ft` from hoop center |
| Deep 3PT Zone | `26.0 – 29.4 ft` |
| Logo 3PT Zone | `>= 29.5 ft` |

## 3. Deep 3-Point Range & Defensive Gravity Math

### Effective Range (`shooting.ts`)
Each player has an explicit `deepRange` rating (`40..99`) separate from their standard `threePoint` rating:

```ts
effectiveRangeFt = clamp(24.0 + ((deepRange - 50) / 49) * 8.0, 20.0, 32.5)
```

- A `deepRange = 50` player starts losing shooting accuracy sharply beyond `24.0 ft`.
- A `deepRange = 85` spacer (e.g., `#7 Nick Switzer`, `#4 Adam Fecteau`) stays lethal out to `29.7 ft`.
- A `deepRange = 95` volume launcher (e.g., `#8 Eugene Kim`) maintains range out to `31.3 ft`.

### Defensive Gravity & Off-Ball Pull
Standing beyond the arc only stretches the defense if the shooter actually commands respect at that distance:

```ts
if (distToHoop > effectiveRangeFt + 1.5) {
  rangeFactor = exp(-0.22 * (distToHoop - effectiveRangeFt - 1.5))
}
gravity = baseThreat * rangeFactor // 0 .. 1
```

In `computeDefenderTarget()`, every off-ball defender blends between their **man's court position** and a **help/sag spot toward the paint/ball**:
- High `gravity` (`0.8+` at `28 ft`) forces the defender to hug the perimeter (`24–28 ft`), **removing gap help and rim tags**.
- Low `gravity` (`< 0.35`, e.g., non-shooter or player parked past their effective range) lets the defender **sag 6–10 ft toward the paint**, shrinking driving corridors.

### Driving Lane Openness
`computeDrivingLaneOpenness()` samples three driving corridors from the ball-handler to the hoop (`straight`, `left-hip`, `right-hip`, `3.8 ft` wide) and combines:
1. Clearest defender clearance inside the driving lane.
2. Paint congestion (`defenders within 10 ft of rim`).
3. Average off-ball defender distance from the hoop.

This metric is displayed **live** on the court overlay and aggregated across hundreds of possessions in the **Strategy Simulator A/B Lab**.

## 4. Playbook & Tendency Loop

Every play is a sequence of `PlayWaypoint` arrays per offensive slot (`0..4` = `PG, SG, SF, PF, C`) with semantic actions:
`spot` | `deep_spot` | `cut` | `screen` | `roll` | `pop` | `drive` | `flare`.

During `'play_runner'` and `'headless_sim'` modes (and for AI teammates when pressing `P` in `'playable'` mode):
- Players progress smoothly along their assigned waypoints with screen-contact physics.
- The ball handler dynamically reads **open shots (including deep 3s)**, **driving lane openness (attacking downhill or stopping for a pull-up midrange)**, **drive-and-kick opportunities**, and **late-clock creation**.

## 5. Data Integrity & Roster Ordering

Player profiles in `src/engine/roster.ts` are grounded in `data/cu_franchise_roster.json` and ordered deterministically by verified competitive metrics (`GameScore / GP / MPG`, Anti-Sycophancy Guardrail `D1`). Default ball-handler control targets **slot 0 (`PG`)** dynamically rather than hardcoding any individual player name (`D5`).

## 6. Phase 2+ Roadmap
- Full-court 5v5 transition & leak-out game flow
- Opponent-specific real Majestic League scouting presets (Ricecookers, TMT, Latto Talent, Mustangs) loaded directly from `data/cu_opponents_history.json`
- Animated multi-game season/tournament bracket ("Majestic Sunday Playoffs")
- Local replay scrubber & highlight clip export of game-winners

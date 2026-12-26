# Campbell United 3D — Unity 6 URP Project Scaffold

This folder is pre-staged so you can open and run **Campbell United 3D** in Unity `6000.3.31f1` URP the moment you're back at your Windows PC (while keeping both live Cloud Run web games completely intact!).

## What Is Already Built & Verified Remotely
- **`Assets/_Project/Resources/CampbellRoster.json`** — All 33 verified Campbell United + Campbell Park players (Donnie `#5`, Spider `#10`, Skinny Mo `#2`, Kevin `#18` Black; Stocky Mo `#22` Palestinian; Park Josh `#15` left-handed curly hair).
- **`Assets/_Project/Scripts/Core/` (`CampbellSim.Core`, `netstandard2.1`)** — Zero-UnityEngine C# 5v5 two-way engine, 3D rim torus + backboard bank physics, 36-node spring-Verlet chain/nylon net, vertical shot-blocking reach, and unit tests in `CoreSolution/CampbellSim.Core.Tests/` (passing on user-scope .NET 8 SDK).
- **`Assets/_Project/Models/`** — 12 binary glTF 2.0 `.glb` assets (`campbell_park_outdoor_3d.glb`, `majestic_2k_arena_3d.glb`, and 10 articulated player rigs) importable directly via `glTFast` (`com.unity.cloud.gltfast`).
- **`Assets/_Project/Shaders/CampbellCelToon.shader`** — Unity 6 URP 3-band cel-shaded toon shader ("Archer × NBA 2K").
- **`Assets/_Project/Scripts/Runtime/`** — Auto-bootstrapping Unity 6 runtime (`CampbellMatchBootstrap`, `CampbellEnvironmentView`, `CampbellHumanoidRigView`, `CampbellTwoKCamera`, `CampbellMobileTouchHUD`).

## Opening at Your PC
Because drive `C:` currently has **~8.7–9.5 GB free**, run [SETUP_WHEN_AT_PC.ps1](./SETUP_WHEN_AT_PC.ps1) only after freeing at least **22 GB** on `C:` — it safely checks free space first before running sign-in, Personal license activation, and installing Unity `6000.3.31f1` (`webgl` + `android`).

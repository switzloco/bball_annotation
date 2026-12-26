using CampbellSim.Core;
using UnityEngine;
using UnityEngine.InputSystem;

namespace CampbellSim.Runtime
{
    /// <summary>
    /// Minimal zero-asset safe-area mobile & keyboard input shell with [Park | 2K] venue switcher,
    /// camera toggle, scorebug strip, and context-sensitive Offense/Defense controls.
    /// </summary>
    public class CampbellMobileTouchHUD : MonoBehaviour
    {
        private CampbellMatchBootstrap match;
        private bool shootHeld;
        private bool shootJustPressed;
        private bool shootJustReleased;
        private bool crossPressed;
        private bool stepPressed;
        private bool blockPressed;
        private bool stealPressed;
        private bool switchPressed;

        public void Bind(CampbellMatchBootstrap bootstrap) => match = bootstrap;

        public HumanInputState SampleInput()
        {
            var inp = HumanInputState.Empty;
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) inp.MoveX -= 1f;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) inp.MoveX += 1f;
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) inp.MoveY -= 1f;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) inp.MoveY += 1f;
                inp.Sprint = kb.leftShiftKey.isPressed || kb.rightShiftKey.isPressed;
                if (kb.spaceKey.wasPressedThisFrame) shootJustPressed = true;
                if (kb.spaceKey.wasReleasedThisFrame) shootJustReleased = true;
                shootHeld = kb.spaceKey.isPressed;
                if (kb.qKey.wasPressedThisFrame) crossPressed = true;
                if (kb.eKey.wasPressedThisFrame) stepPressed = true;
                if (kb.bKey.wasPressedThisFrame) blockPressed = true;
                if (kb.xKey.wasPressedThisFrame) stealPressed = true;
                if (kb.vKey.wasPressedThisFrame) switchPressed = true;
            }

            inp.ShootHeld = shootHeld;
            inp.ShootJustPressed = shootJustPressed;
            inp.ShootJustReleased = shootJustReleased;
            inp.CrossoverPressed = crossPressed;
            inp.StepbackPressed = stepPressed;
            inp.BlockPressed = blockPressed;
            inp.StealPressed = stealPressed;
            inp.SwitchDefPressed = switchPressed;

            shootJustPressed = false;
            shootJustReleased = false;
            crossPressed = false;
            stepPressed = false;
            blockPressed = false;
            stealPressed = false;
            switchPressed = false;
            return inp;
        }

        private void OnGUI()
        {
            if (match == null || match.Engine == null) return;
            var eng = match.Engine;
            var safe = Screen.safeArea;
            float top = Screen.height - safe.yMax + 8f;

            GUILayout.BeginArea(new Rect(safe.x + 8f, top, safe.width - 16f, 44f));
            GUILayout.BeginHorizontal();
            GUILayout.Label($"<b>YOU {eng.OffenseScore} | OPP {eng.DefenseScore} | {eng.ShotClock:F1}s</b>", GUILayout.Width(210));
            if (GUILayout.Button(eng.Venue == VenueTheme.CampbellPark ? "[Park*]" : "Park", GUILayout.Width(64)))
                match.SetVenue(VenueTheme.CampbellPark);
            if (GUILayout.Button(eng.Venue == VenueTheme.MajesticHardwood ? "[2K*]" : "2K", GUILayout.Width(52)))
                match.SetVenue(VenueTheme.MajesticHardwood);
            if (GUILayout.Button($"Cam: {match.TwoKCamera?.Preset}", GUILayout.Width(120)))
                match.TwoKCamera?.CyclePreset();
            GUILayout.EndHorizontal();
            GUILayout.EndArea();
        }
    }
}

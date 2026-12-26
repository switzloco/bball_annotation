using System.Collections.Generic;
using CampbellSim.Core;
using UnityEngine;

namespace CampbellSim.Runtime
{
    /// <summary>
    /// Auto-bootstraps the playable 3D outdoor Campbell Park match even in an empty URP scene.
    /// Zero manual Inspector wiring required — press Play in Unity 6 to hoop!
    /// </summary>
    public class CampbellMatchBootstrap : MonoBehaviour
    {
        public TwoWayGameEngine Engine { get; private set; }
        public CampbellEnvironmentView EnvironmentView { get; private set; }
        public CampbellTwoKCamera TwoKCamera { get; private set; }
        public CampbellMobileTouchHUD Hud { get; private set; }

        private readonly Dictionary<string, CampbellHumanoidRigView> rigs = new Dictionary<string, CampbellHumanoidRigView>();
        private Transform ballTransform;
        private CampbellRosterRoot rosterRoot;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void EnsureBootstrap()
        {
            if (FindFirstObjectByType<CampbellMatchBootstrap>() != null) return;
            var go = new GameObject("CampbellUnitedMatchBootstrap");
            go.AddComponent<CampbellMatchBootstrap>();
            DontDestroyOnLoad(go);
        }

        private void Awake()
        {
            var jsonAsset = Resources.Load<TextAsset>("CampbellRoster");
            if (jsonAsset != null)
            {
                rosterRoot = JsonUtility.FromJson<CampbellRosterRoot>(jsonAsset.text);
            }
            if (rosterRoot == null || rosterRoot.roster == null || rosterRoot.roster.Count == 0)
            {
                Debug.LogWarning("CampbellRoster.json not found in Resources; falling back to minimal squad.");
                return;
            }

            var home = RosterHelper.GetFive(rosterRoot, RosterHelper.ParkCrewDefaultFiveIds);
            var away = RosterHelper.GetFive(rosterRoot, RosterHelper.CampbellUnitedCoreFiveIds);
            Engine = new TwoWayGameEngine(home, away, VenueTheme.CampbellPark);

            EnvironmentView = gameObject.AddComponent<CampbellEnvironmentView>();
            EnvironmentView.ApplyVenue(Engine.Venue);

            var ballGo = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            ballGo.name = "Basketball";
            ballGo.transform.localScale = Vector3.one * (Physics3DSolver.BallRadiusFt * 2.25f);
            ballGo.GetComponent<Renderer>().material.color = new Color(0.92f, 0.35f, 0.05f);
            ballTransform = ballGo.transform;

            foreach (var p in Engine.GetAllPlayers())
            {
                bool isHome = p.Id.StartsWith("home_");
                var rigGo = new GameObject($"Rig_{p.Id}");
                var rig = rigGo.AddComponent<CampbellHumanoidRigView>();
                rig.Initialize(p.Roster, isHome ? new Color(0.06f, 0.46f, 0.43f) : new Color(0.72f, 0.11f, 0.11f));
                rigs[p.Id] = rig;
            }

            var cam = Camera.main ?? new GameObject("Main Camera").AddComponent<Camera>();
            cam.tag = "MainCamera";
            TwoKCamera = cam.gameObject.AddComponent<CampbellTwoKCamera>();

            Hud = gameObject.AddComponent<CampbellMobileTouchHUD>();
            Hud.Bind(this);
        }

        public void SetVenue(VenueTheme venue)
        {
            if (Engine == null) return;
            Engine.Venue = venue;
            Engine.Rules = venue == VenueTheme.CampbellPark ? RulesMode.Park1s2s : RulesMode.Majestic2s3s;
            EnvironmentView?.ApplyVenue(venue);
        }

        private void Update()
        {
            if (Engine == null) return;
            var input = Hud != null ? Hud.SampleInput() : HumanInputState.Empty;
            Engine.Step(Time.deltaTime, input);

            // Sync basketball in Unity Y-up space
            if (ballTransform != null)
            {
                ballTransform.position = CourtToUnity(Engine.Ball.Pos.X, Engine.Ball.Pos.Y, Engine.Ball.Pos.Z);
            }

            // Sync 10 articulated players with lefty/righty release animations
            foreach (var p in Engine.GetAllPlayers())
            {
                if (rigs.TryGetValue(p.Id, out var rig))
                {
                    rig.Sync(p, p.Id == Engine.ControlledPlayerId, p.Id == Engine.Ball.HolderId);
                }
            }

            // Sync dynamic 36-node Verlet chain/nylon net
            EnvironmentView?.SyncNet(Engine.Net, Engine.RimShakeTimer);

            // Smooth 2K camera tracking active ball-handler / shot flight
            var focus = Engine.FindPlayer(Engine.ControlledPlayerId) ?? Engine.HomeTeam[0];
            float fx = Engine.Ball.InFlight ? Mathf.Lerp(focus.Pos.X, Engine.Ball.Pos.X, 0.45f) : focus.Pos.X;
            float fy = Engine.Ball.InFlight ? Mathf.Max(8f, Engine.Ball.Pos.Y) : focus.Pos.Y;
            TwoKCamera?.Track(CourtToUnity(fx, fy, 4.2f), CourtToUnity(25f, 5.25f, 10f));
        }

        public static Vector3 CourtToUnity(float x, float y, float z = 0f)
        {
            return new Vector3(x - Physics3DSolver.CourtWidth * 0.5f, z, y - Physics3DSolver.CourtLength * 0.5f);
        }
    }
}

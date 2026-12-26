using CampbellSim.Core;
using UnityEngine;

namespace CampbellSim.Runtime
{
    /// <summary>
    /// Manages Campbell Park outdoor daylight environment vs Majestic 2K indoor arena,
    /// plus the live 36-node Verlet chain/nylon net LineRenderer.
    /// </summary>
    public class CampbellEnvironmentView : MonoBehaviour
    {
        private GameObject parkRoot;
        private GameObject arenaRoot;
        private LineRenderer netRenderer;
        private Transform rimVisual;

        public void ApplyVenue(VenueTheme venue)
        {
            EnsureBuilt();
            bool isPark = venue == VenueTheme.CampbellPark;
            parkRoot.SetActive(isPark);
            arenaRoot.SetActive(!isPark);
            RenderSettings.fog = true;
            RenderSettings.fogColor = isPark ? new Color(0.73f, 0.90f, 0.99f) : new Color(0.04f, 0.06f, 0.10f);
            RenderSettings.fogStartDistance = 75f;
            RenderSettings.fogEndDistance = 215f;
            netRenderer.startColor = isPark ? new Color(0.80f, 0.84f, 0.88f) : Color.white;
            netRenderer.endColor = isPark ? new Color(0.72f, 0.78f, 0.84f) : Color.white;
        }

        private void EnsureBuilt()
        {
            if (parkRoot != null) return;

            parkRoot = new GameObject("CampbellParkOutdoor");
            arenaRoot = new GameObject("Majestic2KArena");

            // Outdoor grass + emerald court + terracotta key
            CreatePlane(parkRoot.transform, "Lawn", new Vector3(0, -0.25f, 0), new Vector2(180, 180), new Color(0.25f, 0.49f, 0.23f));
            CreatePlane(parkRoot.transform, "CourtEmerald", Vector3.zero, new Vector2(50, 47), new Color(0.15f, 0.42f, 0.35f));
            CreatePlane(parkRoot.transform, "KeyTerracotta", new Vector3(0, 0.02f, -14f), new Vector2(16, 19), new Color(0.76f, 0.25f, 0.05f));

            // Indoor maple court + crimson key
            CreatePlane(arenaRoot.transform, "Hardwood", Vector3.zero, new Vector2(50, 47), new Color(0.78f, 0.55f, 0.31f));
            CreatePlane(arenaRoot.transform, "KeyCrimson", new Vector3(0, 0.02f, -14f), new Vector2(16, 19), new Color(0.60f, 0.11f, 0.11f));

            // Rim torus stand-in
            var rimGo = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            rimGo.name = "RimVisual";
            rimGo.transform.position = CampbellMatchBootstrap.CourtToUnity(Physics3DSolver.HoopX, Physics3DSolver.HoopY, Physics3DSolver.RimZ);
            rimGo.transform.localScale = new Vector3(1.5f, 0.08f, 1.5f);
            rimGo.GetComponent<Renderer>().material.color = new Color(0.92f, 0.35f, 0.05f);
            rimVisual = rimGo.transform;

            // Sun / Arena directional light
            var lightGo = new GameObject("PrimaryDirectionalLight");
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 1.6f;
            light.shadows = LightShadows.Soft;
            lightGo.transform.rotation = Quaternion.Euler(48f, -35f, 0f);

            // Dynamic 36-node Verlet net renderer
            var netGo = new GameObject("VerletNet3D");
            netRenderer = netGo.AddComponent<LineRenderer>();
            netRenderer.startWidth = 0.05f;
            netRenderer.endWidth = 0.04f;
            netRenderer.material = new Material(Shader.Find("Sprites/Default"));
            netRenderer.positionCount = VerletNet3D.Cols * 2;
        }

        private static void CreatePlane(Transform parent, string name, Vector3 pos, Vector2 size, Color color)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = name;
            go.transform.SetParent(parent);
            go.transform.position = pos;
            go.transform.localScale = new Vector3(size.x, 0.04f, size.y);
            go.GetComponent<Renderer>().material.color = color;
        }

        public void SyncNet(VerletNet3D net, float rimShakeTimer)
        {
            if (netRenderer == null || net == null) return;
            float shake = rimShakeTimer > 0f ? Mathf.Sin(rimShakeTimer * 52f) * 0.14f : 0f;
            if (rimVisual != null)
            {
                rimVisual.position = CampbellMatchBootstrap.CourtToUnity(Physics3DSolver.HoopX + shake, Physics3DSolver.HoopY, Physics3DSolver.RimZ);
            }
            int idx = 0;
            for (int c = 0; c < VerletNet3D.Cols; c++)
            {
                var top = net.Nodes[c].Pos;
                var bot = net.Nodes[(VerletNet3D.Rings - 1) * VerletNet3D.Cols + c].Pos;
                netRenderer.SetPosition(idx++, CampbellMatchBootstrap.CourtToUnity(top.X, top.Y, top.Z));
                netRenderer.SetPosition(idx++, CampbellMatchBootstrap.CourtToUnity(bot.X, bot.Y, bot.Z));
            }
        }
    }
}

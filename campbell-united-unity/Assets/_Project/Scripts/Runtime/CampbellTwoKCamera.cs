using UnityEngine;

namespace CampbellSim.Runtime
{
    public enum UnityCameraPreset { TwoKLow, Broadcast3D, ParkCourtside }

    public class CampbellTwoKCamera : MonoBehaviour
    {
        public UnityCameraPreset Preset = UnityCameraPreset.TwoKLow;
        private Camera cam;

        private void Awake()
        {
            cam = GetComponent<Camera>();
        }

        public void CyclePreset()
        {
            Preset = Preset == UnityCameraPreset.TwoKLow
                ? UnityCameraPreset.Broadcast3D
                : Preset == UnityCameraPreset.Broadcast3D
                    ? UnityCameraPreset.ParkCourtside
                    : UnityCameraPreset.TwoKLow;
        }

        public void Track(Vector3 focusWorld, Vector3 rimWorld)
        {
            if (cam == null) return;
            bool portrait = Screen.width < Screen.height;
            Vector3 targetPos;
            Vector3 lookAt;

            if (Preset == UnityCameraPreset.TwoKLow)
            {
                float back = portrait ? 31f : 25.5f;
                targetPos = new Vector3(Mathf.Clamp(focusWorld.x * 0.42f, -11f, 11f), portrait ? 15.5f : 13f, Mathf.Max(focusWorld.z + back, 27.5f));
                lookAt = new Vector3(focusWorld.x * 0.25f, portrait ? 5.6f : 6.4f, Mathf.Lerp(focusWorld.z, rimWorld.z, 0.72f));
                cam.fieldOfView = portrait ? 60f : 52f;
            }
            else if (Preset == UnityCameraPreset.Broadcast3D)
            {
                targetPos = new Vector3(portrait ? 48f : 44f, portrait ? 24f : 20f, 6f);
                lookAt = new Vector3(focusWorld.x * 0.35f, 5f, Mathf.Lerp(focusWorld.z, rimWorld.z, 0.42f));
                cam.fieldOfView = portrait ? 56f : 46f;
            }
            else
            {
                targetPos = new Vector3(-30f, 12.5f, 22f);
                lookAt = new Vector3(Mathf.Lerp(focusWorld.x, rimWorld.x, 0.35f), 6.2f, Mathf.Lerp(focusWorld.z, rimWorld.z, 0.55f));
                cam.fieldOfView = portrait ? 58f : 50f;
            }

            float t = 1f - Mathf.Exp(-5.2f * Time.deltaTime);
            transform.position = Vector3.Lerp(transform.position, targetPos, t);
            transform.LookAt(lookAt);
        }
    }
}

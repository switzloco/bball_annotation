using CampbellSim.Core;
using UnityEngine;

namespace CampbellSim.Runtime
{
    /// <summary>
    /// Drives articulated 3D humanoid limbs scaled by heightInches, buildType, skinTone,
    /// Donnie's athletic glasses, and authentic lefty vs righty release & dribble arms.
    /// </summary>
    public class CampbellHumanoidRigView : MonoBehaviour
    {
        private RosterPlayer roster;
        private Transform leftArm;
        private Transform rightArm;
        private Transform leftLeg;
        private Transform rightLeg;
        private GameObject haloRing;

        public void Initialize(RosterPlayer player, Color jerseyColor)
        {
            roster = player;
            var bio = player.biometrics;
            ColorUtility.TryParseHtmlString(bio.skinTone, out var skinCol);
            ColorUtility.TryParseHtmlString(bio.hairColor, out var hairCol);
            ColorUtility.TryParseHtmlString(bio.shoeColor, out var shoeCol);

            float hScale = Mathf.Clamp(bio.heightInches / 73f, 0.86f, 1.18f);
            float wScale = bio.buildType == "power" ? 1.15f : bio.buildType == "stocky" ? 1.14f : bio.buildType == "lean" ? 0.90f : 1.0f;
            transform.localScale = new Vector3(wScale, hScale, wScale);

            CreatePart(PrimitiveType.Cube, transform, "Torso", new Vector3(0, 4.25f, 0), new Vector3(1.36f, 1.9f, 0.76f), jerseyColor);
            CreatePart(PrimitiveType.Cube, transform, "Pelvis", new Vector3(0, 3.05f, 0), new Vector3(1.18f, 0.72f, 0.72f), new Color(0.07f, 0.09f, 0.15f));
            CreatePart(PrimitiveType.Sphere, transform, "Head", new Vector3(0, 5.88f, 0), Vector3.one * 1.12f, skinCol);

            if (bio.hairStyle != "bald")
            {
                CreatePart(PrimitiveType.Sphere, transform, "Hair", new Vector3(0, 6.20f, -0.04f), new Vector3(1.14f, bio.hairStyle == "curly" ? 0.72f : 0.45f, 1.12f), hairCol);
            }
            if (bio.glasses)
            {
                var rim = new Color(0.8f, 0.84f, 0.88f);
                CreatePart(PrimitiveType.Cube, transform, "Glasses", new Vector3(0, 5.93f, 0.56f), new Vector3(0.82f, 0.18f, 0.08f), rim);
            }

            leftArm = CreatePivot("LeftArmPivot", new Vector3(-0.85f, 5.02f, 0), skinCol, false);
            rightArm = CreatePivot("RightArmPivot", new Vector3(0.85f, 5.02f, 0), skinCol, false);
            leftLeg = CreatePivot("LeftLegPivot", new Vector3(-0.36f, 3.05f, 0), shoeCol, true);
            rightLeg = CreatePivot("RightLegPivot", new Vector3(0.36f, 3.05f, 0), shoeCol, true);

            haloRing = CreatePart(PrimitiveType.Cylinder, transform, "HaloRing", new Vector3(0, 0.05f, 0), new Vector3(2.8f, 0.02f, 2.8f), Color.yellow);
            haloRing.SetActive(false);
        }

        private Transform CreatePivot(string name, Vector3 localPos, Color limbColor, bool isLeg)
        {
            var pv = new GameObject(name).transform;
            pv.SetParent(transform);
            pv.localPosition = localPos;
            CreatePart(
                PrimitiveType.Capsule,
                pv,
                $"{name}_Mesh",
                new Vector3(0, isLeg ? -1.45f : -1.0f, 0),
                isLeg ? new Vector3(0.38f, 1.45f, 0.38f) : new Vector3(0.30f, 1.05f, 0.30f),
                limbColor
            );
            return pv;
        }

        private static GameObject CreatePart(PrimitiveType type, Transform parent, string name, Vector3 pos, Vector3 scale, Color color)
        {
            var go = GameObject.CreatePrimitive(type);
            go.name = name;
            go.transform.SetParent(parent);
            go.transform.localPosition = pos;
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().material.color = color;
            return go;
        }

        public void Sync(CourtPlayerState state, bool isControlled, bool hasBall)
        {
            transform.position = CampbellMatchBootstrap.CourtToUnity(state.Pos.X, state.Pos.Y, state.JumpZ);
            transform.rotation = Quaternion.Euler(0f, state.Facing * Mathf.Rad2Deg, 0f);
            haloRing.SetActive(isControlled || hasBall);

            float swing = Mathf.Sin(state.StridePhase) * 28f;
            leftLeg.localRotation = Quaternion.Euler(swing, 0f, 0f);
            rightLeg.localRotation = Quaternion.Euler(-swing, 0f, 0f);

            bool isLefty = roster.biometrics.dominantHand == "L";
            bool shooting = state.MoveType == PlayerMoveType.Jumpshot || state.MoveType == PlayerMoveType.Pullup || state.MoveType == PlayerMoveType.Layup;
            if (shooting)
            {
                leftArm.localRotation = Quaternion.Euler(isLefty ? -158f : -122f, 0f, 0f);
                rightArm.localRotation = Quaternion.Euler(isLefty ? -122f : -158f, 0f, 0f);
            }
            else if (state.MoveType == PlayerMoveType.Contest || state.MoveType == PlayerMoveType.Rebound)
            {
                leftArm.localRotation = Quaternion.Euler(-150f, 0f, 0f);
                rightArm.localRotation = Quaternion.Euler(-150f, 0f, 0f);
            }
            else if (hasBall)
            {
                float d = Mathf.Sin(state.DribblePhase * 2f) * 18f;
                leftArm.localRotation = Quaternion.Euler(state.ActiveDribbleHand == "L" ? -50f + d : -24f, 0f, 0f);
                rightArm.localRotation = Quaternion.Euler(state.ActiveDribbleHand == "R" ? -50f + d : -24f, 0f, 0f);
            }
            else
            {
                leftArm.localRotation = Quaternion.Euler(-swing * 0.6f, 0f, 0f);
                rightArm.localRotation = Quaternion.Euler(swing * 0.6f, 0f, 0f);
            }
        }
    }
}

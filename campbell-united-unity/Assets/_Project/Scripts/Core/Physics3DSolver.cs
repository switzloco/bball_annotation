using System;
using System.Collections.Generic;

namespace CampbellSim.Core
{
    public class NetNode3D
    {
        public Vec3 Pos;
        public Vec3 Prev;
        public Vec3 Rest;
        public bool Pinned;
    }

    public struct NetSpring3D
    {
        public int A;
        public int B;
        public float RestLen;
        public float Stiffness;
    }

    /// <summary>
    /// 36-node spring-Verlet 3D net solver matching Campbell United 3D WebGL physics.
    /// Renders silver chain-link nets at Campbell Park and white nylon at Majestic 2K.
    /// </summary>
    public class VerletNet3D
    {
        public const int Rings = 3;
        public const int Cols = 12;

        public readonly List<NetNode3D> Nodes = new List<NetNode3D>();
        public readonly List<NetSpring3D> Springs = new List<NetSpring3D>();

        public VerletNet3D()
        {
            const float netHeight = 1.65f;
            for (int r = 0; r < Rings; r++)
            {
                float t = r / (float)(Rings - 1);
                float radius = Physics3DSolver.RimRadiusFt * (0.98f - t * 0.40f);
                float z = Physics3DSolver.RimZ - 0.05f - t * netHeight;
                for (int c = 0; c < Cols; c++)
                {
                    float angle = (c / (float)Cols) * (float)(Math.PI * 2.0) + r * 0.24f;
                    var pos = new Vec3(
                        Physics3DSolver.HoopX + (float)Math.Cos(angle) * radius,
                        Physics3DSolver.HoopY + (float)Math.Sin(angle) * radius,
                        z
                    );
                    Nodes.Add(new NetNode3D { Pos = pos, Prev = pos, Rest = pos, Pinned = r == 0 });
                }
            }

            int Idx(int r, int c) => r * Cols + ((c + Cols) % Cols);
            for (int r = 0; r < Rings; r++)
            {
                for (int c = 0; c < Cols; c++)
                {
                    AddSpring(Idx(r, c), Idx(r, c + 1), 0.72f);
                    if (r < Rings - 1)
                    {
                        AddSpring(Idx(r, c), Idx(r + 1, c), 0.90f);
                        AddSpring(Idx(r, c), Idx(r + 1, c - 1), 0.65f);
                    }
                }
            }
        }

        private void AddSpring(int a, int b, float stiffness)
        {
            Springs.Add(new NetSpring3D
            {
                A = a,
                B = b,
                RestLen = Physics3DSolver.Dist3D(Nodes[a].Pos, Nodes[b].Pos),
                Stiffness = stiffness
            });
        }

        public void ApplyImpulse(Vec3 origin, Vec3 force, float radius = 1.6f)
        {
            foreach (var n in Nodes)
            {
                if (n.Pinned) continue;
                float d = Physics3DSolver.Dist3D(n.Pos, origin);
                if (d < radius)
                {
                    float w = 1f - d / radius;
                    n.Prev.X -= force.X * w;
                    n.Prev.Y -= force.Y * w;
                    n.Prev.Z -= force.Z * w;
                }
            }
        }

        public void Step(float dt, Vec3 ballPos, Vec3 ballVel, float windX = 0f)
        {
            float subDt = Math.Min(0.025f, dt);
            const float damping = 0.935f;
            float g = -Physics3DSolver.GravityFtS2 * 0.42f * subDt * subDt;

            foreach (var n in Nodes)
            {
                if (n.Pinned) continue;
                float vx = (n.Pos.X - n.Prev.X) * damping;
                float vy = (n.Pos.Y - n.Prev.Y) * damping;
                float vz = (n.Pos.Z - n.Prev.Z) * damping;
                n.Prev = n.Pos;

                const float restore = 0.015f;
                n.Pos.X += vx + (n.Rest.X - n.Pos.X) * restore + windX * subDt * subDt * 0.35f;
                n.Pos.Y += vy + (n.Rest.Y - n.Pos.Y) * restore;
                n.Pos.Z += vz + g + (n.Rest.Z - n.Pos.Z) * restore;

                float dx = n.Pos.X - ballPos.X;
                float dy = n.Pos.Y - ballPos.Y;
                float dz = n.Pos.Z - ballPos.Z;
                float distSq = dx * dx + dy * dy + dz * dz;
                float minD = Physics3DSolver.BallRadiusFt + 0.14f;
                if (distSq > 1e-6f && distSq < minD * minD)
                {
                    float d = (float)Math.Sqrt(distSq);
                    float push = minD - d;
                    n.Pos.X += (dx / d) * push * 0.72f + ballVel.X * 0.0022f;
                    n.Pos.Y += (dy / d) * push * 0.72f + ballVel.Y * 0.0022f;
                    n.Pos.Z += (dz / d) * push * 0.35f + ballVel.Z * 0.0018f;
                }
            }

            for (int it = 0; it < 3; it++)
            {
                foreach (var s in Springs)
                {
                    var na = Nodes[s.A];
                    var nb = Nodes[s.B];
                    float dx = nb.Pos.X - na.Pos.X;
                    float dy = nb.Pos.Y - na.Pos.Y;
                    float dz = nb.Pos.Z - na.Pos.Z;
                    float len = (float)Math.Sqrt(dx * dx + dy * dy + dz * dz);
                    if (len < 1e-5f) continue;
                    float diff = ((len - s.RestLen) / len) * 0.5f * s.Stiffness;
                    if (!na.Pinned && !nb.Pinned)
                    {
                        na.Pos.X += dx * diff; na.Pos.Y += dy * diff; na.Pos.Z += dz * diff;
                        nb.Pos.X -= dx * diff; nb.Pos.Y -= dy * diff; nb.Pos.Z -= dz * diff;
                    }
                    else if (na.Pinned && !nb.Pinned)
                    {
                        nb.Pos.X -= dx * diff * 2f; nb.Pos.Y -= dy * diff * 2f; nb.Pos.Z -= dz * diff * 2f;
                    }
                    else if (!na.Pinned && nb.Pinned)
                    {
                        na.Pos.X += dx * diff * 2f; na.Pos.Y += dy * diff * 2f; na.Pos.Z += dz * diff * 2f;
                    }
                }
            }
        }
    }

    public static class Physics3DSolver
    {
        public const float CourtWidth = 50f;
        public const float CourtLength = 47f;
        public const float HoopX = 25f;
        public const float HoopY = 5.25f;
        public const float BackboardY = 4.0f;
        public const float RimZ = 10.0f;
        public const float RimRadiusFt = 0.75f;
        public const float RimTubeRadiusFt = 0.085f;
        public const float BallRadiusFt = 0.395f;
        public const float ThreeArcRadius = 23.75f;
        public const float CornerThreeXDist = 22.0f;
        public const float DeepThreeThreshold = 26.0f;
        public const float LogoThreeThreshold = 29.5f;
        public const float GravityFtS2 = 32.174f;

        public static float Clamp(float v, float min, float max) => v < min ? min : (v > max ? max : v);

        public static float Dist2D(Vec2 a, Vec2 b)
        {
            float dx = a.X - b.X;
            float dy = a.Y - b.Y;
            return (float)Math.Sqrt(dx * dx + dy * dy);
        }

        public static float Dist3D(Vec3 a, Vec3 b)
        {
            float dx = a.X - b.X;
            float dy = a.Y - b.Y;
            float dz = a.Z - b.Z;
            return (float)Math.Sqrt(dx * dx + dy * dy + dz * dz);
        }

        public static bool IsThreePointer(Vec2 pos)
        {
            float dx = Math.Abs(pos.X - HoopX);
            if (pos.Y <= 14.0f) return dx >= CornerThreeXDist;
            float d = (float)Math.Sqrt(dx * dx + (pos.Y - HoopY) * (pos.Y - HoopY));
            return d >= ThreeArcRadius;
        }

        public static float GetStandingReachFt(int heightInches) => (heightInches / 12f) * 1.33f;

        public static Vec3 SolveBallisticShot(Vec3 start, Vec3 target, float apexHeightFt)
        {
            float safeApex = Math.Max(apexHeightFt, Math.Max(start.Z + 1.2f, target.Z + 1.5f));
            float vz0 = (float)Math.Sqrt(2f * GravityFtS2 * (safeApex - start.Z));
            float tUp = vz0 / GravityFtS2;
            float tDown = (float)Math.Sqrt((2f * (safeApex - target.Z)) / GravityFtS2);
            float totalT = Math.Max(0.28f, tUp + tDown);
            return new Vec3((target.X - start.X) / totalT, (target.Y - start.Y) / totalT, vz0);
        }

        public static (bool ScoredBasket, bool HitBackboard) StepBallPhysics3D(
            Ball3DState ball,
            float dt,
            float simTime,
            bool isPark,
            VerletNet3D net,
            Action onRimHit,
            Action<SoundEventType> onSound)
        {
            const int subSteps = 3;
            float h = dt / subSteps;
            bool scored = false;
            bool hitBackboard = false;

            for (int s = 0; s < subSteps; s++)
            {
                ball.PrevZ = ball.Pos.Z;
                ball.Vel.Z -= GravityFtS2 * h;
                ball.Pos.X += ball.Vel.X * h;
                ball.Pos.Y += ball.Vel.Y * h;
                ball.Pos.Z += ball.Vel.Z * h;

                // 1. Backboard bank plane
                float minY = BackboardY + BallRadiusFt;
                if (ball.Pos.Y < minY &&
                    ball.Pos.Y > BackboardY - 0.5f &&
                    ball.Vel.Y < 0f &&
                    Math.Abs(ball.Pos.X - HoopX) <= 3.1f &&
                    ball.Pos.Z >= RimZ - 0.45f &&
                    ball.Pos.Z <= RimZ + 3.25f)
                {
                    ball.Pos.Y = minY;
                    ball.Vel.Y = Math.Abs(ball.Vel.Y) * 0.58f;
                    ball.Vel.X *= 0.84f;
                    ball.Vel.Z *= 0.82f;
                    hitBackboard = true;
                    ball.HasHitRim = true;
                    onSound?.Invoke(SoundEventType.Backboard);
                }

                // 2. 3D rim torus collision
                float dx = ball.Pos.X - HoopX;
                float dy = ball.Pos.Y - HoopY;
                float horiz = (float)Math.Sqrt(dx * dx + dy * dy);
                float ringX = horiz > 1e-4f ? HoopX + (dx / horiz) * RimRadiusFt : HoopX + RimRadiusFt;
                float ringY = horiz > 1e-4f ? HoopY + (dy / horiz) * RimRadiusFt : HoopY;
                float cx = ball.Pos.X - ringX;
                float cy = ball.Pos.Y - ringY;
                float cz = ball.Pos.Z - RimZ;
                float rimDist = (float)Math.Sqrt(cx * cx + cy * cy + cz * cz);
                float contactDist = BallRadiusFt + RimTubeRadiusFt;

                if (rimDist > 1e-4f && rimDist < contactDist)
                {
                    float nx = cx / rimDist;
                    float ny = cy / rimDist;
                    float nz = cz / rimDist;
                    float push = contactDist - rimDist + 0.004f;
                    ball.Pos.X += nx * push;
                    ball.Pos.Y += ny * push;
                    ball.Pos.Z += nz * push;

                    float vn = ball.Vel.X * nx + ball.Vel.Y * ny + ball.Vel.Z * nz;
                    if (vn < 0f)
                    {
                        const float e = 0.54f;
                        ball.Vel.X -= (1f + e) * vn * nx;
                        ball.Vel.Y -= (1f + e) * vn * ny;
                        ball.Vel.Z -= (1f + e) * vn * nz;
                        ball.Vel.X += ball.Spin.X * 0.08f;
                        ball.Vel.Y += ball.Spin.Y * 0.08f;
                        ball.HasHitRim = true;
                        if (simTime - ball.LastRimBounceAt > 0.09f)
                        {
                            ball.LastRimBounceAt = simTime;
                            onRimHit?.Invoke();
                            net.ApplyImpulse(ball.Pos, new Vec3(ball.Vel.X * 0.025f, ball.Vel.Y * 0.025f, -0.06f), 1.2f);
                            onSound?.Invoke(SoundEventType.Rim);
                        }
                    }
                }

                // 3. Downward cylinder swish check
                if (!ball.HasPassedRimPlane &&
                    ball.PrevZ >= RimZ - 0.08f &&
                    ball.Pos.Z < RimZ - 0.08f &&
                    ball.Vel.Z < 0f &&
                    Math.Sqrt(dx * dx + dy * dy) <= RimRadiusFt - 0.08f)
                {
                    ball.HasPassedRimPlane = true;
                    scored = true;
                    net.ApplyImpulse(
                        new Vec3(HoopX, HoopY, RimZ - 0.5f),
                        new Vec3(ball.Vel.X * 0.032f, ball.Vel.Y * 0.032f, -0.14f),
                        1.8f);
                    onSound?.Invoke(isPark ? SoundEventType.ChainSwish : SoundEventType.Swish);
                }

                // 4. Floor bounce
                if (ball.Pos.Z < BallRadiusFt)
                {
                    ball.Pos.Z = BallRadiusFt;
                    if (Math.Abs(ball.Vel.Z) > 1.8f)
                    {
                        ball.Vel.Z = -ball.Vel.Z * 0.72f;
                        ball.Vel.X *= 0.88f;
                        ball.Vel.Y *= 0.88f;
                        onSound?.Invoke(SoundEventType.Bounce);
                    }
                    else
                    {
                        ball.Vel.Z = 0f;
                        ball.Vel.X *= 0.90f;
                        ball.Vel.Y *= 0.90f;
                    }
                }
            }

            if (ball.Pos.X < 0.8f) { ball.Pos.X = 0.8f; ball.Vel.X = Math.Abs(ball.Vel.X) * 0.55f; }
            else if (ball.Pos.X > CourtWidth - 0.8f) { ball.Pos.X = CourtWidth - 0.8f; ball.Vel.X = -Math.Abs(ball.Vel.X) * 0.55f; }
            if (ball.Pos.Y < 1.2f) { ball.Pos.Y = 1.2f; ball.Vel.Y = Math.Abs(ball.Vel.Y) * 0.55f; }
            else if (ball.Pos.Y > CourtLength - 1.0f) { ball.Pos.Y = CourtLength - 1.0f; ball.Vel.Y = -Math.Abs(ball.Vel.Y) * 0.55f; }

            return (scored, hitBackboard);
        }

        public static CourtPlayerState Check3DShotBlock(Ball3DState ball, IReadOnlyList<CourtPlayerState> defenders, string shooterId)
        {
            if (ball.BlockChecked || ball.FlightType != "shot" || ball.Vel.Z < -2.0f) return null;
            foreach (var d in defenders)
            {
                if (d.Id == shooterId || d.JumpZ < 0.45f) continue;
                float reachZ = GetStandingReachFt(d.Roster.biometrics.heightInches) + d.JumpZ;
                float horiz = Dist2D(d.Pos, new Vec2(ball.Pos.X, ball.Pos.Y));
                if (horiz <= 2.35f && ball.Pos.Z <= reachZ + 0.55f && ball.Pos.Z >= reachZ - 2.6f)
                {
                    ball.BlockChecked = true;
                    return d;
                }
            }
            return null;
        }
    }
}

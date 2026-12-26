using System;
using System.Collections.Generic;
using System.Linq;

namespace CampbellSim.Core
{
    /// <summary>
    /// Shared zero-UnityEngine deterministic Two-Way 5v5 game simulation engine.
    /// Powers headless xUnit tests and Unity 6 URP runtime identically.
    /// </summary>
    public class TwoWayGameEngine
    {
        public VenueTheme Venue = VenueTheme.CampbellPark;
        public RulesMode Rules = RulesMode.Park1s2s;
        public bool TwoWayMode = true;

        public readonly List<CourtPlayerState> HomeTeam = new List<CourtPlayerState>();
        public readonly List<CourtPlayerState> AwayTeam = new List<CourtPlayerState>();
        public Ball3DState Ball = new Ball3DState();
        public readonly VerletNet3D Net = new VerletNet3D();
        public readonly ShotMeterState ShotMeter = new ShotMeterState();

        public PossessionPhase Phase = PossessionPhase.UserOffense;
        public bool UserHasBallTeam = true;
        public string ControlledPlayerId = "";

        public int OffenseScore;
        public int DefenseScore;
        public float ShotClock = 24f;
        public int Possession = 1;
        public float SimTime;
        public float RimShakeTimer;
        public int DefensiveBlocks;
        public int DefensiveSteals;
        public int TotalRebounds;
        public string LastOutcome = "Campbell Park Run — Check Up!";

        private float resetTimer;
        private float aiShotDelay = 3.2f;
        private uint rngState = 13379u;
        private CourtPlayerState shooterAtRelease;
        private readonly List<SoundEventType> soundQueue = new List<SoundEventType>();

        private static readonly Vec2[] OffenseSpots =
        {
            new Vec2(25f, 29.8f),
            new Vec2(40.5f, 23f),
            new Vec2(9.5f, 23f),
            new Vec2(4.5f, 7.5f),
            new Vec2(44.5f, 7.5f)
        };

        public TwoWayGameEngine(List<RosterPlayer> homeLineup, List<RosterPlayer> awayLineup, VenueTheme venue = VenueTheme.CampbellPark)
        {
            Venue = venue;
            Rules = venue == VenueTheme.CampbellPark ? RulesMode.Park1s2s : RulesMode.Majestic2s3s;
            BuildTeam(HomeTeam, homeLineup, TeamSide.Offense, "home");
            BuildTeam(AwayTeam, awayLineup, TeamSide.Defense, "away");
            StartPossession(true);
        }

        private float Rand()
        {
            rngState = unchecked(rngState * 1664525u + 1013904223u);
            return (float)(rngState / 4294967296.0);
        }

        private static void BuildTeam(List<CourtPlayerState> target, List<RosterPlayer> roster, TeamSide side, string prefix)
        {
            target.Clear();
            for (int i = 0; i < Math.Min(5, roster.Count); i++)
            {
                var r = roster[i];
                target.Add(new CourtPlayerState
                {
                    Id = $"{prefix}_{i}_{r.id}",
                    SlotIndex = i,
                    Team = side,
                    Roster = r,
                    Pos = OffenseSpots[i],
                    ActiveDribbleHand = r.biometrics.dominantHand == "L" ? "L" : "R",
                    AssignmentIdx = i
                });
            }
        }

        public List<CourtPlayerState> GetOffensiveTeam() => UserHasBallTeam ? HomeTeam : AwayTeam;
        public List<CourtPlayerState> GetDefensiveTeam() => UserHasBallTeam ? AwayTeam : HomeTeam;
        public IEnumerable<CourtPlayerState> GetAllPlayers() => HomeTeam.Concat(AwayTeam);

        public CourtPlayerState FindPlayer(string id)
        {
            if (string.IsNullOrEmpty(id)) return null;
            return GetAllPlayers().FirstOrDefault(p => p.Id == id);
        }

        public void StartPossession(bool homeHasBall)
        {
            UserHasBallTeam = TwoWayMode ? homeHasBall : true;
            Phase = UserHasBallTeam ? PossessionPhase.UserOffense : PossessionPhase.UserDefense;
            ShotClock = 24f;
            resetTimer = 0f;
            aiShotDelay = 2.6f + Rand() * 2.4f;
            ShotMeter.Active = false;

            var off = GetOffensiveTeam();
            var def = GetDefensiveTeam();

            for (int i = 0; i < Math.Min(5, Math.Min(off.Count, def.Count)); i++)
            {
                off[i].Team = TeamSide.Offense;
                off[i].Pos = OffenseSpots[i];
                off[i].Vel = new Vec2(0, 0);
                off[i].JumpZ = 0f;
                off[i].JumpVel = 0f;
                off[i].MoveType = PlayerMoveType.Idle;
                off[i].MoveTimer = 0f;
                off[i].FrozenTimer = 0f;
                off[i].ScreenActive = false;
                off[i].Facing = (float)Math.Atan2(Physics3DSolver.HoopX - off[i].Pos.X, Physics3DSolver.HoopY - off[i].Pos.Y);

                def[i].Team = TeamSide.Defense;
                def[i].AssignmentIdx = i;
                float dx = Physics3DSolver.HoopX - off[i].Pos.X;
                float dy = Physics3DSolver.HoopY - off[i].Pos.Y;
                float len = Math.Max(1f, (float)Math.Sqrt(dx * dx + dy * dy));
                float gap = i == 0 ? 5.0f : 4.2f;
                def[i].Pos = new Vec2(
                    Physics3DSolver.Clamp(off[i].Pos.X + (dx / len) * gap, 3f, Physics3DSolver.CourtWidth - 3f),
                    Physics3DSolver.Clamp(off[i].Pos.Y + (dy / len) * gap, 3f, Physics3DSolver.CourtLength - 3f));
                def[i].Vel = new Vec2(0, 0);
                def[i].JumpZ = 0f;
                def[i].JumpVel = 0f;
                def[i].MoveType = PlayerMoveType.Idle;
                def[i].Facing = (float)Math.Atan2(off[i].Pos.X - def[i].Pos.X, off[i].Pos.Y - def[i].Pos.Y);
            }

            var pg = off[0];
            Ball = new Ball3DState
            {
                HolderId = pg.Id,
                Pos = new Vec3(pg.Pos.X, pg.Pos.Y, 3.4f),
                PrevZ = 3.4f
            };
            ControlledPlayerId = HomeTeam[0].Id;
            shooterAtRelease = null;
        }

        public ShotEval EvaluateShot(CourtPlayerState shooter, IReadOnlyList<CourtPlayerState> defenders)
        {
            float dx = shooter.Pos.X - Physics3DSolver.HoopX;
            float dy = shooter.Pos.Y - Physics3DSolver.HoopY;
            float dFt = (float)Math.Sqrt(dx * dx + dy * dy);
            bool is3 = Physics3DSolver.IsThreePointer(shooter.Pos);
            bool isDeep = is3 && dFt >= Physics3DSolver.DeepThreeThreshold;
            bool isLogo = is3 && dFt >= Physics3DSolver.LogoThreeThreshold;

            float maxContest = 0f;
            float sReach = Physics3DSolver.GetStandingReachFt(shooter.Roster.biometrics.heightInches) + shooter.JumpZ;
            foreach (var d in defenders)
            {
                float dd = Physics3DSolver.Dist2D(shooter.Pos, d.Pos);
                if (dd > 9.5f) continue;
                float dReach = Physics3DSolver.GetStandingReachFt(d.Roster.biometrics.heightInches) + d.JumpZ;
                float heightAdj = Physics3DSolver.Clamp((dReach - sReach) * 0.14f, -0.18f, 0.28f);
                float proximity = Physics3DSolver.Clamp(1f - dd / 8.5f, 0f, 1f);
                float jumpBoost = d.JumpZ > 0.4f ? 0.26f : (d.MoveType == PlayerMoveType.Contest ? 0.16f : 0f);
                float stun = d.FrozenTimer > 0f ? 0.22f : 1.0f;
                float c = Physics3DSolver.Clamp((proximity * (0.68f + d.Roster.attributes.perimeterDef / 100f * 0.35f) + jumpBoost + heightAdj) * stun, 0f, 1f);
                if (c > maxContest) maxContest = c;
            }

            var a = shooter.Roster.attributes;
            float baseProb;
            if (dFt <= 6.5f) baseProb = 0.48f + (a.driveFinish - 65) * 0.0085f;
            else if (!is3) baseProb = 0.36f + (a.midPullUp - 65) * 0.0072f;
            else
            {
                float effRange = 23.0f + ((a.deepRange - 55f) / 44f) * 9.5f;
                float over = Math.Max(0f, dFt - effRange);
                float skill = a.threePoint * 0.6f + a.deepRange * 0.4f;
                baseProb = 0.29f + (skill - 65f) * 0.0068f - over * 0.042f;
            }

            if (shooter.CatchAndShootTimer > 0f) baseProb += 0.055f;
            if (shooter.RhythmCombo > 0) baseProb += Math.Min(0.08f, shooter.RhythmCombo * 0.032f);
            if (shooter.HotStreak >= 2) baseProb += 0.05f;

            float prob = Physics3DSolver.Clamp(baseProb * (1f - maxContest * 0.48f), 0.08f, 0.90f);
            float greenWidth = Physics3DSolver.Clamp(0.11f + (prob - 0.35f) * 0.16f - maxContest * 0.05f, 0.055f, 0.22f);
            string grade = prob >= 0.62f ? "A+" : prob >= 0.50f ? "A" : prob >= 0.41f ? "B" : prob >= 0.32f ? "C" : prob >= 0.23f ? "D" : "F";

            return new ShotEval
            {
                DistanceFt = (float)Math.Round(dFt, 1),
                IsThree = is3,
                IsDeepThree = isDeep,
                IsLogoThree = isLogo,
                ContestPct = (int)Math.Round(maxContest * 100f),
                MakeProb = prob,
                GreenWidth = greenWidth,
                Grade = grade
            };
        }

        private void LaunchShot(CourtPlayerState shooter, string quality, ShotEval eval)
        {
            bool isLefty = shooter.Roster.biometrics.dominantHand == "L";
            float handSide = isLefty ? -0.55f : 0.55f;
            var start = new Vec3(
                shooter.Pos.X + (float)Math.Cos(shooter.Facing) * handSide,
                shooter.Pos.Y - (float)Math.Sin(shooter.Facing) * handSide,
                shooter.Roster.biometrics.heightInches / 12f + 1.35f + shooter.JumpZ * 0.5f);

            float boost = quality == "green" ? 0.44f : quality == "good" ? 0.12f : (quality == "early" || quality == "late" ? -0.22f : 0f);
            bool make = quality == "green" || Rand() < Physics3DSolver.Clamp(eval.MakeProb + boost, 0.06f, 0.98f);
            float tx = Physics3DSolver.HoopX;
            float ty = Physics3DSolver.HoopY;
            if (!make)
            {
                float ang = (Rand() - 0.5f) * (float)Math.PI * 1.4f;
                float bias = 0.72f + Rand() * 0.24f;
                tx += (float)Math.Sin(ang) * bias;
                ty += (float)Math.Cos(ang) * bias;
            }

            float apex = Physics3DSolver.Clamp(14.5f + eval.DistanceFt * 0.26f, 15.0f, 23.5f);
            Ball.HolderId = "";
            Ball.InFlight = true;
            Ball.FlightType = "shot";
            Ball.ShooterId = shooter.Id;
            Ball.Pos = start;
            Ball.Vel = Physics3DSolver.SolveBallisticShot(start, new Vec3(tx, ty, Physics3DSolver.RimZ), apex);
            Ball.Spin = new Vec3((Rand() - 0.5f) * 0.5f, 0.9f, 0f);
            Ball.ShotDistanceFt = eval.DistanceFt;
            Ball.ShotPoints = eval.IsThree ? (Rules == RulesMode.Park1s2s ? 2 : 3) : (Rules == RulesMode.Park1s2s ? 1 : 2);
            Ball.ShotIsDeepThree = eval.IsDeepThree;
            Ball.ShotContestPct = eval.ContestPct;
            Ball.ShotReleaseQuality = quality;
            Ball.ShotResolved = false;
            Ball.HasHitRim = false;
            Ball.HasPassedRimPlane = false;
            Ball.BlockChecked = false;

            shooter.JumpVel = Math.Max(shooter.JumpVel, eval.DistanceFt < 7.5f ? 11.5f : 9.2f);
            shooter.MoveType = eval.DistanceFt < 7.5f ? PlayerMoveType.Layup : PlayerMoveType.Jumpshot;
            shooter.MoveTimer = 0.72f;
            shooterAtRelease = shooter;
            if (quality == "green") soundQueue.Add(SoundEventType.Green);
        }

        public void Step(float rawDt, HumanInputState input)
        {
            float dt = Math.Min(0.05f, Math.Max(0.001f, rawDt));
            SimTime += dt;
            if (RimShakeTimer > 0f) RimShakeTimer = Math.Max(0f, RimShakeTimer - dt);
            if (ShotMeter.FeedbackTimer > 0f) ShotMeter.FeedbackTimer = Math.Max(0f, ShotMeter.FeedbackTimer - dt);

            foreach (var p in GetAllPlayers())
            {
                if (p.JumpZ > 0f || p.JumpVel != 0f)
                {
                    p.JumpVel -= Physics3DSolver.GravityFtS2 * 0.85f * dt;
                    p.JumpZ += p.JumpVel * dt;
                    if (p.JumpZ <= 0f) { p.JumpZ = 0f; p.JumpVel = 0f; }
                }
                if (p.MoveTimer > 0f) { p.MoveTimer -= dt; if (p.MoveTimer <= 0f) p.MoveType = PlayerMoveType.Idle; }
                if (p.FrozenTimer > 0f) p.FrozenTimer = Math.Max(0f, p.FrozenTimer - dt);
                if (p.CatchAndShootTimer > 0f) p.CatchAndShootTimer = Math.Max(0f, p.CatchAndShootTimer - dt);
                if (p.StealCooldown > 0f) p.StealCooldown = Math.Max(0f, p.StealCooldown - dt);
            }

            if (Phase == PossessionPhase.Resetting)
            {
                resetTimer -= dt;
                StepBallAndNet(dt);
                if (resetTimer <= 0f)
                {
                    Possession++;
                    StartPossession(!UserHasBallTeam || !TwoWayMode);
                }
                return;
            }

            if (Phase == PossessionPhase.UserOffense || Phase == PossessionPhase.UserDefense)
            {
                ShotClock = Math.Max(0f, ShotClock - dt);
                if (ShotClock <= 0f && !Ball.InFlight)
                {
                    soundQueue.Add(SoundEventType.Buzzer);
                    Phase = PossessionPhase.Resetting;
                    resetTimer = 1.3f;
                    return;
                }
            }

            if (Phase == PossessionPhase.UserOffense) StepUserOffense(dt, input);
            else if (Phase == PossessionPhase.UserDefense) StepUserDefense(dt, input);
            else if (Phase == PossessionPhase.LooseRebound) StepLooseRebound(dt, input);

            StepBallAndNet(dt);
        }

        private void StepUserOffense(float dt, HumanInputState input)
        {
            var holder = FindPlayer(Ball.HolderId);
            var active = (holder != null && holder.Id.StartsWith("home_")) ? holder : (FindPlayer(ControlledPlayerId) ?? HomeTeam[0]);
            ControlledPlayerId = active.Id;

            float speed = (11.2f + (active.Roster.attributes.speed - 65) * 0.14f) * (input.Sprint ? 1.24f : 1.0f);
            float mag = (float)Math.Sqrt(input.MoveX * input.MoveX + input.MoveY * input.MoveY);
            if (!ShotMeter.Active && mag > 0.06f)
            {
                active.Vel = new Vec2((input.MoveX / Math.Max(1f, mag)) * speed, (input.MoveY / Math.Max(1f, mag)) * speed);
                active.Pos.X = Physics3DSolver.Clamp(active.Pos.X + active.Vel.X * dt, 1.5f, Physics3DSolver.CourtWidth - 1.5f);
                active.Pos.Y = Physics3DSolver.Clamp(active.Pos.Y + active.Vel.Y * dt, 2.0f, Physics3DSolver.CourtLength - 1.8f);
                active.StridePhase += dt * (input.Sprint ? 14f : 10f);
            }
            else
            {
                active.Vel.X *= 0.72f;
                active.Vel.Y *= 0.72f;
            }
            active.Facing = (float)Math.Atan2(Physics3DSolver.HoopX - active.Pos.X, Physics3DSolver.HoopY - active.Pos.Y);

            if (holder?.Id == active.Id && !ShotMeter.Active)
            {
                if (input.CrossoverPressed)
                {
                    active.MoveType = PlayerMoveType.Crossover;
                    active.MoveTimer = 0.34f;
                    active.ActiveDribbleHand = active.ActiveDribbleHand == "R" ? "L" : "R";
                    active.RhythmCombo = Math.Min(3, active.RhythmCombo + 1);
                    soundQueue.Add(SoundEventType.Crossover);
                }
                if (input.StepbackPressed)
                {
                    active.MoveType = PlayerMoveType.Stepback;
                    active.MoveTimer = 0.4f;
                    float bx = active.Pos.X - Physics3DSolver.HoopX;
                    float by = active.Pos.Y - Physics3DSolver.HoopY;
                    float len = Math.Max(1f, (float)Math.Sqrt(bx * bx + by * by));
                    active.Pos.X = Physics3DSolver.Clamp(active.Pos.X + (bx / len) * 3.8f, 2f, Physics3DSolver.CourtWidth - 2f);
                    active.Pos.Y = Physics3DSolver.Clamp(active.Pos.Y + (by / len) * 3.8f, 3f, Physics3DSolver.CourtLength - 2.2f);
                    soundQueue.Add(SoundEventType.Squeak);
                }
                if (input.ShootJustPressed)
                {
                    var ev = EvaluateShot(active, AwayTeam);
                    ShotMeter.Active = true;
                    ShotMeter.Progress = 0f;
                    ShotMeter.Speed = ev.IsDeepThree ? 1.18f : 1.32f;
                    ShotMeter.GreenWidth = ev.GreenWidth;
                    ShotMeter.DistanceFt = ev.DistanceFt;
                    ShotMeter.IsDeepThree = ev.IsDeepThree;
                    ShotMeter.IsLogoThree = ev.IsLogoThree;
                    ShotMeter.EstimatedMakePct = (int)Math.Round(ev.MakeProb * 100f);
                }
            }

            if (ShotMeter.Active && holder?.Id == active.Id)
            {
                ShotMeter.Progress += dt * ShotMeter.Speed;
                if (input.ShootJustReleased || (!input.ShootHeld && ShotMeter.Progress > 0.14f) || ShotMeter.Progress >= 1.0f)
                {
                    var ev = EvaluateShot(active, AwayTeam);
                    float diff = Math.Abs(ShotMeter.Progress - ShotMeter.GreenCenter);
                    string q = diff <= ShotMeter.GreenWidth * 0.5f ? "green" : (diff <= ShotMeter.GreenWidth * 1.15f ? "good" : (ShotMeter.Progress < ShotMeter.GreenCenter ? "early" : "late"));
                    ShotMeter.Active = false;
                    ShotMeter.ReleaseQuality = q;
                    ShotMeter.FeedbackText = q.ToUpperInvariant();
                    ShotMeter.FeedbackTimer = 1.25f;
                    LaunchShot(active, q, ev);
                }
            }
        }

        private void StepUserDefense(float dt, HumanInputState input)
        {
            var holder = FindPlayer(Ball.HolderId) ?? AwayTeam[0];
            if (input.SwitchDefPressed)
            {
                ControlledPlayerId = HomeTeam.OrderBy(p => Physics3DSolver.Dist2D(p.Pos, holder.Pos)).First().Id;
            }
            var activeDef = FindPlayer(ControlledPlayerId) ?? HomeTeam[0];
            float speed = (11.4f + (activeDef.Roster.attributes.speed - 65) * 0.14f) * (input.Sprint ? 1.24f : 1.0f);
            float mag = (float)Math.Sqrt(input.MoveX * input.MoveX + input.MoveY * input.MoveY);
            if (mag > 0.06f)
            {
                activeDef.Pos.X = Physics3DSolver.Clamp(activeDef.Pos.X + (input.MoveX / Math.Max(1f, mag)) * speed * dt, 1.5f, Physics3DSolver.CourtWidth - 1.5f);
                activeDef.Pos.Y = Physics3DSolver.Clamp(activeDef.Pos.Y + (input.MoveY / Math.Max(1f, mag)) * speed * dt, 2.0f, Physics3DSolver.CourtLength - 1.8f);
                activeDef.StridePhase += dt * 11f;
            }
            if ((input.BlockPressed || input.ShootJustPressed) && activeDef.JumpZ == 0f)
            {
                activeDef.JumpVel = 12.0f + (activeDef.Roster.attributes.interiorDef - 65) * 0.07f;
                activeDef.MoveType = PlayerMoveType.Contest;
                activeDef.MoveTimer = 0.65f;
                soundQueue.Add(SoundEventType.Squeak);
            }
            if (input.StealPressed && activeDef.StealCooldown <= 0f && !Ball.InFlight)
            {
                activeDef.StealCooldown = 0.9f;
                if (Physics3DSolver.Dist2D(activeDef.Pos, holder.Pos) < 4.6f && Rand() < 0.35f)
                {
                    DefensiveSteals++;
                    soundQueue.Add(SoundEventType.Steal);
                    LastOutcome = $"{activeDef.Roster.shortName} Steal!";
                    Phase = PossessionPhase.Resetting;
                    resetTimer = 1.2f;
                    return;
                }
            }
            if (!Ball.InFlight)
            {
                aiShotDelay -= dt;
                if (aiShotDelay <= 0f)
                {
                    LaunchShot(holder, "ai", EvaluateShot(holder, HomeTeam));
                    aiShotDelay = 3.2f;
                }
            }
        }

        private void StepLooseRebound(float dt, HumanInputState input)
        {
            var active = FindPlayer(ControlledPlayerId) ?? HomeTeam[0];
            float mag = (float)Math.Sqrt(input.MoveX * input.MoveX + input.MoveY * input.MoveY);
            if (mag > 0.06f)
            {
                active.Pos.X = Physics3DSolver.Clamp(active.Pos.X + (input.MoveX / Math.Max(1f, mag)) * 12.2f * dt, 1.5f, Physics3DSolver.CourtWidth - 1.5f);
                active.Pos.Y = Physics3DSolver.Clamp(active.Pos.Y + (input.MoveY / Math.Max(1f, mag)) * 12.2f * dt, 2.0f, Physics3DSolver.CourtLength - 1.8f);
            }
            if ((input.ReboundPressed || input.BlockPressed) && active.JumpZ == 0f) active.JumpVel = 12.5f;

            if (Ball.Pos.Z < 11.2f && Ball.Vel.Z < 5.0f)
            {
                foreach (var p in GetAllPlayers())
                {
                    float reach = Physics3DSolver.GetStandingReachFt(p.Roster.biometrics.heightInches) + p.JumpZ;
                    if (Physics3DSolver.Dist2D(p.Pos, new Vec2(Ball.Pos.X, Ball.Pos.Y)) < 2.8f && Ball.Pos.Z <= reach + 1.0f)
                    {
                        TotalRebounds++;
                        UserHasBallTeam = !p.Id.StartsWith("home_");
                        Ball.HolderId = p.Id;
                        Ball.InFlight = false;
                        Ball.FlightType = "none";
                        Phase = PossessionPhase.Resetting;
                        resetTimer = 0.75f;
                        break;
                    }
                }
            }
        }

        private void StepBallAndNet(float dt)
        {
            bool isPark = Venue == VenueTheme.CampbellPark;
            if (!string.IsNullOrEmpty(Ball.HolderId))
            {
                var h = FindPlayer(Ball.HolderId);
                if (h != null)
                {
                    h.DribblePhase += dt * 7.2f;
                    float bounce = (float)Math.Abs(Math.Sin(h.DribblePhase));
                    float side = h.ActiveDribbleHand == "L" ? -1.15f : 1.15f;
                    Ball.Pos = new Vec3(
                        h.Pos.X + (float)Math.Cos(h.Facing) * side,
                        h.Pos.Y - (float)Math.Sin(h.Facing) * side,
                        Physics3DSolver.BallRadiusFt + bounce * 3.15f + h.JumpZ);
                }
            }
            else if (Ball.InFlight)
            {
                var blocker = Physics3DSolver.Check3DShotBlock(Ball, GetDefensiveTeam(), Ball.ShooterId);
                if (blocker != null)
                {
                    DefensiveBlocks++;
                    Ball.Vel = new Vec3((blocker.Pos.X - Physics3DSolver.HoopX) * 0.8f, 11.5f, 3.5f);
                    Ball.FlightType = "loose";
                    Ball.ShotResolved = true;
                    soundQueue.Add(SoundEventType.Block);
                    Phase = PossessionPhase.LooseRebound;
                }

                var (scored, _) = Physics3DSolver.StepBallPhysics3D(
                    Ball, dt, SimTime, isPark, Net,
                    () => RimShakeTimer = 0.28f,
                    ev => soundQueue.Add(ev));

                if (scored && !Ball.ShotResolved)
                {
                    Ball.ShotResolved = true;
                    if (UserHasBallTeam) OffenseScore += Ball.ShotPoints; else DefenseScore += Ball.ShotPoints;
                    if (shooterAtRelease != null) shooterAtRelease.HotStreak++;
                    Phase = PossessionPhase.Resetting;
                    resetTimer = 1.4f;
                }
            }

            float windX = isPark ? (float)Math.Sin(SimTime * 1.4f) * 1.15f : 0f;
            Net.Step(dt, Ball.Pos, Ball.Vel, windX);
        }

        public List<SoundEventType> DrainSounds()
        {
            if (soundQueue.Count == 0) return new List<SoundEventType>();
            var copy = new List<SoundEventType>(soundQueue);
            soundQueue.Clear();
            return copy;
        }
    }
}

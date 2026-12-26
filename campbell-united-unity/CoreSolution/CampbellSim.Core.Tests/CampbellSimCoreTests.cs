using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using CampbellSim.Core;
using Xunit;

namespace CampbellSim.Core.Tests
{
    public class CampbellSimCoreTests
    {
        private static CampbellRosterRoot LoadRoster()
        {
            var json = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "CampbellRoster.json"));
            return JsonSerializer.Deserialize<CampbellRosterRoot>(json, new JsonSerializerOptions
            {
                PropertyNameCaseInsensitive = true,
                IncludeFields = true
            });
        }

        [Fact]
        public void Roster_MatchesGroundTruthBiometricsAndDeterministicOrdering()
        {
            var root = LoadRoster();
            Assert.NotNull(root);
            Assert.Equal(33, root.roster.Count);
            Assert.Equal("cu_44_christian", root.roster[0].id);

            var donnie = RosterHelper.GetById(root, "pk_5_donnie");
            var spider = RosterHelper.GetById(root, "pk_10_spider");
            var skinnyMo = RosterHelper.GetById(root, "pk_2_mo");
            var kevin = RosterHelper.GetById(root, "pk_18_kevin");
            var stockyMo = RosterHelper.GetById(root, "pk_22_mohammed");
            var josh = RosterHelper.GetById(root, "pk_15_josh");

            Assert.Equal("#6b422b", donnie.biometrics.skinTone);
            Assert.True(donnie.biometrics.glasses);
            Assert.Equal("#5c3722", spider.biometrics.skinTone);
            Assert.Equal("lean", spider.biometrics.buildType);
            Assert.Equal("#633c26", skinnyMo.biometrics.skinTone);
            Assert.Equal("lean", skinnyMo.biometrics.buildType);
            Assert.Equal("#663d26", kevin.biometrics.skinTone);
            Assert.Equal("#d2a179", stockyMo.biometrics.skinTone);
            Assert.Equal("stocky", stockyMo.biometrics.buildType);
            Assert.Equal("full", stockyMo.biometrics.beardStyle);
            Assert.Equal("L", josh.biometrics.dominantHand);
            Assert.Equal("curly", josh.biometrics.hairStyle);
        }

        [Fact]
        public void Physics3D_CleanSwishEmitsChainSwishAndDisplacesVerletNet_AndRimEdgeBounces()
        {
            var net = new VerletNet3D();
            float restZ = net.Nodes[15].Pos.Z;
            var swishBall = new Ball3DState
            {
                InFlight = true,
                FlightType = "shot",
                Pos = new Vec3(Physics3DSolver.HoopX, Physics3DSolver.HoopY, Physics3DSolver.RimZ + 0.15f),
                PrevZ = Physics3DSolver.RimZ + 0.25f,
                Vel = new Vec3(0f, 0f, -12f)
            };

            var sounds = new List<SoundEventType>();
            var (scored, _) = Physics3DSolver.StepBallPhysics3D(swishBall, 0.04f, 1.0f, true, net, () => { }, sounds.Add);
            Assert.True(scored);
            Assert.Contains(SoundEventType.ChainSwish, sounds);
            net.Step(0.02f, swishBall.Pos, swishBall.Vel, 0f);
            Assert.NotEqual(restZ, net.Nodes[15].Pos.Z);

            // Rim-edge torus bounce check
            var rimBall = new Ball3DState
            {
                InFlight = true,
                FlightType = "shot",
                Pos = new Vec3(Physics3DSolver.HoopX + Physics3DSolver.RimRadiusFt, Physics3DSolver.HoopY, Physics3DSolver.RimZ + 0.42f),
                PrevZ = Physics3DSolver.RimZ + 0.65f,
                Vel = new Vec3(0f, 0f, -10f)
            };
            bool rimHit = false;
            var (rimScored, _) = Physics3DSolver.StepBallPhysics3D(rimBall, 0.03f, 2.0f, true, net, () => rimHit = true, _ => { });
            Assert.False(rimScored);
            Assert.True(rimHit);
            Assert.True(rimBall.Vel.Z > 0f);
        }

        [Fact]
        public void TwoWayEngine_TransitionsOffenseDefense_SwitchesDefenders_AndIntercepts3DBlock()
        {
            var root = LoadRoster();
            var home = RosterHelper.GetFive(root, RosterHelper.ParkCrewDefaultFiveIds);
            var away = root.opponentSquads["man_balanced"].players;
            var engine = new TwoWayGameEngine(home, away, VenueTheme.CampbellPark);

            Assert.Equal(PossessionPhase.UserOffense, engine.Phase);
            engine.StartPossession(false);
            Assert.Equal(PossessionPhase.UserDefense, engine.Phase);

            var switchInput = HumanInputState.Empty;
            switchInput.SwitchDefPressed = true;
            engine.Step(0.016f, switchInput);
            Assert.StartsWith("home_", engine.ControlledPlayerId);

            // Set up defender leaping right in front of ascending shot for 3D block interception
            var blocker = engine.HomeTeam[3]; // Spider (6'2")
            blocker.Pos = new Vec2(25f, 20f);
            blocker.JumpZ = 2.6f;
            var testBall = new Ball3DState
            {
                InFlight = true,
                FlightType = "shot",
                ShooterId = engine.AwayTeam[0].Id,
                Pos = new Vec3(25f, 20.5f, 9.2f),
                Vel = new Vec3(0f, -6f, 6f)
            };
            var swatted = Physics3DSolver.Check3DShotBlock(testBall, engine.HomeTeam, testBall.ShooterId);
            Assert.NotNull(swatted);
            Assert.Equal(blocker.Id, swatted.Id);
        }
    }
}

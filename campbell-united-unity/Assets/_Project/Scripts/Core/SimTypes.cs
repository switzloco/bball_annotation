using System;
using System.Collections.Generic;

namespace CampbellSim.Core
{
    public struct Vec2
    {
        public float X;
        public float Y;

        public Vec2(float x, float y)
        {
            X = x;
            Y = y;
        }
    }

    public struct Vec3
    {
        public float X;
        public float Y;
        public float Z;

        public Vec3(float x, float y, float z)
        {
            X = x;
            Y = y;
            Z = z;
        }
    }

    public enum TeamSide { Offense, Defense }
    public enum VenueTheme { CampbellPark, MajesticHardwood }
    public enum RulesMode { Park1s2s, Majestic2s3s }
    public enum PossessionPhase { UserOffense, UserDefense, LooseRebound, Resetting }

    public enum PlayerMoveType
    {
        Idle,
        Crossover,
        Stepback,
        Drive,
        Screen,
        Cut,
        Pullup,
        Jumpshot,
        Layup,
        Contest,
        Steal,
        Rebound,
        Frozen
    }

    public enum SoundEventType
    {
        Bounce,
        Pass,
        Squeak,
        Swish,
        ChainSwish,
        Rim,
        Backboard,
        Block,
        Steal,
        Green,
        Crossover,
        Buzzer
    }

    [Serializable]
    public class PlayerAttributes
    {
        public int ballHandle;
        public int speed;
        public int driveFinish;
        public int midPullUp;
        public int threePoint;
        public int deepRange;
        public int passing;
        public int perimeterDef;
        public int interiorDef;
        public int rebounding;
    }

    [Serializable]
    public class PlayerBiometrics
    {
        public int heightInches;
        public string heightLabel = "6'1\"";
        public string buildType = "athletic";
        public string dominantHand = "R";
        public string skinTone = "#d9a480";
        public string hairColor = "#1f1815";
        public string hairStyle = "short";
        public string beardStyle = "none";
        public string shoeColor = "#f8fafc";
        public string accessoryTag = "none";
        public bool glasses;
    }

    [Serializable]
    public class RosterPlayer
    {
        public string id = "";
        public string name = "";
        public string shortName = "";
        public string jersey = "0";
        public string role = "";
        public string defaultSlot = "SF";
        public string traits = "";
        public string squad = "campbell_united";
        public PlayerAttributes attributes = new PlayerAttributes();
        public PlayerBiometrics biometrics = new PlayerBiometrics();
    }

    [Serializable]
    public class SavedLineupPreset
    {
        public string id = "";
        public string name = "";
        public string badge = "";
        public List<string> playerIds = new List<string>();
        public bool isBuiltIn;
    }

    [Serializable]
    public class OpponentSquad
    {
        public string id = "";
        public string name = "";
        public string shortName = "";
        public string description = "";
        public string primaryColor = "#1d4ed8";
        public string accentColor = "#93c5fd";
        public List<RosterPlayer> players = new List<RosterPlayer>();
    }

    [Serializable]
    public class CampbellRosterRoot
    {
        public int schemaVersion = 1;
        public List<RosterPlayer> roster = new List<RosterPlayer>();
        public List<string> defaultStartingFiveIds = new List<string>();
        public List<SavedLineupPreset> builtInLineupPresets = new List<SavedLineupPreset>();
        public Dictionary<string, OpponentSquad> opponentSquads = new Dictionary<string, OpponentSquad>();
    }

    public class CourtPlayerState
    {
        public string Id = "";
        public int SlotIndex;
        public TeamSide Team;
        public RosterPlayer Roster = new RosterPlayer();
        public Vec2 Pos;
        public Vec2 Vel;
        public float Facing;
        public float Stamina = 100f;
        public int RhythmCombo;
        public float RhythmTimer;
        public float MoveTimer;
        public PlayerMoveType MoveType = PlayerMoveType.Idle;
        public float FrozenTimer;
        public float CatchAndShootTimer;
        public float JumpZ;
        public float JumpVel;
        public float StridePhase;
        public float DribblePhase;
        public string ActiveDribbleHand = "R";
        public bool ScreenActive;
        public int AssignmentIdx;
        public int HotStreak;
        public float StealCooldown;
    }

    public class Ball3DState
    {
        public string HolderId = "";
        public Vec3 Pos;
        public Vec3 Vel;
        public Vec3 Spin;
        public bool InFlight;
        public string FlightType = "none"; // none | pass | shot | loose | rebound
        public string ShooterId = "";
        public string PasserId = "";
        public string TargetId = "";
        public Vec3 PassStartPos;
        public Vec3 PassTargetPos;
        public float PassTime;
        public float PassDuration = 0.35f;
        public float ShotDistanceFt;
        public int ShotPoints;
        public bool ShotIsDeepThree;
        public int ShotContestPct;
        public string ShotReleaseQuality = "ai";
        public bool ShotResolved;
        public bool HasHitRim;
        public bool HasPassedRimPlane;
        public float PrevZ;
        public float LastRimBounceAt = -10f;
        public bool BlockChecked;
    }

    public struct ShotEval
    {
        public float DistanceFt;
        public bool IsThree;
        public bool IsDeepThree;
        public bool IsLogoThree;
        public int ContestPct;
        public float MakeProb;
        public float GreenWidth;
        public string Grade;
    }

    public struct HumanInputState
    {
        public float MoveX;
        public float MoveY;
        public bool Sprint;
        public bool ShootHeld;
        public bool ShootJustPressed;
        public bool ShootJustReleased;
        public bool CrossoverPressed;
        public bool StepbackPressed;
        public bool PassPressed;
        public int IconPassSlot; // -1 for none
        public bool CallScreenPressed;
        public bool BlockPressed;
        public bool StealPressed;
        public bool SwitchDefPressed;
        public bool ReboundPressed;

        public static HumanInputState Empty => new HumanInputState { IconPassSlot = -1 };
    }

    public class ShotMeterState
    {
        public bool Active;
        public float Progress;
        public float Speed = 1.25f;
        public float GreenCenter = 0.78f;
        public float GreenWidth = 0.14f;
        public string ReleaseQuality = "none";
        public string FeedbackText = "";
        public float FeedbackTimer;
        public float DistanceFt;
        public bool IsDeepThree;
        public bool IsLogoThree;
        public int EstimatedMakePct;
    }
}

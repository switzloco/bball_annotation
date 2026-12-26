using System;
using System.Collections.Generic;
using System.Linq;

namespace CampbellSim.Core
{
    public static class RosterHelper
    {
        public static readonly string[] ParkCrewDefaultFiveIds =
        {
            "pk_15_josh",
            "pk_5_donnie",
            "pk_2_mo",
            "pk_10_spider",
            "pk_22_mohammed"
        };

        public static readonly string[] CampbellUnitedCoreFiveIds =
        {
            "cu_31_evan",
            "cu_4_adam",
            "cu_7_nick",
            "cu_44_christian",
            "cu_16_chris"
        };

        public static int ComputePlayerOvr(PlayerAttributes attrs)
        {
            var vals = new[]
            {
                attrs.ballHandle,
                attrs.speed,
                attrs.driveFinish,
                attrs.midPullUp,
                attrs.threePoint,
                attrs.deepRange,
                attrs.passing,
                attrs.perimeterDef,
                attrs.interiorDef,
                attrs.rebounding
            };
            Array.Sort(vals);
            float top4Avg = (vals[9] + vals[8] + vals[7] + vals[6]) / 4f;
            float allAvg = (float)vals.Average();
            float weighted = top4Avg * 0.52f + allAvg * 0.48f;
            return Math.Max(65, Math.Min(98, (int)Math.Round(weighted)));
        }

        public static RosterPlayer GetById(CampbellRosterRoot root, string id)
        {
            if (root?.roster == null || root.roster.Count == 0)
                throw new InvalidOperationException("Roster is empty.");
            var found = root.roster.FirstOrDefault(p => p.id == id);
            return found ?? root.roster[0];
        }

        public static List<RosterPlayer> GetFive(CampbellRosterRoot root, IEnumerable<string> ids)
        {
            return ids.Take(5).Select(id => GetById(root, id)).ToList();
        }
    }
}

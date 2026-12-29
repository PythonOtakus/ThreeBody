using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ControlRules
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = GetString(r, "mode");

        switch (mode)
        {
            case "frame":
            {
                double dt = GetDouble(r, "dt");
                double toast = GetDouble(r, "toast");
                bool flying = GetBool(r, "flying");
                bool observing = GetBool(r, "observing");
                bool traversing = GetBool(r, "traversing");
                bool locked = GetBool(r, "locked");

                int mask = flying ? (1 + (observing ? 2 : 0) + (traversing ? 4 : 0)) : 0;
                double toastRemaining = Math.Max(0d, toast - dt);

                double climateDt = locked ? 0d : dt;

                return mask.ToString(CultureInfo.InvariantCulture)
                    + "|"
                    + toastRemaining.ToString("R", CultureInfo.InvariantCulture)
                    + "|"
                    + climateDt.ToString("R", CultureInfo.InvariantCulture);
            }
            case "save":
            {
                double clearance = GetDouble(r, "clearance");
                bool walkable = GetBool(r, "walkable");
                return clearance >= 420d && walkable ? "1" : "0";
            }
            case "hit":
            {
                double cooldown = GetDouble(r, "cooldown");
                double gap = GetDouble(r, "gap");
                return gap < 0d && cooldown <= 0d ? "1" : "0";
            }
            case "journal":
            {
                int count = GetInt(r, "count");
                int remaining = count - 30;
                return (remaining > 0 ? remaining : 0).ToString(CultureInfo.InvariantCulture);
            }
            default:
                return string.Empty;
        }
    }

    private static double GetDouble(JsonElement r, string key) => r.GetProperty(key).GetDouble();
    private static bool GetBool(JsonElement r, string key) => r.GetProperty(key).GetBoolean();
    private static int GetInt(JsonElement r, string key) => r.GetProperty(key).GetInt32();
    private static string GetString(JsonElement r, string key) => r.GetProperty(key).GetString() ?? "";
}

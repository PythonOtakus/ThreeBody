using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RecoveryRules
{
    internal static string Evaluate(JsonElement r)
    {
        switch (r.GetProperty("mode").GetString())
        {
            case "sun":
                if (!r.GetProperty("hot").GetBoolean()) return "0";
                int phase = r.GetProperty("phase").GetInt32();
                if (phase != 2) return phase == 3 ? "1" : "0";
                float x = Math.Clamp(1f - r.GetProperty("left").GetSingle()/1.8f,0,1);
                return (x*x*(3f-2f*x)).ToString("R",CultureInfo.InvariantCulture);
            case "shade":
                return r.GetProperty("blocked").GetInt32() >= 2 ? "1" : "0";
            case "warmth":
                int near = (r.GetProperty("camp").GetDouble() < 750 ? 1 : 0)
                         | (r.GetProperty("other").GetDouble() < 750 ? 2 : 0);
                float drain = r.GetProperty("configured").GetBoolean() && r.GetProperty("wet").GetSingle() > 0
                    ? r.GetProperty("drain").GetSingle() : 1;
                return FormattableString.Invariant($"{near}|{drain:R}");
            case "collapse":
                bool checkpoint = r.GetProperty("checkpoint").GetBoolean();
                float warmth = r.GetProperty("warmth").GetSingle();
                string route = checkpoint ? "checkpoint" : "nearest";
                int failures = 0;
                if (r.GetProperty("challenge").GetBoolean())
                {
                    route = "rock";
                    warmth = Math.Max(62, warmth);
                    failures = r.GetProperty("rockFails").GetInt32()+1;
                }
                else if (r.GetProperty("lake").GetInt32() is 1 or 2)
                {
                    route = "shelf";
                    failures = r.GetProperty("lakeFails").GetInt32()+1;
                }
                else if (checkpoint) warmth = Math.Max(45, warmth);
                return FormattableString.Invariant($"{route}|{warmth:R}|{failures}|{(failures >= 2 ? 1 : 0)}|{(checkpoint ? 1 : 0)}");
            case "cold":
                string result = RescueRules.Evaluate(r);
                if (!result.EndsWith("|1",StringComparison.Ordinal)) return result;
                return result[..^1] + (r.GetProperty("checkpoint").GetBoolean() ? "checkpoint" : "nearest");
            default:
                return "reject";
        }
    }
}

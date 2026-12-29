using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RouteRules
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = r.GetProperty("mode").GetString() ?? string.Empty;

        switch (mode)
        {
            case "handoff":
            {
                int step = Math.Clamp(r.GetProperty("step").GetInt32(), 0, 3);
                int complete = step == 3 ? 1 : 0;
                return FormattableString.Invariant($"{step}|{step + 1}|{complete}");
            }

            case "shelf":
            {
                int stage = r.GetProperty("stage").GetInt32();

                if (stage == 1)
                {
                    if (!r.GetProperty("follower").GetBoolean())
                    {
                        return "follower";
                    }

                    if (!r.GetProperty("box").GetBoolean())
                    {
                        return "store";
                    }
                }
                else if (stage == 2 && r.GetProperty("box").GetBoolean())
                {
                    return "take";
                }

                return "wait";
            }

            case "ladder":
            {
                float foot = r.GetProperty("foot").GetSingle();
                float top = r.GetProperty("top").GetSingle();

                if (foot >= 380f && top >= 380f)
                {
                    return "wait";
                }

                bool unlocked = r.GetProperty("unlocked").GetBoolean();

                if (foot < 380f)
                {
                    return unlocked ? "up|3|100" : "unlockFoot";
                }

                return unlocked ? "down|4|280" : "unlockTop";
            }

            case "upper":
            {
                if (!r.GetProperty("stepped").GetBoolean() &&
                    r.GetProperty("a").GetSingle() < 360f)
                {
                    return "vault|1|-29";
                }

                if (!r.GetProperty("climbed").GetBoolean() &&
                    r.GetProperty("b").GetSingle() < 360f)
                {
                    return "climb|2|31";
                }

                return "wait";
            }

            case "patrol":
            {
                return !r.GetProperty("climbed").GetBoolean()
                    ? "patrol|5|-71"
                    : "wait";
            }

            case "kindling":
            {
                if (r.GetProperty("taken").GetBoolean())
                {
                    return "wait";
                }

                float warmth = r.GetProperty("warmth").GetSingle();
                float nextWarmth = Math.Min(100f, warmth + 6f);
                return nextWarmth.ToString("R", CultureInfo.InvariantCulture);
            }

            default:
                return "wait";
        }
    }
}

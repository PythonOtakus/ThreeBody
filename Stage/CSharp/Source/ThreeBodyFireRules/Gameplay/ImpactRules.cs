using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ImpactRules
{
    internal static string Evaluate(JsonElement r)
    {
        int streak = r.GetProperty("streak").GetInt32();
        float warmth = r.GetProperty("warmth").GetSingle();
        float heat = r.GetProperty("heat").GetSingle();
        int fails = r.GetProperty("fails").GetInt32();
        bool aid = r.GetProperty("aid").GetBoolean();
        int threshold = r.GetProperty("threshold").GetInt32();

        warmth = Math.Max(0f, warmth - 12f);
        streak += 1;

        bool rescue = streak >= 2;
        int grant = 0;
        float hitCooldown;
        float streakTimer;

        if (rescue)
        {
            streak = 0;
            warmth = Math.Max(warmth, 45f);
            heat = Math.Max(0f, heat - 20f);
            fails += 1;

            if (!aid && fails >= Math.Max(1, threshold))
            {
                grant = 1;
            }

            hitCooldown = 1.8f;
            streakTimer = 0f;
        }
        else
        {
            hitCooldown = 1.15f;
            streakTimer = 4.2f;
        }

        const float recent = 1.6f;

        return string.Join(
            "|",
            streak.ToString(System.Globalization.CultureInfo.InvariantCulture),
            FormatFloat(warmth),
            FormatFloat(heat),
            fails.ToString(System.Globalization.CultureInfo.InvariantCulture),
            grant == 1 ? "1" : "0",
            rescue ? "1" : "0",
            FormatFloat(hitCooldown),
            FormatFloat(streakTimer),
            FormatFloat(recent),
            "880");
    }

    private static string FormatFloat(float value)
    {
        return value.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
    }
}

using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ShadeRules
{
    internal static string Evaluate(JsonElement r)
    {
        var hold = r.GetProperty("hold").GetSingle();
        var delta = r.GetProperty("delta").GetSingle();
        var duration = r.GetProperty("duration").GetSingle();
        var heat = r.GetProperty("heat").GetSingle();
        var rate = r.GetProperty("rate").GetSingle();
        var scale = r.GetProperty("scale").GetSingle();
        var hot = r.GetProperty("hot").GetBoolean();
        var shade = r.GetProperty("shade").GetBoolean();
        var challenge = r.GetProperty("challenge").GetBoolean();
        var passed = r.GetProperty("passed").GetBoolean();
        var phase = r.GetProperty("phase").GetInt32();

        var ev = "wait";
        if (!hot || !shade)
        {
            hold = 0f;
        }
        else if (!challenge || phase != 2)
        {
            hold += delta;
            if (hold >= duration && !passed)
            {
                if (challenge && phase == 1)
                {
                    ev = "sun";
                    hold = 0f;
                }
                else if (challenge && phase == 3)
                {
                    ev = "pass";
                }
                else if (!challenge)
                {
                    ev = "legacy";
                }
            }
        }

        var newHeat = Math.Clamp(heat + rate * delta * scale, 0f, 100f);
        var overheat = newHeat >= 99.9f;
        if (overheat)
        {
            newHeat = 35f;
            hold = 0f;
        }

        return string.Concat(
            ev,
            "|",
            hold.ToString("R", CultureInfo.InvariantCulture),
            "|",
            newHeat.ToString("R", CultureInfo.InvariantCulture),
            "|",
            overheat ? "1" : "0");
    }
}

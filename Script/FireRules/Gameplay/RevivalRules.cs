using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RevivalRules
{
    private const float ActionTime = 0.35f;

    internal static string Evaluate(JsonElement r)
    {
        int gate = r.GetProperty("gate").GetInt32();
        int delivered = r.GetProperty("delivered").GetInt32();
        int need = r.GetProperty("need").GetInt32();
        int stage = r.GetProperty("stage").GetInt32();
        float cooldown = r.GetProperty("cooldown").GetSingle();

        if (gate < 4)
        {
            return "gate";
        }

        if (delivered < need)
        {
            return "items";
        }

        if (cooldown > 0f)
        {
            return "wait";
        }

        if (stage == 0)
        {
            return "inspect|1|" + ActionTime.ToString("R", CultureInfo.InvariantCulture);
        }

        if (stage == 1)
        {
            return "revive|2|" + ActionTime.ToString("R", CultureInfo.InvariantCulture);
        }

        return "wait";
    }
}

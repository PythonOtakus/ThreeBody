using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class CheckpointRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool grounded = r.GetProperty("grounded").GetBoolean();
        bool shadePassed = r.GetProperty("shadePassed").GetBoolean();
        bool hot = r.GetProperty("hot").GetBoolean();
        bool safe = r.GetProperty("safe").GetBoolean();

        int phase = r.GetProperty("phase").GetInt32();
        int lake = r.GetProperty("lake").GetInt32();
        int ice = r.GetProperty("ice").GetInt32();

        float recent = r.GetProperty("recent").GetSingle();
        float timer = r.GetProperty("timer").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        float period = r.GetProperty("period").GetSingle();

        bool canAdvance =
            grounded &&
            !(phase >= 1 && phase <= 3 && !shadePassed) &&
            !(lake >= 1 && lake < 3) &&
            ice < 0 &&
            recent <= 0 &&
            !hot &&
            safe;

        if (canAdvance)
        {
            timer += dt;
        }

        if (canAdvance && timer >= period)
        {
            return "1|0";
        }

        return "0|" + timer.ToString("R", CultureInfo.InvariantCulture);
    }
}

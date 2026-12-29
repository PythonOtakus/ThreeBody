using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class TravelRules
{
    internal static string Evaluate(JsonElement r)
    {
        float x = r.GetProperty("x").GetSingle();
        float z = r.GetProperty("z").GetSingle();
        float depth = r.GetProperty("depth").GetSingle();
        float timer = r.GetProperty("timer").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        bool lake = r.GetProperty("lake").GetBoolean();
        bool ground = r.GetProperty("ground").GetBoolean();
        bool walkable = r.GetProperty("walkable").GetBoolean();
        bool safe = r.GetProperty("safe").GetBoolean();

        if (safe && (MathF.Abs(x) >= 756f || MathF.Abs(z) >= 378f || (!lake && ground && !walkable)))
        {
            return "1|" + timer.ToString("R", CultureInfo.InvariantCulture);
        }

        int mask = 0;
        if (ground)
        {
            timer += dt;
            if (timer >= 0.18f)
            {
                timer = 0f;
                if (walkable)
                {
                    mask |= 2;
                }
            }
        }

        if (depth > 350f)
        {
            mask |= 4;
        }

        return mask.ToString(CultureInfo.InvariantCulture) + "|" + timer.ToString("R", CultureInfo.InvariantCulture);
    }
}

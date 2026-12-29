using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class MotionRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool crouch = r.GetProperty("crouch").GetBoolean();
        bool sprint = r.GetProperty("sprint").GetBoolean();
        bool carry = r.GetProperty("carry").GetBoolean();

        float walk = crouch ? 230f : sprint ? 810f : 435f;
        if (carry)
        {
            walk *= 0.86f;
        }

        float fly = sprint ? 3400f : 1300f;
        float swim = sprint ? 355f : 228f;

        return walk.ToString("R", CultureInfo.InvariantCulture)
            + "|" + fly.ToString("R", CultureInfo.InvariantCulture)
            + "|" + swim.ToString("R", CultureInfo.InvariantCulture);
    }

}

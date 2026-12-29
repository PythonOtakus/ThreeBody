using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class DirectorRules
{
    internal static string Evaluate(JsonElement r)
    {
        switch (r.GetProperty("mode").GetString())
        {
            case "cast":
                // X and Z in map metres, yaw in source radians. The king faces
                // out along the actual gate normal, not a fixed compass direction.
                float x = r.GetProperty("portalX").GetSingle();
                float z = r.GetProperty("portalZ").GetSingle();
                float nx = r.GetProperty("normalX").GetSingle();
                float nz = r.GetProperty("normalZ").GetSingle();
                return FormattableString.Invariant($"-692|195|2.05|-686|198|2.35|{x + nx*9.5f:R}|{z + nz*9.5f:R}|502|-265|-2.3");
            case "crew":
                int station = r.GetProperty("station").GetInt32();
                float length = r.GetProperty("length").GetSingle();
                if (station < 0 || !(length > 0) || !float.IsFinite(length)) return "reject";
                float rate = .95f + .025f * (station % 4);
                float Phase(float lag)
                {
                    float phase = (.67f * station - lag) % length;
                    return phase < 0 ? phase + length : phase;
                }
                // Each row follows the same stroke but hands engage at different times.
                return FormattableString.Invariant($"-0.315|1|0.99|{rate:R}|{Phase(0):R}|{Phase(.18f):R}|{Phase(.32f):R}|{Phase(.47f):R}");
            case "thaw":
                float progress = r.GetProperty("progress").GetSingle();
                return progress < .4f ? "frozen" : progress < .88f ? "drift" : "clear";
            default:
                return "reject";
        }
    }
}

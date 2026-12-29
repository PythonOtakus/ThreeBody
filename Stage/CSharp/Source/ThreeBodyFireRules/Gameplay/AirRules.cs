using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class AirRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool air = r.GetProperty("air").GetBoolean();
        bool was = r.GetProperty("was").GetBoolean();
        int mode = r.GetProperty("mode").GetInt32();

        float dt = r.GetProperty("dt").GetSingle();
        float vz = r.GetProperty("vz").GetSingle();
        float threshold = r.GetProperty("threshold").GetSingle();
        float jump = r.GetProperty("jump").GetSingle();
        float fall = r.GetProperty("fall").GetSingle();
        float land = r.GetProperty("land").GetSingle();
        float jumpLen = r.GetProperty("jumpLen").GetSingle();
        float fallLen = r.GetProperty("fallLen").GetSingle();
        float landLen = r.GetProperty("landLen").GetSingle();
        float fade = r.GetProperty("fade").GetSingle();
        float weight = r.GetProperty("weight").GetSingle();
        float decayed = r.TryGetProperty("airRate", out var decayedRate) ? PoseRules.Damp(weight, 0f, dt, decayedRate.GetSingle()) : r.GetProperty("decayed").GetSingle();
        float rising = r.TryGetProperty("airRate", out var risingRate) ? PoseRules.Damp(weight, 1f, dt, risingRate.GetSingle()) : r.GetProperty("rising").GetSingle();

        if (air && !was)
        {
            mode = vz > MathF.Max(20f, -threshold) ? 1 : 2;
            jump = 0f;
            fall = 0f;
        }

        if (!air && was)
        {
            mode = 3;
            land = 0f;
            weight = 1f;
        }

        if (air)
        {
            weight = rising;

            if (mode == 1)
            {
                jump += dt;
                if (jump >= jumpLen * 0.78f || vz < threshold)
                {
                    mode = 2;
                    fall = 0f;
                }
            }
            else if (mode == 2)
            {
                fall = fallLen > 0f ? (fall + dt) % fallLen : 0f;
            }
            else
            {
                mode = 2;
                fall = 0f;
            }
        }
        else if (mode == 3)
        {
            land += dt;
            if (land >= landLen * Math.Clamp(fade, 0.2f, 1f))
            {
                mode = 0;
                weight = 0f;
                land = 0f;
            }
        }
        else
        {
            weight = decayed;
            if (weight < 0.01f)
            {
                weight = 0f;
                mode = 0;
            }
        }

        return string.Create(
            CultureInfo.InvariantCulture,
            $"{mode}|{jump:R}|{fall:R}|{land:R}|{weight:R}");
    }
}

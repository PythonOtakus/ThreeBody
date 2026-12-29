using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RouteStateRules
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = r.GetProperty("mode").GetString() ?? string.Empty;

        switch (mode)
        {
            case "rift":
            {
                int mask = 0;
                bool step = r.GetProperty("step").GetBoolean();
                bool climb = r.GetProperty("climb").GetBoolean();
                bool ice = r.GetProperty("ice").GetBoolean();
                bool ladder = r.GetProperty("ladder").GetBoolean();

                if (step && climb) mask += 1;
                if (ice || ladder) mask += 2;
                if (r.TryGetProperty("route",out var lane) && lane.GetInt32()==6) mask |= 8;
                if (mask != 0) mask |= 4;

                return mask.ToString(CultureInfo.InvariantCulture);
            }

            case "checkpoint":
            {
                bool valid = r.GetProperty("valid").GetBoolean();
                float dust = r.GetProperty("dust").GetSingle();
                float clearance;
                if (r.TryGetProperty("pendulums", out JsonElement pendulums) &&
                    pendulums.ValueKind == JsonValueKind.Array && pendulums.GetArrayLength() % 4 == 0)
                {
                    float px = r.GetProperty("heroX").GetSingle(), pz = r.GetProperty("heroZ").GetSingle();
                    float amplitude = r.GetProperty("amplitude").GetSingle();
                    float halfFactor = MathF.Abs(MathF.Sin(amplitude));
                    clearance = float.MaxValue;
                    int count = pendulums.GetArrayLength() / 4;
                    for (int i = 0; i < count; i++)
                    {
                        float x = pendulums[i * 4].GetSingle(), z = pendulums[i * 4 + 1].GetSingle();
                        float radius = pendulums[i * 4 + 2].GetSingle(), bobY = pendulums[i * 4 + 3].GetSingle();
                        float halfSpan = MathF.Abs(halfFactor * bobY);
                        float clamped = Math.Clamp(px, x - halfSpan, x + halfSpan);
                        float dx = px - clamped, dz = pz - z;
                        float gap = MathF.Sqrt(dx * dx + dz * dz) - radius;
                        if (gap < clearance) clearance = gap;
                    }
                }
                else clearance = r.GetProperty("clearance").GetSingle();

                float threshold = Math.Max(0.8f, (valid ? Math.Clamp(dust, 0f, 400f) * 0.01f : 1.5f) + 0.34f);
                return clearance >= threshold ? "1" : "0";
            }

            case "shallow":
            {
                float q = r.GetProperty("q").GetSingle();
                float depth = r.GetProperty("depth").GetSingle();
                bool deep = r.GetProperty("deep").GetBoolean();

                return q < 1.13f && depth < -0.03f && depth > -0.29f && !deep ? "1" : "0";
            }

            case "target":
            {
                int region = r.GetProperty("region").GetInt32();
                int phase = r.GetProperty("phase").GetInt32();

                return region == 2 && phase >= 1 && phase <= 4
                    ? phase.ToString(CultureInfo.InvariantCulture)
                    : "0";
            }

            case "reset":
            {
                bool passed = r.GetProperty("passed").GetBoolean();
                return passed ? "0" : "1";
            }

            default:
                return string.Empty;
        }
    }
}

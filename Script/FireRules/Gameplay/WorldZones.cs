using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class WorldZones
{
    private const string Rejected = "reject";

    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object)
        {
            return Rejected;
        }

        if (!r.TryGetProperty("mode", out JsonElement modeElement) ||
            modeElement.ValueKind != JsonValueKind.String)
        {
            return Rejected;
        }

        string? mode = modeElement.GetString();
        if (mode == "ice")
        {
            return EvaluateIce(r);
        }

        if (mode == "lake")
        {
            return EvaluateLake(r);
        }

        return Rejected;
    }

    private static string EvaluateIce(JsonElement r)
    {
        if (r.TryGetProperty("hero", out JsonElement hero) && hero.ValueKind == JsonValueKind.Array &&
            hero.GetArrayLength() >= 2 && r.TryGetProperty("centers", out JsonElement centers) &&
            centers.ValueKind == JsonValueKind.Array && centers.GetArrayLength() % 3 == 0)
        {
            double hx = hero[0].GetDouble(), hz = hero[1].GetDouble();
            int count = centers.GetArrayLength() / 3;
            for (int index = 0; index < count; index++)
            {
                double dx = hx - centers[index * 3].GetDouble();
                double dz = hz - centers[index * 3 + 1].GetDouble();
                double radius = centers[index * 3 + 2].GetDouble();
                if (radius >= 0 && dx * dx + dz * dz <= radius * radius)
                    return index.ToString(CultureInfo.InvariantCulture);
            }
            return "-1";
        }
        if (!r.TryGetProperty("circles", out JsonElement circles) ||
            circles.ValueKind != JsonValueKind.Array)
        {
            return Rejected;
        }

        int length = circles.GetArrayLength();
        if ((length & 1) != 0)
        {
            return Rejected;
        }

        double[] values = new double[length];
        int offset = 0;

        foreach (JsonElement item in circles.EnumerateArray())
        {
            if (!TryReadNonNegativeFiniteNumber(item, out double value))
            {
                return Rejected;
            }

            values[offset++] = value;
        }

        int pairCount = length / 2;
        for (int index = 0; index < pairCount; index++)
        {
            double distance = values[index * 2];
            double radius = values[index * 2 + 1];

            if (distance <= radius)
            {
                return index.ToString(CultureInfo.InvariantCulture);
            }
        }

        return "-1";
    }

    private static string EvaluateLake(JsonElement r)
    {
        double distance;
        if (r.TryGetProperty("hero", out JsonElement hero) && hero.ValueKind == JsonValueKind.Array &&
            hero.GetArrayLength() >= 2 && r.TryGetProperty("center", out JsonElement center) &&
            center.ValueKind == JsonValueKind.Array && center.GetArrayLength() >= 2)
        {
            double dx = hero[0].GetDouble() - center[0].GetDouble();
            double dz = hero[1].GetDouble() - center[1].GetDouble();
            distance = Math.Sqrt(dx * dx + dz * dz);
            if (!TryReadNonNegativeFiniteNumber(r.GetProperty("radius"), out double rawRadius)) return Rejected;
            return distance > rawRadius * 100.0 ? "1" : "0";
        }
        if (!r.TryGetProperty("distance", out JsonElement distanceElement) ||
            !r.TryGetProperty("radius", out JsonElement radiusElement))
        {
            return Rejected;
        }

        if (!TryReadNonNegativeFiniteNumber(distanceElement, out distance) ||
            !TryReadNonNegativeFiniteNumber(radiusElement, out double oldRadius))
        {
            return Rejected;
        }

        return distance > oldRadius * 100.0 ? "1" : "0";
    }

    private static bool TryReadNonNegativeFiniteNumber(JsonElement element, out double value)
    {
        value = 0.0;

        if (element.ValueKind != JsonValueKind.Number)
        {
            return false;
        }

        if (!element.TryGetDouble(out double parsed) ||
            !double.IsFinite(parsed) ||
            parsed < 0.0)
        {
            return false;
        }

        value = parsed;
        return true;
    }
}

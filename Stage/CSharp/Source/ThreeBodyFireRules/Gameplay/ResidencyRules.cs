using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ResidencyRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object)
        {
            throw new ArgumentException("Input must be a JSON object.", nameof(r));
        }

        double distance = ReadNonNegativeNumber(r, "distance");
        double preload = ReadNonNegativeNumber(r, "preload");
        double active = ReadNonNegativeNumber(r, "active");
        bool preview = ReadBoolean(r, "preview");

        bool show = preview || distance <= active;
        bool load = preview || distance <= preload || show;

        int mask = (load ? 1 : 0) | (show ? 2 : 0);
        return mask.ToString(CultureInfo.InvariantCulture);
    }

    private static double ReadNonNegativeNumber(JsonElement r, string name)
    {
        if (!r.TryGetProperty(name, out JsonElement value) ||
            value.ValueKind != JsonValueKind.Number ||
            !value.TryGetDouble(out double number) ||
            double.IsNaN(number) ||
            double.IsInfinity(number))
        {
            throw new ArgumentException($"Property '{name}' must be a finite number.", nameof(r));
        }

        if (number < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(r), $"Property '{name}' must be non-negative.");
        }

        return number;
    }

    private static bool ReadBoolean(JsonElement r, string name)
    {
        if (!r.TryGetProperty(name, out JsonElement value) ||
            (value.ValueKind != JsonValueKind.True && value.ValueKind != JsonValueKind.False))
        {
            throw new ArgumentException($"Property '{name}' must be a boolean.", nameof(r));
        }

        return value.GetBoolean();
    }
}

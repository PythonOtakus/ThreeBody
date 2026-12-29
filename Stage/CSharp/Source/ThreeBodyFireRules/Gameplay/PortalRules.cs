using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class PortalRules
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = GetString(r, "mode");
        int stage = GetInt(r, "stage");

        if (string.Equals(mode, "press", StringComparison.Ordinal))
        {
            switch (stage)
            {
                case 0:
                    return "report";
                case 1:
                    if (!GetBool(r, "crouch"))
                    {
                        return "lowIn";
                    }
                    if (GetDouble(r, "cooldown") > 0d)
                    {
                        return "wait";
                    }
                    return "enter|2|" + FormatR(0.45d);
                case 3:
                    if (!GetBool(r, "crouch"))
                    {
                        return "lowOut";
                    }
                    if (GetDouble(r, "cooldown") > 0d)
                    {
                        return "wait";
                    }
                    return "exit|4|" + FormatR(0.45d);
                case 2:
                    if (GetDouble(r, "transit") > 0d)
                    {
                        return "transit";
                    }
                    return GetInt(r, "prophecy") < 6 ? "advance" : "done";
                default:
                    return "after";
            }
        }

        if (string.Equals(mode, "location", StringComparison.Ordinal))
        {
            double forward = GetDouble(r, "forward");
            double side = GetDouble(r, "side");
            double absSide = Math.Abs(side);

            if (stage == 2 &&
                GetDouble(r, "transit") <= 0d &&
                !GetBool(r, "seen") &&
                (!GetBool(r, "hall") || (forward > -60d && forward < -48d && absSide < 6.8d)))
            {
                return "intro";
            }

            if (stage == 3 && forward > 3d && absSide < 3.2d)
            {
                return "leave";
            }

            return "wait";
        }

        return string.Empty;
    }

    private static string FormatR(double value)
    {
        return value.ToString("R", CultureInfo.InvariantCulture);
    }

    private static bool TryGetProperty(JsonElement r, string name, out JsonElement value)
    {
        if (r.ValueKind == JsonValueKind.Object && r.TryGetProperty(name, out value))
        {
            return true;
        }
        value = default;
        return false;
    }

    private static string GetString(JsonElement r, string name)
    {
        if (TryGetProperty(r, name, out JsonElement v) && v.ValueKind == JsonValueKind.String)
        {
            return v.GetString() ?? string.Empty;
        }
        return string.Empty;
    }

    private static bool GetBool(JsonElement r, string name)
    {
        if (!TryGetProperty(r, name, out JsonElement v))
        {
            return false;
        }
        if (v.ValueKind == JsonValueKind.True)
        {
            return true;
        }
        if (v.ValueKind == JsonValueKind.False)
        {
            return false;
        }
        if (v.ValueKind == JsonValueKind.String && bool.TryParse(v.GetString(), out bool parsed))
        {
            return parsed;
        }
        return false;
    }

    private static double GetDouble(JsonElement r, string name)
    {
        if (!TryGetProperty(r, name, out JsonElement v))
        {
            return 0d;
        }
        if (v.ValueKind == JsonValueKind.Number && v.TryGetDouble(out double number))
        {
            return number;
        }
        if (v.ValueKind == JsonValueKind.String &&
            double.TryParse(v.GetString(), NumberStyles.Float, CultureInfo.InvariantCulture, out double parsed))
        {
            return parsed;
        }
        return 0d;
    }

    private static int GetInt(JsonElement r, string name)
    {
        if (!TryGetProperty(r, name, out JsonElement v))
        {
            return 0;
        }
        if (v.ValueKind == JsonValueKind.Number)
        {
            if (v.TryGetInt32(out int number))
            {
                return number;
            }
            if (v.TryGetDouble(out double real))
            {
                return (int)real;
            }
        }
        if (v.ValueKind == JsonValueKind.String &&
            int.TryParse(v.GetString(), NumberStyles.Integer, CultureInfo.InvariantCulture, out int parsed))
        {
            return parsed;
        }
        return 0;
    }
}

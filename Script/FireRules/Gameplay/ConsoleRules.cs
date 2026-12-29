#nullable enable

using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ConsoleRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (!r.TryGetProperty("args", out JsonElement argsElement) ||
            argsElement.ValueKind is JsonValueKind.Null or JsonValueKind.Undefined)
        {
            return "panel";
        }

        if (argsElement.ValueKind != JsonValueKind.Array)
        {
            return "invalid";
        }

        int count = argsElement.GetArrayLength();
        if (count == 0)
        {
            return "panel";
        }

        string?[] args = new string?[count];
        int index = 0;
        foreach (JsonElement item in argsElement.EnumerateArray())
        {
            args[index++] = item.ValueKind == JsonValueKind.String ? item.GetString() : null;
        }

        string? firstArg = args[0];
        if (firstArg is null)
        {
            return "invalid";
        }

        string command = firstArg.ToLowerInvariant();

        if (count == 1)
        {
            return command switch
            {
                "panel" => "panel",
                "help" => "help",
                "pos" => "pos",
                "cold" => "gmCold",
                "heal" => "heal",
                "lock" => "lock",
                "fly" => "fly",
                "hud" => "hud",
                "parity" => "parity",
                "snapshot" => "snapshot",
                "back" => "back",
                _ => "invalid"
            };
        }

        return command switch
        {
            "sky" => EvaluateSky(args, count),
            "time" => EvaluateTime(args, count),
            "tp" => EvaluateTeleport(args, count, r),
            _ => "invalid"
        };
    }

    private static string EvaluateSky(string?[] args, int count)
    {
        if (count != 2)
        {
            return "invalid";
        }

        string? rawMode = args[1];
        if (rawMode is null)
        {
            return "invalid";
        }

        return rawMode.ToLowerInvariant() switch
        {
            "dusk" => "sky|0",
            "night" => "sky|1",
            "heat" => "sky|2",
            "blue" => "sky|3",
            "dawn" => ("sky" + "|" + "3" + "|" + "1" + "|" + Loc.Get("ConsoleRules.dawn")),
            "stars" => ("sky" + "|" + "1" + "|" + "2" + "|" + Loc.Get("ConsoleRules.stars")),
            "dual" => ("sky" + "|" + "2" + "|" + "3" + "|" + Loc.Get("ConsoleRules.dual")),
            "triple" => ("sky" + "|" + "2" + "|" + "4" + "|" + Loc.Get("ConsoleRules.triple")),
            _ => "invalid"
        };
    }

    private static string EvaluateTime(string?[] args, int count)
    {
        if (count != 2)
        {
            return "invalid";
        }

        string? rawRate = args[1];
        if (rawRate is null || !TryParseDecimalFloat(rawRate, out float rate))
        {
            return "rateError";
        }

        if (rate < 0.1f || rate > 3f)
        {
            return "rateError";
        }

        return "time|" + FormatFloat(rate);
    }

    private static string EvaluateTeleport(string?[] args, int count, JsonElement r)
    {
        if (count == 2)
        {
            string? rawTarget = args[1];
            if (rawTarget is null)
            {
                return "invalid";
            }

            string target = rawTarget.ToLowerInvariant();
            if (target.Length == 1 && target[0] >= 'a' && target[0] <= 'h')
            {
                return "region|" + (target[0] - 'a').ToString(CultureInfo.InvariantCulture);
            }

            if (string.IsNullOrWhiteSpace(target))
            {
                return "invalid";
            }

            return "spot|" + target;
        }

        if (count != 3 && count != 4)
        {
            return "invalid";
        }

        string? rawX = args[1];
        string? rawY = args[2];
        if (rawX is null || !TryParseDecimalFloat(rawX, out float x))
        {
            return "invalid";
        }

        if (rawY is null || !TryParseDecimalFloat(rawY, out float y))
        {
            return "invalid";
        }

        float yaw;
        if (count == 4)
        {
            string? rawYaw = args[3];
            if (rawYaw is null || !TryParseDecimalFloat(rawYaw, out yaw))
            {
                return "invalid";
            }
        }
        else
        {
            yaw = 0f;
            if (r.TryGetProperty("yaw", out JsonElement yawElement) &&
                yawElement.ValueKind == JsonValueKind.Number)
            {
                if (!yawElement.TryGetSingle(out yaw))
                {
                    return "invalid";
                }
            }
        }

        if (!float.IsFinite(yaw))
        {
            return "invalid";
        }

        if (MathF.Abs(x) >= 756f || MathF.Abs(y) >= 378f)
        {
            return "bounds";
        }

        return "point|" + FormatFloat(x) + "|" + FormatFloat(y) + "|" + FormatFloat(yaw);
    }

    private static bool TryParseDecimalFloat(string s, out float value)
    {
        value = 0f;
        if (s.Length == 0)
        {
            return false;
        }

        int i = 0;
        if (s[i] == '+' || s[i] == '-')
        {
            i++;
            if (i == s.Length)
            {
                return false;
            }
        }

        bool hasDigit = false;
        bool hasDot = false;
        for (; i < s.Length; i++)
        {
            char c = s[i];
            if (c >= '0' && c <= '9')
            {
                hasDigit = true;
            }
            else if (c == '.' && !hasDot)
            {
                hasDot = true;
            }
            else
            {
                return false;
            }
        }

        if (!hasDigit)
        {
            return false;
        }

        if (!float.TryParse(
                s,
                NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint,
                CultureInfo.InvariantCulture,
                out value))
        {
            return false;
        }

        return float.IsFinite(value);
    }

    private static string FormatFloat(float value)
    {
        return value.ToString("R", CultureInfo.InvariantCulture);
    }
}

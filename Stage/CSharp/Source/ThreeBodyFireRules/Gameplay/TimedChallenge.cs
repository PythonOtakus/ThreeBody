using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class TimedChallenge
{
    private const string Rejected = "reject|0";

    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object ||
            !r.TryGetProperty("kind", out JsonElement kindElement) ||
            kindElement.ValueKind != JsonValueKind.String)
        {
            return Rejected;
        }

        return kindElement.GetString() switch
        {
            "overhead" => EvaluateOverhead(r),
            "soak" => EvaluateSoak(r),
            "ice" => EvaluateIce(r),
            _ => Rejected
        };
    }

    private static string EvaluateOverhead(JsonElement r)
    {
        if (!TryGetFiniteFloat(r, "elapsed", out float elapsed) ||
            !TryGetFiniteFloat(r, "heat", out float heat) ||
            !TryGetFiniteFloat(r, "resume", out float resume) ||
            !TryGetFiniteFloat(r, "delta", out float delta) ||
            !TryGetFiniteFloat(r, "duration", out float duration) ||
            elapsed < 0f ||
            delta < 0f ||
            duration <= 0f)
        {
            return Rejected;
        }

        if (elapsed <= 0.001f && heat > resume)
        {
            return Format("block", elapsed);
        }

        float next = elapsed + delta;
        if (float.IsNaN(next) || float.IsInfinity(next))
        {
            return Rejected;
        }

        return Format(next >= duration ? "advance" : "wait", next);
    }

    private static string EvaluateSoak(JsonElement r)
    {
        if (!TryGetFiniteFloat(r, "elapsed", out float elapsed) ||
            !TryGetBoolean(r, "active", out bool active) ||
            !TryGetFiniteFloat(r, "delta", out float delta) ||
            !TryGetFiniteFloat(r, "duration", out float duration) ||
            elapsed < 0f ||
            delta < 0f ||
            duration <= 0f)
        {
            return Rejected;
        }

        if (active)
        {
            float next = elapsed + delta;
            if (float.IsNaN(next) || float.IsInfinity(next))
            {
                return Rejected;
            }

            return Format(next >= duration ? "advance" : "wait", next);
        }

        float rolledBack = elapsed - delta * 0.5f;
        if (float.IsNaN(rolledBack) || float.IsInfinity(rolledBack))
        {
            return Rejected;
        }

        if (rolledBack < 0f)
        {
            rolledBack = 0f;
        }

        return Format("wait", rolledBack);
    }

    private static string EvaluateIce(JsonElement r)
    {
        if (!TryGetFiniteFloat(r, "elapsed", out float elapsed) ||
            !TryGetBoolean(r, "active", out bool active) ||
            !TryGetFiniteFloat(r, "delta", out float delta) ||
            !TryGetFiniteFloat(r, "duration", out float duration) ||
            elapsed < 0f ||
            delta < 0f ||
            duration <= 0f)
        {
            return Rejected;
        }

        if (active)
        {
            elapsed += delta;
            if (float.IsNaN(elapsed) || float.IsInfinity(elapsed))
            {
                return Rejected;
            }
        }

        return Format(elapsed >= duration ? "advance" : "wait", elapsed);
    }

    private static bool TryGetFiniteFloat(JsonElement r, string name, out float value)
    {
        value = 0f;
        return r.TryGetProperty(name, out JsonElement element) &&
               element.ValueKind == JsonValueKind.Number &&
               element.TryGetSingle(out value) &&
               !float.IsNaN(value) &&
               !float.IsInfinity(value);
    }

    private static bool TryGetBoolean(JsonElement r, string name, out bool value)
    {
        value = false;
        if (!r.TryGetProperty(name, out JsonElement element))
        {
            return false;
        }

        if (element.ValueKind == JsonValueKind.True)
        {
            value = true;
            return true;
        }

        if (element.ValueKind == JsonValueKind.False)
        {
            value = false;
            return true;
        }

        return false;
    }

    private static string Format(string eventName, float value)
    {
        return eventName + "|" + value.ToString("R", CultureInfo.InvariantCulture);
    }
}

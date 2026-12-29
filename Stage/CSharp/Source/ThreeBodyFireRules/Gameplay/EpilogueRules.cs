using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class EpilogueRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object ||
            !r.TryGetProperty("mode", out JsonElement modeElement) ||
            modeElement.ValueKind != JsonValueKind.String)
        {
            return "wait";
        }

        string? mode = modeElement.GetString();

        switch (mode)
        {
            case "report":
                return EvaluateReport(r);

            case "delivery":
                return EvaluateDelivery(r);

            case "celebrate":
                return EvaluateCelebrate(r);

            case "audienceEvent":
                string command = EvaluateAudience(r);
                if (command == "wait") return command;
                return command + (command[0] switch {
                    '0' => ("|" + "h_final_1" + "|" + "audienceOne" + "|" + Loc.Get("EpilogueRules.391")),
                    '1' => ("|" + "h_final_2" + "|" + "audienceTwo" + "|" + Loc.Get("EpilogueRules.392")),
                    _ => ("|" + "h_final_3" + "|" + "finish" + "|" + Loc.Get("EpilogueRules.393"))
                });
            case "audience":
                return EvaluateAudience(r);

            default:
                return "wait";
        }
    }

    private static string EvaluateReport(JsonElement r)
    {
        if (!ReadBool(r, "passed"))
        {
            return "blocked";
        }

        int step = ReadInt32(r, "step");
        if (step >= 3)
        {
            return "wait";
        }

        int nextStep = step + 1;
        int open = nextStep >= 3 ? 1 : 0;
        return string.Create(CultureInfo.InvariantCulture, $"{step}|{nextStep}|{open}");
    }

    private static string EvaluateDelivery(JsonElement r)
    {
        int delivered = ReadInt32(r, "delivered");
        int day = ReadInt32(r, "day");
        int lines = ReadInt32(r, "lines");
        bool unlocked = ReadBool(r, "unlocked");

        int n = delivered + 1;
        int index = day < n && n <= 8 && n <= lines ? n - 1 : -1;
        int unlock = unlocked ? 0 : 1;

        return string.Create(CultureInfo.InvariantCulture, $"{n}|{index}|{unlock}");
    }

    private static string EvaluateCelebrate(JsonElement r)
    {
        bool revived = ReadBool(r, "revived");
        bool celebrated = ReadBool(r, "celebrated");

        return revived && !celebrated ? "8" : "wait";
    }

    private static string EvaluateAudience(JsonElement r)
    {
        if (!ReadBool(r, "celebrated"))
        {
            return "wait";
        }

        if (ReadBool(r, "ended") || r.GetProperty("cooldown").GetSingle() > 0)
        {
            return "wait";
        }

        int step = ReadInt32(r, "step");
        if (step < 0)
        {
            step = 0;
        }
        else if (step > 2)
        {
            step = 2;
        }

        const double nextCooldown = 0.65;
        return string.Create(CultureInfo.InvariantCulture, $"{step}|{step + 1}|{nextCooldown:R}");
    }

    private static int ReadInt32(JsonElement r, string name)
    {
        return r.TryGetProperty(name, out JsonElement value) &&
               value.ValueKind == JsonValueKind.Number &&
               value.TryGetInt32(out int result)
            ? result
            : 0;
    }

    private static bool ReadBool(JsonElement r, string name)
    {
        if (r.TryGetProperty(name, out JsonElement value))
        {
            if (value.ValueKind == JsonValueKind.True)
            {
                return true;
            }

            if (value.ValueKind == JsonValueKind.False)
            {
                return false;
            }
        }

        return false;
    }
}

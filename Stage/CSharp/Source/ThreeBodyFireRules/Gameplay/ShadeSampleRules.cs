using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ShadeSampleRules
{
    internal static string Evaluate(JsonElement r)
    {
        float dt = r.GetProperty("dt").GetSingle();
        float timer = r.GetProperty("timer").GetSingle();
        float pending = r.GetProperty("pending").GetSingle();
        bool raw = r.GetProperty("raw").GetBoolean();
        bool shade = r.GetProperty("shade").GetBoolean();

        timer += dt;

        bool hasSample = r.TryGetProperty("sample", out JsonElement sampleElement)
            && sampleElement.ValueKind != JsonValueKind.Null;

        if (timer >= 0.1f)
        {
            if (!hasSample)
            {
                return "probe";
            }

            timer %= 0.1f;
            bool sample = sampleElement.GetBoolean();

            if (sample != raw)
            {
                raw = sample;
                pending = 0f;
            }
            else
            {
                pending += 0.1f;
                if (shade != raw && pending >= 0.1999f)
                {
                    shade = raw;
                    pending = 0f;
                }
            }
        }

        int phase = r.GetProperty("phase").GetInt32();
        int lake = r.GetProperty("lake").GetInt32();
        bool passed = r.GetProperty("passed").GetBoolean();
        bool aid = r.GetProperty("aid").GetBoolean();
        bool lakeAid = r.GetProperty("lakeAid").GetBoolean();
        float oldDist = r.GetProperty("oldDist").GetSingle();
        float newDist = r.GetProperty("newDist").GetSingle();
        float oldRadius = r.GetProperty("oldRadius").GetSingle();
        float newRadius = r.GetProperty("newRadius").GetSingle();
        float scale = r.GetProperty("scale").GetSingle();
        float lakeScale = r.GetProperty("lakeScale").GetSingle();

        bool challenge = phase >= 1 && phase <= 3 && !passed;

        // Heat recovery at the dry shelf must leave time to interact.
        // Keep geometric shade unchanged for sky and shadow puzzles.
        bool recovery = lake is 1 or 2 && !challenge
            && r.TryGetProperty("lakeFails", out var falls) && falls.GetInt32() > 0
            && r.TryGetProperty("shelfDist", out var distance) && distance.GetSingle() is >= 0 and <= 200;
        bool effective = shade || recovery;
        if (effective && challenge)
        {
            if (phase == 1)
            {
                effective = oldDist <= oldRadius;
            }
            else if (phase == 3)
            {
                effective = newDist <= newRadius;
            }
        }

        float factor = challenge
            ? (aid ? scale : 1f)
            : (((lake == 1 || lake == 2) && lakeAid) ? lakeScale : 1f);

        return string.Join(
            "|",
            timer.ToString("R", CultureInfo.InvariantCulture),
            pending.ToString("R", CultureInfo.InvariantCulture),
            raw ? "1" : "0",
            shade ? "1" : "0",
            challenge ? "1" : "0",
            effective ? "1" : "0",
            factor.ToString("R", CultureInfo.InvariantCulture));
    }
}

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class FrameSchedule
{
    private static readonly Dictionary<string, float> Clocks = new(StringComparer.Ordinal);

    internal static string Close(JsonElement r)
    {
        string id=r.GetProperty("session").GetString()!;
        ThreeBody.FireRules.FireRulesProtocol.EndSession(id);
        RunSession.Close(id);
        RunState.Close(id);
        lock (Clocks) return Clocks.Remove(id) ? "1" : "0";
    }

    internal static string Evaluate(JsonElement r)
    {
        bool flying = r.GetProperty("flying").GetBoolean();
        bool observing = r.GetProperty("observing").GetBoolean();
        bool traversing = r.GetProperty("traversing").GetBoolean();
        bool locked = r.GetProperty("locked").GetBoolean();
        bool adventure = r.GetProperty("adventure").GetBoolean();

        float dt = r.GetProperty("dt").GetSingle();
        float toast = r.GetProperty("toast").GetSingle();
        float clock = r.GetProperty("clock").GetSingle();

        if (!float.IsFinite(dt) || dt < 0f)
        {
            throw new ArgumentOutOfRangeException(nameof(dt), dt, "dt must be finite and non-negative.");
        }

        // The engine clock is a restore point only on the first frame after managed reload.
        if (r.TryGetProperty("session", out var session) && session.GetString() is {Length: >0} id)
        {
            lock (Clocks)
            {
                if (Clocks.TryGetValue(id, out var previous)) clock = previous;
                Clocks[id] = clock + dt;
            }
        }
        List<string> fields = new(13)
        {
            (clock + dt).ToString("R", CultureInfo.InvariantCulture),
            MathF.Max(0f, toast - dt).ToString("R", CultureInfo.InvariantCulture),
            (locked ? 0f : dt).ToString("R", CultureInfo.InvariantCulture),
            "visual",
            "region",
            "fire",
            "box"
        };

        if (flying)
        {
            if (observing)
            {
                fields.Add("cancelObserve");
            }

            if (traversing)
            {
                fields.Add("cancelTraverse");
            }
        }
        else
        {
            fields.Add("observe");
            fields.Add("shade");
            fields.Add("warmth");
            fields.Add("pendulum");
            fields.Add("companions");

            if (adventure)
            {
                fields.Add("adventure");
            }
        }

        return string.Join('|', fields);
    }
}

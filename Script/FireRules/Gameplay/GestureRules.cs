using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class GestureRules
{
    internal static string Evaluate(JsonElement r)
    {
        int kind = r.GetProperty("kind").GetInt32();
        float duration = r.GetProperty("duration").GetSingle();
        float time = r.GetProperty("time").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        bool valid = r.GetProperty("valid").GetBoolean();
        var now = r.GetProperty("now");
        var last = r.GetProperty("last");
        var lengths = r.GetProperty("lengths");

        string why = "none";

        if (valid)
        {
            int next = 0;
            string reason = why;

            if (last[0].GetInt32() == 0 && now[0].GetInt32() == 1)
            {
                next = 1;
                reason = "carry_scroll";
            }
            else if (now[1].GetInt32() > last[1].GetInt32())
            {
                next = 1;
                reason = "pick_wood";
            }
            else if (now[2].GetInt32() != last[2].GetInt32())
            {
                next = 1;
                reason = "deliver_scroll";
            }
            else if (now[3].GetInt32() != last[3].GetInt32() || (last[4].GetInt32() == 0 && now[4].GetInt32() == 1))
            {
                next = 2;
                reason = "fire_strike";
            }
            else if (now[5].GetInt32() != last[5].GetInt32())
            {
                next = 4;
                reason = "head_cover";
            }
            else if (now[6].GetInt32() != last[6].GetInt32() || now[7].GetInt32() != last[7].GetInt32() || now[8].GetInt32() != last[8].GetInt32() || now[9].GetInt32() != last[9].GetInt32())
            {
                next = 3;
                reason = "interact";
            }

            if (next != 0)
            {
                kind = next;
                duration = lengths[kind - 1].GetSingle();
                time = 0f;
                why = reason;
            }
        }

        if (kind != 0)
        {
            time += dt;
            if (time >= duration)
            {
                kind = 0;
                time = 0f;
                duration = 0f;
            }
        }

        return kind.ToString(CultureInfo.InvariantCulture)
            + "|" + time.ToString("R", CultureInfo.InvariantCulture)
            + "|" + duration.ToString("R", CultureInfo.InvariantCulture)
            + "|" + why;
    }
}

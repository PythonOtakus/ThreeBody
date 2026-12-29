using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// Sparse event changes. A missing field leaves that part of the current game untouched.
internal static class ChapterRules
{
    private enum Sky { Unchanged=-1, Dusk, Night, Heat, Blue }
    private static string Change(int phase=-1, int lake=-1, int gate=-1, int seen=-1,
        Sky sky=Sky.Unchanged, float thaw=-1, float notice=-1, float warning=-1,
        float hint=-1, int ice=-1, float protection=-1, int passed=-1) =>
        FormattableString.Invariant($"{phase}|{lake}|{gate}|{seen}|{(int)sky}|{thaw:R}|{notice:R}|{warning:R}|{hint:R}|{ice}|{protection:R}|{passed}");

    internal static string Evaluate(JsonElement r)
    {
        switch (r.GetProperty("event").GetString())
        {
            case "begin": return "2|100|0|0|0|1.5|0";
            case "teleport": return Change(protection:1.4f);
            case "shadeArrival": return Change(sky:Sky.Heat);
            case "waitForSun": return Change(notice:2.4f);
            case "oldShadow": return Change(phase:2);
            case "overhead": return Change(phase:3);
            case "newShadow": return Change(phase:4,sky:Sky.Dusk,passed:1);
            case "legacyShadow": return Change(passed:1);
            case "heatReset": return Change(phase:1,sky:Sky.Heat);
            case "iceBreak": return Change(ice:RunSession.BreakIce(r));
            case "shelf": return Change(lake:1,sky:Sky.Heat);
            case "returnToShelf": return Change(warning:1.6f);
            case "lakeDone": return Change(lake:2,sky:Sky.Dusk);
            case "first": return Change(seen:1);
            case "complete": return Change(seen:r.GetProperty("target").GetInt32(),sky:Sky.Blue);
            case "patrolHint": return Change(hint:2.6f);
            case "palaceExit": return Change(gate:4,sky:Sky.Blue,thaw:1);
            case "eat":
                int count = r.GetProperty("count").GetInt32();
                float warmth = r.GetProperty("warmth").GetSingle();
                int status = InventoryRules.UseRation(count, warmth, out float after);
                if (status == 2) --count;
                string feedback = status switch {
                    0 => ("2.4" + "|" + Loc.Get("ChapterRules.365")),
                    1 => ("2.2" + "|" + Loc.Get("ChapterRules.366")),
                    _ => ("2.8" + "|" + Loc.Format("ChapterRules.367", after-warmth, count))
                };
                return FormattableString.Invariant($"{count}|{after:R}|{feedback}");
            default: return "";
        }
    }
}

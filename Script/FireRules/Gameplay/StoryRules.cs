using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class StoryRules
{
    private static readonly string[] Predictions = {
        "StoryRules.721",
        "StoryRules.722",
        "StoryRules.723",
        "StoryRules.724",
        "StoryRules.725",
        "StoryRules.726"
    };

    internal static string Evaluate(JsonElement r)
    {
        if (r.GetProperty("mode").GetString() == "finishTraversal")
            return r.GetProperty("kind").GetInt32() switch
            {
                1 => ("1" + "|" + "c_upper_1" + "|" + Loc.Get("StoryRules.727") + "|" + Loc.Get("StoryLines.Line010") + "|" + "4.0" + "|" + "|"),
                2 => ("2" + "|" + "c_upper_2" + "|" + Loc.Get("StoryRules.728") + "|" + Loc.Get("StoryLines.Line012") + "|" + "4.0" + "|" + "|"),
                6 => ("2" + "|" + "c_upper_done" + "|" + Loc.Get("StoryRules.728") + "|" + Loc.Get("StoryLines.Line012") + "|" + "4.0" + "|" + "|"),
                3 => ("4" + "|" + "c_ladder_done" + "|" + Loc.Get("StoryRules.729") + "|" + Loc.Get("StoryRules.730") + "|" + "4.2" + "|" + "|"),
                4 => ("4" + "|" + "c_ladder_done" + "|" + Loc.Get("StoryRules.729") + "|" + Loc.Get("StoryRules.730") + "|" + "4.2" + "|" + "|"),
                5 => ("8" + "|" + "f_patrol_climb" + "|" + Loc.Get("StoryRules.731") + "|" + Loc.Get("StoryRules.732") + "|" + "4.2" + "|" + "|"),
                7 => ("56" + "|" + "f_patrol_climb" + "|" + Loc.Get("StoryRules.731") + "|" + Loc.Get("StoryLines.Line036") + "|" + "4.6" + "|" + Loc.Get("StoryLines.Line035") + "|" + "f_passed"),
                _ => ""
            };
        if (r.GetProperty("mode").GetString() == "ending")
            return ("night" + "|" + "7" + "|" + Loc.Get("StoryRules.733") + "|" + Loc.Get("StoryRules.734") + "|" + Loc.Get("StoryRules.735") + "|" + Loc.Get("StoryRules.736") + "|" + Loc.Get("StoryRules.737") + "|" + Loc.Get("StoryRules.738"));
        int current = r.GetProperty("stage").GetInt32();
        if (r.GetProperty("cooldown").GetSingle() > 0)
            return ("hold" + "|" + "1.4" + "|" + Loc.Get("StoryRules.739"));
        if (current >= Predictions.Length)
            return ("finished" + "|" + "4.2" + "|" + Loc.Get("StoryRules.740") + "|" + "3");
        if (current < 0) return "";
        int next = InventoryRules.NextProphecy(current);
        float delay = Math.Max(.2f, r.GetProperty("delay").GetSingle());
        string command = FormattableString.Invariant($"advance|{next}|{delay:R}|g_prophecy_{next}|{Loc.Get(Predictions[current])}|5|3.4");
        return next < Predictions.Length ? command :
            command + ("|" + "3" + "|" + "0.5" + "|" + "g_prophecy_done" + "|" + "3.2" + "|" + Loc.Get("StoryRules.741") + "|" + Loc.Get("StoryRules.742") + "|" + "5.4");
    }
}

using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ArrivalRules
{
    internal static string Evaluate(JsonElement r)
    {
        int Int(string key) => r.GetProperty(key).GetInt32();
        bool Flag(string key) => r.GetProperty(key).GetBoolean();
        // Missing adventure state uses -1 for stage values.
        int phase = Int("phase"), lake = Int("lake");
        return Int("region") switch
        {
            2 when !Flag("heated") && !Flag("shade") => ("heat" + "|" + $"{(phase == 0 ? 1 : phase)}" + "|" + "5.2" + "|" + Loc.Get("ArrivalRules.287")),
            3 when phase >= 5 && Flag("carrying") && Flag("rift") && lake == 0 => ("notify" + "|" + "0" + "|" + "4.2" + "|" + Loc.Get("ArrivalRules.288")),
            3 => ("notify" + "|" + "0" + "|" + "3.8" + "|" + Loc.Get("ArrivalRules.289")),
            4 when lake is >= 0 and < 3 => ("notify" + "|" + "0" + "|" + "4.6" + "|" + Loc.Get("ArrivalRules.290")),
            4 => ("notify" + "|" + "0" + "|" + "4.0" + "|" + Loc.Get("ArrivalRules.291")),
            5 when phase >= 0 && !Flag("passed") => ("notify" + "|" + "0" + "|" + "5.0" + "|" + Loc.Get("ArrivalRules.292")),
            5 => ("notify" + "|" + "0" + "|" + "3.6" + "|" + Loc.Get("ArrivalRules.293")),
            6 when Int("gate") == 0 => ("notify" + "|" + "0" + "|" + "4.8" + "|" + Loc.Get("ArrivalRules.294")),
            6 when Int("gate") == 1 => ("notify" + "|" + "0" + "|" + "4.2" + "|" + Loc.Get("ArrivalRules.295")),
            6 when Int("prophecy") == 0 => ("notify" + "|" + "0" + "|" + "4.2" + "|" + Loc.Get("ArrivalRules.296")),
            7 when Flag("complete") && !Flag("revived") => ("notify" + "|" + "0" + "|" + "4.6" + "|" + Loc.Get("ArrivalRules.297")),
            7 when Flag("celebrated") && !Flag("ending") => ("notify" + "|" + "0" + "|" + "4.4" + "|" + Loc.Get("ArrivalRules.298")),
            _ => "none"
        };
    }
}

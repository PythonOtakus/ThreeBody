using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class DisplayRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool Flag(string key) => r.GetProperty(key).GetBoolean();
        float Value(string key) => r.GetProperty(key).GetSingle();
        int sky = r.GetProperty("sky").GetInt32();
        bool rescue = Value("rescue") > 0, hot = Value("heat") > 65, cold = Value("warmth") < 25;
        (string tone, string status) = (rescue, hot, sky) switch
        {
            (true, _, _) => ("danger",Loc.Get("DisplayRules.372")),
            (_, true, _) => ("danger",Loc.Get("DisplayRules.373")),
            (_, _, 2) when Flag("shade") => ("cool",Loc.Get("DisplayRules.374")),
            _ when Flag("covered") => ("warn",Loc.Get("DisplayRules.375")),
            (_, _, 2) => ("warn",Loc.Get("DisplayRules.376")),
            (_, _, 1) => ("cool",Loc.Get("DisplayRules.377")),
            (_, _, 3) => ("cool",Loc.Get("DisplayRules.378")),
            _ => ("gold",Loc.Get("DisplayRules.379"))
        };

        bool grounded = !Flag("flying");
        double dx = r.GetProperty("x").GetDouble()-510, dy = r.GetProperty("y").GetDouble()+148;
        bool pendulum = grounded && (Value("region") == 5 || dx*dx+dy*dy < 105*105);
        bool camp = grounded && (Value("fireDistance2") < 65*65 || Flag("near"));
        bool danger = Value("danger") > .55f;
        bool need = Value("wood") < Value("required");
        bool best = Flag("back") && Flag("crouched") && Flag("leeward");
        string next = !Flag("back") ? Loc.Get("DisplayRules.380") :
            !Flag("crouched") ? Loc.Get("DisplayRules.381") :
            !Flag("leeward") ? Loc.Get("DisplayRules.382") : Loc.Get("DisplayRules.383");
        string fire = need ? Loc.Get("DisplayRules.384") :
            Flag("lock") ? Loc.Get("DisplayRules.385") : Loc.Get("DisplayRules.386");
        string tip = need ? Loc.Get("DisplayRules.387") :
            Loc.Get("DisplayRules.388");
        string swing = danger ? Loc.Get("DisplayRules.389") : Loc.Get("DisplayRules.390");
        int flags = (pendulum ? 1 : 0) | (camp ? 2 : 0) | (rescue ? 4 : 0) |
            (cold ? 8 : 0) | (hot ? 16 : 0) | (Value("thaw") >= .5f ? 32 : 0) |
            (danger ? 64 : 0) | (need ? 128 : 0) | (best ? 256 : 0);
        return string.Join("|",flags,tone,status,fire,next,tip,swing);
    }
}

using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RescueRules
{
    internal static string Evaluate(JsonElement r)
    {
        float warmth = r.GetProperty("warmth").GetSingle();
        float remaining = r.GetProperty("remaining").GetSingle();
        float heat = r.GetProperty("heat").GetSingle();
        bool expired=Advance(ref warmth,ref heat,ref remaining,r.GetProperty("dt").GetSingle(),r.GetProperty("rate").GetSingle());
        return FormattableString.Invariant($"{warmth:R}|{heat:R}|{remaining:R}|{(expired?1:0)}");
    }

    internal static bool Advance(ref float warmth,ref float heat,ref float remaining,float dt,float rate)
    {
        warmth = Math.Clamp(warmth + rate*dt,0f,100f);
        if (warmth > 0.01f) remaining = 0;
        else
        {
            remaining = (remaining <= 0 ? 6f : remaining) - dt;
            if (remaining <= 0)
            {
                remaining = 0;
                warmth = 45;
                heat = Math.Max(0,heat - 30);
                return true;
            }
        }
        return false;
    }
}

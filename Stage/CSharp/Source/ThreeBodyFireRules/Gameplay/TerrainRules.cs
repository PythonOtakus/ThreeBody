using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class TerrainRules
{
    internal static string Evaluate(JsonElement r)
    {
        float F(string key) => r.GetProperty(key).GetSingle();
        if (r.GetProperty("mode").GetString() == "rescue")
        {
            if (r.GetProperty("valid").GetBoolean() && r.GetProperty("safe").GetBoolean())
                return "checkpoint";
            return F("a") <= F("b") ? "first" : "second";
        }
        float y = F("y"), x = F("x"), z = F("z");
        if ((F("hotQ") < 1.32f && y < F("hotY") - .30f) ||
            (F("soakQ") < 1.32f && y < F("soakY") - .30f)) return "deep";
        return x >= F("origin") + 12 && x <= 756 && z is >= -378 and <= 378 && F("slope") <= 1.36f
            ? "walk" : "blocked";
    }
}

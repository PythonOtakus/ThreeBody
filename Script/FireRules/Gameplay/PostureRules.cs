using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class PostureRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.GetProperty("flying").GetBoolean()) return "0|0";
        bool crouched = r.GetProperty("crouched").GetBoolean();
        // Stand, crouch, enter spectator flight, launch. Second value is impulse Z.
        return r.GetProperty("mode").GetString() switch {
            "crouch" => crouched ? "1|0" : "2|0",
            "flight" => crouched ? "5|0" : "4|0",
            "impact" => crouched ? "9|330" : "8|330",
            _ => "0|0"
        };
    }
}

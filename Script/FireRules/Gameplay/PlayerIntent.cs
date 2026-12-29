using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

public static class PlayerIntent
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = r.GetProperty("mode").GetString() ?? string.Empty;

        switch (mode)
        {
            case "zoom":
            {
                float current = r.GetProperty("current").GetSingle();
                float steps = r.GetProperty("steps").GetSingle();
                float min = r.GetProperty("min").GetSingle();
                float max = r.GetProperty("max").GetSingle();
                bool flying = r.GetProperty("flying").GetBoolean();

                if (flying)
                {
                    return current.ToString("R", CultureInfo.InvariantCulture);
                }

                float value = Math.Clamp(current - steps * 125f, min, max);
                return value.ToString("R", CultureInfo.InvariantCulture);
            }

            case "move":
            {
                bool flying = r.GetProperty("flying").GetBoolean();
                bool controller = r.GetProperty("controller").GetBoolean();
                float value = r.GetProperty("value").GetSingle();

                return Move(flying,controller,value);
            }

            case "exit":
            {
                bool walkable = r.GetProperty("walkable").GetBoolean();
                bool safe = r.GetProperty("safe").GetBoolean();

                return !walkable && safe ? "safe" : "local";
            }

            default:
                throw new ArgumentException($"Unknown mode: {mode}", nameof(r));
        }
    }

    internal static string Move(bool flying,bool controlled,float value) =>
        flying ? "free" : controlled && MathF.Abs(value)>.001f ? "walk" : "none";

    public static (double X,double Y) Direction(double yaw,bool right)
    {
        double angle=(yaw+(right?90:0))*Math.PI/180;
        return (Math.Cos(angle),Math.Sin(angle));
    }
}

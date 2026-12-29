using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class PoseRules
{
    private static float Smooth(float x)
    {
        x = Math.Clamp(x,0,1);
        return x*x*(3-2*x);
    }

    internal static float Damp(float value, float target, float dt, float rate) =>
        value + (target - value) * (1f - MathF.Exp(-MathF.Max(0f, rate) * MathF.Max(0f, dt)));

    private static (float Brow, float Squint, float Mouth, float Blink) Expression(
        bool active, float time, float seed, float gain, float brow, float squint, float mouth,
        float interval, float seconds)
    {
        gain = active ? gain : 1f;
        float local = MathF.Max(0f, time + seed) % MathF.Max(1f, interval);
        float blink = local < seconds
            ? Math.Clamp(MathF.Sin(MathF.PI * local / MathF.Max(.02f, seconds)), 0f, 1f) : 0f;
        return (Math.Clamp(brow * gain, 0f, .6f), Math.Clamp(squint * gain, 0f, .45f),
                Math.Clamp(mouth * gain, 0f, .5f), blink);
    }

    internal static string Evaluate(JsonElement r)
    {
        float F(string name) => r.GetProperty(name).GetSingle();
        string air = AirRules.Evaluate(r);
        string gesture = GestureRules.Evaluate(r);
        bool extended = r.TryGetProperty("expr", out var expr);
        float speed = extended ? Damp(F("speed"), F("rawSpeed"), F("dt"), F("speedRate")) : F("speed");
        float active = Smooth(speed/Math.Max(1,F("idle")));
        float jog = Smooth((speed-F("lo"))/Math.Max(1,F("hi")-F("lo")));
        float walk = (1-jog)*active;
        string key = air[0] switch {
            '1' => "jump", '2' => "fall", '3' => "land",
            _ => jog > .5f ? "jog" : walk > .25f ? "walk" : "idle"
        };
        float rate = key switch {
            "jog" => Math.Clamp(speed/Math.Max(1,F("jogSpeed")), F("jogMin"), F("jogMax")),
            "walk" => Math.Clamp(speed/Math.Max(1,F("walkSpeed")), F("walkMin"), F("walkMax")),
            _ => 1f
        };
        string pose = FormattableString.Invariant($"{air}|{gesture}|{key}|{rate:R}|{1-active:R}|{walk:R}|{jog:R}");
        if (!extended) return pose;
        float crouch = Damp(F("crouchAlpha"), r.GetProperty("crouched").GetBoolean() ? 1f : 0f, F("dt"), F("crouchRate"));
        float X(int i) => expr[i].GetSingle();
        var face = Expression(!gesture.StartsWith("0|", StringComparison.Ordinal), X(0), X(1), X(2), X(3), X(4), X(5), X(6), X(7));
        return pose + FormattableString.Invariant($"|{speed:R}|{crouch:R}|{face.Brow:R}|{face.Squint:R}|{face.Mouth:R}|{face.Blink:R}");
    }
}

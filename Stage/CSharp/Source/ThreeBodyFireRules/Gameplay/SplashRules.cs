using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class SplashRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool swim = r.GetProperty("swim").GetBoolean();
        bool wet = r.GetProperty("wet").GetBoolean();
        bool wasSwim = r.GetProperty("wasSwim").GetBoolean();
        float speed = r.GetProperty("speed").GetSingle();
        float impact = r.GetProperty("impact").GetSingle();
        float dist = r.GetProperty("dist").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();

        float entry = wet
            ? 0f
            : impact > 140f
                ? Math.Clamp(impact / 590f, 0.52f, 1f)
                : 0.13f;

        bool reset = !wet || swim != wasSwim || dist > 320f;

        float wake = 0f;
        if (!reset && swim && speed > 35f && dist > 43f)
        {
            float t = Math.Clamp((speed - 228f) / (355f - 228f), 0f, 1f);
            float smooth = t * t * (3f - 2f * t);
            wake = 0.13f + 0.08f * smooth;
        }

        JsonElement limbs = r.GetProperty("limbs");
        StepLimb(limbs[0], reset, swim, speed, dt, out float power0, out float cool0);
        StepLimb(limbs[1], reset, swim, speed, dt, out float power1, out float cool1);

        return (reset ? "1" : "0")
            + "|" + Format(entry)
            + "|" + Format(wake)
            + "|" + Format(power0)
            + "|" + Format(cool0)
            + "|" + Format(power1)
            + "|" + Format(cool1);
    }

    private static void StepLimb(
        JsonElement limb,
        bool reset,
        bool swim,
        float speed,
        float dt,
        out float power,
        out float cool)
    {
        float dx = limb[0].GetSingle();
        float dz = limb[1].GetSingle();
        float z = limb[2].GetSingle();
        cool = limb[3].GetSingle() - dt;
        power = 0f;

        if (reset || cool > 0f || dt <= 0f || z > 5f)
        {
            return;
        }

        float pull = -dx / dt;

        if (swim)
        {
            if (pull > 25f && z > -52f)
            {
                power = Math.Clamp(pull / 510f, 0.09f, 0.31f);
                cool = 0.29f;
            }

            return;
        }

        if (speed > 22f && (dz < -dt * 18f || pull > speed * 0.65f))
        {
            power = Math.Clamp(speed / 1100f, 0.15f, 0.46f);
            cool = 0.31f;
        }
    }

    private static string Format(float value)
    {
        return value.ToString("R", CultureInfo.InvariantCulture);
    }
}

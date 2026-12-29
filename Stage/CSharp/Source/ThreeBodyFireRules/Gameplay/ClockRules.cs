using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ClockRules
{
    internal static string Evaluate(JsonElement r)
    {
        RunStateSession? state = RunState.Find(r);
        float cooldown = state != null ? state.PendulumHitCooldown : r.GetProperty("cooldown").GetSingle();
        float window = state != null ? state.PendulumStreakTimer : r.GetProperty("window").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        int streak = state != null ? state.PendulumHitStreak : r.GetProperty("streak").GetInt32();

        if (cooldown > 0f)
        {
            cooldown -= dt;
        }

        if (window > 0f)
        {
            window -= dt;
            if (window <= 0f)
            {
                streak = 0;
            }
        }

        if (state != null)
        {
            state.PendulumHitCooldown = Math.Max(0f, cooldown);
            state.PendulumStreakTimer = Math.Max(0f, window);
            state.PendulumHitStreak = streak;
            cooldown = state.PendulumHitCooldown;
            window = state.PendulumStreakTimer;
        }

        return cooldown.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
            + "|"
            + window.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
            + "|"
            + streak.ToString(System.Globalization.CultureInfo.InvariantCulture);
    }
}

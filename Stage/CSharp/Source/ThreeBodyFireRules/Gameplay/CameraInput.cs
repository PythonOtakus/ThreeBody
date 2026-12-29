using System;

namespace ThreeBody.GameplayRules;

public static class CameraInput
{
    public static (bool Apply, double Pitch, double Yaw) Look(bool vertical, bool map, float value, double pitch, double yaw)
    {
        if (map || !float.IsFinite(value) || Math.Abs(value) < 0.0001f)
        {
            return (false, pitch, yaw);
        }

        if (vertical)
        {
            pitch = Math.Clamp((float)pitch + value * 1.45f, -35f, 72f);
        }
        else
        {
            yaw += value * 1.65f;
        }

        return (true, pitch, yaw);
    }

    public static float Axis(bool map, float value)
    {
        return map ? 0f : value;
    }
}

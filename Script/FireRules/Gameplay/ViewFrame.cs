using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ViewFrame
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = r.GetProperty("mode").GetString() ?? string.Empty;

        switch (mode)
        {
            case "walk":
            {
                double speed = r.GetProperty("speed").GetDouble();
                double fov = r.GetProperty("fov").GetDouble();
                double arm = r.GetProperty("arm").GetDouble();
                double zoom = r.GetProperty("zoom").GetDouble();
                double dt = r.GetProperty("dt").GetDouble();

                double targetFov = 55.0 + 3.4 * Math.Clamp((speed - 4.35) / 3.75, 0.0, 1.0);
                double fovAlpha = Math.Clamp(dt * 6.0, 0.0, 1.0);
                double armAlpha = Math.Clamp(dt * 10.0, 0.0, 1.0);

                fov += (targetFov - fov) * fovAlpha;
                arm += (zoom - arm) * armAlpha;

                return fov.ToString("R", CultureInfo.InvariantCulture) + "|" + arm.ToString("R", CultureInfo.InvariantCulture);
            }

            case "fly":
            {
                double x = r.GetProperty("x").GetDouble();
                double y = r.GetProperty("y").GetDouble();
                double z = r.GetProperty("z").GetDouble();
                double dx = r.GetProperty("dx").GetDouble();
                double dy = r.GetProperty("dy").GetDouble();
                double dz = r.GetProperty("dz").GetDouble();
                double speed = r.GetProperty("speed").GetDouble();
                double dt = r.GetProperty("dt").GetDouble();

                if (Math.Abs(dx) <= 1e-4 && Math.Abs(dy) <= 1e-4 && Math.Abs(dz) <= 1e-4)
                {
                    return "0|0|0|0";
                }

                double length = Math.Sqrt(dx * dx + dy * dy + dz * dz);
                if (length > 1.0)
                {
                    dx /= length;
                    dy /= length;
                    dz /= length;
                }

                double distance = speed * dt;
                x = Math.Clamp(x + dx * distance, -160000.0, 160000.0);
                y = Math.Clamp(y + dy * distance, -100000.0, 100000.0);
                z = Math.Min(z + dz * distance, 260000.0);

                return "1|" + x.ToString("R", CultureInfo.InvariantCulture) + "|" + y.ToString("R", CultureInfo.InvariantCulture) + "|" + z.ToString("R", CultureInfo.InvariantCulture);
            }

            case "floor":
            {
                double z = r.GetProperty("z").GetDouble();
                double ground = r.GetProperty("ground").GetDouble();

                double result = Math.Min(Math.Max(z, ground + 120.0), 260000.0);
                return result.ToString("R", CultureInfo.InvariantCulture);
            }

            default:
                throw new ArgumentException("Unsupported mode.", nameof(r));
        }
    }
}

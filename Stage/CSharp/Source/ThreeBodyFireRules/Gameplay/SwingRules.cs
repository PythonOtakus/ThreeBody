using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class SwingRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object)
        {
            return string.Empty;
        }

        if (!r.TryGetProperty("mode", out JsonElement modeElement) ||
            modeElement.ValueKind != JsonValueKind.String)
        {
            return string.Empty;
        }

        string? mode = modeElement.GetString();

        if (mode == "cross")
        {
            double x, y;
            if (r.TryGetProperty("heroX", out JsonElement heroX))
            {
                double dx = heroX.GetDouble() - r.GetProperty("pendulumX").GetDouble();
                double dz = r.GetProperty("heroZ").GetDouble() - r.GetProperty("pendulumZ").GetDouble();
                double nx = r.GetProperty("normalX").GetDouble(), nz = r.GetProperty("normalZ").GetDouble();
                double length = Math.Sqrt(nx * nx + nz * nz);
                if (length <= 1e-8) { nx = 0; nz = 0; } else { nx /= length; nz /= length; }
                x = dx * nx + dz * nz;
                y = -dx * nz + dz * nx;
            }
            else
            {
                x = r.GetProperty("x").GetDouble();
                y = r.GetProperty("y").GetDouble();
            }
            double width = r.GetProperty("width").GetDouble();
            double range = r.GetProperty("range").GetDouble();
            int prev = r.GetProperty("prev").GetInt32();
            bool hit = r.GetProperty("hit").GetBoolean();

            (int side, int done) = CrossLocal(x, y, width, range, prev, hit);
            return side.ToString(CultureInfo.InvariantCulture) + "|" +
                   done.ToString(CultureInfo.InvariantCulture);
        }

        if (mode is "clock" or "frame")
        {
            float time = r.GetProperty("time").GetSingle();
            float omega = r.GetProperty("omega").GetSingle();
            float amplitude = r.GetProperty("amplitude").GetSingle();
            if (!float.IsFinite(time) || !float.IsFinite(omega) || !float.IsFinite(amplitude) || omega <= 0 || amplitude <= 0)
                return string.Empty;
            float angle = mode == "frame" ? MathF.Sin(time * omega) * amplitude : r.GetProperty("angle").GetSingle();

            const float Pi = MathF.PI;
            const float TwoPi = 2f * MathF.PI;

            float raw = time * omega;
            float phase = NormalizeModulo(raw, TwoPi) / TwoPi;
            float danger = 1f - Math.Clamp(MathF.Abs(angle) / (amplitude * 0.6f), 0f, 1f);
            float seconds = (Pi - NormalizeModulo(raw, Pi)) / omega;

            return phase.ToString("R", CultureInfo.InvariantCulture) + "|" +
                   danger.ToString("R", CultureInfo.InvariantCulture) + "|" +
                   seconds.ToString("R", CultureInfo.InvariantCulture) +
                   (mode == "frame" ? "|" + angle.ToString("R", CultureInfo.InvariantCulture) : "");
        }

        return string.Empty;
    }

    internal static (int side, int done) Cross(double heroX, double heroZ, double pendulumX, double pendulumZ,
        double normalX, double normalZ, double width, double range, int prev, bool hit)
    {
        double dx = heroX - pendulumX;
        double dz = heroZ - pendulumZ;
        double nx = normalX, nz = normalZ;
        double length = Math.Sqrt(nx * nx + nz * nz);
        if (length <= 1e-8) { nx = 0; nz = 0; } else { nx /= length; nz /= length; }
        double x = dx * nx + dz * nz;
        double y = -dx * nz + dz * nx;
        return CrossLocal(x, y, width, range, prev, hit);
    }

    internal static (int side, int done) CrossLocal(double x, double y, double width, double range,
        int prev, bool hit)
    {
        int side = Math.Abs(y) <= width && Math.Abs(x) <= range
            ? (x >= 0d ? 1 : -1)
            : 0;
        int done = side != 0 && prev != 0 && (side > 0) != (prev > 0) && !hit
            ? 1
            : 0;
        return (side, done);
    }

    private static float NormalizeModulo(float value, float period)
    {
        float result = value % period;
        if (result < 0f)
        {
            result += period;
            if (result >= period)
            {
                result = 0f;
            }
        }
        else if (result == 0f)
        {
            result = 0f;
        }

        return result;
    }
}

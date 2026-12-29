using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class SpawnRules
{
    internal static string Evaluate(JsonElement r)
    {
        string mode = r.GetProperty("mode").GetString() ?? string.Empty;
        return mode switch { "yaw" => EvaluateYaw(r), "place" => EvaluatePlace(r), _ => "" };
    }

    private static string EvaluateYaw(JsonElement r)
    {
        double x = r.GetProperty("x").GetDouble();
        double z = r.GetProperty("z").GetDouble();
        double dx;
        double dz;

        int region = r.GetProperty("region").GetInt32();
        int phase = r.GetProperty("phase").GetInt32();
        bool passed = r.GetProperty("passed").GetBoolean();

        if (region == 2 && !passed && phase >= 0)
        {
            bool useNew = phase == 3;
            double targetX = r.GetProperty(useNew ? "newX" : "oldX").GetDouble();
            double targetZ = r.GetProperty(useNew ? "newZ" : "oldZ").GetDouble();
            dx = targetX - x;
            dz = targetZ - z;
        }
        else if (!TryGetPathDirection(r.GetProperty("points"), x, z, out dx, out dz))
        {
            dx = 1.0;
            dz = -0.4;
        }

        if (Math.Abs(dx) + Math.Abs(dz) < 0.001)
        {
            dx = 1.0;
            dz = -0.4;
        }

        double angle = Math.Atan2(dz, dx) * 180.0 / Math.PI;
        return angle.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
    }

    private static bool TryGetPathDirection(JsonElement points, double x, double z, out double dx, out double dz)
    {
        dx = 0.0;
        dz = 0.0;

        if (points.ValueKind != JsonValueKind.Array)
        {
            return false;
        }

        int pointCount = points.GetArrayLength() / 2;
        if (pointCount < 2)
        {
            return false;
        }

        int nearest = 0;
        double nearestDistance = double.PositiveInfinity;

        for (int i = 0; i < pointCount; i++)
        {
            double px = points[i * 2].GetDouble();
            double pz = points[i * 2 + 1].GetDouble();
            double ox = px - x;
            double oz = pz - z;
            double distance = ox * ox + oz * oz;

            if (distance < nearestDistance)
            {
                nearestDistance = distance;
                nearest = i;
            }
        }

        int fromIndex;
        int toIndex;

        if (nearest == pointCount - 1)
        {
            fromIndex = nearest - 1;
            toIndex = nearest;
        }
        else
        {
            fromIndex = nearest;
            toIndex = nearest + 1;
        }

        double fromX = points[fromIndex * 2].GetDouble();
        double fromZ = points[fromIndex * 2 + 1].GetDouble();
        double toX = points[toIndex * 2].GetDouble();
        double toZ = points[toIndex * 2 + 1].GetDouble();

        dx = toX - fromX;
        dz = toZ - fromZ;
        return true;
    }

    private static string EvaluatePlace(JsonElement r)
    {
        bool following = r.GetProperty("following").GetBoolean();
        if (!following)
        {
            return "0|0|0|0|0|0|0|0";
        }

        bool shelf = r.GetProperty("shelf").GetBoolean();
        bool atH = r.GetProperty("atH").GetBoolean();
        int placement = shelf ? 2 : atH ? 0 : 1;

        return "1|440|120|"
            + placement.ToString(System.Globalization.CultureInfo.InvariantCulture)
            + "|640|-120|155|0.45";
    }
}

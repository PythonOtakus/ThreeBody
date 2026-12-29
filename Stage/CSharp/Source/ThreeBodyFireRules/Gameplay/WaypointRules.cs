using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class WaypointRules
{
    internal static string Evaluate(JsonElement r)
    {
        int current = r.GetProperty("current").GetInt32();
        int visited = r.GetProperty("visited").GetInt32();
        bool ordered = r.GetProperty("ordered").GetBoolean();
        float x = r.GetProperty("x").GetSingle();
        float z = r.GetProperty("z").GetSingle();
        JsonElement points = r.GetProperty("points");

        int count = points.GetArrayLength() / 2;
        if (count <= 0)
        {
            return "-1";
        }

        if (current >= 0 || ordered)
        {
            long startValue = (long)current + 1;
            int start = (int)(startValue % count);
            if (start < 0)
            {
                start += count;
            }

            for (int offset = 0; offset < count; offset++)
            {
                int index = (start + offset) % count;
                if (!IsVisited(visited, index))
                {
                    return index.ToString(System.Globalization.CultureInfo.InvariantCulture);
                }
            }

            return "-1";
        }

        int bestIndex = -1;
        double bestDistance = double.PositiveInfinity;

        for (int index = 0; index < count; index++)
        {
            if (IsVisited(visited, index))
            {
                continue;
            }

            double px = points[index * 2].GetSingle();
            double pz = points[index * 2 + 1].GetSingle();
            double dx = px - x;
            double dz = pz - z;
            double distance = dx * dx + dz * dz;

            if (bestIndex < 0 || distance < bestDistance)
            {
                bestIndex = index;
                bestDistance = distance;
            }
        }

        return bestIndex >= 0
            ? bestIndex.ToString(System.Globalization.CultureInfo.InvariantCulture)
            : "-1";
    }

    private static bool IsVisited(int visited, int index)
    {
        if ((uint)index >= 32u)
        {
            return false;
        }

        int mask = unchecked((int)(1u << index));
        return (visited & mask) != 0;
    }
}

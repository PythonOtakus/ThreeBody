using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class RegionRules
{
    internal static string Evaluate(JsonElement r)
    {
        float x = r.GetProperty("x").GetSingle(), z = r.GetProperty("z").GetSingle();
        bool nearest = r.GetProperty("nearest").GetBoolean();
        int visited = r.GetProperty("visited").GetInt32();
        var points = r.GetProperty("points");
        if (points.GetArrayLength() % 3 != 0 || points.GetArrayLength() > 96)
            throw new FormatException("Invalid region table");
        int bestIndex = -1;
        float best = float.PositiveInfinity;
        var items = points.EnumerateArray();
        for (int index=0; items.MoveNext(); index++)
        {
            float dx = x - items.Current.GetSingle();
            items.MoveNext();
            float dz = z - items.Current.GetSingle();
            items.MoveNext();
            float radius = items.Current.GetSingle();
            float distance = dx*dx + dz*dz;
            if (!nearest) distance = MathF.Sqrt(distance);
            if ((nearest || distance <= radius) && distance < best)
            {
                best = distance;
                bestIndex = index;
            }
        }

        if (bestIndex < 0)
        {
            return FormattableString.Invariant($"-1|{visited}|0");
        }

        if (nearest)
        {
            return FormattableString.Invariant($"{bestIndex}|{visited}|0");
        }

        int newVisited = visited;
        int first = 0;

        if (bestIndex < 32)
        {
            int bit = 1 << bestIndex;
            if ((visited & bit) == 0)
            {
                newVisited = visited | bit;
                first = 1;
            }
        }

        return FormattableString.Invariant($"{bestIndex}|{newVisited}|{first}");
    }
}

namespace ThreeBody.GameplayRules;

public static class InventoryRules
{
    public static int UseRation(int count, float warmth, out float nextWarmth)
    {
        if (count <= 0)
        {
            nextWarmth = warmth;
            return 0;
        }

        if (warmth >= 99.5f)
        {
            nextWarmth = warmth;
            return 1;
        }

        float increased = warmth + 45f;
        nextWarmth = increased > 100f ? 100f : increased;
        return 2;
    }

    public static int NextProphecy(int stage)
    {
        if (stage >= 6)
        {
            return 6;
        }

        if (stage < -1)
        {
            return 0;
        }

        return stage + 1;
    }

    public static int NextSky(int current)
    {
        int normalized = current % 4;
        if (normalized < 0)
        {
            normalized += 4;
        }

        return (normalized + 1) % 4;
    }
}

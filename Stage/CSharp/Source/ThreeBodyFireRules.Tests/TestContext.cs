namespace ThreeBody.FireRules.Tests;

internal sealed class TestContext
{
    public int Passed { get; private set; }
    public int Failed { get; private set; }
    public List<string> Failures { get; } = new();

    public void Check(string name, bool condition, string detail = "")
    {
        if (condition)
        {
            Passed++;
        }
        else
        {
            Failed++;
            string text = string.IsNullOrEmpty(detail) ? name : $"{name} :: {detail}";
            Failures.Add(text);
        }

        Console.WriteLine($"[{(condition ? "PASS" : "FAIL")}] {name}{(string.IsNullOrEmpty(detail) ? string.Empty : " :: " + detail)}");
    }

    public static bool Nearly(float a, float b, float tolerance)
    {
        return MathF.Abs(a - b) <= tolerance;
    }
}

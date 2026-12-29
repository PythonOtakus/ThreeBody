using System.Text;
using ThreeBody.FireRules;
using ThreeBody.FireRules.Tests;

Console.OutputEncoding = new UTF8Encoding(false);

TestContext context = new();
Console.WriteLine("== ThreeBodyFireRules equivalence tests (mirror of C++ RunFireLogicSelfTests) ==");
FireRulesEquivalenceTests.Run(context);
Console.WriteLine("== ThreeBodyFireRules JSON protocol tests ==");
ProtocolTests.Run(context);
Console.WriteLine("== ThreeBodyFireRules adventure config tests ==");
AdventureConfigTests.Run(context);
if (args is ["--native-root", var root])
    NativeBoundaryTests.Run(context, Path.GetFullPath(root));

int total = context.Passed + context.Failed;
Console.WriteLine($"TOTAL={total} PASSED={context.Passed} FAILED={context.Failed}");
if (context.Failed > 0)
{
    Console.WriteLine("Failures:");
    foreach (string failure in context.Failures)
    {
        Console.WriteLine("  - " + failure);
    }
}

Console.WriteLine($"RESULT={(context.Failed == 0 ? "PASS" : "FAIL")}");
return context.Failed == 0 ? 0 : 1;

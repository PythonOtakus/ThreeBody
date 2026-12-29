using System.Text.Json;

namespace ThreeBody.FireRules.Tests;

internal static class RecoveryFlowTests
{
    public static void Run(TestContext t)
    {
        const string op = "gameplay", rule = "flow";
        const int protocol = 1;
        static string Send(object input)
        {
            using var reply = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(input)));
            return reply.RootElement.GetProperty("result").GetString()!;
        }
        static JsonElement Fields(string plan)
        {
            string line = plan.Split('\n').Single(l => l.StartsWith("fields|", StringComparison.Ordinal));
            return JsonSerializer.Deserialize<JsonElement>(line[7..]);
        }
        string Heat(bool checkpoint = false, bool challenge = false, int rockFails = 0,
            int lake = 0, int lakeFails = 0, float heat = 100, int phase = 0, bool shade = false) =>
            Send(new { op, protocol, rule, mode = "HeatRecovery", adventure = true, covered = true,
                checkpoint, checkpointCovered = false, challenge, rockFails, lake, lakeFails,
                warmth = 30, hold = 2, duration = 2, delta = 0, heat, rate = 1, scale = 1,
                hot = true, shade, passed = false, phase });

        var rock = Heat(challenge:true);
        t.Check("heat rock resets cover and progress", !Fields(rock).GetProperty("bHeadCovered").GetBoolean()
            && Fields(rock).GetProperty("CShadeFails").GetInt32() == 1
            && rock.EndsWith("vitals|wake|62\nev|heatReset\nsethead|0\npreShadeSpawn|2\nev|cue.rockFail"));
        t.Check("heat rock assisted preserves hot sky", Heat(true,true,1).EndsWith("tp|checkpointPose\nev|cue.rockAssist"));
        t.Check("heat rock saturates failures", Fields(Heat(true,true,100)).GetProperty("CShadeFails").GetInt32()==100);
        t.Check("heat shelf restores checkpoint", Heat(true,lake:1,lakeFails:1).EndsWith("ev|cue.shelfAssist\ntp|checkpoint"));
        t.Check("heat shelf no checkpoint", Heat(lake:2).EndsWith("ev|cue.shelfFail\nshelfSpawn|180"));
        var teleport = Send(new { op, protocol, rule, mode = "TeleportReset", adventure = true });
        t.Check("teleport reset owned by managed flow",
            Fields(teleport).GetProperty("bObserving").GetBoolean() == false
            && Fields(teleport).GetProperty("gate0Prev").GetInt32() == 0
            && Fields(teleport).GetProperty("CurrentIceZone").GetInt32() == -1
            && teleport.EndsWith("ev|teleport"));
        Send(new { op, protocol, rule = "runState", session = "carry-state", mode = "init",
            fields = new { bScrollWithPlayer = true, bScrollStored = false } });
        string carryOn = Send(new { op, protocol, rule, mode = "CarryVisual", stateSession = "carry-state" });
        Send(new { op, protocol, rule = "runState", session = "carry-state", mode = "apply",
            fields = new { bScrollStored = true } });
        string carryOff = Send(new { op, protocol, rule, mode = "CarryVisual", stateSession = "carry-state" });
        t.Check("carry visual derived from managed run state", carryOn == "1" && carryOff == "0");
        Send(new { op, protocol, rule = "closeSession", session = "carry-state" });
        t.Check("heat normal restores checkpoint", Heat(true).EndsWith("vitals|wake|45\ntp|checkpoint\nsethead|0\nev|cue.heatCheckpoint"));
        t.Check("heat normal no checkpoint", Heat().EndsWith("ev|cue.heatRegion\ntp|nearest"));
        t.Check("shade saves after exposure", Heat(challenge:true,heat:10,phase:3,shade:true)
            == "vitals|exposure|10\nsetn|ShadeHoldSeconds|2\nev|newShadow\nsetn|CNewShadeHold|2\nev|cue.newShadow\nsaveHere|2");
        string Freeze(bool checkpoint) => Send(new { op, protocol, rule, mode = "FreezeRecovery", effect = checkpoint ? "checkpoint" : "nearest", checkpoint });
        t.Check("freeze restore", Freeze(true).EndsWith("tp|checkpoint\nev|cue.freezeCheckpoint"));
        t.Check("freeze no checkpoint", Freeze(false).EndsWith("ev|cue.freezeRegion\ntp|nearest"));
        string Hit(int streak, bool safe, bool aid = false, int a = 10) =>
            Send(new { op, protocol, rule, mode = "rescue", adventure = true, streak, warmth = 20,
                heat = 60, fails = 0, aid, threshold = 1, valid = true, safe, a, b = 20 });
        var first = Hit(0, true);
        t.Check("impact first hit only", first.EndsWith("vitals|impact|8|60\nresetCrossing\nimpulse|880")
            && Fields(first).GetProperty("PendulumHitStreak").GetInt32() == 1);
        t.Check("impact restore checkpoint", Hit(1,true).EndsWith("ev|cue.pendulumAssist\ntp|checkpoint"));
        t.Check("impact fallback alcove one", Hit(1,false,true).EndsWith("ev|cue.pendulumFail\ntp|first"));
        t.Check("impact fallback alcove two", Hit(1,false,a:40).EndsWith("tp|second"));
    }
}

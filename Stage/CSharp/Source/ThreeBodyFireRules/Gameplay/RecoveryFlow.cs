using System;
using System.Globalization;
using System.Text;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// Native code supplies observations and resolves named scene anchors only.
// Batch related field writes into one guarded RunState transaction per change.
internal static partial class AdventureFlow
{
    private static void RecoveryPatch(StringBuilder sb, object fields) =>
        Add(sb, "fields|" + JsonSerializer.Serialize(fields));

    private static string HeatRecovery(JsonElement r)
    {
        var sb = new StringBuilder();
        string[] shade = ShadeRules.Evaluate(r).Split('|');
        bool adventure = r.GetProperty("adventure").GetBoolean();
        bool checkpoint = r.GetProperty("checkpoint").GetBoolean();
        bool covered = r.GetProperty("covered").GetBoolean();
        Add(sb, $"vitals|exposure|{shade[2]}");
        SetN(sb, "ShadeHoldSeconds", shade[1]);
        switch (shade[0])
        {
            case "sun" when adventure:
                Event(sb, "oldShadow");
                Event(sb, "cue.oldShadow");
                break;
            case "pass" when adventure:
                Event(sb, "newShadow");
                SetN(sb, "CNewShadeHold", shade[1]);
                Event(sb, "cue.newShadow");
                Add(sb, "saveHere|2");
                checkpoint = true;
                break;
            case "legacy":
                Event(sb, "legacyShadow");
                Event(sb, "cue.legacyShadow");
                break;
        }
        if (shade[3] != "1") return sb.ToString();

        string[] effect = RecoveryRules.Evaluate(Request(new
        {
            mode = "collapse", checkpoint,
            warmth = r.GetProperty("warmth").GetSingle(),
            challenge = adventure && r.GetProperty("challenge").GetBoolean(),
            lake = adventure ? r.GetProperty("lake").GetInt32() : -1,
            rockFails = r.GetProperty("rockFails").GetInt32(),
            lakeFails = r.GetProperty("lakeFails").GetInt32()
        })).Split('|');
        int failures = Math.Min(100, int.Parse(effect[2], CultureInfo.InvariantCulture));
        bool assist = effect[3] == "1";
        switch (effect[0])
        {
            case "rock":
                RecoveryPatch(sb, new { bObserving = false, CShadeFails = failures, COverheadTimer = 0,
                    bCOverheadAnnounced = false, CNewShadeHold = 0, bHeadCovered = false });
                Add(sb, $"vitals|wake|{effect[1]}");
                Event(sb, "heatReset");
                if (covered) Add(sb, "sethead|0");
                // Retain the challenge sky even when returning to a dusk checkpoint.
                Add(sb, checkpoint ? "tp|checkpointPose" : "preShadeSpawn|2");
                Event(sb, assist ? "cue.rockAssist" : "cue.rockFail");
                break;
            case "shelf":
                RecoveryPatch(sb, new { bObserving = false, LakeFails = failures, LakeSoakTimer = 0 });
                Add(sb, $"vitals|wake|{effect[1]}");
                Event(sb, assist ? "cue.shelfAssist" : "cue.shelfFail");
                Add(sb, checkpoint ? "tp|checkpoint" : "shelfSpawn|180");
                break;
            case "checkpoint":
                bool savedCover = r.GetProperty("checkpointCovered").GetBoolean();
                RecoveryPatch(sb, new { bObserving = false, bHeadCovered = savedCover });
                Add(sb, $"vitals|wake|{effect[1]}");
                Add(sb, "tp|checkpoint");
                if (covered != savedCover) Add(sb, savedCover ? "sethead|1" : "sethead|0");
                Event(sb, "cue.heatCheckpoint");
                break;
            case "nearest":
                SetB(sb, "bObserving", false);
                Add(sb, $"vitals|wake|{effect[1]}");
                Event(sb, "cue.heatRegion");
                Add(sb, "tp|nearest");
                break;
        }
        return sb.ToString();
    }

    private static string TeleportReset(JsonElement r)
    {
        bool adventure = r.GetProperty("adventure").GetBoolean();
        var sb = new StringBuilder();
        if (adventure)
        {
            RecoveryPatch(sb, new
            {
                TraverseKind = 0, TraverseTime = 0f, TraverseDuration = 0f,
                CurrentIceZone = -1, ThinIceTimer = 0f, PatrolLowTimer = 0f,
                gate0Prev = 0, gate1Prev = 0,
                bObserving = false, ObserveTimer = 0f,
                PendulumHitStreak = 0, PendulumStreakTimer = 0f
            });
        }
        else
        {
            RecoveryPatch(sb, new
            {
                bObserving = false, ObserveTimer = 0f,
                PendulumHitStreak = 0, PendulumStreakTimer = 0f
            });
        }
        Event(sb, "teleport");
        return sb.ToString();
    }

    private static string CarryVisual(JsonElement r)
    {
        RunStateSession? state = RunState.Find(r);
        if (state == null) return "";
        return state.bCarryingScroll || (state.bScrollWithPlayer && !state.bScrollStored) ? "1" : "0";
    }

    private static string FreezeRecovery(JsonElement r)
    {
        var sb = new StringBuilder();
        string effect = Str(r, "effect");
        if (effect is not ("checkpoint" or "nearest")) return "";
        SetB(sb, "bObserving", false);
        if (effect == "checkpoint" && r.GetProperty("checkpoint").GetBoolean())
        {
            Add(sb, "tp|checkpoint");
            Event(sb, "cue.freezeCheckpoint");
        }
        else
        {
            Event(sb, "cue.freezeRegion");
            Add(sb, "tp|nearest");
        }
        return sb.ToString();
    }

    private static string ImpactRecovery(JsonElement r)
    {
        var sb = new StringBuilder();
        string[] hit = ImpactRules.Evaluate(r).Split('|');
        bool adventure = r.GetProperty("adventure").GetBoolean();
        bool rescue = hit[5] == "1";
        float F(int index) => float.Parse(hit[index], CultureInfo.InvariantCulture);
        RecoveryPatch(sb, new
        {
            PendulumHitStreak = int.Parse(hit[0], CultureInfo.InvariantCulture),
            PendulumHitCooldown = F(6), PendulumStreakTimer = F(7),
            PendulumRecentHit = F(8),
            PendulumFails = Math.Min(100, int.Parse(hit[3], CultureInfo.InvariantCulture))
        });
        Add(sb, $"vitals|impact|{hit[1]}|{hit[2]}");
        if (adventure) Add(sb, "resetCrossing");
        Add(sb, $"impulse|{hit[9]}");
        if (!rescue) return sb.ToString();
        if (!adventure)
        {
            Event(sb, "cue.pendulumRespawn");
            Add(sb, "tp|nearest");
            return sb.ToString();
        }
        Event(sb, hit[4] == "1" ? "cue.pendulumAssist" : "cue.pendulumFail");
        Add(sb, "tp|" + TerrainRules.Evaluate(r));
        return sb.ToString();
    }
}

#nullable enable
using System;
using System.Collections.Generic;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// Game-thread lifetime. All values here are independent of UE object addresses.
internal sealed class RunSession
{
    private static readonly Dictionary<string,RunSession> Active = new(StringComparer.Ordinal);
    private string? journal, dialogue, checkpoint;
    private int? iceFails;
    private BoxSession? box;

    internal static BoxSession? Box(JsonElement r) =>
        r.TryGetProperty("session",out var id) && !string.IsNullOrEmpty(id.GetString()) ?
            Get(r).box ??= new BoxSession(r) : null;

    internal static string ReleaseBox(JsonElement r)
    {
        if (Get(r).box is {} current) current.Lock=0;
        return "ok";
    }
    private (float Warmth,float Heat,float Rescue)? vitals;
    private (float Warmth,float Heat)? pendingRecovery;

    internal static string Survival(JsonElement r)
    {
        var run=Get(r);
        float F(string name)=>r.GetProperty(name).GetSingle();
        var (warmth,heat,rescue)=run.vitals ?? (F("warmth"),F("heat"),F("remaining"));
        string effect="0";
        string? mode=r.GetProperty("mode").GetString();
        if (mode=="start") run.pendingRecovery=null;
        if (run.pendingRecovery is not null && mode is not ("confirmRecovery" or "recoveryTarget"))
            return FormattableString.Invariant($"0|{heat:R}|0|awaitRecovery");
        switch (mode)
        {
            case "start": warmth=F("a");heat=F("b");rescue=0;break;
            case "gmCold":
                warmth=rescue=0;
                RescueRules.Advance(ref warmth,ref heat,ref rescue,0,0);
                break;
            case "heal": warmth=100;heat=rescue=0;break;
            case "exposure": case "soak": heat=F("a");break;
            case "impact": warmth=F("a");heat=F("b");break;
            case "food": case "ice": case "wake": case "fire": case "aid": case "probe":
                warmth=F("a");break;
            case "cold":
                float oldHeat=heat;
                bool expired=RescueRules.Advance(ref warmth,ref heat,ref rescue,F("dt"),F("rate"));
                if (expired)
                {
                    run.pendingRecovery=(warmth,heat);
                    warmth=0; heat=oldHeat;
                    effect="awaitRecovery";
                }
                break;
            case "recoveryTarget":
                if (run.pendingRecovery is null) return "reject";
                effect=r.GetProperty("checkpoint").GetBoolean() ? "checkpoint" : "nearest";
                break;
            case "confirmRecovery":
                if (run.pendingRecovery is not {} pending) return "reject";
                warmth=pending.Warmth; heat=pending.Heat;
                run.pendingRecovery=null;
                effect=r.GetProperty("checkpoint").GetBoolean() ? "checkpoint" : "nearest";
                break;
            default: return "reject";
        }
        if (!(warmth>=0 && warmth<=100 && heat>=0 && heat<=100 && rescue>=0 && rescue<=100)) return "reject";
        run.vitals=(warmth,heat,rescue);
        return FormattableString.Invariant($"{warmth:R}|{heat:R}|{rescue:R}|{effect}");
    }

    private static RunSession Get(JsonElement r)
    {
        string id=r.GetProperty("session").GetString()!;
        if (string.IsNullOrEmpty(id)) throw new FormatException("session");
        if (!Active.TryGetValue(id,out var run)) Active.Add(id,run=new RunSession());
        return run;
    }

    internal static void Close(string id) => Active.Remove(id);

    internal static int BreakIce(JsonElement r)
    {
        int restored=r.GetProperty("ice").GetInt32();
        if (!r.TryGetProperty("session",out _)) return restored+1;
        var run=Get(r);
        run.iceFails=checked((run.iceFails??restored)+1);
        return run.iceFails.Value;
    }

    internal static string Narrative(JsonElement r)
    {
        if (!r.TryGetProperty("session",out _)) return NarrativeStore.Evaluate(r);
        var run=Get(r);
        bool append=r.GetProperty("mode").GetString()=="append";
        string result=NarrativeStore.Evaluate(r,append ? run.journal : run.dialogue);
        if (append) run.journal=result;
        else
        {
            using var reply=JsonDocument.Parse(result);
            if (reply.RootElement.GetProperty("ok").GetBoolean())
                run.dialogue=reply.RootElement.GetProperty("snapshot").GetString();
        }
        return result;
    }

    internal static string Evaluate(JsonElement r)
    {
        var run=Get(r);
        bool save=r.TryGetProperty("point",out var value);
        if (!save && run.checkpoint!=null) return run.checkpoint;
        if (!save)
        {
            if (!r.TryGetProperty("restore",out var restore)) return "";
            value=restore;
        }
        if (value.ValueKind!=JsonValueKind.Array || value.GetArrayLength()!=9) return "";
        foreach (var field in value.EnumerateArray())
            if (!field.TryGetDouble(out var number) || !double.IsFinite(number)) return "";
        if (!value[4].TryGetInt32(out _) || !value[5].TryGetInt32(out int sky) || sky is <0 or >3 ||
            !value[8].TryGetInt32(out int covered) || covered is <0 or >1) return "";
        return run.checkpoint=value.GetRawText();
    }
}

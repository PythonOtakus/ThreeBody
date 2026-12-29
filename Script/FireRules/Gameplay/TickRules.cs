using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// A decision receives the current phase snapshot. Apply its events before sampling
// the next phase, so a newly cleared rift can open the lake in the same frame.
internal static class TickRules
{
    private static string R(float value) => value.ToString("R", CultureInfo.InvariantCulture);

    internal static string Evaluate(JsonElement r) => r.GetProperty("mode").GetString() switch
    {
        "IceLook" => IceLook(r),
        "Frame" => Frame(r),
        "Traverse" => Traverse(r),
        "Rift" => Rift(r),
        "Lake" => Lake(r),
        "Patrol" => Patrol(r),
        _ => "reject"
    };

    private static string Frame(JsonElement r)
    {
        bool B(string key) => r.GetProperty(key).GetBoolean();
        int I(string key) => r.GetProperty(key).GetInt32();
        float F(string key) => r.GetProperty(key).GetSingle();
        RunStateSession? rs = RunState.Find(r);
        float dt = F("dt");
        if (dt < 0) return "reject";
        float Dry(float time) => Math.Max(0, time - dt);
        float line = Dry(rs != null ? rs.LineTimer : F("LineTimer"));
        // Audio time is sampled by the engine, including the pause before the next speaker.
        if (r.TryGetProperty("voiceRemaining",out var playing) && playing.TryGetSingle(out float left)
            && left is > 0 and <= 31) line = left;
        float wet = Math.Max(0, (rs != null ? rs.WetTimer : F("WetTimer")) - dt * F("dry"));
        bool box = B("box") && !B("bBoxDoneSeen");
        bool talk = B("following") && (box || B("bBoxDoneSeen")) && B("empty");
        bool traverse = I("TraverseKind") != 0 && I("points") >= 2;
        bool overhead = I("CPhase") == 2 && !B("shade") && !B("bCOverheadAnnounced");
        bool rift = !B("riftDone") && I("CPhase") >= 5;
        bool patrol = I("CPhase") >= 5 && !B("bPendulumPassed");
        bool gate = I("GateStage") is 2 or 3;
        float press = Dry(rs != null ? rs.PressCooldown : F("PressCooldown"));
        float prophecy = Dry(rs != null ? rs.ProphecyCooldown : F("ProphecyCooldown"));
        float gateAction = Dry(rs != null ? rs.GateActionCooldown : F("GateActionCooldown"));
        float revive = Dry(rs != null ? rs.HReviveCooldown : F("HReviveCooldown"));
        float audience = Dry(rs != null ? rs.FinalAudienceCooldown : F("FinalAudienceCooldown"));
        float hint = Dry(rs != null ? rs.HintCooldown : F("HintCooldown"));
        float message = Dry(rs != null ? rs.CMessageCooldown : F("CMessageCooldown"));
        float lakeWarn = Dry(rs != null ? rs.LakeZoneWarnCooldown : F("LakeZoneWarnCooldown"));
        float recentHit = Dry(rs != null ? rs.PendulumRecentHit : F("PendulumRecentHit"));
        float dust = Dry(rs != null ? rs.PendulumDustCooldown : F("PendulumDustCooldown"));
        float transit = Dry(rs != null ? rs.GateTransitTimer : F("GateTransitTimer"));
        int bits = (line <= 0 && B("queued") ? 1 : 0) | (box ? 2 : 0) | (talk ? 4 : 0)
            | (traverse ? 8 : 0) | (overhead ? 16 : 0) | (rift ? 32 : 0)
            | (patrol ? 64 : 0) | (gate ? 128 : 0) | (message <= 0 ? 256 : 0);
        if (rs != null)
        {
            rs.LineTimer = line; rs.WetTimer = wet;
            rs.PressCooldown = press; rs.ProphecyCooldown = prophecy; rs.GateActionCooldown = gateAction;
            rs.HReviveCooldown = revive; rs.FinalAudienceCooldown = audience; rs.HintCooldown = hint;
            rs.CMessageCooldown = message; rs.LakeZoneWarnCooldown = lakeWarn;
            rs.PendulumRecentHit = recentHit; rs.PendulumDustCooldown = dust; rs.GateTransitTimer = transit;
        }
        return string.Join("|", bits.ToString(CultureInfo.InvariantCulture),
            R(press),
            R(prophecy),
            R(gateAction),
            R(revive),
            R(audience),
            R(hint),
            R(message),
            R(lakeWarn),
            R(recentHit),
            R(dust),
            R(transit), R(line), R(wet));
    }

    private static string Traverse(JsonElement r)
    {
        bool B(string key) => r.GetProperty(key).GetBoolean();
        int I(string key) => r.GetProperty(key).GetInt32();
        float F(string key) => r.GetProperty(key).GetSingle();
        int kind = I("TraverseKind"), route = I("RiftRoute");
        float elapsed = F("TraverseTime") + F("dt");
        float alpha = Math.Clamp(elapsed / Math.Max(.1f, F("TraverseDuration")), 0, 1);
        int done = alpha >= 1 ? kind : 0;
        if (done is 1 or 2 && route!=6) route = 1;
        if (done is 3 or 4 && route!=6) route = 3;
        int eventId = done switch {
            2 when B("bUpperStepDone") => 6,
            5 when B("bPatrolLowDone") && !B("bPendulumPassed") => 7,
            _ => done
        };
        string core = FormattableString.Invariant($"{elapsed:R}|{alpha:R}|{route}|{eventId}");
        if (!r.TryGetProperty("points", out JsonElement points) || points.ValueKind != JsonValueKind.Array)
            return core;
        int count = points.GetArrayLength() / 3;
        if (count < 2) return core + "|0|0|0|0";
        float eased = alpha * alpha * (3f - 2f * alpha);
        int segments = count - 1;
        float segF = Math.Clamp(eased * segments, 0f, segments - 1e-4f);
        int seg = (int)MathF.Floor(segF);
        float t = segF - seg;
        float x0 = points[seg * 3].GetSingle(), y0 = points[seg * 3 + 1].GetSingle(), z0 = points[seg * 3 + 2].GetSingle();
        float x1 = points[(seg + 1) * 3].GetSingle(), y1 = points[(seg + 1) * 3 + 1].GetSingle(), z1 = points[(seg + 1) * 3 + 2].GetSingle();
        float x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t, z = z0 + (z1 - z0) * t;
        float yaw = F("yawStart") + (F("yawEnd") - F("yawStart")) * eased;
        return core + FormattableString.Invariant($"|{x:R}|{y:R}|{z:R}|{yaw:R}");
    }

    // Motion and material envelope share game time, including pause and GM slow motion.
    private static string IceLook(JsonElement r)
    {
        float F(string k) => r.GetProperty(k).GetSingle();
        float t=F("age"), dt=Math.Clamp(F("dt"),0,.35f);
        float Smooth(float a,float b)
        {
            float x=Math.Clamp((t-a)/(b-a),0,1);
            return x*x*(3-2*x);
        }
        float thaw=Math.Clamp(F("thaw")+dt*(r.GetProperty("hot").GetBoolean()?.135f:-.19f),0,1);
        float stress=Math.Clamp(F("timer")/Math.Max(.1f,F("window")*(1-.42f*thaw)),0,1);
        float hole=0,depth=0,advance=0;
        bool tread=false,vault=false,hold=false;
        if(t>=0)
        {
            hold=t<2.65f;
            hole=Smooth(0,.20f)*(1-Smooth(3.2f,7.5f));
            stress=Math.Max(stress,1-Smooth(2.7f,6.4f));
            depth=128*Smooth(0,.37f)-18*Smooth(.4f,.78f)-110*Smooth(1.30f,2.30f);
            advance=.68f*Smooth(.4f,1.68f)+.32f*Smooth(1.60f,2.56f);
            tread=t<1.18f;
            vault=t>=1.12f && t<2.55f;
        }
        return FormattableString.Invariant($"{thaw:R}|{stress:R}|{hole:R}|{depth:R}|{advance:R}|{(tread?1:0)}|{(vault?1:0)}|{(hold?1:0)}");
    }

    internal static readonly int[] Shelters=[-240,96,-177,87,-114,54];
    private static string Rift(JsonElement r)
    {
        bool B(string key) => r.GetProperty(key).GetBoolean();
        int I(string key) => r.GetProperty(key).GetInt32();
        float F(string key) => r.GetProperty(key).GetSingle();
        bool jump = !B("ground") || F("vz") > 55;
        int route = I("RiftRoute");
        float anchor = F("distUpperAnchor1");
        bool step = jump && !B("bUpperStepDone") && anchor < 350;
        bool climb = jump && !B("bUpperClimbDone") && (step || B("bUpperStepDone")) && F("distUpperAnchor2") < 350;
        bool dry = F("distLowerDryCheckpoint") < 1400;
        if (climb || (anchor < 2600 && route == 0)) route = 1;
        if ((dry && route != 1) || (route == 0 && (F("distLadderFoot") < 2200 || F("distLadderTop") < 2200))) route = 2;
        int zone = I("zone"), old = I("CurrentIceZone"), count = I("count");
        bool ice = zone >= 0, enter = ice && zone != old, leave = !ice && old >= 0;
        if (ice) route = 2;
        // Three walkable saddles sampled on the DEM. The player can leave and retry a station.
        if (!ice && !jump && r.TryGetProperty("east",out var x) && B("carrying") &&
            (!B("hot") || B("shade") || F("heat")<50))
        {
            float east=x.GetSingle(), south=F("south");
            bool At(int i) => Near(Shelters[2*i],Shelters[2*i+1]);
            bool Near(float u,float v) => (east-u)*(east-u)+(south-v)*(south-v)<121;
            if(route<4 && At(0)) route=4;
            else if(route==4 && At(1)) route=5;
            else if(route==5 && At(2)) route=6;
        }
        bool crossed = leave && F("ThinIceTimer") > .02f && old < 32
            && (!r.TryGetProperty("span",out var span) || span.GetSingle()>=1.15f);
        uint mask = r.GetProperty("IceZonesCrossed").GetUInt32();
        if (crossed) mask |= 1u << old;
        uint all = count >= 31 ? 0x7fffffffu : (1u << count) - 1;
        bool clear = leave && count > 0 && (mask & all) == all && !B("bLowerIceCleared");
        bool exit = route == 2 && !ice && count>0 && (mask & all)==all && !clear && !B("bLowerIceCleared") && F("distLowerExit") < 1200;
        float window = F("crack") + (B("bLowerIceAid") ? F("extra") : 0);
        if(r.TryGetProperty("thaw",out var melt)) window*=1-.42f*Math.Clamp(melt.GetSingle(),0,1);
        float warmth = Math.Max(0, F("warmth") - F("loss"));
        int bits = (step ? 1 : 0) | (climb ? 2 : 0) | (dry ? 4 : 0) | (ice ? 8 : 0)
            | (enter ? 16 : 0) | (leave ? 32 : 0) | (crossed ? 64 : 0) | (clear ? 128 : 0)
            | (exit ? 256 : 0) | (I("LowerIceFails") >= 1 ? 512 : 0);
        if(r.TryGetProperty("ambient",out var ambient) && ambient.GetBoolean())
        {
            bits &= 8|16|32;
            route=I("RiftRoute");
            mask=r.GetProperty("IceZonesCrossed").GetUInt32();
        }
        return FormattableString.Invariant($"{bits}|{route}|{mask}|{window:R}|{warmth:R}");
    }

    private static string Lake(JsonElement r)
    {
        bool B(string key) => r.GetProperty(key).GetBoolean();
        int I(string key) => r.GetProperty(key).GetInt32();
        float F(string key) => r.GetProperty(key).GetSingle();
        int stage = I("LakeStage");
        bool start = stage == 0 && I("CPhase") >= 5 && B("shade") && B("bScrollWithPlayer")
            && B("rift") && F("distLakeShelf") < F("radius") * 100;
        if (start) stage = 1;
        bool active = stage is 1 or 2;
        bool block = active && B("outside");
        bool soak = !start && stage == 1 && !block && B("bFollowerOnShelf") && B("bBoxOnShelf");
        bool shallow = soak && B("shallow") && B("ground");
        float heat = F("heat");
        if (shallow && B("hot")) heat = Math.Max(0, heat - F("rate") * F("dt"));
        int bits = (start ? 1 : 0) | (block ? 2 : 0) | (block && F("LakeZoneWarnCooldown") <= 0 ? 4 : 0)
            | (soak ? 8 : 0) | (shallow ? 16 : 0);
        return FormattableString.Invariant($"{bits}|{heat:R}");
    }

    private static string Patrol(JsonElement r)
    {
        bool B(string key) => r.GetProperty(key).GetBoolean();
        int I(string key) => r.GetProperty(key).GetInt32();
        float F(string key) => r.GetProperty(key).GetSingle();
        int n = I("PendulumCrossCount");
        bool crossed = n > I("old");
        bool low = !B("bPatrolLowDone");
        bool near = low && F("distPatrolLow") < 520;
        bool ground = B("ground");
        bool hold = near && ground && B("crouched");
        float timer = F("PatrolLowTimer");
        if (low) timer = hold ? timer + F("dt") : 0;
        bool finish = hold && timer >= F("duration");
        bool safe = ground && F("PendulumRecentHit") <= 0;
        int bits = (crossed && n == 1 ? 1 : 0) | (n >= 2 ? 2 : 0)
            | ((crossed || n >= 2) && B("safe") ? 4 : 0) | (finish ? 8 : 0)
            | (finish && B("bPatrolClimbDone") && n < 2 ? 16 : 0)
            | (near && !hold && F("HintCooldown") <= 0 ? 32 : 0)
            | (safe && F("distFAlcove1") < 460 ? 64 : 0) | (safe && F("distFAlcove2") < 460 ? 128 : 0);
        return FormattableString.Invariant($"{bits}|{timer:R}");
    }
}

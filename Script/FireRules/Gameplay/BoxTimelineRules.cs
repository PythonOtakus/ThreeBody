using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class BoxTimelineRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("pose", out _)) return BoxVisuals.Pose(r);
        float F(string k) => r.GetProperty(k).GetSingle();
        int I(string k) => r.GetProperty(k).GetInt32();
        bool B(string k) => r.GetProperty(k).GetBoolean();
        int step = I("step"), anim = I("anim");
        if (B("camera"))
        {
            bool leave = B("flying") || F("travel2") > 16*16 || F("speed2") > 40*40 ||
                F("distance") > F("radius")+85 || B("crouched") != B("entryCrouched") ||
                (step >= 9 && anim != 6);
            if (leave) return "leave";
            if (r.TryGetProperty("ctrlYaw", out _) && r.TryGetProperty("ctrlPitch", out _) &&
                r.TryGetProperty("baseYaw", out _) && r.TryGetProperty("basePitch", out _) &&
                r.TryGetProperty("entryYaw", out _) && r.TryGetProperty("entryPitch", out _))
            {
                static float Delta(float from, float to)
                {
                    float d = to - from;
                    while (d > 180f) d -= 360f;
                    while (d < -180f) d += 360f;
                    return d;
                }
                float yaw = F("baseYaw") + Math.Clamp(Delta(F("entryYaw"), F("ctrlYaw")), -26f, 26f);
                float pitch = Math.Clamp(F("basePitch") + Math.Clamp(Delta(F("entryPitch"), F("ctrlPitch")), -12f, 12f), -68f, 5f);
                return FormattableString.Invariant($"hold|{yaw:R}|{pitch:R}");
            }
            return "hold";
        }

        var box=RunSession.Box(r);
        if (box!=null) { step=box.Step; anim=box.Anim; }
        float dt = Math.Clamp(F("delta"),0,.1f);
        float cooldown = Math.Max(0,(box?.Cooldown ?? F("cooldown"))-dt), press = Math.Max(0,(box?.Lock ?? F("press"))-dt);
        float elapsed = anim == 0 ? 0 : (box?.Elapsed ?? F("elapsed"))+dt;
        float duration = box?.Duration ?? F("duration");
        float alpha = Math.Clamp(elapsed / Math.Max(.01f,duration),0,1);
        int done = alpha >= 1 ? anim : 0;
        if (done != 0)
        {
            step = (box?.Target ?? I("target"));
            elapsed = 0;
        }

        (float seconds,string toast,string journal) = done switch
        {
            1 => (2.8f,Loc.Get("BoxTimelineRules.357"),""),
            2 => (2.8f,Loc.Get("BoxTimelineRules.358"),""),
            3 => (2.8f,Loc.Get("BoxTimelineRules.359"),""),
            4 => (3.2f,Loc.Get("BoxTimelineRules.360"),Loc.Get("BoxTimelineRules.361")),
            5 => (3.8f,Loc.Get("BoxTimelineRules.362"),Loc.Get("BoxTimelineRules.363")),
            6 => (3.8f,Loc.Get("BoxTimelineRules.364"),""),
            _ => (2.4f,"","")
        };

        int phase = (box?.Phase ?? I("phase"));
        float delay = Math.Max(0, (box?.Delay ?? F("delay"))), time = (box?.Time ?? F("time"));
        if (step == 6 && delay > 0)
        {
            delay = Math.Max(0,delay-dt);
            if (delay == 0) { phase = 2; time = 0; }
        }
        if (phase != 0)
        {
            time += dt;
            if (time >= (phase == 1 ? 1.55f : 4.50f)) phase = 0;
        }

        bool close = done == 6;
        bool tick = (anim != 0 && done == 0) || phase != 0 || delay > 0 ||
            cooldown > 0 || press > 0 || (B("active") && !close);
        string frame = r.TryGetProperty("visuals",out var visuals) && visuals.GetBoolean()
            ? "|" + BoxVisuals.Frame(r,anim,alpha,done!=0,step,phase,time,dt,duration) : "";
        if (box!=null)
        {
            box.Elapsed=elapsed; box.Time=time; box.Delay=delay;
            box.Step=step; box.Phase=phase; box.Cooldown=cooldown; box.Lock=press;
            if (done!=0) { box.Anim=0; box.Duration=0; }
        }
        return FormattableString.Invariant($"{dt:R}|{cooldown:R}|{press:R}|{elapsed:R}|{alpha:R}|{done}|{step}|{phase}|{delay:R}|{time:R}|{(tick?1:0)}|{(close?1:0)}|{seconds:R}|{toast}|{journal}{frame}");
    }
}

using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class WaterRules
{
    // One thermodynamic state per lake. A submerged pawn keeps an opening
    // through the sheet until the pawn clears it, including during freeze-up.
    private static string Sheet(JsonElement r)
    {
        float F(string name)=>r.GetProperty(name).GetSingle();
        bool B(string name)=>r.GetProperty(name).GetBoolean();
        float dt=Math.Clamp(F("dt"),0,.35f);
        int sky=r.GetProperty("sky").GetInt32();
        float ice=Math.Clamp(F("ice")+dt*(sky==1?.09f:sky==2?-.155f:-.052f),0,1);
        bool solid=ice>=(B("solid")?.81f:.985f);
        bool near=B("near") && F("depth")>15;
        float age=F("age"), distance=F("distance");
        bool inside=age>=0 && distance<265 && F("feet")<55;
        bool load=near && solid && !inside && F("feet")<16 && F("feet")>-14;
        float stress=load?Math.Min(1,F("stress")+dt*(sky==1?.075f:1.55f)):0;
        if(load && (F("impact")>315 || (r.TryGetProperty("peak",out var peak) && peak.GetSingle()>62)))stress=1;
        if(!solid) age=-1;
        else if(age>=0) age=inside?0:age+dt;
        if(age>=9)age=-1;
        bool plunge=load && stress>=1;
        bool cut=solid && near && (plunge || (F("feet") < -14 && !inside));
        if(cut){age=0;stress=0;}
        bool lift=inside && solid && distance>116 && F("feet")<11 && B("moving");
        return FormattableString.Invariant($"{ice:R}|{(solid?1:0)}|{age:R}|{stress:R}|{(cut?1:0)}|{(plunge?1:0)}|{(lift?1:0)}");
    }

    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("mode",out var action) && action.GetString()=="sheet") return Sheet(r);
        if (r.TryGetProperty("mode", out JsonElement mode) && mode.ValueKind == JsonValueKind.String &&
            mode.GetString() == "buoyancy")
            return Buoyancy(r);
        float depth = r.GetProperty("depth").GetSingle();
        float q = r.GetProperty("q").GetSingle();
        float foot = r.GetProperty("foot").GetSingle();
        bool swimming = r.GetProperty("swimming").GetBoolean();

        bool isIn = depth > 0f && q < 1.02f;
        bool touch = isIn && foot < 2f && foot > -470f;
        bool floating = touch && depth > (swimming ? 146f : 159f) && foot < -103f;

        int mask = 0;
        if (isIn) mask |= 1;
        if (touch) mask |= 2;
        if (floating) mask |= 4;
        float wade = touch && !floating ? Math.Clamp(1f-depth*0.006f,0.38f,1f) : 1f;
        return FormattableString.Invariant($"{mask}|{wade:R}");
    }

    private static string Buoyancy(JsonElement r)
    {
        float surface = r.GetProperty("surface").GetSingle();
        float locZ = r.GetProperty("locZ").GetSingle();
        float ground = r.GetProperty("ground").GetSingle();
        float half = r.GetProperty("halfHeight").GetSingle();
        float swimSpeed = r.GetProperty("swimSpeed").GetSingle();
        float flySpeed = r.GetProperty("flySpeed").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        float time = r.GetProperty("time").GetSingle();
        float step = 390f * dt;
        float nextFly = flySpeed < swimSpeed ? MathF.Min(flySpeed + step, swimSpeed) : MathF.Max(flySpeed - step, swimSpeed);
        float target = surface - 42f + 3.5f * MathF.Sin(time * 3.4f);
        // Use only one vertical integrator on long frames. Mixing full velocity
        // and displacement overshoots the swim threshold after an ice fall.
        float velZ = dt>.10f ? 0 : Math.Clamp((target - locZ) * 9f, -185f, 155f);
        float h = MathF.Max(target, ground + half + 2f);
        float maxRise = Math.Clamp(dt * 168f, 8f, 60f);
        float offset = Math.Clamp((h - locZ) * (1f-MathF.Exp(-7f*dt)), -maxRise, maxRise);
        return FormattableString.Invariant($"{nextFly:R}|{target:R}|{velZ:R}|{offset:R}");
    }

}

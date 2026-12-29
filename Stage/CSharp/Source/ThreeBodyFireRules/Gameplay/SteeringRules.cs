using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class SteeringRules
{
    internal static string Evaluate(JsonElement r)
    {
        float dist = r.GetProperty("dist").GetSingle();
        float min = r.GetProperty("min").GetSingle();
        float warp = r.GetProperty("warp").GetSingle();
        float speed = r.GetProperty("speed").GetSingle();
        float dt = r.GetProperty("dt").GetSingle();
        float along = r.GetProperty("along").GetSingle();
        float lateral = r.GetProperty("lateral").GetSingle();
        float tan = r.GetProperty("tan").GetSingle();
        float side = r.GetProperty("side").GetSingle();
        float offsetSq = r.GetProperty("offsetSq").GetSingle();
        float preferred = r.GetProperty("preferred").GetSingle();

        var (step,reset,turn,newSide,push)=Solve(dist,min,warp,speed,dt,along,lateral,tan,side,offsetSq,preferred);
        return Format(step)
            + "|" + (reset ? "1" : "0")
            + "|" + Format(turn)
            + "|" + Format(newSide)
            + "|" + Format(push);
    }

    internal static (float Step,bool Warp,float Turn,float Side,float Push) Solve(
        float dist,float min,float warp,float speed,float dt,float along,float lateral,
        float tan,float side,float offsetSq,float preferred)
    {
        float step = dist <= 1f
            ? 0f
            : dist > warp
                ? dist
                : Math.Clamp(dist - min, 0f, speed * dt);

        bool reset = dist > warp;

        float turn = (dist > min + 8f && dist <= warp)
            ? 155f * MathF.Min(dt, 0.08f)
            : 0f;

        float target = Math.Clamp(
            MathF.Max(55f, along * tan) * 1.30f + 85f,
            200f,
            520f);

        float a = MathF.Abs(lateral);

        float w = SmoothStep(-35f, 55f, along)
            * (1f - SmoothStep(300f, 680f, along))
            * (1f - SmoothStep(target * 0.72f, target * 1.02f, a));

        if (w < 0.01f && offsetSq < 16f)
        {
            side = 0f;
        }

        if (side == 0f && w > 0.03f)
        {
            side = a > 45f ? (float)MathF.Sign(lateral) : preferred;
        }

        float push = MathF.Max(0f, target - a) * side * w;

        return (step,reset,turn,side,push);
    }

    internal static float Turn(float start,double dx,double dy,float cap)
    {
        if (cap<=0) return start;
        float desired=(float)(Math.Atan2(dy,dx)*180/Math.PI);
        float delta=(desired-start)%360;
        if (delta>180) delta-=360;
        if (delta < -180) delta+=360;
        return (start+Math.Clamp(delta,-cap,cap)+360)%360;
    }

    internal static (double X,double Y) Ease(double x,double y,double tx,double ty,float dt)
    {
        double dx=tx-x,dy=ty-y;
        double distance=Math.Sqrt(dx*dx+dy*dy);
        double gain=Math.Min(Math.Clamp(dt*3.5,0,1),dt*210/Math.Max(distance,1e-8));
        x+=dx*gain;
        y+=dy*gain;
        return Math.Abs(tx)<1e-4 && Math.Abs(ty)<1e-4 && x*x+y*y<1 ? (0,0) : (x,y);
    }

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0f, 1f);
        return t * t * (3f - 2f * t);
    }

    private static string Format(float value)
    {
        return value.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
    }
}

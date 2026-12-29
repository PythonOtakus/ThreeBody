using System;
using System.Globalization;
using System.Text;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// One frame packet alongside the session response, or a stateless pose for loading.
// Values are invariant: 22 header fields, followed only when needed by five 14-value sand rows.
internal static class BoxVisuals
{
    private const int Body = 1, Straps = 2, Buckle = 4, Door = 8, Sand = 16, Stream = 32;
    private const int Light = 1, ColdRay = 2, HotRay = 4, Compass = 8, Configure = 16, Update = 32;
    private static readonly float[] BaseZ = [13f,27.8f,42.6f,57.4f,72.2f];
    private static readonly float[] TopZ = [25.4f,40.2f,55f,69.8f,84.6f];
    private static readonly float[] Initial = [.26f,.40f,.54f,.68f,.82f];
    private static readonly float[] Final = [.76f,.66f,.56f,.46f,.34f];

    private static float Ease(float v)
    {
        float x = Math.Clamp(v, 0f, 1f);
        return x*x*(3f-2f*x);
    }

    private static float Envelope(float time, float rise, float plateau, float fall) =>
        time < rise ? Ease(time/rise) : time < rise+plateau ? 1f : 1f-Ease((time-rise-plateau)/fall);

    internal static string Pose(JsonElement r)
    {
        int kind = r.GetProperty("pose").GetInt32();
        if (kind is < 0 or > 6) return "reject";
        return Frame(r, kind, Math.Clamp(r.GetProperty("alpha").GetSingle(),0f,1f), true, 0, 0, 0, 0, 0);
    }

    internal static string Frame(JsonElement r, int kind, float alpha, bool complete, int step,
        int phase, float time, float delta, float duration)
    {
        float clock = r.GetProperty("clock").GetSingle()+delta;
        bool pose = r.TryGetProperty("pose", out _);
        float ease = Ease(alpha);
        int mask = kind switch
        {
            0 when pose => Sand,
            1 or 2 => Body | Straps,
            3 => Buckle,
            4 => Body | Straps | Buckle | Door,
            5 => Body | Sand,
            6 => Sand,
            _ => 0
        };
        if ((mask & Sand)!=0 && !complete) mask |= Stream;
        float z = 0, pitch = 0, roll = 0, right = 42, left = -42, lockX = 6.6f, lockRoll = 82;
        switch (kind)
        {
            case 1:
                z=6-3*ease; pitch=-2+ease; roll=3.5f-2*ease;
                right=42*ease; left=0; break;
            case 2:
                z=3-3*ease; pitch=-1+ease; roll=1.5f*(1-ease);
                left=-42*ease; break;
            case 3:
                lockX=4.8f+1.8f*ease; lockRoll=82*ease; break;
        }

        int applied = pose ? 0 : r.GetProperty("applied").GetInt32();
        float env = phase switch { 1 => Envelope(time,.35f,.70f,.50f), 2 => Envelope(time,.70f,2.60f,1.20f), _ => 0 };
        int lighting = step >= 6 ? Compass : 0;
        if (phase != applied || phase != 0) lighting |= Update;
        if (phase != applied && phase != 0) lighting |= Configure;
        if (env > .002f) lighting |= Light;
        if (env > .01f) lighting |= phase == 1 ? ColdRay : HotRay;
        float intensity = env * (phase == 1 ? 2200f : 3000f);
        string rig = phase == 1 ? "0.70,0.86,1,-72,-82,161,460" : "1,0.62,0.22,68,112,177,500";
        int next = complete ? 0 : kind;
        int sandProgress = complete && kind==5 ? 1 : -1;
        string frame = FormattableString.Invariant($"{mask},{z:R},{pitch:R},{roll:R},{right:R},{left:R},{lockX:R},{lockRoll:R},{-94*ease:R},{lighting},{intensity:R},{rig},{clock:R},{next},{(next==0?0:duration):R},{sandProgress}");
        if ((mask & Sand)==0) return frame;

        bool replay = kind==6 && !complete;
        float wobble = replay ? MathF.Sin(alpha*MathF.PI)*MathF.Sin(alpha*MathF.PI*4f)*.022f : 0;
        var sb = new StringBuilder(frame, 960);
        for (int i=0; i<5; ++i)
        {
            float progress = Ease((ease-(4-i)*.045f)/.82f);
            float ratio = replay ? Final[i]+wobble*(i<2?1f:-.8f)
                : Initial[i]+(Final[i]-Initial[i])*progress;
            float h = 2f+9.2f*Math.Clamp(ratio,.05f,.95f);
            float top = BaseZ[i]+h;
            // Blender bed peaks 20% above the nominal fill under the spout.
            float streamStart=TopZ[i]-1f, end=Math.Min(streamStart,top+h*.18f);
            float pulse=.0042f+.0011f*MathF.Sin(clock*13f+i*1.7f);
            sb.Append(CultureInfo.InvariantCulture, $",{BaseZ[i]+h*.5f:R},{h*.01f:R},{top+1:R},{(streamStart+end)*.5f:R},{pulse:R},{Math.Max(.01f,streamStart-end)*.01f:R}");
            for (int j=0; j<2; ++j)
            {
                float phaseClock = clock*6.5f+i*.19f+j*.5f;
                float f = phaseClock-MathF.Truncate(phaseClock);
                float x = 10f+.24f*MathF.Sin(clock*9f+i+j*2.1f);
                float y = (j==0?-.17f:.17f)+.09f*MathF.Cos(clock*7f+i);
                float grainZ = streamStart+(end-streamStart)*f*f;
                float scale=.0016f+.0006f*(1f-f);
                sb.Append(CultureInfo.InvariantCulture, $",{x:R},{y:R},{grainZ:R},{scale:R}");
            }
        }
        return sb.ToString();
    }
}

using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class HudRuntime
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("section",out var section))
        {
            if (section.GetString()=="effects") return UpdateEffects(r);
            if (section.GetString()=="chart") return Chart(r);
        }
        float dt = Math.Clamp(ReadFloat(r, "dt", 0f), 0f, 0.1f);
        bool gm = ReadBool(r, "gm", false);
        bool hidden = ReadBool(r, "hidden", false);
        bool map = ReadBool(r, "map", false);

        float clock = ReadFloat(r, "clock", 0f);
        float normal = ReadFloat(r, "normal", 0f);
        float atlas = ReadFloat(r, "atlas", 0f);
        float age = ReadFloat(r, "age", 0f);
        float pulse = ReadFloat(r, "pulse", 0f);
        int region = ReadInt(r, "region", 0);
        int prior = ReadInt(r, "prior", 0);
        bool changed = ReadBool(r, "changed", false);

        int mode = gm ? 2 : hidden ? 0 : 1;
        int mapShown = map ? 1 : 0;

        if (mode == 1)
        {
            clock += dt;

            float normalTarget = map ? 0f : 1f;
            float normalSpeed = map ? 11f : 5.5f;
            float normalAmount = Math.Clamp(dt * normalSpeed, 0f, 1f);
            normal += (normalTarget - normal) * normalAmount;
            if (normal < 0.004f)
            {
                normal = 0f;
            }
            else if (normal > 0.996f)
            {
                normal = 1f;
            }

            float atlasTarget = map ? 1f : 0f;
            float atlasAmount = Math.Clamp(dt * 10f, 0f, 1f);
            atlas += (atlasTarget - atlas) * atlasAmount;
            if (atlas < 0.004f)
            {
                atlas = 0f;
            }
            else if (atlas > 0.996f)
            {
                atlas = 1f;
            }

            if (region != prior && region >= 0)
            {
                age = 0f;
            }

            age = MathF.Min(age + dt, 30f);
            prior = region;

            if (changed)
            {
                pulse = 1f;
            }

            pulse = MathF.Max(0f, pulse - dt * 0.55f);
        }
        else if (mode == 0)
        {
            normal = 0f;
            atlas = 0f;
        }

        return string.Join(
            "|",
            FormatFloat(dt),
            mode.ToString(CultureInfo.InvariantCulture),
            FormatFloat(clock),
            FormatFloat(normal),
            FormatFloat(atlas),
            FormatFloat(age),
            FormatFloat(pulse),
            prior.ToString(CultureInfo.InvariantCulture),
            mapShown.ToString(CultureInfo.InvariantCulture));
    }

    private const float CrossSeconds=.18f, InSeconds=.24f;
    private static float UiScale(float height) => Math.Clamp(height / 720f, .85f, 1.5f);
    private static float Fade(float previous, bool target, float dt, float speed, float threshold)
    {
        float diff = (target ? 1 : 0) - previous;
        float next = diff * diff < 1e-8f ? (target ? 1 : 0) : previous + diff * Math.Clamp(dt * speed, 0, 1);
        return !target && next < threshold ? 0 : next;
    }

    // Effects are keyed by the HUD instance, never by global player zero. Rehydrate
    // from the last rendered values on the first frame after an assembly reload.
    private sealed class Effects
    {
        internal float Journal, Prompt, Observe, Pendulum, Rescue, ToastAge, Remaining;
    }

    private static readonly System.Collections.Generic.Dictionary<uint, Effects> Players = new();

    private static string UpdateEffects(JsonElement r)
    {
        uint id = r.GetProperty("hud").GetUInt32();
        float F(string name) => r.GetProperty(name).GetSingle();
        bool B(string name) => r.GetProperty(name).GetBoolean();
        if (!Players.TryGetValue(id, out var fx) || B("reset"))
        {
            // PIE can create a new world every run. Keep this cache bounded.
            if (Players.Count >= 16) Players.Clear();
            Players[id] = fx = new Effects
            {
                Journal = F("journal"), Prompt = F("prompt"), Observe = F("observe"),
                Pendulum = F("pendulum"), Rescue = F("rescue"), ToastAge = F("toastAge"),
                Remaining = F("remaining")
            };
        }
        float dt = F("dt");
        fx.Journal = MathF.Max(0, (B("journalChanged") ? 1 : fx.Journal) - dt * .125f);
        bool observing = B("observing"), hasPrompt = B("hasPrompt");
        fx.Prompt = Fade(fx.Prompt, hasPrompt || observing, dt, 10, .025f);
        fx.Observe = Fade(fx.Observe, observing, dt, 10, .02f);
        fx.Pendulum = Fade(fx.Pendulum, B("showPendulum"), dt, 4, .02f);
        // A modal suspends HUD ticks. Never replay the expired timer after travel.
        fx.Rescue = B("showRescue") ? Fade(fx.Rescue, true, dt, 9, .02f) : 0;
        int promptAction = hasPrompt ? 1 : !observing && fx.Prompt == 0 ? -1 : 0;
        int region = r.GetProperty("region").GetInt32();
        float age = F("age"), toastRem = F("toastRem"), banner = 0;
        if (region >= 0 && age < 5)
        {
            float q = 1 - Math.Clamp(age / .42f, 0, 1);
            float fade = Math.Clamp((age - 4) / .95f, 0, 1);
            banner = MathF.Min(1 - q*q*q, 1 - fade*fade*(3-2*fade));
        }

        int textAction = 0;
        bool showToast = toastRem > 0 && B("hasToast");
        if (!showToast)
        {
            fx.Remaining = -1;
            fx.ToastAge = 0;
            textAction = -1;
        }
        else
        {
            bool burst = fx.Remaining >= 0 && toastRem > fx.Remaining + .25f;
            if (B("newToast"))
            {
                if (!B("hasPrevious"))
                {
                    textAction = 1;
                    fx.ToastAge = 0;
                }
                else if (fx.ToastAge >= 0 || burst) fx.ToastAge = -.00001f;
            }
            else if (burst) fx.ToastAge = 0;
            if (fx.ToastAge < 0)
            {
                fx.ToastAge -= dt;
                if (-fx.ToastAge >= CrossSeconds)
                {
                    textAction = 1;
                    fx.ToastAge = InSeconds;
                }
            }
            else fx.ToastAge += dt;
            fx.Remaining = toastRem;
            if (region >= 0 && age < 3.5f && B("arrival")) showToast = false;
        }
        int layers = (F("normal") > .004f ? 1 : 0) | (F("atlas") > .004f ? 2 : 0)
                   | (fx.Observe > .01f ? 4 : 0) | (fx.Rescue > .01f ? 8 : 0)
                   | (fx.Pendulum > .01f ? 16 : 0);
        float scale=UiScale(F("height"));
        float column=Math.Clamp(F("width")*.33f,304*scale,392*scale);
        return FormattableString.Invariant($"{fx.Journal:R}|{fx.Prompt:R}|{fx.Observe:R}|{fx.Pendulum:R}|{fx.Rescue:R}|{fx.ToastAge:R}|{(showToast?1:0)}|{fx.Remaining:R}|{textAction}|{promptAction}|{banner:R}|{layers}|{scale:R}|{column:R}|{CrossSeconds:R}|{InSeconds:R}|40|32|30");
    }

    // Hit-testing and drawing consume one coordinate system.
    // Layout: header / full-screen world projection (2:1) / astrolabe ring at map centre /
    // slim right-hand hexagram index rail / slide-out detail panel / bottom legend + footer.
    // Both Canvas and hit tests use this uniform, north-up projection of the world.
    private static string Chart(JsonElement r)
    {
        const float left=65,top=91,width=824,height=412;
        var coords=r.GetProperty("coords");
        if(coords.GetArrayLength()!=16) return "";
        Span<float> xy=stackalloc float[16];
        for(int i=0;i<8;i++){
            xy[2*i]=left+(coords[2*i].GetSingle()+768)*width/1536;
            xy[2*i+1]=top+(coords[2*i+1].GetSingle()+384)*height/768;
        }
        float w=r.GetProperty("w").GetSingle(),h=r.GetProperty("h").GetSingle();
        float s=Math.Min(w/1100,h/619);
        if(!(s>0))return "";
        float x=(w-1100*s)/2,y=(h-619*s)/2;
        float mx=(ReadFloat(r,"mx",-100)-x)/s,my=(ReadFloat(r,"my",-100)-y)/s;
        int hit=-1;
        for(int i=0;i<8;i++){
            float dx=(mx-xy[2*i])*(i==3?-1:1),dy=my-xy[2*i+1];
            if(dx>=-16 && dx<=68 && Math.Abs(dy)<=15){hit=i;break;}
        }
        int Region(string k)=>r.TryGetProperty(k,out var v)&&v.TryGetInt32(out int n)&&n>=0&&n<8?n:-1;
        int selected=Region("selected"),pin=Region("pin"),current=Region("current"),travel=-1;
        if(hit>=0 && ReadBool(r,"mark",false))pin=pin==hit?-1:hit;
        if(hit>=0 && ReadBool(r,"select",false)){
            if(selected==hit)travel=hit;
            selected=hit;
        }
        int focus=hit>=0?hit:selected>=0?selected:pin>=0?pin:current>=0?current:3;
        float[] fields=[x,y,s,hit,selected,pin,focus,travel,xy[2*focus],xy[2*focus+1],
            pin<0?0:xy[2*pin],pin<0?0:xy[2*pin+1],current<0?0:xy[2*current],current<0?0:xy[2*current+1],left,top,width,height];
        return string.Join('|',Array.ConvertAll(fields,FormatFloat));
    }

    private static bool ReadBool(JsonElement root, string name, bool fallback)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return fallback;
        }

        if (!root.TryGetProperty(name, out JsonElement property))
        {
            return fallback;
        }

        if (property.ValueKind == JsonValueKind.True)
        {
            return true;
        }

        if (property.ValueKind == JsonValueKind.False)
        {
            return false;
        }

        return fallback;
    }

    private static float ReadFloat(JsonElement root, string name, float fallback)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return fallback;
        }

        if (!root.TryGetProperty(name, out JsonElement property) ||
            property.ValueKind != JsonValueKind.Number)
        {
            return fallback;
        }

        if (property.TryGetSingle(out float value))
        {
            return value;
        }

        if (property.TryGetDouble(out double wide))
        {
            return (float)wide;
        }

        return fallback;
    }

    private static int ReadInt(JsonElement root, string name, int fallback)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return fallback;
        }

        if (!root.TryGetProperty(name, out JsonElement property) ||
            property.ValueKind != JsonValueKind.Number)
        {
            return fallback;
        }

        if (property.TryGetInt32(out int value))
        {
            return value;
        }

        if (property.TryGetDouble(out double wide))
        {
            return (int)wide;
        }

        return fallback;
    }

    private static string FormatFloat(float value)
    {
        return value.ToString(CultureInfo.InvariantCulture);
    }
}

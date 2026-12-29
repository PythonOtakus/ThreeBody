#nullable enable
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThreeBody.GameplayRules;

internal static class SceneRuntime
{
    // Packaged JSON is read through the UE virtual file system, including pak files.
    private const string Manifest =
        "A_Guard_HaulGrip|/Game/Guard/GaitStudio/A_Guard_HaulGrip\n" +
        "MI_CourtSkirt|/Game/Chaoge/SurfaceNext/Materials/MI_CourtSkirt\n" +
        "MI_RockBack_Upland|/Game/Chaoge/SurfaceNext/Materials/MI_RockBack_Upland\n" +
        "M_ChaogeFlame|/Game/Chaoge/Fire/M_ChaogeFlame.M_ChaogeFlame\n" +
        "M_ChaogeFrostRock|/Game/Chaoge/SurfaceNext/Materials/M_ChaogeFrostRock\n" +
        "M_ChaogeLakeDeep|/Game/Chaoge/SurfaceNext/Materials/M_ChaogeLakeDeep\n" +
        "M_ChaogeLakeWind|/Game/Chaoge/SurfaceNext/Materials/M_ChaogeLakeWind\n" +
        "M_ChaogeSmoke|/Game/Chaoge/Fire/M_ChaogeSmoke.M_ChaogeSmoke\n" +
        "M_ChaogeStrata|/Game/Chaoge/SurfaceNext/Materials/M_ChaogeStrata\n" +
        "M_ChaogeTerrain_Valley|/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Valley\n" +
        "M_CourtClo|/Game/Chaoge/SurfaceNext/Materials/M_CourtClo\n" +
        "M_LakeSubmerged|/Game/Chaoge/SurfaceNext/Materials/M_LakeSubmerged\n" +
        "M_Palace_Aged|/Game/Chaoge/PalaceArt/Materials/M_Palace_Aged\n" +
        "M_Palace_Bronze|/Game/Chaoge/PalaceArt/Materials/M_Palace_Bronze\n" +
        "M_ValleyBlood|/Game/Chaoge/SurfaceNext/Materials/M_ValleyBlood\n" +
        "SK_Guard|/Game/Guard/Characters/Guard/SK_Guard\n" +
        "SK_Guard_Head|/Game/Guard/Characters/Guard/SK_Guard_Head\n" +
        "SM_BannerMast|/Game/Chaoge/SurfaceNext/Meshes/SM_BannerMast\n" +
        "SM_Beach_Boulder_uisjbbis_01_N1|/Game/MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1\n" +
        "SM_Beach_Boulder_ukopeess_01_N1|/Game/MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1\n" +
        "SM_BoundRolls|/Game/Chaoge/SurfaceNext/Meshes/SM_BoundRolls\n" +
        "SM_CampHide|/Game/Chaoge/SurfaceNext/Meshes/SM_CampHide\n" +
        "SM_ChaogeStore|/Game/Chaoge/PalaceArt/Meshes/SM_ChaogeStore\n" +
        "SM_ChaogeTerrace|/Game/Chaoge/PalaceArt/Meshes/SM_ChaogeTerrace\n" +
        "SM_CourtBrazier|/Game/Chaoge/SurfaceNext/Meshes/SM_CourtBrazier\n" +
        "SM_CrewWrap|/Game/Chaoge/SurfaceNext/Meshes/SM_CrewWrap\n" +
        "SM_HideBanner|/Game/Chaoge/SurfaceNext/Meshes/SM_HideBanner\n" +
        "SM_ObservatoryTable|/Game/Chaoge/SurfaceNext/Meshes/SM_ObservatoryTable\n" +
        "SM_SolarDial|/Game/Chaoge/SurfaceNext/Meshes/SM_SolarDial\n" +
        "SM_WornSteps|/Game/Chaoge/SurfaceNext/Meshes/SM_WornSteps\n" +
        "SM_xiwoahf_tier_2|/Game/Fab/Megascans/3D/Historic_Medieval_Farm_Torch_Rusted_xiwoahf/Medium/SM_xiwoahf_tier_2/StaticMeshes/SM_xiwoahf_tier_2\n" +
        "chaoge-fab-pass01|Data/chaoge-fab-pass01.json\n" +
        "threebody-dark-ruins-pass01|Data/threebody-dark-ruins-pass01.json\n" +
        "threebody-guard-pass01|Data/threebody-guard-pass01.json\n";

    private static void Normalize(JsonNode node)
    {
        if (node is JsonArray list)
        {
            foreach (var item in list)
                if (item!=null) Normalize(item);
        }
        else if (node is JsonObject obj)
        {
            foreach (var pair in new List<KeyValuePair<string,JsonNode?>>(obj))
            {
                if (pair.Value is JsonValue v && v.TryGetValue<string>(out var path)
                    && (path.StartsWith("/Game/",StringComparison.Ordinal) || path.StartsWith("/Engine/",StringComparison.Ordinal)))
                {
                    string leaf=path[(path.LastIndexOf('/')+1)..];
                    if (leaf.Length>0 && !leaf.Contains('.')) obj[pair.Key]=path+"."+leaf;
                }
                else if (pair.Value!=null) Normalize(pair.Value);
            }
        }
    }

    private static string Config(JsonElement r) => SceneConfig.Normalize(r);

    private static readonly Dictionary<uint,PreviewEntry> Previews=new();
    private sealed class PreviewEntry { internal bool Active; internal int Index; }

    private static string F(float value) => value.ToString("R", CultureInfo.InvariantCulture);
    private static float N(JsonElement r, string name) => r.GetProperty(name).GetSingle();
    private static float Linear(byte channel)
    {
        float c = channel / 255f;
        return c <= .04045f ? c / 12.92f : MathF.Pow((c + .055f) / 1.055f, 2.4f);
    }

    // One small packet per exposure probe. Distances are in cm, time in seconds.
    private static string Air(JsonElement r)
    {
        int sky=r.GetProperty("index").GetInt32();
        float speed=Math.Clamp(N(r,"speed")/560f,0,1);
        bool wet=r.GetProperty("immersed").GetBoolean();
        float time=N(r,"elapsed");
        float cold=sky==1 && !wet ? .42f+.12f*speed : 0;
        float grit=wet ? 0 : sky switch {2=>.68f,0=>.29f,_=>0};
        if(!wet && (sky==0 || sky==1) && r.TryGetProperty("frostPlain",out var tundra) && tundra.GetBoolean())
        {
            cold=sky==0 ? .27f+.10f*speed : cold;
            grit=sky==0 ? .31f : .42f;
        }
        float shimmer=sky==2 && !wet ? .035f : 0;
        float period=3.75f-1.65f*speed;
        if(r.TryGetProperty("preview",out var v) && v.GetInt32()==4) grit*=1.45f;
        float gust=.72f+.28f*MathF.Sin(time*.66f);
        return string.Join('|', F(cold),F(1/period),F(grit*gust),F(shimmer));
    }

    private const float SecondaryX=.36f, SecondaryY=-.43f, SecondaryZ=.83f;
    private static string Sky(JsonElement r)
    {
        int index = r.GetProperty("index").GetInt32();
        float ux = N(r,"dirX"), uy = N(r,"dirZ"), uz = N(r,"dirY");
        float length = MathF.Sqrt(ux*ux + uy*uy + uz*uz);
        if (length > 1e-8f) { ux/=length; uy/=length; uz/=length; } else ux=uy=uz=0;
        float fx = -ux*.35f, fy = -uy*.35f, fz = -1f;
        float fl = MathF.Sqrt(fx*fx + fy*fy + fz*fz);
        if (fl > 1e-8f) { fx/=fl; fy/=fl; fz/=fl; } else fx=fy=fz=0;
        float sunMul = index switch { 1 => 1.60f, 2 => 1.32f, 3 => 1.50f, _ => 1.45f };
        float sunInt = N(r,"sunIntensity") * sunMul;
        byte sr=(byte)r.GetProperty("sunR").GetInt32(), sg=(byte)r.GetProperty("sunG").GetInt32(), sb=(byte)r.GetProperty("sunB").GetInt32();
        byte hr=(byte)r.GetProperty("hemiR").GetInt32(), hg=(byte)r.GetProperty("hemiG").GetInt32(), hb=(byte)r.GetProperty("hemiB").GetInt32();
        byte fr=(byte)r.GetProperty("fogR").GetInt32(), fg=(byte)r.GetProperty("fogG").GetInt32(), fb=(byte)r.GetProperty("fogB").GetInt32();
        float sunR=Linear(sr), sunG=Linear(sg), sunB=Linear(sb);
        float hemiR=Linear(hr), hemiG=Linear(hg), hemiB=Linear(hb);
        float fogR=Linear(fr), fogG=Linear(fg), fogB=Linear(fb);
        float hemiInt=N(r,"hemiIntensity");
        float fillInt=MathF.Max(.42f, hemiInt*1.82f);
        float skyR=hemiR+(1f-hemiR)*.22f, skyG=hemiG+(1f-hemiG)*.22f, skyB=hemiB+(1f-hemiB)*.22f;
        float skyInt=hemiInt*.92f;
        float fogDensity=Math.Clamp(N(r,"fogDensity")*45f, .004f, .075f);
        if (r.GetProperty("mode").GetString()=="lighting")
        {
            // Light values are linear. Keep the legacy sky query for older receivers.
            // Primary and bounce chroma, skylight, haze, disk, scattering, grade, fade.
            var p=index switch
            {
                1 => (key:1.03f, bounce:.81f, ambient:1.17f, mist:1.03f,
                    disk:1.8f, mie:.0025f, beam:.06f, reach:2200f, bloom:.15f, ev:.31f, seconds:2.1f),
                2 => (key:1.21f, bounce:.64f, ambient:.88f, mist:.75f,
                    disk:.32f, mie:.0065f, beam:.34f, reach:1150f, bloom:.22f, ev:.10f, seconds:1.25f),
                3 => (key:1.12f, bounce:.94f, ambient:1.16f, mist:.79f,
                    disk:.67f, mie:.0032f, beam:.22f, reach:1800f, bloom:.18f, ev:.22f, seconds:1.65f),
                _ => (key:1.08f, bounce:.86f, ambient:1.23f, mist:1.14f,
                    disk:.94f, mie:.0048f, beam:.31f, reach:1500f, bloom:.21f, ev:.20f, seconds:1.8f)
            };
            // Counter-light comes from the opposite horizon, off the sun axis.
            fx=ux*.77f; fy=uy*.77f; fz=-.76f;
            if(index==2)
            {
                // A white-hot core over cooler rock shadows. Keep the amber in the dust.
                sunG=.74f; sunB=.48f;
                hemiR=.55f; hemiG=.64f; hemiB=.78f;
                fogR=.40f; fogG=.26f; fogB=.15f;
            }
            if(index==1)
            {
                hemiR=.13f; hemiG=.25f; hemiB=.56f;
                fogR=.026f; fogG=.061f; fogB=.125f;
            }
            if(index==0) { sunG=.78f; sunB=.56f; }
            // Shadow-only grade keeps direct firelight warm.
            var (red,green,blue,saturation)=index switch
            {
                1 => (.94f,1.11f,1.39f,.58f),
                2 => (1f,1.06f,1.16f,.78f),
                3 => (1f,1.04f,1.12f,.82f),
                _ => (.96f,1f,1.05f,.94f)
            };
            int preview=r.TryGetProperty("preview",out var variant)?variant.GetInt32():0;
            if(index==0 && preview==0 && r.TryGetProperty("frostPlain",out var plain) && plain.GetBoolean())
            {
                sunR=.68f; sunG=.79f; sunB=1f;
                hemiR=.39f; hemiG=.53f; hemiB=.78f;
                // Keep the snowline distinct at kilometre range without changing foreground grading.
                fogR=.049f; fogG=.091f; fogB=.164f;
                p.key=.275f; p.bounce=1.08f; p.ambient=1.24f; p.mist=.70f;
                p.ev=.18f; p.beam=.12f; p.bloom=.14f; p.seconds=2.45f;
                red=.93f; green=1.02f; blue=1.14f; saturation=.76f;
            }
            if(preview==1)
            {
                sunR=1;sunG=.69f;sunB=.42f;sunInt=4.4f;
                fogR=.34f;fogG=.385f;fogB=.46f;fogDensity*=.68f;
                p.ev=.32f;p.disk=.79f;
            }
            if(preview==2) { fogDensity*=.74f; p.bloom=.26f; }
            if(preview>=3)
            {
                // The second emitter has a short shadow range. A third disk contributes diffuse light.
                fx=-SecondaryX;fy=-SecondaryY;fz=-SecondaryZ;
                hemiR=1f;hemiG=.68f;hemiB=.42f;
                fillInt=preview==3?3.8f:4.2f;
                fogDensity*=.36f; p.mie=.0021f; p.beam=.10f; p.ev=-.1f;
                if(preview==4)
                {
                    p.seconds=8f;p.ev=.04f;p.bloom=.29f;
                    sunInt*=1.24f;fogDensity*=1.28f;skyInt*=1.24f;
                }
            }
            float neutral=index==1 ? .07f : .19f;
            return string.Join('|',F(ux),F(uy),F(uz),F(sunR),F(sunG),F(sunB),F(sunInt*p.key),
                F(fx),F(fy),F(fz),F(hemiR),F(hemiG),F(hemiB),F(fillInt*p.bounce),
                F(hemiR+(1-hemiR)*neutral),F(hemiG+(1-hemiG)*neutral),F(hemiB+(1-hemiB)*neutral),F(skyInt*p.ambient),
                F(fogR),F(fogG),F(fogB),F(fogDensity*p.mist),
                F(p.disk),F(p.mie),F(p.beam),F(p.reach),F(p.bloom),F(p.ev),F(p.seconds),F(red),F(green),F(blue),F(saturation));
        }
        return string.Join('|',
            F(ux),F(uy),F(uz),
            F(sunR),F(sunG),F(sunB),F(sunInt),
            F(fx),F(fy),F(fz),
            F(hemiR),F(hemiG),F(hemiB),F(fillInt),
            F(skyR),F(skyG),F(skyB),F(skyInt),
            F(fogR),F(fogG),F(fogB),F(fogDensity));
    }

    private static bool PreviewTry(JsonElement r, out PreviewEntry entry)
    {
        uint key = r.GetProperty("scene").GetUInt32();
        if (!Previews.TryGetValue(key, out entry!))
        {
            if (Previews.Count >= 16) Previews.Clear();
            Previews[key] = entry = new PreviewEntry();
        }
        return true;
    }

    private static string PreviewToggle(JsonElement r)
    {
        PreviewTry(r, out var entry);
        entry.Active = !entry.Active;
        entry.Index = 0;
        string hint = r.TryGetProperty("hint", out var h) && h.ValueKind == JsonValueKind.String ? h.GetString() ?? "" : "";
        string toast = entry.Active ? (hint.Length > 0 ? hint : Loc.Get("SceneConfig.632")) : Loc.Get("SceneRuntime.633");
        return (entry.Active ? "1" : "0") + "|" + toast;
    }

    private static string PreviewNext(JsonElement r)
    {
        PreviewTry(r, out var entry);
        int count = r.GetProperty("count").GetInt32();
        if (!entry.Active || count <= 0) return "-1|";
        entry.Index = (entry.Index + 1) % count;
        JsonElement labels = r.GetProperty("labels");
        string label = entry.Index < labels.GetArrayLength() && labels[entry.Index].ValueKind == JsonValueKind.String
            ? labels[entry.Index].GetString() ?? "" : "";
        string toast = Loc.Get("SceneRuntime.634") + (label.Length > 0 ? label : "?") + Loc.Get("SceneRuntime.635");
        return entry.Index.ToString(CultureInfo.InvariantCulture) + "|" + toast;
    }

    private static string PreviewReset(JsonElement r)
    {
        Previews.Remove(r.GetProperty("scene").GetUInt32());
        return "ok";
    }

    private readonly record struct PortalSample(double At,double Distance,bool Preview);
    // No actor references. A new world clears its own sample; stale worlds expire on the next build.
    private static readonly Dictionary<uint,PortalSample> Samples=new();

    private static string Portal(JsonElement r)
    {
        uint key=r.GetProperty("scene").GetUInt32();
        double distance=r.GetProperty("distance").GetDouble();
        double now=r.GetProperty("now").GetDouble();
        bool preview=r.GetProperty("preview").GetBoolean();
        if (Samples.TryGetValue(key,out var last) && last.Preview==preview &&
            now>=last.At && now-last.At<.1 && Math.Abs(last.Distance-distance)<100)
            return "-1";
        var answer=ResidencyRules.Evaluate(r);
        Samples[key]=new PortalSample(now,distance,preview);
        return answer;
    }

    private static string Guards(JsonElement r)
    {
        bool preview=r.GetProperty("preview").GetBoolean();
        double active=r.GetProperty("active").GetDouble(), preload=r.GetProperty("preload").GetDouble();
        bool near=r.GetProperty("envDistance").GetDouble()<=r.GetProperty("envRadius").GetDouble();
        var result=new System.Text.StringBuilder(near ? "3" : preview ? "2" : "0");
        foreach(var sample in r.GetProperty("guards").EnumerateArray())
        {
            string id=sample[0].GetString()!;
            double distance=sample[1].GetDouble();
            bool pose=preview && id!="CourtKing" && id!="WarehouseWatch";
            bool load=pose || distance<=preload;
            bool show=pose || (load && distance<=active);
            result.Append('|').Append(pose ? '7' : show ? '3' : load ? '1' : '0');
        }
        return result.ToString();
    }

    private static string Expression(JsonElement r)
    {
        float F(string key)=>r.GetProperty(key).GetSingle();
        float gain=r.GetProperty("action").GetString() switch {
            "attack"=>F("attack"),"jog"=>F("jog"),"walk"=>F("walk"),_=>F("idle")
        };
        float brow=Math.Clamp(F("brow")*gain,0,.6f);
        float squint=Math.Clamp(F("squint")*gain,0,.45f);
        float mouth=Math.Clamp(F("mouth")*gain,0,.5f);
        float local=Math.Max(0,F("time"))%Math.Max(1,F("period"));
        float duration=F("duration");
        float blink=local<duration ? Math.Clamp(MathF.Sin(MathF.PI*local/Math.Max(.02f,duration)),0,1) : 0;
        return FormattableString.Invariant($"{gain:R}|{brow:R}|{squint:R}|{mouth:R}|{blink:R}");
    }

    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("mode",out var mode))
        {
            switch(mode.GetString())
            {
                case "manifest":
                    if (Samples.Count>32) Samples.Clear();
                    if (r.TryGetProperty("scene",out var id)) Samples.Remove(id.GetUInt32());
                    return Manifest;
                case "campfire":
                    float radius=r.GetProperty("radius").GetSingle();
                    if (r.GetProperty("active").GetBoolean()) radius*=1.25f;
                    return r.GetProperty("lit").GetBoolean() && r.GetProperty("distance").GetSingle()<=radius ? "1" : "0";
                case "portal": return Portal(r);
                case "guards": return Guards(r);
                case "expression": return Expression(r);
                case "preview":
                    int count=r.GetProperty("count").GetInt32();
                    return count>0 ? ((r.GetProperty("index").GetInt32()+1)%count).ToString(CultureInfo.InvariantCulture) : "-1";
                case "waystones": return string.Join("|",TickRules.Shelters);
                case "secondary": return r.GetProperty("preview").GetInt32()>=3
                    ? string.Join('|',F(SecondaryX),F(SecondaryY),F(SecondaryZ)) : "0|0|0";
                case "air": return Air(r); case "sky": case "lighting": return Sky(r);
                case "previewToggle": return PreviewToggle(r);
                case "previewNext": return PreviewNext(r);
                case "previewReset": return PreviewReset(r);
                case "config": return Config(r);
                default: return "";
            }
        }
        return Build(r);
    }

    // Two stages: prefer the authored palace; schedule the hall only if the asset loaded.
    private static string Build(JsonElement r) =>
        r.TryGetProperty("palaceReady",out var palace)
            ? (palace.GetBoolean() ? "hall" : "gate") +
              "|landmarks|routes|pendulums|fires|pickups|figures|sky|fab|guards|ruins|portrait|opening|dusk"
            : "terrain|detail|apron|water|palace";
}

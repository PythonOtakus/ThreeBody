using System.Globalization;
using System.Text.Json;

namespace ThreeBody.FireRules.Tests;

internal static class AdventureConfigTests
{
    private static string Send(object request)
    {
        using var reply = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(request)));
        return reply.RootElement.GetProperty("result").GetString()!;
    }

    private static double Num(JsonElement root, string name)
    {
        return root.GetProperty(name).GetDouble();
    }

    public static void Run(TestContext t)
    {
        const string op = "gameplay";
        const int protocol = 1;
        t.Check("adventure config starts unloaded", Send(new {op,protocol,rule="adventure",mode="ready"})=="0");

        using (var fallback=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="load",present=false,source=""})))
        {
            var root=fallback.RootElement;
            t.Check("adventure fallback status",root.GetProperty("ok").GetBoolean() && !root.GetProperty("loaded").GetBoolean()
                && root.GetProperty("reason").GetString()=="missing" && root.GetProperty("groups").GetInt32()==0 && root.GetProperty("days").GetInt32()==0);
            t.Check("adventure fallback tuning",Math.Abs(Num(root.GetProperty("tuning"),"shade_hold_seconds")-2.0)<1e-5
                && Math.Abs(Num(root.GetProperty("tuning"),"c_aid_heat_scale")-0.75)<1e-5
                && Math.Abs(Num(root.GetProperty("tuning"),"revive_scrolls_required")-2)<1e-5);
            var points=root.GetProperty("points");
            t.Check("adventure fallback points",Math.Abs(points.GetProperty("c_pre_shade")[0].GetDouble()+281)<1e-5
                && Math.Abs(points.GetProperty("c_pre_shade")[1].GetDouble()-152)<1e-5
                && Math.Abs(points.GetProperty("patrol_climb_to")[0].GetDouble()-613.8)<1e-4
                && points.GetProperty("c_new_sun_ue").GetArrayLength()==3);
            t.Check("adventure fallback gates ice",root.GetProperty("f_gates").GetArrayLength()==2
                && root.GetProperty("ice_zones").GetArrayLength()==2
                && Math.Abs(root.GetProperty("ice_zones")[0].GetProperty("radius_m").GetDouble()-2.6)<1e-5);
        }
        t.Check("adventure ready after load",Send(new {op,protocol,rule="adventure",mode="ready"})=="1");
        t.Check("adventure missing group",Send(new {op,protocol,rule="adventure",mode="count",key="absent"})=="0"
            && Send(new {op,protocol,rule="adventure",mode="line",key="absent",index=0})== "{\"ok\":false}");

        using (var invalid=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="load",present=true,source="{"})))
        {
            t.Check("adventure invalid json fallback",!invalid.RootElement.GetProperty("loaded").GetBoolean()
                && invalid.RootElement.GetProperty("reason").GetString()=="invalid"
                && Math.Abs(Num(invalid.RootElement.GetProperty("tuning"),"shade_hold_seconds")-2.0)<1e-5);
        }

        const string custom = """
        {"tuning":{"shade_hold_seconds":99,"c_aid_heat_scale":0.1,"c_overhead_wait_seconds":0,"ice_crack_seconds":5,
        "lake_soak_seconds":0.1,"lake_trigger_radius_m":1,"lake_zone_radius_m":999,"pendulum_dust_radius_cm":999,
        "revive_scrolls_required":99,"pendulum_fails_for_aid":0,"lake_cool_per_sec":22},
        "points":{"c_pre_shade":[5,6],"c_new_sun":[0,3,4]},
        "f_gates":[{"pendulum":1,"normal":[3,4],"half_width_m":2.2,"range_m":6.5}],
        "ice_zones":[{"x":1,"z":2,"radius_m":99}],
        "dialogues":[{"key":"g","lines":[{"speaker":"甲","text":"一","hold":99},{"text":"二"}]}],
        "soak_days":["a","",3,"b"]}
        """;
        string customReply=Send(new {op,protocol,rule="adventure",mode="load",present=true,source=custom});
        using (var loaded=JsonDocument.Parse(customReply))
        {
            var root=loaded.RootElement;
            var tuning=root.GetProperty("tuning");
            t.Check("adventure custom loaded",root.GetProperty("loaded").GetBoolean() && root.GetProperty("reason").GetString()=="loaded"
                && root.GetProperty("groups").GetInt32()==1 && root.GetProperty("days").GetInt32()==2);
            t.Check("adventure tuning clamps",Math.Abs(Num(tuning,"shade_hold_seconds")-5)<1e-5
                && Math.Abs(Num(tuning,"c_aid_heat_scale")-0.25)<1e-5
                && Math.Abs(Num(tuning,"c_overhead_wait_seconds")-1)<1e-5
                && Math.Abs(Num(tuning,"ice_crack_seconds")-4)<1e-5
                && Math.Abs(Num(tuning,"lake_soak_seconds")-0.8)<1e-5
                && Math.Abs(Num(tuning,"lake_trigger_radius_m")-12)<1e-5
                && Math.Abs(Num(tuning,"lake_zone_radius_m")-260)<1e-5
                && Math.Abs(Num(tuning,"pendulum_dust_radius_cm")-400)<1e-5
                && Math.Abs(Num(tuning,"revive_scrolls_required")-10)<1e-5
                && Math.Abs(Num(tuning,"pendulum_fails_for_aid")-1)<1e-5
                && Math.Abs(Num(tuning,"lake_cool_per_sec")-22)<1e-5
                && Math.Abs(Num(tuning,"c_shade_old_radius_m")-3.2)<1e-5
                && Math.Abs(Num(tuning,"ice_fail_warmth_loss")-8)<1e-5);
            var points=root.GetProperty("points");
            var sun=points.GetProperty("c_new_sun_ue");
            t.Check("adventure points and sun",Math.Abs(points.GetProperty("c_pre_shade")[0].GetDouble()-5)<1e-5
                && Math.Abs(points.GetProperty("c_pre_shade")[1].GetDouble()-6)<1e-5
                && Math.Abs(points.GetProperty("c_shade_old")[0].GetDouble()+295)<1e-5
                && Math.Abs(sun[0].GetDouble())<1e-5 && Math.Abs(sun[1].GetDouble()-0.8)<1e-5 && Math.Abs(sun[2].GetDouble()-0.6)<1e-5);
            var gates=root.GetProperty("f_gates");
            var gate=gates[0];
            t.Check("adventure gates replace and normalize",gates.GetArrayLength()==1
                && gate.GetProperty("pendulum").GetInt32()==1
                && Math.Abs(gate.GetProperty("normal")[0].GetDouble()-0.6)<1e-5
                && Math.Abs(gate.GetProperty("normal")[1].GetDouble()-0.8)<1e-5
                && Math.Abs(gate.GetProperty("half_width_m").GetDouble()-2.2)<1e-5
                && Math.Abs(gate.GetProperty("range_m").GetDouble()-6.5)<1e-5);
            var ice=root.GetProperty("ice_zones");
            t.Check("adventure ice clamp",ice.GetArrayLength()==1
                && Math.Abs(ice[0].GetProperty("x").GetDouble()-1)<1e-5
                && Math.Abs(ice[0].GetProperty("radius_m").GetDouble()-8)<1e-5);
        }

        t.Check("adventure group count",Send(new {op,protocol,rule="adventure",mode="count",key="g"})=="2");
        using (var line=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="line",key="g",index=0})))
        {
            var root=line.RootElement;
            t.Check("adventure line speaker hold clamp",root.GetProperty("ok").GetBoolean()
                && root.GetProperty("speaker").GetString()=="甲" && root.GetProperty("text").GetString()=="一"
                && Math.Abs(root.GetProperty("hold").GetDouble()-9)<1e-5);
        }
        using (var line=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="line",key="g",index=1})))
        {
            var root=line.RootElement;
            t.Check("adventure line default hold",root.GetProperty("ok").GetBoolean()
                && root.GetProperty("speaker").GetString()=="" && root.GetProperty("text").GetString()=="二"
                && Math.Abs(root.GetProperty("hold").GetDouble()-3.6)<1e-4);
        }
        t.Check("adventure line out of range",Send(new {op,protocol,rule="adventure",mode="line",key="g",index=2})=="{\"ok\":false}");
        t.Check("adventure soak days",Send(new {op,protocol,rule="adventure",mode="dayCount"})=="2"
            && Send(new {op,protocol,rule="adventure",mode="dayLine",index=0})=="a"
            && Send(new {op,protocol,rule="adventure",mode="dayLine",index=1})=="b"
            && Send(new {op,protocol,rule="adventure",mode="dayLine",index=2})=="");

        using (var queued=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="enqueueGroup",session="ac-test",snapshot="",key="g",replace=true,start=0})))
        {
            var root=queued.RootElement;
            t.Check("adventure enqueue group",root.GetProperty("ok").GetBoolean()
                && root.GetProperty("count").GetInt32()==2 && root.GetProperty("added").GetInt32()==2
                && root.GetProperty("applied").GetInt32()==1
                && JsonDocument.Parse(root.GetProperty("snapshot").GetString()!).RootElement.GetArrayLength()==2);
        }
        using (var popped=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="pop",session="ac-test",snapshot=""})))
        {
            var root=popped.RootElement;
            t.Check("adventure enqueue line pop",root.GetProperty("ok").GetBoolean()
                && root.GetProperty("speaker").GetString()=="甲" && root.GetProperty("text").GetString()=="一"
                && Math.Abs(root.GetProperty("hold").GetDouble()-9)<1e-5);
        }
        using (var appended=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="enqueueGroup",session="ac-test",snapshot="",key="g",replace=false,start=1})))
        {
            var root=appended.RootElement;
            t.Check("adventure enqueue remainder",root.GetProperty("added").GetInt32()==1 && root.GetProperty("applied").GetInt32()==1
                && root.GetProperty("count").GetInt32()==2);
        }
        using (var missing=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="enqueueGroup",session="ac-test",snapshot="",key="absent",replace=true,start=0})))
        {
            var root=missing.RootElement;
            t.Check("adventure enqueue missing keeps queue",root.GetProperty("added").GetInt32()==0
                && root.GetProperty("applied").GetInt32()==0 && root.GetProperty("count").GetInt32()==2);
        }
        using (var empty=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="enqueueGroup",session="ac-test",snapshot="",key="g",replace=true,start=5})))
        {
            var root=empty.RootElement;
            t.Check("adventure enqueue past end clears",root.GetProperty("added").GetInt32()==0
                && root.GetProperty("applied").GetInt32()==1 && root.GetProperty("count").GetInt32()==0);
        }

        t.Check("traverse interpolates eased path",Traverse(new[]{0f,0f,0f,10f,20f,30f},0f,1f,2f,0f,90f)
            .SequenceEqual(new[]{"1","0.5","0","0","5","10","15","45"}));
        var finish=Traverse(new[]{0f,0f,0f,10f,20f,30f},1.5f,0.5f,2f,0f,90f);
        t.Check("traverse finish near endpoint",finish.Length==8 && finish[0]=="2" && finish[1]=="1" && finish[2]=="1" && finish[3]=="1"
            && Math.Abs(double.Parse(finish[4],CultureInfo.InvariantCulture)-9.999)<0.01
            && Math.Abs(double.Parse(finish[5],CultureInfo.InvariantCulture)-19.998)<0.02
            && Math.Abs(double.Parse(finish[6],CultureInfo.InvariantCulture)-29.997)<0.03
            && Math.Abs(double.Parse(finish[7],CultureInfo.InvariantCulture)-90)<1e-4);

        string? rootDir=null;
        var dir=new DirectoryInfo(AppContext.BaseDirectory);
        while (dir!=null && !File.Exists(Path.Combine(dir.FullName,"ThreeBody.uproject"))) dir=dir.Parent;
        if (dir!=null) rootDir=dir.FullName;
        if (rootDir!=null)
        {
            string source=File.ReadAllText(Path.Combine(rootDir,"Content","Data","threebody-adventure-next.json"));
            using var real=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="load",present=true,source}));
            var root=real.RootElement;
            t.Check("adventure real file loads",root.GetProperty("loaded").GetBoolean()
                && root.GetProperty("groups").GetInt32()==65 && root.GetProperty("days").GetInt32()==8
                && root.GetProperty("f_gates").GetArrayLength()==2 && root.GetProperty("ice_zones").GetArrayLength()==2);
            t.Check("adventure real dialogue",Send(new {op,protocol,rule="adventure",mode="count",key="a_follow"})=="4"
                && Send(new {op,protocol,rule="adventure",mode="dayCount"})=="8"
                && Send(new {op,protocol,rule="adventure",mode="dayLine",index=0}).Length>0);
            using var first=JsonDocument.Parse(Send(new {op,protocol,rule="adventure",mode="line",key="a_follow",index=0}));
            t.Check("adventure real line text",first.RootElement.GetProperty("ok").GetBoolean()
                && first.RootElement.GetProperty("speaker").GetString()=="海人"
                && first.RootElement.GetProperty("text").GetString()!.Contains("我叫海人"));
        }
    }

    private static string[] Traverse(float[] points, float time, float dt, float duration, float yawStart, float yawEnd)
    {
        string reply=Send(new
        {
            op="gameplay",protocol=1,rule="tick",mode="Traverse",
            TraverseKind=1,RiftRoute=0,TraverseTime=time,dt,TraverseDuration=duration,
            bUpperStepDone=false,bPatrolLowDone=false,bPendulumPassed=false,
            yawStart,yawEnd,points
        });
        return reply.Split('|');
    }
}

using System.Globalization;
using System.Text.Json;

namespace ThreeBody.FireRules.Tests;

internal static class BoxVisualTests
{
    public static void Run(TestContext t)
    {
        const string op = "gameplay", rule = "boxtimeline";
        const int protocol = 1;
        static string Send(object request)
        {
            using var json = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(request)));
            return json.RootElement.GetProperty("result").GetString()!;
        }
        static float[] Read(string csv) => csv.Split(',').Select(s => float.Parse(s,CultureInfo.InvariantCulture)).ToArray();
        float[] Pose(int pose, float alpha=1) => Read(Send(new { op, protocol, rule, pose, alpha, clock=0 }));
        float[] Tick(int anim=0, float elapsed=0, int phase=0, float time=0, int applied=0, float delay=0)
        {
            string[] reply = Send(new { op, protocol, rule, camera=false, active=false, delta=.1f, step=6, anim,
                elapsed, duration=1, target=6, phase, time, delay, cooldown=0, press=0, visuals=true, applied, clock=2 }).Split('|');
            t.Check("box visuals frame layout", reply.Length==16);
            return Read(reply[15]);
        }
        static bool Near(float a,float b) => Math.Abs(a-b)<.0001f;
        var first = Pose(1,.5f);
        t.Check("box strap midpoint", first.Length==22 && first[0]==3 && first[1]==4.5f && first[4]==21);
        t.Check("box second strap", Pose(2)[5]==-42);
        t.Check("box brass latch", Pose(3)[7]==82 && Near(Pose(3)[6],6.6f));
        t.Check("box door open", Pose(4)[8]==-94);
        var initial=Pose(0,0);
        var restored=Pose(5);
        t.Check("box loaded sand at rest", initial.Length==92 && restored.Length==92 && initial[22]<restored[22]
            && initial[78]>restored[78] && restored[0]==17);
        var flow=Tick(5,.4f);
        t.Check("box sand in motion", flow.Length==92 && flow[0]==49 && flow[19]==5 && flow[20]==1 && flow[21]==-1);
        for(int layer=0;layer<5;layer++)
        {
            int offset=22+14*layer;
            float floor=13f+layer*14.8f, nozzle=floor+11.4f;
            for(int frame=1;frame<10;frame++)
            {
                var row=Tick(5,frame*.09f);
                float height=row[offset+1]*100;
                float start=row[offset+3]+row[offset+5]*50;
                float end=row[offset+3]-row[offset+5]*50;
                t.Check($"sand tray {layer} frame {frame}", Near(start,nozzle) &&
                    end>=floor+height && end<=floor+height*1.23f &&
                    row[offset+4] is >0 and <.006f && row[offset+9]<.003f &&
                    row[offset+8]<=nozzle && row[offset+8]>=end-.001f);
            }
        }
        var settled=Tick(5,.99f);
        t.Check("box sand completion", settled[0]==17 && settled[19]==0 && settled[20]==0 && settled[21]==1
            && Near(settled[22],restored[22]));
        var replay=Tick(6,.025f);
        var done=Tick(6,.99f);
        t.Check("box replay settles", replay[0]==48 && replay[22]>restored[22] && done[0]==16 && Near(done[22],restored[22]));
        var cold=Tick(phase:1,time:.4f);
        var hot=Tick(phase:2,time:1);
        t.Check("box cold ray peak", cold[10]==2200 && cold[9]==59 && cold[15]==-82 && cold[17]==460);
        t.Check("box warm ray peak", hot[10]==3000 && hot[9]==61 && hot[15]==112 && hot[17]==500);
        var fade=Tick(phase:2,time:3.8f,applied:2);
        t.Check("box warm fade", Math.Abs(fade[10]-1500)<.01f && fade[9]==45);
        var off=Tick(phase:2,time:4.45f,applied:2);
        t.Check("box phase end shuts down rays", off[9]==40 && off[10]==0);
        var transition=Tick(phase:1,time:1.47f,applied:1,delay:.05f);
        t.Check("box second ray transition", transition[9]==61 && transition[10]>0 && transition[10]<3000);
    }
}

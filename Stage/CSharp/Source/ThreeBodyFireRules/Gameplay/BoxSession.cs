#nullable enable
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal sealed class BoxSession
{
    internal int Step, Line, Anim, Target, Phase;
    internal float Cooldown, Lock, Time, Delay, Elapsed, Duration;
    internal BoxSession(JsonElement r)
    {
        Step=r.GetProperty("step").GetInt32();
        Line=r.GetProperty("line").GetInt32();
        Anim=r.GetProperty("anim").GetInt32();
        Phase=r.GetProperty("phase").GetInt32();
        Cooldown=r.GetProperty("cooldown").GetSingle();
        Delay=r.GetProperty("delay").GetSingle();
        Time=r.GetProperty("time").GetSingle();
        Lock=r.GetProperty("lockTime").GetSingle();
        Duration=r.GetProperty("duration").GetSingle();
        Elapsed=r.GetProperty("elapsed").GetSingle();
        Target=r.GetProperty("target").GetInt32();
    }
}

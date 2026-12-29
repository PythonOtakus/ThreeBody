using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class BoxSteps
{
    internal static (int kind, float duration, int target) Animation(int step) =>
        step switch
        {
            0 => (1, 0.55f, 1),
            1 => (2, 0.65f, 2),
            2 => (3, 0.45f, 3),
            3 => (4, 0.95f, 4),
            4 => (5, 2.8f, 5),
            9 => (6, 2.4f, 9),
            _ => (0, 0f, step),
        };

    internal static bool Focus(int step) => step <= 6 || step == 9;

    internal static bool Waiting(float delay, int phase, float time) =>
        delay > 0.05f || (phase == 2 && time < 0.55f);

    private static readonly string[] Goals = {
        "BoxSteps.299",
        "BoxSteps.299",
        "BoxSteps.299",
        "BoxSteps.300",
        "BoxSteps.301",
        "BoxSteps.302",
        "BoxSteps.303",
        "BoxSteps.304",
        "BoxSteps.304",
        "BoxSteps.304",
        "BoxSteps.305",
        "BoxSteps.306",
        "BoxSteps.307",
        "BoxSteps.308",
        "BoxSteps.309",
        "BoxSteps.310",
        "BoxSteps.311",
        "BoxSteps.312",
        "BoxSteps.313",
        "BoxSteps.314",
        "BoxSteps.315",
    };

    private static readonly string[] Hints = {
        "BoxSteps.316",
        "BoxSteps.316",
        "BoxSteps.316",
        "BoxSteps.317",
        "BoxSteps.318",
        "BoxSteps.319",
        "BoxSteps.320",
        "BoxSteps.321",
        "BoxSteps.321",
        "BoxSteps.321",
        "BoxSteps.322",
        "BoxSteps.323",
        "BoxSteps.324",
        "BoxSteps.325",
        "BoxSteps.326",
        "BoxSteps.327",
        "BoxSteps.328",
        "BoxSteps.329",
        "BoxSteps.330",
        "BoxSteps.331",
        "BoxSteps.332",
    };

    private static readonly string[] Lines = {
        "BoxSteps.333",
        "BoxSteps.334",
        "BoxSteps.334",
        "BoxSteps.334",
        "BoxSteps.335",
        "BoxSteps.336",
        "BoxSteps.337",
        "BoxSteps.320",
        "BoxSteps.338",
        "BoxSteps.339",
        "BoxSteps.339",
        "BoxSteps.339",
        "BoxSteps.340",
        "BoxSteps.341",
        "BoxSteps.342",
        "BoxSteps.343",
        "BoxSteps.344",
        "BoxSteps.345",
        "BoxSteps.346",
        "BoxSteps.347",
        "BoxSteps.348",
        "BoxSteps.349",
        "BoxSteps.350",
        "BoxSteps.351",
        "BoxSteps.352",
        "BoxSteps.353",
        "BoxSteps.354",
        "BoxSteps.355",
        "BoxSteps.356",
    };

    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("placement",out var placement) && placement.GetBoolean())
            return r.GetProperty("shelf").GetBoolean() ? "shelf" :
                r.GetProperty("done").GetBoolean() && r.GetProperty("following").GetBoolean() ? "back" : "camp";
        var box=RunSession.Box(r);
        int step = box?.Step ?? r.GetProperty("step").GetInt32();
        int anim = box?.Anim ?? r.GetProperty("anim").GetInt32();
        int phase = box?.Phase ?? r.GetProperty("phase").GetInt32();
        float cooldown = box?.Cooldown ?? r.GetProperty("cooldown").GetSingle();
        bool waiting = Waiting(box?.Delay ?? r.GetProperty("delay").GetSingle(), phase, box?.Time ?? r.GetProperty("time").GetSingle());
        bool busy = cooldown > 0.05f;
        if (step is < 0 or > 9) throw new FormatException("Invalid box step");
        step = Math.Max(2, step); // CG 已卸箱，兼容旧档 0、1。
        if (!r.GetProperty("press").GetBoolean())
        {
            int id = anim != 0 ? (anim is >= 1 and <= 6 ? anim-1 : 6) : step switch
            {
                6 => waiting ? 13 : phase == 2 ? 14 : 15,
                7 => busy ? 16 : 17,
                8 => busy ? 18 : 19,
                9 => 20,
                _ => 7 + step
            };
            return Loc.Get(Goals[id]) + "|" + Loc.Get(Hints[id]);
        }

        int line = box?.Line ?? r.GetProperty("line").GetInt32();
        int toast, journal = -1, next = step, light = 0;
        float seconds, delay = 0, debounce = 0;
        bool focus = false, finish = false;
        (int kind, float duration, int target) motion = (0,0,step);
        if (anim != 0)
        {
            toast = anim is >= 1 and <= 6 ? anim : 7;
            seconds = toast switch { 1 or 2 or 4 => 1.8f, 3 => 1.6f, 5 => 2.4f, 6 => 2f, _ => 1.4f };
        }
        else if (box!=null ? box.Lock>0 : r.GetProperty("locked").GetBoolean()) { toast = 8; seconds = 1f; }
        else
        {
            debounce = 0.22f;
            focus = Focus(step);
            motion = Animation(step);
            switch (step)
            {
                case <= 4:
                    toast = 9 + step;
                    seconds = step == 4 ? 2.8f : step == 3 ? 2.4f : 2f;
                    break;
                case 5:
                    next = 6; light = 1; delay = 1.55f;
                    toast = 14; seconds = 4f; journal = 15;
                    break;
                case 6 when waiting: toast = 16; seconds = 1.6f; break;
                case 6 when phase == 2:
                    next = 7; line = 0; cooldown = 0.35f;
                    toast = 17; seconds = 4.2f; journal = 18;
                    break;
                case 6: light = 2; toast = 19; seconds = 3.4f; break;
                case 7 when busy: toast = 20; seconds = 1.4f; break;
                case 7:
                    toast = journal = 21 + Math.Clamp(line, 0, 3);
                    seconds = 4.8f; cooldown = 0.32f;
                    if (++line >= 4) next = 8;
                    break;
                case 8 when busy: toast = 25; seconds = 1.4f; break;
                case 8:
                    finish = true; next = 9; toast = 26; seconds = 4.8f; journal = 27;
                    break;
                default: toast = 28; seconds = 2.6f; break;
            }
        }
        if (box!=null && debounce>0)
        {
            box.Step=next; box.Line=line; box.Cooldown=cooldown; box.Lock=debounce;
            if (light!=0) { box.Phase=light; box.Delay=delay; box.Time=0; }
            if (motion.kind!=0)
            {
                box.Anim=motion.kind; box.Target=motion.target;
                box.Duration=motion.duration; box.Elapsed=0;
            }
        }
        return FormattableString.Invariant($"{next}|{line}|{cooldown:R}|{light}|{delay:R}|{debounce:R}|{(focus?1:0)}|{motion.kind}|{motion.duration:R}|{motion.target}|{(finish?1:0)}|{seconds:R}|{Loc.Get(Lines[toast])}|{(journal < 0 ? "" : Loc.Get(Lines[journal]))}");
    }
}

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// The HUD may have been rendered before an animation or cooldown changed.
// Recheck the current snapshot at input time. No action mutates a shared state.
internal static class ActionRules
{
    internal static string Evaluate(JsonElement r)
    {
        bool B(string name) => r.GetProperty(name).GetBoolean();
        int I(string name) => r.GetProperty(name).GetInt32();
        double D(string name) => r.GetProperty(name).GetDouble();
        string S(string name) => r.GetProperty(name).GetString() ?? "";
        string kind = S("kind");
        if (kind == "traverse") return FormattableString.Invariant($"{Math.Max(.15, D("seconds")):R}");
        if (kind == "joinDelay") return I("lines") > 1 && D("timer") <= 0 ? "3.2" : "0";
        if (kind == "ignition")
        {
            double warmth = Math.Min(100, D("warmth")+D("bonus"));
            int enqueue = B("seen") ? 0 : 1;
            double delay = enqueue == 1 && I("lines")==0 && D("timer")<=0 ? 2.8 : 0;
            return FormattableString.Invariant($"{warmth:R}|{enqueue}|{delay:R}");
        }
        if (kind == "transition") return Transition(S("event"));
        if (kind == "notice")
        {
            return S("event") switch
            {
                "needWood" => ("2.6" + "|" + Loc.Get("ActionRules.needWood")),
                "sparkFirst" => ("3.2" + "|" + Loc.Get("ActionRules.sparkFirst")),
                "sparkSecond" => ("3.2" + "|" + Loc.Get("ActionRules.sparkSecond")),
                "ignite" => ("5.2" + "|" + Loc.Get("ActionRules.ignite")),
                "ladder" => ("2.0" + "|" + Loc.Get("ActionRules.ladder")),
                "vault" => ("1.8" + "|" + Loc.Get("ActionRules.vault")),
                "climb" => ("1.8" + "|" + Loc.Get("ActionRules.climb")),
                "patrol" => ("1.8" + "|" + Loc.Get("ActionRules.patrol")),
                "blocked" => ("4.0" + "|" + Loc.Get("ActionRules.blocked")),
                "audienceOne" => ("4.4" + "|" + Loc.Get("ActionRules.audienceOne")),
                "audienceTwo" => ("4.4" + "|" + Loc.Get("ActionRules.audienceTwo")),
                "shade" => ("3.2" + "|" + Loc.Get("ActionRules.shade")),
                "lake" => ("3.8" + "|" + Loc.Get("ActionRules.lake")),
                "start" => ("1.8" + "|" + Loc.Get("ActionRules.start")),
                "report" => ("3.4" + "|" + Loc.Get("ActionRules.report")),
                "lowIn" => ("3.0" + "|" + Loc.Get("ActionRules.lowIn")),
                "transit" => ("1.4" + "|" + Loc.Get("ActionRules.transit")),
                "done" => ("2.8" + "|" + Loc.Get("ActionRules.done")),
                "lowOut" => ("3.2" + "|" + Loc.Get("ActionRules.lowOut")),
                "after" => ("2.6" + "|" + Loc.Get("ActionRules.after")),
                "pickScroll" => ("3.2" + "|" + Loc.Get("ActionRules.pickScroll")),
                "transport" => ("4.2" + "|" + Loc.Get("ActionRules.transport")),
                "gate" => ("3.4" + "|" + Loc.Get("ActionRules.gate")),
                "wood" => ("2.4" + "|" + Loc.Format("ActionRules.wood", I("fuel"))),
                "delivery" => ("2.6" + "|" + Loc.Format("ActionRules.delivery", I("delivered"), I("target"))),
                "items" => ("3.2" + "|" + Loc.Format("ActionRules.items", I("need"), I("delivered"))),
                "join" => "4.8|" + S("text"),
                "fallback" => "4.2|" + S("text"),
                "head" => "2.8|" + S("text"),
                "day" => "4.4|" + S("text"),
                _ => "ignore"
            };
        }
        if (kind == "dialogue")
        {
            int count = I("count");
            if (count <= 0)
            {
                string[] fallback = {
                    Loc.Get("ActionRules.235"),
                    Loc.Get("ActionRules.236"),
                    Loc.Get("ActionRules.237"),
                    Loc.Get("ActionRules.238")
                };
                int at = Math.Max(0,I("fallback")) % fallback.Length;
                return $"fallback|{(at+1)%fallback.Length}|{fallback[at]}";
            }
            string key = S("key");
            int index = key == S("previous") ? Math.Clamp(I("cursor"), 0, count-1) : 0;
            bool stars = index+1 == count && key == "e_stars" && !B("done");
            return $"line|{index}|{index+1}|{(stars ? 1 : 0)}";
        }
        if (kind == "warmth" || kind == "warmthLabel")
        {
            float rate = r.TryGetProperty("rate", out var rateElement) && rateElement.TryGetSingle(out float parsedRate) ? parsedRate : 0f;
            int tierCode = r.TryGetProperty("tierCode", out var tierElement) && tierElement.TryGetInt32(out int parsedTier) ? parsedTier : 0;
            string tier = WarmthTier(tierCode), amount = WarmthAmount(rate);
            if (kind == "warmthLabel") return $"{tier} {amount}";
            if (rate <= .05f) return "";
            if (B("other")) return Loc.Get("ActionRules.239") + amount;
            var tips = new List<string>(3);
            string Feature(string name, string tip)
            {
                if (B(name)) return Loc.Get("ActionRules.240");
                tips.Add(tip);
                return Loc.Get("ActionRules.241");
            }
            string back = Feature("back", Loc.Get("ActionRules.242"));
            string crouch = Feature("low", Loc.Get("ActionRules.243"));
            string lee = Feature("lee", Loc.Get("ActionRules.244"));
            return Loc.Format("ActionRules.245", tier, amount, back, crouch, lee)
                + (tips.Count == 0 ? "" : Loc.Get("ActionRules.246") + string.Join(" / ", tips));
        }
        if (B("flying")) return ("toast" + "|" + "2.4" + "|" + Loc.Get("ActionRules.247"));
        if (B("observing")) return ("toast" + "|" + "1.4" + "|" + Loc.Get("ActionRules.248"));
        if (B("traversing")) return ("toast" + "|" + "1.2" + "|" + Loc.Get("ActionRules.249"));
        switch (kind)
        {
            case "None": return ("toast" + "|" + "1.6" + "|" + Loc.Get("ActionRules.250"));
            case "PickWood":
                if (!B("woodAvailable") || I("fuel") >= I("required")) return "ignore";
                return I("fuel")+1 == I("required") ? "full" : "pickup";
            case "IgniteCampfire":
                if (B("lit") || I("index") != 0) return "ignore";
                if (B("striking")) return ("toast" + "|" + "1.4" + "|" + Loc.Get("ActionRules.251"));
                return I("hits") == 0 ? "first" : "strike";
            case "TalkWenwang":
                int targetIndex = I("index");
                if (r.TryGetProperty("voiced",out var voiced) && voiced.ValueKind==JsonValueKind.True &&
                    (targetIndex == 9101 || targetIndex < I("customBase"))) return "ignore";
                if (targetIndex == I("box")) return "box";
                if (targetIndex >= I("customBase"))
                {
                    if (!B("adv") || D("cooldown") > 0) return "ignore";
                    if (targetIndex == 9101 && r.TryGetProperty("phase", out var phase) && phase.GetInt32() == 5 && B("withScroll")) return "ignore";
                    if (targetIndex == 9106 && B("pendulumObserved")) return "ignore";
                    return FormattableString.Invariant($"custom|{D("delay"):R}");
                }
                if (!B("following"))
                    return B("boxDone")
                        ? ("join" + "|" + "a_follow" + "|" + Loc.Get("ActionRules.252"))
                        : ("join" + "|" + "a_box_help" + "|" + Loc.Get("ActionRules.253"));
                return "talk";
            case "ToggleHeadCover":
                return B("covered") ? ("off" + "|" + Loc.Get("ActionRules.254")) : ("on" + "|" + Loc.Get("ActionRules.255"));
            case "OpenPortal":
                if (B("adv")) return "portal";
                return B("low") ? "prophecy" : ("toast" + "|" + "3" + "|" + Loc.Get("ActionRules.lowIn"));
            case "PickScroll": return B("scrollAvailable") ? "pickup" : "ignore";
            case "DeliverScroll": return !B("carrying") ? "ignore" : I("delivered")+1 >= I("target") ? "last" : "delivery";
            case "ReviveFollower": return B("revived") ? "ignore" : B("adv") ? "revive" : "ending";
            case "ObserveStars": return "observe";
            default: return "ignore";
        }
    }

    private static string WarmthTier(int tier) => tier switch
    {
        1 => Loc.Get("FireRulesMath.203"),
        2 => Loc.Get("FireRulesMath.204"),
        3 => Loc.Get("FireRulesMath.205"),
        4 => Loc.Get("FireRulesMath.206"),
        5 => Loc.Get("FireRulesMath.207"),
        _ => Loc.Get("FireRulesMath.208")
    };

    private static string WarmthAmount(float rate)
    {
        if (rate > .05f) return "+" + rate.ToString("0.0", CultureInfo.InvariantCulture) + "/s";
        if (rate < -.05f) return rate.ToString("0.0", CultureInfo.InvariantCulture) + "/s";
        return "±0.0/s";
    }

    // The same transition supplies state deltas, journal, dialogue timing and checkpoint policy.
    // -1 leaves the corresponding field unchanged. This format carries only fixed local text.
    internal static string Transition(string name)
    {
        static string Plan(string journal, string toast, double hold, string group,
            int phase = -1, int carry = -1, int stored = -1, int shelf = -1, int box = -1,
            int lake = -1, int ladder = -1, int observed = -1, int gate = -1, int celebrate = -1,
            int prophecy = -1, int thaw = -1, int revived = -1, int yaw = -1, string sky = "",
            bool moveH = false, bool save = true, double timer = 2.8, string extra = "") =>
            FormattableString.Invariant($"{phase}|{carry}|{stored}|{shelf}|{box}|{lake}|{ladder}|{observed}|{gate}|{celebrate}|{prophecy}|{thaw}|{revived}|{yaw}|{sky}|{(moveH?1:0)}|{(save?1:0)}|{timer:R}|{hold:R}|{group}|{journal}|{extra}|{toast}");

        return name switch
        {
            "handoff" => Plan(Loc.Get("ActionRules.handoff"),
                Loc.Get("ActionRules.257"), 4.8, "c_handoff_done", phase: 5, carry: 1, stored: 0),
            "follower" => Plan(Loc.Get("ActionRules.follower"),
                Loc.Get("ActionRules.259"), 3.8, "", shelf: 1, yaw: 155),
            "store" => Plan(Loc.Get("ActionRules.store"),
                Loc.Get("ActionRules.261"), 4.0, "", box: 1, stored: 1, carry: 0),
            "take" => Plan(Loc.Get("ActionRules.take"),
                Loc.Get("ActionRules.263"), 4.4, "d_lake_retrieve", box: 0, shelf: 0, stored: 0, carry: 1, lake: 3),
            "unlockFoot" => Plan(Loc.Get("ActionRules.unlockFoot"),
                Loc.Get("ActionRules.265"), 4.2, "c_ladder_unlock", ladder: 1),
            "unlockTop" => Plan(Loc.Get("ActionRules.unlockTop"),
                Loc.Get("ActionRules.265"), 4.2, "c_ladder_unlock", ladder: 1),
            "rhythm" => Plan(Loc.Get("ActionRules.rhythm"),
                Loc.Get("ActionRules.268"), 4.8, "f_rhythm_done", observed: 1),
            "permission" => Plan(Loc.Get("ActionRules.permission"),
                Loc.Get("ActionRules.270"), 4.6, "g_report_done", gate: 1),
            "celebrate" => Plan(Loc.Get("ActionRules.celebrate"),
                Loc.Get("ActionRules.272"), 5.0, "h_celebrate", celebrate: 1, sky: "night", extra: Loc.Get("ActionRules.273")),
            "enter" => Plan(Loc.Get("ActionRules.enter"),
                Loc.Get("ActionRules.275"), 3.0, "g_inside_intro", sky: "night", save: false, prophecy: 0, timer: 1.8),
            "exit" => Plan(Loc.Get("ActionRules.exit"),
                Loc.Get("ActionRules.277"), 4.8, "g_exit", sky: "blue", thaw: 1, moveH: true),
            "inspect" => Plan(Loc.Get("ActionRules.inspect"),
                Loc.Get("ActionRules.279"), 3.8, "h_inspect", save: false),
            "revive" => Plan(Loc.Get("ActionRules.revive"),
                Loc.Get("ActionRules.281"), 4.6, "h_revive", revived: 1),
            _ => "ignore"
        };
    }
}

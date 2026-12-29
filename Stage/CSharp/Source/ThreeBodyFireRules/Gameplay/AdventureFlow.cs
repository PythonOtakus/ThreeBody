using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// Maps sampled subsystem replies to ordered native side-effect commands.
internal static partial class AdventureFlow
{
    private static string R(float value) => value.ToString("R", CultureInfo.InvariantCulture);
    private static string I(int value) => value.ToString(CultureInfo.InvariantCulture);
    private static string Str(JsonElement r, string key) =>
        r.TryGetProperty(key, out JsonElement value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? "" : "";
    private static void Add(StringBuilder sb, string command)
    {
        if (sb.Length > 0) sb.Append('\n');
        sb.Append(command);
    }
    private static void SetN(StringBuilder sb, string key, string value) => Add(sb, $"setn|{key}|{value}");
    private static void SetB(StringBuilder sb, string key, bool value) => Add(sb, $"setb|{key}|{(value ? 1 : 0)}");
    private static void Event(StringBuilder sb, string key) => Add(sb, $"ev|{key}");
    private static void Group(StringBuilder sb, string key) => Add(sb, $"grp|{key}|1|0");
    private static void SetS(StringBuilder sb, string key, string value) => Add(sb, $"sets|{key}|{value}");
    private static void Journal(StringBuilder sb, string text) => Add(sb, $"journal|{text}");
    private static void ToToast(StringBuilder sb, float seconds, string text) => Add(sb, $"toast|{R(seconds)}|{text}");

    private static void Notify(StringBuilder sb, string eventName, string text = "",
        double fuel = 0, double delivered = 0, double target = 0, double need = 0)
    {
        string raw;
        try
        {
            raw = ActionRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["kind"] = "notice", ["event"] = eventName, ["text"] = text,
                ["fuel"] = fuel, ["delivered"] = delivered, ["target"] = target, ["need"] = need
            }));
        }
        catch (Exception)
        {
            return;
        }
        if (raw == "ignore") return;
        string[] p = raw.Split('|');
        if (p.Length == 2 && float.TryParse(p[0], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold))
            ToToast(sb, hold, p[1]);
    }

    private static bool ShowKeyLine(StringBuilder sb, string groupKey, int index)
    {
        if (!AdventureConfig.TryGetGroup(groupKey, out List<AdventureLine> lines) ||
            index < 0 || index >= lines.Count) return false;
        AdventureLine line = lines[index];
        string text = Gameplay.Dialogue(line.Speaker, line.Text);
        Journal(sb, text);
        ToToast(sb, line.Hold, text);
        return true;
    }

    private static bool ShowGroupAll(StringBuilder sb, string groupKey)
    {
        if (!AdventureConfig.TryGetGroup(groupKey, out List<AdventureLine> lines) || lines.Count == 0) return false;
        foreach (AdventureLine line in lines) Journal(sb, Gameplay.Dialogue(line.Speaker, line.Text));
        return true;
    }

    internal static string Evaluate(JsonElement r) => Str(r, "mode") switch
    {
        "HeatRecovery" => HeatRecovery(r),
        "FreezeRecovery" => FreezeRecovery(r),
        "TeleportReset" => TeleportReset(r),
        "CarryVisual" => CarryVisual(r),
        "rescue" => ImpactRecovery(r),
        "Rift" => Rift(r),
        "Lake" => Lake(r),
        "Patrol" => Patrol(r),
        "Traverse" => Traverse(r),
        "Overhead" => Overhead(r),
        "Gate" => Gate(r),
        "Frame" => Frame(r),
        "Observe" => Observe(r),
        "RegionArrive" => RegionArrive(r),
        "Transition" => Transition(r),
        "Prophecy" => Prophecy(r),
        "Ending" => Ending(r),
        "Ration" => Ration(r),
        "Join" => Join(r),
        "Talk" => Talk(r),
        "Custom" => Custom(r),
        "ToggleHead" => ToggleHead(r),
        "ObserveStars" => ObserveStars(r),
        "Portal" => Portal(r),
        "PickScroll" => PickScroll(r),
        "DeliverScroll" => DeliverScroll(r),
        "Revive" => Revive(r),
        "PickWood" => PickWood(r),
        "IgniteResult" => IgniteResult(r),
        _ => ""
    };

    private static string PickWood(JsonElement r)
    {
        string press = Str(r, "pressCode");
        if (press is not ("pickup" or "full")) return "";
        int index = GetInt(r, "index");
        float fuelAfter = GetFloat(r, "fuel") + 1f;
        var sb = new StringBuilder();
        Add(sb, "firewood|" + I(index));
        Notify(sb, "wood", "", fuelAfter);
        if (press == "full") Journal(sb, StoryLines.Text("Line077"));
        return sb.ToString();
    }

    private static string IgniteResult(JsonElement r)
    {
        int outcome = GetInt(r, "outcome");
        if (outcome <= 0) return "";
        string press = Str(r, "pressCode");
        var sb = new StringBuilder();
        if (outcome == 1)
        {
            Notify(sb, "needWood");
            return sb.ToString();
        }
        if (outcome == 2)
        {
            Add(sb, "firespark|" + I(GetInt(r, "strikeCount")));
            if (press == "first")
            {
                Notify(sb, "sparkFirst");
                Event(sb, "cue.woodPickup");
            }
            else
            {
                Notify(sb, "sparkSecond");
                Event(sb, "cue.fireStrike");
            }
            return sb.ToString();
        }
        if (outcome != 3) return "";
        float warmth = GetFloat(r, "warmth");
        float bonus = GetFloat(r, "bonus");
        bool seen = GetBool(r, "seen");
        float lineTimer = GetFloat(r, "lineTimer");
        int lines = GetInt(r, "queuedLines");
        string raw;
        try
        {
            raw = ActionRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["kind"] = "ignition", ["warmth"] = warmth, ["bonus"] = bonus,
                ["seen"] = seen, ["timer"] = lineTimer, ["lines"] = lines
            }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] p = raw.Split('|');
        if (p.Length != 3 ||
            !float.TryParse(p[0], NumberStyles.Float, CultureInfo.InvariantCulture, out float gain) ||
            !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float fireDelay) ||
            !float.IsFinite(gain) || !float.IsFinite(fireDelay)) return "";
        Add(sb, "ignitionfx");
        Add(sb, "firelit");
        Add(sb, "vitals|fire|" + R(gain));
        Event(sb, "cue.fireLit");
        Notify(sb, "ignite");
        if (GetBool(r, "hasAdv"))
        {
            if (p[1] == "1")
            {
                Add(sb, "grp|b_fire_lit|0|0");
                SetB(sb, "bBFireLitSeen", true);
                if (fireDelay > 0) SetN(sb, "LineTimer", R(fireDelay));
            }
            Add(sb, "cp|hero");
        }
        return sb.ToString();
    }

    private static string ToggleHead(JsonElement r)
    {
        string press = Str(r, "pressCode");
        string text = Str(r, "text");
        if (press is not ("on" or "off")) return "";
        bool covered = press == "on";
        var sb = new StringBuilder();
        SetB(sb, "bHeadCovered", covered);
        Add(sb, covered ? "sethead|1" : "sethead|0");
        Notify(sb, "head", text);
        return sb.ToString();
    }

    private static string ObserveStars(JsonElement r)
    {
        string gate;
        try
        {
            gate = Gameplay.Dispatch(Request(new Dictionary<string, object?>
            {
                ["rule"] = "observeGate", ["shade"] = GetBool(r, "shade"), ["lake"] = GetInt(r, "lake"),
                ["count"] = GetInt(r, "count"), ["target"] = GetInt(r, "target")
            }));
        }
        catch (Exception)
        {
            return "";
        }
        var sb = new StringBuilder();
        if (gate == "start")
        {
            SetB(sb, "bObserving", true);
            SetN(sb, "ObserveTimer", "0");
        }
        Notify(sb, gate);
        return sb.ToString();
    }

    private static string Portal(JsonElement r)
    {
        float gateTransit = GetFloat(r, "gateTransit");
        string raw;
        try
        {
            raw = PortalRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["mode"] = "press", ["stage"] = GetInt(r, "stage"), ["crouch"] = GetBool(r, "crouch"),
                ["transit"] = GetFloat(r, "transit"), ["cooldown"] = GetFloat(r, "cooldown"),
                ["prophecy"] = GetInt(r, "prophecy")
            }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] parts = raw.Split('|');
        var sb = new StringBuilder();
        if (parts.Length == 0 || parts[0] == "wait") return "";
        string action = parts[0];
        if (action is "enter" or "exit")
        {
            if (parts.Length != 3 || !int.TryParse(parts[1], out int next) || next is < 0 or > 4 ||
                !float.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float delay) ||
                !float.IsFinite(delay) || delay < 0) return "";
            AppendBlock(sb, TransitionFor(action, next, delay, gateTransit));
        }
        else if (action == "advance")
        {
            AppendBlock(sb, ProphecyCommands(GetInt(r, "prophecy"), GetFloat(r, "prophecyCooldown"), GetFloat(r, "prophecyDelay")));
        }
        else
        {
            Notify(sb, action);
        }
        return sb.ToString();
    }

    private static string PickScroll(JsonElement r)
    {
        if (Str(r, "pressCode") != "pickup") return "";
        var sb = new StringBuilder();
        SetB(sb, "bCarryingScroll", true);
        Add(sb, "carryvisual");
        Add(sb, "pickscroll|" + I(GetInt(r, "index")));
        Notify(sb, "pickScroll");
        return sb.ToString();
    }

    private static string DeliverScroll(JsonElement r)
    {
        string press = Str(r, "pressCode");
        if (press is not ("delivery" or "last")) return "";
        int delivered = GetInt(r, "delivered");
        int day = GetInt(r, "day");
        int lines = GetInt(r, "lines");
        float gateTransit = GetFloat(r, "gateTransit");
        string raw;
        try
        {
            raw = EpilogueRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["mode"] = "delivery", ["delivered"] = delivered, ["day"] = day,
                ["lines"] = lines, ["unlocked"] = GetBool(r, "unlocked")
            }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] p = raw.Split('|');
        if (p.Length != 3 || !int.TryParse(p[0], out int count) || count <= delivered ||
            !int.TryParse(p[1], out int dayIndex)) return "";
        var sb = new StringBuilder();
        SetB(sb, "bCarryingScroll", false);
        SetN(sb, "DeliveredScrolls", I(count));
        SetN(sb, "SoakDay", I(count));
        bool unlock = p[2] == "1";
        if (unlock) SetB(sb, "bTransportUnlocked", true);
        Add(sb, "carryvisual");
        string dayLine = "";
        if (dayIndex >= 0 && dayIndex < lines)
        {
            dayLine = AdventureConfig.Evaluate(Request(new Dictionary<string, object?>
            {
                ["mode"] = "dayLine", ["index"] = dayIndex
            }));
            if (!string.IsNullOrEmpty(dayLine)) Journal(sb, dayLine);
        }
        if (unlock)
        {
            Add(sb, "transportvisible");
            Event(sb, "cue.transport");
            Notify(sb, "transport");
        }
        else
        {
            if (!string.IsNullOrEmpty(dayLine)) Notify(sb, "day", dayLine);
            else Notify(sb, "delivery", "", 0, count, 10);
            if (press == "last") Journal(sb, StoryLines.Text("Line085"));
        }
        Add(sb, "cp|hero");
        return sb.ToString();
    }

    private static void PlaceFollowerAtH(StringBuilder sb)
    {
        Add(sb, "followh|-115");
        SetB(sb, "bFollowerAtH", true);
    }

    private static string Revive(JsonElement r)
    {
        if (r.TryGetProperty("pressCode", out var press) && press.GetString() is not ("revive" or "ending")) return "";
        if (r.TryGetProperty("adventure", out var adventure) && !adventure.GetBoolean())
            return "setb|bFollowerRevived|1\n" + EndingCommands();
        string raw;
        try
        {
            raw = RevivalRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["gate"] = GetInt(r, "gate"), ["delivered"] = GetInt(r, "delivered"),
                ["need"] = GetInt(r, "need"), ["stage"] = GetInt(r, "stage"),
                ["cooldown"] = GetFloat(r, "cooldown")
            }));
        }
        catch (Exception)
        {
            return "";
        }
        var sb = new StringBuilder();
        if (raw is "gate" or "items")
        {
            Notify(sb, raw);
            return sb.ToString();
        }
        string[] p = raw.Split('|');
        if (p.Length != 3 || p[0] is not ("inspect" or "revive") ||
            !int.TryParse(p[1], out int stage) || stage is < 1 or > 2 ||
            !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float delay) ||
            !float.IsFinite(delay) || delay < 0) return "";
        SetN(sb, "HReviveCooldown", R(delay));
        SetN(sb, "HReviveStage", I(stage));
        AppendBlock(sb, TransitionFor(p[0], -1, 0f, GetFloat(r, "gateTransit")));
        return sb.ToString();
    }

    private static int GetInt(JsonElement r, string key) =>
        r.TryGetProperty(key, out JsonElement value) && value.TryGetInt32(out int parsed) ? parsed : 0;
    private static bool GetBool(JsonElement r, string key) =>
        r.TryGetProperty(key, out JsonElement value) && value.ValueKind == JsonValueKind.True;
    private static float GetFloat(JsonElement r, string key) =>
        r.TryGetProperty(key, out JsonElement value) && value.TryGetSingle(out float parsed) ? parsed : 0f;
    private static void AppendBlock(StringBuilder sb, string block)
    {
        foreach (string line in block.Split('\n', StringSplitOptions.RemoveEmptyEntries)) Add(sb, line);
    }
    private static string TraverseCommand(int kind, float seconds, float yaw, string anchor) =>
        $"traverse|{I(kind)}|{R(Math.Max(0.15f, seconds))}|{R(yaw)}|{anchor}";

    private static string Custom(JsonElement r)
    {
        int index = GetInt(r, "index");
        float debounce = GetFloat(r, "debounce");
        if (!float.IsFinite(debounce) || debounce < 0) return "";
        float warmth = GetFloat(r, "warmth");
        float gateTransit = GetFloat(r, "gateTransit");
        var sb = new StringBuilder();
        SetN(sb, "PressCooldown", R(debounce));
        switch (index)
        {
            case 9101:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "handoff", ["step"] = GetInt(r, "CHandoffStep")
                }));
                string[] p = raw.Split('|');
                if (p.Length != 3 || !int.TryParse(p[0], out int step) || !int.TryParse(p[1], out int next)) break;
                SetN(sb, "CHandoffStep", I(next));
                ShowKeyLine(sb, "c_handoff", step);
                if (p[2] == "0") Event(sb, "cue.talkAtCamp");
                else AppendBlock(sb, TransitionFor("handoff", -1, 0f, gateTransit));
                break;
            }
            case 9102:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "shelf", ["stage"] = GetInt(r, "LakeStage"),
                    ["follower"] = GetBool(r, "bFollowerOnShelf"), ["box"] = GetBool(r, "bBoxOnShelf")
                }));
                if (raw != "wait") AppendBlock(sb, TransitionFor(raw, -1, 0f, gateTransit));
                break;
            }
            case 9103:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "kindling", ["taken"] = GetBool(r, "bLowerKindlingTaken"), ["warmth"] = warmth
                }));
                if (raw == "wait") break;
                if (float.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out float newWarmth) &&
                    newWarmth >= warmth && newWarmth <= 100f)
                {
                    SetB(sb, "bLowerKindlingTaken", true);
                    Add(sb, "vitals|food|" + R(newWarmth));
                    ShowKeyLine(sb, "c_lower_kindling", 0);
                    Event(sb, "cue.dryWood");
                    Add(sb, "cp|hero");
                }
                break;
            }
            case 9104:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "ladder", ["foot"] = GetFloat(r, "distLadderFoot"),
                    ["top"] = GetFloat(r, "distLadderTop"), ["unlocked"] = GetBool(r, "bLadderUnlocked")
                }));
                if (raw == "wait") break;
                if (raw is "unlockFoot" or "unlockTop")
                {
                    AppendBlock(sb, TransitionFor(raw, -1, 0f, gateTransit));
                    break;
                }
                string[] p = raw.Split('|');
                if (p.Length != 3 || !int.TryParse(p[1], out int kind) || kind is < 1 or > 5 ||
                    !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float heading)) break;
                Add(sb, TraverseCommand(kind, GetFloat(r, "ladderTraverse"), heading, p[0] == "up" ? "ladderTop" : "ladderFoot"));
                Notify(sb, "ladder");
                break;
            }
            case 9105:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "upper", ["stepped"] = GetBool(r, "bUpperStepDone"),
                    ["climbed"] = GetBool(r, "bUpperClimbDone"),
                    ["a"] = GetFloat(r, "distUpper1"), ["b"] = GetFloat(r, "distUpper2")
                }));
                if (raw == "wait") break;
                string[] p = raw.Split('|');
                if (p.Length != 3 || !int.TryParse(p[1], out int kind) || kind is < 1 or > 5 ||
                    !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float heading)) break;
                if (p[0] == "vault")
                {
                    Add(sb, TraverseCommand(kind, GetFloat(r, "vaultTraverse"), heading, "upper1To"));
                    Notify(sb, "vault");
                }
                else if (p[0] == "climb")
                {
                    Add(sb, TraverseCommand(kind, GetFloat(r, "climbTraverse"), heading, "upper2To"));
                    Notify(sb, "climb");
                }
                break;
            }
            case 9106:
                AppendBlock(sb, TransitionFor("rhythm", -1, 0f, gateTransit));
                break;
            case 9107:
            {
                string raw = RouteRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "patrol", ["climbed"] = GetBool(r, "bPatrolClimbDone")
                }));
                string[] p = raw.Split('|');
                if (p.Length != 3 || p[0] != "patrol" || !int.TryParse(p[1], out int kind) || kind is < 1 or > 5 ||
                    !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float heading)) break;
                Add(sb, TraverseCommand(kind, GetFloat(r, "patrolClimb"), heading, "patrolClimbTo"));
                Notify(sb, "patrol");
                break;
            }
            case 9108:
            {
                string raw = EpilogueRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "report", ["passed"] = GetBool(r, "bPendulumPassed"),
                    ["step"] = GetInt(r, "GateReportStep")
                }));
                if (raw == "blocked")
                {
                    Notify(sb, "blocked");
                    break;
                }
                if (raw == "wait") break;
                string[] p = raw.Split('|');
                if (p.Length != 3 || !int.TryParse(p[0], out int step) || step is < 0 or >= 3 ||
                    !int.TryParse(p[1], out int next) || next > 3) break;
                ShowKeyLine(sb, "g_report", step);
                SetN(sb, "GateReportStep", I(next));
                if (p[2] == "1") AppendBlock(sb, TransitionFor("permission", -1, 0f, gateTransit));
                break;
            }
            case 9109:
            {
                string raw = EpilogueRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "celebrate", ["revived"] = GetBool(r, "bFollowerRevived"),
                    ["celebrated"] = GetBool(r, "bCelebrationDone")
                }));
                if (int.TryParse(raw, out int day) && day > 0)
                {
                    SetN(sb, "SoakDay", I(day));
                    AppendBlock(sb, TransitionFor("celebrate", -1, 0f, gateTransit));
                }
                break;
            }
            case 9110:
            {
                string raw = EpilogueRules.Evaluate(Request(new Dictionary<string, object?>
                {
                    ["mode"] = "audienceEvent", ["celebrated"] = GetBool(r, "bCelebrationDone"),
                    ["ended"] = GetBool(r, "bEndingSeen"), ["cooldown"] = GetFloat(r, "FinalAudienceCooldown"),
                    ["step"] = GetInt(r, "FinalAudienceStep")
                }));
                string[] p = raw.Split('|');
                if (p.Length != 6 || !int.TryParse(p[1], out int next) || next is < 0 or > 3 ||
                    !float.TryParse(p[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float delay) ||
                    !float.IsFinite(delay) || delay < 0) break;
                SetN(sb, "FinalAudienceCooldown", R(delay));
                SetN(sb, "FinalAudienceStep", I(next));
                if (!ShowGroupAll(sb, p[3])) Journal(sb, p[5]);
                if (p[4] == "finish") AppendBlock(sb, EndingCommands());
                else Notify(sb, p[4]);
                break;
            }
        }
        return sb.ToString();
    }

    private static string Join(JsonElement r)
    {
        string key = Str(r, "key");
        string fallbackText = Str(r, "fallbackText");
        float lineTimer = r.GetProperty("lineTimer").GetSingle();
        int lineCount = AdventureConfig.TryGetGroup(key, out List<AdventureLine> lines) ? lines.Count : 0;
        string line = fallbackText;
        int cursor = 0;
        if (lineCount > 0)
        {
            line = Gameplay.Dialogue(lines[0].Speaker, lines[0].Text);
            cursor = 1;
        }
        var sb = new StringBuilder();
        SetB(sb, "bCompanionsFollowing", true);
        SetN(sb, "DialogueCursor", "0");
        SetS(sb, "WenwangTalkKey", key);
        SetN(sb, "WenwangTalkCursor", I(cursor));
        Journal(sb, line);
        Notify(sb, "join", line);
        float delay = lineCount > 1 && lineTimer <= 0 ? 3.2f : 0f;
        if (delay > 0)
        {
            Add(sb, $"grp|{key}|0|1");
            SetN(sb, "LineTimer", R(delay));
        }
        return sb.ToString();
    }

    private static string Talk(JsonElement r)
    {
        string key = Str(r, "key");
        int fallbackCursor = r.GetProperty("fallbackCursor").GetInt32();
        string previous = Str(r, "previous");
        int cursor = r.GetProperty("cursor").GetInt32();
        bool done = r.GetProperty("done").GetBoolean();
        int count = AdventureConfig.TryGetGroup(key, out List<AdventureLine> lines) ? lines.Count : 0;
        string raw;
        try
        {
            raw = ActionRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["kind"] = "dialogue", ["count"] = count, ["fallback"] = fallbackCursor,
                ["key"] = key, ["previous"] = previous, ["cursor"] = cursor, ["done"] = done
            }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] p = raw.Split('|');
        var sb = new StringBuilder();
        if (p.Length >= 3 && p[0] == "fallback" &&
            int.TryParse(p[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out int idx))
        {
            SetN(sb, "DialogueCursor", I(idx));
            Journal(sb, p[2]);
            Notify(sb, "fallback", p[2]);
            return sb.ToString();
        }
        if (p.Length != 4 || p[0] != "line" ||
            !int.TryParse(p[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out int lineIdx) ||
            !int.TryParse(p[2], NumberStyles.Integer, CultureInfo.InvariantCulture, out int nextCursor) ||
            lineIdx < 0 || lineIdx >= count || nextCursor < 0 || nextCursor > count) return "";
        if (AdventureConfig.TryGetGroup(key, out List<AdventureLine> group) && lineIdx < group.Count)
        {
            AdventureLine line = group[lineIdx];
            string text = Gameplay.Dialogue(line.Speaker, line.Text);
            Journal(sb, text);
            ToToast(sb, line.Hold, text);
            SetS(sb, "WenwangTalkKey", key);
            SetN(sb, "WenwangTalkCursor", I(nextCursor));
            if (p[3] == "1") Event(sb, "cue.starDialogue");
        }
        return sb.ToString();
    }

    private static JsonElement Request(object value) => JsonSerializer.SerializeToElement(value);

    private static string Transition(JsonElement r)
    {
        string eventName = Str(r, "event");
        int gateNext = r.TryGetProperty("gateNext", out JsonElement gn) ? gn.GetInt32() : -1;
        float gateDelay = r.TryGetProperty("gateDelay", out JsonElement gd) ? gd.GetSingle() : 0f;
        float gateTransit = r.TryGetProperty("gateTransit", out JsonElement gt) ? gt.GetSingle() : 0f;
        return TransitionFor(eventName, gateNext, gateDelay, gateTransit);
    }

    private static string TransitionFor(string eventName, int gateNext, float gateDelay, float gateTransit)
    {
        string raw = ActionRules.Transition(eventName);
        string[] f = raw.Split('|');
        if (f.Length != 23) return "";
        int[] v = new int[14];
        for (int i = 0; i < 14; ++i)
            if (!int.TryParse(f[i], NumberStyles.Integer, CultureInfo.InvariantCulture, out v[i]) || v[i] < -1 || v[i] > 360)
                return "";
        if (!float.TryParse(f[17], NumberStyles.Float, CultureInfo.InvariantCulture, out float timer) ||
            !float.TryParse(f[18], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold) ||
            !float.IsFinite(timer) || !float.IsFinite(hold) || timer < 0 || hold < 0) return "";
        var sb = new StringBuilder();
        if (v[0] >= 0) SetN(sb, "CPhase", I(v[0]));
        if (v[1] >= 0) SetB(sb, "bScrollWithPlayer", v[1] != 0);
        if (v[2] >= 0) SetB(sb, "bScrollStored", v[2] != 0);
        if (v[3] >= 0) SetB(sb, "bFollowerOnShelf", v[3] != 0);
        if (v[4] >= 0) SetB(sb, "bBoxOnShelf", v[4] != 0);
        if (v[5] >= 0) SetN(sb, "LakeStage", I(v[5]));
        if (v[6] >= 0) SetB(sb, "bLadderUnlocked", v[6] != 0);
        if (v[7] >= 0) SetB(sb, "bPendulumObserved", v[7] != 0);
        if (v[8] >= 0) SetN(sb, "GateStage", I(v[8]));
        if (v[9] >= 0) SetB(sb, "bCelebrationDone", v[9] != 0);
        if (gateNext >= 0)
        {
            SetN(sb, "GateStage", I(gateNext));
            SetN(sb, "GateActionCooldown", R(gateDelay));
        }
        if (v[10] >= 0)
        {
            SetN(sb, "ProphecyStage", I(v[10]));
            SetN(sb, "GateTransitTimer", R(gateTransit));
            SetN(sb, "ProphecyCooldown", "0");
        }
        if (v[11] >= 0) SetN(sb, "Thaw", I(v[11]));
        if (v[12] >= 0) SetB(sb, "bFollowerRevived", v[12] != 0);
        if (v[13] >= 0) Add(sb, $"placefollower|{I(v[13])}");
        if (v[1] >= 0 || v[2] >= 0) Add(sb, "carryvisual");
        if (f[14] == "night") Add(sb, "sky|night");
        else if (f[14] == "blue") Add(sb, "sky|blue");
        if (f[15] == "1") PlaceFollowerAtH(sb);
        if (!string.IsNullOrEmpty(f[20])) Journal(sb, f[20]);
        if (!string.IsNullOrEmpty(f[21])) Journal(sb, f[21]);
        if (!string.IsNullOrEmpty(f[22])) ToToast(sb, hold, f[22]);
        if (!string.IsNullOrEmpty(f[19]))
        {
            Group(sb, f[19]);
            SetN(sb, "LineTimer", R(timer));
        }
        if (f[16] == "1") Add(sb, "cp|hero");
        return sb.ToString();
    }

    private static string Prophecy(JsonElement r) => ProphecyCommands(
        r.GetProperty("stage").GetInt32(),
        r.GetProperty("cooldown").GetSingle(),
        r.GetProperty("delay").GetSingle());

    private static string ProphecyCommands(int stage, float cooldown, float delay)
    {
        string raw;
        try
        {
            raw = StoryRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["mode"] = "prophecy", ["stage"] = stage, ["cooldown"] = cooldown, ["delay"] = delay
            }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] parts = raw.Split('|');
        var sb = new StringBuilder();
        if (parts.Length is 3 or 4)
        {
            if (!float.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold) ||
                !float.IsFinite(hold)) return "";
            if (parts.Length == 4 && int.TryParse(parts[3], NumberStyles.Integer, CultureInfo.InvariantCulture, out int gate))
                SetN(sb, "GateStage", I(gate));
            ToToast(sb, hold, parts[2]);
            return sb.ToString();
        }
        if ((parts.Length != 7 && parts.Length != 14) || parts[0] != "advance" ||
            !int.TryParse(parts[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out int next) ||
            !float.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float delayOut) ||
            !float.TryParse(parts[5], NumberStyles.Float, CultureInfo.InvariantCulture, out float holdOut) ||
            !float.TryParse(parts[6], NumberStyles.Float, CultureInfo.InvariantCulture, out float lineTime)) return "";
        int gateOut = 0;
        float lockTime = 0, finalTime = 0, finalHold = 0;
        if (parts.Length == 14 &&
            (!int.TryParse(parts[7], NumberStyles.Integer, CultureInfo.InvariantCulture, out gateOut) ||
             !float.TryParse(parts[8], NumberStyles.Float, CultureInfo.InvariantCulture, out lockTime) ||
             !float.TryParse(parts[10], NumberStyles.Float, CultureInfo.InvariantCulture, out finalTime) ||
             !float.TryParse(parts[13], NumberStyles.Float, CultureInfo.InvariantCulture, out finalHold))) return "";
        SetN(sb, "ProphecyStage", I(next));
        SetN(sb, "ProphecyCooldown", R(delayOut));
        string line = parts[4];
        if (AdventureConfig.TryGetGroup(parts[3], out List<AdventureLine> lines) && lines.Count > 0)
        {
            line = Gameplay.Dialogue(lines[0].Speaker, lines[0].Text);
            Add(sb, $"grp|{parts[3]}|1|1");
            SetN(sb, "LineTimer", R(lineTime));
        }
        Journal(sb, line);
        ToToast(sb, holdOut, line);
        if (parts.Length == 14)
        {
            SetB(sb, "bProphecyComplete", true);
            Journal(sb, parts[11]);
            ToToast(sb, finalHold, parts[12]);
            SetN(sb, "GateStage", I(gateOut));
            SetN(sb, "GateActionCooldown", R(lockTime));
            Group(sb, parts[9]);
            SetN(sb, "LineTimer", R(finalTime));
        }
        return sb.ToString();
    }

    private static string Ending(JsonElement r) => EndingCommands();

    private static string EndingCommands()
    {
        string raw;
        try
        {
            raw = StoryRules.Evaluate(Request(new Dictionary<string, object?> { ["mode"] = "ending" }));
        }
        catch (Exception)
        {
            return "";
        }
        string[] parts = raw.Split('|');
        if (parts.Length != 8 || parts[0] != "night" ||
            !float.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold) ||
            !float.IsFinite(hold)) return "";
        var sb = new StringBuilder();
        SetB(sb, "bEndingSeen", true);
        Add(sb, "sky|night");
        for (int i = 2; i < parts.Length - 1; ++i) Journal(sb, parts[i]);
        ToToast(sb, hold, parts[^1]);
        return sb.ToString();
    }

    private static string Ration(JsonElement r)
    {
        int count = r.GetProperty("count").GetInt32();
        float warmth = r.GetProperty("warmth").GetSingle();
        string raw;
        try
        {
            raw = ChapterRules.Evaluate(Request(new Dictionary<string, object?>
            {
                ["event"] = "eat", ["count"] = count, ["warmth"] = warmth
            }));
        }
        catch (Exception)
        {
            raw = "";
        }
        string[] parts = raw.Split('|');
        var sb = new StringBuilder();
        if (parts.Length != 4 ||
            !int.TryParse(parts[0], NumberStyles.Integer, CultureInfo.InvariantCulture, out int newCount) ||
            !float.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out float newWarmth) ||
            !float.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold) ||
            !float.IsFinite(newWarmth) || !float.IsFinite(hold) || newCount < 0 || newCount > count)
        {
            Event(sb, "cue.rationRetry");
            return sb.ToString();
        }
        SetN(sb, "RationCount", I(newCount));
        Add(sb, "vitals|food|" + R(newWarmth));
        ToToast(sb, hold, parts[3]);
        return sb.ToString();
    }

    private static string Frame(JsonElement r)
    {
        int bits = r.GetProperty("bits").GetInt32();
        var sb = new StringBuilder();
        if ((bits & 2) != 0)
        {
            Event(sb, "cue.boxComplete");
            Add(sb, "cp|hero");
            // Talking before the box already set following, so Join will not run again.
            if (r.TryGetProperty("following",out var joined) && joined.ValueKind==JsonValueKind.True
                && Str(r,"previous")=="a_box_help")
            {
                SetS(sb, "WenwangTalkKey", "a_follow");
                SetN(sb, "WenwangTalkCursor", "0");
                Add(sb, "grp|a_follow|0|0");
                SetN(sb, "LineTimer", "4.2");
            }
        }
        if ((bits & 4) != 0)
        {
            SetS(sb, "WenwangTalkKey", "a_follow");
            SetN(sb, "WenwangTalkCursor", "0");
        }
        return sb.ToString();
    }

    private static string Observe(JsonElement r)
    {
        string decision = Str(r, "decision");
        var sb = new StringBuilder();
        if (decision == "cancel")
        {
            Event(sb, "cue.stopObservation");
        }
        else if (decision == "first")
        {
            Event(sb, "first");
            Event(sb, "cue.firstLight");
            Group(sb, "e_observe_1");
            Add(sb, "cp|hero");
        }
        else if (decision == "complete")
        {
            Event(sb, "complete");
            Event(sb, "cue.secondLight");
            SetB(sb, "bStarDialogDone", false);
            SetS(sb, "WenwangTalkKey", "");
            SetN(sb, "WenwangTalkCursor", "0");
            Group(sb, "e_observe_2");
            Add(sb, "cp|hero");
        }
        return sb.ToString();
    }

    private static string RegionArrive(JsonElement r)
    {
        int phase = r.GetProperty("phase").GetInt32();
        var sb = new StringBuilder();
        Event(sb, "shadeArrival");
        SetB(sb, "bAutoHeatTriggered", true);
        SetB(sb, "bCHeatStarted", true);
        SetN(sb, "CPhase", I(phase));
        SetN(sb, "COverheadTimer", "0");
        SetB(sb, "bCOverheadAnnounced", false);
        SetN(sb, "CNewShadeHold", "0");
        SetN(sb, "ShadeHoldSeconds", "0");
        Add(sb, "cp|preShade");
        Group(sb, "c_arrive");
        Event(sb, "cue.shadeArrive");
        return sb.ToString();
    }

    private static string Traverse(JsonElement r)
    {
        int kind = r.GetProperty("doneKind").GetInt32();
        string raw;
        try
        {
            using JsonDocument story = JsonDocument.Parse(JsonSerializer.Serialize(new Dictionary<string, object?>
            {
                ["mode"] = "finishTraversal",
                ["kind"] = kind
            }));
            raw = StoryRules.Evaluate(story.RootElement);
        }
        catch (Exception)
        {
            return "";
        }
        if (string.IsNullOrEmpty(raw)) return "";
        string[] f = raw.Split('|');
        if (f.Length != 7 || !int.TryParse(f[0], NumberStyles.Integer, CultureInfo.InvariantCulture, out int mask))
            return "";
        var sb = new StringBuilder();
        SetN(sb, "TraverseKind", "0");
        SetN(sb, "TraverseTime", "0");
        SetN(sb, "TraverseDuration", "0");
        if ((mask & 1) != 0) SetB(sb, "bUpperStepDone", true);
        if ((mask & 2) != 0) SetB(sb, "bUpperClimbDone", true);
        if ((mask & 4) != 0) SetB(sb, "bLadderUsed", true);
        if ((mask & 8) != 0) SetB(sb, "bPatrolClimbDone", true);
        if ((mask & 16) != 0) SetB(sb, "bPendulumPassed", true);
        if ((mask & 32) != 0) SetB(sb, "bPatrolTaken", true);
        Journal(sb, f[2]);
        if (float.TryParse(f[4], NumberStyles.Float, CultureInfo.InvariantCulture, out float hold))
            ToToast(sb, hold, f[3]);
        if (!string.IsNullOrEmpty(f[1])) Group(sb, f[1]);
        if (!string.IsNullOrEmpty(f[5])) Journal(sb, f[5]);
        if (!string.IsNullOrEmpty(f[6])) Group(sb, f[6]);
        return sb.ToString();
    }

    private static string Overhead(JsonElement r)
    {
        string sunEvent = Str(r, "sunEvent");
        bool cooldownReady = r.GetProperty("cooldownReady").GetBoolean();
        float timer = r.GetProperty("timer").GetSingle();
        var sb = new StringBuilder();
        if (sunEvent != "block") SetN(sb, "COverheadTimer", R(timer));
        if (sunEvent == "block")
        {
            if (cooldownReady)
            {
                Event(sb, "cue.coolFirst");
                Event(sb, "waitForSun");
            }
        }
        else if (sunEvent == "advance")
        {
            SetB(sb, "bCOverheadAnnounced", true);
            Event(sb, "overhead");
            Event(sb, "cue.sunOverhead");
        }
        return sb.ToString();
    }

    private static string Gate(JsonElement r)
    {
        string result = Str(r, "result");
        var sb = new StringBuilder();
        if (result == "intro")
        {
            Event(sb, "cue.palaceEntered");
        }
        else if (result == "leave")
        {
            Event(sb, "palaceExit");
            PlaceFollowerAtH(sb);
            Event(sb, "cue.palaceLeft");
            Add(sb, "cp|hero");
        }
        return sb.ToString();
    }

    private static string Rift(JsonElement r)
    {
        int bits = r.GetProperty("bits").GetInt32();
        int zone = r.GetProperty("zone").GetInt32();
        bool routeChanged = r.GetProperty("routeChanged").GetBoolean();
        int route = r.GetProperty("route").GetInt32();
        uint mask = r.GetProperty("mask").GetUInt32();
        string iceEvent = Str(r, "iceEvent");
        float iceTimer = r.GetProperty("iceTimer").GetSingle();
        float failWarmth = r.GetProperty("failWarmth").GetSingle();
        bool ambient = r.TryGetProperty("ambient",out var outside) && outside.GetBoolean();
        var sb = new StringBuilder();
        if (routeChanged)
        {
            SetN(sb, "RiftRoute", I(route));
            SetN(sb, "IceZonesCrossed", mask.ToString(CultureInfo.InvariantCulture));
            if (route is >=4 and <=6)
            {
                string line=route switch
                {
                    4=>Loc.Get("AdventureFlow.282"),
                    5=>Loc.Get("AdventureFlow.283"),
                    _=>Loc.Get("AdventureFlow.284")
                };
                Journal(sb,line);
                ToToast(sb,4.2f,line);
                Add(sb,"cp|hero");
            }
        }
        if ((bits & 1) != 0)
        {
            Event(sb, "cue.ledge");
            Add(sb, "cp|upper1");
            Group(sb, "c_upper_1");
        }
        if ((bits & 2) != 0)
        {
            Event(sb, "cue.cliff");
            Add(sb, "cp|upper2");
            Group(sb, "c_upper_done");
        }
        if ((bits & 4) != 0) Add(sb, "cp|lowerDry");
        if ((bits & 8) != 0)
        {
            if ((bits & 16) != 0)
            {
                SetN(sb, "CurrentIceZone", I(zone));
                if(ambient) ToToast(sb,1.5f,Loc.Get("AdventureFlow.285")); else Event(sb, "cue.iceEntry");
            }
            if (iceEvent == "advance")
            {
                SetN(sb, "CurrentIceZone", "-1");
                SetN(sb, "ThinIceTimer", "0");
                if(!ambient) Event(sb, "iceBreak");
                Add(sb, "vitals|ice|" + R(failWarmth));
                if(ambient) ToToast(sb,3f,Loc.Get("AdventureFlow.286")); else Event(sb, (bits & 512) != 0 ? "cue.iceAssist" : "cue.iceBreak");
                SetN(sb, "WetTimer", "24");
                Add(sb, "iceRescue");
                Add(sb, "return");
                return sb.ToString();
            }
            if (iceEvent == "wait") SetN(sb, "ThinIceTimer", R(iceTimer));
        }
        else if ((bits & 32) != 0)
        {
            if ((bits & 64) != 0) Event(sb, "cue.iceCrossed");
            SetN(sb, "CurrentIceZone", "-1");
            SetN(sb, "ThinIceTimer", "0");
            if ((bits & 128) != 0)
            {
                Event(sb, "cue.lowerSafe");
                Add(sb, "cp|lowerDry");
                Group(sb, "c_lower_done");
            }
        }
        if ((bits & 256) != 0)
        {
            Event(sb, "cue.lowerExit");
            Add(sb, "cp|lowerExit");
            Group(sb, "c_lower_done");
        }
        return sb.ToString();
    }

    private static string Lake(JsonElement r)
    {
        int bits = r.GetProperty("bits").GetInt32();
        float cooledHeat = r.GetProperty("cooledHeat").GetSingle();
        string soakEvent = Str(r, "soakEvent");
        float soakTimer = r.GetProperty("soakTimer").GetSingle();
        float wetSeconds = r.GetProperty("wetSeconds").GetSingle();
        var sb = new StringBuilder();
        if ((bits & 1) != 0)
        {
            Event(sb, "shelf");
            Event(sb, "cue.shelf");
            Add(sb, "cp|lakeShelf");
        }
        if ((bits & 10) != 0)
        {
            if ((bits & 2) != 0)
            {
                if ((bits & 4) != 0)
                {
                    Event(sb, "cue.limit");
                    Event(sb, "returnToShelf");
                }
                Add(sb, "tp|shelf");
                Add(sb, "return");
                return sb.ToString();
            }
            if ((bits & 8) != 0 && soakEvent != "paused" && soakEvent != "none")
            {
                Add(sb, "vitals|soak|" + R(cooledHeat));
                if (soakEvent == "advance")
                {
                    SetB(sb, "bLakeSoaked", true);
                    SetN(sb, "LakeSoakTimer", "0");
                    Event(sb, "lakeDone");
                    SetN(sb, "WetTimer", R(wetSeconds));
                    Event(sb, "cue.soakDone");
                    Add(sb, "cp|lakeShelf");
                }
                else if (soakEvent == "wait")
                {
                    SetN(sb, "LakeSoakTimer", R(soakTimer));
                }
            }
        }
        return sb.ToString();
    }

    private static string Patrol(JsonElement r)
    {
        int bits = r.GetProperty("bits").GetInt32();
        bool timerChanged = r.GetProperty("timerChanged").GetBoolean();
        float lowTimer = r.GetProperty("lowTimer").GetSingle();
        var sb = new StringBuilder();
        if (timerChanged) SetN(sb, "PatrolLowTimer", R(lowTimer));
        if ((bits & 1) != 0) Event(sb, "cue.pendulumFirst");
        if ((bits & 2) != 0) Event(sb, "cue.pendulumSecond");
        if ((bits & 4) != 0) Add(sb, "cp|hero");
        if ((bits & 8) != 0)
        {
            Event(sb, "cue.crawl");
            Event(sb, (bits & 16) != 0 ? "cue.patrolDone" : "cue.crawlHint");
            Add(sb, "cp|patrolLow");
        }
        if ((bits & 32) != 0)
        {
            Event(sb, "cue.climbHint");
            Event(sb, "patrolHint");
        }
        if ((bits & 64) != 0) Add(sb, "cp|alcove1");
        if ((bits & 128) != 0) Add(sb, "cp|alcove2");
        return sb.ToString();
    }
}

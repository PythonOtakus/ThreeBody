#nullable enable
#pragma warning disable CS0649
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThreeBody.GameplayRules;

// Authoritative per-run progression state. C++ keeps a read cache for rendering and
// physics sampling and must write through apply/import/cue/chapter instead of mutating
// the cache directly. Field names are the save-slot keys used by RunSlot.
internal sealed class RunStateSession
{
    // State contains value types and immutable strings only.
    internal RunStateSession Copy() => (RunStateSession)MemberwiseClone();

    internal string WenwangTalkKey = "";

    // GameMode scalar run state.
    internal float Thaw;
    internal int RationCount;
    internal bool bCarryingScroll;
    internal int DeliveredScrolls;
    internal bool bHeadCovered;
    internal bool bShadeChallengePassed;
    internal bool bAutoHeatTriggered;
    internal float ShadeHoldSeconds;
    internal int ObserveCount;
    internal bool bObserving;
    internal float ObserveTimer;
    internal int ProphecyStage;
    internal bool bProphecyComplete;
    internal bool bTransportUnlocked;
    internal bool bFollowerRevived;
    internal bool bFollowerAtH;
    internal bool bEndingSeen;
    internal int VisitedMask;
    internal int CurrentRegion = -1;
    internal bool bCompanionsFollowing;
    internal int DialogueCursor;
    internal float PendulumHitCooldown;
    internal float PendulumStreakTimer;
    internal int PendulumHitStreak;

    // AdventureNext FRunState fields (Checkpoint/QueueSnapshot live in RunSession/NarrativeStore).
    internal bool bBoxDoneSeen;
    internal bool bBFireLitSeen;
    internal int WenwangTalkCursor;
    internal float LineTimer;
    internal float PressCooldown;
    internal float ProphecyCooldown;
    internal float GateActionCooldown;
    internal float HReviveCooldown;
    internal float FinalAudienceCooldown;
    internal float HintCooldown;
    internal float CMessageCooldown;
    internal int CPhase;
    internal bool bCHeatStarted;
    internal float COverheadTimer;
    internal bool bCOverheadAnnounced;
    internal float CNewShadeHold;
    internal int CShadeFails;
    internal bool bCAid;
    internal int CHandoffStep;
    internal bool bScrollWithPlayer;
    internal bool bScrollStored;
    internal int RiftRoute;
    internal bool bUpperStepDone;
    internal bool bUpperClimbDone;
    internal bool bLowerIceCleared;
    internal bool bLadderUnlocked;
    internal bool bLadderUsed;
    internal bool bLowerKindlingTaken;
    internal uint IceZonesCrossed;
    internal int CurrentIceZone = -1;
    internal float ThinIceTimer;
    internal int LowerIceFails;
    internal bool bLowerIceAid;
    internal int TraverseKind;
    internal float TraverseTime;
    internal float TraverseDuration;
    internal float TraverseYawStart;
    internal float TraverseYawEnd;
    internal int LakeStage;
    internal bool bFollowerOnShelf;
    internal bool bBoxOnShelf;
    internal bool bLakeSoaked;
    internal float LakeSoakTimer;
    internal int LakeFails;
    internal bool bLakeAid;
    internal float WetTimer;
    internal float LakeZoneWarnCooldown;
    internal bool bStarDialogDone;
    internal bool bPendulumObserved;
    internal bool bPendulumPassed;
    internal int PendulumCrossCount;
    internal bool gate0;
    internal bool gate1;
    internal int gate0Prev;
    internal int gate1Prev;
    internal bool bPatrolLowDone;
    internal bool bPatrolClimbDone;
    internal bool bPatrolTaken;
    internal float PatrolLowTimer;
    internal float PendulumRecentHit;
    internal float PendulumDustCooldown;
    internal int PendulumFails;
    internal bool bPendulumAid;
    internal int GateStage;
    internal int GateReportStep;
    internal float GateTransitTimer;
    internal bool bGateInsideIntroSeen;
    internal int SoakDay;
    internal int HReviveStage;
    internal bool bCelebrationDone;
    internal int FinalAudienceStep;
}

internal static class RunState
{
    private static readonly Dictionary<string, RunStateSession> Active = new(StringComparer.Ordinal);
    private static readonly Dictionary<string, FieldInfo> Fields = BuildFields();

    private static Dictionary<string, FieldInfo> BuildFields()
    {
        var map = new Dictionary<string, FieldInfo>(StringComparer.Ordinal);
        foreach (FieldInfo field in typeof(RunStateSession).GetFields(
                     BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public))
            map[field.Name] = field;
        return map;
    }

    internal static void Close(string id)
    {
        lock (Active) Active.Remove(id);
    }

    internal static RunStateSession? Find(JsonElement r, string property = "stateSession")
    {
        if (!r.TryGetProperty(property, out JsonElement value) || value.ValueKind != JsonValueKind.String)
            return null;
        string? id = value.GetString();
        if (string.IsNullOrEmpty(id)) return null;
        lock (Active) return Active.TryGetValue(id, out RunStateSession? state) ? state : null;
    }

    internal static RunStateSession? Find(string id)
    {
        lock (Active) return Active.TryGetValue(id, out RunStateSession? state) ? state : null;
    }

    private static bool Commit(RunStateSession current, Dictionary<string, object?> patch)
    {
        var candidate = current.Copy();
        foreach (var pair in patch) Fields[pair.Key].SetValue(candidate, pair.Value);
        if (!ValidRange(candidate)) return false;
        foreach (var pair in patch) Fields[pair.Key].SetValue(current, pair.Value);
        return true;
    }

    private static bool TryNumber(JsonElement value, out double number)
    {
        if (value.ValueKind == JsonValueKind.Number && value.TryGetDouble(out number) && double.IsFinite(number))
            return true;
        number = 0;
        return false;
    }

    private static bool TryReadField(FieldInfo field, JsonElement value, out object? parsed)
    {
        parsed = null;
        Type type = field.FieldType;
        if (type == typeof(bool))
        {
            if (value.ValueKind is JsonValueKind.True or JsonValueKind.False)
            {
                parsed = value.GetBoolean();
                return true;
            }
            if (TryNumber(value, out double number) && (number == 0 || number == 1))
            {
                parsed = number == 1;
                return true;
            }
            return false;
        }
        if (type == typeof(int))
        {
            if (TryNumber(value, out double number) && number == Math.Truncate(number) &&
                number >= int.MinValue && number <= int.MaxValue)
            {
                parsed = (int)number;
                return true;
            }
            return false;
        }
        if (type == typeof(uint))
        {
            if (TryNumber(value, out double number) && number == Math.Truncate(number) &&
                number >= 0 && number <= uint.MaxValue)
            {
                parsed = (uint)number;
                return true;
            }
            return false;
        }
        if (type == typeof(float))
        {
            if (TryNumber(value, out double number) && number >= -1e7 && number <= 1e7 &&
                float.IsFinite((float)number))
            {
                parsed = (float)number;
                return true;
            }
            return false;
        }
        if (type == typeof(string))
        {
            if (value.ValueKind == JsonValueKind.String)
            {
                string text = value.GetString() ?? "";
                if (text.Length <= 128)
                {
                    parsed = text;
                    return true;
                }
            }
            return false;
        }
        return false;
    }

    private static bool ValidRange(RunStateSession s)
    {
        static bool In(int value, int min, int max) => value >= min && value <= max;
        static bool NonNegative(float value) => value >= 0f && value <= 1e6f;
        if (!In(s.CPhase, 0, 5) || !In(s.LakeStage, 0, 3) || !In(s.GateStage, 0, 4) ||
            !In(s.RiftRoute, 0, 6) || !In(s.TraverseKind, 0, 5) || !In(s.ProphecyStage, 0, 20) ||
            !In(s.ObserveCount, 0, 99) || !In(s.RationCount, 0, 99) || !In(s.DeliveredScrolls, 0, 999) ||
            !In(s.CShadeFails, 0, 100) || !In(s.LakeFails, 0, 100) || !In(s.PendulumFails, 0, 100) ||
            !In(s.LowerIceFails, 0, 100) || !In(s.PendulumCrossCount, 0, 2) ||
            !In(s.gate0Prev, -1, 1) || !In(s.gate1Prev, -1, 1) ||
            !In(s.VisitedMask, 0, 65535) || !In(s.CurrentRegion, -1, 255) ||
            !In(s.CurrentIceZone, -10, 255) || !In(s.WenwangTalkCursor, 0, 100) ||
            !In(s.DialogueCursor, 0, 100) || !In(s.CHandoffStep, 0, 20) ||
            !In(s.GateReportStep, 0, 20) || !In(s.HReviveStage, 0, 10) ||
            !In(s.FinalAudienceStep, 0, 20) || !In(s.SoakDay, 0, 999) ||
            !In(s.PendulumHitStreak, 0, 100)) return false;
        foreach (FieldInfo field in Fields.Values)
        {
            if (field.FieldType != typeof(float)) continue;
            float value = (float)(field.GetValue(s) ?? 0f);
            // UE yaw is signed. A negative heading is valid even though timers cannot be negative.
            if (field.Name is nameof(s.TraverseYawStart) or nameof(s.TraverseYawEnd))
            {
                if (!float.IsFinite(value) || MathF.Abs(value) > 360f) return false;
            }
            else if (!NonNegative(value)) return false;
        }
        return true;
    }

    private static bool ApplyObject(RunStateSession s, JsonElement fields, bool ignoreUnknown)
    {
        var staged = new Dictionary<string, object?>(StringComparer.Ordinal);
        foreach (JsonProperty property in fields.EnumerateObject())
        {
            if (!Fields.TryGetValue(property.Name, out FieldInfo? field))
            {
                if (ignoreUnknown) continue;
                return false;
            }
            if (!TryReadField(field, property.Value, out object? parsed)) return false;
            staged[property.Name] = parsed;
        }
        return Commit(s, staged);
    }

    private static bool ApplyWrites(RunStateSession s, string writes)
    {
        if (string.IsNullOrEmpty(writes)) return true;
        var fields = new Dictionary<string, object?>(StringComparer.Ordinal);
        foreach (string item in writes.Split(',', StringSplitOptions.RemoveEmptyEntries))
        {
            int split = item.IndexOf('=');
            if (split <= 0) return false;
            string key = item[..split], raw = item[(split + 1)..];
            if (!Fields.TryGetValue(key, out FieldInfo? field)) return false;
            if (field.FieldType == typeof(bool))
            {
                if (raw is not ("1" or "0" or "true" or "True" or "false" or "False")) return false;
                fields[key] = raw is "1" or "true" or "True";
            }
            else if (field.FieldType == typeof(float))
            {
                if (!float.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out float value) ||
                    !float.IsFinite(value)) return false;
                fields[key] = value;
            }
            else if (field.FieldType == typeof(int))
            {
                if (!int.TryParse(raw, NumberStyles.Integer, CultureInfo.InvariantCulture, out int value)) return false;
                fields[key] = value;
            }
            else if (field.FieldType == typeof(uint))
            {
                if (!uint.TryParse(raw, NumberStyles.Integer, CultureInfo.InvariantCulture, out uint value)) return false;
                fields[key] = value;
            }
            else if (field.FieldType == typeof(string))
            {
                fields[key] = raw;
            }
            else return false;
        }
        return Commit(s, fields);
    }

    private static JsonObject SnapshotNode(RunStateSession s)
    {
        var obj = new JsonObject();
        foreach (FieldInfo field in Fields.Values)
        {
            object? value = field.GetValue(s);
            obj[field.Name] = value switch
            {
                bool b => JsonValue.Create(b),
                int i => JsonValue.Create(i),
                uint u => JsonValue.Create(u),
                float f => JsonValue.Create(f),
                string text => JsonValue.Create(text),
                _ => null
            };
        }
        return obj;
    }

    private static JsonObject Ok(RunStateSession s)
    {
        return new JsonObject { ["ok"] = JsonValue.Create(true), ["state"] = SnapshotNode(s) };
    }

    private static string Serialize(JsonObject obj) => obj.ToJsonString();

    private static string Init(JsonElement r)
    {
        string id = r.GetProperty("session").GetString() ?? "";
        if (string.IsNullOrEmpty(id)) return "{\"ok\":false}";
        var state = new RunStateSession();
        if (r.TryGetProperty("fields", out JsonElement fields))
        {
            if (fields.ValueKind != JsonValueKind.Object || !ApplyObject(state, fields, false))
            {
                return "{\"ok\":false}";
            }
        }
        lock (Active) Active[id] = state;
        return Serialize(Ok(state));
    }

    private static string Apply(string id, JsonElement r)
    {
        RunStateSession? state = Find(id);
        if (state == null) return "{\"ok\":false,\"reason\":\"missing\"}";
        if (!r.TryGetProperty("fields", out JsonElement fields) || fields.ValueKind != JsonValueKind.Object)
            return "{\"ok\":false}";
        if (!ApplyObject(state, fields, false)) return "{\"ok\":false}";
        return Serialize(Ok(state));
    }

    private static string Import(string id, JsonElement r)
    {
        if (r.TryGetProperty("state", out JsonElement loaded) && loaded.ValueKind == JsonValueKind.Object)
        {
            var state = new RunStateSession();
            if (!ApplyObject(state, loaded, true))
            {
                return "{\"ok\":false}";
            }
            lock (Active) Active[id] = state;
            return Serialize(Ok(state));
        }
        return "{\"ok\":false}";
    }

    private static string Cue(RunStateSession state, JsonElement r)
    {
        string eventName = r.TryGetProperty("event", out JsonElement ev) && ev.ValueKind == JsonValueKind.String
            ? ev.GetString() ?? "" : "";
        if (eventName.Length == 0) return "{\"ok\":false}";
        string raw;
        try
        {
            using JsonDocument quest = JsonDocument.Parse(JsonSerializer.Serialize(new Dictionary<string, object?>
            {
                ["event"] = eventName
            }));
            raw = QuestEvents.Evaluate(quest.RootElement);
        }
        catch (Exception)
        {
            return "{\"ok\":false}";
        }
        if (raw == "reject") return "{\"ok\":false}";
        string[] parts = raw.Split('|');
        if (parts.Length != 6) return "{\"ok\":false}";
        float seconds = 0;
        if (!float.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out seconds) ||
            !float.IsFinite(seconds)) return "{\"ok\":false}";
        if (!ApplyWrites(state, parts[0])) return "{\"ok\":false}";
        JsonObject reply = Ok(state);
        reply["journal"] = JsonValue.Create(parts[1]);
        reply["extra"] = JsonValue.Create(parts[2]);
        reply["toast"] = JsonValue.Create(parts[3]);
        reply["seconds"] = JsonValue.Create(seconds);
        reply["group"] = JsonValue.Create(parts[5]);
        return Serialize(reply);
    }

    private static string Chapter(RunStateSession state, string id, JsonElement r)
    {
        string eventName = r.TryGetProperty("event", out JsonElement ev) && ev.ValueKind == JsonValueKind.String
            ? ev.GetString() ?? "" : "";
        if (eventName.Length == 0 || eventName == "eat" || eventName == "begin") return "{\"ok\":false}";
        int target = r.TryGetProperty("target", out JsonElement targetElement) &&
                     targetElement.TryGetInt32(out int targetValue) ? targetValue : 0;
        string raw;
        try
        {
            using JsonDocument chapter = JsonDocument.Parse(JsonSerializer.Serialize(new Dictionary<string, object?>
            {
                ["event"] = eventName,
                ["ice"] = state.LowerIceFails,
                ["target"] = target,
                ["session"] = id,
                ["count"] = 0,
                ["warmth"] = 0
            }));
            raw = ChapterRules.Evaluate(chapter.RootElement);
        }
        catch (Exception)
        {
            return "{\"ok\":false}";
        }
        if (string.IsNullOrEmpty(raw)) return "{\"ok\":false}";
        string[] parts = raw.Split('|');
        if (parts.Length != 12) return "{\"ok\":false}";
        int[] ints = new int[12];
        float[] floats = new float[12];
        for (int i = 0; i < 12; ++i)
        {
            if (i is 5 or 6 or 7 or 8 or 10)
            {
                if (!float.TryParse(parts[i], NumberStyles.Float, CultureInfo.InvariantCulture, out floats[i]) ||
                    !float.IsFinite(floats[i])) return "{\"ok\":false}";
            }
            else if (!int.TryParse(parts[i], NumberStyles.Integer, CultureInfo.InvariantCulture, out ints[i]))
                return "{\"ok\":false}";
        }
        var fields = new Dictionary<string, object?>(StringComparer.Ordinal);
        if (ints[0] >= 0) fields["CPhase"] = ints[0];
        if (ints[1] >= 0) fields["LakeStage"] = ints[1];
        if (ints[2] >= 0) fields["GateStage"] = ints[2];
        if (ints[3] >= 0) fields["ObserveCount"] = ints[3];
        if (floats[5] >= 0) fields["Thaw"] = floats[5];
        if (floats[6] >= 0) fields["CMessageCooldown"] = floats[6];
        if (floats[7] >= 0) fields["LakeZoneWarnCooldown"] = floats[7];
        if (floats[8] >= 0) fields["HintCooldown"] = floats[8];
        if (ints[9] >= 0) fields["LowerIceFails"] = ints[9];
        if (floats[10] >= 0) fields["PendulumHitCooldown"] = floats[10];
        if (ints[11] >= 0) fields["bShadeChallengePassed"] = ints[11] != 0;
        if (!Commit(state, fields)) return "{\"ok\":false}";
        JsonObject reply = Ok(state);
        reply["sky"] = JsonValue.Create(ints[4]);
        return Serialize(reply);
    }

    private static string Gate(RunStateSession state, JsonElement r)
    {
        int gate = r.GetProperty("gate").GetInt32();
        if (gate is < 0 or > 1) return "reject";
        if (gate == 0 ? state.gate0 : state.gate1)
            return string.Create(CultureInfo.InvariantCulture, $"{0}|0|{state.PendulumCrossCount}");
        int prev = gate == 0 ? state.gate0Prev : state.gate1Prev;
        (int side, int done) = SwingRules.Cross(
            r.GetProperty("heroX").GetDouble(), r.GetProperty("heroZ").GetDouble(),
            r.GetProperty("pendulumX").GetDouble(), r.GetProperty("pendulumZ").GetDouble(),
            r.GetProperty("normalX").GetDouble(), r.GetProperty("normalZ").GetDouble(),
            r.GetProperty("width").GetDouble(), r.GetProperty("range").GetDouble(),
            prev, r.GetProperty("hit").GetBoolean());
        if (side is < -1 or > 1) return "reject";
        if (gate == 0) state.gate0Prev = side; else state.gate1Prev = side;
        if (done == 1)
        {
            if (gate == 0) state.gate0 = true; else state.gate1 = true;
            ++state.PendulumCrossCount;
        }
        return string.Create(CultureInfo.InvariantCulture, $"{side}|{done}|{state.PendulumCrossCount}");
    }

    private static string Export(RunStateSession s, JsonElement r)
    {
        var merged = new JsonObject();
        if (r.TryGetProperty("external", out JsonElement external) && external.ValueKind == JsonValueKind.Object)
        {
            foreach (JsonProperty property in external.EnumerateObject())
                merged[property.Name] = JsonNode.Parse(property.Value.GetRawText());
        }
        foreach (KeyValuePair<string, JsonNode?> pair in SnapshotNode(s))
            merged[pair.Key] = pair.Value?.DeepClone();
        return Serialize(new JsonObject { ["ok"] = JsonValue.Create(true), ["state"] = merged });
    }

    internal static string Evaluate(JsonElement r)
    {
        string mode = r.TryGetProperty("mode", out JsonElement modeElement) && modeElement.ValueKind == JsonValueKind.String
            ? modeElement.GetString() ?? "" : "";
        string id = r.TryGetProperty("session", out JsonElement idElement) && idElement.ValueKind == JsonValueKind.String
            ? idElement.GetString() ?? "" : "";
        if (mode == "init") return Init(r);
        if (string.IsNullOrEmpty(id)) return "{\"ok\":false}";
        if (mode == "import") return Import(id, r);
        RunStateSession? state = Find(id);
        if (state == null) return "{\"ok\":false,\"reason\":\"missing\"}";
        switch (mode)
        {
            case "snapshot": return Serialize(Ok(state));
            case "export": return Export(state, r);
            case "apply": return Apply(id, r);
            case "cue": return Cue(state, r);
            case "chapter": return Chapter(state, id, r);
            case "frameReset":
            {
                var fields = new Dictionary<string, object?>(StringComparer.Ordinal);
                if (r.TryGetProperty("observe", out JsonElement observe) && observe.ValueKind == JsonValueKind.True)
                {
                    fields["bObserving"] = false;
                    fields["ObserveTimer"] = 0f;
                }
                if (r.TryGetProperty("traverse", out JsonElement traverse) && traverse.ValueKind == JsonValueKind.True)
                {
                    fields["TraverseKind"] = 0;
                    fields["TraverseTime"] = 0f;
                    fields["TraverseDuration"] = 0f;
                }
                if (!Commit(state, fields)) return "{\"ok\":false}";
                return Serialize(Ok(state));
            }
            case "clearGates":
                state.gate0Prev = 0; state.gate1Prev = 0;
                return Serialize(Ok(state));
            case "resetCrossing":
                state.gate0Prev = 0; state.gate1Prev = 0;
                if (!state.bPendulumPassed)
                {
                    state.PendulumCrossCount = 0;
                    state.gate0 = false;
                    state.gate1 = false;
                }
                return Serialize(Ok(state));
            case "gate": return Gate(state, r);
            default: return "{\"ok\":false}";
        }
    }
}

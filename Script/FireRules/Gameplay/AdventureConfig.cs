#nullable enable
using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThreeBody.GameplayRules;

internal sealed class AdventureLine
{
    internal string Speaker = "";
    internal string Text = "";
    internal float Hold = 3.6f;
}

// Owns the normalized A-H adventure data and dialogue groups for the single-player run.
// C++ reads the data file through the UE virtual file system and passes the raw text in.
internal static class AdventureConfig
{
    private sealed class GateDef
    {
        internal int Pendulum;
        internal float Nx, Nz;
        internal float HalfWidthM, RangeM;
    }

    private sealed class IceDef
    {
        internal float X, Z, RadiusM;
    }

    private sealed class Config
    {
        internal bool Loaded;
        internal string Reason = "missing";

        internal float ShadeHoldSeconds = 2f;
        internal float CAidHeatScale = 0.75f;
        internal float CShadeOldRadiusM = 3.2f;
        internal float CShadeNewRadiusM = 3.2f;
        internal float COverheadWaitSeconds = 4.5f;
        internal float COverheadHeatPause = 65f;
        internal float COverheadHeatResume = 50f;
        internal float IceCrackSeconds = 1.5f;
        internal float IceAidExtraSeconds = 0.9f;
        internal float IceFailWarmthLoss = 8f;
        internal float LadderTraverseSeconds = 3.2f;
        internal float VaultTraverseSeconds = 0.85f;
        internal float ClimbTraverseSeconds = 1.05f;
        internal float PatrolClimbSeconds = 0.9f;
        internal float LakeSoakSeconds = 2.8f;
        internal float LakeCoolPerSec = 14f;
        internal float LakeTriggerRadiusM = 26f;
        internal float LakeZoneRadiusM = 175f;
        internal float LakeHeatRateScale = 0.75f;
        internal float WetClothesSeconds = 12f;
        internal float WetDrainScale = 2f;
        internal float PatrolLowHoldSeconds = 0.35f;
        internal float GateTransitSeconds = 2f;
        internal float ProphecyCooldownSeconds = 0.75f;
        internal float PressDebounceSeconds = 0.3f;
        internal float DialogueHoldSeconds = 3.6f;
        internal float PendulumDustRadiusCm = 150f;
        internal float PendulumDustCooldownSeconds = 0.9f;
        internal float CheckpointSampleSeconds = 0.3f;
        internal float ReviveScrollsRequired = 2f;
        internal float PendulumFailsForAid = 2f;

        internal float[] Points = {
            -281f, 152f, -295f, 158f, -303f, 158f, -303f, 158f,
            -262f, 73f, -259.8f, 71.7f, -167f, 16f, -164.8f, 17.4f,
            -117f, 150f, -115f, 145f, -90f, 84f, -154f, 114f, -157f, 103f,
            32f, -23f, 31f, -22f, 34f, -26f,
            416f, -62f, 471f, -106f, 492f, 39f, 611f, 3f, 613.8f, 0.5f
        };

        internal float SunX, SunY, SunZ;
        internal List<GateDef> Gates = new();
        internal List<IceDef> Ice = new();
        internal Dictionary<string, List<AdventureLine>> Groups = new(StringComparer.Ordinal);
        internal List<string> Days = new();
    }

    internal static readonly string[] PointKeys = {
        "c_pre_shade", "c_shade_old", "c_shade_new", "c_handoff",
        "upper_anchor_1", "upper_anchor_1_to", "upper_anchor_2", "upper_anchor_2_to",
        "lower_dry_checkpoint", "lower_kindling", "lower_exit", "ladder_foot", "ladder_top",
        "lake_shelf", "lake_follower", "lake_shallow",
        "f_alcove_1", "f_alcove_2", "patrol_low", "patrol_climb", "patrol_climb_to"
    };

    private static Config? Current;

    private static Config Fallback()
    {
        Config c = new();
        c.SunX = 0.36f; c.SunY = -0.83f; c.SunZ = 0.42f;
        NormalizeVector(ref c.SunX, ref c.SunY, ref c.SunZ);
        c.Gates.Add(new GateDef { Pendulum = 0, Nx = 0f, Nz = 1f, HalfWidthM = 2.6f, RangeM = 8f });
        c.Gates.Add(new GateDef { Pendulum = 2, Nx = 0.6f, Nz = 0.8f, HalfWidthM = 2.8f, RangeM = 8f });
        c.Ice.Add(new IceDef { X = -110f, Z = 133f, RadiusM = 2.6f });
        c.Ice.Add(new IceDef { X = -97f, Z = 101f, RadiusM = 2.6f });
        return c;
    }

    private static void NormalizeVector(ref float x, ref float y, ref float z)
    {
        float length = MathF.Sqrt(x * x + y * y + z * z);
        if (length > 1e-8f) { x /= length; y /= length; z /= length; }
        else { x = 0f; y = 0f; z = 0f; }
    }

    private static void NormalizePlane(ref float x, ref float y)
    {
        float length = MathF.Sqrt(x * x + y * y);
        if (length > 1e-8f) { x /= length; y /= length; }
        else { x = 0f; y = 0f; }
    }

    private static bool TryNumber(JsonElement obj, string name, out double value)
    {
        value = 0;
        if (obj.ValueKind != JsonValueKind.Object || !obj.TryGetProperty(name, out JsonElement field) ||
            field.ValueKind != JsonValueKind.Number || !field.TryGetDouble(out value)) return false;
        return double.IsFinite(value);
    }

    private static void ReadNumber(JsonElement obj, string name, ref float target)
    {
        if (TryNumber(obj, name, out double value)) target = (float)value;
    }

    private static void ReadRounded(JsonElement obj, string name, ref float target)
    {
        if (!TryNumber(obj, name, out double value)) return;
        double limited = Math.Clamp(value, -1e9, 1e9);
        target = (float)Math.Round(limited, MidpointRounding.AwayFromZero);
    }

    private static bool ReadString(JsonElement obj, string name, out string value)
    {
        value = "";
        if (obj.ValueKind != JsonValueKind.Object || !obj.TryGetProperty(name, out JsonElement field) ||
            field.ValueKind != JsonValueKind.String) return false;
        value = field.GetString() ?? "";
        return true;
    }

    private static bool TryPoint(JsonElement obj, string name, out float x, out float z)
    {
        x = 0; z = 0;
        if (obj.ValueKind != JsonValueKind.Object || !obj.TryGetProperty(name, out JsonElement field) ||
            field.ValueKind != JsonValueKind.Array || field.GetArrayLength() < 2) return false;
        JsonElement a = field[0], b = field[1];
        if (a.ValueKind != JsonValueKind.Number || b.ValueKind != JsonValueKind.Number) return false;
        if (!a.TryGetDouble(out double vx) || !b.TryGetDouble(out double vz)) return false;
        if (!double.IsFinite(vx) || !double.IsFinite(vz)) return false;
        x = (float)vx; z = (float)vz;
        return true;
    }

    private static bool TryTuple3(JsonElement field, out float x, out float y, out float z)
    {
        x = 0; y = 0; z = 0;
        if (field.ValueKind != JsonValueKind.Array || field.GetArrayLength() < 3) return false;
        JsonElement a = field[0], b = field[1], c = field[2];
        if (a.ValueKind != JsonValueKind.Number || b.ValueKind != JsonValueKind.Number || c.ValueKind != JsonValueKind.Number) return false;
        if (!a.TryGetDouble(out double vx) || !b.TryGetDouble(out double vy) || !c.TryGetDouble(out double vz)) return false;
        if (!double.IsFinite(vx) || !double.IsFinite(vy) || !double.IsFinite(vz)) return false;
        x = (float)vx; y = (float)vy; z = (float)vz;
        return true;
    }

    private static void ApplyTuning(Config c, JsonElement tuning)
    {
        ReadNumber(tuning, "shade_hold_seconds", ref c.ShadeHoldSeconds);
        ReadNumber(tuning, "c_aid_heat_scale", ref c.CAidHeatScale);
        ReadNumber(tuning, "c_shade_old_radius_m", ref c.CShadeOldRadiusM);
        ReadNumber(tuning, "c_shade_new_radius_m", ref c.CShadeNewRadiusM);
        ReadNumber(tuning, "c_overhead_wait_seconds", ref c.COverheadWaitSeconds);
        ReadNumber(tuning, "c_overhead_heat_pause", ref c.COverheadHeatPause);
        ReadNumber(tuning, "c_overhead_heat_resume", ref c.COverheadHeatResume);
        ReadNumber(tuning, "ice_crack_seconds", ref c.IceCrackSeconds);
        ReadNumber(tuning, "ice_aid_extra_seconds", ref c.IceAidExtraSeconds);
        ReadNumber(tuning, "ice_fail_warmth_loss", ref c.IceFailWarmthLoss);
        ReadNumber(tuning, "ladder_traverse_seconds", ref c.LadderTraverseSeconds);
        ReadNumber(tuning, "vault_traverse_seconds", ref c.VaultTraverseSeconds);
        ReadNumber(tuning, "climb_traverse_seconds", ref c.ClimbTraverseSeconds);
        ReadNumber(tuning, "patrol_climb_seconds", ref c.PatrolClimbSeconds);
        ReadNumber(tuning, "lake_soak_seconds", ref c.LakeSoakSeconds);
        ReadNumber(tuning, "lake_cool_per_sec", ref c.LakeCoolPerSec);
        ReadNumber(tuning, "lake_trigger_radius_m", ref c.LakeTriggerRadiusM);
        ReadNumber(tuning, "lake_zone_radius_m", ref c.LakeZoneRadiusM);
        ReadNumber(tuning, "lake_heat_rate_scale", ref c.LakeHeatRateScale);
        ReadNumber(tuning, "wet_clothes_seconds", ref c.WetClothesSeconds);
        ReadNumber(tuning, "wet_drain_scale", ref c.WetDrainScale);
        ReadNumber(tuning, "patrol_low_hold_seconds", ref c.PatrolLowHoldSeconds);
        ReadNumber(tuning, "gate_transit_seconds", ref c.GateTransitSeconds);
        ReadNumber(tuning, "prophecy_cooldown_seconds", ref c.ProphecyCooldownSeconds);
        ReadNumber(tuning, "press_debounce_seconds", ref c.PressDebounceSeconds);
        ReadNumber(tuning, "dialogue_hold_seconds", ref c.DialogueHoldSeconds);
        ReadNumber(tuning, "pendulum_dust_radius_cm", ref c.PendulumDustRadiusCm);
        ReadNumber(tuning, "pendulum_dust_cooldown_seconds", ref c.PendulumDustCooldownSeconds);
        ReadNumber(tuning, "checkpoint_sample_seconds", ref c.CheckpointSampleSeconds);
        ReadRounded(tuning, "revive_scrolls_required", ref c.ReviveScrollsRequired);
        ReadRounded(tuning, "pendulum_fails_for_aid", ref c.PendulumFailsForAid);
    }

    private static void ApplyPoints(Config c, JsonElement points)
    {
        if (points.ValueKind != JsonValueKind.Object) return;
        for (int i = 0; i < PointKeys.Length; i++)
        {
            if (!TryPoint(points, PointKeys[i], out float x, out float z)) continue;
            c.Points[i * 2] = x;
            c.Points[i * 2 + 1] = z;
        }
        if (points.TryGetProperty("c_new_sun", out JsonElement sun) && TryTuple3(sun, out float sx, out float syUp, out float szSouth))
        {
            c.SunX = sx; c.SunY = szSouth; c.SunZ = syUp;
            NormalizeVector(ref c.SunX, ref c.SunY, ref c.SunZ);
        }
    }

    private static void ApplyGates(Config c, JsonElement gates)
    {
        if (gates.ValueKind != JsonValueKind.Array || gates.GetArrayLength() == 0) return;
        List<GateDef> parsed = new();
        foreach (JsonElement item in gates.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) continue;
            GateDef gate = new();
            float pendulum = 0;
            ReadRounded(item, "pendulum", ref pendulum);
            gate.Pendulum = (int)pendulum;
            float half = gate.HalfWidthM, range = gate.RangeM;
            ReadNumber(item, "half_width_m", ref half);
            ReadNumber(item, "range_m", ref range);
            gate.HalfWidthM = half; gate.RangeM = range;
            if (item.TryGetProperty("normal", out JsonElement normal) && normal.ValueKind == JsonValueKind.Array &&
                normal.GetArrayLength() >= 2 && normal[0].ValueKind == JsonValueKind.Number &&
                normal[1].ValueKind == JsonValueKind.Number &&
                normal[0].TryGetDouble(out double nx) && normal[1].TryGetDouble(out double nz) &&
                double.IsFinite(nx) && double.IsFinite(nz))
            {
                gate.Nx = (float)nx; gate.Nz = (float)nz;
                NormalizePlane(ref gate.Nx, ref gate.Nz);
            }
            else
            {
                gate.Nx = 0f; gate.Nz = 1f;
            }
            parsed.Add(gate);
        }
        if (parsed.Count > 0) c.Gates = parsed;
    }

    private static void ApplyIce(Config c, JsonElement zones)
    {
        if (zones.ValueKind != JsonValueKind.Array || zones.GetArrayLength() == 0) return;
        List<IceDef> parsed = new();
        foreach (JsonElement item in zones.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) continue;
            if (!TryNumber(item, "x", out double x) || !TryNumber(item, "z", out double z) ||
                !TryNumber(item, "radius_m", out double radius)) continue;
            parsed.Add(new IceDef
            {
                X = (float)x,
                Z = (float)z,
                RadiusM = Math.Clamp((float)radius, 1f, 8f)
            });
        }
        if (parsed.Count > 0) c.Ice = parsed;
    }

    private static AdventureLine ParseLine(JsonElement item, float defaultHold)
    {
        AdventureLine line = new();
        line.Hold = defaultHold;
        if (item.ValueKind != JsonValueKind.Object) { line.Hold = Math.Clamp(line.Hold, 0.8f, 9f); return line; }
        if (ReadString(item, "speaker", out string speaker)) line.Speaker = speaker;
        if (ReadString(item, "text", out string text)) line.Text = text;
        if (ReadString(item,"id",out string id) && id.Length>0)
        {
            line.Speaker=Loc.Speaker(id);
            line.Text=Loc.Get(id);
        }
        ReadNumber(item, "hold", ref line.Hold);
        line.Hold = Math.Clamp(line.Hold, 0.8f, 9f);
        return line;
    }

    private static void ApplyGroups(Config c, JsonElement groups)
    {
        c.Groups.Clear();
        if (groups.ValueKind != JsonValueKind.Array) return;
        foreach (JsonElement group in groups.EnumerateArray())
        {
            if (group.ValueKind != JsonValueKind.Object) continue;
            if (!ReadString(group, "key", out string key) || key.Length == 0) continue;
            if (!group.TryGetProperty("lines", out JsonElement lines) || lines.ValueKind != JsonValueKind.Array) continue;
            List<AdventureLine> parsed = new();
            foreach (JsonElement item in lines.EnumerateArray())
            {
                AdventureLine line = ParseLine(item, c.DialogueHoldSeconds);
                if (line.Text.Length > 0) parsed.Add(line);
            }
            if (parsed.Count > 0 && !c.Groups.ContainsKey(key)) c.Groups.Add(key, parsed);
        }
    }

    private static void ApplyDays(Config c, JsonElement days)
    {
        c.Days.Clear();
        if (days.ValueKind != JsonValueKind.Array) return;
        foreach (JsonElement item in days.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.String) continue;
            string text = item.GetString() ?? "";
            if (text.Length > 0) c.Days.Add(text.StartsWith('@') ? Loc.Get(text[1..]) : text);
        }
    }

    private static void ClampTuning(Config c)
    {
        c.ShadeHoldSeconds = Math.Clamp(c.ShadeHoldSeconds, 0.5f, 5f);
        c.CAidHeatScale = Math.Clamp(c.CAidHeatScale, 0.25f, 1f);
        c.CShadeOldRadiusM = Math.Clamp(c.CShadeOldRadiusM, 1f, 8f);
        c.CShadeNewRadiusM = Math.Clamp(c.CShadeNewRadiusM, 1f, 8f);
        c.COverheadWaitSeconds = Math.Clamp(c.COverheadWaitSeconds, 1f, 20f);
        c.IceCrackSeconds = Math.Clamp(c.IceCrackSeconds, 0.6f, 4f);
        c.IceAidExtraSeconds = Math.Clamp(c.IceAidExtraSeconds, 0f, 2f);
        c.LakeSoakSeconds = Math.Clamp(c.LakeSoakSeconds, 0.8f, 8f);
        c.LakeTriggerRadiusM = Math.Clamp(c.LakeTriggerRadiusM, 12f, 60f);
        c.LakeZoneRadiusM = Math.Clamp(c.LakeZoneRadiusM, 80f, 260f);
        c.PendulumDustRadiusCm = Math.Clamp(c.PendulumDustRadiusCm, 0f, 400f);
        c.ReviveScrollsRequired = Math.Clamp(c.ReviveScrollsRequired, 0f, 10f);
        c.PendulumFailsForAid = Math.Clamp(c.PendulumFailsForAid, 1f,5f);
    }

    private static Config Parse(string source, bool present)
    {
        Config c = Fallback();
        c.Loaded = false;
        if (!present || source.Length == 0)
        {
            c.Reason = "missing";
            return c;
        }
        try
        {
            using JsonDocument document = JsonDocument.Parse(source);
            JsonElement root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                c.Reason = "invalid";
                return c;
            }
            if (root.TryGetProperty("tuning", out JsonElement tuning)) ApplyTuning(c, tuning);
            if (root.TryGetProperty("points", out JsonElement points)) ApplyPoints(c, points);
            if (root.TryGetProperty("f_gates", out JsonElement gates)) ApplyGates(c, gates);
            if (root.TryGetProperty("ice_zones", out JsonElement ice)) ApplyIce(c, ice);
            if (root.TryGetProperty("dialogues", out JsonElement groups)) ApplyGroups(c, groups);
            if (root.TryGetProperty("soak_days", out JsonElement days)) ApplyDays(c, days);
            ClampTuning(c);
            c.Loaded = true;
            c.Reason = "loaded";
            return c;
        }
        catch (JsonException)
        {
            c = Fallback();
            c.Reason = "invalid";
            return c;
        }
    }

    private static JsonArray Pair(float x, float z)
    {
        return new JsonArray(JsonValue.Create(x), JsonValue.Create(z));
    }

    private static JsonObject Serialize(Config c)
    {
        JsonObject tuning = new()
        {
            ["shade_hold_seconds"] = JsonValue.Create(c.ShadeHoldSeconds),
            ["c_aid_heat_scale"] = JsonValue.Create(c.CAidHeatScale),
            ["c_shade_old_radius_m"] = JsonValue.Create(c.CShadeOldRadiusM),
            ["c_shade_new_radius_m"] = JsonValue.Create(c.CShadeNewRadiusM),
            ["c_overhead_wait_seconds"] = JsonValue.Create(c.COverheadWaitSeconds),
            ["c_overhead_heat_pause"] = JsonValue.Create(c.COverheadHeatPause),
            ["c_overhead_heat_resume"] = JsonValue.Create(c.COverheadHeatResume),
            ["ice_crack_seconds"] = JsonValue.Create(c.IceCrackSeconds),
            ["ice_aid_extra_seconds"] = JsonValue.Create(c.IceAidExtraSeconds),
            ["ice_fail_warmth_loss"] = JsonValue.Create(c.IceFailWarmthLoss),
            ["ladder_traverse_seconds"] = JsonValue.Create(c.LadderTraverseSeconds),
            ["vault_traverse_seconds"] = JsonValue.Create(c.VaultTraverseSeconds),
            ["climb_traverse_seconds"] = JsonValue.Create(c.ClimbTraverseSeconds),
            ["patrol_climb_seconds"] = JsonValue.Create(c.PatrolClimbSeconds),
            ["lake_soak_seconds"] = JsonValue.Create(c.LakeSoakSeconds),
            ["lake_cool_per_sec"] = JsonValue.Create(c.LakeCoolPerSec),
            ["lake_trigger_radius_m"] = JsonValue.Create(c.LakeTriggerRadiusM),
            ["lake_zone_radius_m"] = JsonValue.Create(c.LakeZoneRadiusM),
            ["lake_heat_rate_scale"] = JsonValue.Create(c.LakeHeatRateScale),
            ["wet_clothes_seconds"] = JsonValue.Create(c.WetClothesSeconds),
            ["wet_drain_scale"] = JsonValue.Create(c.WetDrainScale),
            ["patrol_low_hold_seconds"] = JsonValue.Create(c.PatrolLowHoldSeconds),
            ["gate_transit_seconds"] = JsonValue.Create(c.GateTransitSeconds),
            ["prophecy_cooldown_seconds"] = JsonValue.Create(c.ProphecyCooldownSeconds),
            ["press_debounce_seconds"] = JsonValue.Create(c.PressDebounceSeconds),
            ["dialogue_hold_seconds"] = JsonValue.Create(c.DialogueHoldSeconds),
            ["pendulum_dust_radius_cm"] = JsonValue.Create(c.PendulumDustRadiusCm),
            ["pendulum_dust_cooldown_seconds"] = JsonValue.Create(c.PendulumDustCooldownSeconds),
            ["checkpoint_sample_seconds"] = JsonValue.Create(c.CheckpointSampleSeconds),
            ["revive_scrolls_required"] = JsonValue.Create(c.ReviveScrollsRequired),
            ["pendulum_fails_for_aid"] = JsonValue.Create(c.PendulumFailsForAid)
        };
        JsonObject pointsObject = new();
        for (int i = 0; i < PointKeys.Length; i++)
            pointsObject[PointKeys[i]] = Pair(c.Points[i * 2], c.Points[i * 2 + 1]);
        pointsObject["c_new_sun_ue"] = new JsonArray(
            JsonValue.Create(c.SunX), JsonValue.Create(c.SunY), JsonValue.Create(c.SunZ));

        JsonArray gatesArray = new();
        foreach (GateDef gate in c.Gates)
        {
            gatesArray.Add(new JsonObject
            {
                ["pendulum"] = JsonValue.Create(gate.Pendulum),
                ["normal"] = new JsonArray(JsonValue.Create(gate.Nx), JsonValue.Create(gate.Nz)),
                ["half_width_m"] = JsonValue.Create(gate.HalfWidthM),
                ["range_m"] = JsonValue.Create(gate.RangeM)
            });
        }
        JsonArray iceArray = new();
        foreach (IceDef ice in c.Ice)
        {
            iceArray.Add(new JsonObject
            {
                ["x"] = JsonValue.Create(ice.X),
                ["z"] = JsonValue.Create(ice.Z),
                ["radius_m"] = JsonValue.Create(ice.RadiusM)
            });
        }
        return new JsonObject
        {
            ["ok"] = JsonValue.Create(true),
            ["loaded"] = JsonValue.Create(c.Loaded),
            ["reason"] = JsonValue.Create(c.Reason),
            ["groups"] = JsonValue.Create(c.Groups.Count),
            ["days"] = JsonValue.Create(c.Days.Count),
            ["tuning"] = tuning,
            ["points"] = pointsObject,
            ["f_gates"] = gatesArray,
            ["ice_zones"] = iceArray
        };
    }

    private static string Load(JsonElement r)
    {
        bool present = true;
        if (r.TryGetProperty("present", out JsonElement flag))
            present = flag.ValueKind != JsonValueKind.False;
        string source = "";
        if (r.TryGetProperty("source", out JsonElement text) && text.ValueKind == JsonValueKind.String)
            source = text.GetString() ?? "";
        Current = Parse(source, present);
        return Serialize(Current).ToJsonString();
    }

    private static string LineReply(string key, int index)
    {
        if (Current == null || !Current.Groups.TryGetValue(key, out List<AdventureLine>? lines) ||
            index < 0 || index >= lines.Count)
            return "{\"ok\":false}";
        AdventureLine line = lines[index];
        JsonObject reply = new()
        {
            ["ok"] = JsonValue.Create(true),
            ["speaker"] = JsonValue.Create(line.Speaker),
            ["text"] = JsonValue.Create(line.Text),
            ["hold"] = JsonValue.Create(line.Hold)
        };
        return reply.ToJsonString();
    }

    internal static bool TryGetGroup(string key, out List<AdventureLine> lines)
    {
        if (Current != null && Current.Groups.TryGetValue(key, out List<AdventureLine>? found))
        {
            lines = found;
            return true;
        }
        lines = new List<AdventureLine>();
        return false;
    }

    internal static string Evaluate(JsonElement r)
    {
        string mode = r.TryGetProperty("mode", out JsonElement modeElement) && modeElement.ValueKind == JsonValueKind.String
            ? modeElement.GetString() ?? "" : "";
        if (mode == "load") return Load(r);
        if (mode == "ready") return Current != null ? "1" : "0";
        if (Current == null)
        {
            if (mode == "count" || mode == "dayCount") return "0";
            if (mode == "dayLine") return "";
            return "{\"ok\":false}";
        }
        switch (mode)
        {
            case "count":
            {
                string key = r.TryGetProperty("key", out JsonElement k) && k.ValueKind == JsonValueKind.String ? k.GetString() ?? "" : "";
                return (Current.Groups.TryGetValue(key, out List<AdventureLine>? lines) ? lines.Count : 0)
                    .ToString(System.Globalization.CultureInfo.InvariantCulture);
            }
            case "line":
            {
                string key = r.TryGetProperty("key", out JsonElement k) && k.ValueKind == JsonValueKind.String ? k.GetString() ?? "" : "";
                int index = r.TryGetProperty("index", out JsonElement idx) && idx.TryGetInt32(out int value) ? value : -1;
                return LineReply(key, index);
            }
            case "dayCount":
                return Current.Days.Count.ToString(System.Globalization.CultureInfo.InvariantCulture);
            case "dayLine":
            {
                int index = r.TryGetProperty("index", out JsonElement idx) && idx.TryGetInt32(out int value) ? value : -1;
                return index >= 0 && index < Current.Days.Count ? Current.Days[index] : "";
            }
            default:
                return "{\"ok\":false}";
        }
    }
}

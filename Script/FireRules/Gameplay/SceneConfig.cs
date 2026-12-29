using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThreeBody.GameplayRules;

// Managed ownership for every JSON scene/art config: defaults, validation, clamping,
// filtering and derived resource lists. Native keeps file loading and typed field binding.
internal static class SceneConfig
{
    private static bool TryNum(JsonNode? node, out double value)
    {
        value = 0;
        if (node is not JsonValue v) return false;
        if (v.TryGetValue<double>(out double d)) { value = d; return double.IsFinite(d); }
        if (v.TryGetValue<float>(out float f)) { value = f; return float.IsFinite(f); }
        if (v.TryGetValue<int>(out int i)) { value = i; return true; }
        if (v.TryGetValue<long>(out long l)) { value = l; return true; }
        return false;
    }

    private static string Str(JsonObject? o, string key, string fallback = "")
    {
        if (o == null || !o.TryGetPropertyValue(key, out JsonNode? node) || node is not JsonValue v) return fallback;
        return v.TryGetValue<string>(out string? s) && s != null ? s : fallback;
    }

    private static double Num(JsonObject? o, string key, double fallback) =>
        o != null && o.TryGetPropertyValue(key, out JsonNode? node) && TryNum(node, out double v) ? v : fallback;

    private static int Int(JsonObject? o, string key, int fallback) =>
        (int)Math.Floor(Num(o, key, fallback) + 0.5);

    private static bool Bool(JsonObject? o, string key, bool fallback)
    {
        if (o == null || !o.TryGetPropertyValue(key, out JsonNode? node) || node is not JsonValue v) return fallback;
        if (v.TryGetValue<bool>(out bool b)) return b;
        if (TryNum(node, out double n) && (n == 0 || n == 1)) return n == 1;
        return fallback;
    }

    private static JsonObject? Obj(JsonObject? o, string key) =>
        o != null && o.TryGetPropertyValue(key, out JsonNode? node) ? node as JsonObject : null;

    private static JsonArray? Arr(JsonObject? o, string key) =>
        o != null && o.TryGetPropertyValue(key, out JsonNode? node) ? node as JsonArray : null;

    private static double Clamp(double v, double lo, double hi) => Math.Clamp(v, lo, hi);

    private static JsonArray Vector(JsonObject? o, string key, double[] fallback, double lo = -1e12, double hi = 1e12)
    {
        double[] v = { fallback[0], fallback[1], fallback[2] };
        JsonArray? a = Arr(o, key);
        if (a != null && a.Count >= 3 && TryNum(a[0], out double x) && TryNum(a[1], out double y) && TryNum(a[2], out double z))
        {
            v[0] = x; v[1] = y; v[2] = z;
        }
        return new JsonArray(Clamp(v[0], lo, hi), Clamp(v[1], lo, hi), Clamp(v[2], lo, hi));
    }

    private static bool TryVector(JsonObject? o, string key, out double[] value)
    {
        value = new double[3];
        JsonArray? a = Arr(o, key);
        if (a == null || a.Count < 3 || !TryNum(a[0], out value[0]) || !TryNum(a[1], out value[1]) || !TryNum(a[2], out value[2]))
            return false;
        return true;
    }

    private static JsonArray Color(JsonObject? o, string key, double[] fallback, double maxChannel = 2.5)
    {
        double r = fallback[0], g = fallback[1], b = fallback[2], a = fallback.Length >= 4 ? fallback[3] : 1.0;
        JsonArray? src = Arr(o, key);
        if (src != null && src.Count >= 3 && TryNum(src[0], out double x) && TryNum(src[1], out double y) && TryNum(src[2], out double z))
        {
            r = x; g = y; b = z;
            if (src.Count >= 4 && TryNum(src[3], out double alpha)) a = alpha;
            else a = 1.0;
        }
        return new JsonArray(Clamp(r, 0, maxChannel), Clamp(g, 0, maxChannel), Clamp(b, 0, maxChannel), Clamp(a, 0, 2.0));
    }

    private static void NormalizePaths(JsonNode? node)
    {
        if (node is JsonArray list)
        {
            foreach (JsonNode? item in list) if (item != null) NormalizePaths(item);
        }
        else if (node is JsonObject obj)
        {
            foreach (var pair in new List<KeyValuePair<string, JsonNode?>>(obj))
            {
                if (pair.Value is JsonValue v && v.TryGetValue<string>(out string? path) && path != null &&
                    (path.StartsWith("/Game/", StringComparison.Ordinal) || path.StartsWith("/Engine/", StringComparison.Ordinal)))
                {
                    int slash = path.LastIndexOf('/');
                    string leaf = slash >= 0 ? path[(slash + 1)..] : path;
                    if (leaf.Length > 0 && !leaf.Contains('.')) obj[pair.Key] = path + "." + leaf;
                }
                else if (pair.Value != null) NormalizePaths(pair.Value);
            }
        }
    }

    private static JsonObject Scalars(JsonObject? parent, string key)
    {
        var result = new JsonObject();
        JsonObject? source = Obj(parent, key);
        if (source == null) return result;
        foreach (var pair in source)
            if (TryNum(pair.Value, out double v)) result[pair.Key] = v;
        return result;
    }

    private static JsonObject Vectors(JsonObject? parent, string key)
    {
        var result = new JsonObject();
        JsonObject? source = Obj(parent, key);
        if (source == null) return result;
        foreach (var pair in source)
        {
            if (pair.Value is not JsonArray a || a.Count < 3 ||
                !TryNum(a[0], out double x) || !TryNum(a[1], out double y) || !TryNum(a[2], out double z)) continue;
            double alpha = a.Count >= 4 && TryNum(a[3], out double w) ? w : 1.0;
            result[pair.Key] = new JsonArray(Clamp(x, 0, 2.5), Clamp(y, 0, 2.5), Clamp(z, 0,2.5), Clamp(alpha, 0, 2.0));
        }
        return result;
    }

    internal static string Normalize(JsonElement r)
    {
        string section = r.TryGetProperty("section", out JsonElement sec) && sec.ValueKind == JsonValueKind.String
            ? sec.GetString() ?? "" : "";
        bool present = !r.TryGetProperty("present", out JsonElement pres) ||
                       (pres.ValueKind == JsonValueKind.True);
        string source = r.TryGetProperty("source", out JsonElement src) && src.ValueKind == JsonValueKind.String
            ? src.GetString() ?? "" : "";
        JsonObject? root = null;
        string reason = source.Length == 0 || !present ? "missing" : "loaded";
        if (reason == "loaded")
        {
            try
            {
                root = JsonNode.Parse(source) as JsonObject;
                if (root != null) NormalizePaths(root);
                else reason = "invalid";
            }
            catch (Exception)
            {
                root = null;
                reason = "invalid";
            }
        }
        if (section == "portrait") return Portrait(root, reason);
        if (section == "hero-next") return HeroNext(root, reason);
        if (section == "pendulum") return Pendulum(root, reason);
        if (root == null) return "invalid";
        switch (section)
        {
            case "guards": return Guards(root, r);
            case "fab": return Fab(root);
            case "ruins": return Ruins(root);
            default: return root.ToJsonString();
        }
    }

    private static string Pendulum(JsonObject? root, string reason)
    {
        root ??= new JsonObject();
        JsonObject assetsIn = Obj(root, "assets") ?? new JsonObject();
        var assets = new JsonObject();
        string[] assetKeys = { "bob", "towerA", "towerB", "lintel", "swingRig", "pulley", "anchor", "pullRopeShort", "pullRopeLong" };
        bool allPaths = true;
        foreach (string key in assetKeys)
        {
            string path = Str(assetsIn, key);
            assets[key] = path;
            if (path.Length == 0) allPaths = false;
        }
        JsonObject nominalIn = Obj(root, "nominal") ?? new JsonObject();
        var nominal = new JsonObject
        {
            ["height_m"] = Math.Max(1.0, Num(nominalIn, "height_m", 20.0)),
            ["tower_height_m"] = Math.Max(1.0, Num(nominalIn, "tower_height_m", 20.9)),
            ["tower_x_factor"] = Num(nominalIn, "tower_x_factor", 0.28),
            ["lintel_bottom_m"] = Num(nominalIn, "lintel_bottom_m", 0.10)
        };
        JsonObject workerIn = Obj(root, "worker") ?? new JsonObject();
        var worker = new JsonObject
        {
            ["rope_exit_top_m"] = Clamp(Num(workerIn, "rope_exit_top_m", 1.343), 0.5, 3.0),
            ["pull_rope_short_m"] = Math.Max(0.5, Num(workerIn, "pull_rope_short_m", 2.02)),
            ["pull_rope_long_m"] = Math.Max(0.5, Num(workerIn, "pull_rope_long_m", 2.71))
        };
        JsonObject perfIn = Obj(root, "perf") ?? new JsonObject();
        var perf = new JsonObject
        {
            ["cull_tower_cm"] = Clamp(Num(perfIn, "cull_tower_cm", 16000), 2000, 96000),
            ["cull_lintel_cm"] = Clamp(Num(perfIn, "cull_lintel_cm", 14000), 2000, 96000),
            ["cull_bob_cm"] = Clamp(Num(perfIn, "cull_bob_cm", 12000), 2000, 96000),
            ["cull_swing_cm"] = Clamp(Num(perfIn, "cull_swing_cm", 12000), 2000, 96000),
            ["cull_pulley_cm"] = Clamp(Num(perfIn, "cull_pulley_cm", 6500), 1500, 20000),
            ["cull_anchor_cm"] = Clamp(Num(perfIn, "cull_anchor_cm", 4500), 1000, 20000),
            ["cull_rope_cm"] = Clamp(Num(perfIn, "cull_rope_cm", 4500), 1000, 20000),
            ["cast_shadow_tower"] = Bool(perfIn, "cast_shadow_tower", true),
            ["cast_shadow_lintel"] = Bool(perfIn, "cast_shadow_lintel", true),
            ["cast_shadow_bob"] = Bool(perfIn, "cast_shadow_bob", true),
            ["cast_shadow_swing"] = Bool(perfIn, "cast_shadow_swing", false),
            ["cast_shadow_pulley"] = Bool(perfIn, "cast_shadow_pulley", true),
            ["cast_shadow_anchor"] = Bool(perfIn, "cast_shadow_anchor", false),
            ["cast_shadow_rope"] = Bool(perfIn, "cast_shadow_rope", false)
        };
        bool loaded = reason == "loaded";
        bool valid = loaded && allPaths;
        return new JsonObject
        {
            ["loaded"] = loaded,
            ["reason"] = reason,
            ["valid"] = valid,
            ["enabled"] = Bool(root, "enabled", true),
            ["assets"] = assets,
            ["nominal"] = nominal,
            ["worker"] = worker,
            ["perf"] = perf
        }.ToJsonString();
    }

    private static readonly double[][] PortraitSkies =
    {
        new[] { 1.40, 0.84, 3000.0, 0.12, 0.80, 0.87, 1.00, 0.92, 0.90, 0.86, 0.88, 0.92, 1.00 },
        new[] { 1.45, 0.85, 2000.0, 1.00, 0.80, 0.87, 1.00, 0.82, 0.85, 0.94, 0.84, 0.90, 1.00 },
        new[] { 0.90, 0.45, 2000.0, 0.12, 0.84, 0.91, 1.00, 0.89, 0.88, 0.83, 0.86, 0.91, 1.00 },
        new[] { 1.20, 0.60, 2550.0, 0.55, 0.70, 0.85, 1.00, 0.72, 0.80, 0.94, 0.74, 0.87, 1.00 }
    };

    private static string Portrait(JsonObject? root, string reason)
    {
        root ??= new JsonObject();
        JsonObject ambientIn = Obj(root, "ambient") ?? new JsonObject();
        JsonObject localIn = Obj(root, "local") ?? new JsonObject();
        JsonObject globalIn = Obj(root, "global") ?? new JsonObject();
        JsonObject sunIn = Obj(root, "sun_facing") ?? new JsonObject();
        JsonObject fireIn = Obj(root, "fire_response") ?? new JsonObject();

        double fadeStart = Clamp(Num(localIn, "fade_start_cm", 1100), 400, 4000);
        double alignLow = Clamp(Num(sunIn, "align_low", -0.48), -1.0, 0.9);
        var ambient = new JsonObject
        {
            ["direction_follow_rate"] = Clamp(Num(ambientIn, "direction_follow_rate", 3.2), 0.5, 20.0),
            ["sky_toward_camera_weight"] = Clamp(Num(ambientIn, "sky_toward_camera_weight", 0.55), 0.0, 2.0),
            ["sky_up_weight"] = Clamp(Num(ambientIn, "sky_up_weight", 0.75), 0.1, 2.0),
            ["bounce_toward_camera_weight"] = Clamp(Num(ambientIn, "bounce_toward_camera_weight", 0.45), 0.0, 2.0),
            ["bounce_down_weight"] = Clamp(Num(ambientIn, "bounce_down_weight", 0.55), 0.1, 2.0),
            ["sky_specular_scale"] = Clamp(Num(ambientIn, "sky_specular_scale", 0.02), 0.0, 0.25),
            ["bounce_specular_scale"] = Clamp(Num(ambientIn, "bounce_specular_scale", 0.015), 0.0, 0.25),
            ["directional_source_angle_deg"] = Clamp(Num(ambientIn, "directional_source_angle_deg", 12.0), 0.1, 45.0)
        };
        var local = new JsonObject
        {
            ["offset_toward_camera_cm"] = Clamp(Num(localIn, "offset_toward_camera_cm", 140), 60, 240),
            ["offset_right_cm"] = Clamp(Num(localIn, "offset_right_cm", 35), -100, 100),
            ["offset_up_cm"] = Clamp(Num(localIn, "offset_up_cm", 30), -40, 120),
            ["attenuation_radius_cm"] = Clamp(Num(localIn, "attenuation_radius_cm", 650), 300, 1200),
            ["fade_start_cm"] = fadeStart,
            ["fade_end_cm"] = Clamp(Num(localIn, "fade_end_cm", 1600), fadeStart + 100, 5000),
            ["source_radius_cm"] = Clamp(Num(localIn, "source_radius_cm", 38), 0, 160),
            ["soft_source_radius_cm"] = Clamp(Num(localIn, "soft_source_radius_cm", 76), 0, 320),
            ["specular_scale"] = Clamp(Num(localIn, "specular_scale", 0.05), 0, 0.25),
            ["position_follow_rate"] = Clamp(Num(localIn, "position_follow_rate", 10), 1, 30),
            ["teleport_snap_cm"] = Clamp(Num(localIn, "teleport_snap_cm", 220), 80, 800),
            ["focus_switch_fade_rate"] = Clamp(Num(localIn, "focus_switch_fade_rate", 8), 2, 20),
            ["min_facing_dot"] = Clamp(Num(localIn, "min_facing_dot", 0.15), -0.5, 0.95),
            ["switch_off_intensity"] = Clamp(Num(localIn, "switch_off_intensity", 1.5), 0.1, 20),
            ["hero_priority_bias_cm"] = Clamp(Num(localIn, "hero_priority_bias_cm", 400), 0, 900)
        };
        var global = new JsonObject
        {
            ["intensity_fade_rate"] = Clamp(Num(globalIn, "intensity_fade_rate", 4.0), 0.5, 20.0),
            ["color_follow_rate"] = Clamp(Num(globalIn, "color_follow_rate", 3.2), 0.5, 20.0),
            ["suppress_in_guard_preview"] = Bool(globalIn, "suppress_in_guard_preview", true)
        };
        var sun = new JsonObject
        {
            ["align_low"] = alignLow,
            ["align_high"] = Clamp(Math.Max(Num(sunIn, "align_high", 0.75), alignLow + 0.05), alignLow + 0.05, 1.0),
            ["follow_rate"] = Clamp(Num(sunIn, "follow_rate", 3.2), 0.5, 20.0)
        };
        var fire = new JsonObject
        {
            ["radius_cm"] = Clamp(Num(fireIn, "radius_cm", 520), 0, 2000),
            ["max_boost"] = Clamp(Num(fireIn, "max_boost", 0.10), 0, 0.35),
            ["warm_mix"] = Clamp(Num(fireIn, "warm_mix", 0.10), 0, 0.30),
            ["warm_color"] = Vector(fireIn, "warm_color", new[] { 1.0, 0.84, 0.70 }, 0, 2)
        };
        JsonObject skiesIn = Obj(root, "skies") ?? new JsonObject();
        string[] skyKeys = { "dusk", "night", "heat", "blue" };
        var skies = new JsonObject();
        for (int i = 0; i < 4; ++i)
        {
            double[] d = PortraitSkies[i];
            JsonObject pIn = Obj(skiesIn, skyKeys[i]) ?? new JsonObject();
            skies[skyKeys[i]] = new JsonObject
            {
                ["ambient_sky"] = Clamp(Num(pIn, "ambient_sky", d[0]), 0, 2),
                ["ambient_bounce"] = Clamp(Num(pIn, "ambient_bounce", d[1]), 0, 2),
                ["local_intensity"] = Clamp(Num(pIn, "local_intensity", d[2]), 0, 5000),
                ["sun_facing_min"] = Clamp(Num(pIn, "sun_facing_min", d[3]), 0.02, 1),
                ["sky_color"] = Vector(pIn, "sky_color", new[] { d[4], d[5], d[6] }, 0, 2),
                ["bounce_color"] = Vector(pIn, "bounce_color", new[] { d[7], d[8], d[9] }, 0, 2),
                ["local_color"] = Vector(pIn, "local_color", new[] { d[10], d[11], d[12] }, 0, 2)
            };
        }
        return new JsonObject
        {
            ["loaded"] = reason == "loaded",
            ["reason"] = reason,
            ["enabled"] = Bool(root, "enabled", true),
            ["ambient"] = ambient,
            ["local"] = local,
            ["global"] = global,
            ["sun_facing"] = sun,
            ["fire_response"] = fire,
            ["skies"] = skies
        }.ToJsonString();
    }

    private static string Guards(JsonObject root, JsonElement r)
    {
        JsonObject assetsIn = Obj(root, "assets") ?? new JsonObject();
        var assets = new JsonObject();
        foreach (string key in new[] { "source_mesh", "source_fallback_mesh", "body_mesh", "head_mesh", "anim_blueprint" })
            assets[key] = Str(assetsIn, key);
        var grooms = new JsonArray();
        JsonArray? groomIn = Arr(assetsIn, "grooms");
        if (groomIn != null)
        {
            foreach (JsonNode? node in groomIn)
            {
                if (node is not JsonObject g) continue;
                string name = Str(g, "name"), asset = Str(g, "asset"), binding = Str(g, "binding");
                if (asset.Length == 0 || binding.Length == 0) continue;
                grooms.Add(new JsonObject { ["name"] = name, ["asset"] = asset, ["binding"] = binding });
            }
        }
        assets["grooms"] = grooms;
        JsonObject animsIn = Obj(assetsIn, "animations") ?? new JsonObject();
        var anims = new JsonObject();
        foreach (string key in new[] { "idle", "walk", "jog", "attack" })
        {
            JsonObject? a = Obj(animsIn, key);
            if (a == null) continue;
            string path = Str(a, "path");
            if (path.Length == 0) continue;
            anims[key] = new JsonObject
            {
                ["label"] = Loc.Resolve(Str(a, "label")),
                ["path"] = path,
                ["loop"] = Bool(a, "loop", true),
                ["rate"] = Clamp(Num(a, "rate", 1.0), 0.1, 3.0)
            };
        }
        assets["animations"] = anims;

        var guards = new JsonArray();
        JsonArray? guardIn = Arr(root, "guards");
        if (guardIn != null)
        {
            foreach (JsonNode? node in guardIn)
            {
                if (node is JsonObject g && Str(g, "id").Length > 0) guards.Add(NormalizeGuard(g));
            }
        }
        if (r.TryGetProperty("anchors", out JsonElement anchors) && anchors.ValueKind == JsonValueKind.Array && anchors.GetArrayLength() >= 6)
        {
            double Read(int i) => anchors[i].ValueKind == JsonValueKind.Number ? anchors[i].GetDouble() : 0;
            void Add(int start, string id, string role, double yaw, double scale, double phase)
            {
                guards.Add(new JsonObject
                {
                    ["id"] = id, ["role"] = role, ["yaw_deg"] = yaw, ["scale"] = scale, ["idle_phase"] = phase,
                    ["x_cm"] = Read(start), ["y_cm"] = Read(start + 1), ["z_cm"] = Read(start + 2)
                });
            }
            Add(0, "CourtKing", Loc.Get("speaker.76"), 104.48, 1.073, 0.41);
            Add(3, "WarehouseWatch", Loc.Get("SceneConfig.631"), 41.78, 0.99, 0.83);
        }
        for (int i = 0; i < guards.Count; ++i)
        {
            if (guards[i] is JsonObject g) guards[i] = NormalizeGuard(g);
        }

        JsonObject perfIn = Obj(root, "performance") ?? new JsonObject();
        JsonObject gainIn = Obj(perfIn, "action_expression_gain") ?? new JsonObject();
        var perf = new JsonObject
        {
            ["preload_radius_cm"] = Clamp(Num(perfIn, "preload_radius_cm", 14000), 500, 60000),
            ["active_radius_cm"] = Clamp(Num(perfIn, "active_radius_cm", 14000), 500, 60000),
            ["body_forced_lod"] = Clamp(Int(perfIn, "body_forced_lod", 2), 0, 8),
            ["head_forced_lod"] = Clamp(Int(perfIn, "head_forced_lod", 2), 0, 8),
            ["body_cast_shadow"] = Bool(perfIn, "body_cast_shadow", true),
            ["head_cast_shadow"] = Bool(perfIn, "head_cast_shadow", true),
            ["groom_cast_shadow"] = Bool(perfIn, "groom_cast_shadow", false),
            ["disable_cloth"] = Bool(perfIn, "disable_cloth", true),
            ["groom_simulation"] = Bool(perfIn, "groom_simulation", false),
            ["morph_expression"] = Bool(perfIn, "morph_expression", true),
            ["blink_interval_sec"] = Clamp(Num(perfIn, "blink_interval_sec", 5.2), 1.0, 20.0),
            ["blink_seconds"] = Clamp(Num(perfIn, "blink_seconds", 0.14), 0.04, 0.6),
            ["stern_brow"] = Num(perfIn, "stern_brow", 0.075),
            ["stern_squint"] = Num(perfIn, "stern_squint", 0.032),
            ["stern_mouth_press"] = Num(perfIn, "stern_mouth_press", 0.038),
            ["action_expression_gain"] = new JsonObject
            {
                ["idle"] = Clamp(Num(gainIn, "idle", 1.0), 0, 5),
                ["walk"] = Clamp(Num(gainIn, "walk", 0.55), 0, 5),
                ["jog"] = Clamp(Num(gainIn, "jog", 1.35), 0, 5),
                ["attack"] = Clamp(Num(gainIn, "attack", 2.65), 0, 5)
            }
        };

        JsonObject previewIn = Obj(root, "preview") ?? new JsonObject();
        JsonArray previewTarget = Vector(previewIn, "camera_target_cm", new[] { 0.0, 0.0, 0.0 });
        string hint = Loc.Resolve(Str(previewIn, "hint"));
        if (hint.Length == 0) hint = Loc.Get("SceneConfig.632");
        double envRadius = previewIn.TryGetPropertyValue("env_active_radius_cm", out _)
            ? Clamp(Num(previewIn, "env_active_radius_cm", 3200), 500, 12000) : 3200;
        JsonArray envCenter = Vector(previewIn, "env_center_cm", new[] { 0.0, 0.0, 0.0 });
        bool nearZero = Math.Abs(envCenter[0]!.GetValue<double>()) < 1e-4 &&
                        Math.Abs(envCenter[1]!.GetValue<double>()) < 1e-4 &&
                        Math.Abs(envCenter[2]!.GetValue<double>()) < 1e-4;
        if (nearZero)
        {
            for (int i = 0; i < 3; ++i) envCenter[i] = previewTarget[i]!.DeepClone();
        }
        double fillIntensity = Clamp(Num(previewIn, "fill_intensity", 0), 0, 5000);
        double fillRadius = Clamp(Num(previewIn, "fill_radius_cm", 1100), 200, 4000);
        JsonArray fillLoc = Vector(previewIn, "fill_location_cm", new[] { 0.0, 0.0, 0.0 });
        JsonArray fillColor = Color(previewIn, "fill_color", new[] { 1.0, 0.78, 0.58 }, 2.0);

        var lights = new JsonArray();
        JsonArray? lightIn = Arr(previewIn, "lights");
        if (lightIn != null)
        {
            foreach (JsonNode? node in lightIn)
            {
                if (node is not JsonObject l) continue;
                double intensity = Clamp(Num(l, "intensity", 0), 0, 60000);
                if (intensity <= 0 || lights.Count >= 12) continue;
                string name = Str(l, "name");
                if (name.Length == 0) name = "Light" + lights.Count.ToString(CultureInfo.InvariantCulture);
                string mode = Str(l, "mode") == "environment" ? "environment" : "preview";
                lights.Add(new JsonObject
                {
                    ["name"] = name, ["mode"] = mode,
                    ["loc_cm"] = Vector(l, "loc_cm", new[] { 0.0, 0.0, 0.0 }),
                    ["intensity"] = intensity,
                    ["radius_cm"] = Clamp(Num(l, "radius_cm", 800), 100, 6000),
                    ["color"] = Color(l, "color", new[] { 1.0, 0.85, 0.72 }, 2.0),
                    ["source_radius_cm"] = Clamp(Num(l, "source_radius_cm", 12), 1, 200),
                    ["specular_scale"] = Clamp(Num(l, "specular_scale", 0.3), 0, 1),
                    ["pulse"] = Clamp(Num(l, "pulse", 0), 0, 0.35),
                    ["phase"] = Clamp(Num(l, "phase", 0), -100, 100)
                });
            }
        }
        if (lights.Count == 0 && fillIntensity > 0)
        {
            lights.Add(new JsonObject
            {
                ["name"] = "LegacyFill", ["mode"] = "preview", ["loc_cm"] = fillLoc.DeepClone(),
                ["intensity"] = fillIntensity, ["radius_cm"] = fillRadius,
                ["color"] = fillColor.DeepClone(), ["source_radius_cm"] = 12.0,
                ["specular_scale"] = 0.25, ["pulse"] = 0.0, ["phase"] = 0.0
            });
        }
        var actions = new JsonArray();
        JsonArray? actionIn = Arr(previewIn, "actions");
        if (actionIn != null)
        {
            foreach (JsonNode? node in actionIn)
            {
                string key = node is JsonValue v && v.TryGetValue<string>(out string? s) ? s ?? "" : "";
                if (key.Length > 0 && anims.ContainsKey(key)) actions.Add(key);
            }
        }
        var preview = new JsonObject
        {
            ["trigger_key"] = Str(previewIn, "trigger_key", "G"),
            ["action_key"] = Str(previewIn, "action_key", "F"),
            ["hint"] = hint,
            ["camera_location_cm"] = Vector(previewIn, "camera_location_cm", new[] { 0.0, 0.0, 0.0 }),
            ["camera_target_cm"] = previewTarget,
            ["fov_deg"] = Clamp(Num(previewIn, "fov_deg", 78), 30, 110),
            ["blend_seconds"] = Clamp(Num(previewIn, "blend_seconds", 0.15), 0, 1),
            ["fill_intensity"] = fillIntensity,
            ["fill_radius_cm"] = fillRadius,
            ["fill_location_cm"] = fillLoc,
            ["fill_color"] = fillColor,
            ["lights"] = lights,
            ["env_active_radius_cm"] = envRadius,
            ["env_center_cm"] = envCenter,
            ["actions"] = actions
        };
        bool valid = Str(assets, "source_mesh").Length > 0 && Str(assets, "body_mesh").Length > 0 &&
                     Str(assets, "head_mesh").Length > 0 && Str(assets, "anim_blueprint").Length > 0 &&
                     guards.Count > 0 && actions.Count > 0 && anims.ContainsKey("idle");
        return new JsonObject
        {
            ["valid"] = valid, ["assets"] = assets, ["guards"] = guards,
            ["performance"] = perf, ["preview"] = preview
        }.ToJsonString();
    }

    private static JsonObject NormalizeGuard(JsonObject g)
    {
        string idle = Str(g, "idle_anim");
        if (idle.Length == 0) idle = "idle";
        return new JsonObject
        {
            ["id"] = Str(g, "id"),
            ["role"] = Str(g, "role"),
            ["x_cm"] = Num(g, "x_cm", 0),
            ["y_cm"] = Num(g, "y_cm", 0),
            ["z_cm"] = Num(g, "z_cm", 0),
            ["yaw_deg"] = Num(g, "yaw_deg", 0),
            ["mesh_yaw_offset_deg"] = Num(g, "mesh_yaw_offset_deg", -90.0),
            ["scale"] = Clamp(Num(g, "scale", 1.0), 0.5, 1.8),
            ["idle_phase"] = Clamp(Num(g, "idle_phase", 0.0), 0.0, 0.999),
            ["idle_anim"] = idle
        };
    }

    private static string Fab(JsonObject root)
    {
        JsonObject fireIn = Obj(root, "campfire_vfx") ?? new JsonObject();
        var fire = new JsonObject
        {
            ["fireIndex"] = Int(fireIn, "fireIndex", 0),
            ["system"] = Str(fireIn, "system"),
            ["sound"] = Str(fireIn, "sound"),
            ["scale"] = Clamp(Num(fireIn, "scale", 1.0), 0.25, 3.0),
            ["offset_cm"] = Vector(fireIn, "offset_cm", new[] { 0.0, 0.0, 0.0 }),
            ["active_radius_cm"] = Clamp(Num(fireIn, "active_radius_cm", 9000), 1500, 40000),
            ["sound_volume"] = Clamp(Num(fireIn, "sound_volume", 0.55), 0, 1),
            ["suppress_legacy_fire0"] = Bool(fireIn, "suppress_legacy_fire0", true)
        };
        var rocks = new JsonArray();
        JsonArray? rockIn = Arr(root, "rocks");
        if (rockIn != null)
        {
            foreach (JsonNode? node in rockIn)
            {
                if (node is not JsonObject o) continue;
                string mesh = Str(o, "mesh");
                int triangles = Int(o, "triangles", 0);
                if (mesh.Length == 0 || triangles <= 0 || triangles > 30000) continue;
                var rock = new JsonObject
                {
                    ["id"] = Str(o, "id"), ["mesh"] = mesh, ["material"] = Str(o, "material"),
                    ["x"] = Num(o, "x", 0), ["z"] = Num(o, "z", 0), ["yaw"] = Num(o, "yaw", 0),
                    ["scale"] = Clamp(Num(o, "scale", 1.0), 0.05, 8.0),
                    ["scale_x"] = Clamp(Num(o, "scale_x", 1.0), 0.2, 5.0),
                    ["scale_y"] = Clamp(Num(o, "scale_y", 1.0), 0.2, 5.0),
                    ["scale_z"] = Clamp(Num(o, "scale_z", 1.0), 0.2, 5.0),
                    ["sink_cm"] = Num(o, "sink_cm", 8.0),
                    ["cull_cm"] = Clamp(Num(o, "cull_cm", 18000), 3000, 60000),
                    ["collision"] = Bool(o, "collision", false),
                    ["cast_shadow"] = Bool(o, "cast_shadow", true),
                    ["triangles"] = triangles,
                    ["tint_strength"] = Num(o, "tint_strength", 0.55),
                    ["rock_amount"] = Num(o, "rock_amount", 1.0),
                    ["normal_strength"] = Num(o, "normal_strength", 0.80),
                    ["roughness_scale"] = Num(o, "roughness_scale", 1.0)
                };
                if (TryVector(o, "tint", out double[] tint))
                    rock["tint"] = new JsonArray(tint[0], tint[1], tint[2]);
                rocks.Add(rock);
            }
        }
        var foliage = new JsonArray();
        JsonArray? foliageIn = Arr(root, "foliage");
        if (foliageIn != null)
        {
            foreach (JsonNode? node in foliageIn)
            {
                if (node is not JsonObject o) continue;
                string mesh = Str(o, "mesh");
                int triangles = Int(o, "triangles", 0);
                if (mesh.Length == 0 || triangles <= 0 || triangles > 12000) continue;
                double cullStart = Clamp(Num(o, "cull_start_cm", 3500), 500, 30000);
                var instances = new JsonArray();
                JsonArray? instanceIn = Arr(o, "instances");
                if (instanceIn != null)
                {
                    foreach (JsonNode? iv in instanceIn)
                    {
                        if (iv is not JsonObject io) continue;
                        instances.Add(new JsonObject
                        {
                            ["x"] = Num(io, "x", 0), ["z"] = Num(io, "z", 0),
                            ["yaw"] = Num(io, "yaw", 0),
                            ["scale"] = Clamp(Num(io, "scale", 1.0), 0.15, 4.0)
                        });
                    }
                }
                if (instances.Count == 0) continue;
                foliage.Add(new JsonObject
                {
                    ["mesh"] = mesh, ["material"] = Str(o, "material"),
                    ["sink_cm"] = Num(o, "sink_cm", 2.0),
                    ["cull_start_cm"] = cullStart,
                    ["cull_end_cm"] = Clamp(Math.Max(Num(o, "cull_end_cm", 9000), cullStart + 500), 1000, 40000),
                    ["cast_shadow"] = Bool(o, "cast_shadow", false),
                    ["triangles"] = triangles, ["instances"] = instances
                });
            }
        }
        return new JsonObject
        {
            ["valid"] = true, ["campfire_vfx"] = fire, ["rocks"] = rocks, ["foliage"] = foliage
        }.ToJsonString();
    }

    private static string Ruins(JsonObject root)
    {
        bool hasPortal = TryVector(root, "portal_center_cm", out double[] portal);
        JsonObject perfIn = Obj(root, "performance") ?? new JsonObject();
        var perf = new JsonObject
        {
            ["preload_radius_cm"] = Clamp(Num(perfIn, "preload_radius_cm", 14000), 1000, 40000),
            ["active_radius_cm"] = Clamp(Num(perfIn, "active_radius_cm", 14000), 1000, 40000),
            ["cull_distance_cm"] = Clamp(Num(perfIn, "cull_distance_cm", 16000), 2000, 30000)
        };
        var assets = new JsonArray();
        JsonArray? assetIn = Arr(root, "assets");
        if (assetIn != null)
        {
            foreach (JsonNode? node in assetIn)
            {
                if (node is not JsonObject a) continue;
                string id = Str(a, "id"), mesh = Str(a, "mesh");
                if (id.Length == 0 || mesh.Length == 0) continue;
                assets.Add(new JsonObject { ["id"] = id, ["mesh"] = mesh });
            }
        }
        var rocks = new JsonArray();
        JsonArray? rockIn = Arr(root, "rocks");
        if (rockIn != null)
        {
            int limit = Math.Min(96, rockIn.Count);
            for (int i = 0; i < limit; ++i)
            {
                if (rockIn[i] is not JsonObject o) continue;
                if (!TryVector(o, "loc_cm", out double[] loc)) continue;
                string id = Str(o, "id"), asset = Str(o, "asset");
                if (id.Length == 0 || asset.Length == 0) continue;
                rocks.Add(new JsonObject
                {
                    ["id"] = id, ["role"] = Str(o, "role"), ["asset"] = asset,
                    ["loc_cm"] = new JsonArray(loc[0], loc[1], loc[2]),
                    ["rot_deg"] = Vector(o, "rot_deg", new[] { 0.0, 0.0, 0.0 }),
                    ["scale"] = Vector(o, "scale", new[] { 1.0, 1.0, 1.0 }),
                    ["cast_shadow"] = Bool(o, "cast_shadow", true)
                });
            }
        }
        var result = new JsonObject
        {
            ["valid"] = hasPortal && assets.Count > 0 && rocks.Count > 0,
            ["performance"] = perf, ["assets"] = assets, ["rocks"] = rocks
        };
        if (hasPortal) result["portal_center_cm"] = new JsonArray(portal[0], portal[1], portal[2]);
        return result.ToJsonString();
    }

    private static string HeroNext(JsonObject? root, string reason)
    {
        root ??= new JsonObject();
        bool passOk = Str(root, "pass") == "HERO_NEXT";
        JsonObject assetsIn = Obj(root, "assets") ?? new JsonObject();
        var assets = new JsonObject
        {
            ["source_mesh"] = Str(assetsIn, "source_mesh"),
            ["source_fallback_mesh"] = Str(assetsIn, "source_fallback_mesh"),
            ["body_mesh"] = Str(assetsIn, "body_mesh"),
            ["head_mesh"] = Str(assetsIn, "head_mesh"),
            ["anim_blueprint"] = Str(assetsIn, "anim_blueprint"),
            ["anim_blueprint_asset"] = Str(assetsIn, "anim_blueprint_asset")
        };
        var grooms = new JsonArray();
        JsonArray? groomIn = Arr(assetsIn, "grooms");
        if (groomIn != null)
        {
            foreach (JsonNode? node in groomIn)
            {
                if (node is not JsonObject g) continue;
                string name = Str(g, "name"), asset = Str(g, "asset"), binding = Str(g, "binding");
                if (asset.Length == 0 || binding.Length == 0) continue;
                grooms.Add(new JsonObject { ["name"] = name, ["asset"] = asset, ["binding"] = binding });
            }
        }
        assets["grooms"] = grooms;
        JsonObject animsIn = Obj(assetsIn, "animations") ?? new JsonObject();
        var anims = new JsonObject();
        foreach (string key in new[] { "idle", "walk", "jog", "jump", "fall", "land" })
        {
            JsonObject? a = Obj(animsIn, key);
            if (a == null) continue;
            string path = Str(a, "path");
            if (path.Length == 0) continue;
            anims[key] = new JsonObject
            {
                ["label"] = Loc.Resolve(Str(a, "label")), ["path"] = path,
                ["loop"] = Bool(a, "loop", true),
                ["natural_speed_cm_s"] = Num(a, "natural_speed_cm_s", 0)
            };
        }
        assets["animations"] = anims;
        var bases = new JsonObject();
        JsonObject basesIn = Obj(assetsIn, "material_bases") ?? new JsonObject();
        foreach (var pair in basesIn)
        {
            string path = pair.Value is JsonValue v && v.TryGetValue<string>(out string? s) ? s ?? "" : "";
            if (path.Length > 0) bases[pair.Key] = path;
        }
        assets["material_bases"] = bases;

        JsonObject appIn = Obj(root, "appearance") ?? new JsonObject();
        string prefix = Str(appIn, "component_prefix");
        if (prefix.Length == 0) prefix = "HeroNext";
        JsonObject matsIn = Obj(appIn, "materials") ?? new JsonObject();
        int defaultRes = Int(matsIn, "tint_resolution_default", 1024);
        bool tintEnabled = Bool(matsIn, "tint_enabled", true);

        var bodySlots = new JsonArray();
        JsonArray? bodyIn = Arr(matsIn, "body_slots");
        if (bodyIn != null)
        {
            foreach (JsonNode? node in bodyIn)
            {
                if (node is not JsonObject o) continue;
                string slot = Str(o, "slot"), baseName = Str(o, "base");
                if (slot.Length == 0 || baseName.Length == 0) continue;
                bodySlots.Add(new JsonObject
                {
                    ["slot"] = slot, ["label"] = Str(o, "label"), ["base"] = baseName,
                    ["tint_color"] = Color(o, "tint_color", new[] { 1.0, 1.0, 1.0, 1.0 }),
                    ["tint_resolution"] = Clamp(Int(o, "tint_resolution", defaultRes), 64, 2048)
                });
            }
        }
        var hiddenSlots = new JsonArray();
        JsonArray? hiddenIn = Arr(matsIn, "hidden_body_slots");
        if (hiddenIn != null)
        {
            foreach (JsonNode? node in hiddenIn)
            {
                if (node is not JsonObject o) continue;
                string slot = Str(o, "slot");
                if (slot.Length == 0) continue;
                hiddenSlots.Add(new JsonObject { ["slot"] = slot, ["label"] = Str(o, "label") });
            }
        }
        var headSlots = new JsonArray();
        JsonArray? headIn = Arr(matsIn, "head_slots");
        if (headIn != null)
        {
            foreach (JsonNode? node in headIn)
            {
                if (node is not JsonObject o) continue;
                string slot = Str(o, "slot"), baseName = Str(o, "base");
                if (slot.Length == 0 || baseName.Length == 0) continue;
                headSlots.Add(new JsonObject
                {
                    ["slot"] = slot, ["label"] = Str(o, "label"), ["base"] = baseName,
                    ["scalars"] = Scalars(o, "scalars"), ["vectors"] = Vectors(o, "vectors")
                });
            }
        }
        JsonObject hairIn = Obj(matsIn, "hair_groom") ?? new JsonObject();
        var hair = new JsonObject
        {
            ["base"] = Str(hairIn, "base"),
            ["scalars"] = Scalars(hairIn, "scalars"), ["vectors"] = Vectors(hairIn, "vectors")
        };
        JsonObject matAccIn = Obj(matsIn, "accessories") ?? new JsonObject();
        static JsonObject NormalizeAccMat(JsonObject? o)
        {
            o ??= new JsonObject();
            return new JsonObject
            {
                ["base"] = Str(o, "base"),
                ["tint_color"] = Color(o, "tint_color", new[] { 1.0, 1.0, 1.0, 1.0 }),
                ["tint_resolution"] = Clamp(Int(o, "tint_resolution", 256), 64, 2048)
            };
        }
        JsonObject accIn = Obj(appIn, "accessories") ?? new JsonObject();
        JsonObject cowlIn = Obj(accIn, "cowl") ?? new JsonObject();
        JsonObject scrollIn = Obj(accIn, "scroll") ?? new JsonObject();
        var materials = new JsonObject
        {
            ["tint_enabled"] = tintEnabled,
            ["body_slots"] = bodySlots,
            ["hidden_body_slots"] = hiddenSlots,
            ["head_slots"] = headSlots,
            ["hair_groom"] = hair,
            ["accessories"] = new JsonObject
            {
                ["cowl"] = NormalizeAccMat(Obj(matAccIn, "cowl")),
                ["scroll_wrap"] = NormalizeAccMat(Obj(matAccIn, "scroll_wrap")),
                ["scroll_strap"] = NormalizeAccMat(Obj(matAccIn, "scroll_strap"))
            }
        };
        var appearance = new JsonObject
        {
            ["component_prefix"] = prefix,
            ["scale"] = Clamp(Num(appIn, "scale", 1.0), 0.9, 1.1),
            ["source_mesh_yaw_offset_deg"] = Clamp(Num(appIn, "source_mesh_yaw_offset_deg", -90.0), -180, 180),
            ["materials"] = materials,
            ["accessories"] = new JsonObject
            {
                ["cowl"] = new JsonObject
                {
                    ["pivot_offset_cm"] = Vector(cowlIn, "pivot_offset_cm", new[] { 0.0, -1.0, 2.0 }),
                    ["cast_shadow"] = Bool(cowlIn, "cast_shadow", false)
                },
                ["scroll"] = new JsonObject
                {
                    ["pivot_offset_cm"] = Vector(scrollIn, "pivot_offset_cm", new[] { 0.0, -16.0, 0.0 }),
                    ["cast_shadow"] = Bool(scrollIn, "cast_shadow", true)
                }
            }
        };

        JsonObject perfIn = Obj(root, "performance") ?? new JsonObject();
        var performance = new JsonObject
        {
            ["async_load"] = Bool(perfIn, "async_load", true),
            ["body_forced_lod"] = Clamp(Int(perfIn, "body_forced_lod", 2), 0, 8),
            ["head_forced_lod"] = Clamp(Int(perfIn, "head_forced_lod", 2), 0, 8),
            ["body_cast_shadow"] = Bool(perfIn, "body_cast_shadow", true),
            ["head_cast_shadow"] = Bool(perfIn, "head_cast_shadow", true),
            ["groom_cast_shadow"] = Bool(perfIn, "groom_cast_shadow", false),
            ["disable_cloth"] = Bool(perfIn, "disable_cloth", true),
            ["groom_simulation"] = Bool(perfIn, "groom_simulation", false),
            ["hide_until_ready"] = Bool(perfIn, "hide_until_ready", true),
            ["max_tint_resolution"] = Clamp(Int(perfIn, "max_tint_resolution", 1024), 64, 2048)
        };
        JsonObject exprIn = Obj(root, "expression") ?? new JsonObject();
        var expression = new JsonObject
        {
            ["enabled"] = Bool(exprIn, "enabled", true),
            ["blink_interval_sec"] = Clamp(Num(exprIn, "blink_interval_sec", 4.8), 1.0, 20.0),
            ["blink_seconds"] = Clamp(Num(exprIn, "blink_seconds", 0.13), 0.04, 0.6),
            ["brow_down"] = Num(exprIn, "brow_down", 0.015),
            ["eye_squint"] = Num(exprIn, "eye_squint", 0.010),
            ["mouth_press"] = Num(exprIn, "mouth_press", 0.008),
            ["action_gain"] = Clamp(Num(exprIn, "action_gain", 1.8), 1.0, 4.0)
        };

        JsonObject animIn = Obj(root, "animation") ?? new JsonObject();
        int samples = (int)Clamp(Int(animIn, "calibrate_samples", 24), 8, 64);
        float stance = (float)Clamp(Num(animIn, "calibrate_stance_height_cm", 6.0), 1.0, 20.0);
        float lo = (float)Num(animIn, "walk_to_jog_speed_lo_cm_s", 250.0);
        float hi = (float)Num(animIn, "walk_to_jog_speed_hi_cm_s", 435.0);
        if (hi < lo + 20f) hi = lo + 20f;
        float maxCrouch = (float)Num(animIn, "max_crouch_drop_cm", 58.0);
        if (maxCrouch < 10f) maxCrouch = 58f;
        float pickupDuration = (float)Num(animIn, "pickup_duration", 0.85);
        if (pickupDuration < 0.3f) pickupDuration = 0.85f;
        float strikeDuration = (float)Num(animIn, "strike_duration", 0.70);
        if (strikeDuration < 0.3f) strikeDuration = 0.70f;
        float bowDuration = (float)Num(animIn, "bow_duration", 0.65);
        if (bowDuration < 0.3f) bowDuration = 0.65f;
        float coverDuration = (float)Num(animIn, "cover_duration", 0.55);
        if (coverDuration < 0.3f) coverDuration = 0.55f;
        var animation = new JsonObject
        {
            ["calibrate_samples"] = samples,
            ["calibrate_stance_height_cm"] = stance,
            ["walk_natural_speed_fallback"] = Num(animIn, "walk_natural_speed_fallback", 170.0),
            ["jog_natural_speed_fallback"] = Num(animIn, "jog_natural_speed_fallback", 450.0),
            ["natural_speed_min_cm_s"] = Num(animIn, "natural_speed_min_cm_s", 60.0),
            ["natural_speed_max_cm_s"] = Num(animIn, "natural_speed_max_cm_s", 1100.0),
            ["idle_speed_in_cm_s"] = Num(animIn, "idle_speed_in_cm_s", 90.0),
            ["walk_to_jog_speed_lo_cm_s"] = lo,
            ["walk_to_jog_speed_hi_cm_s"] = hi,
            ["walk_playrate_min"] = Num(animIn, "walk_playrate_min", 0.60),
            ["walk_playrate_max"] = Num(animIn, "walk_playrate_max", 2.20),
            ["jog_playrate_min"] = Num(animIn, "jog_playrate_min", 0.65),
            ["jog_playrate_max"] = Num(animIn, "jog_playrate_max", 2.10),
            ["jump_to_fall_velocity_cm_s"] = Num(animIn, "jump_to_fall_velocity_cm_s", -60.0),
            ["air_blend_rate"] = Clamp(Num(animIn, "air_blend_rate", 12.0), 1, 30),
            ["air_crossfade_sec"] = Clamp(Num(animIn, "air_crossfade_sec", 0.12), 0.02, 0.6),
            ["anim_speed_damp_rate"] = Clamp(Num(animIn, "anim_speed_damp_rate", 10.0), 1, 30),
            ["land_fade_start_ratio"] = Num(animIn, "land_fade_start_ratio", 0.58),
            ["land_fade_end_ratio"] = Num(animIn, "land_fade_end_ratio", 0.95),
            ["crouch_blend_rate"] = Clamp(Num(animIn, "crouch_blend_rate", 10.0), 1, 25),
            ["crouch_drop_cm"] = Num(animIn, "crouch_drop_cm", 54.0),
            ["crouch_lean_deg"] = Num(animIn, "crouch_lean_deg", 48.0),
            ["crouch_back_cm"] = Num(animIn, "crouch_back_cm", 9.0),
            ["crouch_widen_cm"] = Num(animIn, "crouch_widen_cm", 6.0),
            ["max_crouch_drop_cm"] = maxCrouch,
            ["pickup_drop_cm"] = Num(animIn, "pickup_drop_cm", 34.0),
            ["pickup_lean_deg"] = Num(animIn, "pickup_lean_deg", 58.0),
            ["pickup_duration"] = pickupDuration,
            ["strike_drop_cm"] = Num(animIn, "strike_drop_cm", 14.0),
            ["strike_lean_deg"] = Num(animIn, "strike_lean_deg", 24.0),
            ["strike_duration"] = strikeDuration,
            ["bow_lean_deg"] = Num(animIn, "bow_lean_deg", 16.0),
            ["bow_duration"] = bowDuration,
            ["cover_duration"] = coverDuration,
            ["action_blend_in"] = Num(animIn, "action_blend_in", 0.14),
            ["action_blend_out"] = Num(animIn, "action_blend_out", 0.20)
        };

        bool loaded = reason == "loaded";
        bool valid = loaded && passOk &&
                     Str(assets, "source_mesh").Length > 0 && Str(assets, "body_mesh").Length > 0 &&
                     Str(assets, "head_mesh").Length > 0 && Str(assets, "anim_blueprint").Length > 0 &&
                     anims.ContainsKey("idle") && anims.ContainsKey("walk") && anims.ContainsKey("jog") &&
                     bases.Count > 0;
        return new JsonObject
        {
            ["loaded"] = loaded, ["reason"] = passOk ? reason : "pass", ["valid"] = valid,
            ["assets"] = assets, ["appearance"] = appearance, ["performance"] = performance,
            ["expression"] = expression, ["animation"] = animation
        }.ToJsonString();
    }
}

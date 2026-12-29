using System.Globalization;
using System.Text.Json;

namespace ThreeBody.FireRules.Tests;

internal static class SceneConfigTests
{
    public static void Run(TestContext t)
    {
        const string op = "gameplay";
        const int protocol = 1;
        static string Send(object request)
        {
            using var reply = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(request)));
            return reply.RootElement.GetProperty("result").GetString()!;
        }
        static JsonElement Parse(string json)
        {
            using var doc = JsonDocument.Parse(json);
            return doc.RootElement.Clone();
        }
        string? rootDir = null;
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
        {
            if (File.Exists(Path.Combine(dir.FullName, "ThreeBody.uproject"))) { rootDir = dir.FullName; break; }
        }
        string? Data(string name) => rootDir == null ? null : File.ReadAllText(Path.Combine(rootDir, "Content", "Data", name));
        string Config(string section, string? source, bool present = true, double[]? anchors = null) =>
            Send(anchors == null
                ? new { op, protocol, rule = "sceneRuntime", mode = "config", section, present, source = source ?? "" }
                : new { op, protocol, rule = "sceneRuntime", mode = "config", section, present, source = source ?? "", anchors });

        var portrait = Parse(Config("portrait", Data("threebody-portrait-light.json")));
        t.Check("portrait real config normalized",
            portrait.GetProperty("loaded").GetBoolean()
            && portrait.GetProperty("enabled").GetBoolean()
            && Math.Abs(portrait.GetProperty("ambient").GetProperty("direction_follow_rate").GetDouble() - 3.2) < 1e-6
            && Math.Abs(portrait.GetProperty("ambient").GetProperty("sky_up_weight").GetDouble() - 0.75) < 1e-6
            && Math.Abs(portrait.GetProperty("local").GetProperty("fade_end_cm").GetDouble() - 1600) < 1e-6
            && portrait.GetProperty("fire_response").GetProperty("warm_color").GetArrayLength() == 3
            && Math.Abs(portrait.GetProperty("skies").GetProperty("dusk").GetProperty("ambient_sky").GetDouble() - 1.4) < 1e-6
            && portrait.GetProperty("skies").GetProperty("blue").GetProperty("sky_color").GetArrayLength() == 3);
        var portraitClamp = Parse(Config("portrait", """
            {"ambient":{"direction_follow_rate":99,"sky_up_weight":0},"local":{"fade_start_cm":3900,"fade_end_cm":100},
             "sun_facing":{"align_low":2,"align_high":-1},"fire_response":{"radius_cm":9999},"skies":{"heat":{"ambient_sky":9}}}
            """));
        t.Check("portrait clamps safety bounds",
            Math.Abs(portraitClamp.GetProperty("ambient").GetProperty("direction_follow_rate").GetDouble() - 20) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("ambient").GetProperty("sky_up_weight").GetDouble() - 0.1) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("local").GetProperty("fade_end_cm").GetDouble() - 4000) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("sun_facing").GetProperty("align_low").GetDouble() - 0.9) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("sun_facing").GetProperty("align_high").GetDouble() - 0.95) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("fire_response").GetProperty("radius_cm").GetDouble() - 2000) < 1e-6
            && Math.Abs(portraitClamp.GetProperty("skies").GetProperty("heat").GetProperty("ambient_sky").GetDouble() - 2) < 1e-6);
        var portraitMissing = Parse(Config("portrait", null, false));
        t.Check("portrait missing falls back to managed defaults",
            !portraitMissing.GetProperty("loaded").GetBoolean()
            && Math.Abs(portraitMissing.GetProperty("skies").GetProperty("night").GetProperty("local_intensity").GetDouble() - 2000) < 1e-6);

        var pendulum = Parse(Config("pendulum", Data("threebody-pendulum-art.json")));
        t.Check("pendulum real config normalized",
            pendulum.GetProperty("loaded").GetBoolean() && pendulum.GetProperty("valid").GetBoolean()
            && pendulum.GetProperty("assets").GetProperty("bob").GetString()!.EndsWith(".SM_Pendulum_Bob")
            && Math.Abs(pendulum.GetProperty("perf").GetProperty("cull_tower_cm").GetDouble() - 84000) < 1e-6);
        var pendulumClamp = Parse(Config("pendulum", """
            {"enabled":true,"assets":{"bob":"/Game/A","towerA":"/Game/B","towerB":"/Game/C","lintel":"/Game/D",
            "swingRig":"/Game/E","pulley":"/Game/F","anchor":"/Game/G","pullRopeShort":"/Game/H","pullRopeLong":"/Game/I"},
            "worker":{"rope_exit_top_m":9},"perf":{"cull_tower_cm":999999}}
            """));
        t.Check("pendulum clamps and object paths",
            pendulumClamp.GetProperty("valid").GetBoolean()
            && pendulumClamp.GetProperty("assets").GetProperty("bob").GetString() == "/Game/A.A"
            && Math.Abs(pendulumClamp.GetProperty("worker").GetProperty("rope_exit_top_m").GetDouble() - 3) < 1e-6
            && Math.Abs(pendulumClamp.GetProperty("perf").GetProperty("cull_tower_cm").GetDouble() - 96000) < 1e-6);

        var fab = Parse(Config("fab", Data("chaoge-fab-pass01.json")));
        t.Check("fab real config normalized",
            fab.GetProperty("valid").GetBoolean() && fab.GetProperty("rocks").GetArrayLength() > 0
            && Math.Abs(fab.GetProperty("campfire_vfx").GetProperty("scale").GetDouble() - 1.1) < 1e-6);
        var fabClamp = Parse(Config("fab", """
            {"campfire_vfx":{"scale":99,"sound_volume":2},"rocks":[
              {"id":"bad","mesh":"","triangles":1,"scale":99},
              {"id":"too_many","mesh":"/Game/R","triangles":99999,"scale":1},
              {"id":"ok","mesh":"/Game/R","triangles":100,"scale":99,"cull_cm":1}],
             "foliage":[{"mesh":"/Game/F","triangles":1,"cull_start_cm":999999,"instances":[{"scale":99}]}]}
            """));
        t.Check("fab clamps and filters entries",
            Math.Abs(fabClamp.GetProperty("campfire_vfx").GetProperty("scale").GetDouble() - 3) < 1e-6
            && Math.Abs(fabClamp.GetProperty("campfire_vfx").GetProperty("sound_volume").GetDouble() - 1) < 1e-6
            && fabClamp.GetProperty("rocks").GetArrayLength() == 1
            && Math.Abs(fabClamp.GetProperty("rocks")[0].GetProperty("scale").GetDouble() - 8) < 1e-6
            && Math.Abs(fabClamp.GetProperty("rocks")[0].GetProperty("cull_cm").GetDouble() - 3000) < 1e-6
            && fabClamp.GetProperty("foliage").GetArrayLength() == 1
            && Math.Abs(fabClamp.GetProperty("foliage")[0].GetProperty("cull_start_cm").GetDouble() - 30000) < 1e-6
            && Math.Abs(fabClamp.GetProperty("foliage")[0].GetProperty("instances")[0].GetProperty("scale").GetDouble() - 4) < 1e-6);

        var ruins = Parse(Config("ruins", Data("threebody-dark-ruins-pass01.json")));
        t.Check("ruins real config normalized",
            ruins.GetProperty("valid").GetBoolean() && ruins.GetProperty("assets").GetArrayLength() == 4
            && ruins.GetProperty("rocks").GetArrayLength() > 0
            && ruins.GetProperty("portal_center_cm").GetArrayLength() == 3);
        var ruinsInvalid = Parse(Config("ruins", """{"assets":[{"id":"a","mesh":"/Game/A"}],"rocks":[]}"""));
        t.Check("ruins requires portal assets and rocks", !ruinsInvalid.GetProperty("valid").GetBoolean());

        var guards = Parse(Config("guards", Data("threebody-guard-pass01.json"),
            anchors: new[] { 100.0, 200.0, 30.0, 400.0, 500.0, 60.0 }));
        t.Check("guards real config normalized",
            guards.GetProperty("valid").GetBoolean()
            && guards.GetProperty("guards").GetArrayLength() == 4
            && guards.GetProperty("guards")[0].GetProperty("id").GetString() == "GuardGateL"
            && guards.GetProperty("guards")[2].GetProperty("id").GetString() == "CourtKing"
            && Math.Abs(guards.GetProperty("guards")[2].GetProperty("x_cm").GetDouble() - 100) < 1e-6
            && guards.GetProperty("guards")[3].GetProperty("id").GetString() == "WarehouseWatch"
            && guards.GetProperty("preview").GetProperty("actions").GetArrayLength() == 4
            && guards.GetProperty("preview").GetProperty("lights").GetArrayLength() == 9);
        var guardClamp = Parse(Config("guards", """
            {"assets":{"source_mesh":"S","body_mesh":"B","head_mesh":"H","anim_blueprint":"ABP",
              "animations":{"idle":{"path":"/Game/I","rate":99}},
              "grooms":[{"name":"skip","asset":"","binding":""},{"name":"g","asset":"/Game/G","binding":"/Game/GB"}]},
             "guards":[{"id":"","scale":1},{"id":"g","scale":99,"idle_phase":9,"idle_anim":""}],
             "preview":{"hint":"","env_active_radius_cm":999999,"lights":[],"fill_intensity":10,
               "fill_radius_cm":999999,"actions":["idle","missing"]}}
            """));
        t.Check("guards clamps defaults and legacy fill",
            guardClamp.GetProperty("valid").GetBoolean()
            && guardClamp.GetProperty("assets").GetProperty("grooms").GetArrayLength() == 1
            && Math.Abs(guardClamp.GetProperty("assets").GetProperty("animations").GetProperty("idle").GetProperty("rate").GetDouble() - 3) < 1e-6
            && guardClamp.GetProperty("guards").GetArrayLength() == 1
            && Math.Abs(guardClamp.GetProperty("guards")[0].GetProperty("scale").GetDouble() - 1.8) < 1e-6
            && Math.Abs(guardClamp.GetProperty("guards")[0].GetProperty("idle_phase").GetDouble() - 0.999) < 1e-6
            && guardClamp.GetProperty("guards")[0].GetProperty("idle_anim").GetString() == "idle"
            && guardClamp.GetProperty("preview").GetProperty("hint").GetString()!.Contains("朝歌卫士")
            && Math.Abs(guardClamp.GetProperty("preview").GetProperty("env_active_radius_cm").GetDouble() - 12000) < 1e-6
            && guardClamp.GetProperty("preview").GetProperty("actions").GetArrayLength() == 1
            && guardClamp.GetProperty("preview").GetProperty("lights").GetArrayLength() == 1
            && guardClamp.GetProperty("preview").GetProperty("lights")[0].GetProperty("name").GetString() == "LegacyFill"
            && Math.Abs(guardClamp.GetProperty("preview").GetProperty("lights")[0].GetProperty("radius_cm").GetDouble() - 4000) < 1e-6);

        var hero = Parse(Config("hero-next", Data("threebody-hero-next.json")));
        t.Check("hero-next real config normalized",
            hero.GetProperty("loaded").GetBoolean() && hero.GetProperty("valid").GetBoolean()
            && hero.GetProperty("assets").GetProperty("material_bases").EnumerateObject().Count() == 7
            && hero.GetProperty("assets").GetProperty("animations").GetProperty("idle").GetProperty("path").GetString()!.EndsWith(".MM_Idle")
            && Math.Abs(hero.GetProperty("expression").GetProperty("action_gain").GetDouble() - 1.8) < 1e-6
            && Math.Abs(hero.GetProperty("animation").GetProperty("walk_to_jog_speed_hi_cm_s").GetDouble() - 435) < 1e-6);
        var heroClamp = Parse(Config("hero-next", """
            {"pass":"HERO_NEXT","assets":{"source_mesh":"S","body_mesh":"B","head_mesh":"H","anim_blueprint":"ABP",
              "animations":{"idle":{"path":"/Game/I","natural_speed_cm_s":5},"walk":{"path":"/Game/W"},"jog":{"path":"/Game/J"}},
              "material_bases":{"M":"/Game/M"}},
             "appearance":{"scale":99,"source_mesh_yaw_offset_deg":-999,"materials":{"body_slots":[
               {"slot":"s","base":"b","tint_color":[9,9,9],"tint_resolution":9999}]}},
             "performance":{"body_forced_lod":99,"max_tint_resolution":1},
             "expression":{"blink_interval_sec":0,"blink_seconds":1,"action_gain":99},
             "animation":{"calibrate_samples":999,"walk_to_jog_speed_lo_cm_s":300,"walk_to_jog_speed_hi_cm_s":0,
               "max_crouch_drop_cm":0,"pickup_duration":0.01,"strike_duration":0.01,"bow_duration":0.01,"cover_duration":0.01}}
            """));
        t.Check("hero-next clamps and duration defaults",
            heroClamp.GetProperty("valid").GetBoolean()
            && Math.Abs(heroClamp.GetProperty("appearance").GetProperty("scale").GetDouble() - 1.1) < 1e-6
            && Math.Abs(heroClamp.GetProperty("appearance").GetProperty("source_mesh_yaw_offset_deg").GetDouble() + 180) < 1e-6
            && heroClamp.GetProperty("appearance").GetProperty("materials").GetProperty("body_slots")[0].GetProperty("tint_color")[0].GetDouble() == 2.5
            && heroClamp.GetProperty("appearance").GetProperty("materials").GetProperty("body_slots")[0].GetProperty("tint_resolution").GetInt32() == 2048
            && heroClamp.GetProperty("performance").GetProperty("body_forced_lod").GetInt32() == 8
            && heroClamp.GetProperty("performance").GetProperty("max_tint_resolution").GetInt32() == 64
            && Math.Abs(heroClamp.GetProperty("expression").GetProperty("blink_interval_sec").GetDouble() - 1) < 1e-6
            && Math.Abs(heroClamp.GetProperty("expression").GetProperty("blink_seconds").GetDouble() - 0.6) < 1e-6
            && Math.Abs(heroClamp.GetProperty("expression").GetProperty("action_gain").GetDouble() - 4) < 1e-6
            && heroClamp.GetProperty("animation").GetProperty("calibrate_samples").GetInt32() == 64
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("walk_to_jog_speed_hi_cm_s").GetDouble() - 320) < 1e-6
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("max_crouch_drop_cm").GetDouble() - 58) < 1e-6
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("pickup_duration").GetDouble() - 0.85) < 1e-6
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("strike_duration").GetDouble() - 0.7) < 1e-6
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("bow_duration").GetDouble() - 0.65) < 1e-6
            && Math.Abs(heroClamp.GetProperty("animation").GetProperty("cover_duration").GetDouble() - 0.55) < 1e-6);
        var wrongPass = Parse(Config("hero-next", """{"pass":"OTHER","assets":{}}"""));
        t.Check("hero-next rejects wrong pass", !wrongPass.GetProperty("valid").GetBoolean()
            && wrongPass.GetProperty("reason").GetString() == "pass");
    }
}

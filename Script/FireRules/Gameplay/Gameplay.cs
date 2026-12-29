using System;
using System.Globalization;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// World objects stay in UE. This entry point consumes immutable, transient snapshots.
internal static class Gameplay
{
    private static string[] Strings(JsonElement r, string name)
    {
        var values = r.GetProperty(name);
        string[] result = new string[values.GetArrayLength()];
        int i = 0;
        foreach (var value in values.EnumerateArray()) result[i++] = value.GetString() ?? "";
        return result;
    }

    private static int[] Indices(JsonElement r)
    {
        var values = r.GetProperty("indices");
        int[] result = new int[values.GetArrayLength()];
        int i = 0;
        foreach (var value in values.EnumerateArray()) result[i++] = value.GetInt32();
        return result;
    }

    internal static string Dispatch(JsonElement r)
    {
        switch (r.GetProperty("rule").GetString())
        {
            case "region": return RegionRules.Evaluate(r);
            case "motion": return MotionRules.Evaluate(r);
            case "water": return WaterRules.Evaluate(r);
            case "residency": return ResidencyRules.Evaluate(r);
            case "console": return ConsoleRules.Evaluate(r);
            case "progress": return ProgressRules.Evaluate(r);
            case "waypoint": return WaypointRules.Evaluate(r);
            case "impact": return ImpactRules.Evaluate(r);
            case "checkpoint": return CheckpointRules.Evaluate(r);
            case "revival": return RevivalRules.Evaluate(r);
            case "portal": return PortalRules.Evaluate(r);
            case "epilogue": return EpilogueRules.Evaluate(r);
            case "rescue": return RescueRules.Evaluate(r);
            case "shade": return ShadeRules.Evaluate(r);
            case "route": return RouteRules.Evaluate(r);
            case "interaction": return InteractionRules.Evaluate(r);
            case "travel": return TravelRules.Evaluate(r);
            case "steering": return SteeringRules.Evaluate(r);
            case "swing": return SwingRules.Evaluate(r);
            case "gait": return GaitRules.Evaluate(r);
            case "splash": return SplashRules.Evaluate(r);
            case "routestate": return RouteStateRules.Evaluate(r);
            case "runState": return ThreeBody.GameplayRules.RunState.Evaluate(r);
            case "flow": return AdventureFlow.Evaluate(r);
            case "panel": return PanelRules.Evaluate(r);
            case "action": return ActionRules.Evaluate(r);
            case "tick": return TickRules.Evaluate(r);
            case "arrival": return ArrivalRules.Evaluate(r);
            case "shadesample": return ShadeSampleRules.Evaluate(r);
            case "clock": return ClockRules.Evaluate(r);
            case "display": return DisplayRules.Evaluate(r);
            case "director": return DirectorRules.Evaluate(r);
            case "story": return StoryRules.Evaluate(r);
            case "boxtimeline": return BoxTimelineRules.Evaluate(r);
            case "recovery": return RecoveryRules.Evaluate(r);
            case "control": return ControlRules.Evaluate(r);
            case "spawn": return SpawnRules.Evaluate(r);
            case "terrain": return TerrainRules.Evaluate(r);
            case "chapter": return ChapterRules.Evaluate(r);
            case "pose": return PoseRules.Evaluate(r);
            case "posture": return PostureRules.Evaluate(r);
            case "companion": return CompanionRules.Evaluate(r);
            case "closeSession": return FrameSchedule.Close(r);
            case "frameSchedule": return FrameSchedule.Evaluate(r);
            case "zones": return WorldZones.Evaluate(r);
            case "intent": return PlayerIntent.Evaluate(r);
            case "narrative": return RunSession.Narrative(r);
            case "gmRuntime": return GmRuntime.Evaluate(r);
            case "sceneRuntime": return SceneRuntime.Evaluate(r);
            case "hudRuntime": return HudRuntime.Evaluate(r);
            case "survival": return RunSession.Survival(r);
            case "runCheckpoint": return RunSession.Evaluate(r);
            case "storyLine": return StoryLines.Evaluate(r);
            case "viewFrame": return ViewFrame.Evaluate(r);
            case "archive": return RunArchive.Evaluate(r);
            case "adventure": return AdventureConfig.Evaluate(r);
            case "catalog": return Loc.Dispatch(r);
            case "text": return TextRules.Evaluate(r);
            case "cue": return QuestEvents.Evaluate(r);
            case "releaseBox": return RunSession.ReleaseBox(r);
            case "boxStep": return BoxSteps.Evaluate(r);
            case "timed": return TimedChallenge.Evaluate(r);
            case "talk":
                return Talk(r);
            case "observeGate":
                if (!r.GetProperty("shade").GetBoolean()) return "shade";
                if (r.GetProperty("lake").GetInt32() < 3) return "lake";
                return r.GetProperty("count").GetInt32() >= r.GetProperty("target").GetInt32() ? "done" : "start";
            case "observe": return Observe(r);
            case "objective": return Objectives.Describe(r);
            case "sky": return InventoryRules.NextSky(r.GetProperty("index").GetInt32()).ToString(CultureInfo.InvariantCulture);
            case "prophecy": return InventoryRules.NextProphecy(r.GetProperty("index").GetInt32()).ToString(CultureInfo.InvariantCulture);
            case "ration":
                int status = InventoryRules.UseRation(r.GetProperty("count").GetInt32(), r.GetProperty("warmth").GetSingle(), out float warmth);
                return FormattableString.Invariant($"{status}|{warmth:R}");
            case "gmFilter":
                return string.Join(",", GmRules.Filter(Strings(r,"labels"), Strings(r,"commands"), Indices(r), r.GetProperty("query").GetString() ?? ""));
            case "gmStar":
                return string.Join(",", GmRules.Toggle(Indices(r), r.GetProperty("index").GetInt32(), r.GetProperty("actions").GetInt32()));
            case "gmTouch":
                return string.Join(",", GmRules.Touch(Indices(r),r.GetProperty("index").GetInt32(),12));
            case "dialogue":
                return Dialogue(r.GetProperty("speaker").GetString() ?? "", r.GetProperty("text").GetString() ?? "");
            case "formation":
                return Formation(r.GetProperty("shelf").GetBoolean(), r.GetProperty("atH").GetBoolean());
            case "hud": return ObjectiveParts(r.GetProperty("text").GetString() ?? "");
            default: throw new FormatException("Unknown gameplay rule");
        }
    }

    private static string Observe(JsonElement r)
    {
        double distance = r.GetProperty("distance").GetDouble();
        double speed = r.GetProperty("speed").GetDouble();
        float delta = r.GetProperty("delta").GetSingle();
        float duration = r.GetProperty("duration").GetSingle();
        RunStateSession? state = RunState.Find(r);
        if (state == null)
        {
            float elapsed = r.GetProperty("elapsed").GetSingle();
            if (distance > 1850 || (elapsed > 0.45f && speed > 160)) return "cancel";
            if (elapsed + delta < duration) return "wait";
            return r.GetProperty("count").GetInt32() == 0 ? "first" : "complete";
        }
        float next = state.ObserveTimer + delta;
        if (distance > 1850 || (next > 0.45f && speed > 160))
        {
            state.ObserveTimer = 0;
            state.bObserving = false;
            return "cancel|0|0";
        }
        if (next < duration)
        {
            state.ObserveTimer = next;
            state.bObserving = true;
            return FormattableString.Invariant($"wait|{next:R}|1");
        }
        string decision = state.ObserveCount == 0 ? "first" : "complete";
        state.ObserveTimer = 0;
        state.bObserving = false;
        return decision + "|0|0";
    }

    // Return stable dialogue group IDs. Lines and the current cursor belong to the world.
    private static string Talk(JsonElement state)
    {
        bool Has(string key) => state.GetProperty(key).GetBoolean();
        int Number(string key) => state.GetProperty(key).GetInt32();
        if (!Has("box")) return "a_box_help";
        if (!Has("fire")) return "b_fire_talk";
        if (!Has("shade")) return Number("phase") == 4 ? "c_handoff_help" : "c_before_shade";
        if (!Has("rift")) return "c_after_handoff";
        if (Number("lake") < 3) return "d_lake_talk";
        if (Number("count") < Number("target")) return "e_observe_talk";
        if (!Has("stars")) return "e_stars";
        if (!Has("pendulum")) return Number("region") == 5 ? "f_intro" : "e_after";
        if (!Has("prophecy")) return Number("gate") <= 1 ? "g_outside" : "g_inside_talk";
        if (!Has("revived")) return "h_shore";
        if (!Has("celebrated")) return "h_after_revive";
        return !Has("carrying") && Has("stored") ? "h_shore" : "h_after_celebration";
    }

    internal static string Dialogue(string speaker, string text)
    {
        string prefix = speaker + "：";
        return speaker.Length == 0 || text.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) ? text : prefix + text;
    }

    internal static string Formation(bool onShelf, bool atH)
    {
        // action, then two slots: trailing/lateral distance, speed, stop and warp radii, preferred side.
        int action = onShelf ? 1 : atH ? 2 : 0;
        return FormattableString.Invariant($"{action}|430|120|440|50|4200|1|620|-120|435|70|4600|-1");
    }

    internal static string ObjectiveParts(string text)
    {
        int split = text.IndexOf('：');
        if (split < 0) split = text.IndexOf(':');
        string label = split < 0 ? "" : text[..split].Trim();
        string body = split < 0 ? text : text[(split+1)..].Trim();
        return label + "\n" + body.TrimEnd('。');
    }
}

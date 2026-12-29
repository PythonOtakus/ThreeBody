using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

// A single narrative event commits state, journal entries, toast lifetime and dialogue cue together.
internal static class QuestEvents
{
    private static string Cue(string journal="",string extra="",string toast="",float seconds=0,
        string dialogue="",string changes="") =>
        FormattableString.Invariant($"{changes}|{StoryLines.Text(journal)}|{StoryLines.Text(extra)}|{StoryLines.Text(toast)}|{seconds:R}|{dialogue}");

    internal static string Evaluate(JsonElement r) => r.GetProperty("event").GetString() switch
    {
        "intro" => Cue(journal:"Line002", extra:"Line003", toast:"Line001", seconds:6.4f),
        "boxComplete" => Cue(journal:"Line004", toast:"Line005", seconds:4.2f, changes:"bBoxDoneSeen=1"),
        "coolFirst" => Cue(toast:"Line006", seconds:2.8f),
        "sunOverhead" => Cue(journal:"Line007", toast:"Line008", seconds:4.8f, dialogue:"c_overhead", changes:"ShadeHoldSeconds=0,CNewShadeHold=0"),
        "ledge" => Cue(journal:"Line009", toast:"Line010", seconds:4.0f, changes:"bUpperStepDone=1"),
        "cliff" => Cue(journal:"Line011", toast:"Line012", seconds:4.0f, changes:"bUpperClimbDone=1"),
        "iceEntry" => Cue(journal:"Line013", toast:"Line014", seconds:3.0f, dialogue:"c_lower_ice", changes:"ThinIceTimer=0"),
        "iceAssist" => Cue(journal:"Line015", toast:"Line016", seconds:3.8f, changes:"bLowerIceAid=1"),
        "iceBreak" => Cue(journal:"Line017", toast:"Line018", seconds:3.4f),
        "iceCrossed" => Cue(journal:"Line019"),
        "lowerSafe" => Cue(journal:"Line020", toast:"Line021", seconds:4.0f, changes:"bLowerIceCleared=1"),
        "lowerExit" => Cue(journal:"Line022", toast:"Line023", seconds:4.0f, changes:"bLowerIceCleared=1"),
        "shelf" => Cue(journal:"Line024", toast:"Line025", seconds:4.8f, dialogue:"d_lake_start", changes:"bFollowerOnShelf=0,bBoxOnShelf=0,bLakeSoaked=0,LakeSoakTimer=0"),
        "limit" => Cue(journal:"Line026", toast:"Line027", seconds:3.0f, dialogue:"d_lake_gate"),
        "soakDone" => Cue(journal:"Line028", toast:"Line029", seconds:4.4f, dialogue:"d_lake_done", changes:"LakeSoakTimer=0"),
        "pendulumFirst" => Cue(journal:"Line030", toast:"Line031", seconds:3.8f, dialogue:"f_cross_1"),
        "pendulumSecond" => Cue(journal:"Line032", toast:"Line033", seconds:4.2f, dialogue:"f_cross_2", changes:"bPendulumPassed=1"),
        "crawl" => Cue(journal:"Line034", changes:"bPatrolLowDone=1,bPatrolTaken=1"),
        "patrolDone" => Cue(journal:"Line035", toast:"Line036", seconds:4.6f, dialogue:"f_passed", changes:"bPendulumPassed=1"),
        "crawlHint" => Cue(toast:"Line037", seconds:3.8f, dialogue:"f_patrol_low"),
        "climbHint" => Cue(toast:"Line038", seconds:2.4f),
        "palaceEntered" => Cue(toast:"Line039", seconds:4.4f, changes:"bGateInsideIntroSeen=1"),
        "palaceLeft" => Cue(journal:"Line040", toast:"Line041", seconds:4.6f, dialogue:"g_exit"),
        "shadeArrive" => Cue(journal:"Line042"),
        "stopObservation" => Cue(toast:"Line043", seconds:2.8f, changes:"bObserving=0,ObserveTimer=0"),
        "firstLight" => Cue(journal:"Line044", toast:"Line045", seconds:4.0f),
        "secondLight" => Cue(journal:"Line046", toast:"Line047", seconds:4.8f),
        "oldShadow" => Cue(journal:"Line048", toast:"Line049", seconds:4.2f, dialogue:"c_old_shade", changes:"COverheadTimer=0,bCOverheadAnnounced=0"),
        "newShadow" => Cue(journal:"Line050", toast:"Line051", seconds:4.8f, dialogue:"c_new_shade"),
        "legacyShadow" => Cue(journal:"Line052", toast:"Line053", seconds:4.0f),
        "rockAssist" => Cue(journal:"Line054", toast:"Line055", seconds:4.2f, dialogue:"c_fail_2", changes:"bCAid=1"),
        "rockFail" => Cue(journal:"Line056", toast:"Line057", seconds:3.8f, dialogue:"c_fail_once"),
        "shelfAssist" => Cue(journal:"Line058", toast:"Line059", seconds:3.8f, changes:"bLakeAid=1"),
        "shelfFail" => Cue(journal:"Line060", toast:"Line061", seconds:3.8f),
        "heatCheckpoint" => Cue(journal:"Line062", toast:"Line063", seconds:3.8f),
        "heatRegion" => Cue(journal:"Line064", toast:"Line065", seconds:3.8f),
        "freezeCheckpoint" => Cue(journal:"Line066", toast:"Line067", seconds:3.8f, changes:"WetTimer=0"),
        "freezeRegion" => Cue(journal:"Line068", toast:"Line069", seconds:3.8f),
        "rationRetry" => Cue(toast:"Line070", seconds:2f),
        "pendulumAssist" => Cue(journal:"Line072", toast:"Line071", seconds:4.2f, dialogue:"f_fail_aid", changes:"bPendulumAid=1"),
        "pendulumFail" => Cue(journal:"Line073", toast:"Line074", seconds:3.8f),
        "pendulumRespawn" => Cue(journal:"Line075", toast:"Line076", seconds:3.8f),
        "woodPickup" => Cue(journal:"Line078"),
        "fireStrike" => Cue(journal:"Line079"),
        "fireLit" => Cue(journal:"Line080"),
        "talkAtCamp" => Cue(journal:"Line081"),
        "dryWood" => Cue(journal:"Line082"),
        "starDialogue" => Cue(journal:"Line083", changes:"bStarDialogDone=1"),
        "transport" => Cue(journal:"Line084"),
        _ => "reject"
    };
}

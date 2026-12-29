using System.Globalization;
using System.Text.Json;

namespace ThreeBody.FireRules.Tests;

/// <summary>
/// JSON 协议测试：每次请求都只携带外部状态快照（与 C++ 桥接调用方式一致）。
/// 协议处理器没有任何可变静态状态，因此“每次独立调用、只传状态”即等价于热重载后的恢复路径。
/// </summary>
internal static class ProtocolTests
{
    private const string InitialState =
        "{\"woodCarried\":0,\"woodCollected\":0,\"strikeCount\":0,\"lit\":false,\"strikeCooldown\":0,\"sparkTimer\":0,\"igniteTimer\":0,\"burnTime\":0,\"sparkBurstSerial\":0,\"feedbackSerial\":0}";

    private const string DirtyState =
        "{\"woodCarried\":2,\"woodCollected\":5,\"strikeCount\":2,\"lit\":true,\"strikeCooldown\":0.62,\"sparkTimer\":0.46,\"igniteTimer\":1.15,\"burnTime\":9.5,\"sparkBurstSerial\":4,\"feedbackSerial\":6}";

    public static void Run(TestContext t)
    {
        RunResetAndPickupTests(t);
        RunStrikeSequenceTests(t);
        RunTransientAndReplayTests(t);
        RunWarmthProtocolTests(t);
        RunBodyRateTests(t);
        RunClimateTests(t);
        RunGameplayTests(t);
        RunRunStateTests(t);
        RecoveryFlowTests.Run(t);
        BoxVisualTests.Run(t);
        SceneConfigTests.Run(t);
        CheckRuntimeSources(t);
        RunErrorHandlingTests(t);
    }

    private static void RunRunStateTests(TestContext t)
    {
        static string Send(object request)
        {
            using var reply = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(request)));
            return reply.RootElement.GetProperty("result").GetString()!;
        }
        const string op = "gameplay";
        const int protocol = 1;
        static bool Ok(string json)
        {
            using var doc = JsonDocument.Parse(json);
            return doc.RootElement.GetProperty("ok").GetBoolean();
        }
        static JsonElement State(string json)
        {
            using var doc = JsonDocument.Parse(json);
            return doc.RootElement.GetProperty("state").Clone();
        }
        string Init(string session, object? fields = null) =>
            Send(fields == null
                ? new { op, protocol, rule = "runState", session, mode = "init" }
                : new { op, protocol, rule = "runState", session, mode = "init", fields });
        string Apply(string session, object fields) =>
            Send(new { op, protocol, rule = "runState", session, mode = "apply", fields });

        Init("rift-yaw");
        var ledge = Apply("rift-yaw", new { TraverseKind=1, TraverseYawStart=-61.5f, TraverseYawEnd=-29f, TraverseDuration=.65f });
        t.Check("rift signed approach and target", Ok(ledge) && State(ledge).GetProperty("TraverseYawStart").GetSingle()==-61.5f);
        t.Check("rift still rejects negative duration", !Ok(Apply("rift-yaw", new { TraverseDuration=-.1f })));
        t.Check("rift rejects unbounded heading", !Ok(Apply("rift-yaw", new { TraverseYawEnd=9999f })));
        string init = Init("run-state", new { Thaw = 1.5f, ProphecyStage = 2, PendulumHitCooldown = 1.25f, CurrentRegion = 1 });
        var initState = State(init);
        t.Check("runstate init defaults", Ok(init)
            && initState.GetProperty("Thaw").GetSingle() == 1.5f
            && initState.GetProperty("ProphecyStage").GetInt32() == 2
            && initState.GetProperty("PendulumHitCooldown").GetSingle() == 1.25f
            && initState.GetProperty("CPhase").GetInt32() == 0
            && initState.GetProperty("CurrentIceZone").GetInt32() == -1
            && initState.GetProperty("CurrentRegion").GetInt32() == 1
            && initState.GetProperty("WenwangTalkKey").GetString() == "");
        string applied = Apply("run-state", new
        {
            CPhase = 2, bUpperStepDone = true, IceZonesCrossed = 3, WenwangTalkKey = "e_stars",
            Thaw = 2.5f, RationCount = 1, bCarryingScroll = true, bHeadCovered = true
        });
        var appliedState = State(applied);
        t.Check("runstate apply", Ok(applied)
            && appliedState.GetProperty("CPhase").GetInt32() == 2
            && appliedState.GetProperty("bUpperStepDone").GetBoolean()
            && appliedState.GetProperty("IceZonesCrossed").GetUInt32() == 3u
            && appliedState.GetProperty("WenwangTalkKey").GetString() == "e_stars"
            && appliedState.GetProperty("Thaw").GetSingle() == 2.5f
            && appliedState.GetProperty("RationCount").GetInt32() == 1
            && appliedState.GetProperty("bCarryingScroll").GetBoolean()
            && appliedState.GetProperty("bHeadCovered").GetBoolean());
        string unknown = Apply("run-state", new { NotAField = 1 });
        string badRange = Apply("run-state", new { CPhase = 9 });
        var unchanged = State(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "snapshot" }));
        t.Check("runstate apply rejects bad patches", !Ok(unknown) && !Ok(badRange)
            && unchanged.GetProperty("CPhase").GetInt32() == 2);

        string SnapshotRun() => State(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "snapshot" })).GetRawText();
        var beforeRejected = SnapshotRun();
        string BadImport = Apply("run-state", new { RationCount = 9, ProphecyStage = 99 });
        t.Check("runstate atomic multi-field rejection",
            !Ok(BadImport) && SnapshotRun() == beforeRejected);
        t.Check("runstate unknown field rejection",
            !Ok(Apply("run-state", new { RationCount = 9, NotAField = 1 })) && SnapshotRun() == beforeRejected);
        t.Check("runstate invalid field type rejection",
            !Ok(Apply("run-state", new { RationCount = 9, Thaw = "hot" })) && SnapshotRun() == beforeRejected);
        t.Check("runstate invalid import preserves active game",
            !Ok(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "import", state = new { LakeStage = 42 } })) && SnapshotRun() == beforeRejected);
        t.Check("runstate invalid init preserves active game",
            !Ok(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "init", fields = new { GateStage = -1 } })) && SnapshotRun() == beforeRejected);
        Ok(Apply("run-state", new { bObserving = true, ObserveTimer = 1.25f, TraverseKind = 3, TraverseTime = 0.5f, TraverseDuration = 2.0f }));
        t.Check("runstate frame reset clears only transient fields",
            Ok(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "frameReset",
                observe = true, traverse = true }))
            && State(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "snapshot" })) is var reset
            && !reset.GetProperty("bObserving").GetBoolean()
            && reset.GetProperty("ObserveTimer").GetSingle() == 0f
            && reset.GetProperty("TraverseKind").GetInt32() == 0
            && reset.GetProperty("TraverseTime").GetSingle() == 0f
            && reset.GetProperty("CurrentRegion").GetInt32() == 1);

        string cue = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "cue", @event = "shelf" });
        using (var cueDoc = JsonDocument.Parse(cue))
        {
            var root = cueDoc.RootElement;
            var st = root.GetProperty("state");
            t.Check("runstate cue writes and text", root.GetProperty("ok").GetBoolean()
                && root.GetProperty("group").GetString() == "d_lake_start"
                && root.GetProperty("journal").GetString()!.Length > 0
                && !st.GetProperty("bFollowerOnShelf").GetBoolean()
                && !st.GetProperty("bBoxOnShelf").GetBoolean()
                && !st.GetProperty("bLakeSoaked").GetBoolean()
                && st.GetProperty("LakeSoakTimer").GetSingle() == 0f);
        }
        t.Check("runstate cue rejects unknown", !Ok(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "cue", @event = "absent" })));
        string oldShadow = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "chapter", @event = "oldShadow", target = 2 });
        string newShadow = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "chapter", @event = "newShadow", target = 2 });
        using (var oldDoc = JsonDocument.Parse(oldShadow))
        using (var newDoc = JsonDocument.Parse(newShadow))
        {
            var oldRoot = oldDoc.RootElement;
            var newRoot = newDoc.RootElement;
            t.Check("runstate chapter sparse writes",
                oldRoot.GetProperty("ok").GetBoolean()
                && oldRoot.GetProperty("state").GetProperty("CPhase").GetInt32() == 2
                && newRoot.GetProperty("ok").GetBoolean()
                && newRoot.GetProperty("state").GetProperty("CPhase").GetInt32() == 4
                && newRoot.GetProperty("state").GetProperty("bShadeChallengePassed").GetBoolean()
                && newRoot.GetProperty("sky").GetInt32() == 0);
        }
        string shelf = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "chapter", @event = "shelf", target = 2 });
        using (var shelfDoc = JsonDocument.Parse(shelf))
        {
            var root = shelfDoc.RootElement;
            t.Check("runstate chapter sky and lake", root.GetProperty("ok").GetBoolean()
                && root.GetProperty("state").GetProperty("LakeStage").GetInt32() == 1
                && root.GetProperty("sky").GetInt32() == 2);
        }
        string iceBreak = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "chapter", @event = "iceBreak", target = 2 });
        using (var iceDoc = JsonDocument.Parse(iceBreak))
            t.Check("runstate chapter ice failure", iceDoc.RootElement.GetProperty("ok").GetBoolean()
                && iceDoc.RootElement.GetProperty("state").GetProperty("LowerIceFails").GetInt32() == 1);

        string gate1 = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "gate", gate = 0, heroX = 1.0, heroZ = 0.0,
            pendulumX = 0.0, pendulumZ = 0.0, normalX = 1.0, normalZ = 0.0, width = 2.6, range = 8.0, hit = false });
        string gate2 = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "gate", gate = 0, heroX = -1.0, heroZ = 0.0,
            pendulumX = 0.0, pendulumZ = 0.0, normalX = 1.0, normalZ = 0.0, width = 2.6, range = 8.0, hit = false });
        t.Check("runstate gate crossing", gate1 == "1|0|0" && gate2 == "-1|1|1");
        Apply("run-state", new { bPendulumPassed = true });
        string resetPassed = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "resetCrossing" });
        var resetState = State(resetPassed);
        t.Check("runstate reset keeps passed", Ok(resetPassed)
            && resetState.GetProperty("gate0").GetBoolean()
            && resetState.GetProperty("PendulumCrossCount").GetInt32() == 1);
        Apply("run-state", new { bPendulumPassed = false });
        var failedReset = State(Send(new { op, protocol, rule = "runState", session = "run-state", mode = "resetCrossing" }));
        t.Check("runstate reset clears unfinished", !failedReset.GetProperty("gate0").GetBoolean()
            && failedReset.GetProperty("PendulumCrossCount").GetInt32() == 0
            && failedReset.GetProperty("gate0Prev").GetInt32() == 0);

        // ---- AdventureFlow command mapping ----
        string RiftFlow(int bits, bool routeChanged = false, string iceEvent = "none", float iceTimer = 0, float failWarmth = 0, bool hasCheckpoint = false, int zone = -1) =>
            Send(new { op, protocol, rule = "flow", mode = "Rift", bits, zone, routeChanged, route = 2, mask = 4u, iceEvent, iceTimer, failWarmth, hasCheckpoint });
        float[] IceLook(float age,bool hot) => Array.ConvertAll(Send(new {op,protocol,rule="tick",mode="IceLook",age,hot,dt=.2f,thaw=.5f,timer=.75f,window=1.5f}).Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));
        t.Check("rift plate and thaw",IceLook(-1,true)[0]>.5f && IceLook(-1,false)[0]<.5f && IceLook(-1,false)[1]>.5f);
        t.Check("rift plunge",IceLook(.4f,true)[3]>120 && IceLook(.4f,true)[5]==1);
        t.Check("rift rescue and release",IceLook(1.6f,false)[6]==1 && IceLook(2.7f,false)[7]==0 && IceLook(8,false)[2]==0);
        string IceExit(float span,bool ambient) => Send(new {op,protocol,rule="tick",mode="Rift",span,ambient,ground=true,vz=0,RiftRoute=2,distUpperAnchor1=8000,bUpperStepDone=false,bUpperClimbDone=false,distUpperAnchor2=8000,distLowerDryCheckpoint=8000,distLadderFoot=8000,distLadderTop=8000,zone=-1,CurrentIceZone=0,count=2,ThinIceTimer=.5,IceZonesCrossed=2,bLowerIceCleared=false,distLowerExit=8000,crack=1.5,bLowerIceAid=false,extra=.9,warmth=80,loss=8,LowerIceFails=0});
        t.Check("ice retreat no credit",IceExit(.6f,false).StartsWith("32|2|2|"));
        t.Check("ice crossing credits route",IceExit(1.8f,false).StartsWith("224|2|3|"));
        t.Check("ice free roam no quest advance",IceExit(1.8f,true).StartsWith("32|2|2|"));
        float[] Sheet(float ice,int sky,float feet=8,float age=-1,float distance=0,float impact=0,bool solid=true,float peak=0) =>
            Array.ConvertAll(Send(new {op,protocol,rule="water",mode="sheet",dt=.2f,ice,sky,feet,age,distance,impact,peak,solid,near=true,depth=320,stress=0,moving=true}).Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));
        t.Check("sheet cold", Sheet(.98f,1,solid:false)[1]==1 && Sheet(.3f,1,solid:false)[1]==0);
        t.Check("sheet heat", Sheet(.82f,2)[1]==0);
        t.Check("sheet impact", Sheet(1,1,impact:510)[5]==1 && Sheet(1,1,impact:80)[5]==0);
        t.Check("sheet low frame landing", Sheet(1,1,impact:220,peak:105)[5]==1 && Sheet(1,1,impact:120,peak:18)[5]==0);
        t.Check("sheet swimming", Sheet(1,1,-125)[4]==1 && Sheet(1,1,-125,8,50)[2]==0);
        t.Check("sheet exit", Sheet(1,1,-125,0,165)[6]==1 && Sheet(1,1,8,9,400)[2]<0);
        string riftLedge = RiftFlow(1);
        string riftBreak = RiftFlow(8 | 16 | 512, iceEvent: "advance", failWarmth: 8f, hasCheckpoint: true, zone: 1);
        t.Check("flow rift commands",
            riftLedge == "ev|cue.ledge\ncp|upper1\ngrp|c_upper_1|1|0"
            && riftBreak.Contains("setn|CurrentIceZone|1")
            && riftBreak.Contains("ev|iceBreak")
            && riftBreak.Contains("vitals|ice|8")
            && riftBreak.Contains("ev|cue.iceAssist")
            && riftBreak.EndsWith("iceRescue\nreturn"));
        string riftCross = RiftFlow(32 | 64 | 128, routeChanged: true);
        t.Check("flow rift lower crossing", riftCross.StartsWith("setn|RiftRoute|2\nsetn|IceZonesCrossed|4")
            && riftCross.Contains("ev|cue.iceCrossed")
            && riftCross.Contains("ev|cue.lowerSafe")
            && riftCross.Contains("cp|lowerDry")
            && riftCross.Contains("grp|c_lower_done|1|0"));
        string lakeStart = Send(new { op, protocol, rule = "flow", mode = "Lake", bits = 1, cooledHeat = 5f, soakEvent = "none", soakTimer = 0f, wetSeconds = 12f });
        string lakeDone = Send(new { op, protocol, rule = "flow", mode = "Lake", bits = 8 | 16, cooledHeat = 5f, soakEvent = "advance", soakTimer = 0f, wetSeconds = 12f });
        string lakeLimit = Send(new { op, protocol, rule = "flow", mode = "Lake", bits = 2 | 4 | 8, cooledHeat = 5f, soakEvent = "none", soakTimer = 0f, wetSeconds = 12f });
        t.Check("flow lake commands",
            lakeStart == "ev|shelf\nev|cue.shelf\ncp|lakeShelf"
            && lakeDone.Contains("vitals|soak|5")
            && lakeDone.Contains("setb|bLakeSoaked|1")
            && lakeDone.Contains("ev|lakeDone")
            && lakeDone.Contains("setn|WetTimer|12")
            && lakeDone.EndsWith("cp|lakeShelf")
            && lakeLimit.Contains("ev|returnToShelf")
            && lakeLimit.EndsWith("tp|shelf\nreturn"));
        string patrol = Send(new { op, protocol, rule = "flow", mode = "Patrol", bits = 8 | 16 | 32, timerChanged = true, lowTimer = 0.35f });
        t.Check("flow patrol commands", patrol.StartsWith("setn|PatrolLowTimer|")
            && patrol.Contains("ev|cue.crawl")
            && patrol.Contains("ev|cue.patrolDone")
            && patrol.Contains("cp|patrolLow")
            && patrol.Contains("ev|patrolHint"));
        string traverse = Send(new { op, protocol, rule = "flow", mode = "Traverse", doneKind = 1 });
        t.Check("flow traverse commands", traverse.StartsWith("setn|TraverseKind|0")
            && traverse.Contains("setb|bUpperStepDone|1")
            && traverse.Contains("journal|C")
            && traverse.Contains("toast|4|")
            && traverse.EndsWith("grp|c_upper_1|1|0"));
        string overheadBlock = Send(new { op, protocol, rule = "flow", mode = "Overhead", sunEvent = "block", cooldownReady = true, timer = 1.5f });
        string overheadAdvance = Send(new { op, protocol, rule = "flow", mode = "Overhead", sunEvent = "advance", cooldownReady = false, timer = 0f });
        string overheadWait = Send(new { op, protocol, rule = "flow", mode = "Overhead", sunEvent = "wait", cooldownReady = false, timer = 2.5f });
        t.Check("flow overhead commands",
            overheadBlock == "ev|cue.coolFirst\nev|waitForSun"
            && overheadAdvance.Contains("setb|bCOverheadAnnounced|1")
            && overheadAdvance.Contains("ev|overhead")
            && overheadAdvance.Contains("ev|cue.sunOverhead")
            && overheadWait.StartsWith("setn|COverheadTimer|2.5"));
        string gateLeave = Send(new { op, protocol, rule = "flow", mode = "Gate", result = "leave" });
        string gateIntro = Send(new { op, protocol, rule = "flow", mode = "Gate", result = "intro" });
        t.Check("flow gate commands",
            gateLeave == "ev|palaceExit\nfollowh|-115\nsetb|bFollowerAtH|1\nev|cue.palaceLeft\ncp|hero"
            && gateIntro == "ev|cue.palaceEntered");
        string frame = Send(new { op, protocol, rule = "flow", mode = "Frame", bits = 2 | 4 });
        string afterHelp = Send(new {op,protocol,rule="flow",mode="Frame",bits=2,following=true,previous="a_box_help"});
        t.Check("P5 join after help",afterHelp.EndsWith("grp|a_follow|0|0\nsetn|LineTimer|4.2"));
        t.Check("P5 no duplicate join",!Send(new {op,protocol,rule="flow",mode="Frame",bits=2,following=true,previous="a_follow"}).Contains("grp|"));
        t.Check("flow frame commands", frame == "ev|cue.boxComplete\ncp|hero\nsets|WenwangTalkKey|a_follow\nsetn|WenwangTalkCursor|0");
        string observeFirst = Send(new { op, protocol, rule = "flow", mode = "Observe", decision = "first" });
        string observeComplete = Send(new { op, protocol, rule = "flow", mode = "Observe", decision = "complete" });
        string observeCancel = Send(new { op, protocol, rule = "flow", mode = "Observe", decision = "cancel" });
        t.Check("flow observe commands",
            observeFirst == "ev|first\nev|cue.firstLight\ngrp|e_observe_1|1|0\ncp|hero"
            && observeComplete.Contains("sets|WenwangTalkKey|")
            && observeComplete.Contains("grp|e_observe_2|1|0")
            && observeCancel == "ev|cue.stopObservation");
        string regionArrive = Send(new { op, protocol, rule = "flow", mode = "RegionArrive", phase = 1 });
        t.Check("flow region arrive commands",
            regionArrive.StartsWith("ev|shadeArrival")
            && regionArrive.Contains("setb|bAutoHeatTriggered|1")
            && regionArrive.Contains("setn|CPhase|1")
            && regionArrive.Contains("cp|preShade")
            && regionArrive.Contains("grp|c_arrive|1|0")
            && regionArrive.EndsWith("ev|cue.shadeArrive"));
        string transition = Send(new { op, protocol, rule = "flow", mode = "Transition", @event = "handoff", gateNext = -1, gateDelay = 0f, gateTransit = 2f });
        t.Check("flow transition commands", transition.StartsWith("setn|CPhase|5")
            && transition.Contains("setb|bScrollWithPlayer|1")
            && transition.Contains("setb|bScrollStored|0")
            && transition.Contains("carryvisual")
            && transition.Contains("grp|c_handoff_done|1|0")
            && transition.Contains("setn|LineTimer|2.8")
            && transition.EndsWith("cp|hero"));
        string transitionExit = Send(new { op, protocol, rule = "flow", mode = "Transition", @event = "exit", gateNext = -1, gateDelay = 0f, gateTransit = 2f });
        t.Check("flow transition exit", transitionExit.Contains("sky|blue")
            && transitionExit.Contains("setn|Thaw|1")
            && transitionExit.Contains("followh")
            && transitionExit.Contains("setn|Gas") == false);
        string prophecy = Send(new { op, protocol, rule = "flow", mode = "Prophecy", stage = 0, cooldown = 0f, delay = 2f });
        string prophecyHold = Send(new { op, protocol, rule = "flow", mode = "Prophecy", stage = 0, cooldown = 1f, delay = 2f });
        t.Check("flow prophecy commands", prophecy.StartsWith("setn|ProphecyStage|")
            && prophecy.Contains("setn|ProphecyCooldown|")
            && prophecy.Contains("journal|")
            && prophecy.Contains("toast|")
            && prophecyHold.StartsWith("toast|"));
        string ending = Send(new { op, protocol, rule = "flow", mode = "Ending" });
        t.Check("flow ending commands", ending.StartsWith("setb|bEndingSeen|1\nsky|night\njournal|")
            && ending.Contains("toast|7|"));
        string ration = Send(new { op, protocol, rule = "flow", mode = "Ration", count = 2, warmth = 50f });
        string rationEmpty = Send(new { op, protocol, rule = "flow", mode = "Ration", count = 0, warmth = 50f });
        t.Check("flow ration commands", ration.StartsWith("setn|RationCount|1")
            && ration.Contains("vitals|food|")
            && ration.Contains("toast|")
            && rationEmpty.Contains("setn|RationCount|0")
            && rationEmpty.Contains("toast|2.4|"));
        string join = Send(new { op, protocol, rule = "flow", mode = "Join", key = "missing_group", fallbackText = "fallback line", lineTimer = 0f });
        t.Check("flow join fallback", join.StartsWith("setb|bCompanionsFollowing|1")
            && join.Contains("sets|WenwangTalkKey|missing_group")
            && join.Contains("journal|fallback line")
            && join.Contains("toast|4.8|fallback line")
            && !join.Contains("grp|"));
        string talk = Send(new { op, protocol, rule = "flow", mode = "Talk", key = "missing_group", fallbackCursor = 0, previous = "", cursor = 0, done = false });
        t.Check("flow talk fallback", talk.StartsWith("setn|DialogueCursor|1")
            && talk.Contains("journal|")
            && talk.Contains("toast|4.2|"));
        string customShelf = Send(new { op, protocol, rule = "flow", mode = "Custom", index = 9102, debounce = 0.3f,
            gateTransit = 2f, LakeStage = 1, bFollowerOnShelf = false, bBoxOnShelf = false });
        string customTraverse = Send(new { op, protocol, rule = "flow", mode = "Custom", index = 9105, debounce = 0.3f,
            gateTransit = 2f, vaultTraverse = 0.85f, bUpperStepDone = false, bUpperClimbDone = false,
            distUpper1 = 10f, distUpper2 = 500f });
        string customCelebrate = Send(new { op, protocol, rule = "flow", mode = "Custom", index = 9109, debounce = 0.3f,
            gateTransit = 2f, bFollowerRevived = true, bCelebrationDone = false });
        t.Check("flow custom commands",
            customShelf.StartsWith("setn|PressCooldown|")
            && customShelf.Contains("setb|bFollowerOnShelf|1")
            && customShelf.Contains("placefollower|155")
            && customTraverse.Contains("traverse|1|0.85|-29|upper1To")
            && customTraverse.Contains("toast|1.8|")
            && customCelebrate.Contains("setn|SoakDay|8")
            && customCelebrate.Contains("sky|night")
            && customCelebrate.Contains("grp|h_celebrate|1|0"));
        string head = Send(new { op, protocol, rule = "flow", mode = "ToggleHead", pressCode = "on", text = "covered" });
        string observe = Send(new { op, protocol, rule = "flow", mode = "ObserveStars", shade = true, lake = 3, count = 0, target = 2 });
        string portal = Send(new { op, protocol, rule = "flow", mode = "Portal", stage = 1, crouch = true, transit = 0f, cooldown = 0f, prophecy = 0, gateTransit = 2f, prophecyCooldown = 0f, prophecyDelay = 2f });
        string pick = Send(new { op, protocol, rule = "flow", mode = "PickScroll", pressCode = "pickup", index = 0 });
        string deliver = Send(new { op, protocol, rule = "flow", mode = "DeliverScroll", pressCode = "delivery", delivered = 0, day = 0, lines = 8, unlocked = false, gateTransit = 2f });
        t.Check("legacy recovery completes story",Send(new {op,protocol,rule="flow",mode="Revive",pressCode="ending",adventure=false})
            .StartsWith("setb|bFollowerRevived|1\nsetb|bEndingSeen|1"));
        string revive = Send(new { op, protocol, rule = "flow", mode = "Revive", gate = 4, delivered = 2, need = 2, stage = 1, cooldown = 0f, gateTransit = 2f });
        string pickWood = Send(new { op, protocol, rule = "flow", mode = "PickWood", pressCode = "full", index = 2, fuel = 2f });
        string spark = Send(new { op, protocol, rule = "flow", mode = "IgniteResult", outcome = 2, pressCode = "first", strikeCount = 1 });
        string ignite = Send(new { op, protocol, rule = "flow", mode = "IgniteResult", outcome = 3, pressCode = "strike", strikeCount = 3,
            warmth = 60f, bonus = 35f, seen = false, lineTimer = 0f, queuedLines = 0, hasAdv = true });
        t.Check("flow action commands",
            head == "setb|bHeadCovered|1\nsethead|1\ntoast|2.8|covered"
            && observe.StartsWith("setb|bObserving|1\nsetn|ObserveTimer|0\ntoast|1.8|")
            && portal.Contains("setn|GateStage|2")
            && portal.Contains("sky|night")
            && pick.Contains("setb|bCarryingScroll|1")
            && pick.Contains("carryvisual")
            && pick.Contains("pickscroll|0")
            && deliver.Contains("setn|DeliveredScrolls|1")
            && deliver.Contains("setn|SoakDay|1")
            && deliver.Contains("carryvisual")
            && deliver.Contains("cp|hero")
            && revive.Contains("setn|HReviveCooldown|")
            && revive.Contains("setb|bFollowerRevived|1")
            && pickWood.StartsWith("firewood|2")
            && pickWood.Contains("toast|2.4|")
            && spark.StartsWith("firespark|1")
            && spark.Contains("toast|3.2|")
            && spark.Contains("ev|cue.woodPickup")
            && ignite.StartsWith("ignitionfx\nfirelit\nvitals|fire|")
            && ignite.Contains("ev|cue.fireLit")
            && ignite.Contains("grp|b_fire_lit|0|0")
            && ignite.Contains("setb|bBFireLitSeen|1")
            && ignite.Contains("setn|LineTimer|2.8")
            && ignite.EndsWith("cp|hero"));

        string exported = Send(new { op, protocol, rule = "runState", session = "run-state", mode = "export",
            external = new { Warmth = 88.5f, sky = 2, cpbValid = true, Wood0 = false, CPhase = 99 } });
        using (var exportDoc = JsonDocument.Parse(exported))
        {
            var root = exportDoc.RootElement;
            var st = root.GetProperty("state");
            t.Check("runstate export merges external", root.GetProperty("ok").GetBoolean()
                && st.GetProperty("Warmth").GetSingle() == 88.5f
                && st.GetProperty("sky").GetInt32() == 2
                && st.GetProperty("cpbValid").GetBoolean()
                && !st.GetProperty("Wood0").GetBoolean()
                && st.GetProperty("CPhase").GetInt32() == 4);
        }

        string imported = Send(new { op, protocol, rule = "runState", session = "imported", mode = "import",
            state = new { CPhase = 3, LakeStage = 2, bCarryingScroll = true, Thaw = 1.0f, UnknownSaveKey = 42 } });
        var importedState = State(imported);
        t.Check("runstate import save snapshot", Ok(imported)
            && importedState.GetProperty("CPhase").GetInt32() == 3
            && importedState.GetProperty("LakeStage").GetInt32() == 2
            && importedState.GetProperty("bCarryingScroll").GetBoolean()
            && importedState.GetProperty("Thaw").GetSingle() == 1.0f);

        Init("rs-frame", new { LineTimer = 2f, PressCooldown = 3f, WetTimer = 2f });
        string frame1 = Send(new { op, protocol, rule = "tick", mode = "Frame", stateSession = "rs-frame", dt = 1f, dry = 1f,
            box = false, bBoxDoneSeen = false, following = false, empty = true, TraverseKind = 0, points = 0, CPhase = 0,
            shade = false, bCOverheadAnnounced = false, riftDone = false, bPendulumPassed = false, GateStage = 0, queued = false });
        string frame2 = Send(new { op, protocol, rule = "tick", mode = "Frame", stateSession = "rs-frame", dt = 1f, dry = 1f,
            box = false, bBoxDoneSeen = false, following = false, empty = true, TraverseKind = 0, points = 0, CPhase = 0,
            shade = false, bCOverheadAnnounced = false, riftDone = false, bPendulumPassed = false, GateStage = 0, queued = false });
        var f1 = frame1.Split('|');
        string[] VoiceFrame(float remaining) => Send(new {op,protocol,rule="tick",mode="Frame",stateSession="rs-frame",
            dt=.1f,dry=1f,voiceRemaining=remaining,box=false,bBoxDoneSeen=false,following=false,empty=true,
            TraverseKind=0,points=0,CPhase=0,shade=false,bCOverheadAnnounced=false,riftDone=false,
            bPendulumPassed=false,GateStage=0,queued=true}).Split('|');
        var held=VoiceFrame(5.7f);
        t.Check("P5 voice holds pending line",(int.Parse(held[0])&1)==0 && held[12]=="5.7");
        VoiceFrame(.04f);
        t.Check("P5 release next line",(int.Parse(VoiceFrame(0)[0])&1)==1);
        var f2 = frame2.Split('|');
        t.Check("runstate stateful frame timers", f1.Length == 14 && f2.Length == 14
            && f1[1] == "2" && f1[12] == "1" && f1[13] == "1" && f1[2] == "0" && f1[7] == "0"
            && f2[1] == "1" && f2[12] == "0" && f2[13] == "0", $"f1={frame1} f2={frame2}");

        Init("rs-clock", new { PendulumHitCooldown = 1f, PendulumStreakTimer = 0.5f, PendulumHitStreak = 2 });
        string clock = Send(new { op, protocol, rule = "clock", stateSession = "rs-clock", dt = 0.6f });
        var clockParts = clock.Split('|');
        t.Check("clock stateful window expiry", clockParts.Length == 3
            && TestContext.Nearly(float.Parse(clockParts[0], CultureInfo.InvariantCulture), 0.4f, 1e-4f)
            && clockParts[1] == "0" && clockParts[2] == "0");
        var clockState = State(Send(new { op, protocol, rule = "runState", session = "rs-clock", mode = "snapshot" }));
        t.Check("clock state persisted", clockState.GetProperty("PendulumHitStreak").GetInt32() == 0
            && TestContext.Nearly(clockState.GetProperty("PendulumHitCooldown").GetSingle(), 0.4f, 1e-4f));

        Init("rs-observe", new { ObserveCount = 0, ObserveTimer = 0f, bObserving = true });
        string obs1 = Send(new { op, protocol, rule = "observe", stateSession = "rs-observe", distance = 100, speed = 0, delta = 0.1f, duration = 1.5f });
        string obs2 = Send(new { op, protocol, rule = "observe", stateSession = "rs-observe", distance = 100, speed = 0, delta = 1.5f, duration = 1.5f });
        t.Check("observe stateful wait and first", obs1 == "wait|0.1|1" && obs2 == "first|0|0");
        var obsState = State(Send(new { op, protocol, rule = "runState", session = "rs-observe", mode = "snapshot" }));
        t.Check("observe state reset", !obsState.GetProperty("bObserving").GetBoolean()
            && obsState.GetProperty("ObserveTimer").GetSingle() == 0f);
        Apply("rs-observe", new { ObserveCount = 1, bObserving = true });
        string obs3 = Send(new { op, protocol, rule = "observe", stateSession = "rs-observe", distance = 100, speed = 0, delta = 2f, duration = 1.5f });
        string obsCancel = Send(new { op, protocol, rule = "observe", stateSession = "rs-observe", distance = 1900, speed = 0, delta = 0.1f, duration = 1.5f });
        t.Check("observe stateful complete and cancel", obs3 == "complete|0|0" && obsCancel == "cancel|0|0");
    }

    private static void CheckRuntimeSources(TestContext t)
    {
        // Standalone copies of the library can still run the protocol suite.
        var root = new DirectoryInfo(AppContext.BaseDirectory);
        while (root != null && !File.Exists(Path.Combine(root.FullName, "ThreeBody.uproject")))
            root = root.Parent;
        if (root == null) return;
        string source = Path.Combine(root.FullName, "Stage", "CSharp", "Source", "ThreeBodyFireRules");
        string runtime = Path.Combine(root.FullName, "Script", "FireRules");
        static IEnumerable<string> Files(string dir) =>
            Directory.EnumerateFiles(dir, "*.cs", SearchOption.AllDirectories)
                .Select(path => Path.GetRelativePath(dir, path))
                .Where(path => path.Split(Path.DirectorySeparatorChar)[0] is not ("bin" or "obj"));
        foreach (string relative in Files(source).Union(Files(runtime)).Order())
        {
            string a = Path.Combine(source, relative), b = Path.Combine(runtime, relative);
            t.Check("deployment " + relative, File.Exists(a) && File.Exists(b) &&
                File.ReadAllText(a).ReplaceLineEndings() == File.ReadAllText(b).ReplaceLineEndings());
        }
    }

    private static void RunGameplayTests(TestContext t)
    {
        static string Send(object request)
        {
            using var reply = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(request)));
            return reply.RootElement.GetProperty("result").GetString()!;
        }
        const string op = "gameplay";
        const int protocol = 1;
        t.Check("scene scroll bundle", Send(new {op,protocol,rule="sceneRuntime",mode="manifest",scene=1}).Contains("SM_BoundRolls|/Game/Chaoge/SurfaceNext/Meshes/SM_BoundRolls"));
        string BoxLive(string id)=>Send(new {op,protocol,rule="boxStep",session=id,step=0,anim=0,phase=0,cooldown=0,delay=0,time=0,line=0,lockTime=0,duration=0,elapsed=0,target=0,press=true,locked=false});
        t.Check("box starts",BoxLive("box-test").Split('|')[7]=="3");
        t.Check("box animation lock",BoxLive("box-test").Split('|')[5]=="0");
        for(int i=0;i<24;i++) Send(new {op,protocol,rule="boxtimeline",session="box-test",camera=false,anim=0,step=0,delta=.1,active=false});
        t.Check("box retains progress",BoxLive("box-test").Split('|')[7]=="4" && BoxLive("other-box").Split('|')[7]=="3");
        var cueShelf=Send(new {op,protocol,rule="cue",@event="shelf"}).Split('|');
        t.Check("shelf group",cueShelf.Length==6 && cueShelf[0].Contains("bFollowerOnShelf=0") && cueShelf[5]=="d_lake_start");
        t.Check("intro records",Send(new {op,protocol,rule="cue",@event="intro"}).Split('|')[2].Length>0);
        t.Check("unknown cue",Send(new {op,protocol,rule="cue",@event="absent"})=="reject");
        t.Check("scene water asset",Send(new {op,protocol,rule="sceneRuntime",mode="manifest",scene=1}).Contains("M_ChaogeLakeDeep|/Game/"));
        t.Check("fire retention",Send(new {op,protocol,rule="sceneRuntime",mode="campfire",lit=true,active=true,distance=125,radius=100})=="1");
        t.Check("fire release",Send(new {op,protocol,rule="sceneRuntime",mode="campfire",lit=true,active=true,distance=126,radius=100})=="0");
        string saveTest=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"),"ThreeBody","Saved");
        try
        {
            var runData=new {sky=0,cpSky=0,BoxStep=9,CPhase=1,GateStage=0,LakeStage=0,StrikeCount=0,WoodCarried=1,Warmth=91.5,Heat=0,RescueRemaining=0,JournalSnapshot="[]",QueueSnapshot="",QueuedCount=0};
            string Archive(string mode,bool busy=false,string world="world")=>Send(new {op,protocol,rule="archive",saved=saveTest,mode,busy,world,state=runData});
            var voicedRun=JsonSerializer.Deserialize<Dictionary<string,object>>(JsonSerializer.Serialize(runData))!;
            string VoiceSlot(string mode)=>Send(new {op,protocol,rule="archive",saved=Path.Combine(saveTest,"Voice","ThreeBody","Saved"),mode,slot=2,busy=false,world="world",state=voicedRun});
            t.Check("P5 existing slot",VoiceSlot("save")=="saved");
            voicedRun["P5Voice"]="海人：『我叫海人。』";
            t.Check("P5 old slot loads",VoiceSlot("load")==JsonSerializer.Serialize(runData));
            t.Check("P5 active caption round trip",VoiceSlot("save")=="saved" && VoiceSlot("load")==JsonSerializer.Serialize(voicedRun));
            t.Check("save guard",Archive("save",true)=="busy" && Archive("resume")=="missing");
            string Manual(string mode,int slot)=>Send(new {op,protocol,rule="archive",saved=saveTest,mode,slot,busy=false,world="world",state=runData});
            string Menu(string page,string key,int at=0)=>Send(new {op,protocol,rule="archive",saved=saveTest,mode="menu",page,key,at,title=page=="title",slot=1});
            var project=new DirectoryInfo(AppContext.BaseDirectory);
            while(project!=null && !File.Exists(Path.Combine(project.FullName,"ThreeBody.uproject"))) project=project.Parent;
            if(project!=null)
            {
                string dataDir=Path.Combine(project.FullName,"Content","Data");
                string table=File.ReadAllText(Path.Combine(dataDir,"Localization","GameText.json"));
                using var catalog=JsonDocument.Parse(table);
                var entries=catalog.RootElement;
                string[] Slots(string text)=>System.Text.RegularExpressions.Regex.Matches(text,@"\{\d+[^}]*\}|%[+.0-9]*[dsf%]")
                    .Select(m=>m.Value).Order().ToArray();
                string Role(string lang)=>entries.GetProperty("speaker.0").GetProperty(lang).GetString()!;
                string Line(string lang)=>entries.GetProperty("dialogue.a_follow.01").GetProperty(lang).GetString()!;
                string Caption(string lang)=>Role(lang)+"："+Line(lang);
                voicedRun["P5Voice"]=Caption("zh-Hans");
                voicedRun["JournalSnapshot"]=JsonSerializer.Serialize(new[]{Caption("zh-Hans"),"historical"});
                voicedRun["QueueSnapshot"]=JsonSerializer.Serialize(new[]{new {speaker=Role("zh-Hans"),text=Line("zh-Hans"),hold=3}});
                voicedRun["QueuedCount"]=1;
                t.Check("save localized history",VoiceSlot("save")=="saved");
                foreach(string lang in new[]{"zh-Hant","en","zh-Hans"})
                {
                    Menu("settings","right",5);
                    t.Check("select locale "+lang,Send(new {op,protocol,rule="catalog",saved=saveTest,table})==lang);
                    using var restored=JsonDocument.Parse(VoiceSlot("load"));
                    var snap=restored.RootElement;
                    using var log=JsonDocument.Parse(snap.GetProperty("JournalSnapshot").GetString()!);
                    using var pending=JsonDocument.Parse(snap.GetProperty("QueueSnapshot").GetString()!);
                    t.Check("localized history "+lang,snap.GetProperty("P5Voice").GetString()==Caption(lang) &&
                        log.RootElement[0].GetString()==Caption(lang) && log.RootElement[1].GetString()=="historical" &&
                        pending.RootElement[0].GetProperty("speaker").GetString()==Role(lang) &&
                        pending.RootElement[0].GetProperty("text").GetString()==Line(lang));
                    var bad=entries.EnumerateObject().Where(x=>string.IsNullOrWhiteSpace(x.Value.GetProperty(lang).GetString()) ||
                        !Slots(x.Value.GetProperty(lang).GetString()!).SequenceEqual(Slots(x.Value.GetProperty("zh-Hans").GetString()!))).Select(x=>x.Name).ToArray();
                    t.Check("locale coverage "+lang+" "+string.Join(",",bad),bad.Length==0);
                    using var titleMenu=JsonDocument.Parse(Menu("title","enter"));
                    t.Check("localized menu "+lang,titleMenu.RootElement.GetProperty("action").GetString()=="play" &&
                        titleMenu.RootElement.GetProperty("heading").GetString()==entries.GetProperty("RunArchive.title.616").GetProperty(lang).GetString());
                    foreach(var row in entries.EnumerateObject())
                    {
                        if(!row.Value.TryGetProperty("voice",out var clip)) continue;
                        string caption=row.Value.GetProperty(lang).GetString()!;
                        if(row.Value.TryGetProperty("speaker",out var who))
                            caption=entries.GetProperty(who.GetString()!).GetProperty(lang).GetString()+"："+caption;
                        t.Check("voice "+row.Name+" "+lang,Send(new {op,protocol,rule="catalog",caption})==clip.GetString() &&
                            File.Exists(Path.Combine(dataDir,"P5Voice",clip.GetString()+".pcm")));
                    }
                }
            }
            t.Check("empty archive starts new",JsonDocument.Parse(Menu("title","enter")).RootElement.GetProperty("action").GetString()=="play");
            t.Check("manual save slots isolated",Manual("save",1)=="saved" && Manual("load",2)=="missing" && Archive("resume")=="missing" && Manual("load",1)==JsonSerializer.Serialize(runData));
            foreach(int lane in new[]{1,2,3,4,5,6})
            {
                var sampleLane=JsonSerializer.Deserialize<Dictionary<string,object>>(JsonSerializer.Serialize(runData))!;
                sampleLane["RiftRoute"]=lane;
                sampleLane["CPhase"]=5;
                sampleLane["IceZonesCrossed"]=lane==2?3:0;
                string Slot3(string mode)=>Send(new {op,protocol,rule="archive",saved=Path.Combine(saveTest,"Routes","ThreeBody","Saved"),mode,slot=3,busy=false,world="world",state=sampleLane});
                t.Check($"P4 route {lane} archive",Slot3("save")=="saved" && Slot3("load")==JsonSerializer.Serialize(sampleLane));
            }
            using(var controls=JsonDocument.Parse(Menu("settings","init",3)))
                t.Check("master gain dial is normalized",controls.RootElement.GetProperty("dial").GetDouble()==1);
            using(var preview=JsonDocument.Parse(Menu("load","init",0)))
                t.Check("manual preview has visited bitset",preview.RootElement.GetProperty("mask").GetInt32()>=0);
            using(var exit=JsonDocument.Parse(Menu("load","init",4)))
                t.Check("return row clears the chart",exit.RootElement.GetProperty("mask").GetInt32()==-1);
            t.Check("manual slot bounds",Manual("save",4)=="invalid" && Manual("load",-1)=="invalid");
            t.Check("overwrite requires confirmation",JsonDocument.Parse(Menu("save","enter")).RootElement.GetProperty("page").GetString()=="confirm");
            t.Check("load requires confirmation while playing",JsonDocument.Parse(Menu("load","enter")).RootElement.GetProperty("page").GetString()=="restore");
            t.Check("continue picks latest",JsonDocument.Parse(Menu("title","enter")).RootElement.GetProperty("slot").GetInt32()==1);
            t.Check("settings saved",JsonDocument.Parse(Menu("settings","right")).RootElement.GetProperty("values")[0].GetInt32()==110 && JsonDocument.Parse(Menu("settings","init")).RootElement.GetProperty("values")[0].GetInt32()==110);
            t.Check("explicit resume only",Archive("save")=="saved" && Archive("start")=="fresh");
            t.Check("slot backup",Archive("save")=="saved" && File.Exists(Path.Combine(saveTest,"SaveGames","ThreeBody.run.v1.json.bak")));
            t.Check("incompatible content",Archive("resume",false,"other")=="incompatible");
            t.Check("session resume",Archive("resume")=="queued" && Archive("start")==JsonSerializer.Serialize(runData) && Archive("ack")=="ok" && Archive("start")=="fresh");
            File.WriteAllText(Path.Combine(saveTest,"SaveGames","ThreeBody.run.v1.json"),"{");
            t.Check("truncated save",Archive("resume")=="invalid");
        }
        finally
        {
            var testDir=Directory.GetParent(saveTest)!.Parent!;
            if(testDir.Exists) testDir.Delete(true);
        }
        string GmInput(bool editing, string[] pressed, params string[] held) =>
            Send(new {op,protocol,rule="gmRuntime",task="input",open=true,editing,pressed,held});
        t.Check("gm input typing",GmInput(true, new[]{"Enter"})=="skip");
        t.Check("gm input close during search",GmInput(true, new[]{"F7"})=="close");
        t.Check("gm input mouse priority",GmInput(true, new[]{"RightMouseButton","Enter"})=="keys|mouse|secondary");
        t.Check("gm input modifier",GmInput(false, new[]{"F"},"LeftControl")=="keys|f|control");
        string GmDraw(bool empty,int toastTime=1) => Send(new {op,protocol,rule="gmRuntime",task="draw",editor=true,
            px=0,py=0,pz=0,yaw=0,warmth=50,heat=1,rate=1,sky="test",locked=true,toast="ok",toastTime,saveError=empty,
            x=199,y=170,editing=false,query=false,search="",last=39,tab=empty?2:0,selected=0,recent=1,
            visible=empty?Array.Empty<int>():new[]{21,39},stars=new[]{21}});
        string rendered=GmDraw(false),noStars=GmDraw(true);
        var caps=GmDraw(false,0).Split('\n').Where(line=>line.StartsWith("K ")).Select(line=>line.Split(' ').Last());
        t.Check("gm footer keycaps",caps.SequenceEqual(new[]{"F","Tab","Enter","F7"}));
        t.Check("gm canvas locked and toast",rendered.Contains("恢复温度结算") && rendered.Contains(" ok"));
        t.Check("gm canvas only one favorite", rendered.Contains("S 1 914 472 100 1") && rendered.Split('\n').Count(l=>l.StartsWith("S "))==1);
        t.Check("gm canvas empty and error",noStars.Contains("还没有收藏") && noStars.Contains("无法保存"));
        t.Check("gm managed parity",Send(new {op,protocol,rule="gmRuntime",task="parity"}).StartsWith("22|0|"));
        t.Check("gm save command",Send(new {op,protocol,rule="gmRuntime",args=new[]{"save"}})=="save");
        t.Check("gm resume command",Send(new {op,protocol,rule="gmRuntime",args=new[]{"resume"}})=="resume");
        t.Check("gm messages",Send(new {op,protocol,rule="gmRuntime",task="message",key="usage"})=="参数无效，输入 gm help 查看用法"
            && Send(new {op,protocol,rule="gmRuntime",task="message",key="teleportOk"})=="已传送  ·  gm back 返回"
            && Send(new {op,protocol,rule="gmRuntime",task="message",key="archiveRestored"})=="已恢复上次保存的进度");
        t.Check("gm pos text",Send(new {op,protocol,rule="gmRuntime",task="pos",x=1.234,y=4.5,z=6.7,yaw=90})=="gm tp 1.23 4.50 90.0  ·  海拔 6.70 m");
        t.Check("gm time text",Send(new {op,protocol,rule="gmRuntime",task="time",rate=0.25})=="时间倍率  0.25 ×");
        t.Check("gm edit layout",Send(new {op,protocol,rule="gmRuntime",task="editLayout"})=="64|148|470|26|14|48");
        t.Check("ui text rules",Send(new {op,protocol,rule="text",mode="sky",name="暮色"})=="天象 · 暮色"
            && Send(new {op,protocol,rule="text",mode="arrival",letter="A",name="灰白曙光"})=="抵达 A · 灰白曙光"
            && Send(new {op,protocol,rule="text",mode="regionJournal",letter="A",desc="说明"})=="A：说明"
            && Send(new {op,protocol,rule="text",mode="objectiveFallback"})=="任务更新中"
            && Send(new {op,protocol,rule="text",mode="key",key="boxNotReady"})=="木箱还在准备中");
        t.Check("ui text catalog",Send(new {op,protocol,rule="text",mode="key",key="hud.map.title"})=="朝歌星图"
            && Send(new {op,protocol,rule="text",mode="key",key="hud.fire.title"})=="B 枯树火塘"
            && Send(new {op,protocol,rule="text",mode="key",key="gm.title"})=="观测者终端"
            && Send(new {op,protocol,rule="text",mode="key",key="hud.map.info"}).Contains("解冻 %d%%")
            && Send(new {op,protocol,rule="text",mode="key",key="missing.key"})=="");
        float[] Air(int index,bool wet=false,float speed=0,bool frostPlain=false)=>Array.ConvertAll(Send(new {op,protocol,rule="sceneRuntime",mode="air",index,frostPlain,immersed=wet,speed,elapsed=2f}).Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));
        t.Check("Frost plain dry breath and night drift",Air(0,frostPlain:true)[0]>Air(0)[0] && Air(1,frostPlain:true)[2]>Air(1)[2]);
        t.Check("Frost plain water and heat exclusions",Air(0,true,560,true)[0]==0 && Air(1,true,560,true)[2]==0 && Air(2,frostPlain:true).SequenceEqual(Air(2)));
        t.Check("P3 breath follows exertion",Air(1)[0]>0 && Air(1,false,560)[1]>Air(1)[1] && Air(1,true)[0]==0 && Air(2)[0]==0);
        t.Check("P3 dust and refraction",Air(2)[2]>Air(0)[2] && Air(2)[3]>0 && Air(2,true)[2]==0 && Air(2,true)[3]==0 && Air(3)[2]==0 && Air(0)[3]==0);
        float[] Light(int index,bool frostPlain=false,int preview=0)=>Array.ConvertAll(Send(new {op,protocol,rule="sceneRuntime",mode="lighting",index,frostPlain,preview,dirX=-.77f,dirY=.47f,dirZ=-.51f,
            sunR=255,sunG=226,sunB=194,sunIntensity=4.45f,hemiR=164,hemiG=187,hemiB=224,hemiIntensity=.74f,fogR=102,fogG=120,fogB=140,fogDensity=.00034f}).Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));
        var lamps=new[]{Light(0),Light(1),Light(2),Light(3)};
        var frost=Light(0,true);
        t.Check("AB dawn cold key",frost[5]>frost[3] && frost[6]<lamps[0][6]);
        t.Check("AB distant snow retains contrast",frost[21]>.009f && frost[21]<.013f && frost[21]<lamps[0][21]
            && frost[18]<frost[19] && frost[19]<frost[20] && frost[20]<.18f);
        t.Check("AB preserves climate",Enumerable.Range(1,3).All(i=>Light(i,true).SequenceEqual(lamps[i])));
        t.Check("AB preserves previews",Enumerable.Range(1,4).All(i=>Light(0,true,i).SequenceEqual(Light(0,false,i))));
        t.Check("P3 light protocol",Array.TrueForAll(lamps,l=>l.Length==33 && Array.TrueForAll(l,float.IsFinite) && l[28]>0 && l[21]>0));
        t.Check("P3 direct and bounce",lamps[2][22]<lamps[0][22] && lamps[1][12]>lamps[1][10] && lamps[0][0]*lamps[0][7]>0);
        t.Check("P3 shadow grade",lamps[1][31]>lamps[1][29] && lamps[1][32]<lamps[0][32] && lamps[2][31]>lamps[2][29]);
        float[] React(int skyCode,bool exposed=false,bool nearFire=false,bool moving=false)=>Array.ConvertAll(
            Send(new {op,protocol,rule="companion",mode="listen",sky=skyCode,exposed,nearFire,moving,sunYaw=30,fireYaw=32,elder=true,angle=0,distance=200,prior=0,dt=.1f}).Split('|'),x=>float.Parse(x,CultureInfo.InvariantCulture));
        t.Check("P3 shade releases glare",React(2,true)[0]<0 && React(2)[0]==0 && React(2,true,false,true)[0]==0);
        t.Check("P3 night and hearth",React(1,false,true)[0]>0 && React(1)[1]<React(0)[1] && React(3,false,true)[0]==0);
        string sky=Send(new {op,protocol,rule="sceneRuntime",mode="sky",index=0,dirX=-0.77f,dirY=0.47f,dirZ=-0.51f,
            sunR=255,sunG=226,sunB=194,sunIntensity=4.45f,hemiR=164,hemiG=187,hemiB=224,hemiIntensity=0.74f,fogR=102,fogG=120,fogB=140,fogDensity=0.00034f});
        var skyFields=sky.Split('|');
        t.Check("scene sky parameters",skyFields.Length==22
            && TestContext.Nearly(float.Parse(skyFields[0],CultureInfo.InvariantCulture),-0.74304f,0.002f)
            && TestContext.Nearly(float.Parse(skyFields[2],CultureInfo.InvariantCulture),0.45354f,0.002f)
            && TestContext.Nearly(float.Parse(skyFields[3],CultureInfo.InvariantCulture),1f,1e-4f)
            && TestContext.Nearly(float.Parse(skyFields[6],CultureInfo.InvariantCulture),4.45f*1.45f,1e-3f)
            && TestContext.Nearly(float.Parse(skyFields[13],CultureInfo.InvariantCulture),0.74f*1.82f,1e-3f)
            && TestContext.Nearly(float.Parse(skyFields[17],CultureInfo.InvariantCulture),0.74f*0.92f,1e-3f)
            && TestContext.Nearly(float.Parse(skyFields[21],CultureInfo.InvariantCulture),0.00034f*45f,1e-4f));
        t.Check("scene sky multiplier",float.Parse(Send(new {op,protocol,rule="sceneRuntime",mode="sky",index=1,dirX=0f,dirY=1f,dirZ=0f,
            sunR=100,sunG=100,sunB=100,sunIntensity=1f,hemiR=100,hemiG=100,hemiB=100,hemiIntensity=1f,fogR=100,fogG=100,fogB=100,fogDensity=1f}).Split('|')[6],CultureInfo.InvariantCulture)==1.60f);
        t.Check("scene preview states",Send(new {op,protocol,rule="sceneRuntime",mode="previewToggle",scene=77,count=3,hint=""})=="1|G 进入/退出朝歌卫士验收预览 · F 切换动作"
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewNext",scene=77,count=3,labels=new[]{"攻击","行走","待机"}})=="1|朝歌卫士验收动作 · 行走（F 下一动作 / G 退出）"
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewNext",scene=77,count=3,labels=new[]{"攻击","行走","待机"}}).StartsWith("2|")
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewNext",scene=77,count=3,labels=new[]{"攻击","行走","待机"}}).StartsWith("0|")
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewToggle",scene=77})=="0|已退出朝歌卫士验收预览"
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewNext",scene=77,count=3,labels=new[]{"攻击","行走","待机"}})=="-1|"
            && Send(new {op,protocol,rule="sceneRuntime",mode="previewReset",scene=77})=="ok");
        t.Check("zones raw geometry",Send(new {op,protocol,rule="zones",mode="ice",hero=new[]{10f,10f},centers=new[]{0f,0f,5f,8f,8f,5f}})=="1"
            && Send(new {op,protocol,rule="zones",mode="lake",hero=new[]{0f,0f},center=new[]{300f,0f},radius=2f})=="1"
            && Send(new {op,protocol,rule="zones",mode="lake",hero=new[]{0f,0f},center=new[]{100f,0f},radius=2f})=="0");
        t.Check("swing raw frame",Send(new {op,protocol,rule="swing",mode="cross",heroX=1f,heroZ=0f,pendulumX=0f,pendulumZ=0f,
            normalX=0f,normalZ=1f,width=2.6f,range=8f,prev=-1,hit=false})=="1|1");
        t.Check("checkpoint pendulum clearance",Send(new {op,protocol,rule="routestate",mode="checkpoint",valid=true,dust=150f,
            heroX=10f,heroZ=0f,amplitude=0.197f,pendulums=new[]{0f,0f,1f,10f}})=="1"
            && Send(new {op,protocol,rule="routestate",mode="checkpoint",valid=true,dust=150f,
            heroX=0f,heroZ=0.5f,amplitude=0.197f,pendulums=new[]{0f,0f,1f,10f}})=="0"
            && Send(new {op,protocol,rule="routestate",mode="checkpoint",valid=true,dust=150f,
            heroX=10f,heroZ=0f,amplitude=0.197f,pendulums=new[]{0f,0f,1f,-10f}})=="1"
            && Send(new {op,protocol,rule="routestate",mode="checkpoint",valid=true,dust=150f,
            heroX=0f,heroZ=0.5f,amplitude=0.197f,pendulums=new[]{0f,0f,1f,-10f}})=="0");
        var buoy=Send(new {op,protocol,rule="water",mode="buoyancy",surface=1000f,locZ=900f,ground=800f,halfHeight=88f,
            swimSpeed=355f,flySpeed=228f,dt=.4f,time=0f}).Split('|');
        t.Check("water buoyancy",buoy.Length==4 && TestContext.Nearly(float.Parse(buoy[0],CultureInfo.InvariantCulture),355f,1e-3f)
            && TestContext.Nearly(float.Parse(buoy[1],CultureInfo.InvariantCulture),958f,1e-3f)
            && TestContext.Nearly(float.Parse(buoy[2],CultureInfo.InvariantCulture),0f,1e-3f)
            && TestContext.Nearly(float.Parse(buoy[3],CultureInfo.InvariantCulture),58f*(1-MathF.Exp(-2.8f)),1e-3f));
        var shortFrame=Send(new {op,protocol,rule="water",mode="buoyancy",surface=1000f,locZ=900f,ground=800f,halfHeight=88f,
            swimSpeed=355f,flySpeed=228f,dt=.033f,time=0f}).Split('|');
        t.Check("ice normal frame rise",shortFrame[2]=="155" && shortFrame[3]=="8");
        string[] ChartAt(float mx,float my,int selected=-1,bool mark=false,int pin=-1)=>
            Send(new {op,protocol,rule="hudRuntime",section="chart",w=2200,h=1400,mx,my,selected,mark,pin,select=!mark,current=0,coords=new int[]{-704,204,-496,92,-284,156,-56,24,220,-102,452,-54,662,-154,512,-272}}).Split('|');
        var chart=ChartAt(894,701);
        t.Check("holographic atlas offsets and selects D",chart.Length==18 && chart[1]=="81" && chart[4]=="3" && chart[7]=="-1");
        t.Check("holographic atlas confirms destination",ChartAt(894,701,3)[7]=="3");
        t.Check("holographic atlas marks H independently",ChartAt(1503,383,-1,true)[5]=="7" && ChartAt(1503,383,-1,true,7)[5]=="-1");
        t.Check("holographic atlas ignores margins",ChartAt(15,12)[3]=="-1");
        t.Check("chart projection preserves terrain aspect",chart[16]=="824" && chart[17]=="412");
        t.Check("chart ignores former rail",ChartAt(2110,537)[3]=="-1");
        t.Check("flight floor",Send(new {op,protocol,rule="viewFrame",mode="floor",z=0,ground=9})=="129");
        t.Check("camera run",Send(new {op,protocol,rule="viewFrame",mode="walk",speed=9,fov=55,arm=100,zoom=320,dt=1})=="58.4|320");
        t.Check("look clamp",ThreeBody.GameplayRules.CameraInput.Look(true,false,100,1,12)==(true,72d,12d));
        t.Check("look map",!ThreeBody.GameplayRules.CameraInput.Look(false,true,2,1,8).Apply);
        t.Check("look horizontal",Math.Abs(ThreeBody.GameplayRules.CameraInput.Look(false,false,2,1,8).Yaw-11.3)<.0001);
        var direction=ThreeBody.GameplayRules.PlayerIntent.Direction(90,true);
        t.Check("world axis",System.Math.Abs(direction.X+1)<1e-8 && System.Math.Abs(direction.Y)<1e-8);
        t.Check("axis deadzone",Send(new {op,protocol,rule="intent",mode="move",controller=true,flying=false,value=.001})=="none");
        string Vital(string mode,float a=0,float b=0)=>Send(new {op,protocol,rule="survival",session="life",warmth=4,heat=3,remaining=0,mode,a,b,dt=a,rate=b,checkpoint=true});
        t.Check("survival ownership",Vital("start",80,22)=="80|22|0|0" && Vital("cold",2,-4)=="72|22|0|0" && Vital("soak",5)=="72|5|0|0");
        t.Check("freeze waits for player",Vital("cold",7,-20)=="0|5|0|awaitRecovery" && Vital("cold",12,-20)=="0|5|0|awaitRecovery");
        t.Check("freeze retry keeps vitals",Vital("recoveryTarget")=="0|5|0|checkpoint" && Vital("recoveryTarget")=="0|5|0|checkpoint");
        t.Check("freeze confirmation once",Vital("confirmRecovery")=="45|0|0|checkpoint" && Vital("confirmRecovery")=="reject" && Vital("heal")=="100|0|0|0");
        t.Check("survival reload",Send(new {op,protocol,rule="survival",session="reload",mode="cold",warmth=0,heat=9,remaining=3,dt=1,rate=0})=="0|9|2|0");
        var checkpoint=new[]{100,200,300,-90,2,3,90,12,1};
        string cp=Send(new {op,protocol,rule="runCheckpoint",session="cp",point=checkpoint});
        t.Check("checkpoint store",cp==JsonSerializer.Serialize(checkpoint) && cp==Send(new {op,protocol,rule="runCheckpoint",session="cp"}));
        t.Check("checkpoint reject",Send(new {op,protocol,rule="runCheckpoint",session="cp",point=new[]{0}})=="" && Send(new {op,protocol,rule="runCheckpoint",session="cp"})==cp);
        t.Check("story line",Send(new {op,protocol,rule="storyLine",key="Line001"}).Length>0);
        string Journal(string line)=>Send(new {op,protocol,rule="narrative",mode="append",session="J",snapshot="",line});
        t.Check("session journal",Journal("1")=="[\"1\"]" && Journal("2")=="[\"1\",\"2\"]");
        var freshFire = new {woodCarried=0,woodCollected=0,strikeCount=0,lit=false,strikeCooldown=0,sparkTimer=0,igniteTimer=0,burnTime=0,sparkBurstSerial=0,feedbackSerial=0};
        int Wood(string id)
        {
            using var result=JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(new {op="addWood",session=id,count=1,state=freshFire})));
            return result.RootElement.GetProperty("state").GetProperty("woodCarried").GetInt32();
        }
        t.Check("managed fire authority",Wood("fire-A")==1 && Wood("fire-A")==2 && Wood("fire-B")==1);
        Send(new {op,protocol,rule="closeSession",session="fire-A"});
        t.Check("fire reset after session close",Wood("fire-A")==1);
        t.Check("GM precedence",Send(new {op,protocol,rule="hudRuntime",gm=true,hidden=true,dt=1,clock=42,normal=1}).StartsWith("0.1|2|42|1|"));
        t.Check("map fade",Send(new {op,protocol,rule="hudRuntime",map=true,dt=1,clock=0,normal=1}).StartsWith("0.1|1|0.1|0|1|"));
        t.Check("authored scene",Send(new {op,protocol,rule="sceneRuntime",palaceReady=true}).StartsWith("hall|"));
        t.Check("fallback gate",Send(new {op,protocol,rule="sceneRuntime",palaceReady=false}).StartsWith("gate|"));
        t.Check("gm cold resets rescue",Vital("start",70,22)=="70|22|0|0" && Vital("gmCold")=="0|22|6|0"
            && Vital("cold",2,-5)=="0|22|4|0" && Vital("gmCold")=="0|22|6|0");
        t.Check("gm cold fire recovery",Vital("cold",1,5)=="5|22|0|0" && Vital("heal")=="100|0|0|0");
        t.Check("gm cold help",Send(new {op,protocol,rule="gmRuntime",task="help",editor=true}).Contains("gm cold"));
        t.Check("gm editor menu",Send(new {op,protocol,rule="gmRuntime",editor=true}).Split('\n').Length==44);
        t.Check("gm packaged menu",!Send(new {op,protocol,rule="gmRuntime",editor=false}).Contains("parity"));
        t.Check("gm crew anchor",Send(new {op,protocol,rule="gmRuntime",args=new[]{"tp","crew"},yaw=0})=="point|423|-65|-172");
        string Schedule(string session,bool flying) => Send(new {op,protocol,rule="frameSchedule",session,flying,locked=true,observing=true,traversing=true,adventure=true,clock=5,toast=1,dt=.5});
        t.Check("frame flight",Schedule("one",true)=="5.5|0.5|0|visual|region|fire|box|cancelObserve|cancelTraverse");
        t.Check("frame clock",Schedule("one",false)=="6|0.5|0|visual|region|fire|box|observe|shade|warmth|pendulum|companions|adventure");
        t.Check("frame release",Send(new {op,protocol,rule="closeSession",session="one"})=="1" && Schedule("one",true).StartsWith("5.5|"));
        t.Check("lake edge",Send(new {op,protocol,rule="zones",mode="lake",distance=100,radius=1})=="0");
        t.Check("ice first",Send(new {op,protocol,rule="zones",mode="ice",circles=new[]{3,2,1,1,0,2}})=="1");
        t.Check("intent zoom",Send(new {op,protocol,rule="intent",mode="zoom",current=500,min=50,max=800,steps=1,flying=false})=="375");
        string history="";
        for(int j=0;j<31;j++) history=Send(new {op,protocol,rule="narrative",mode="append",snapshot=history,line="第"+j});
        using(var hist=JsonDocument.Parse(history)) t.Check("journal cap",hist.RootElement.GetArrayLength()==30 && hist.RootElement[0].GetString()=="第1");
        using(var queued=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="enqueue",replace=true,snapshot="",lines=new[]{new{speaker="甲",text="a|b",hold=2.25}}})))
        using(var popped=JsonDocument.Parse(Send(new {op,protocol,rule="narrative",mode="pop",snapshot=queued.RootElement.GetProperty("snapshot").GetString()})))
            t.Check("queue restore", popped.RootElement.GetProperty("hold").GetSingle()==2.25f && popped.RootElement.GetProperty("text").GetString()=="a|b" && popped.RootElement.GetProperty("count").GetInt32()==0);
        string Observe(double distance, double speed, float elapsed, int count=0) =>
            Send(new {op,protocol,rule="observe",distance,speed,elapsed,count,delta=0.1f,duration=2f});
        t.Check("observe brake grace", Observe(1850,200,0.45f)=="wait");
        t.Check("observe leave", Observe(1850.01,0,0)=="cancel");
        t.Check("observe interrupted on final frame", Observe(100,161,1.95f)=="cancel");
        t.Check("observe first", Observe(100,160,1.9f)=="first");
        t.Check("observe after grace", Observe(1850,161,MathF.BitIncrement(0.45f))=="cancel");
        t.Check("observe before threshold", Observe(1850,160,MathF.BitDecrement(1.9f))=="wait");
        t.Check("observe complete", Observe(100,0,1.9f,1)=="complete");
        string Motion(bool sprint,bool carry=false,bool crouch=false) =>
            Send(new {op,protocol,rule="motion",sprint,carry,crouch});
        t.Check("walk speeds", Motion(false)=="435|1300|228");
        t.Check("sprint speeds", Motion(true)=="810|3400|355");
        t.Check("crouch overrides sprint", Motion(true,false,true)=="230|3400|355");
        t.Check("carrying", Math.Abs(float.Parse(Motion(true,true).Split('|')[0],CultureInfo.InvariantCulture)-696.6f)<0.001f);
        string Water(float foot,float depth=160,bool swimming=false,float q=1) =>
            Send(new {op,protocol,rule="water",depth,foot,q,swimming});
        t.Check("enter water",Water(-104)=="7|1");
        t.Check("water surface",Water(2)=="1|1");
        t.Check("water bottom",Water(-470)=="1|1");
        t.Check("water outside",Water(-104,q:1.02f)=="0|1");
        t.Check("swim hysteresis",Water(-104,150,true)=="7|1" && Water(-104,150,false)=="3|0.38");
        t.Check("shallow contact",Water(-103)=="3|0.38");
        string Region(float x,bool nearest=false,int visited=0) =>
            Send(new {op,protocol,rule="region",x,z=0,nearest,visited,points=new[]{0,0,2,4,0,2}});
        t.Check("region tie",Region(2)=="0|1|1");
        t.Check("region revisit",Region(4,false,2)=="1|2|0");
        t.Check("region outside",Region(9)=="-1|0|0");
        t.Check("nearest spawn",Region(9,true,1)=="1|1|0");
        string GM(params string[] args) => Send(new {op,protocol,rule="console",args,yaw=19});
        t.Check("gm empty", GM()=="panel");
        t.Check("gm tp", GM("TP","H")=="region|7" && GM("tp","lake")=="spot|lake");
        t.Check("gm coordinates", GM("tp","33","-21.5","-90")=="point|33|-21.5|-90");
        t.Check("gm yaw", GM("tp","-1","2")=="point|-1|2|19");
        t.Check("gm bounds", GM("tp","756","0")=="bounds");
        t.Check("gm malformed", GM("tp","1e2","3")=="invalid" && GM("time","NaN")=="rateError");
        t.Check("gm time", GM("time","3")=="time|3" && GM("time","3.1")=="rateError");
        t.Check("gm cold command",GM("cold")=="gmCold");
        t.Check("gm sky", GM("sky","Blue")=="sky|3");
        string Waypoint(int current,int visited,bool ordered=false) =>
            Send(new {op,protocol,rule="waypoint",points=new[]{0,0,1,1,2,2},x=2,z=2,current,visited,ordered});
        t.Check("waypoint outside",Waypoint(-1,0)=="2" && Waypoint(-1,0,true)=="0");
        t.Check("waypoint wrap",Waypoint(2,5)=="1" && Waypoint(1,7)=="-1");
        string Progress(string text) => Send(new {op,protocol,rule="progress",text});
        t.Check("last progress",Progress("（1/2） (3/6，E)")=="3|6");
        t.Check("reject progress",Progress("(2/1) (3/12) (5/4)")=="0|0");
        string Scene(float distance,bool preview=false) =>
            Send(new {op,protocol,rule="residency",distance,preview,preload=100,active=20});
        t.Check("stream gates",Scene(101)=="0" && Scene(100)=="1" && Scene(20)=="3" && Scene(120,true)=="3");
        string Impact(int streak,int fails=0,bool aid=false) =>
            Send(new {op,protocol,rule="impact",streak,warmth=50,heat=30,fails,aid,threshold=2});
        t.Check("first impact",Impact(0)=="1|38|30|0|0|0|1.15|4.2|1.6|880");
        t.Check("rescue",Impact(1,1)=="0|45|10|2|1|1|1.8|0|1.6|880");
        t.Check("aid only once",Impact(1,2,true)=="0|45|10|3|0|1|1.8|0|1.6|880");
        string Sample(bool hot=false,int ice=-1,int phase=0) =>
            Send(new {op,protocol,rule="checkpoint",hot,ice,phase,grounded=true,shadePassed=false,lake=0,recent=0,safe=true,timer=1,dt=0.1f,period=1.1f});
        t.Check("checkpoint safe",Sample()=="1|0");
        t.Check("checkpoint unsafe",Sample(true)=="0|1" && Sample(false,0)=="0|1" && Sample(phase:3)=="0|1");
        string Revive(int gate=4,int delivered=2,int stage=0,float cooldown=0) =>
            Send(new {op,protocol,rule="revival",gate,delivered,need=2,stage,cooldown});
        t.Check("revival blocked",Revive(3)=="gate" && Revive(4,1)=="items" && Revive(cooldown:1)=="wait");
        t.Check("revival actions",Revive()=="inspect|1|0.35" && Revive(stage:1)=="revive|2|0.35");
        string Portal(int stage,bool crouch=false,float cooldown=0,float transit=0,int prophecy=0) =>
            Send(new {op,protocol,rule="portal",mode="press",stage,crouch,cooldown,transit,prophecy});
        t.Check("gate report required",Portal(0)=="report");
        t.Check("gate crouch",Portal(1)=="lowIn" && Portal(3)=="lowOut");
        t.Check("gate enter",Portal(1,true)=="enter|2|0.45");
        t.Check("gate wait",Portal(3,true,0.09f)=="wait");
        t.Check("gate transit",Portal(2,transit:0.09f)=="transit");
        t.Check("gate prophecy",Portal(2)=="advance" && Portal(2,prophecy:6)=="done");
        t.Check("gate exit",Portal(3,true)=="exit|4|0.45" && Portal(4)=="after");
        string Location(int stage,float forward,float side,bool seen=false,bool hall=true) =>
            Send(new {op,protocol,rule="portal",mode="location",stage,forward,side,seen,hall,transit=0});
        t.Check("chamber",Location(2,-50,0)=="intro" && Location(2,-60,0)=="wait" && Location(2,-50,0,true)=="wait");
        t.Check("chamber outside",Location(3,4,0)=="leave" && Location(3,4,4)=="wait");
        string Report(int step,bool passed=true) => Send(new {op,protocol,rule="epilogue",mode="report",step,passed});
        t.Check("report blocked",Report(0,false)=="blocked");
        t.Check("report open",Report(0)=="0|1|0" && Report(2)=="2|3|1" && Report(3)=="wait");
        string Delivery(int delivered,int day,bool unlocked) => Send(new {op,protocol,rule="epilogue",mode="delivery",delivered,day,unlocked,lines=8});
        t.Check("first delivery",Delivery(0,0,false)=="1|0|1");
        t.Check("eighth day",Delivery(7,7,true)=="8|7|0" && Delivery(8,8,true)=="9|-1|0");
        string Audience(int step,float cooldown=0,bool ended=false) =>
            Send(new {op,protocol,rule="epilogue",mode="audience",step,cooldown,ended,celebrated=true});
        t.Check("audience debounce",Audience(0,0.3f)=="wait" && Audience(1,0,true)=="wait");
        t.Check("audience ending",Audience(2)=="2|3|0.65");
        t.Check("celebrate", Send(new {op,protocol,rule="epilogue",mode="celebrate",revived=true,celebrated=false})=="8");
        string Rescue(float warmth,float remaining=0,float heat=36,float rate=0) =>
            Send(new {op,protocol,rule="rescue",warmth,remaining,heat,rate,dt=1});
        t.Check("rescue countdown",Rescue(0)=="0|36|5|0");
        t.Check("rescue recovers",Rescue(0,1)=="45|6|0|1");
        t.Check("rescue cancelled",Rescue(0,1,rate:4)=="4|36|0|0");
        t.Check("rescue clamp",Rescue(95,rate:8)=="100|36|0|0");
        string Shade(int phase,bool shade=true,float heat=0,float rate=-16,bool challenge=true) =>
            Send(new {op,protocol,rule="shade",phase,shade,heat,rate,challenge,hold=1,delta=1,duration=2,scale=1,hot=true,passed=false});
        t.Check("shade before",Shade(1)=="sun|0|0|0");
        t.Check("shade overhead",Shade(2)=="wait|1|0|0");
        t.Check("shade new",Shade(3)=="pass|2|0|0");
        t.Check("shade legacy",Shade(0,challenge:false)=="legacy|2|0|0");
        t.Check("shade overheat",Shade(1,false,95,10)=="wait|0|35|1");
        string Route(string mode,int step=0,int stage=1,bool follower=false,bool box=false,float foot=0,float top=500,bool unlocked=false,
            bool climbed=false,bool stepped=false,float a=100,float b=100,bool taken=false) =>
            Send(new {op,protocol,rule="route",mode,step,stage,follower,box,foot,top,unlocked,climbed,stepped,a,b,taken,warmth=98});
        t.Check("handoff",Route("handoff")=="0|1|0" && Route("handoff",3)=="3|4|1");
        t.Check("shelf",Route("shelf")=="follower" && Route("shelf",follower:true)=="store" && Route("shelf",stage:2,box:true)=="take");
        t.Check("ladder",Route("ladder")=="unlockFoot" && Route("ladder",unlocked:true)=="up|3|100" && Route("ladder",foot:390,top:300,unlocked:true)=="down|4|280");
        t.Check("upper",Route("upper")=="vault|1|-29" && Route("upper",stepped:true)=="climb|2|31");
        t.Check("patrol",Route("patrol")=="patrol|5|-71" && Route("patrol",climbed:true)=="wait");
        t.Check("kindling",Route("kindling")=="100" && Route("kindling",taken:true)=="wait");
        string Interaction(params (string name, object value)[] overrides)
        {
            var data = new System.Collections.Generic.Dictionary<string,object> {
                ["op"]=op, ["protocol"]=protocol, ["rule"]="interaction"
            };
            foreach (string key in "adv bBoxOnShelf bCarryingScroll bCelebrationDone bCompanionsFollowing bEndingSeen bFollowerOnShelf bFollowerRevived bHeadCovered bLadderUnlocked bLowerKindlingTaken bPatrolClimbDone bPendulumObserved bPendulumPassed bProphecyComplete bScrollStored bScrollWithPlayer bShadeChallengePassed bUpperClimbDone bUpperStepDone built flying hall lit low observing rift striking transit traversing".Split(' ')) data[key] = false;
            foreach (string key in "CHandoffStep CPhase DeliveredScrolls FinalAudienceStep GateStage HReviveStage LakeStage ObserveCount ObserveTarget ProphecyStage boxIndex fuel hits limit needed required scrollIndex woodIndex".Split(' ')) data[key] = 0;
            foreach (string key in "CHandoffCm FAlcove1Cm LadderFootCm LadderTopCm LakeShelfCm LowerKindlingCm PatrolClimbCm UpperAnchor1Cm UpperAnchor2Cm box fire follower forward height king lateral plaza radius scroll shade stars wen wood".Split(' ')) data[key] = 99999;
            foreach (var item in overrides) data[item.name] = item.value;
            return Send(data);
        }
        t.Check("no target", Interaction()=="None|-1|");
        t.Check("flight blocks pickup", Interaction(("flying",true),("wood",3)).StartsWith("None|-1|飞行"));
        t.Check("box wins", Interaction(("box",90),("radius",100),("built",true),("boxIndex",123),("wen",119),("wood",5))=="TalkWenwang|123|");
        t.Check("box tie", Interaction(("box",90),("radius",100),("built",true),("wen",118)).StartsWith("TalkWenwang|-1|"));
        t.Check("wood edge", Interaction(("wood",330))=="None|-1|");
        t.Check("wood before fire", Interaction(("wood",329),("woodIndex",4),("fire",5)).StartsWith("PickWood|4|"));
        t.Check("delivery priority", Interaction(("bCarryingScroll",true),("plaza",0),("scroll",5)).StartsWith("DeliverScroll|"));
        t.Check("last audience", Interaction(("adv",true),("GateStage",4),("king",1),("bCelebrationDone",true),("scroll",20)).StartsWith("TalkWenwang|9110|"));
        t.Check("dial", Interaction(("adv",true),("GateStage",2),("forward",-54),("lateral",1),("height",25),("hall",true)).Contains("1/6"));
        t.Check("shelf", Interaction(("adv",true),("LakeStage",1),("LakeShelfCm",80),("bFollowerOnShelf",true)).StartsWith("TalkWenwang|9102|卸下"));
        t.Check("ladder", Interaction(("adv",true),("LadderTopCm",40),("bLadderUnlocked",true)).StartsWith("TalkWenwang|9104|沿"));
        t.Check("shade first", Interaction(("adv",true),("shade",300),("CPhase",1),("wen",40)).StartsWith("ToggleHeadCover|"));

        string PressAction(string kind, int index = 0, bool flying = false, double cooldown = 0, bool following = false, int fuel = 2) =>
            Send(new {op, protocol, rule="action", kind, index, flying, observing=false, traversing=false, cooldown, following,
                woodAvailable=true, required=3, fuel, adv=true, box=9001, customBase=9100, delay=.35, boxDone=false});
        t.Check("action flying",PressAction("PickWood",flying:true).StartsWith("toast|2.4|"));
        t.Check("action last wood",PressAction("PickWood")=="full");
        t.Check("action wood cap",PressAction("PickWood",fuel:3)=="ignore");
        t.Check("action box before follow",PressAction("TalkWenwang",9001)=="box");
        t.Check("action join",PressAction("TalkWenwang",-1).StartsWith("join|a_box_help|"));
        t.Check("action custom debounce",PressAction("TalkWenwang",9101,cooldown:.1)=="ignore");
        t.Check("action custom delay",PressAction("TalkWenwang",9101)=="custom|0.35");
        string ActionTalk(bool done,string previous) =>
            Send(new {op,protocol,rule="action",kind="dialogue",key="e_stars",count=2,cursor=1,done,previous});
        t.Check("action talk reset",ActionTalk(false,"a_box_help")=="line|0|1|0");
        t.Check("action talk stars",ActionTalk(false,"e_stars")=="line|1|2|1");
        t.Check("action talk no duplicate",ActionTalk(true,"e_stars")=="line|1|2|0");
        t.Check("action warmth", Send(new {op,protocol,rule="action",kind="warmth",rate=1,other=false,back=true,low=false,lee=true,tier="T",amount="A"}).EndsWith("再加速：按 C 蹲下"));
        t.Check("action warmth label", Send(new {op,protocol,rule="action",kind="warmthLabel",tierCode=5,rate=11.5f})=="背风蹲伏 · 最暖 +11.5/s"
            && Send(new {op,protocol,rule="action",kind="warmthLabel",tierCode=2,rate=3.0f})=="仅胸口暖 +3.0/s"
            && Send(new {op,protocol,rule="action",kind="warmthLabel",tierCode=0,rate=0f})=="未靠火 ±0.0/s");
        t.Check("action warmth tier text", Send(new {op,protocol,rule="action",kind="warmth",other=true,tierCode=1,rate=8.0f})=="其他火源旁：+8.0/s");
        string[] ActionScene(string name) => Send(new {op,protocol,rule="action",kind="transition",@event=name}).Split('|');
        t.Check("action take", ActionScene("take")[5]=="3" && ActionScene("take")[19]=="d_lake_retrieve");
        t.Check("action store", ActionScene("store")[1]=="0" && ActionScene("store")[19]=="");
        t.Check("action enter", ActionScene("enter")[16]=="0" && ActionScene("enter")[17]=="1.8");
        t.Check("action exit", ActionScene("exit")[15]=="1" && ActionScene("exit")[16]=="1");
        t.Check("action revive", ActionScene("revive")[12]=="1" && ActionScene("inspect")[12]=="-1");
        t.Check("action ignition", Send(new {op,protocol,rule="action",kind="ignition",warmth=98,bonus=5,seen=false,lines=0,timer=0})=="100|1|2.8");
        t.Check("action traversal", Send(new {op,protocol,rule="action",kind="traverse",seconds=0})=="0.15");

        string IceStage(float progress) => Send(new {op,protocol,rule="director",mode="thaw",progress});
        t.Check("director solid ice", IceStage(.399f)=="frozen");
        t.Check("director nonblocking ice", IceStage(.4f)=="drift");
        t.Check("director clear lake", IceStage(.88f)=="clear");
        t.Check("director cast",Send(new {op,protocol,rule="director",mode="cast",portalX=1,portalZ=2,normalX=0,normalZ=-1})=="-692|195|2.05|-686|198|2.35|1|-7.5|502|-265|-2.3");
        var phases=Send(new {op,protocol,rule="director",mode="crew",station=0,length=4}).Split('|');
        t.Check("crew ordered pull",phases.Skip(4).SequenceEqual(new[]{"0","3.82","3.68","3.53"}));
        string Act(string tag,int playing=-1,float position=0,float pace=0,bool ground=true)=>Send(new {op,protocol,rule="gait",mode="performance",playing,position,pace,ground,low=false,@event=tag});
        t.Check("performance selection",Act("talk").StartsWith("2|") && Act("pick_wood").StartsWith("1|") && Act("interact")=="0|0|0|0");
        t.Check("performance release",Act("none",0,4.5f).StartsWith("-1|") && Act("none",1,1,100).StartsWith("-1|") && Act("talk",ground:false)=="0|0|0|0");
        string Listen(float angle,bool elder,bool moving=false)=>Send(new {op,protocol,rule="companion",mode="listen",angle,elder,moving,distance=160,dt=.05f,prior=0});
        t.Check("listener attention",Listen(155,true)=="0|0.88" && Listen(35,false,true)=="0|0.96" && Listen(-45,true).StartsWith("-"));
        t.Check("director crew",Send(new {op,protocol,rule="director",mode="crew",station=0,length=1}).StartsWith("-0.315|1|0.99|0.95|0|0.82|"));

        string Display(float heat=65, float rescue=0, bool flying=false, bool shade=false, bool back=false, float danger=.55f) =>
            Send(new {op,protocol,rule="display",sky=2,rescue,heat,warmth=25,shade,covered=true,flying,x=510,y=-148,
                region=0,fireDistance2=0,near=false,danger,wood=3,required=3,back,crouched=true,leeward=true,@lock=false,thaw=.5f});
        t.Check("display at threshold",Display().StartsWith("35|warn|蒙皮遮头"));
        t.Check("display shade precedence",Display(shade:true).StartsWith("35|cool|岩影"));
        t.Check("display rescue precedence",Display(90,1).StartsWith("55|danger|失温求援"));
        t.Check("display flight suppress area",Display(flying:true).StartsWith("32|"));
        t.Check("display best fire",Display(back:true).Contains("已达最佳回暖"));
        t.Check("display pendulum danger",Display(danger:.56f).StartsWith("99|"));

        string PanelInput(string key, bool map=false, bool panel=false, bool fly=false, bool hidden=false) =>
            Send(new {op,protocol,rule="panel",mode="input",key,map,panel,fly,hidden});
        t.Check("panel blocks gameplay",PanelInput("fly",panel:true)=="block");
        t.Check("map blocks interaction",PanelInput("interact",map:true)=="block");
        t.Check("hud unlocks map",PanelInput("hud",map:true)=="hideClose");
        t.Check("flight ascend",PanelInput("jump",fly:true)=="ascend");
        t.Check("flight descend",PanelInput("crouch",fly:true)=="descend");
        string PanelCase(string mode,string[] items,int tab=0,int hit=-1,string query="") =>
            Send(new {op,protocol,rule="panel",mode,commands=new[]{"tp lake","tp bob","panel"},labels=new[]{"Lake","Bob","Close"},
                recent=new[]{1},stars=new[]{0},tab,selected=0,query,keys=items,lines=items,args=items,hit});
        t.Check("panel load dedup",PanelCase("load",new[]{"* tp bob","* TP BOB","> panel","> tp lake"})=="ignore|0|0|0,1,2|1|0|");
        t.Check("panel query delimiter",PanelCase("dispatch",new[]{"search","a|b"})=="show|0|0||0|1|a|b");
        t.Check("panel search alias",PanelCase("dispatch",new[]{"search","水面"})=="show|0|0|0|0|1|水面");
        t.Check("panel wrap",PanelCase("event",new[]{"left"})=="ignore|0|2|0,1,2|0|1|");
        t.Check("panel clear final star",PanelCase("event",new[]{"f"},2)=="removed|2|0|||1|");
        t.Check("panel pin with mouse",PanelCase("event",new[]{"mouse"},0,201)=="added|0|1|0,1,2|1,0|1|");
        t.Check("panel recent update",PanelCase("success",new[]{"tp","lake"},1)=="save|1|0|0,1|0|0,1|");
        t.Check("panel search shortcut",PanelCase("event",new[]{"control","f"}).StartsWith("edit|"));
        t.Check("panel cycle",PanelCase("event",new[]{"tab"},2).StartsWith("ignore|0|"));

        string TickDecision(string mode, params (string key,object val)[] args)
        {
            var data = new System.Collections.Generic.Dictionary<string,object> {
                ["op"]=op, ["protocol"]=protocol, ["rule"]="tick", ["mode"]=mode
            };
            foreach (string key in "bBoxDoneSeen bBoxOnShelf bCOverheadAnnounced bFollowerOnShelf bLowerIceAid bLowerIceCleared bPatrolClimbDone bPatrolLowDone bPendulumPassed bScrollWithPlayer bUpperClimbDone bUpperStepDone box crouched empty following ground hot outside queued rift riftDone safe shade shallow".Split(' ')) data[key] = false;
            foreach (string key in "CPhase CurrentIceZone GateStage LakeStage LowerIceFails PendulumCrossCount RiftRoute TraverseKind count old points zone".Split(' ')) data[key] = 0;
            foreach (string key in "CMessageCooldown FinalAudienceCooldown GateActionCooldown GateTransitTimer HReviveCooldown HintCooldown LakeZoneWarnCooldown LineTimer PatrolLowTimer PendulumDustCooldown PendulumRecentHit PressCooldown ProphecyCooldown ThinIceTimer TraverseDuration TraverseTime WetTimer crack distFAlcove1 distFAlcove2 distLadderFoot distLadderTop distLakeShelf distLowerDryCheckpoint distLowerExit distPatrolLow distUpperAnchor1 distUpperAnchor2 dry dt duration extra heat loss radius rate vz warmth".Split(' ')) data[key] = 0;
            data["IceZonesCrossed"]=0;
            foreach(var entry in args) data[entry.key]=entry.val;
            return Send(data);
        }
        t.Check("tick cooldown and box", TickDecision("Frame",("box",true),("following",true),("empty",true),("queued",true),("dt",1),("PressCooldown",3),("WetTimer",3),("dry",2))=="263|2|0|0|0|0|0|0|0|0|0|0|0|1");
        t.Check("tick ladder",TickDecision("Traverse",("TraverseKind",4),("dt",1),("TraverseDuration",1),("RiftRoute",1))=="1|1|3|4");
        t.Check("tick patrol climbing second",TickDecision("Traverse",("TraverseKind",5),("dt",1),("bPatrolLowDone",true))=="1|1|0|7");
        t.Check("tick thin ice",TickDecision("Rift",("ground",true),("zone",1),("distLowerExit",1200),("crack",1),("extra",2),("bLowerIceAid",true),("LowerIceFails",1),("warmth",40),("loss",10))=="540|2|0|3|30");
        t.Check("tick lower exit overlap",TickDecision("Rift",("ground",true),("zone",1),("crack",1),("extra",2),("bLowerIceAid",true),("LowerIceFails",1),("warmth",40),("loss",10))=="540|2|0|3|30");
        t.Check("tick lake boundary",TickDecision("Lake",("LakeStage",1),("outside",true))=="6|0");
        t.Check("tick lake cooldown",TickDecision("Lake",("LakeStage",1),("bFollowerOnShelf",true),("bBoxOnShelf",true),("ground",true),("shallow",true),("hot",true),("heat",33),("rate",5),("dt",2))=="24|23");
        t.Check("tick patrol crawl second",TickDecision("Patrol",("ground",true),("crouched",true),("dt",1),("duration",1),("bPatrolClimbDone",true),("distFAlcove1",700),("distFAlcove2",700))=="24|1");

        string Trip(float x,float depth,bool lake=false,bool walkable=true) =>
            Send(new {op,protocol,rule="travel",x,z=0,depth,timer=.17f,dt=.01f,ground=true,safe=true,lake,walkable});
        t.Check("travel bounds",Trip(756,0)=="1|0.17");
        t.Check("travel both",Trip(100,351)=="6|0");
        t.Check("travel lake",Trip(100,350,true,false)=="0|0");
        string Crossing(double x,bool hit=false) => Send(new {op,protocol,rule="swing",mode="cross",x,y=0,width=2,range=2,prev=-1,hit});
        t.Check("swing crossing",Crossing(0)=="1|1" && Crossing(2,true)=="1|0" && Crossing(2.1)=="0|0");
        string[] SwingFrame(float time) => Send(new {op,protocol,rule="swing",mode="frame",time,omega=.784f,amplitude=.197f}).Split('|');
        t.Check("swing shared center",SwingFrame(0) is ["0","1",_,"0"]);
        t.Check("swing shared extrema", SwingFrame(MathF.PI/(2*.784f)) is [_,"0",_,"0.197"]
            && SwingFrame(-MathF.PI/(2*.784f)) is [_,"0",_,"-0.197"]);
        t.Check("swing clock",Send(new {op,protocol,rule="swing",mode="clock",time=0,omega=1,amplitude=1,angle=0}).StartsWith("0|1|3.14"));
        t.Check("hit clock",Send(new {op,protocol,rule="clock",dt=1,cooldown=1,window=1,streak=3})=="0|0|0");
        string Middle(int route,int x,int z,int heat=0,bool shade=false,bool carrying=true) =>
            TickDecision("Rift",("ground",true),("zone",-1),("CurrentIceZone",-1),("distUpperAnchor1",9000),("distLowerDryCheckpoint",10000),("distLadderFoot",9000),("distLadderTop",9000),("RiftRoute",route),("east",x),("south",z),("hot",true),("heat",heat),("shade",shade),("carrying",carrying)).Split('|')[1];
        t.Check("P4 middle ordered",Middle(0,-240,96)=="4" && Middle(4,-177,87)=="5" && Middle(5,-114,54)=="6" && Middle(0,-114,54)=="0");
        t.Check("P4 shade and burden",Middle(4,-177,87,72)=="4" && Middle(4,-177,87,72,true)=="5" && Middle(4,-177,87,0,false,false)=="4");
        t.Check("P4 exit cannot bypass ice",TickDecision("Rift",("RiftRoute",2),("zone",-1),("CurrentIceZone",-1),("count",2),("distLowerExit",100),("ground",true)).StartsWith("4|2|0|"));
        t.Check("P4 middle completion",Send(new {op,protocol,rule="routestate",mode="rift",step=false,climb=false,ice=false,ladder=false,route=6})=="12");
        t.Check("P3 preview mapping",GM("sky","stars").StartsWith("sky|1|2|") && GM("sky","dual").StartsWith("sky|2|3|") && GM("sky","triple").StartsWith("sky|2|4|") && GM("sky","dawn").StartsWith("sky|3|1|"));
        string Rift(bool step,bool climb,bool ice,bool ladder) => Send(new {op,protocol,rule="routestate",mode="rift",step,climb,ice,ladder});
        t.Check("rift upper only",Rift(true,true,false,false)=="5");
        t.Check("rift lower only",Rift(false,false,true,false)=="6" && Rift(false,false,false,true)=="6");
        t.Check("rift incomplete",Rift(true,false,false,false)=="0");
        t.Check("rift both",Rift(true,true,true,true)=="7");
        t.Check("heat arrival",Send(new {op,protocol,rule="arrival",region=2,phase=0,lake=0,heated=false,shade=false}).StartsWith("heat|1|5.2|"));
        t.Check("shade sample request",Send(new {op,protocol,rule="shadesample",dt=.1,timer=0,pending=0,raw=false,shade=false})=="probe");
        string Shelf(int stage,int fails,float cm) => Send(new {op,protocol,rule="shadesample",dt=0,timer=0,pending=0,raw=false,shade=false,phase=5,lake=stage,passed=true,aid=false,lakeAid=false,oldDist=0,newDist=0,oldRadius=0,newRadius=0,scale=.75,lakeScale=1,lakeFails=fails,shelfDist=cm});
        t.Check("shelf recovery protects respawn only", Shelf(1,1,0)=="0|0|0|0|0|1|1" && Shelf(2,2,80)=="0|0|0|0|0|1|1");
        t.Check("shelf recovery ends off shelf", Shelf(1,1,201)=="0|0|0|0|0|0|1" && Shelf(3,2,0)=="0|0|0|0|0|0|1");
        t.Check("shelf first visit retains heat", Shelf(1,0,0)=="0|0|0|0|0|0|1");
        t.Check("shade sample transition",Send(new {op,protocol,rule="shadesample",dt=.1,timer=0,pending=.1,raw=true,shade=false,sample=true,phase=1,lake=0,passed=false,aid=true,lakeAid=false,oldDist=5,newDist=5,oldRadius=5,newRadius=1,scale=.75,lakeScale=1})=="0|0|1|1|1|1|0.75");
        t.Check("steer side",Send(new {op,protocol,rule="steering",dist=30,min=30,warp=100,speed=10,dt=.1,along=100,lateral=0,tan=.5,side=0,offsetSq=0,preferred=-1})=="0|0|0|-1|-200");
        t.Check("gait crouch",Send(new {op,protocol,rule="gait",air=false,previous=false,crouch=true,landEnabled=true,jumpEnabled=true,landing=false,walking=false,canWalk=true,speed=60,enter=60,exit=30,natural=60,minRate=.5,maxRate=2,time=0,dt=.01,jumpHold=.5,landHold=.5,vz=0,pending=0,debounce=.1})=="52|1");
        string[] Turn(float turnYaw, bool leftDown, int turnClip=-1, float turnTime=0, bool onFloor=true, bool movingInput=true)
            => Send(new {op,protocol,rule="gait",turnYaw,leftDown,turnClip,turnTime,onFloor,movingInput,
                active=0,air=false,previous=false,crouch=false,landEnabled=false,jumpEnabled=false,landing=false,
                walking=false,canWalk=true,speed=160,enter=60,exit=30,natural=60,minRate=.5,maxRate=2,time=0,
                dt=.033,jumpHold=.5,landHold=.5,vz=0,pending=0,debounce=.1}).Split('|');
        var clips=Send(new {op,protocol,rule="gait",mode="assets",role="turn"}).Split('|');
        foreach(int heading in new[]{-90,-180,90,180})
        foreach(bool foot in new[]{true,false})
        {
            string[] fields=Turn(heading,foot);
            string label=$"Turn_{(heading<0?"L":"R")}_{Math.Abs(heading):000}_{(foot?"L":"R")}foot";
            t.Check(label,fields.Length==10 && int.TryParse(fields[7],out int index)
                && index>0 && index<=clips.Length && clips[index-1].EndsWith(label,StringComparison.Ordinal)
                && float.Parse(fields[8],CultureInfo.InvariantCulture)>0 && float.Parse(fields[9],CultureInfo.InvariantCulture)>0);
        }
        t.Check("turn ignore steering and swimming",Turn(15,true)[7]=="0" && Turn(90,true,onFloor:false)[7]=="0");
        t.Check("turn interrupt and natural exit",Turn(-90,true,0,1)[7]=="0" && Turn(-90,true,0,2)[7]=="-1"
            && Turn(-90,true,0,1,movingInput:false)[7]=="-1" && Turn(-90,true,0,1,onFloor:false)[7]=="-1");
        string Spray(bool wet) => Send(new {op,protocol,rule="splash",swim=true,wet,wasSwim=true,speed=228,impact=590,dist=50,dt=.1,limbs=new[]{new[]{-20,0,-10,0},new[]{0,0,10,0}}});
        t.Check("splash entry",Spray(false).StartsWith("1|1|0|0|"));
        t.Check("splash stroke",Spray(true).StartsWith("0|0|0.13|0.31|0.29|0|"));

        string Story(int stage, float cooldown=0) => Send(new {op,protocol,rule="story",mode="prophecy",stage,cooldown,delay=.1});
        t.Check("story cooldown",Story(5,1).StartsWith("hold|"));
        t.Check("story next",Story(0).StartsWith("advance|1|0.2|g_prophecy_1|") && Story(4).Split('|').Length==7);
        t.Check("story decree",Story(5).Split('|').Length==14 && Story(6).StartsWith("finished|"));
        t.Check("story ending",Send(new {op,protocol,rule="story",mode="ending"}).Split('|').Length==8);

        string[] Timeline(int anim=0,int target=0,float delay=0,int phase=0,float time=0,float elapsed=.95f) =>
            Send(new {op,protocol,rule="boxtimeline",camera=false,active=false,delta=.25f,step=6,anim,elapsed,duration=1,target,phase,time,delay,cooldown=0,press=0}).Split('|');
        t.Check("box frame clamp",Timeline()[0]=="0.1");
        t.Check("box idle sleeps",Timeline()[10]=="0");
        t.Check("box anim pending",Timeline(1,1,elapsed:0)[10]=="1");
        t.Check("box open journal",Timeline(4,4)[14].StartsWith("木箱打开"));
        t.Check("box replay camera",Timeline(6,9)[11]=="1");
        t.Check("box second light",Timeline(delay:.05f,phase:1)[7]=="2");
        t.Check("box light expiry",Timeline(phase:2,time:4.45f)[7]=="0");
        string BoxCamera(int anim, int step=9, float travel2=256) =>
            Send(new {op,protocol,rule="boxtimeline",camera=true,step,anim,flying=false,travel2,speed2=0,distance=1,radius=100,crouched=false,entryCrouched=false});
        t.Check("box replay keep",BoxCamera(6)=="hold");
        t.Check("box exit",BoxCamera(0)=="leave" && BoxCamera(1,1,257)=="leave");
        string BoxCameraClamp(float yaw, float pitch) => Send(new {op,protocol,rule="boxtimeline",camera=true,step=6,anim=6,
            flying=false,travel2=0,speed2=0,distance=1,radius=100,crouched=false,entryCrouched=false,
            ctrlYaw=yaw,ctrlPitch=pitch,baseYaw=10,basePitch=0,entryYaw=0,entryPitch=0});
        t.Check("box camera yaw pitch clamps",BoxCameraClamp(350,60).StartsWith("hold|")
            && BoxCameraClamp(350,60).Split('|').Length==3
            && Math.Abs(float.Parse(BoxCameraClamp(350,60).Split('|')[1],CultureInfo.InvariantCulture)-0f)<1e-3f
            && Math.Abs(float.Parse(BoxCameraClamp(350,60).Split('|')[2],CultureInfo.InvariantCulture)-5f)<1e-3f
            && Math.Abs(float.Parse(BoxCameraClamp(-179,-60).Split('|')[1],CultureInfo.InvariantCulture)-(-16f))<1e-3f
            && Math.Abs(float.Parse(BoxCameraClamp(-179,-60).Split('|')[2],CultureInfo.InvariantCulture)-(-12f))<1e-3f);

        t.Check("sun midpoint",Send(new{op,protocol,rule="recovery",mode="sun",hot=true,phase=2,left=.9f})=="0.5");
        t.Check("blocked rays",Send(new{op,protocol,rule="recovery",mode="shade",blocked=2})=="1");
        t.Check("camp radius",Send(new{op,protocol,rule="recovery",mode="warmth",camp=750,other=749,configured=true,wet=1,drain=1.5f})=="2|1.5");
        t.Check("cold nearest",Send(new{op,protocol,rule="recovery",mode="cold",warmth=0,heat=70,remaining=.1f,rate=0,dt=1,checkpoint=false})=="45|40|0|nearest");
        t.Check("rock aid",Send(new{op,protocol,rule="recovery",mode="collapse",challenge=true,rockFails=1,lake=1,checkpoint=true,warmth=13})=="rock|62|2|1|1");
        t.Check("lake reset",Send(new{op,protocol,rule="recovery",mode="collapse",challenge=false,lakeFails=0,lake=2,checkpoint=false,warmth=17})=="shelf|17|1|0|0");

        t.Check("box unset initial delay",Timeline(1,1,delay:-1)[8]=="0" && Timeline(1,1,delay:-1)[6]=="1");
        t.Check("flight cancel",Send(new {op,protocol,rule="control",mode="frame",flying=true,observing=true,traversing=true,locked=true,toast=2,dt=1})=="7|1|0");
        t.Check("safe boundary",Send(new {op,protocol,rule="control",mode="save",clearance=420,walkable=true})=="1");
        t.Check("swing contact",Send(new {op,protocol,rule="control",mode="hit",cooldown=0,gap=0})=="0");
        t.Check("journal limit",Send(new {op,protocol,rule="control",mode="journal",count=31})=="1");
        t.Check("spawn yaw",Send(new {op,protocol,rule="spawn",mode="yaw",region=1,phase=0,passed=false,x=0,z=20,points=new[]{0,0,0,20}})=="90");
        t.Check("spawn placement",Send(new {op,protocol,rule="spawn",mode="place",following=true,shelf=true,atH=true}).StartsWith("1|440|120|2|"));
        t.Check("patrol end",Send(new {op,protocol,rule="story",mode="finishTraversal",kind=7}).EndsWith("|f_passed"));
        t.Check("climb end",Send(new {op,protocol,rule="story",mode="finishTraversal",kind=6}).Split('|').Length==7);

        string Surface(float hotQ,float y,float slope) => Send(new {op,protocol,rule="terrain",mode="surface",x=10,z=10,y,hotQ,hotY=0,soakQ=2,soakY=0,origin=-768,slope});
        t.Check("terrain deep",Surface(1,-.31f,0)=="deep" && Surface(1,-.3f,0)=="walk");
        t.Check("terrain slope",Surface(2,1,1.36f)=="walk" && Surface(2,1,1.37f)=="blocked");
        t.Check("rescue tie",Send(new {op,protocol,rule="terrain",mode="rescue",valid=true,safe=false,a=1,b=1})=="first");

        string[] Change(string name,int count=2, float warmth=90) => Send(new {op,protocol,rule="chapter",@event=name,ice=1,target=2,count,warmth}).Split('|');
        t.Check("chapter begin",Change("begin")[0]=="2");
        t.Check("chapter consume",Change("eat")[0]=="1" && Change("eat")[1]=="100" && Change("eat")[3].Contains("+10"));
        t.Check("chapter no consumption",Change("eat",0)[0]=="0" && Change("eat",2,100)[0]=="2");
        t.Check("chapter old to new",Change("oldShadow")[0]=="2" && Change("overhead")[0]=="3" && Change("newShadow")[11]=="1");
        t.Check("chapter lake",Change("shelf")[1]=="1" && Change("lakeDone")[4]=="0");
        t.Check("chapter thaw",Change("palaceExit")[5]=="1" && Change("palaceExit")[2]=="4");
        t.Check("chapter ice",Change("iceBreak")[9]=="2");
        t.Check("chapter stars",Change("complete")[3]=="2" && Change("first")[3]=="1");

        string[] Pose(bool air=false,bool was=false,int wood=0,int speed=0) =>
            Send(new {op,protocol,rule="pose",air,was,mode=0,dt=.05,vz=400,threshold=-60,jump=0,fall=0,land=0,jumpLen=1,fallLen=1,landLen=1,fade=.8,weight=0,decayed=0,rising=.5,kind=0,time=0,duration=0,valid=true,now=new[]{0,wood,0,0,0,0,0,0,0,0},last=new int[10],lengths=new[]{1,1,1,1},speed,idle=10,lo=250,hi=400,jogSpeed=500,jogMin=.5,jogMax=2,walkSpeed=150,walkMin=.5,walkMax=2}).Split('|');
        string[] FullPose(bool air=false,bool was=false,int wood=0,int speed=0) =>
            Send(new {op,protocol,rule="pose",air,was,mode=0,dt=.05,vz=400,threshold=-60,jump=0,fall=0,land=0,jumpLen=1,fallLen=1,landLen=1,fade=.8,weight=0,airRate=12,rawSpeed=500,speedRate=10,crouchAlpha=0,crouched=true,crouchRate=10,expr=new[]{.1,0,2,.1,.2,.3,3,.2},kind=0,time=0,duration=0,valid=true,now=new[]{0,wood,0,0,0,0,0,0,0,0},last=new int[10],lengths=new[]{1,1,1,1},speed,idle=10,lo=250,hi=400,jogSpeed=500,jogMin=.5,jogMax=2,walkSpeed=150,walkMin=.5,walkMax=2}).Split('|');
        var facePose = FullPose(wood:1);
        t.Check("full pose gesture and blink",facePose.Length==20 && facePose[16]=="0.2" && facePose[17]=="0.4" && facePose[18]=="0.5" && facePose[19]=="1");
        t.Check("full pose resting face",FullPose()[16]=="0.1");
        t.Check("full pose speed smoothing",facePose[9]=="walk" && facePose[14].StartsWith("196.") && facePose[15].StartsWith("0.393"));
        t.Check("pose jump",Pose(true)[9]=="jump" && Pose(false,true)[9]=="land");
        t.Check("pose action",Pose(wood:1)[8]=="pick_wood" && Pose()[8]=="none");
        t.Check("pose ground",Pose()[9]=="idle" && Pose(speed:150)[9]=="walk" && Pose(speed:500)[9]=="jog");

        string Posture(string mode,bool flying=false,bool crouched=false) => Send(new {op,protocol,rule="posture",mode,flying,crouched});
        t.Check("posture crouch",Posture("crouch")=="2|0" && Posture("crouch",false,true)=="1|0");
        t.Check("posture impact",Posture("impact",false,true)=="9|330" && Posture("impact",true)=="0|0");
        t.Check("posture flight",Posture("flight",false,true)=="5|0");
        string Closing(int step) => Send(new {op,protocol,rule="epilogue",mode="audienceEvent",step,cooldown=0,ended=false,celebrated=true});
        t.Check("closing stages",Closing(0).Contains("|audienceOne|") && Closing(1).Contains("|audienceTwo|") && Closing(2).Contains("|finish|"));

        string Companion(float distance,bool moving=false) => Send(new {op,protocol,rule="companion",mode="movement",distance,dt=.1,hold=0,moving,walk=true,elder=false});
        t.Check("companion warp",Companion(301)=="1|0|0|1|0");
        t.Check("companion hysteresis",Companion(5).Split('|')[2]=="0" && Companion(5,true).Split('|')[2]=="1");
        t.Check("companion fire",Send(new {op,protocol,rule="companion",mode="attention",lit=true,moving=false,speed=0,position=true,fire=110,hero=120})=="1|1");

        string[] Box(int step, int line=0, int phase=0, float time=0, float delay=0, float cooldown=0,
            int anim=0, bool locked=false, bool press=true) =>
            Send(new {op, protocol, rule="boxStep",step,line,phase,time,delay,cooldown,anim,locked,press}).Split('|');
        for (int i=0; i<=9; ++i)
        {
            string[] labels = Box(i,press:false);
            t.Check("box labels "+i, labels.Length==2 && labels.All(x=>x.Length>0));
            string[] action = Box(i);
            t.Check("box response "+i, action.Length==14 && action[12].Length>0);
            if (i<=4) t.Check("box motion "+i, action[7]==(Math.Max(2,i)+1).ToString() && action[9]==action[7]);
        }
        string Placement(bool done,bool following,bool shelf) => Send(new {op,protocol,rule="boxStep",placement=true,done,following,shelf});
        t.Check("box waits at camp",Placement(false,true,false)=="camp" && Placement(true,false,false)=="camp");
        t.Check("box travels and deposits",Placement(true,true,false)=="back" && Placement(true,true,true)=="shelf");
        t.Check("legacy buckle",Box(0,press:false)[1].Contains("铜扣") && Box(1,press:false)[1]==Box(2,press:false)[1]);
        t.Check("box debounce", Box(0,locked:true)[5]=="0");
        t.Check("box animation lock", Box(0,anim:1)[7]=="0");
        t.Check("box first dawn", Box(5)[3]=="1" && Box(5)[4]=="1.55");
        t.Check("box second delayed", Box(6,delay:0.051f)[3]=="0");
        t.Check("box second dawn", Box(6)[3]=="2");
        t.Check("box pause", Box(6,phase:2,time:0.54f)[0]=="6");
        t.Check("box dialogue start", Box(6,phase:2,time:0.55f)[0]=="7");
        var spoken = Enumerable.Range(0,4).Select(i=>Box(7,line:i)).ToArray();
        t.Check("box four lines", spoken.Select(x=>x[12]).Distinct().Count()==4 && spoken.All(x=>x[12]==x[13]));
        t.Check("box dialogue end", spoken[3][0]=="8");
        t.Check("box completion lock", Box(8,cooldown:0.06f)[10]=="0");
        t.Check("box completed", Box(8)[10]=="1" && Box(8)[0]=="9");
        t.Check("box replay", Box(9)[7]=="6" && Box(9)[9]=="9");
        string Timer(string kind, float elapsed, bool active=true, float heat=50, float duration=2) =>
            Send(new {op,protocol,rule="timed",kind,elapsed,active,heat,resume=50,delta=0.5f,duration});
        t.Check("overhead heat", Timer("overhead",0,true,51)=="block|0");
        t.Check("overhead boundary", Timer("overhead",0)=="wait|0.5");
        t.Check("overhead already started", Timer("overhead",1.5f,true,51)=="advance|2");
        t.Check("ice airborne", Timer("ice",1.5f,false)=="wait|1.5");
        t.Check("ice grounded", Timer("ice",1.5f)=="advance|2");
        t.Check("soak decay", Timer("soak",1.5f,false)=="wait|1.25");
        t.Check("soak clamp", Timer("soak",0.1f,false)=="wait|0");
        t.Check("soak complete", Timer("soak",1.5f)=="advance|2");
        t.Check("invalid duration", Timer("ice",1,true,50,0)=="reject|0");
        string Gate(bool shade, int lake, int count) =>
            Send(new {op,protocol,rule="observeGate",shade,lake,count,target=2});
        t.Check("gate shade", Gate(false,0,0)=="shade");
        t.Check("gate lake", Gate(true,2,0)=="lake");
        t.Check("gate observe", Gate(true,3,1)=="start");
        t.Check("gate done", Gate(true,3,2)=="done");
        void Talk(string expected, bool box=true, bool fire=true, bool shade=true, int phase=5,
            bool rift=true, int lake=3, int count=2, bool stars=true, bool pendulum=true,
            int region=7, bool prophecy=true, int gate=4, bool revived=true,
            bool celebrated=true, bool carrying=true, bool stored=false)
        {
            t.Check("dialogue "+expected, Send(new {op,protocol,rule="talk",box,fire,shade,phase,
                rift,lake,count,target=2,stars,pendulum,region,prophecy,gate,revived,celebrated,carrying,stored})==expected);
        }
        Talk("a_box_help",box:false,fire:false);
        Talk("b_fire_talk",fire:false);
        Talk("c_before_shade",shade:false,phase:1);
        Talk("c_handoff_help",shade:false,phase:4);
        Talk("c_after_handoff",rift:false);
        Talk("d_lake_talk",lake:2);
        Talk("e_observe_talk",count:1);
        Talk("e_stars",stars:false);
        Talk("f_intro",pendulum:false,region:5);
        Talk("e_after",pendulum:false,region:4);
        Talk("g_outside",prophecy:false,gate:1);
        Talk("g_inside_talk",prophecy:false,gate:2);
        Talk("h_shore",revived:false);
        Talk("h_after_revive",celebrated:false);
        Talk("h_shore",carrying:false,stored:true);
        Talk("h_after_celebration");
        int[] values = new int[43];
        string Objective() => Send(new {op, protocol, rule="objective", values, box="box-step"});
        void Goal(string expected) => t.Check("goal "+expected, Objective().Contains(expected, StringComparison.Ordinal));
        values[1]=1; values[9]=3; values[12]=2; values[22]=8; values[24]=28;
        Goal("box-step");
        values[2]=1; Goal("A ");
        values[3]=1; Goal("B ");
        values[4]=1; Goal("C ");
        values[26]=1; Goal("蒙皮");
        values[26]=2; Goal("过顶");
        values[26]=3; Goal("新影");
        values[26]=4; Goal("皮卷");
        values[26]=5; values[5]=1; Goal("断层");
        values[27]=2; Goal("薄冰");
        values[27]=1; Goal("翻越");
        values[18]=1; Goal("干石架");
        values[31]=1; values[32]=1; values[33]=1; values[25]=47; Goal("47%");
        values[31]=3; Goal("E ");
        values[11]=2; values[34]=1; Goal("F ");
        values[35]=1; Goal("G ");
        values[40]=4; Goal("H ");
        values[16]=1; Goal("庆典");
        values[42]=1; Goal("回殿");
        values[23]=1; Goal("首章完成");
        t.Check("gm search", Send(new {op,protocol,rule="gmFilter",labels=new[]{"湖","岸"},commands=new[]{"tp lake","tp h"},indices=new[]{1,0},query="水花 LAKE"})=="0");
        string Star(int index) => Send(new {op,protocol,rule="gmStar",indices=new[]{2,4,1,2,29,-1},index,actions=30});
        t.Check("gm star add", Star(5)=="5,2,4,1");
        t.Check("gm star remove", Star(4)=="2,1");
        t.Check("gm star reserved", Star(29)=="2,4,1");
        t.Check("gm recent", Send(new {op,protocol,rule="gmTouch",indices=new[]{2,4,1},index=4})=="4,2,1");
        t.Check("hud", Send(new {op,protocol,rule="hud",text="目标： 前进。"})=="目标\n前进");
        t.Check("speaker once", Send(new {op,protocol,rule="dialogue",speaker="甲",text="甲：测试"})=="甲：测试");
        t.Check("formation shelf", Send(new {op,protocol,rule="formation",shelf=true,atH=true}).StartsWith("1|"));
        t.Check("formation free", Send(new {op,protocol,rule="formation",shelf=false,atH=false}).StartsWith("0|"));
        t.Check("formation H", Send(new {op,protocol,rule="formation",shelf=false,atH=true}).StartsWith("2|"));
        t.Check("sky loop", Send(new {op,protocol,rule="sky",index=3})=="0");
        t.Check("prophecy cap", Send(new {op,protocol,rule="prophecy",index=6})=="6");
        t.Check("no rations", Send(new {op,protocol,rule="ration",count=0,warmth=55})=="0|55");
        t.Check("full", Send(new {op,protocol,rule="ration",count=1,warmth=100})=="1|100");
        t.Check("ration", Send(new {op,protocol,rule="ration",count=1,warmth=40})=="2|85");
        t.Check("cap", Send(new {op,protocol,rule="ration",count=1,warmth=96})=="2|100");
    }

    private static void RunClimateTests(TestContext t)
    {
        foreach (bool hot in new[] { false, true })
        foreach (bool shade in new[] { false, true })
        foreach (bool covered in new[] { false, true })
        foreach (float aid in new[] { 1f, 0.75f, 0.25f })
        {
            var input = new { op = "climate", protocol = 1, hot, shade, covered, aid,
                soak = 2.8f, cool = 14f, wet = 12f, hold = 2f };
            using var result = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(input)));
            var r = result.RootElement;
            bool match = r.GetProperty("ok").GetBoolean() && r.GetProperty("op").GetString() == "climate"
                && r.GetProperty("protocol").GetInt32() == 1 && !r.TryGetProperty("state", out _)
                && r.GetProperty("soak").GetSingle() == input.soak && r.GetProperty("cool").GetSingle() == input.cool
                && r.GetProperty("wet").GetSingle() == input.wet && r.GetProperty("hold").GetSingle() == input.hold;
            float heat = 55, native = heat, wetTimer = input.wet;
            for (int frame = 0; frame < 480; ++frame)
            {
                float dt = frame % 2 == 0 ? 1f / 30 : 1f / 60;
                if (!hot) native -= 9f * dt;
                else if (shade) native -= 16f * dt;
                else native += (covered ? 3f : 10f) * dt * aid;
                native = Math.Clamp(native, 0f, 100f);
                heat = Math.Clamp(heat + r.GetProperty("heat").GetSingle() * dt * r.GetProperty("scale").GetSingle(), 0f, 100f);
                wetTimer = Math.Max(0f, wetTimer - dt * r.GetProperty("dry").GetSingle());
                match &= native == heat;
            }
            t.Check($"climate hot={hot} shade={shade} covered={covered} aid={aid}", match && wetTimer < 0.001f);
        }
        var fields = new Dictionary<string, object> { ["op"]="climate", ["protocol"]=1, ["hot"]=true,
            ["shade"]=false, ["covered"]=false, ["aid"]=1, ["soak"]=2, ["cool"]=14, ["wet"]=12, ["hold"]=2 };
        foreach (var (key, value) in new Dictionary<string, object> { ["protocol"]=2, ["shade"]=1, ["wet"]=-1,
            ["soak"]=0, ["hold"]=0, ["cool"]=101, ["aid"]="NaN" })
        {
            var bad = new Dictionary<string, object>(fields) { [key] = value };
            using var result = JsonDocument.Parse(FireRulesProtocol.Execute(JsonSerializer.Serialize(bad)));
            t.Check($"climate rejects {key}", !result.RootElement.GetProperty("ok").GetBoolean());
        }
    }

    private static void RunBodyRateTests(TestContext t)
    {
        foreach (var (sky, dry) in new[] { ("night", -1.2f), ("dusk", -0.25f), ("heat", -0.1f), ("blue", 0.15f) })
        foreach (float wetScale in new[] { 1f, 2f, 0f, 1.5f })
        foreach (float fire in new[] { 0f, MathF.BitDecrement(0.05f), 0.05f, MathF.BitIncrement(0.05f), 8f })
        {
            string request = JsonSerializer.Serialize(new { protocol = 1, op = "bodyRate", sky, fire, wetScale });
            using var result = JsonDocument.Parse(FireRulesProtocol.Execute(request));
            var r = result.RootElement;
            float expected = fire > 0.05f ? fire : dry < 0f ? dry * wetScale : dry;
            t.Check($"bodyRate {sky} x{wetScale} fire={fire:R}",
                r.GetProperty("ok").GetBoolean() && r.GetProperty("rate").GetSingle() == expected &&
                r.GetProperty("op").GetString() == "bodyRate" && r.GetProperty("protocol").GetInt32() == 1 &&
                !r.TryGetProperty("state", out _));
        }
        foreach (string field in new[] { "1e999", "-1", "null", "\"NaN\"" })
        {
            string request = $$$"""{"protocol":1,"op":"bodyRate","sky":"night","fire":0,"wetScale":{{{field}}}}""";
            using var result = JsonDocument.Parse(FireRulesProtocol.Execute(request));
            t.Check($"bodyRate rejects scale {field}", !result.RootElement.GetProperty("ok").GetBoolean());
        }
    }

    private static void RunResetAndPickupTests(TestContext t)
    {
        (JsonElement resetRoot, string resetState) = SendState("resetAll", DirtyState);
        t.Check(
            "protocol.reset_all_zeroes_everything",
            IsOk(resetRoot) && resetRoot.GetProperty("op").GetString() == "resetAll"
            && resetRoot.GetProperty("protocol").GetInt32() == FireRulesProtocol.ProtocolVersion
            && FieldInt(resetState, "woodCarried") == 0
            && FieldInt(resetState, "woodCollected") == 0
            && FieldInt(resetState, "strikeCount") == 0
            && !FieldBool(resetState, "lit")
            && FieldFloat(resetState, "strikeCooldown") == 0.0f
            && FieldFloat(resetState, "sparkTimer") == 0.0f
            && FieldFloat(resetState, "igniteTimer") == 0.0f
            && FieldFloat(resetState, "burnTime") == 0.0f
            && FieldInt(resetState, "sparkBurstSerial") == 0
            && FieldInt(resetState, "feedbackSerial") == 0);

        string state = InitialState;
        for (int i = 1; i <= 3; i++)
        {
            (JsonElement root, state) = SendState("addWood", state, ",\"count\":1");
            t.Check(
                $"protocol.pick_wood_{i}",
                IsOk(root)
                && root.GetProperty("accepted").GetBoolean()
                && FieldInt(state, "woodCarried") == i
                && FieldInt(state, "woodCollected") == i
                && FieldInt(state, "strikeCount") == 0
                && !FieldBool(state, "lit"));
        }

        string stateBeforeOverflow = state;
        (JsonElement overflowRoot, string overflowState) = SendState("addWood", state, ",\"count\":1");
        t.Check(
            "protocol.wood_cap_rejects_fourth",
            IsOk(overflowRoot)
            && !overflowRoot.GetProperty("accepted").GetBoolean()
            && FieldInt(overflowState, "woodCarried") == 3
            && FieldInt(overflowState, "woodCollected") == 3
            && FieldInt(stateBeforeOverflow, "woodCarried") == 3);

        (JsonElement zeroRoot, string zeroState) = SendState("addWood", InitialState, ",\"count\":0");
        t.Check(
            "protocol.add_wood_zero_rejected",
            IsOk(zeroRoot) && !zeroRoot.GetProperty("accepted").GetBoolean() && FieldInt(zeroState, "woodCarried") == 0);

        // 模拟 C++ 以 double 序列化整数（1.0 / 0.0）的请求形态。
        string cppStyleRequest =
            "{\"protocol\":1.0,\"op\":\"addWood\",\"count\":1.0,\"state\":{\"woodCarried\":2.0,\"woodCollected\":2.0,\"strikeCount\":0.0,\"lit\":false,\"strikeCooldown\":0.0,\"sparkTimer\":0.0,\"igniteTimer\":0.0,\"burnTime\":0.0,\"sparkBurstSerial\":0.0,\"feedbackSerial\":0.0}}";
        JsonElement cppStyleRoot = SendRaw(cppStyleRequest);
        t.Check(
            "protocol.cpp_double_encoded_fields_accepted",
            IsOk(cppStyleRoot)
            && cppStyleRoot.GetProperty("accepted").GetBoolean()
            && FieldInt(cppStyleRoot.GetProperty("state").GetRawText(), "woodCarried") == 3);
    }

    private static void RunStrikeSequenceTests(TestContext t)
    {
        string state = InitialState;
        for (int i = 0; i < 3; i++)
        {
            (_, state) = SendState("addWood", state, ",\"count\":1");
        }

        (JsonElement r1, string s1) = SendState("strike", state);
        t.Check(
            "protocol.strike1_spark_only",
            IsOk(r1)
            && r1.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.SparkOnly
            && r1.GetProperty("outcomeName").GetString() == "SparkOnly"
            && FieldFloat(r1, "warmthBonus") == 0.0f
            && !r1.GetProperty("canStrike").GetBoolean()
            && r1.GetProperty("strikesRemaining").GetInt32() == 2
            && FieldBool(s1, "lit") == false
            && FieldInt(s1, "strikeCount") == 1
            && FieldInt(s1, "woodCarried") == 3
            && FieldInt(s1, "sparkBurstSerial") == 1
            && FieldInt(s1, "feedbackSerial") == 1
            && TestContext.Nearly(FieldFloat(s1, "strikeCooldown"), 0.62f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(s1, "sparkTimer"), 0.46f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(s1, "igniteTimer"), 0.0f, 1.0e-4f));

        (JsonElement r1b, string s1b) = SendState("strike", s1);
        t.Check(
            "protocol.strike_double_press_ignored",
            IsOk(r1b)
            && r1b.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.Ignored
            && FieldInt(s1b, "strikeCount") == 1
            && FieldInt(s1b, "sparkBurstSerial") == 1
            && FieldInt(s1b, "feedbackSerial") == 1
            && FieldInt(s1b, "woodCarried") == 3);

        (_, string sTick1) = SendState("tick", s1b, ",\"deltaSeconds\":0.2");
        t.Check(
            "protocol.spark_midflight_tick",
            TestContext.Nearly(FieldFloat(sTick1, "strikeCooldown"), 0.42f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(sTick1, "sparkTimer"), 0.26f, 1.0e-4f));

        (_, string sTick2) = SendState("tick", sTick1, ",\"deltaSeconds\":0.28");
        (JsonElement rSparkGone, string sSparkGone) = SendState("strike", sTick2);
        t.Check(
            "protocol.spark_gone_still_locked",
            TestContext.Nearly(FieldFloat(sTick2, "sparkTimer"), 0.0f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(sTick2, "strikeCooldown"), 0.14f, 1.0e-4f)
            && rSparkGone.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.Ignored
            && FieldInt(sSparkGone, "strikeCount") == 1);

        (_, string sTick3) = SendState("tick", sSparkGone, ",\"deltaSeconds\":0.2");
        (JsonElement r2, string s2) = SendState("strike", sTick3);
        t.Check(
            "protocol.strike2_spark_only",
            TestContext.Nearly(FieldFloat(sTick3, "strikeCooldown"), 0.0f, 1.0e-4f)
            && r2.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.SparkOnly
            && FieldInt(s2, "strikeCount") == 2
            && FieldInt(s2, "woodCarried") == 3
            && FieldInt(s2, "sparkBurstSerial") == 2
            && FieldInt(s2, "feedbackSerial") == 2
            && !FieldBool(s2, "lit")
            && TestContext.Nearly(FieldFloat(s2, "igniteTimer"), 0.0f, 1.0e-4f));

        (_, string sLock2) = SendState("tick", s2, ",\"deltaSeconds\":0.67");
        (JsonElement r3, string s3) = SendState("strike", sLock2);
        t.Check(
            "protocol.strike3_ignites",
            r3.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.Ignited
            && r3.GetProperty("outcomeName").GetString() == "Ignited"
            && TestContext.Nearly(FieldFloat(r3, "warmthBonus"), 35.0f, 0.01f)
            && !r3.GetProperty("canStrike").GetBoolean()
            && r3.GetProperty("strikesRemaining").GetInt32() == 0
            && FieldBool(s3, "lit")
            && FieldInt(s3, "strikeCount") == 3
            && FieldInt(s3, "woodCarried") == 0
            && FieldInt(s3, "woodCollected") == 3
            && FieldInt(s3, "sparkBurstSerial") == 3
            && FieldInt(s3, "feedbackSerial") == 3
            && TestContext.Nearly(FieldFloat(s3, "igniteTimer"), 1.15f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(s3, "burnTime"), 0.0f, 1.0e-4f));

        (JsonElement r4, string s4) = SendState("strike", s3);
        (JsonElement addAfterLit, string sAfterAdd) = SendState("addWood", s4, ",\"count\":1");
        t.Check(
            "protocol.lit_never_retriggers",
            IsOk(r4)
            && r4.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.Ignored
            && FieldFloat(r4, "warmthBonus") == 0.0f
            && FieldInt(s4, "strikeCount") == 3
            && FieldInt(s4, "woodCarried") == 0
            && FieldInt(s4, "feedbackSerial") == 3
            && FieldInt(sAfterAdd, "woodCarried") == 0
            && !addAfterLit.GetProperty("accepted").GetBoolean());

        (_, string sAfterBurn) = SendState("tick", s4, ",\"deltaSeconds\":2.0");
        t.Check(
            "protocol.ignite_transition_finishes_and_burns",
            FieldBool(sAfterBurn, "lit")
            && TestContext.Nearly(FieldFloat(sAfterBurn, "igniteTimer"), 0.0f, 1.0e-4f)
            && TestContext.Nearly(FieldFloat(sAfterBurn, "burnTime"), 2.0f, 1.0e-3f)
            && TestContext.Nearly(FieldFloat(sAfterBurn, "strikeCooldown"), 0.0f, 1.0e-4f));

        (JsonElement resetTransientLit, string sLitTransient) = SendState("resetTransient", sAfterBurn);
        t.Check(
            "protocol.reset_transient_after_ignite_stays_lit",
            IsOk(resetTransientLit)
            && FieldBool(sLitTransient, "lit")
            && FieldInt(sLitTransient, "strikeCount") == 3
            && FieldInt(sLitTransient, "woodCarried") == 0
            && FieldInt(sLitTransient, "sparkBurstSerial") == 3);
    }

    private static void RunTransientAndReplayTests(TestContext t)
    {
        string state = InitialState;
        for (int i = 0; i < 3; i++)
        {
            (_, state) = SendState("addWood", state, ",\"count\":1");
        }

        (_, state) = SendState("strike", state);
        (JsonElement transientRoot, string afterTransient) = SendState("resetTransient", state);
        t.Check(
            "protocol.teleport_resets_lock_keeps_progress",
            IsOk(transientRoot)
            && !FieldBool(afterTransient, "lit")
            && FieldInt(afterTransient, "strikeCount") == 1
            && FieldInt(afterTransient, "woodCarried") == 3
            && FieldFloat(afterTransient, "strikeCooldown") == 0.0f
            && FieldFloat(afterTransient, "sparkTimer") == 0.0f
            && FieldFloat(afterTransient, "feedbackSerial") == 1);

        // 每次都是全新静态调用，仅靠外部状态快照续接，模拟 C# 热重载后的状态恢复。
        (JsonElement r2, string s2) = SendState("strike", afterTransient);
        t.Check(
            "protocol.stateless_resume_strike2",
            IsOk(r2)
            && r2.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.SparkOnly
            && FieldInt(s2, "strikeCount") == 2
            && FieldInt(s2, "feedbackSerial") == 2);

        (_, s2) = SendState("resetTransient", s2);
        (JsonElement r3, string s3) = SendState("strike", s2);
        t.Check(
            "protocol.stateless_resume_strike3_ignites",
            IsOk(r3)
            && r3.GetProperty("outcome").GetInt32() == (int)FireStrikeOutcome.Ignited
            && FieldBool(s3, "lit")
            && FieldInt(s3, "strikeCount") == 3
            && FieldInt(s3, "woodCarried") == 0);
    }

    private static void RunWarmthProtocolTests(TestContext t)
    {
        const float windX = 0.8f;
        const float windY = 0.6f;
        const float fireX = 100000.0f;
        const float fireY = 100000.0f;
        float upwindHeroX = fireX - windX * 160.0f;
        float upwindHeroY = fireY - windY * 160.0f;
        float yawFacingFromUpwind = RadiansToDegrees(MathF.Atan2(windY, windX));
        float downwindHeroX = fireX + windX * 220.0f;
        float downwindHeroY = fireY + windY * 220.0f;
        float yawFacingFromDownwind = RadiansToDegrees(MathF.Atan2(-windY, -windX));

        JsonElement facingUpwind = Warmth(true, true, false, upwindHeroX, upwindHeroY, fireX, fireY, yawFacingFromUpwind, false);
        JsonElement w = facingUpwind.GetProperty("warmth");
        t.Check(
            "protocol.warmth_facing_stand_upwind",
            IsOk(facingUpwind)
            && w.GetProperty("nearB").GetBoolean()
            && w.GetProperty("facingFire").GetBoolean()
            && !w.GetProperty("backToFire").GetBoolean()
            && !w.GetProperty("leeward").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.ChestOnly
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 3.0f, 0.02f)
            && w.GetProperty("facingDot").GetSingle() > 0.99f);

        JsonElement backUpwind = Warmth(true, true, false, upwindHeroX, upwindHeroY, fireX, fireY, yawFacingFromUpwind + 180.0f, false);
        w = backUpwind.GetProperty("warmth");
        t.Check(
            "protocol.warmth_back_stand_upwind",
            w.GetProperty("backToFire").GetBoolean()
            && !w.GetProperty("facingFire").GetBoolean()
            && !w.GetProperty("leeward").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.BackToFire
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 7.0f, 0.02f)
            && w.GetProperty("facingDot").GetSingle() < -0.99f);

        JsonElement sideUpwind = Warmth(true, true, false, upwindHeroX, upwindHeroY, fireX, fireY, yawFacingFromUpwind + 90.0f, false);
        w = sideUpwind.GetProperty("warmth");
        t.Check(
            "protocol.warmth_side_stand_upwind",
            !w.GetProperty("facingFire").GetBoolean()
            && !w.GetProperty("backToFire").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.SideOn
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 4.5f, 0.02f));

        JsonElement facingLeeward = Warmth(true, true, false, downwindHeroX, downwindHeroY, fireX, fireY, yawFacingFromDownwind, false);
        w = facingLeeward.GetProperty("warmth");
        t.Check(
            "protocol.warmth_facing_leeward_bonus",
            w.GetProperty("nearB").GetBoolean()
            && w.GetProperty("leeward").GetBoolean()
            && w.GetProperty("facingFire").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.ChestOnly
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 5.5f, 0.02f));

        JsonElement backCrouchLeeward = Warmth(true, true, false, downwindHeroX, downwindHeroY, fireX, fireY, yawFacingFromDownwind + 180.0f, true);
        w = backCrouchLeeward.GetProperty("warmth");
        t.Check(
            "protocol.warmth_back_crouch_leeward_max",
            w.GetProperty("backToFire").GetBoolean()
            && w.GetProperty("crouched").GetBoolean()
            && w.GetProperty("leeward").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.BackCrouchLeeward
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 11.5f, 0.02f));

        JsonElement backLeewardStand = Warmth(true, true, false, downwindHeroX, downwindHeroY, fireX, fireY, yawFacingFromDownwind + 180.0f, false);
        w = backLeewardStand.GetProperty("warmth");
        t.Check(
            "protocol.warmth_back_leeward_stand",
            w.GetProperty("backToFire").GetBoolean()
            && w.GetProperty("leeward").GetBoolean()
            && !w.GetProperty("crouched").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.BackToFire
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 9.5f, 0.02f));

        JsonElement unlit = Warmth(true, false, false, upwindHeroX, upwindHeroY, fireX, fireY, yawFacingFromUpwind, true);
        w = unlit.GetProperty("warmth");
        t.Check(
            "protocol.warmth_unlit_no_bonus",
            w.GetProperty("nearB").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.None
            && w.GetProperty("ratePerSec").GetSingle() == 0.0f);

        JsonElement otherOnly = Warmth(false, false, true, upwindHeroX, upwindHeroY, fireX, fireY, 0.0f, false);
        w = otherOnly.GetProperty("warmth");
        t.Check(
            "protocol.warmth_other_fire_legacy",
            !w.GetProperty("nearB").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.OtherFire
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 8.0f, 0.02f));

        JsonElement bothLow = Warmth(true, true, true, downwindHeroX, downwindHeroY, fireX, fireY, yawFacingFromDownwind, false);
        w = bothLow.GetProperty("warmth");
        t.Check(
            "protocol.warmth_both_takes_higher_other",
            w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.OtherFire
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 8.0f, 0.02f));

        JsonElement bothHigh = Warmth(true, true, true, downwindHeroX, downwindHeroY, fireX, fireY, yawFacingFromDownwind + 180.0f, true);
        w = bothHigh.GetProperty("warmth");
        t.Check(
            "protocol.warmth_both_takes_higher_b",
            w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.BackCrouchLeeward
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 11.5f, 0.02f));

        JsonElement tooClose = Warmth(true, true, false, fireX + 20.0f, fireY + 10.0f, fireX, fireY, 0.0f, false);
        w = tooClose.GetProperty("warmth");
        t.Check(
            "protocol.warmth_too_close_not_leeward",
            !w.GetProperty("leeward").GetBoolean()
            && w.GetProperty("backToFire").GetBoolean()
            && w.GetProperty("tier").GetInt32() == (int)FireWarmthTier.BackToFire
            && TestContext.Nearly(w.GetProperty("ratePerSec").GetSingle(), 7.0f, 0.02f));
    }

    private static void RunErrorHandlingTests(TestContext t)
    {
        string?[] badRequests =
        {
            null,
            string.Empty,
            "   ",
            "{",
            "[]",
            "{}",
            "{\"op\":123}",
            "{\"op\":\"doesNotExist\",\"state\":" + InitialState + "}",
            "{\"op\":\"strike\"}",
            "{\"op\":\"strike\",\"state\":{}}",
            "{\"op\":\"addWood\",\"state\":" + InitialState + ",\"count\":\"x\"}",
            "{\"op\":\"warmth\",\"nearB\":true}",
        };

        for (int i = 0; i < badRequests.Length; i++)
        {
            JsonElement root = SendRaw(badRequests[i]);
            t.Check(
                $"protocol.error_case_{i}",
                root.ValueKind == JsonValueKind.Object
                && root.TryGetProperty("ok", out JsonElement ok)
                && !ok.GetBoolean()
                && root.TryGetProperty("error", out JsonElement error)
                && error.ValueKind == JsonValueKind.String
                && !string.IsNullOrWhiteSpace(error.GetString()));
        }

        JsonElement unknown = SendRaw("{\"op\":\"doesNotExist\",\"state\":" + InitialState + "}");
        t.Check(
            "protocol.error_keeps_op_and_message",
            unknown.TryGetProperty("op", out JsonElement op)
            && op.GetString() == "doesNotExist"
            && unknown.GetProperty("error").GetString()!.Contains("unknown op", StringComparison.Ordinal));
    }

    private static (JsonElement Root, string StateRaw) SendState(string op, string stateRaw, string extraFields = "")
    {
        string request = $"{{\"protocol\":{FireRulesProtocol.ProtocolVersion},\"op\":\"{op}\",\"state\":{stateRaw}{extraFields}}}";
        JsonElement root = SendRaw(request);
        string nextState = stateRaw;
        if (root.TryGetProperty("ok", out JsonElement ok) && ok.GetBoolean() && root.TryGetProperty("state", out JsonElement state))
        {
            nextState = state.GetRawText();
        }

        return (root, nextState);
    }

    private static JsonElement SendRaw(string? request)
    {
        string response = FireRulesProtocol.Execute(request);
        using JsonDocument document = JsonDocument.Parse(response);
        return document.RootElement.Clone();
    }

    private static JsonElement Warmth(
        bool nearB,
        bool litB,
        bool otherLitNear,
        float heroX,
        float heroY,
        float fireX,
        float fireY,
        float heroYawDeg,
        bool crouched)
    {
        string request =
            "{\"protocol\":1,\"op\":\"warmth\""
            + $",\"nearB\":{Bool(nearB)},\"litB\":{Bool(litB)},\"otherLitNear\":{Bool(otherLitNear)}"
            + $",\"heroX\":{Float(heroX)},\"heroY\":{Float(heroY)}"
            + $",\"fireX\":{Float(fireX)},\"fireY\":{Float(fireY)}"
            + $",\"heroYawDeg\":{Float(heroYawDeg)},\"crouched\":{Bool(crouched)}}}";
        JsonElement root = SendRaw(request);
        return root;
    }

    private static bool IsOk(JsonElement root)
    {
        return root.ValueKind == JsonValueKind.Object
            && root.TryGetProperty("ok", out JsonElement ok)
            && ok.ValueKind == JsonValueKind.True;
    }

    private static string Bool(bool value) => value ? "true" : "false";

    private static string Float(float value) => value.ToString("R", CultureInfo.InvariantCulture);

    private static float RadiansToDegrees(float radians) => radians * (180.0f / MathF.PI);

    private static float FieldFloat(string stateRaw, string name)
    {
        using JsonDocument document = JsonDocument.Parse(stateRaw);
        return document.RootElement.GetProperty(name).GetSingle();
    }

    private static float FieldFloat(JsonElement root, string name)
    {
        return root.GetProperty(name).GetSingle();
    }

    private static int FieldInt(string stateRaw, string name)
    {
        using JsonDocument document = JsonDocument.Parse(stateRaw);
        return document.RootElement.GetProperty(name).GetInt32();
    }

    private static bool FieldBool(string stateRaw, string name)
    {
        using JsonDocument document = JsonDocument.Parse(stateRaw);
        return document.RootElement.GetProperty(name).GetBoolean();
    }
}

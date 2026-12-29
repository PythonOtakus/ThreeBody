using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class GmRuntime
{
    private static (string Label,string Command,string Target,bool EditorOnly)[] Actions=BuildActions();
    private static (string Label,string Command,string Target,bool EditorOnly)[] BuildActions() => new (string,string,string,bool)[]
    {
        (Loc.Get("GmRuntime.400"),"tp a","",false),
        (Loc.Get("GmRuntime.401"),"tp b","",false),
        (Loc.Get("GmRuntime.402"),"tp c","",false),
        (Loc.Get("GmRuntime.403"),"tp d","",false),
        (Loc.Get("GmRuntime.404"),"tp e","",false),
        (Loc.Get("GmRuntime.405"),"tp f","",false),
        (Loc.Get("GmRuntime.406"),"tp g","",false),
        (Loc.Get("GmRuntime.407"),"tp h","",false),
        (Loc.Get("GmRuntime.408"),"tp lake","33|-21.5|-90",false),
        (Loc.Get("GmRuntime.409"),"tp slope","33|-12.5|90",false),
        (Loc.Get("GmRuntime.410"),"tp crew","423|-65|-172",false),
        (Loc.Get("GmRuntime.411"),"tp bob","416|-70.25|-90",false),
        (Loc.Get("GmRuntime.412"),"tp gate","658|-129|-81",false),
        (Loc.Get("GmRuntime.413"),"tp fire","506|-261|-90",false),
        (Loc.Get("GmRuntime.414"),"tp tent","-75|14.5|-23",false),
        (Loc.Get("GmRuntime.415"),"back","",false),
        (Loc.Get("GmRuntime.416"),"sky dusk","",false),
        (Loc.Get("sky.night.name"),"sky night","",false),
        (Loc.Get("GmRuntime.417"),"sky heat","",false),
        (Loc.Get("GmRuntime.418"),"sky blue","",false),
        (Loc.Get("GmRuntime.419"),"heal","",false),
        (Loc.Get("GmRuntime.420"),"lock","",false),
        (Loc.Get("GmRuntime.421"),"fly","",false),
        (Loc.Get("GmRuntime.422"),"hud","",false),
        (Loc.Get("GmRuntime.423"),"time 0.25","",false),
        (Loc.Get("GmRuntime.424"),"time 1","",false),
        (Loc.Get("GmRuntime.425"),"time 2","",false),
        (Loc.Get("GmRuntime.426"),"parity","",true),
        (Loc.Get("GmRuntime.427"),"snapshot","",true),
        (Loc.Get("GmRuntime.428"),"save","",false),
        (Loc.Get("GmRuntime.429"),"resume","",false),
        (Loc.Get("GmRuntime.430"),"sky dawn","",false),
        (Loc.Get("ConsoleRules.stars"),"sky stars","",false),
        (Loc.Get("GmRuntime.431"),"sky dual","",false),
        (Loc.Get("GmRuntime.432"),"sky triple","",false),
        (Loc.Get("GmRuntime.433"),"tp pass","-240|96|4",false),
        (Loc.Get("GmRuntime.434"),"tp saddle","-177|87|-24",false),
        (Loc.Get("GmRuntime.435"),"tp overlook","-114|54|-22",false),
        (Loc.Get("GmRuntime.436"),"cold","",false),
        (Loc.Get("GmRuntime.437"),"panel","",false),
        (Loc.Get("GmRuntime.438"),"tp ice1","-112.6|139|-67",false),
        (Loc.Get("GmRuntime.439"),"tp ice2","-99.6|107|-67",false),
        (Loc.Get("GmRuntime.440"),"tp frost","34|-37|-90",false),
        (Loc.Get("GmRuntime.441"),"tp floe","404|-282|-90",false),
    };

    private static (string Label,string Command,string Target,bool EditorOnly)[] PackagedActions =
        Array.FindAll(Actions,a=>!a.EditorOnly);

    internal static void RefreshLanguage()
    {
        Actions=BuildActions();
        PackagedActions=Array.FindAll(Actions,a=>!a.EditorOnly);
        PanelStrings.Clear();
    }

    private static string AdventureParity()
    {
        var probe=new Dictionary<string,object>();
        int count=0;
        var failures=new List<string>();
        void Expect(string key,string expected)
        {
            probe["rule"]=key;
            ++count;
            string actual=Gameplay.Dispatch(JsonSerializer.SerializeToElement(probe));
            if (actual!=expected) failures.Add(key+": expected="+expected+" actual="+actual);
        }
        probe["box"]=false;
        Expect("talk","a_box_help");
        probe["box"]=true;
        probe["fire"]=true;
        probe["shade"]=false;
        Expect("observeGate","shade");
        probe["shade"]=true;
        probe["rift"]=true;
        probe["lake"]=2;
        Expect("talk","d_lake_talk");
        Expect("observeGate","lake");
        probe["lake"]=3;
        probe["count"]=0;
        probe["target"]=2;
        Expect("observeGate","start");
        probe["distance"]=100;
        probe["speed"]=0;
        probe["duration"]=2;
        probe["delta"]=0.1;
        probe["elapsed"]=0.5;
        Expect("observe","wait");
        probe["speed"]=180;
        Expect("observe","cancel");
        probe["speed"]=0;
        probe["elapsed"]=1.95;
        Expect("observe","first");
        probe["count"]=1;
        Expect("observe","complete");
        probe["count"]=2;
        Expect("observeGate","done");
        probe["stars"]=false;
        Expect("talk","e_stars");
        probe["elapsed"]=0;
        probe["heat"]=51;
        probe["resume"]=50;
        probe["kind"]="overhead";
        Expect("timed","block|0");
        probe["kind"]="ice";
        probe["active"]=true;
        probe["elapsed"]=1.5;
        probe["delta"]=0.5;
        Expect("timed","advance|2");
        probe["kind"]="soak";
        probe["active"]=false;
        Expect("timed","wait|1.25");
        probe["sprint"]=true;
        probe["carry"]=false;
        probe["crouch"]=false;
        Expect("motion","810|3400|355");
        probe["depth"]=160;
        probe["q"]=0;
        probe["foot"]=-110;
        probe["swimming"]=false;
        Expect("water","7|1");
        probe["streak"]=1;
        probe["warmth"]=50;
        probe["heat"]=30;
        probe["fails"]=1;
        probe["aid"]=false;
        probe["threshold"]=2;
        Expect("impact","0|45|10|2|1|1|1.8|0|1.6|880");
        probe["mode"]="press";
        probe["stage"]=1;
        Expect("portal","lowIn");
        probe["cooldown"]=0;
        probe["crouch"]=true;
        Expect("portal","enter|2|0.45");
        probe["gate"]=4;
        probe["delivered"]=2;
        probe["need"]=2;
        Expect("revival","revive|2|0.35");
        probe["mode"]="audience";
        probe["celebrated"]=true;
        probe["ended"]=false;
        probe["step"]=2;
        probe["cooldown"]=0.4;
        Expect("epilogue","wait");
        probe["cooldown"]=0;
        Expect("epilogue","2|3|0.65");
        return count+"|"+failures.Count+"|"+string.Join("; ",failures);
    }

    private static string Help(bool editor)
    {
        var result=new StringBuilder("gm search <query> | gm recent | gm favorites | gm fav <command>\nF7  |  gm panel  |  gm pos  |  gm tp X Y [Yaw]  (m)\n");
        foreach (var a in Actions)
            if (!a.EditorOnly || editor) result.Append("gm ").Append(a.Command.PadRight(14)).Append(' ').AppendLine(a.Label);
        return result.Append(Loc.Get("GmRuntime.442")).ToString();
    }

    private static string owner="", bookmark="";
    private static string Remember(JsonElement r)
    {
        string id=r.GetProperty("owner").GetString()!;
        if (owner!=id)
        {
            owner=id;
            bookmark=r.GetProperty("restore").GetString()??"";
        }
        if (r.TryGetProperty("pose",out var pose))
        {
            var values=pose.EnumerateArray().Select(n=>n.GetDouble()).ToArray();
            if (values.Length!=6 || !values.All(double.IsFinite)) return "invalid";
            values[2]-=4;
            bookmark=string.Join("|",values.Select(x=>x.ToString("R",CultureInfo.InvariantCulture)));
        }
        return bookmark.Length==0?"none":bookmark;
    }

    // UE samples only the keys requested here. Translate physical input before
    // PanelRules sees it, so text entry never fires a shortcut underneath Slate.
    private const string ToggleKey = "F7";
    private static readonly Dictionary<string,string> Pressed = new(StringComparer.OrdinalIgnoreCase)
    {
        ["LeftMouseButton"]="mouse", ["RightMouseButton"]="secondary",
        ["Slash"]="slash", ["F"]="f", ["Tab"]="tab", ["BackSpace"]="back",
        ["Left"]="left", ["Right"]="right", ["Up"]="up", ["Down"]="down", ["Enter"]="enter"
    };
    private static readonly Dictionary<string,string> Held = new(StringComparer.OrdinalIgnoreCase)
    {
        ["LeftControl"]="control", ["RightControl"]="control"
    };
    private static readonly string Bindings =
        ToggleKey+"|"+string.Join(",",Pressed.Keys)+"|"+string.Join(",",Held.Keys);

    private static string Input(JsonElement r)
    {
        bool open=r.GetProperty("open").GetBoolean();
        var keys=new List<string>();
        foreach (var entry in r.GetProperty("pressed").EnumerateArray())
        {
            string name=entry.GetString()??"";
            if (ToggleKey.Equals(name,StringComparison.OrdinalIgnoreCase)) return open?"close":"open";
            if (Pressed.TryGetValue(name,out var action)) keys.Add(action);
        }
        if (!open || keys.Count==0) return "skip";
        if (keys.Contains("secondary")) return "keys|mouse|secondary";
        if (keys.Contains("mouse")) return "keys|mouse";
        if (r.GetProperty("editing").GetBoolean()) return "skip";
        foreach (var entry in r.GetProperty("held").EnumerateArray())
            if (Held.TryGetValue(entry.GetString()??"",out var action) && !keys.Contains(action))
                keys.Add(action);
        return "keys|"+string.Join("|",keys);
    }

    private sealed class PanelSlot
    {
        internal int Index;   // position in the visible list (selection / hit slot)
        internal int Action;  // index into actions
        internal int X, Y, W, H;
    }

    private sealed class PanelLayout
    {
        internal readonly List<PanelSlot> Slots = new();
        internal readonly List<(string Key,int X,int Y,int Width)> Headers = new();
    }

    private const int ColLeftX=64, ColRightX=656, CardW=276, CardH=40, CardGapX=8, CardGapY=4, RowPitch=44, ContentTop=194;
    private static readonly (string Key,int Min,int Max,bool Left)[] Groups =
    {
        ("gm.group.teleport",0,15,true),
        ("gm.group.system",Actions.Length-2,Actions.Length-1,true),
        ("gm.group.sky",16,19,false),
        ("gm.group.body",20,23,false),
        ("gm.group.flow",24,30,false),
        ("gm.group.preview",31,34,false),
        ("gm.group.rift",35,37,true),
    };

    // Visual archive layout: two grouped columns, 2 cards per group row.
    // Slot.Index stays the visible-array index so PanelRules selection/hit semantics are unchanged.
    private static PanelLayout BuildLayout(JsonElement r)
    {
        var layout=new PanelLayout();
        var visible=r.GetProperty("visible");
        bool compact=visible.GetArrayLength()>33;
        int pitch=compact ? 33 : RowPitch;
        int leftY=ContentTop, rightY=ContentTop;
        foreach (var g in Groups)
        {
            var members=new List<(int VisibleIndex,int Action)>();
            for (int i=0;i<visible.GetArrayLength();++i)
            {
                int a=visible[i].GetInt32();
                // Editor-only diagnostics precede the archive and system commands.
                int groupId=a>=26 ? a+Actions.Length-1-IntField(r,"last") : a;
                if (groupId>=g.Min && groupId<=g.Max) members.Add((i,a));
            }
            if (members.Count==0) continue;
            int colX=g.Left?ColLeftX:ColRightX;
            int y=g.Left?leftY:rightY;
            layout.Headers.Add((g.Key,colX,y,CardW*2+CardGapX));
            y+=compact?21:28;
            for (int k=0;k<members.Count;k++)
            {
                int cx=colX+(k%2)*(CardW+CardGapX);
                int cy=y+(k/2)*pitch;
                layout.Slots.Add(new PanelSlot{ Index=members[k].VisibleIndex, Action=members[k].Action, X=cx, Y=cy, W=CardW, H=compact?31:CardH });
            }
            int rows=(members.Count+1)/2;
            y+=rows*pitch-CardGapY+(compact?7:10);
            if (g.Left) leftY=y; else rightY=y;
        }
        return layout;
    }

    private static int IntField(JsonElement r,string name)=>r.GetProperty(name).GetInt32();

    private static int Hit(JsonElement r)
    {
        double x=r.GetProperty("x").GetDouble(), y=r.GetProperty("y").GetDouble();
        if (y>=142 && y<184 && x>=60 && x<604)
            return x>=532 && x<588 && r.GetProperty("query").GetBoolean() ? -3 : -2;
        int[] tabX={520,668,820}; int[] tabW={140,144,100};
        if (y>=66 && y<122)
            for (int i=0;i<3;i++)
                if (x>=tabX[i] && x<tabX[i]+tabW[i]) return 100+i;
        int last=IntField(r,"last");
        var layout=BuildLayout(r);
        foreach (var s in layout.Slots)
        {
            double dx=x-s.X, dy=y-s.Y;
            if (dx>=0 && dx<s.W && dy>=0 && dy<s.H)
                return dx>=s.W-34 && s.Action!=last ? 200+s.Index : s.Index;
        }
        return -1;
    }

    // One frame, one managed call. The renderer only receives drawing operations.
    private static readonly System.Collections.Concurrent.ConcurrentDictionary<string,string> PanelStrings = new();
    private static string PanelText(string key)
    {
        if (PanelStrings.TryGetValue(key,out string? value)) return value;
        value=TextRules.Evaluate(JsonSerializer.SerializeToElement(new {mode="key",key=key.StartsWith("gm.",StringComparison.Ordinal)?key:"gm."+key}));
        int index=0;
        value=System.Text.RegularExpressions.Regex.Replace(value,@"%(?:\.([0-2]))?[sfd]",m=>
            "{"+(index++)+(m.Groups[1].Success?":F"+m.Groups[1].Value:"")+"}");
        PanelStrings[key]=value;
        return value;
    }

    private static string Draw(JsonElement r)
    {
        const int gold=1, ivory=2, mist=3;
        bool Flag(string field)=>r.GetProperty(field).GetBoolean();
        int Int(string field)=>r.GetProperty(field).GetInt32();
        string Text(string field)=>r.GetProperty(field).GetString()??"";
        double Num(string field)=>r.GetProperty(field).GetDouble();
        string Format(string key,params object[] args)=>string.Format(CultureInfo.InvariantCulture,PanelText(key),args);
        var items=Flag("editor")?Actions:PackagedActions;
        var visible=r.GetProperty("visible");
        var stars=r.GetProperty("stars").EnumerateArray().Select(v=>v.GetInt32()).ToHashSet();
        int tab=Int("tab"), selected=Int("selected"), hover=Hit(r);
        bool editing=Flag("editing"), hasQuery=Flag("query");
        foreach (var entry in visible.EnumerateArray())
            if ((uint)entry.GetInt32()>=(uint)items.Length) return "invalid";
        var frame=new StringBuilder(9000);
        // Wire units: half-pixel Y, percent text scale and opacity, integer X.
        // Free text is always last; CR/LF cannot inject another operation.
        void Label(string text,int x,int y2,int scale,int color,int align=0,int maxWidth=0)
        {
            frame.Append(CultureInfo.InvariantCulture,$"T {color} {x} {y2} {scale} {align} {maxWidth} ");
            frame.Append(text.Replace('\r',' ').Replace('\n',' ').Replace('\0',' ')).Append('\n');
        }
        void Tracked(string text,int x,int y2,int scale,int color,int align=0,int maxWidth=0)
        {
            frame.Append(CultureInfo.InvariantCulture,$"G {color} {x} {y2} {scale} {align} {maxWidth} ");
            frame.Append(text.Replace('\r',' ').Replace('\n',' ').Replace('\0',' ')).Append('\n');
        }
        void Box(int x,int y2,int width,int height,int corner,int color,int alphaPerThousand)=>
            frame.Append(CultureInfo.InvariantCulture,$"B {color} {x} {y2} {width} {height} {corner} {alphaPerThousand}\n");
        void Line(int x,int y,int right,int color,int alpha)=>
            frame.Append(CultureInfo.InvariantCulture,$"L {color} {x} {y*2} {right} {alpha}\n");
        void Star(int x,int y,int color,int alpha,bool filled)=>
            frame.Append(CultureInfo.InvariantCulture,$"S {color} {x} {y*2} {alpha} {(filled?1:0)}\n");
        void KeyCap(string key,string label,ref int x,int y)
        {
            int kw=key.Length switch { 1=>24, 2=>32, 3=>40, _=>52 };
            frame.Append(CultureInfo.InvariantCulture,$"K {ivory} {x} {y*2} 87 20 {kw} {key}\n");
            Label(label,x+kw+6,(y+1)*2,90,mist);
            x+=kw+6+label.Length*15+18;
        }
        frame.Append("D 0 0 0 40\n");
        // Header: eyebrow / title / status
        Tracked(PanelText("eyebrow"),64,26,92,mist,0,420);
        Tracked(PanelText("title"),64,72,227,ivory,0,420);
        Label(Format("skyRate",Text("sky"),Num("rate")),1216,42,102,ivory,2);
        Label(Format("coords",Num("px"),Num("py"),Num("pz")),1216,68,82,mist,2);
        Label(Format("vitals",Num("warmth"),Num("heat"),Num("yaw")),1216,110,84,mist,2);
        // Text tabs
        int[] tabX={520,668,820}; int[] tabW={140,144,100};
        for (int i=0;i<3;i++)
        {
            bool active=tab==i;
            string name=PanelText(i==0?"tabAll":i==1?"tabRecent":"tabFav");
            Label(name,tabX[i]+tabW[i]/2,158,112,active?gold:(hover==100+i?ivory:mist),1);
            if (active) Line(tabX[i]+8,114,tabX[i]+tabW[i]-8,gold,92);
        }
        // Search line
        Line(64,172,1216,mist,30);
        Line(64,172,600,(editing||hasQuery)?gold:mist,editing?88:48);
        if (!editing) Label(hasQuery?Text("search"):PanelText("searchPlaceholder"),94,288,102,hasQuery?ivory:mist,0,460);
        if (hasQuery) Label("×",560,286,118,gold,1);
        int slotCount=0;
        if (visible.GetArrayLength()==0)
        {
            string key=hasQuery?"emptyMatch":tab==1?"emptyRecent":"emptyFav";
            Label(PanelText(key),640,340,140,ivory,1);
            Label(PanelText(key+"Help"),640,384,96,mist,1);
        }
        else
        {
            slotCount=visible.GetArrayLength();
            var layout=BuildLayout(r);
            foreach (var h in layout.Headers)
            {
                Tracked(PanelText(h.Key),h.X,h.Y*2,96,gold,0,h.Width);
                Line(h.X+88,h.Y+12,h.X+h.Width,mist,26);
            }
            foreach (var s in layout.Slots)
            {
                var item=items[s.Action];
                bool focus=s.Index==selected, over=hover==s.Index, active=focus||over;
                Box(s.X,s.Y*2,s.W,s.H,4,active?gold:mist,active?230:90);
                string title=item.Command=="lock"?PanelText(Flag("locked")?"lockOn":"lockOff"):item.Label;
                Label(title,s.X+16,(s.Y+(s.H==31?0:3))*2,s.H==31?96:111,active?gold:ivory,0,s.W-46);
                Label("gm "+item.Command,s.X+16,(s.Y+(s.H==31?15:22))*2,88,active?ivory:mist,0,s.W-30);
                if (item.Command!="panel")
                {
                    bool filled=stars.Contains(s.Action), lit=filled||hover==200+s.Index;
                    Star(s.X+s.W-18,s.Y+14,lit?gold:mist,lit?100:60,filled);
                }
            }
        }
        // Footer
        Line(64,670,1216,mist,32);
        string toast=Text("toast");
        if (toast.Length>32) toast=toast[..(char.IsHighSurrogate(toast[31])?31:32)];
        if (Flag("saveError") || Num("toastTime")>0)
        {
            Label(Flag("saveError")?PanelText("saveError"):toast,64,682,92,ivory,0,980);
        }
        else
        {
            int kx=64, ky=680;
            KeyCap("F",Loc.Get("GmRuntime.443"),ref kx,ky);
            KeyCap("Tab",Loc.Get("GmRuntime.444"),ref kx,ky);
            KeyCap("Enter",Loc.Get("GmRuntime.445"),ref kx,ky);
            KeyCap("F7",Loc.Get("GmRuntime.446"),ref kx,ky);
        }
        Label(Format("count",slotCount),1216,1364,90,gold,2);
        return frame.ToString();
    }

    private static string Message(string key) => key switch
    {
        "usage" => Loc.Get("GmRuntime.usage"),
        "bounds" => Loc.Get("GmRuntime.bounds"),
        "rateError" => Loc.Get("GmRuntime.rateError"),
        "teleportOk" => Loc.Get("GmRuntime.teleportOk"),
        "teleportBack" => Loc.Get("GmRuntime.teleportBack"),
        "teleportWater" => Loc.Get("GmRuntime.teleportWater"),
        "teleportBlocked" => Loc.Get("GmRuntime.teleportBlocked"),
        "coldOk" => Loc.Get("GmRuntime.coldOk"),
        "healOk" => Loc.Get("GmRuntime.healOk"),
        "healFail" => Loc.Get("GmRuntime.healFail"),
        "lockPaused" => Loc.Get("GmRuntime.lockPaused"),
        "lockResumed" => Loc.Get("GmRuntime.lockResumed"),
        "lockFail" => Loc.Get("GmRuntime.lockFail"),
        "flyOn" => Loc.Get("GmRuntime.flyOn"),
        "flyOff" => Loc.Get("GmRuntime.flyOff"),
        "flyToastOn" => Loc.Get("GmRuntime.flyToastOn"),
        "flyToastOff" => Loc.Get("GmRuntime.flyToastOff"),
        "parityUnavailable" => Loc.Get("GmRuntime.parityUnavailable"),
        "parityFailed" => Loc.Get("GmRuntime.parityFailed"),
        "parityDone" => Loc.Get("GmRuntime.parityDone"),
        "waitPlay" => Loc.Get("GmRuntime.waitPlay"),
        "serviceDown" => Loc.Get("GmRuntime.lockFail"),
        "gmOutside" => Loc.Get("GmRuntime.gmOutside"),
        "panelLoadFailed" => Loc.Get("GmRuntime.panelLoadFailed"),
        "panelUnavailable" => Loc.Get("GmRuntime.panelUnavailable"),
        "favAdded" => Loc.Get("GmRuntime.favAdded"),
        "favRemoved" => Loc.Get("GmRuntime.favRemoved"),
        "favUsage" => "gm fav tp lake",
        "archiveNotReady" => Loc.Get("GmRuntime.archiveNotReady"),
        "archiveUnavailable" => Loc.Get("GmRuntime.archiveUnavailable"),
        "archiveSaved" => Loc.Get("GmRuntime.archiveSaved"),
        "archiveQueued" => Loc.Get("GmRuntime.archiveQueued"),
        "archiveBusy" => Loc.Get("GmRuntime.archiveBusy"),
        "archiveMissing" => Loc.Get("GmRuntime.archiveMissing"),
        "archiveIncompatible" => Loc.Get("GmRuntime.archiveIncompatible"),
        "archiveBadJournal" => Loc.Get("GmRuntime.archiveBadJournal"),
        "archiveRestoreFailed" => Loc.Get("GmRuntime.archiveRestoreFailed"),
        "archiveRestored" => Loc.Get("GmRuntime.archiveRestored"),
        "archiveAckFailed" => Loc.Get("GmRuntime.archiveAckFailed"),
        "archiveInvalid" => Loc.Get("GmRuntime.archiveInvalid"),
        "sessionNotReady" => Loc.Get("GmRuntime.waitPlay"),
        "backUnavailable" => Loc.Get("GmRuntime.backUnavailable"),
        "backInvalid" => Loc.Get("GmRuntime.backInvalid"),
        "gmSearchHint" => Loc.Get("GmRuntime.gmSearchHint"),
        _ => ""
    };

    private static string EditLayout() => "64|148|470|26|14|48";

    private static string PosText(JsonElement r)
    {
        double x=r.GetProperty("x").GetDouble(), y=r.GetProperty("y").GetDouble();
        double z=r.GetProperty("z").GetDouble(), yaw=r.GetProperty("yaw").GetDouble();
        return Loc.Format("GmRuntime.488", x, y, yaw, z);
    }

    private static string TimeText(JsonElement r)
    {
        float rate=r.GetProperty("rate").GetSingle();
        return Loc.Format("GmRuntime.489", rate);
    }

    internal static string Evaluate(JsonElement r)
    {
        if (r.TryGetProperty("task",out var task))
            return task.GetString() switch {
                "draw"=>Draw(r),
                "bindings"=>Bindings,
                "input"=>Input(r),
                "help"=>Help(r.GetProperty("editor").GetBoolean()),
                "bookmark"=>Remember(r),
                "hit"=>Hit(r).ToString(CultureInfo.InvariantCulture),
                "parity"=>AdventureParity(),
                "message"=>Message(r.TryGetProperty("key",out var key)&&key.ValueKind==JsonValueKind.String?key.GetString()??"":""),
                "editLayout"=>EditLayout(),
                "pos"=>PosText(r),
                "time"=>TimeText(r),
                _=>"invalid"
            };
        if (r.TryGetProperty("args",out var args) && args.ValueKind==JsonValueKind.Array && args.GetArrayLength()==1 &&
            args[0].ValueKind==JsonValueKind.String && args[0].GetString()?.ToLowerInvariant() is "save" or "resume")
            return args[0].GetString()!.ToLowerInvariant();

        if (r.TryGetProperty("editor",out var editor))
        {
            var items = editor.GetBoolean()?Actions:PackagedActions;
            return string.Join("\n",Array.ConvertAll(items,a=>a.Label+"|"+a.Command));
        }
        string result = ConsoleRules.Evaluate(r);
        if (!result.StartsWith("spot|",StringComparison.Ordinal)) return result;
        string wanted="tp "+result[5..];
        foreach (var a in Actions)
            if (a.Command==wanted && a.Target.Length>0) return "point|"+a.Target;
        return "invalid";
    }
}

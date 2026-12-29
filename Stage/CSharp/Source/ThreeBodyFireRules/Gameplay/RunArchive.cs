using System;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThreeBody.GameplayRules;

// The slot is shared across PIE runs. A resume request is explicit and consumed once.
internal static class RunArchive
{
    private const int Limit=1024*1024;
    private static void Write(string path,string data)
    {
        string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try
        {
            using (var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            {
                stream.Write(Encoding.UTF8.GetBytes(data));
                stream.Flush(true);
            }
            if (File.Exists(path)) File.Replace(temp,path,path+".bak");
            else File.Move(temp,path);
        }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }

    private static bool Valid(JsonElement state, JsonElement sample)
    {
        if(state.ValueKind!=JsonValueKind.Object) return false;
        // Fields added after the first save format are optional when reading older slots.
        var optional = new HashSet<string>(StringComparer.Ordinal)
        {
            "gate0Prev","gate1Prev","PendulumHitCooldown","PendulumStreakTimer","PendulumHitStreak",
            "bObserving","ObserveTimer","RiftRoute","P5Voice"
        };
        foreach(var field in sample.EnumerateObject())
        {
            if(!state.TryGetProperty(field.Name,out var v))
            {
                if (optional.Contains(field.Name)) continue;
                return false;
            }
            switch(field.Value.ValueKind)
            {
                case JsonValueKind.True: case JsonValueKind.False:
                    if(v.ValueKind is not (JsonValueKind.True or JsonValueKind.False)) return false;
                    break;
                case JsonValueKind.Number:
                    if(v.ValueKind!=JsonValueKind.Number || !v.TryGetDouble(out var x) || !double.IsFinite(x) || Math.Abs(x)>4294967295) return false;
                    break;
                case JsonValueKind.String:
                    if(v.ValueKind!=JsonValueKind.String) return false;
                    break;
                default: return false;
            }
        }
        bool Range(string name,int max) => state.GetProperty(name).TryGetInt32(out int n) && n>=0 && n<=max;
        if (!Range("sky",3) || !Range("cpSky",3) || !Range("BoxStep",9) ||
            !Range("CPhase",5) || (state.TryGetProperty("RiftRoute",out _) && !Range("RiftRoute",6)) || !Range("GateStage",4) || !Range("LakeStage",3) ||
            !Range("StrikeCount",3) || !Range("WoodCarried",3)) return false;
        foreach(string field in new[]{"Warmth","Heat","RescueRemaining"})
            if (state.GetProperty(field).GetDouble() is <0 or >100) return false;
        using var journal=JsonDocument.Parse(state.GetProperty("JournalSnapshot").GetString()!);
        if (journal.RootElement.ValueKind!=JsonValueKind.Array || journal.RootElement.GetArrayLength()>30) return false;
        foreach (var line in journal.RootElement.EnumerateArray()) if(line.ValueKind!=JsonValueKind.String) return false;
        if (state.TryGetProperty("P5Voice",out var voice) &&
            (voice.ValueKind!=JsonValueKind.String || voice.GetString()!.Length>512)) return false;
        string queue=state.GetProperty("QueueSnapshot").GetString()!;
        using var pending=JsonDocument.Parse(queue.Length==0?"[]":queue);
        if(pending.RootElement.ValueKind!=JsonValueKind.Array ||
           pending.RootElement.GetArrayLength()!=state.GetProperty("QueuedCount").GetInt32()) return false;
        foreach(var line in pending.RootElement.EnumerateArray())
            if(line.GetProperty("speaker").ValueKind!=JsonValueKind.String || line.GetProperty("text").ValueKind!=JsonValueKind.String ||
               !float.IsFinite(line.GetProperty("hold").GetSingle())) return false;
        return true;
    }

    // V1 stores rendered lines. Only rebind presentation fields in memory after validation.
    private static string LocalizeHistory(JsonElement state)
    {
        var copy=JsonNode.Parse(state.GetRawText())!.AsObject();
        bool changed=false;
        foreach(string key in new[]{"JournalSnapshot","QueueSnapshot"})
        {
            string snapshot=copy[key]!.GetValue<string>();
            if(snapshot.Length==0) continue;
            var list=JsonNode.Parse(snapshot)!.AsArray();
            bool dirty=false;
            for(int i=0;i<list.Count;i++)
            {
                if(key=="JournalSnapshot")
                {
                    string line=list[i]!.GetValue<string>();
                    string next=Loc.Restore(line);
                    if(next!=line) { list[i]=next; dirty=true; }
                }
                else foreach(string field in new[]{"speaker","text"})
                {
                    string line=list[i]![field]!.GetValue<string>();
                    string next=Loc.Restore(line);
                    if(next!=line) { list[i]![field]=next; dirty=true; }
                }
            }
            if(dirty) { copy[key]=list.ToJsonString(); changed=true; }
        }
        if(copy["P5Voice"] is JsonNode caption)
        {
            string line=caption.GetValue<string>();
            string next=Loc.Restore(line);
            if(next!=line) { copy["P5Voice"]=next; changed=true; }
        }
        return changed ? copy.ToJsonString() : state.GetRawText();
    }

    private static string Slot(string dir,int id) => Path.Combine(dir,id==0?"ThreeBody.run.v1.json":$"ThreeBody.manual.{id}.v1.json");

    // The controller sends a snapshot on input only. No session survives a PIE restart.
    private static string Menu(JsonElement r,string dir)
    {
        string key=r.GetProperty("key").GetString()!;
        string page=r.GetProperty("page").GetString()!;
        bool title=r.GetProperty("title").GetBoolean();
        int at=r.GetProperty("at").GetInt32(), slot=r.GetProperty("slot").GetInt32();
        string action="",note="", home=title?"title":"pause";
        string preferences=Path.Combine(dir,"ThreeBody.preferences.json");
        int[] defaults=[100,0,100,100], values=(int[])defaults.Clone();
        try
        {
            if(File.Exists(preferences) && new FileInfo(preferences).Length<512)
            {
                var v=JsonSerializer.Deserialize<int[]>(File.ReadAllBytes(preferences));
                if(v is {Length:4} && v[0] is >=30 and <=200 && v[1] is 0 or 1 && v[2] is >=80 and <=120 && v[3] is >=0 and <=100) values=v;
            }
        }
        catch(Exception){note=Loc.Get("RunArchive.585");}
        string[] info=new string[4];
        string[][] previews=new string[4][];
        string[] places=[Loc.Get("region.dawn.name"),Loc.Get("region.tree.name"),Loc.Get("region.rock.name"),Loc.Get("region.camp.name"),Loc.Get("region.stars.name"),Loc.Get("region.pendulum.name"),Loc.Get("region.gate.name"),Loc.Get("region.store.name")];
        string[] skies=[Loc.Get("sky.dusk.name"),Loc.Get("sky.night.name"),Loc.Get("sky.heat.name"),Loc.Get("sky.blue.name")];
        int latest=-1;
        DateTime last=DateTime.MinValue;
        int[] regionMasks=new int[4];
        for(int i=0;i<4;i++)
        {
            var f=new FileInfo(Slot(dir,i));
            previews[i]=[Loc.Get("RunArchive.586"),Loc.Get("RunArchive.587"),""];
            if(!f.Exists){info[i]=Loc.Get("RunArchive.588");continue;}
            info[i]=f.LastWriteTime.ToString("yyyy.MM.dd   HH:mm",System.Globalization.CultureInfo.InvariantCulture);
            try
            {
                if(f.Length>Limit)throw new InvalidDataException();
                using var data=JsonDocument.Parse(File.ReadAllBytes(f.FullName));
                var snapshot=data.RootElement;
                if(snapshot.GetProperty("version").GetInt32()!=1 ||
                   (r.TryGetProperty("world",out var expected) && snapshot.GetProperty("world").GetString()!=expected.GetString()))
                    throw new InvalidDataException();
                var saved=snapshot.GetProperty("state");
                int Number(string k,int fallback=0)=>saved.TryGetProperty(k,out var val) && val.TryGetInt32(out int v)?v:fallback;
                int place=Number("CurrentRegion",-1);
                string area=place>=0 && place<places.Length?places[place]:Loc.Get("RunArchive.589");
                string sky=skies[saved.GetProperty("sky").GetInt32()];
                regionMasks[i]=Number("VisitedMask")&255;
                int visited=System.Numerics.BitOperations.PopCount((uint)regionMasks[i]);
                int elapsed=(int)Math.Clamp(saved.TryGetProperty("GameTime",out var secs)?secs.GetDouble():0,0,9999999);
                previews[i]=[area,sky+Loc.Format("RunArchive.590", visited),Loc.Format("RunArchive.591", elapsed/3600, elapsed/60%60, elapsed%60)];
            }
            catch(Exception){info[i]=Loc.Get("RunArchive.592");previews[i]=[Loc.Get("RunArchive.593"),Loc.Get("RunArchive.594"),""];continue;}
            if(f.LastWriteTimeUtc>last){latest=i; last=f.LastWriteTimeUtc;}
        }
        string[] Rows()=>page switch
        {
            "title"=>latest<0?[Loc.Get("RunArchive.title"),Loc.Get("RunArchive.title.596"),Loc.Get("RunArchive.title.597")]:[Loc.Get("RunArchive.title.598"),Loc.Get("RunArchive.title.599"),Loc.Get("RunArchive.title.596"),Loc.Get("RunArchive.title.597")],
            "pause"=>[Loc.Get("RunArchive.pause"),Loc.Get("GmRuntime.428"),Loc.Get("RunArchive.title.596"),Loc.Get("RunArchive.title.597")],
            "settings"=>[Loc.Get("RunArchive.settings"),Loc.Get("RunArchive.settings.602"),Loc.Get("RunArchive.settings.603"),Loc.Get("RunArchive.settings.604"),Loc.Get("RunArchive.settings.605"),Loc.Get("settings.language"),Loc.Get("ui.193")],
            "save"=>[Loc.Get("RunArchive.save"),Loc.Get("RunArchive.save.607"),Loc.Get("RunArchive.save.608"),Loc.Get("ui.193")],
            "load"=>[Loc.Get("RunArchive.save"),Loc.Get("RunArchive.save.607"),Loc.Get("RunArchive.save.608"),Loc.Get("RunArchive.load"),Loc.Get("ui.193")],
            "confirm"=>[Loc.Get("RunArchive.confirm"),Loc.Get("RunArchive.confirm.611")],
            "restore"=>[Loc.Get("RunArchive.confirm"),Loc.Get("RunArchive.restore")],
            _=>[]
        };
        int count=Rows().Length;
        if(count==0)return "invalid";
        at=Math.Clamp(at,0,count-1);
        void Go(string dest){page=dest;at=0;}
        if(key=="up" || key=="down") at=(at+count+(key=="up"?-1:1))%count;
        if(key=="back")
        {
            if(page=="pause")action="play";
            else Go(page switch{"confirm"=>"save","restore"=>"load",_=>home});
        }
        string language=Loc.Selected(dir);
        if(page=="settings" && at==5 && key is "left" or "right" or "enter")
        {
            int index=Array.IndexOf(Loc.Languages,language);
            language=Loc.Languages[(index+(key=="left"?2:1))%3];
            try {Directory.CreateDirectory(dir);Write(Path.Combine(dir,"ThreeBody.language"),language);note=Loc.Get("settings.restart");}
            catch(Exception){note=Loc.Get("RunArchive.614");}
        }
        else if(page=="settings" && (key=="left" || key=="right" || key=="enter") && at<=4)
        {
            int d=key=="left"?-1:1;
            if(at==4 && key=="enter")values=defaults;
            if(at==0)values[0]=Math.Clamp(values[0]+10*d,30,200);
            if(at==1)values[1]=1-values[1];
            if(at==2)values[2]=Math.Clamp(values[2]+5*d,80,120);
            if(at==3)values[3]=Math.Clamp(values[3]+10*d,0,100);
            try {Directory.CreateDirectory(dir);Write(preferences,JsonSerializer.Serialize(values));note=Loc.Get("RunArchive.613");}
            catch(Exception){note=Loc.Get("RunArchive.614");}
        }
        else if(key=="enter")
        {
            if(page==home)
            {
                // Dispatch by row identity, independent of the translated captions.
                if(page=="pause")
                {
                    if(at==0)action="play";
                    else Go(at==1?"save":at==2?"load":"settings");
                }
                else if(at==0 && latest>=0){slot=latest;action="load";}
                else if(at==count-1)Go("settings");
                else if(at==count-2)Go("load");
                else action="play";
            }
            else if(page=="confirm" || page=="restore")
            {
                bool save=page=="confirm";
                if(at==1)action=save?"save":"load";
                Go(save?"save":"load");at=slot==0?3:slot-1;
            }
            else if(at==count-1)Go(home);
            else if(page=="save" || page=="load")
            {
                slot=(at+1)%4;
                if(page=="save"){if(!File.Exists(Slot(dir,slot)))action="save";else Go("confirm");}
                else if(!File.Exists(Slot(dir,slot)))note=Loc.Get("RunArchive.615");
                else if(title)action="load";
                else Go("restore");
            }
        }
        string heading=page switch{"title"=>Loc.Get("RunArchive.title.616"),"pause"=>Loc.Get("RunArchive.title.617"),"settings"=>Loc.Get("RunArchive.title.597"),"load"=>Loc.Get("RunArchive.title.596"),"save"=>Loc.Get("GmRuntime.428"),"confirm"=>Loc.Get("RunArchive.title.618"),"restore"=>Loc.Get("RunArchive.title.619"),_=>""};
        if(page=="confirm")note=Loc.Format("RunArchive.620", slot);
        if(page=="restore")note=Loc.Get("RunArchive.621");
        string[] detail=page switch{
            "settings"=>[values[0]+"%",values[1]==1?Loc.Get("RunArchive.settings.622"):Loc.Get("settings.off"),values[2]+"%",values[3]+"%","",Loc.Get("lang."+language),""],
            "load"=>[info[1],info[2],info[3],info[0],""],
            "save"=>[info[1],info[2],info[3],""],
            _=>[]};
        string[][] cards=page switch{
            "settings"=>[[Loc.Get("RunArchive.settings"),Loc.Get("RunArchive.settings.623"),Loc.Get("RunArchive.settings.624")],[Loc.Get("RunArchive.settings.602"),Loc.Get("RunArchive.settings.625"),Loc.Get("RunArchive.settings.626")],
                [Loc.Get("RunArchive.settings.603"),Loc.Get("RunArchive.627"),Loc.Get("RunArchive.settings.624")],[Loc.Get("RunArchive.settings.604"),Loc.Get("RunArchive.628"),Loc.Get("RunArchive.settings.624")],
                [Loc.Get("RunArchive.settings.605"),Loc.Get("RunArchive.629"),""],[Loc.Get("settings.language"),Loc.Get("settings.restart"),""],[Loc.Get("ui.193"),Loc.Get("RunArchive.630"),""]],
            "load" or "save"=>[previews[1],previews[2],previews[3],page=="load"?previews[0]:[],[]],
            "confirm" or "restore"=>[previews[slot],previews[slot]],
            _=>[]};
        int previewSlot=page switch {
            "confirm" or "restore"=>slot,
            "load" or "save" when at<Rows().Length-1=>(at+1)%4,
            _=>-1};
        int mask=previewSlot is >=0 and <=3?regionMasks[previewSlot]:-1;
        double dial=page=="settings"?at switch {
            0=>(values[0]-30)/170d, 1=>values[1], 2=>(values[2]-80)/40d,
            3=>values[3]/100d, _=>-1d}:-1d;
        return JsonSerializer.Serialize(new {page,heading,at,slot,action,note,values,rows=Rows(),detail,cards,mask,dial});
    }

    internal static string Evaluate(JsonElement r)
    {
        try
        {
            var path=r.GetProperty("saved").GetString()!;
            if(!Path.IsPathFullyQualified(path)) return "invalid";
            var saved=new DirectoryInfo(path);
            if (!string.Equals(saved.Name,"Saved",StringComparison.OrdinalIgnoreCase) || saved.Parent==null ||
                !(saved.Parent.Name.Equals("ThreeBody",StringComparison.OrdinalIgnoreCase) ||
                  File.Exists(Path.Combine(saved.Parent.FullName,"ThreeBody.uproject")))) return "invalid";
            string dir=Path.Combine(saved.FullName,"SaveGames");
            int id=r.TryGetProperty("slot",out var index)?index.GetInt32():0;
            if(id is <0 or >3)return "invalid";
            string slot=Slot(dir,id);
            string flag=slot+".resume";
            string mode=r.GetProperty("mode").GetString()!;
            if(mode=="menu")return Menu(r,dir);
            if(mode=="start" && !File.Exists(flag)) return "fresh";
            if(mode=="ack") { File.Delete(flag); return "ok"; }
            string world=r.GetProperty("world").GetString()!;
            var sample=r.GetProperty("state");
            if(mode=="save")
            {
                if(r.GetProperty("busy").GetBoolean()) return "busy";
                if(!Valid(sample,sample)) return "invalid";
                string data=JsonSerializer.Serialize(new {version=1,world,state=sample});
                if(Encoding.UTF8.GetByteCount(data)>Limit) return "invalid";
                Directory.CreateDirectory(dir);
                Write(slot,data);
                return "saved";
            }
            if(mode is not ("resume" or "start" or "load")) return "invalid";
            if(!File.Exists(slot)) return "missing";
            if(new FileInfo(slot).Length>Limit) return "invalid";
            using var file=JsonDocument.Parse(File.ReadAllBytes(slot));
            var root=file.RootElement;
            if(root.GetProperty("version").GetInt32()!=1 || root.GetProperty("world").GetString()!=world) return "incompatible";
            var state=root.GetProperty("state");
            if(!Valid(state,sample)) return "invalid";
            if(mode=="resume") { Write(flag,"1"); return "queued"; }
            return LocalizeHistory(state);
        }
        catch(Exception ex) when (ex is IOException or UnauthorizedAccessException) { return "io"; }
        catch(Exception) { return "invalid"; }
    }
}

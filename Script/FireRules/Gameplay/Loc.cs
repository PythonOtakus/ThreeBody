#nullable enable
using System;
using System.IO;
using System.Text.Json;
using System.Globalization;
using System.Collections.Generic;

namespace ThreeBody.GameplayRules;

// A session keeps a single language so queued speech and currently rendered captions agree.
internal static class Loc
{
    private sealed class Catalog
    {
        internal readonly Dictionary<string,string> Text = new(StringComparer.Ordinal);
        internal readonly Dictionary<string,string> Speakers = new(StringComparer.Ordinal);
        internal readonly Dictionary<string,string> Voices = new(StringComparer.Ordinal);
        private readonly Dictionary<string,string?> history = new(StringComparer.Ordinal);
        internal string Restore(string value) => history.TryGetValue(value,out var translated) ? translated ?? value : value;
        private void Alias(string from,string to)
        {
            // The same label can occur in different contexts. Never guess which one was saved.
            if(history.TryGetValue(from,out var old) && old!=to) history[from]=null;
            else history[from]=to;
        }
        internal readonly string Language;
        internal Catalog(string json,string language)
        {
            Language=language;
            using var doc=JsonDocument.Parse(json);
            foreach(var item in doc.RootElement.EnumerateObject())
            {
                var row=item.Value;
                string value=row.TryGetProperty(language,out var cell) ? cell.GetString() ?? "" : "";
                if(value.Length==0)value=row.GetProperty("zh-Hans").GetString()!;
                Text.Add(item.Name,value);
                if(row.TryGetProperty("speaker",out var speaker)) Speakers[item.Name]=speaker.GetString()!;
            }
            foreach(var item in doc.RootElement.EnumerateObject())
            {
                var row=item.Value;
                string target=Text[item.Name];
                foreach(string lang in Languages)
                {
                    if(!row.TryGetProperty(lang,out var cell) || string.IsNullOrEmpty(cell.GetString())) continue;
                    string source=cell.GetString()!;
                    Alias(source,target);
                    if(Speakers.TryGetValue(item.Name,out var role))
                        Alias(Gameplay.Dialogue(doc.RootElement.GetProperty(role).GetProperty(lang).GetString()!,source),
                              Gameplay.Dialogue(Text[role],target));
                }
                if(row.TryGetProperty("legacy",out var aliases))
                    foreach(var alias in aliases.EnumerateArray()) Alias(alias.GetString()!,target);
                if (!row.TryGetProperty("voice",out var voice)) continue;
                string clip=voice.GetString()!;
                string caption=Text[item.Name];
                if(Speakers.TryGetValue(item.Name,out var who)) caption=Gameplay.Dialogue(Text[who],caption);
                Voices[caption]=clip;
            }
        }
    }
    private static Catalog? current;
    private static Catalog Active => current ??= Offline();
    private static Catalog Offline()
    {
        foreach(string start in new[]{AppContext.BaseDirectory,Path.GetDirectoryName(typeof(Loc).Assembly.Location)??"",Directory.GetCurrentDirectory()})
        {
            if(string.IsNullOrEmpty(start))continue;
            for(var dir=new DirectoryInfo(start);dir!=null;dir=dir.Parent)
            {
                string path=Path.Combine(dir.FullName,"Content","Data","Localization","GameText.json");
                if(File.Exists(path))return new Catalog(File.ReadAllText(path),"zh-Hans");
            }
        }
        throw new FileNotFoundException("Missing Data/Localization/GameText.json");
    }
    internal static readonly string[] Languages=["zh-Hans","zh-Hant","en"];
    internal static string Selected(string dir)
    {
        string file=Path.Combine(dir,"ThreeBody.language");
        try {if(File.Exists(file)){string code=File.ReadAllText(file).Trim();if(Array.IndexOf(Languages,code)>=0)return code;}}
        catch(IOException){} catch(UnauthorizedAccessException){}
        return "zh-Hans";
    }
    internal static string Dispatch(JsonElement r)
    {
        if(r.TryGetProperty("table",out var table))
        {
            current=new Catalog(table.GetString()!,Selected(Path.Combine(r.GetProperty("saved").GetString()!,"SaveGames")));
            GmRuntime.RefreshLanguage();
            return Active.Language;
        }
        if(r.TryGetProperty("caption",out var caption))
            return Active.Voices.TryGetValue(caption.GetString()!,out var voice)?voice:"";
        return Get(r.GetProperty("id").GetString()!);
    }
    internal static string Get(string id)=>Active.Text.TryGetValue(id,out var text)?text:"["+id+"]";
    internal static string Speaker(string id)=>Active.Speakers.TryGetValue(id,out var speaker)?Get(speaker):"";
    internal static string Restore(string value)
    {
        string result=Active.Restore(value);
        if(result==value && value.Length>2 && value[0] is >= 'A' and <= 'H' && value[1]=='：')
            return value[..2]+Active.Restore(value[2..]);
        return result;
    }
    internal static string Resolve(string s)=>s.StartsWith('@') ? Get(s[1..]) : s;
    internal static string Format(string id,params object[] args)=>string.Format(CultureInfo.InvariantCulture,Get(id),args);
}

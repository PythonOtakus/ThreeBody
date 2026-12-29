using System;
using System.Linq;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class PanelRules
{
    // Each embedded single-player controller gets a new token. On a managed
    // hot reload, reconstruct from the last published Slate projection.
    private sealed class Browser
    {
        public string Owner = "", Query = "";
        public int Tab, Slot;
        public int[] Recent = Array.Empty<int>(), Stars = Array.Empty<int>();
        public bool SaveError;
        public string Path = "";
    }
    private static Browser Current = new();

    private static string ShortcutPath(string root)
    {
        if (!System.IO.Path.IsPathFullyQualified(root)) throw new FormatException("GM directory");
        string saved = System.IO.Path.TrimEndingDirectorySeparator(System.IO.Path.GetFullPath(root));
        if (!System.IO.Path.GetFileName(saved).Equals("Saved",StringComparison.OrdinalIgnoreCase) ||
            (!File.Exists(System.IO.Path.Combine(saved,"..","ThreeBody.uproject")) &&
             !string.Equals(Directory.GetParent(saved)?.Name,"ThreeBody",StringComparison.OrdinalIgnoreCase)))
            throw new FormatException("Not a ThreeBody project save directory");
        return System.IO.Path.Combine(saved,"GM","shortcuts.txt");
    }

    private static bool Persist(Browser state,string[] commands)
    {
        string temporary=state.Path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(state.Path)!);
            using (var output=new StreamWriter(new FileStream(temporary,FileMode.CreateNew,FileAccess.Write,FileShare.None),new UTF8Encoding(false)))
            {
                output.NewLine="\n";
                foreach (int index in state.Stars) output.WriteLine("* "+commands[index]);
                foreach (int index in state.Recent) output.WriteLine("> "+commands[index]);
            }
            File.Move(temporary,state.Path,true);
            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            try { File.Delete(temporary); } catch (IOException) {} catch (UnauthorizedAccessException) {}
            return false;
        }
    }

    internal static string Evaluate(JsonElement r)
    {
        string Text(string key) => r.GetProperty(key).GetString() ?? "";
        bool Flag(string key) => r.GetProperty(key).GetBoolean();
        int Number(string key) => r.GetProperty(key).GetInt32();
        string[] Strings(string key) => r.GetProperty(key).EnumerateArray().Select(x => x.GetString() ?? "").ToArray();
        int[] Ids(string key) => r.GetProperty(key).EnumerateArray().Select(x => x.GetInt32()).ToArray();

        string mode = Text("mode");
        if (mode == "input")
        {
            string key = Text("key");
            if (Flag("panel")) return "block";
            bool map = Flag("map");
            if (map && key is "jump" or "crouch" or "interact" or "ration") return "block";
            return key switch {
                "jump" when Flag("fly") => "ascend",
                "crouch" when Flag("fly") => "descend",
                "map" => map ? "close" : "open",
                "hud" when map && !Flag("hidden") => "hideClose",
                _ => key
            };
        }
        if (mode == "lock") return Flag("locked") ? "resume" : "pause";

        string owner=r.TryGetProperty("owner",out var token) ? token.GetString() ?? "" : "";
        bool live=owner.Length!=0;
        bool resume=live && Current.Owner==owner && mode!="load";
        var browser=resume ? Current : new Browser { Owner=owner };
        if (live && !resume) browser.Path=ShortcutPath(Text("saved"));
        string[] commands = Strings("commands");
        string[] labels = Strings("labels");
        int Lookup(string cmd) => Array.FindIndex(commands, x => x != "panel" && x.Equals(cmd, StringComparison.OrdinalIgnoreCase));
        int[] recent = resume ? browser.Recent : Ids("recent"), stars = resume ? browser.Stars : Ids("stars");
        int tab = resume ? browser.Tab : Number("tab"), slot = resume ? browser.Slot : Number("selected");
        string query = resume && mode!="edit" ? browser.Query : Text("query");
        int[] Visible() => GmRules.Filter(labels, commands, tab switch {
            1 => recent, 2 => stars, _ => Enumerable.Range(0,commands.Length).ToArray()
        }, query);
        string effect = "ignore";
        int keep = -1;
        void Star(int index)
        {
            if (index < 0 || index >= commands.Length || commands[index]=="panel") { effect="invalid"; return; }
            stars = GmRules.Toggle(stars,index,commands.Length);
            keep = index;
            effect = stars.Contains(index) ? "added" : "removed";
            if (tab != 2 || effect != "removed") slot = 0;
        }

        switch (mode)
        {
            case "load":
                var favorites = new List<int>();
                var history = new List<int>();
                string[] lines=live
                    ? (File.Exists(browser.Path) ? File.ReadAllLines(browser.Path,Encoding.UTF8) : Array.Empty<string>())
                    : Strings("lines");
                foreach (string line in lines)
                {
                    if (line.Length < 3) continue;
                    int id = Lookup(line[2..]);
                    if (id < 0) continue;
                    if (line.StartsWith("* ") && !favorites.Contains(id)) favorites.Add(id);
                    if (line.StartsWith("> ") && history.Count < 12 && !history.Contains(id)) history.Add(id);
                }
                stars = favorites.ToArray();
                recent = history.ToArray();
                slot = 0;
                break;
            case "edit":
                slot = 0;
                break;
            case "dispatch":
                string[] args = Strings("args");
                string verb = args.Length == 0 ? "" : args[0].ToLowerInvariant();
                string tail = string.Join(" ", args.Skip(1)).TrimStart();
                if (verb == "fav") Star(Lookup(tail));
                else if (verb is "search" or "recent" or "favorites")
                {
                    tab = verb switch { "search" => 0, "recent" => 1, _ => 2 };
                    query = tail;
                    slot = 0;
                    effect = "show";
                }
                else effect = "run";
                break;
            case "success":
                int idToRecord = Lookup(string.Join(" ", Strings("args")));
                if (idToRecord >= 0 && (recent.Length == 0 || recent[0] != idToRecord))
                {
                    recent = GmRules.Touch(recent,idToRecord,12);
                    effect = "save";
                    if (tab == 1) slot = 0;
                }
                break;
            case "event":
                int[] visible = Visible();
                int count = visible.Length;
                HashSet<string> pressed = new(Strings("keys"));
                bool Has(string key) => pressed.Contains(key);
                if (Has("mouse"))
                {
                    int hit = Number("hit");
                    if (hit == -2) effect = "edit";
                    else if (hit == -3) { query = ""; slot = 0; }
                    else if (hit is >= 100 and < 103) { tab = hit-100; slot = 0; }
                    else if (hit >= 0 && hit%200 < count)
                    {
                        slot = hit%200;
                        if (hit >= 200 || Has("secondary")) Star(visible[slot]);
                        else effect = "execute";
                    }
                }
                else if (Has("slash") || (Has("f") && Has("control"))) effect = "edit";
                else if (Has("tab")) { tab = (tab+1)%3; slot = 0; }
                else if (Has("back")) { query = ""; slot = 0; }
                else if (count > 0)
                {
                    int step = Has("left") ? -1 : Has("right") ? 1 : Has("up") ? -4 : Has("down") ? 4 : 0;
                    slot = (slot + step%count + count)%count;
                    if (Has("f")) Star(visible[slot]);
                    else if (Has("enter")) effect = "execute";
                }
                break;
            default: throw new FormatException("Unknown panel operation");
        }

        if (query.Length > 48) query = query[..(char.IsHighSurrogate(query[47]) ? 47 : 48)];
        int[] filtered = Visible();
        int kept = keep < 0 ? -1 : Array.IndexOf(filtered, keep);
        slot = kept >= 0 ? kept : Math.Clamp(slot, 0, Math.Max(0, filtered.Length-1));
        if (live)
        {
            browser.Query=query;
            browser.Slot=slot;
            browser.Tab=tab;
            browser.Stars=stars;
            browser.Recent=recent;
            if (effect is "save" or "added" or "removed") browser.SaveError=!Persist(browser,commands);
            Current=browser;
            effect=(browser.SaveError?"1":"0")+effect;
        }
        // Keep query last. It can contain a literal pipe.
        return string.Join("|",effect,tab,slot,string.Join(",",filtered),string.Join(",",stars),string.Join(",",recent),query);
    }
}

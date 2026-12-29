using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace ThreeBody.FireRules.Tests;

// Regression guard for migrated decisions. A lexical scan does not prove semantic completeness.
internal static class NativeBoundaryTests
{
    internal static void Run(TestContext t, string root)
    {
        var native = Path.Combine(root, "Source", "ThreeBody");
        var runtime = Path.Combine(root, "Script", "FireRules", "Gameplay");
        var offline = Path.Combine(root, "Stage", "CSharp", "Source", "ThreeBodyFireRules", "Gameplay");
        var handlers = Regex.Matches(File.ReadAllText(Path.Combine(runtime, "Gameplay.cs")),
            "case \"([A-Za-z0-9]+)\":").Select(m => m.Groups[1].Value).ToHashSet();
        var files = Directory.EnumerateFiles(native, "*", SearchOption.AllDirectories)
            .Where(p => Path.GetExtension(p) is ".h" or ".cpp" or ".inl").ToArray();
        var keys = new HashSet<string>();
        const string fields = @"\b(CPhase|LakeStage|GateStage|ProphecyStage|RationCount|ObserveCount|LowerIceFails|CShadeFails|LakeFails|PendulumHitStreak|FinalAudienceStep|DeliveredScrolls|SoakDay)";
        var progression = new Regex(fields + @"\s*(?:==|!=|<=|>=|<|>|\+\+|--|[-+]=|=\s*[1-9])|(?:\+\+|--)\s*(?:Adv->)?" + fields);
        int findings = 0;
        bool legacyFireRules = false;
        foreach (string file in files)
        {
            int line = 0;
            foreach (string raw in File.ReadLines(file))
            {
                ++line;
                string code = raw.Split("//", 2)[0];
                if (Regex.IsMatch(code, "\\b(DescribeFireWarmth|IsLeewardOfFire|ComputeFacingFireDot|RunFireLogicSelfTests)\\b"))
                    legacyFireRules = true;
                if (progression.IsMatch(code))
                {
                    Console.WriteLine($"[native] {Path.GetRelativePath(root,file)}:{line} {raw.Trim()}");
                    ++findings;
                }
                foreach (Match m in Regex.Matches(code, "(?:QueryGameplay|ThreeBodyRuleQuery::Read)\\(TEXT\\(\"([A-Za-z0-9]+)\"\\)"))
                    keys.Add(m.Groups[1].Value);
            }
        }
        Console.WriteLine($"Native review files={files.Length} literal routes={keys.Count} direct progression findings={findings}");
        t.Check("native direct progression patterns",files.Length>0 && findings==0);
        t.Check("native fire rules removed",!File.Exists(Path.Combine(native,"ThreeBodyFireLogic.cpp")) && !legacyFireRules);
        var textRules=File.ReadAllText(Path.Combine(runtime,"TextRules.cs"));
        var hudKeys=new HashSet<string>();
        foreach(string name in new[]{"ThreeBodyHUD.cpp","ThreeBodyHUDLook.inl","ThreeBodyGMDraw.inl"})
            foreach(Match m in Regex.Matches(File.ReadAllText(Path.Combine(native,name)),"UiLabel\\(TEXT\\(\"([^\"]+)\"\\)\\)"))
                hudKeys.Add(m.Groups[1].Value);
        t.Check("managed hud text keys",hudKeys.Count>0 && hudKeys.All(k=>textRules.Contains($"\"{k}\" =>")));
        t.Check("managed bridge registration",keys.Count>0 && keys.IsSubsetOf(handlers));
        t.Check("managed runstate route",keys.Contains("runState"));
        var runStateFields=Regex.Matches(File.ReadAllText(Path.Combine(runtime,"RunState.cs")),
            @"^\s*internal\s+(?:bool|int|uint|float|string)\s+([A-Za-z0-9_]+)",RegexOptions.Multiline)
            .Select(m=>m.Groups[1].Value).ToHashSet();
        var stateWrite=new Regex(@"(?<![A-Za-z0-9_.>])(?:(?:Adv->|S\.|A\.))?\b("+string.Join("|",runStateFields)+@")\s*(?:=(?!=)|\+\+|--|\+=|-=)");
        string[] mirrorSync={
            "ObserveTimer = NewTimer;","bObserving = NewObserving != 0;",
            "PendulumHitCooldown=HitClock[0];","PendulumStreakTimer=HitClock[1];",
            "PendulumHitStreak=static_cast<int32>(HitClock[2]);","S.PendulumCrossCount = Count;"
        };
        int stateFindings=0;
        foreach (string file in files.Where(f =>
                     Path.GetFileName(f) is "ThreeBodyGameMode.cpp" or "ThreeBodyGameModeBox.inl" or "ThreeBodyAdventureNext.inl"))
        {
            int line = 0;
            foreach (string raw in File.ReadLines(file))
            {
                ++line;
                string code = raw.Split("//", 2)[0];
                if (Regex.IsMatch(code, @"^\s*(?:bool|int32|uint32|float|FString|TArray)\s+[A-Za-z0-9_]+\s*=")) continue;
                if (!stateWrite.IsMatch(code)) continue;
                string trimmed = raw.Trim();
                if (mirrorSync.Any(m => trimmed == m)) continue;
                Console.WriteLine($"[runstate] {Path.GetRelativePath(root,file)}:{line} {trimmed}");
                ++stateFindings;
            }
        }
        Console.WriteLine($"Native runstate fields={runStateFields.Count} direct writes={stateFindings}");
        t.Check("runstate direct assignment patterns in game mode and adventure",runStateFields.Count>=60 && stateFindings==0);
        string[] mergedHeaders={"ThreeBodyRuleQuery.h","ThreeBodyShadeSun.h","ThreeBodyFireLogic.h","ThreeBodyPalaceLayout.h","ThreeBodyBoWardrobeData.inl"};
        string bridgeHeader=File.ReadAllText(Path.Combine(native,"ThreeBodyFireBridge.h"));
        string mathHeader=File.ReadAllText(Path.Combine(native,"ThreeBodyMath.h"));
        string typesHeader=File.ReadAllText(Path.Combine(native,"ThreeBodyTypes.h"));
        string wardrobeHeader=File.ReadAllText(Path.Combine(native,"ThreeBodyBoWardrobe.inl"));
        t.Check("native thin headers consolidated",mergedHeaders.All(n=>!File.Exists(Path.Combine(native,n)))
            && bridgeHeader.Contains("namespace ThreeBodyRuleQuery")
            && bridgeHeader.Contains("FFirePlayState")
            && mathHeader.Contains("namespace ThreeBodyPalaceLayout")
            && typesHeader.Contains("ThreeBodyShadeSun")
            && wardrobeHeader.Contains("ThreeBodyWardrobeData"));
        ReviewNativeSurface(t, root, native, files);
        var a = Directory.GetFiles(runtime, "*.cs").Select(Path.GetFileName).Order().ToArray();
        var b = Directory.GetFiles(offline, "*.cs").Select(Path.GetFileName).Order().ToArray();
        t.Check("managed file set",a.Length>0 && a.SequenceEqual(b));
        foreach (var name in a)
            t.Check("managed mirror "+name,
                File.ReadAllText(Path.Combine(runtime,name!)).ReplaceLineEndings() ==
                File.ReadAllText(Path.Combine(offline,name!)).ReplaceLineEndings());
    }

    // Metadata names include property accessors. Public methods are evidence of a
    // candidate binding, not proof that a particular overload has matching semantics.
    private static readonly Dictionary<string, string> Aliases = new()
    {
        ["SetControlRotation"]="AController.set_ControlRotation",
        ["GetCharacterMovement"]="ACharacter.get_CharacterMovement",
        ["GetPawn"]="AController.get_ControlledPawn",
        ["GetHUD"]="APlayerController.get_HUD",
        ["SetIntensity"]="ULightComponent.set_Intensity",
        ["SetMobility"]="USceneComponent.set_Mobility",
        ["SetRelativeScale3D"]="USceneComponent.set_RelativeScale3D",
        ["SetCollisionEnabled"]="UPrimitiveComponent.set_CollisionEnabled",
        ["SetCastShadow"]="UPrimitiveComponent.set_CastShadow",
        ["SetGenerateOverlapEvents"]="UPrimitiveComponent.set_GenerateOverlapEvents",
        ["SetAnimInstanceClass"]="USkeletalMeshComponent.set_AnimInstanceClass",
        ["K2_DrawText"]="UCanvas.DrawText",
        ["K2_DrawTexture"]="UCanvas.DrawTexture"
    };

    private static HashSet<string> PublicMethods(string dll)
    {
        using var stream = File.OpenRead(dll);
        using var pe = new PEReader(stream);
        MetadataReader reader = pe.GetMetadataReader();
        var names = new HashSet<string>(StringComparer.Ordinal);
        foreach (var handle in reader.TypeDefinitions)
        {
            var type = reader.GetTypeDefinition(handle);
            if (reader.GetString(type.Namespace) != "UnrealSharp.Engine" ||
                (type.Attributes & TypeAttributes.VisibilityMask) != TypeAttributes.Public) continue;
            string name = reader.GetString(type.Name);
            foreach (var entry in type.GetMethods())
            {
                var method = reader.GetMethodDefinition(entry);
                if ((method.Attributes & MethodAttributes.MemberAccessMask) == MethodAttributes.Public)
                    names.Add(name+"."+reader.GetString(method.Name));
            }
        }
        return names;
    }

    private static bool IsModule(string path, string text)
    {
        string expected = path switch
        {
            "ThreeBody.h" => "#pragma once\n#include \"CoreMinimal.h\"\nDECLARE_LOG_CATEGORY_EXTERN(LogThreeBody, Log, All);",
            "ThreeBody.cpp" => "#include \"ThreeBody.h\"\n#include \"Modules/ModuleManager.h\"\nIMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, ThreeBody, \"ThreeBody\");\nDEFINE_LOG_CATEGORY(LogThreeBody);",
            _ => ""
        };
        return expected.Length > 0 && text.ReplaceLineEndings("\n").Replace("\n\n","\n").Trim() == expected;
    }

    private static void ReviewNativeSurface(TestContext t, string root, string native, string[] files)
    {
        bool strict = Environment.GetEnvironmentVariable("THREEBODY_STRICT_NATIVE") == "1";
        string dll = Path.Combine(root, "Binaries", "Managed", "net10.0", "UnrealSharp.dll");
        bool available = File.Exists(dll);
        var methods = available ? PublicMethods(dll) : new HashSet<string>();
        var missing = Aliases.Values.Where(v => !methods.Contains(v)).ToArray();
        if (available || strict)
            t.Check("public UnrealSharp binding aliases", available && missing.Length == 0,
                available ? string.Join(", ", missing) : "missing " + dll);
        else
            Console.WriteLine("[native] binding check skipped, missing " + dll);

        string manifestPath = Path.Combine(root, "docs", "UE5", "NATIVE_FUNCTIONS.json");
        var errors = new List<string>();
        int moduleFiles = 0, functionCount = 0, category2 = 0, category3 = 0, fragments = 0;
        int manifestCategory1Files = 0;
        if (!File.Exists(manifestPath))
        {
            errors.Add("missing manifest " + manifestPath);
        }
        else
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(manifestPath));
            JsonElement manifest = doc.RootElement;
            if (manifest.GetProperty("schema").GetInt32() != 1) errors.Add("manifest schema");
            JsonElement manifestFiles = manifest.GetProperty("files");
            var actualPaths = files.Select(f => Path.GetRelativePath(native, f).Replace('\\', '/'))
                .Order(StringComparer.Ordinal).ToArray();
            var declaredPaths = manifestFiles.EnumerateObject().Select(p => p.Name)
                .Order(StringComparer.Ordinal).ToArray();
            foreach (string p in actualPaths.Except(declaredPaths)) errors.Add("manifest missing file " + p);
            foreach (string p in declaredPaths.Except(actualPaths)) errors.Add("manifest extra file " + p);

            foreach (string file in files.Order(StringComparer.Ordinal))
            {
                string path = Path.GetRelativePath(native, file).Replace('\\', '/');
                if (!manifestFiles.TryGetProperty(path, out JsonElement fileEntry)) continue;
                int fileCat = 0;
                if (!fileEntry.TryGetProperty("category", out JsonElement fileCategory) ||
                    !fileCategory.TryGetInt32(out fileCat) || fileCat is < 1 or > 3)
                    errors.Add($"manifest bad file category {path}");
                if (fileEntry.TryGetProperty("why", out JsonElement fileWhy) == false ||
                    string.IsNullOrWhiteSpace(fileWhy.GetString())) errors.Add($"manifest empty why {path}");
                if (fileCat != 1 && (fileEntry.TryGetProperty("managed", out JsonElement fileManaged) == false ||
                    string.IsNullOrWhiteSpace(fileManaged.GetString()))) errors.Add($"manifest empty managed {path}");
                string source = File.ReadAllText(file);
                string[] rawLines = File.ReadAllLines(file);
                bool module = IsModule(path, source);
                if (module) ++moduleFiles;
                if (fileCat == 1)
                {
                    ++manifestCategory1Files;
                    if (!module) errors.Add($"manifest category1 non-module {path}");
                    if (!fileEntry.TryGetProperty("moduleOnly", out JsonElement moduleOnly) || !moduleOnly.GetBoolean())
                        errors.Add($"manifest moduleOnly missing {path}");
                }
                else if (module) errors.Add($"module not classified category1 {path}");

                bool fragment = false;
                if (fileEntry.TryGetProperty("fragmentOf", out JsonElement fragmentOf))
                {
                    fragment = true;
                    ++fragments;
                    if (path != "ThreeBodyGMDraw.inl" || !fragmentOf.GetString()!.Contains("AThreeBodyHUD::DrawHUD") ||
                        !source.Contains("gmRuntime", StringComparison.Ordinal) || !source.Contains("DrawRequest", StringComparison.Ordinal))
                        errors.Add($"manifest invalid fragment {path}");
                }

                var rawFunctions = fragment ? new List<NativeFunction>() : ScanFunctions(rawLines);
                var entries = new List<(string Name, string Hash, bool Used, JsonElement Node)>();
                if (fileEntry.TryGetProperty("functions", out JsonElement manifestFunctions))
                {
                    foreach (JsonElement fn in manifestFunctions.EnumerateArray())
                    {
                        string name = fn.GetProperty("name").GetString() ?? "";
                        string why = fn.GetProperty("why").GetString() ?? "";
                        string managed = fn.GetProperty("managed").GetString() ?? "";
                        if (name.Length == 0 || why.Length == 0 || managed.Length == 0)
                            errors.Add($"manifest incomplete function {path}::{name}");
                        int cat = 0;
                        if (!fn.TryGetProperty("category", out JsonElement catEl) || !catEl.TryGetInt32(out cat) || cat is < 1 or > 3)
                            errors.Add($"manifest bad category {path}::{name}");
                        if (cat == 1) errors.Add($"manifest function category1 {path}::{name}");
                        if (cat == 2) ++category2;
                        if (cat == 3)
                        {
                            ++category3;
                            if (!fn.TryGetProperty("benchmark", out JsonElement benchName) ||
                                !manifest.TryGetProperty("benchmarks", out JsonElement benchmarks) ||
                                !benchmarks.TryGetProperty(benchName.GetString() ?? "", out JsonElement bench) ||
                                !bench.TryGetProperty("nativeNs", out JsonElement nativeNs) ||
                                !bench.TryGetProperty("managedNs", out JsonElement managedNs) ||
                                nativeNs.GetDouble() > managedNs.GetDouble() ||
                                !bench.TryGetProperty("algorithm", out JsonElement algorithm) ||
                                !bench.TryGetProperty("samples", out JsonElement samples) ||
                                samples.GetInt32() <= 0 || string.IsNullOrWhiteSpace(algorithm.GetString()))
                                errors.Add($"manifest unproven category3 {path}::{name}");
                        }
                        string hash = fn.GetProperty("sha256").GetString() ?? "";
                        entries.Add((name, hash, false, fn));
                    }
                }
                var configuredNames = entries.Select(e => e.Name).ToHashSet(StringComparer.Ordinal);
                var seenNames = new HashSet<string>(StringComparer.Ordinal);
                foreach (NativeFunction fn in rawFunctions)
                {
                    ++functionCount;
                    seenNames.Add(fn.Name);
                    string hash = Fingerprint(rawLines, fn.StartLine, fn.EndLine);
                    int match = entries.FindIndex(e => !e.Used && e.Name == fn.Name && e.Hash == hash);
                    if (match >= 0)
                    {
                        var used = entries[match];
                        used.Used = true;
                        entries[match] = used;
                    }
                    else if (entries.Any(e => !e.Used && e.Name == fn.Name))
                        errors.Add($"native-review {path}:{fn.StartLine} {fn.Name} body changed without function audit");
                    else if (!configuredNames.Contains(fn.Name))
                        errors.Add($"native-review {path}:{fn.StartLine} uncovered function {fn.Name}");
                    else
                        errors.Add($"native-review {path}:{fn.StartLine} extra function occurrence {fn.Name}");
                }
                foreach (var entry in entries.Where(e => !e.Used))
                    errors.Add($"native-review {path} stale manifest entry {entry.Name}");
                if (!fragment && fileCat != 1 && rawFunctions.Count == 0 &&
                    !(fileEntry.TryGetProperty("data", out JsonElement data) && !string.IsNullOrWhiteSpace(data.GetString())))
                    errors.Add($"manifest no functions/data evidence {path}");
            }
        }
        foreach (string e in errors.Take(20)) Console.WriteLine("[native-review] " + e);
        foreach (string e in errors.Skip(20)) Console.WriteLine($"[native-review] ... {errors.Count - 20} more");
        bool complete = errors.Count == 0 && moduleFiles == 2 && manifestCategory1Files == 2 &&
                        fragments == 1 && !File.Exists(Path.Combine(native, "ThreeBodyFireLogic.cpp"));
        Console.WriteLine($"Native audit {(complete ? "COMPLETE" : "INCOMPLETE")} files={files.Length} moduleFiles={moduleFiles} functions={functionCount} category2={category2} category3={category3} fragments={fragments} errors={errors.Count} publicAliases={Aliases.Count - missing.Length}/{Aliases.Count} strict={strict}");
        t.Check("native module contains registration and logging only", moduleFiles == 2);
        t.Check("native function evidence", complete, string.Join("; ", errors.Take(8)));
        t.Check("native semantic migration guards", SemanticMigrationGuards(native), "migrated native decision still present");
        if (strict)
            t.Check("strict native binding evidence", complete && available && missing.Length == 0,
                available ? "manifest or bindings incomplete" : "missing " + dll);
    }

    private static bool SemanticMigrationGuards(string native)
    {
        string Body(string file, string name)
        {
            string path = Path.Combine(native, file);
            string[] raw = File.ReadAllLines(path);
            List<NativeFunction> funcs = ScanFunctions(raw);
            NativeFunction? fn = funcs.FirstOrDefault(f => f.Name == name || f.Name.EndsWith("::" + name, StringComparison.Ordinal));
            if (fn == null) return "";
            return string.Join("\n", raw.Skip(fn.StartLine - 1).Take(fn.EndLine - fn.StartLine + 1));
        }
        bool ok = true;
        foreach (string file in new[] { "ThreeBodyPendulumArt.inl", "ThreeBodyPortraitLight.inl", "ThreeBodyGuardPass01.inl",
                     "ThreeBodyFabPass01.inl", "ThreeBodyDarkRuinsPass01.inl", "ThreeBodyHeroGuardPass.inl" })
        {
            string body = Body(file, "LoadConfig");
            ok &= body.Length > 0 && !body.Contains("FMath::Clamp", StringComparison.Ordinal) &&
                  !body.Contains("NormalizeObjectPath(Out", StringComparison.Ordinal);
        }
        ok &= Body("ThreeBodyPendulumArt.inl", "LoadConfig").Contains("Prepare(TEXT(\"pendulum\")", StringComparison.Ordinal);
        ok &= Body("ThreeBodyPortraitLight.inl", "LoadConfig").Contains("Prepare(TEXT(\"portrait\")", StringComparison.Ordinal);
        ok &= Body("ThreeBodyHeroGuardPass.inl", "LoadConfig").Contains("TEXT(\"hero-next\")", StringComparison.Ordinal);
        ok &= Body("ThreeBodyAdventureNext.inl", "LoadConfig").Contains("TEXT(\"adventure\")", StringComparison.Ordinal);
        string teleport = Body("ThreeBodyGameMode.cpp", "TeleportHeroToGround");
        ok &= teleport.Contains("TeleportReset", StringComparison.Ordinal) && !teleport.Contains("PatchRunState", StringComparison.Ordinal);
        string flow = Body("ThreeBodyGameMode.cpp", "RunAdventureFlow");
        ok &= flow.Contains("CarryVisual", StringComparison.Ordinal) && !flow.Contains("bCarryingScroll ||", StringComparison.Ordinal);
        string tick = Body("ThreeBodyGameMode.cpp", "Tick");
        ok &= tick.Contains("frameReset", StringComparison.Ordinal) && !tick.Contains("TEXT(\"bObserving\")", StringComparison.Ordinal);
        string camera = Body("ThreeBodyGameModeBox.inl", "UpdateObsCamera");
        ok &= camera.Contains("ctrlYaw", StringComparison.Ordinal) && !camera.Contains("FindDeltaAngleDegrees", StringComparison.Ordinal) &&
              !camera.Contains("FMath::Clamp", StringComparison.Ordinal);
        string expression = Body("ThreeBodyHeroGuardPass.inl", "UpdateExpression");
        ok &= expression.Contains("SetMorphTarget", StringComparison.Ordinal) && !expression.Contains("FMath::Sin", StringComparison.Ordinal) &&
              !expression.Contains("BlinkInterval", StringComparison.Ordinal);
        string edit = Body("ThreeBodyGM.inl", "Edit");
        ok &= edit.Contains("editLayout", StringComparison.Ordinal) && !edit.Contains("FMargin(60,128,338,36)", StringComparison.Ordinal);
        return ok;
    }

    private sealed class NativeFunction
    {
        internal string Name = "";
        internal int StartLine;
        internal int EndLine;
    }

    private static readonly HashSet<string> ScannerControls = new(StringComparer.Ordinal)
    {
        "if", "for", "while", "switch", "catch", "else", "return", "sizeof", "alignof", "decltype",
        "static_assert", "case", "do", "try", "UCLASS", "USTRUCT", "UENUM", "UFUNCTION", "UPROPERTY",
        "GENERATED_BODY", "UPARAM", "UINTERFACE", "UMETA", "DEFINE_LOG_CATEGORY", "IMPLEMENT_PRIMARY_GAME_MODULE"
    };
    private static readonly HashSet<string> ScannerSkipNames = new(StringComparer.Ordinal)
    {
        "UE_LOG", "check", "ensure", "verify", "SNew", "SAssignNew", "MakeShared", "StaticClass"
    };
    private static readonly Regex ScannerSkipHeader = new(
        @"\b(?:enum\s+class|enum\s+struct|using\s+\w+\s*=|typedef\s+|#include|#define|#if|#endif|#else)", RegexOptions.Compiled);
    private static readonly Regex ScannerControlStart = new(
        @"^(?:if|for|while|switch|else|do|try|catch)\b", RegexOptions.Compiled);
    private static readonly Regex ScannerName = new(
        @"([A-Za-z_~][A-Za-z0-9_]*(?:::[A-Za-z_~][A-Za-z0-9_]*)*)\s*\(", RegexOptions.Compiled);

    private static string StripNativeCommentsAndStrings(string text)
    {
        char[] output = text.ToCharArray();
        int state = 0; // 0 code, 1 line comment, 2 block comment, 3 string, 4 char
        for (int i = 0; i < output.Length; ++i)
        {
            char c = text[i];
            char nxt = i + 1 < text.Length ? text[i + 1] : '\0';
            if (state == 0)
            {
                if (c == '/' && nxt == '/') { output[i] = ' '; output[i + 1] = ' '; ++i; state = 1; }
                else if (c == '/' && nxt == '*') { output[i] = ' '; output[i + 1] = ' '; ++i; state = 2; }
                else if (c == '"') { output[i] = ' '; state = 3; }
                else if (c == '\'') { output[i] = ' '; state = 4; }
            }
            else if (state == 1)
            {
                if (c == '\n') state = 0;
                else output[i] = ' ';
            }
            else if (state == 2)
            {
                if (c == '*' && nxt == '/') { output[i] = ' '; output[i + 1] = ' '; ++i; state = 0; }
                else if (c != '\n') output[i] = ' ';
            }
            else
            {
                char quote = state == 3 ? '"' : '\'';
                if (c == '\\' && i + 1 < output.Length)
                {
                    output[i] = ' '; output[i + 1] = ' '; ++i;
                }
                else if (c == quote) { output[i] = ' '; state = 0; }
                else if (c != '\n') output[i] = ' ';
            }
        }
        return new string(output);
    }

    private static List<NativeFunction> ScanFunctions(string[] rawLines)
    {
        string raw = string.Join("\n", rawLines);
        string code = StripNativeCommentsAndStrings(raw);
        var stack = new List<string>();
        var open = new Stack<NativeFunction>();
        var result = new List<NativeFunction>();
        var stmt = new StringBuilder();
        int? stmtStart = null;
        int lineNo = 1, paren = 0, n = code.Length;
        for (int i = 0; i < n; ++i)
        {
            char c = code[i];
            if (c == '\n') { ++lineNo; stmt.Append(' '); continue; }
            if (c == '#')
            {
                bool lineStart = true;
                for (int k = i - 1; k >= 0; --k)
                {
                    if (code[k] == '\n') break;
                    if (!char.IsWhiteSpace(code[k])) { lineStart = false; break; }
                }
                if (lineStart)
                {
                    int j = code.IndexOf('\n', i);
                    i = j < 0 ? n : j - 1;
                    continue;
                }
            }
            if (c == '(') ++paren; else if (c == ')') paren = Math.Max(0, paren - 1);
            bool inFunc = stack.Contains("function");
            if (stmtStart == null && !char.IsWhiteSpace(c)) stmtStart = lineNo;
            if (!inFunc)
            {
                if (c != '{' && c != '}' && c != ';') stmt.Append(c);
                else if (c == ';') { stmt.Clear(); stmtStart = null; paren = 0; }
                else if (c == '{')
                {
                    string h = Regex.Replace(stmt.ToString().Trim(), @"\s+", " ");
                    string kind = "block";
                    if (Regex.IsMatch(h, @"\bnamespace\b") && !h.Split('=')[0].Contains('(')) kind = "namespace";
                    else if (Regex.IsMatch(h, @"\b(?:struct|class)\b\s+\w+[^()]*$") && !h.Contains('(')) kind = "type";
                    else if (Regex.IsMatch(h, @"\benum\b") && !h.Contains('(')) kind = "enum";
                    else if (h.Contains('(') && paren == 0 && !ScannerSkipHeader.IsMatch(h) && !ScannerControlStart.IsMatch(h))
                    {
                        Match m = ScannerName.Match(h);
                        if (m.Success)
                        {
                            string name = m.Groups[1].Value;
                            string shortName = name.Contains("::") ? name[(name.LastIndexOf("::", StringComparison.Ordinal) + 2)..] : name;
                            string pre = h[..m.Index].Trim();
                            if (!ScannerControls.Contains(shortName) && !ScannerSkipNames.Contains(shortName) &&
                                !pre.Contains('=') && !Regex.IsMatch(pre, @"\b(?:return|new)$") && !h.StartsWith("auto "))
                            {
                                var fn = new NativeFunction { Name = name, StartLine = stmtStart ?? lineNo, EndLine = lineNo };
                                result.Add(fn);
                                open.Push(fn);
                                kind = "function";
                            }
                        }
                    }
                    stack.Add(kind);
                    stmt.Clear(); stmtStart = null; paren = 0;
                }
                else
                {
                    if (stack.Count > 0)
                    {
                        string popped = stack[^1];
                        stack.RemoveAt(stack.Count - 1);
                        if (popped == "function" && open.Count > 0) open.Pop().EndLine = lineNo;
                    }
                    stmt.Clear(); stmtStart = null; paren = 0;
                }
            }
            else
            {
                if (c == '{') stack.Add("block");
                else if (c == '}')
                {
                    if (stack.Count > 0)
                    {
                        string popped = stack[^1];
                        stack.RemoveAt(stack.Count - 1);
                        if (popped == "function" && open.Count > 0) open.Pop().EndLine = lineNo;
                    }
                    if (!stack.Contains("function")) { stmt.Clear(); stmtStart = null; paren = 0; }
                }
            }
        }
        return result;
    }

    private static string Fingerprint(string[] rawLines, int startLine, int endLine)
    {
        string body = string.Join("\n", rawLines.Skip(startLine - 1).Take(endLine - startLine + 1));
        return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(
            System.Text.Encoding.UTF8.GetBytes(body))).ToLowerInvariant();
    }
}

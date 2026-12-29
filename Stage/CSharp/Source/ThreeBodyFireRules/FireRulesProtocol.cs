using System.Buffers;
using System.Text;
using System.Text.Json;

namespace ThreeBody.FireRules;

/// <summary>
/// 营火会话由 C# 保存。没有 session 的离线请求保持独立。热重载后从最后已提交的状态恢复。
/// 协议版本由 FireRuleConstants.ProtocolVersion 定义。
/// </summary>
public static class FireRulesProtocol
{
    public const int ProtocolVersion = FireRuleConstants.ProtocolVersion;

    public static string Execute(string? requestJson)
    {
        string op = string.Empty;
        try
        {
            if (string.IsNullOrWhiteSpace(requestJson))
            {
                return WriteError(op, "empty request");
            }

            using JsonDocument document = JsonDocument.Parse(requestJson);
            JsonElement root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                return WriteError(op, "request must be a JSON object");
            }

            op = GetString(root, "op");
            return op switch
            {
                "resetAll" => HandleResetAll(root),
                "resetTransient" => HandleResetTransient(root),
                "addWood" => HandleAddWood(root),
                "tick" => HandleTick(root),
                "strike" => HandleStrike(root),
                "warmth" => HandleWarmth(root),
                "gameplay" => HandleGameplay(root),
                "bodyRate" => HandleBodyRate(root),
                "climate" => HandleClimate(root),
                _ => WriteError(op, $"unknown op '{op}'"),
            };
        }
        catch (Exception ex)
        {
            return WriteError(op, ex.Message);
        }
    }

    // Keep tunable methods free of lambdas and local functions. UnrealSharp can patch
    // plain method bodies in PIE but defers edits with compiler-generated closures.
    private static float ExposureRate(bool hot, bool shade, bool covered)
    {
        return !hot ? -9f : shade ? -16f : covered ? 3f : 10f;
    }

    private static float AidScale(bool hot, bool shade, float aid)
    {
        return hot && !shade ? aid : 1f;
    }

    private static float DryingRate()
    {
        return 1f;
    }

    // Return policy values, never live timers or a replacement checkpoint.
    private static string HandleClimate(JsonElement root)
    {
        if (GetInt(root, "protocol") != ProtocolVersion)
            throw new FormatException("unsupported climate protocol");
        bool hot = GetBool(root, "hot");
        bool shade = GetBool(root, "shade");
        bool covered = GetBool(root, "covered");
        float aid = GetFloat(root, "aid");
        float soak = GetFloat(root, "soak");
        float cool = GetFloat(root, "cool");
        float wet = GetFloat(root, "wet");
        float hold = GetFloat(root, "hold");
        if (aid is < 0 or > 10 || soak is < 0.1f or > 60 || cool is < 0 or > 100 ||
            wet is < 0 or > 3600 || hold is < 0.1f or > 60)
            throw new FormatException("invalid climate tuning");
        float heat = ExposureRate(hot, shade, covered);
        float scale = AidScale(hot, shade, aid);
        float dry = DryingRate();
        return WriteOk("climate", null, w =>
        {
            w.WriteNumber("heat", heat);
            w.WriteNumber("scale", scale);
            w.WriteNumber("soak", soak);
            w.WriteNumber("cool", cool);
            w.WriteNumber("wet", wet);
            w.WriteNumber("dry", dry);
            w.WriteNumber("hold", hold);
        });
    }

    // Only the rate crosses the bridge. UE integrates it and owns all survival state.
    private static string HandleBodyRate(JsonElement root)
    {
        if (GetInt(root, "protocol") != ProtocolVersion)
            throw new FormatException("unsupported bodyRate protocol");
        float rate = BodyRate(GetString(root, "sky"), GetFloat(root, "fire"), GetFloat(root, "wetScale"));
        return WriteOk("bodyRate", null, w => w.WriteNumber("rate", rate));
    }

    private static float BodyRate(string sky, float fire, float wetScale)
    {
        float rate = sky switch
        {
            "dusk" => -0.25f,
            "night" => -1.2f,
            "heat" => -0.10f,
            "blue" => 0.15f,
            _ => throw new FormatException("unknown sky")
        };
        if (wetScale < 0f) throw new FormatException("invalid wetScale");
        if (fire > 0.05f) rate = fire;
        if (rate < 0f) rate *= wetScale;
        return rate;
    }

    private static string HandleGameplay(JsonElement root)
    {
        if (GetInt(root, "protocol") != ProtocolVersion)
            throw new FormatException("unsupported gameplay protocol");
        string result = ThreeBody.GameplayRules.Gameplay.Dispatch(root);
        return WriteOk("gameplay", null, writer => writer.WriteString("result", result));
    }

    private static string HandleResetAll(JsonElement root)
    {
        FirePlayState state = ReadState(root);
        state.ResetAll();
        return WriteOk("resetAll", state, null);
    }

    private static string HandleResetTransient(JsonElement root)
    {
        FirePlayState state = ReadState(root);
        state.ResetTransient();
        return WriteOk("resetTransient", state, null);
    }

    private static string HandleAddWood(JsonElement root)
    {
        int count = root.TryGetProperty("count", out _) ? GetInt(root, "count") : 1;
        FirePlayState state = ReadState(root);
        bool accepted = state.AddWood(count);
        return WriteOk("addWood", state, writer => writer.WriteBoolean("accepted", accepted));
    }

    private static string HandleTick(JsonElement root)
    {
        float deltaSeconds = GetFloat(root, "deltaSeconds");
        FirePlayState state = ReadState(root);
        state.Tick(deltaSeconds);
        return WriteOk("tick", state, null);
    }

    private static string HandleStrike(JsonElement root)
    {
        FirePlayState state = ReadState(root);
        FireStrikeOutcome outcome = state.TryStrike(out float warmthBonus);
        bool canStrike = state.CanStrike();
        int strikesRemaining = state.GetStrikesRemaining();
        return WriteOk("strike", state, writer =>
        {
            writer.WriteNumber("outcome", (int)outcome);
            writer.WriteString("outcomeName", outcome.ToString());
            writer.WriteNumber("warmthBonus", warmthBonus);
            writer.WriteBoolean("canStrike", canStrike);
            writer.WriteNumber("strikesRemaining", strikesRemaining);
        });
    }

    private static string HandleWarmth(JsonElement root)
    {
        bool nearB = GetBool(root, "nearB");
        bool litB = GetBool(root, "litB");
        bool otherLitNear = GetBool(root, "otherLitNear");
        float heroX = GetFloat(root, "heroX");
        float heroY = GetFloat(root, "heroY");
        float fireX = GetFloat(root, "fireX");
        float fireY = GetFloat(root, "fireY");
        float heroYawDeg = GetFloat(root, "heroYawDeg");
        bool crouched = GetBool(root, "crouched");

        FireVector2 toFire2D = new(fireX - heroX, fireY - heroY);
        float yawRad = heroYawDeg * (MathF.PI / 180.0f);
        FireVector2 heroFwd2D = new(MathF.Cos(yawRad), MathF.Sin(yawRad));
        bool leeward = nearB && FireRulesMath.IsLeewardOfFire(heroX, heroY, fireX, fireY);

        FireWarmthBreakdown warmth = FireRulesMath.EvaluateFireWarmth(
            nearB,
            litB,
            otherLitNear,
            toFire2D,
            heroFwd2D,
            crouched,
            leeward);

        return WriteOk("warmth", null, writer =>
        {
            writer.WritePropertyName("warmth");
            WriteWarmth(writer, warmth);
        });
    }

    // UE invokes gameplay on the game thread. Never store a reference to a UObject.
    private static readonly System.Collections.Generic.Dictionary<string,FirePlayState> Fires = new();

    internal static void EndSession(string id) => Fires.Remove(id);

    private static FirePlayState ReadState(JsonElement root)
    {
        string? id = root.TryGetProperty("session",out var key) ? key.GetString() : null;
        if (string.IsNullOrEmpty(id)) return RestoreFire(root);
        if (Fires.TryGetValue(id,out var state)) return state;
        return Fires[id] = RestoreFire(root);
    }

    private static FirePlayState RestoreFire(JsonElement root)
    {
        if (!root.TryGetProperty("state", out JsonElement state) || state.ValueKind != JsonValueKind.Object)
        {
            throw new FormatException("missing object field 'state'");
        }

        return new FirePlayState
        {
            WoodCarried = GetInt(state, "woodCarried"),
            WoodCollected = GetInt(state, "woodCollected"),
            StrikeCount = GetInt(state, "strikeCount"),
            IsLit = GetBool(state, "lit"),
            StrikeCooldown = GetFloat(state, "strikeCooldown"),
            SparkTimer = GetFloat(state, "sparkTimer"),
            IgniteTimer = GetFloat(state, "igniteTimer"),
            BurnTime = GetFloat(state, "burnTime"),
            SparkBurstSerial = GetInt(state, "sparkBurstSerial"),
            FeedbackSerial = GetInt(state, "feedbackSerial"),
        };
    }

    private static void WriteState(Utf8JsonWriter writer, FirePlayState state)
    {
        writer.WriteStartObject();
        writer.WriteNumber("woodCarried", state.WoodCarried);
        writer.WriteNumber("woodCollected", state.WoodCollected);
        writer.WriteNumber("strikeCount", state.StrikeCount);
        writer.WriteBoolean("lit", state.IsLit);
        writer.WriteNumber("strikeCooldown", state.StrikeCooldown);
        writer.WriteNumber("sparkTimer", state.SparkTimer);
        writer.WriteNumber("igniteTimer", state.IgniteTimer);
        writer.WriteNumber("burnTime", state.BurnTime);
        writer.WriteNumber("sparkBurstSerial", state.SparkBurstSerial);
        writer.WriteNumber("feedbackSerial", state.FeedbackSerial);
        writer.WriteEndObject();
    }

    private static void WriteWarmth(Utf8JsonWriter writer, FireWarmthBreakdown warmth)
    {
        writer.WriteStartObject();
        writer.WriteBoolean("nearB", warmth.NearB);
        writer.WriteBoolean("nearOtherLitFire", warmth.NearOtherLitFire);
        writer.WriteBoolean("facingFire", warmth.FacingFire);
        writer.WriteBoolean("backToFire", warmth.BackToFire);
        writer.WriteBoolean("crouched", warmth.Crouched);
        writer.WriteBoolean("leeward", warmth.Leeward);
        writer.WriteNumber("facingDot", warmth.FacingDot);
        writer.WriteNumber("ratePerSec", warmth.RatePerSec);
        writer.WriteNumber("tier", (int)warmth.Tier);
        writer.WriteEndObject();
    }

    private static string WriteOk(string op, FirePlayState? state, Action<Utf8JsonWriter>? writeExtra)
    {
        ArrayBufferWriter<byte> buffer = new(256);
        using (Utf8JsonWriter writer = new(buffer))
        {
            writer.WriteStartObject();
            writer.WriteBoolean("ok", true);
            writer.WriteString("op", op);
            writer.WriteNumber("protocol", ProtocolVersion);
            writeExtra?.Invoke(writer);
            if (state is not null)
            {
                writer.WritePropertyName("state");
                WriteState(writer, state);
            }

            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string WriteError(string op, string error)
    {
        ArrayBufferWriter<byte> buffer = new(128);
        using (Utf8JsonWriter writer = new(buffer))
        {
            writer.WriteStartObject();
            writer.WriteBoolean("ok", false);
            if (!string.IsNullOrEmpty(op))
            {
                writer.WriteString("op", op);
            }

            writer.WriteString("error", error);
            writer.WriteNumber("protocol", ProtocolVersion);
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string GetString(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement value) || value.ValueKind != JsonValueKind.String)
        {
            throw new FormatException($"missing string field '{name}'");
        }

        return value.GetString() ?? throw new FormatException($"null string field '{name}'");
    }

    private static bool GetBool(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement value))
        {
            throw new FormatException($"missing boolean field '{name}'");
        }

        if (value.ValueKind == JsonValueKind.True)
        {
            return true;
        }

        if (value.ValueKind == JsonValueKind.False)
        {
            return false;
        }

        throw new FormatException($"field '{name}' must be boolean");
    }

    private static int GetInt(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement value) || value.ValueKind != JsonValueKind.Number)
        {
            throw new FormatException($"missing integer field '{name}'");
        }

        if (value.TryGetInt32(out int integer))
        {
            return integer;
        }

        // C++ FJsonObject::SetNumberField 以 double 序列化整数（可能输出 1.0），这里兼容。
        if (value.TryGetDouble(out double real) &&
            double.IsFinite(real) &&
            real >= int.MinValue &&
            real <= int.MaxValue &&
            Math.Truncate(real) == real)
        {
            return (int)real;
        }

        throw new FormatException($"field '{name}' must be an integer");
    }

    private static float GetFloat(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out JsonElement value) || value.ValueKind != JsonValueKind.Number)
        {
            throw new FormatException($"missing number field '{name}'");
        }

        if (value.TryGetSingle(out float single) && float.IsFinite(single))
        {
            return single;
        }

        if (value.TryGetDouble(out double number) &&
            double.IsFinite(number) &&
            number >= -float.MaxValue &&
            number <= float.MaxValue)
        {
            return (float)number;
        }

        throw new FormatException($"field '{name}' must be a finite number");
    }
}

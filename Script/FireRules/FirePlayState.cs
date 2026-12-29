namespace ThreeBody.FireRules;

/// <summary>
/// 纯 C# 营火打火状态机，逐项等价于 C++ FFirePlayState（ThreeBodyFireLogic.h/.cpp）。
/// 规则：
///  - 拾满 3 捆碎柴后在 B 火塘打火；
///  - 第 1、2 次只迸短促火星（不消耗碎柴、不点燃），每次 0.62s 输入锁；
///  - 第 3 次点燃并消耗 3 捆碎柴，之后任何打火都忽略；
///  - 传送/清醒仅 ResetTransient：只清输入锁与在途火星，保留碎柴、打火次数与已点燃状态。
/// </summary>
public sealed class FirePlayState
{
    public const int RequiredWood = FireRuleConstants.RequiredWood;
    public const int StrikesToIgnite = FireRuleConstants.StrikesToIgnite;
    public const float StrikeLockSeconds = FireRuleConstants.StrikeLockSeconds;
    public const float SparkSeconds = FireRuleConstants.SparkSeconds;
    public const float IgniteSeconds = FireRuleConstants.IgniteSeconds;
    public const float IgniteWarmthBonus = FireRuleConstants.IgniteWarmthBonus;
    public const float ChestOnlyRate = FireRuleConstants.ChestOnlyRate;
    public const float SideOnRate = FireRuleConstants.SideOnRate;
    public const float BackToFireRate = FireRuleConstants.BackToFireRate;
    public const float CrouchBonus = FireRuleConstants.CrouchBonus;
    public const float LeewardBonus = FireRuleConstants.LeewardBonus;
    public const float OtherFireRate = FireRuleConstants.OtherFireRate;
    public const float MaxWarmthRate = FireRuleConstants.MaxWarmthRate;

    /// <summary>背包中已拾取的碎柴（0..3）。</summary>
    public int WoodCarried { get; set; }

    /// <summary>本局累计拾取数量（仅统计 / 测试用）。</summary>
    public int WoodCollected { get; set; }

    /// <summary>有效打火次数（0..3）。</summary>
    public int StrikeCount { get; set; }

    /// <summary>营火是否已点燃。</summary>
    public bool IsLit { get; set; }

    /// <summary>大于 0 时拒绝再次打火。</summary>
    public float StrikeCooldown { get; set; }

    /// <summary>大于 0 时火星仍在飞溅。</summary>
    public float SparkTimer { get; set; }

    /// <summary>大于 0 时处于点燃过渡。</summary>
    public float IgniteTimer { get; set; }

    /// <summary>点燃后累计燃烧时间。</summary>
    public float BurnTime { get; set; }

    /// <summary>每次有效打火（火星或点燃）递增，表现层据此触发一次迸溅。</summary>
    public int SparkBurstSerial { get; set; }

    /// <summary>每次有效操作反馈递增（含不足提示不递增），测试用。</summary>
    public int FeedbackSerial { get; set; }

    public void ResetAll()
    {
        WoodCarried = 0;
        WoodCollected = 0;
        StrikeCount = 0;
        IsLit = false;
        StrikeCooldown = 0.0f;
        SparkTimer = 0.0f;
        IgniteTimer = 0.0f;
        BurnTime = 0.0f;
        SparkBurstSerial = 0;
        FeedbackSerial = 0;
    }

    /// <summary>仅清输入锁与一次性表现；保留碎柴、打火次数与已点燃进度，杜绝软锁。</summary>
    public void ResetTransient()
    {
        StrikeCooldown = 0.0f;
        SparkTimer = 0.0f;
    }

    /// <summary>返回是否真的放入了背包（满 3 捆后拒绝，避免重复拾取导致计数溢出）。</summary>
    public bool AddWood(int count = 1)
    {
        if (count <= 0 || IsLit)
        {
            return false;
        }

        int room = RequiredWood - WoodCarried;
        if (room <= 0)
        {
            return false;
        }

        int add = Math.Min(room, count);
        WoodCarried += add;
        WoodCollected += add;
        return true;
    }

    public bool CanStrike() => !IsLit && StrikeCooldown <= 0.0f;

    public FireStrikeOutcome TryStrike(out float warmthBonus)
    {
        warmthBonus = 0.0f;

        // 防重复触发：已点燃或处于挥镰输入锁时一律忽略，不推进任何计数。
        if (IsLit || StrikeCount >= StrikesToIgnite)
        {
            return FireStrikeOutcome.Ignored;
        }

        if (StrikeCooldown > 0.0f)
        {
            return FireStrikeOutcome.Ignored;
        }

        if (WoodCarried < RequiredWood)
        {
            // 碎柴不足：既不消耗也不累计打火次数。
            return FireStrikeOutcome.NeedMoreWood;
        }

        StrikeCount++;
        StrikeCooldown = StrikeLockSeconds;
        SparkTimer = SparkSeconds;
        SparkBurstSerial++;

        if (StrikeCount < StrikesToIgnite)
        {
            FeedbackSerial++;
            return FireStrikeOutcome.SparkOnly;
        }

        // 第 3 次：点燃并消耗 3 捆碎柴。
        IsLit = true;
        WoodCarried = Math.Max(0, WoodCarried - RequiredWood);
        IgniteTimer = IgniteSeconds;
        BurnTime = 0.0f;
        FeedbackSerial++;
        warmthBonus = IgniteWarmthBonus;
        return FireStrikeOutcome.Ignited;
    }

    public FireStrikeOutcome TryStrike() => TryStrike(out _);

    public void Tick(float deltaSeconds)
    {
        if (deltaSeconds <= 0.0f)
        {
            return;
        }

        StrikeCooldown = MathF.Max(0.0f, StrikeCooldown - deltaSeconds);
        SparkTimer = MathF.Max(0.0f, SparkTimer - deltaSeconds);
        IgniteTimer = MathF.Max(0.0f, IgniteTimer - deltaSeconds);
        if (IsLit)
        {
            BurnTime += deltaSeconds;
        }
    }

    public bool IsStriking() => StrikeCooldown > 0.0f;
    public bool IsSparking() => SparkTimer > 0.0f;
    public bool IsIgniteTransition() => IgniteTimer > 0.0f;

    public float GetSpark01()
    {
        return SparkSeconds > 0.0f ? Math.Clamp(SparkTimer / SparkSeconds, 0.0f, 1.0f) : 0.0f;
    }

    public float GetIgniteBlend01()
    {
        return IgniteSeconds > 0.0f
            ? 1.0f - Math.Clamp(IgniteTimer / IgniteSeconds, 0.0f, 1.0f)
            : (IsLit ? 1.0f : 0.0f);
    }

    public float GetStrikeLock01()
    {
        return StrikeLockSeconds > 0.0f ? Math.Clamp(StrikeCooldown / StrikeLockSeconds, 0.0f, 1.0f) : 0.0f;
    }

    public int GetStrikesRemaining() => Math.Max(0, StrikesToIgnite - StrikeCount);
}

namespace ThreeBody.FireRules;

/// <summary>
/// 朝歌 A–B 枯树火场营火规则常量。
/// 数值与 Source/ThreeBody/ThreeBodyFireLogic.h（FFirePlayState）逐项一致；
/// C++ 原生实现作为回退，C# 托管实现作为 UnrealSharp 玩法主路径。
/// </summary>
public static class FireRuleConstants
{
    public const int RequiredWood = 3;
    public const int StrikesToIgnite = 3;

    public const float StrikeLockSeconds = 0.62f;
    public const float SparkSeconds = 0.46f;
    public const float IgniteSeconds = 1.15f;
    public const float IgniteWarmthBonus = 35.0f;

    public const float ChestOnlyRate = 3.0f;
    public const float SideOnRate = 4.5f;
    public const float BackToFireRate = 7.0f;
    public const float CrouchBonus = 2.0f;
    public const float LeewardBonus = 2.5f;
    public const float OtherFireRate = 8.0f;
    public const float MaxWarmthRate = 12.0f;

    /// <summary>协议版本；C++ 与 C# 两端测试共用。</summary>
    public const int ProtocolVersion = 1;
}

/// <summary>打火结果；数值顺序与 C++ EFireStrikeOutcome 一致。</summary>
public enum FireStrikeOutcome
{
    Ignored = 0,
    NeedMoreWood = 1,
    SparkOnly = 2,
    Ignited = 3,
}

/// <summary>靠火回暖档位；数值顺序与 C++ EFireWarmthTier 一致。</summary>
public enum FireWarmthTier
{
    None = 0,
    OtherFire = 1,
    ChestOnly = 2,
    SideOn = 3,
    BackToFire = 4,
    BackCrouchLeeward = 5,
}

/// <summary>轻量 2D 向量，仅用于规则几何，避免把规则库绑定到引擎程序集。</summary>
public readonly record struct FireVector2(float X, float Y)
{
    public static FireVector2 Zero => new(0.0f, 0.0f);
}

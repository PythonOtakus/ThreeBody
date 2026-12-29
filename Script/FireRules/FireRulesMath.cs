using ThreeBody.GameplayRules;
using System.Globalization;

namespace ThreeBody.FireRules;

/// <summary>靠火回暖判定明细；字段与 C++ FFireWarmthBreakdown 对称。</summary>
public struct FireWarmthBreakdown
{
    public bool NearB;
    public bool NearOtherLitFire;
    public bool FacingFire;
    public bool BackToFire;
    public bool Crouched;
    public bool Leeward;

    /// <summary>角色前向 · 指向火堆方向，[-1, 1]。</summary>
    public float FacingDot;

    /// <summary>&gt;0 表示回暖；0 表示不靠火，交回环境速率。</summary>
    public float RatePerSec;

    public FireWarmthTier Tier;
}

/// <summary>
/// 风向、朝向与靠火回暖评估；逐项等价于 C++ ThreeBodyFireLogic.cpp 中的几何与 EvaluateFireWarmth。
/// 坐标单位厘米，X 东 / Y 南；B 火场为西北风，吹向东南（+X, +Y）。
/// </summary>
public static class FireRulesMath
{
    public const float FacingThreshold = 0.35f;
    public const float LeewardDotThreshold = 0.25f;
    public const float DefaultMinLeewardDistanceCm = 70.0f;

    private const float NormalizeEpsilon = 1.0e-5f;
    private const float NearlyZeroTolerance = 1.0e-4f;

    public static FireVector2 SafeNormal2D(FireVector2 value)
    {
        float length = MathF.Sqrt(value.X * value.X + value.Y * value.Y);
        if (length <= NormalizeEpsilon)
        {
            return FireVector2.Zero;
        }

        return new FireVector2(value.X / length, value.Y / length);
    }

    public static float Dot2D(FireVector2 a, FireVector2 b) => a.X * b.X + a.Y * b.Y;

    private static bool IsNearlyZero(FireVector2 value)
    {
        return MathF.Abs(value.X) <= NearlyZeroTolerance && MathF.Abs(value.Y) <= NearlyZeroTolerance;
    }

    /// <summary>单位向量：风吹向的方向（东南）。</summary>
    public static FireVector2 FireWindDir2D() => new(0.8f, 0.6f);

    /// <summary>单位向量：风从哪个方向吹来（= -FireWindDir2D）。</summary>
    public static FireVector2 FireWindFromDir2D()
    {
        FireVector2 wind = FireWindDir2D();
        return new FireVector2(-wind.X, -wind.Y);
    }

    /// <summary>角色是否处在火堆的背风侧（下风侧）。</summary>
    public static bool IsLeewardOfFire(
        float heroX,
        float heroY,
        float fireX,
        float fireY,
        float minDistCm = DefaultMinLeewardDistanceCm)
    {
        float dx = heroX - fireX;
        float dy = heroY - fireY;
        float dist = MathF.Sqrt(dx * dx + dy * dy);
        if (dist < minDistCm)
        {
            return false;
        }

        if (dist <= NormalizeEpsilon)
        {
            return false;
        }

        FireVector2 delta = new(dx / dist, dy / dist);
        return Dot2D(delta, FireWindDir2D()) >= LeewardDotThreshold;
    }

    public static float ComputeFacingFireDot(
        float heroX,
        float heroY,
        float heroYawDeg,
        float fireX,
        float fireY)
    {
        FireVector2 toFire = SafeNormal2D(new FireVector2(fireX - heroX, fireY - heroY));
        float yawRad = heroYawDeg * (MathF.PI / 180.0f);
        FireVector2 forward = new(MathF.Cos(yawRad), MathF.Sin(yawRad));
        return Dot2D(forward, toFire);
    }

    public static bool IsFacingFire(FireVector2 toFire2D, FireVector2 heroFwd2D)
    {
        FireVector2 toFire = SafeNormal2D(toFire2D);
        FireVector2 forward = SafeNormal2D(heroFwd2D);
        if (IsNearlyZero(toFire) || IsNearlyZero(forward))
        {
            return false;
        }

        return Dot2D(toFire, forward) >= FacingThreshold;
    }

    public static bool IsBackToFire(FireVector2 toFire2D, FireVector2 heroFwd2D)
    {
        FireVector2 toFire = SafeNormal2D(toFire2D);
        FireVector2 forward = SafeNormal2D(heroFwd2D);
        if (IsNearlyZero(toFire) || IsNearlyZero(forward))
        {
            return false;
        }

        return Dot2D(toFire, forward) <= -FacingThreshold;
    }

    /// <summary>2D 方向无需预先归一化。</summary>
    public static FireWarmthBreakdown EvaluateFireWarmth(
        bool nearB,
        bool litB,
        bool otherLitNear,
        FireVector2 heroToFire2D,
        FireVector2 heroFwd2D,
        bool crouched,
        bool leeward)
    {
        FireWarmthBreakdown result = default;
        result.NearB = nearB;
        result.NearOtherLitFire = otherLitNear;
        result.Crouched = crouched;

        // 1) 其他已点燃火源：沿用旧版 +8.0/s。
        if (otherLitNear)
        {
            result.RatePerSec = FireRuleConstants.OtherFireRate;
            result.Tier = FireWarmthTier.OtherFire;
        }

        // 2) B 枯树火塘：仅在已点燃且靠近时生效，按朝向、蹲下、背风叠加。
        if (!nearB || !litB)
        {
            return result;
        }

        FireVector2 toFire = SafeNormal2D(heroToFire2D);
        FireVector2 forward = SafeNormal2D(heroFwd2D);
        float facingDot = Dot2D(toFire, forward);
        result.FacingDot = facingDot;
        result.FacingFire = facingDot >= FacingThreshold;
        result.BackToFire = facingDot <= -FacingThreshold;
        result.Leeward = leeward;

        float baseRate = FireRuleConstants.SideOnRate;
        FireWarmthTier tier = FireWarmthTier.SideOn;
        if (result.BackToFire)
        {
            baseRate = FireRuleConstants.BackToFireRate;
            tier = FireWarmthTier.BackToFire;
        }
        else if (result.FacingFire)
        {
            baseRate = FireRuleConstants.ChestOnlyRate;
            tier = FireWarmthTier.ChestOnly;
        }

        float rate = baseRate;
        if (crouched)
        {
            rate += FireRuleConstants.CrouchBonus;
        }

        if (leeward)
        {
            rate += FireRuleConstants.LeewardBonus;
        }

        rate = MathF.Min(rate, FireRuleConstants.MaxWarmthRate);

        if (rate >= FireRuleConstants.OtherFireRate)
        {
            result.RatePerSec = rate;
            if (result.BackToFire && crouched && leeward)
            {
                result.Tier = FireWarmthTier.BackCrouchLeeward;
            }
            else if (result.BackToFire)
            {
                result.Tier = FireWarmthTier.BackToFire;
            }
            else if (result.FacingFire)
            {
                result.Tier = FireWarmthTier.ChestOnly;
            }
            else
            {
                result.Tier = FireWarmthTier.SideOn;
            }
        }
        else if (!otherLitNear)
        {
            // 未达到其他火源的 8/s，且没有其他火源：采用 B 火塘实际档位与速率。
            result.RatePerSec = rate;
            result.Tier = tier;
        }

        // 否则保留 OtherFire 的 8.0/s（两者同时靠近取较高者）。
        return result;
    }

    public static string DescribeFireWarmthTier(FireWarmthTier tier)
    {
        return tier switch
        {
            FireWarmthTier.OtherFire => Loc.Get("FireRulesMath.203"),
            FireWarmthTier.ChestOnly => Loc.Get("FireRulesMath.204"),
            FireWarmthTier.SideOn => Loc.Get("FireRulesMath.205"),
            FireWarmthTier.BackToFire => Loc.Get("FireRulesMath.206"),
            FireWarmthTier.BackCrouchLeeward => Loc.Get("FireRulesMath.207"),
            _ => Loc.Get("FireRulesMath.208"),
        };
    }

    public static string DescribeFireWarmthRate(float ratePerSec)
    {
        if (ratePerSec > 0.05f)
        {
            return "+" + ratePerSec.ToString("0.0", CultureInfo.InvariantCulture) + "/s";
        }

        if (ratePerSec < -0.05f)
        {
            return ratePerSec.ToString("0.0", CultureInfo.InvariantCulture) + "/s";
        }

        return "±0.0/s";
    }
}

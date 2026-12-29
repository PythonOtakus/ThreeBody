using System.Globalization;

namespace ThreeBody.FireRules.Tests;

/// <summary>
/// 与 Source/ThreeBody/ThreeBodyFireLogic.cpp 的 RunFireLogicSelfTests 一一对应的规则等价测试。
/// 同一组数值与判定应同时约束 C# 主路径和 C++ 原生回退。
/// </summary>
internal static class FireRulesEquivalenceTests
{
    public static void Run(TestContext t)
    {
        RunWoodAndStrikeTests(t);
        RunTeleportAndResetTests(t);
        RunWindAndFacingTests(t);
        RunWarmthTierTests(t);
        RunUnlitAndOtherFireTests(t);
        RunDescriptionTests(t);
    }

    private static void RunWoodAndStrikeTests(TestContext t)
    {
        // ---- 1. 拾柴上限与不足 3 捆不能打火 ----
        {
            FirePlayState s = new();
            t.Check(
                "logic.need_wood",
                s.TryStrike() == FireStrikeOutcome.NeedMoreWood && s.StrikeCount == 0 && s.FeedbackSerial == 0 && !s.IsLit,
                "empty hands");
            t.Check(
                "logic.add_2_still_blocked",
                s.AddWood(2) && s.WoodCarried == 2 && s.TryStrike() == FireStrikeOutcome.NeedMoreWood && s.StrikeCount == 0 && s.WoodCarried == 2);
            t.Check(
                "logic.add_3_caps",
                s.AddWood(1) && !s.AddWood(1) && s.WoodCarried == 3 && s.WoodCollected == 3,
                Invariant($"carried={s.WoodCarried} collected={s.WoodCollected}"));
        }
        {
            FirePlayState s = new();
            s.AddWood(3);
            t.Check("logic.ready_to_strike", s.CanStrike() && s.GetStrikesRemaining() == 3);
        }

        // ---- 2. 前两次只迸火星、第三次点燃、防重复 ----
        {
            FirePlayState s = new();
            s.AddWood(3);
            FireStrikeOutcome r1 = s.TryStrike(out float bonus);
            t.Check(
                "logic.strike1_spark_only",
                r1 == FireStrikeOutcome.SparkOnly && !s.IsLit && s.StrikeCount == 1 && s.WoodCarried == 3 && bonus == 0.0f
                && s.IsStriking() && s.IsSparking() && s.SparkBurstSerial == 1 && s.FeedbackSerial == 1,
                Invariant($"strike={s.StrikeCount} wood={s.WoodCarried} cd={s.StrikeCooldown:F2} spark={s.SparkTimer:F2}"));

            // 输入锁内连按：完全忽略
            FireStrikeOutcome r1b = s.TryStrike(out bonus);
            t.Check(
                "logic.strike1_double_press_ignored",
                r1b == FireStrikeOutcome.Ignored && s.StrikeCount == 1 && s.SparkBurstSerial == 1 && s.FeedbackSerial == 1 && s.WoodCarried == 3);

            // 火星短促：0.46s 后消失，锁 0.62s 后解除
            s.Tick(0.20f);
            t.Check("logic.spark_midflight", s.IsSparking() && s.IsStriking() && s.GetSpark01() > 0.5f);
            s.Tick(FirePlayState.SparkSeconds - 0.20f + 0.02f);
            t.Check("logic.spark_short", !s.IsSparking() && s.IsStriking() && s.TryStrike() == FireStrikeOutcome.Ignored);
            s.Tick(0.20f);
            t.Check("logic.lock_released", !s.IsStriking() && s.CanStrike() && s.StrikeCount == 1);

            // 第 2 次
            FireStrikeOutcome r2 = s.TryStrike(out bonus);
            t.Check(
                "logic.strike2_spark_only",
                r2 == FireStrikeOutcome.SparkOnly && !s.IsLit && s.StrikeCount == 2 && s.WoodCarried == 3
                && s.SparkBurstSerial == 2 && s.FeedbackSerial == 2 && !s.IsIgniteTransition());
            s.Tick(FirePlayState.StrikeLockSeconds + 0.05f);

            // 第 3 次
            FireStrikeOutcome r3 = s.TryStrike(out bonus);
            t.Check(
                "logic.strike3_ignites",
                r3 == FireStrikeOutcome.Ignited && s.IsLit && s.StrikeCount == 3 && s.WoodCarried == 0 && s.WoodCollected == 3
                && TestContext.Nearly(bonus, FirePlayState.IgniteWarmthBonus, 0.01f)
                && s.SparkBurstSerial == 3 && s.FeedbackSerial == 3 && s.IsIgniteTransition(),
                Invariant($"bonus={bonus:F1} ignite01={s.GetIgniteBlend01():F2}"));

            // 点燃后绝不再触发
            s.Tick(2.0f);
            int serialBefore = s.FeedbackSerial;
            FireStrikeOutcome r4 = s.TryStrike(out bonus);
            t.Check(
                "logic.lit_never_retriggers",
                r4 == FireStrikeOutcome.Ignored && s.StrikeCount == 3 && s.WoodCarried == 0 && s.FeedbackSerial == serialBefore
                && !s.IsIgniteTransition() && s.BurnTime > 0.0f && !s.AddWood(1) && !s.CanStrike() && bonus == 0.0f);
        }
    }

    private static void RunTeleportAndResetTests(TestContext t)
    {
        // ---- 3. 传送瞬态重置不丢进度、不软锁 ----
        FirePlayState s = new();
        s.AddWood(3);
        s.TryStrike();
        s.ResetTransient();
        t.Check(
            "logic.teleport_resets_lock_keeps_progress",
            !s.IsStriking() && !s.IsSparking() && s.StrikeCount == 1 && s.WoodCarried == 3 && s.CanStrike());
        FireStrikeOutcome r2 = s.TryStrike();
        t.Check(
            "logic.teleport_can_continue_strike2",
            r2 == FireStrikeOutcome.SparkOnly && s.StrikeCount == 2 && s.FeedbackSerial == 2);
        s.ResetTransient();
        s.TryStrike();
        s.ResetTransient();
        s.TryStrike();
        t.Check(
            "logic.teleport_after_ignite_stays_lit",
            s.IsLit && s.WoodCarried == 0 && s.StrikeCount == 3 && !s.CanStrike());
        s.ResetAll();
        t.Check("logic.reset_all", !s.IsLit && s.StrikeCount == 0 && s.WoodCarried == 0 && s.SparkBurstSerial == 0);
    }

    private static void RunWindAndFacingTests(TestContext t)
    {
        // ---- 4. 风向 / 朝向几何 ----
        FireVector2 wind = FireRulesMath.FireWindDir2D();
        FireVector2 windFrom = FireRulesMath.FireWindFromDir2D();
        float windLength = MathF.Sqrt(wind.X * wind.X + wind.Y * wind.Y);
        float sumLength = MathF.Sqrt((wind.X + windFrom.X) * (wind.X + windFrom.X) + (wind.Y + windFrom.Y) * (wind.Y + windFrom.Y));
        t.Check(
            "wind.unit_and_opposite",
            TestContext.Nearly(windLength, 1.0f, 1.0e-4f)
            && TestContext.Nearly(sumLength, 0.0f, 1.0e-4f)
            && TestContext.Nearly(wind.X, 0.8f, 1.0e-4f)
            && TestContext.Nearly(wind.Y, 0.6f, 1.0e-4f));

        const float fireX = 100000.0f;
        const float fireY = 100000.0f;
        float downwindX = fireX + wind.X * 260.0f;
        float downwindY = fireY + wind.Y * 260.0f;
        float upwindX = fireX - wind.X * 260.0f;
        float upwindY = fireY - wind.Y * 260.0f;
        float crosswindX = fireX - wind.Y * 260.0f;
        float crosswindY = fireY + wind.X * 260.0f;
        t.Check("wind.leeward_downwind", FireRulesMath.IsLeewardOfFire(downwindX, downwindY, fireX, fireY));
        t.Check("wind.windward_not_leeward", !FireRulesMath.IsLeewardOfFire(upwindX, upwindY, fireX, fireY));
        t.Check("wind.crosswind_not_leeward", !FireRulesMath.IsLeewardOfFire(crosswindX, crosswindY, fireX, fireY));
        t.Check("wind.too_close_not_leeward", !FireRulesMath.IsLeewardOfFire(fireX + 20.0f, fireY + 10.0f, fireX, fireY));

        float eastOfFireX = fireX + 200.0f;
        t.Check("facing.dot_front", FireRulesMath.ComputeFacingFireDot(eastOfFireX, fireY, 180.0f, fireX, fireY) > 0.99f);
        t.Check("facing.dot_back", FireRulesMath.ComputeFacingFireDot(eastOfFireX, fireY, 0.0f, fireX, fireY) < -0.99f);
        t.Check("facing.dot_side", MathF.Abs(FireRulesMath.ComputeFacingFireDot(eastOfFireX, fireY, 90.0f, fireX, fireY)) < 0.01f);
        FireVector2 toFire = new(-1.0f, 0.0f);
        t.Check(
            "facing.classify_front",
            FireRulesMath.IsFacingFire(toFire, new FireVector2(-1.0f, 0.0f))
            && !FireRulesMath.IsBackToFire(toFire, new FireVector2(-1.0f, 0.0f)));
        t.Check(
            "facing.classify_back",
            FireRulesMath.IsBackToFire(toFire, new FireVector2(1.0f, 0.0f))
            && !FireRulesMath.IsFacingFire(toFire, new FireVector2(1.0f, 0.0f)));
    }

    private static void RunWarmthTierTests(TestContext t)
    {
        // ---- 5. 靠火回暖档位：面向 < 侧身 < 背火；蹲下 / 背风逐项加速 ----
        FireVector2 toFire = new(-1.0f, 0.0f);
        FireVector2 front = new(-1.0f, 0.0f);
        FireVector2 side = new(0.0f, 1.0f);
        FireVector2 back = new(1.0f, 0.0f);

        FireWarmthBreakdown faceStand = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, front, false, false);
        FireWarmthBreakdown sideStand = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, side, false, false);
        FireWarmthBreakdown backStand = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, back, false, false);
        FireWarmthBreakdown faceCrouch = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, front, true, false);
        FireWarmthBreakdown faceLee = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, front, false, true);
        FireWarmthBreakdown backCrouch = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, back, true, false);
        FireWarmthBreakdown backLee = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, back, false, true);
        FireWarmthBreakdown backAll = FireRulesMath.EvaluateFireWarmth(true, true, false, toFire, back, true, true);

        t.Check(
            "warmth.chest_only_standing",
            faceStand.FacingFire && !faceStand.BackToFire && faceStand.Tier == FireWarmthTier.ChestOnly
            && TestContext.Nearly(faceStand.RatePerSec, FirePlayState.ChestOnlyRate, 0.01f),
            Invariant($"rate={faceStand.RatePerSec:F2}"));
        t.Check(
            "warmth.side_between",
            sideStand.Tier == FireWarmthTier.SideOn && sideStand.RatePerSec > faceStand.RatePerSec && sideStand.RatePerSec < backStand.RatePerSec,
            Invariant($"side={sideStand.RatePerSec:F2}"));
        t.Check(
            "warmth.back_faster",
            backStand.BackToFire && backStand.Tier == FireWarmthTier.BackToFire
            && TestContext.Nearly(backStand.RatePerSec, FirePlayState.BackToFireRate, 0.01f),
            Invariant($"back={backStand.RatePerSec:F2}"));
        t.Check(
            "warmth.crouch_bonus",
            TestContext.Nearly(faceCrouch.RatePerSec, faceStand.RatePerSec + FirePlayState.CrouchBonus, 0.01f)
            && TestContext.Nearly(backCrouch.RatePerSec, backStand.RatePerSec + FirePlayState.CrouchBonus, 0.01f),
            Invariant($"faceCrouch={faceCrouch.RatePerSec:F2} backCrouch={backCrouch.RatePerSec:F2}"));
        t.Check(
            "warmth.leeward_bonus",
            TestContext.Nearly(faceLee.RatePerSec, faceStand.RatePerSec + FirePlayState.LeewardBonus, 0.01f)
            && TestContext.Nearly(backLee.RatePerSec, backStand.RatePerSec + FirePlayState.LeewardBonus, 0.01f),
            Invariant($"faceLee={faceLee.RatePerSec:F2} backLee={backLee.RatePerSec:F2}"));
        t.Check(
            "warmth.back_crouch_leeward_max",
            backAll.BackToFire && backAll.Crouched && backAll.Leeward && backAll.Tier == FireWarmthTier.BackCrouchLeeward
            && TestContext.Nearly(backAll.RatePerSec, FirePlayState.BackToFireRate + FirePlayState.CrouchBonus + FirePlayState.LeewardBonus, 0.01f)
            && backAll.RatePerSec <= FirePlayState.MaxWarmthRate + 0.01f,
            Invariant($"all={backAll.RatePerSec:F2} tier={FireRulesMath.DescribeFireWarmthTier(backAll.Tier)}"));
        t.Check("warmth.back_crouch_warmer_than_8", backCrouch.RatePerSec > FirePlayState.OtherFireRate);
    }

    private static void RunUnlitAndOtherFireTests(TestContext t)
    {
        // ---- 6. 未点燃 / 其他火源 / 同时靠近 ----
        FireVector2 toFire = new(-1.0f, 0.0f);
        FireVector2 back = new(1.0f, 0.0f);
        FireWarmthBreakdown unlit = FireRulesMath.EvaluateFireWarmth(true, false, false, toFire, back, true, true);
        t.Check("warmth.unlit_no_bonus", unlit.RatePerSec == 0.0f && unlit.Tier == FireWarmthTier.None);
        FireWarmthBreakdown other = FireRulesMath.EvaluateFireWarmth(false, false, true, toFire, back, false, false);
        t.Check(
            "warmth.other_fire_legacy",
            TestContext.Nearly(other.RatePerSec, FirePlayState.OtherFireRate, 0.01f) && other.Tier == FireWarmthTier.OtherFire);
        FireWarmthBreakdown unlitPlusOther = FireRulesMath.EvaluateFireWarmth(true, false, true, toFire, back, false, false);
        t.Check(
            "warmth.unlit_b_plus_other",
            TestContext.Nearly(unlitPlusOther.RatePerSec, FirePlayState.OtherFireRate, 0.01f) && unlitPlusOther.Tier == FireWarmthTier.OtherFire);
        FireWarmthBreakdown bothLow = FireRulesMath.EvaluateFireWarmth(true, true, true, toFire, toFire, false, true);
        t.Check(
            "warmth.both_takes_higher_other",
            TestContext.Nearly(bothLow.RatePerSec, FirePlayState.OtherFireRate, 0.01f) && bothLow.Tier == FireWarmthTier.OtherFire,
            Invariant($"rate={bothLow.RatePerSec:F2}"));
        FireWarmthBreakdown bothHigh = FireRulesMath.EvaluateFireWarmth(true, true, true, toFire, back, true, true);
        t.Check(
            "warmth.both_takes_higher_b",
            TestContext.Nearly(bothHigh.RatePerSec, 11.5f, 0.01f) && bothHigh.Tier == FireWarmthTier.BackCrouchLeeward,
            Invariant($"rate={bothHigh.RatePerSec:F2}"));
    }

    private static void RunDescriptionTests(TestContext t)
    {
        t.Check("desc.tier_back_leeward", FireRulesMath.DescribeFireWarmthTier(FireWarmthTier.BackCrouchLeeward) == "背风蹲伏 · 最暖");
        t.Check("desc.tier_none", FireRulesMath.DescribeFireWarmthTier(FireWarmthTier.None) == "未靠火");
        t.Check("desc.rate_positive", FireRulesMath.DescribeFireWarmthRate(11.5f) == "+11.5/s");
        t.Check("desc.rate_zero", FireRulesMath.DescribeFireWarmthRate(0.0f) == "±0.0/s");
    }

    private static string Invariant(FormattableString value) => FormattableString.Invariant(value);
}

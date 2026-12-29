#include "ChaogeFireLogic.h"

namespace
{
	FVector2D SafeNormal2D(const FVector2D& V)
	{
		const float Len = static_cast<float>(V.Size());
		if (Len <= 1.0e-5f) return FVector2D(0.0f, 0.0f);
		return FVector2D(static_cast<float>(V.X) / Len, static_cast<float>(V.Y) / Len);
	}

	float Dot2D(const FVector2D& A, const FVector2D& B)
	{
		return static_cast<float>(A.X * B.X + A.Y * B.Y);
	}
}

// ============================================================================
// FFirePlayState
// ============================================================================

void FFirePlayState::ResetAll()
{
	WoodCarried = 0;
	WoodCollected = 0;
	StrikeCount = 0;
	bLit = false;
	StrikeCooldown = 0.0f;
	SparkTimer = 0.0f;
	IgniteTimer = 0.0f;
	BurnTime = 0.0f;
	SparkBurstSerial = 0;
	FeedbackSerial = 0;
}

void FFirePlayState::ResetTransient()
{
	// 只清“正在挥镰 / 火星未落”的瞬时锁与表现；已推进的玩法进度一律保留。
	StrikeCooldown = 0.0f;
	SparkTimer = 0.0f;
}

bool FFirePlayState::AddWood(int32 Count)
{
	if (Count <= 0 || bLit) return false;
	const int32 Room = RequiredWood - WoodCarried;
	if (Room <= 0) return false;
	const int32 Add = FMath::Min(Room, Count);
	WoodCarried += Add;
	WoodCollected += Add;
	return true;
}

EFireStrikeOutcome FFirePlayState::TryStrike(float* OutWarmthBonus)
{
	if (OutWarmthBonus) *OutWarmthBonus = 0.0f;

	// 防重复触发：已点燃或处于挥镰输入锁时一律忽略，不推进任何计数。
	if (bLit || StrikeCount >= StrikesToIgnite) return EFireStrikeOutcome::Ignored;
	if (StrikeCooldown > 0.0f) return EFireStrikeOutcome::Ignored;

	if (WoodCarried < RequiredWood)
	{
		// 碎柴不足：既不消耗也不累计打火次数，留出明确的下一步提示（拾柴）。
		return EFireStrikeOutcome::NeedMoreWood;
	}

	StrikeCount++;
	StrikeCooldown = StrikeLockSeconds;
	SparkTimer = SparkSeconds;
	SparkBurstSerial++;

	if (StrikeCount < StrikesToIgnite)
	{
		FeedbackSerial++;
		return EFireStrikeOutcome::SparkOnly;
	}

	// 第 3 次：点燃并消耗 3 捆碎柴。
	bLit = true;
	WoodCarried = FMath::Max(0, WoodCarried - RequiredWood);
	IgniteTimer = IgniteSeconds;
	BurnTime = 0.0f;
	FeedbackSerial++;
	if (OutWarmthBonus) *OutWarmthBonus = IgniteWarmthBonus;
	return EFireStrikeOutcome::Ignited;
}

void FFirePlayState::Tick(float DeltaSeconds)
{
	if (DeltaSeconds <= 0.0f) return;
	StrikeCooldown = FMath::Max(0.0f, StrikeCooldown - DeltaSeconds);
	SparkTimer = FMath::Max(0.0f, SparkTimer - DeltaSeconds);
	IgniteTimer = FMath::Max(0.0f, IgniteTimer - DeltaSeconds);
	if (bLit) BurnTime += DeltaSeconds;
}

// ============================================================================
// 风向 / 朝向 / 回暖
// ============================================================================

FVector2D FireWindDir2D()
{
	// 西北风 → 吹向东南（UE 2D：+X 东，+Y 南）；(0.8, 0.6) 已归一化。
	return FVector2D(0.8f, 0.6f);
}

FVector2D FireWindFromDir2D()
{
	const FVector2D W = FireWindDir2D();
	return FVector2D(-W.X, -W.Y);
}

bool IsLeewardOfFire(const FVector& HeroCm, const FVector& FireCm, float MinDistCm)
{
	const FVector2D Delta(static_cast<float>(HeroCm.X - FireCm.X), static_cast<float>(HeroCm.Y - FireCm.Y));
	const float Dist = static_cast<float>(Delta.Size());
	if (Dist < MinDistCm) return false;
	return Dot2D(Delta / Dist, FireWindDir2D()) >= 0.25f;
}

float ComputeFacingFireDot(const FVector& HeroCm, float HeroYawDeg, const FVector& FireCm)
{
	const FVector2D ToFire = SafeNormal2D(FVector2D(static_cast<float>(FireCm.X - HeroCm.X), static_cast<float>(FireCm.Y - HeroCm.Y)));
	const float YawRad = FMath::DegreesToRadians(HeroYawDeg);
	const FVector2D Fwd(FMath::Cos(YawRad), FMath::Sin(YawRad));
	return Dot2D(Fwd, ToFire);
}

bool IsFacingFire(const FVector2D& ToFire2D, const FVector2D& HeroFwd2D)
{
	const FVector2D T = SafeNormal2D(ToFire2D);
	const FVector2D F = SafeNormal2D(HeroFwd2D);
	if (T.IsNearlyZero() || F.IsNearlyZero()) return false;
	return Dot2D(T, F) >= 0.35f;
}

bool IsBackToFire(const FVector2D& ToFire2D, const FVector2D& HeroFwd2D)
{
	const FVector2D T = SafeNormal2D(ToFire2D);
	const FVector2D F = SafeNormal2D(HeroFwd2D);
	if (T.IsNearlyZero() || F.IsNearlyZero()) return false;
	return Dot2D(T, F) <= -0.35f;
}

FFireWarmthBreakdown EvaluateFireWarmth(bool bBNear, bool bBLit, bool bOtherLitNear, const FVector2D& HeroToFire2D, const FVector2D& HeroFwd2D, bool bCrouched, bool bLeeward)
{
	FFireWarmthBreakdown Out;
	Out.bNearB = bBNear;
	Out.bNearOtherLitFire = bOtherLitNear;
	Out.bCrouched = bCrouched;

	// 1) 其他已点燃火源：沿用旧版 +8.0/s。
	if (bOtherLitNear)
	{
		Out.RatePerSec = OtherFireRate;
		Out.Tier = EFireWarmthTier::OtherFire;
	}

	// 2) B 枯树火塘：仅在已点燃且靠近时生效，按朝向、蹲下、背风叠加。
	if (!bBNear || !bBLit) return Out;

	const FVector2D T = SafeNormal2D(HeroToFire2D);
	const FVector2D F = SafeNormal2D(HeroFwd2D);
	Out.FacingDot = Dot2D(T, F);
	Out.bFacingFire = Dot2D(T, F) >= 0.35f;
	Out.bBackToFire = Dot2D(T, F) <= -0.35f;
	Out.bLeeward = bLeeward;

	float Base = SideOnRate;
	EFireWarmthTier Tier = EFireWarmthTier::SideOn;
	if (Out.bBackToFire)
	{
		Base = BackToFireRate;
		Tier = EFireWarmthTier::BackToFire;
	}
	else if (Out.bFacingFire)
	{
		Base = ChestOnlyRate;
		Tier = EFireWarmthTier::ChestOnly;
	}

	float Rate = Base;
	if (bCrouched) Rate += CrouchBonus;
	if (bLeeward) Rate += LeewardBonus;
	Rate = FMath::Min(Rate, MaxWarmthRate);

	if (Rate >= OtherFireRate)
	{
		Out.RatePerSec = Rate;
		if (Out.bBackToFire && bCrouched && bLeeward) Out.Tier = EFireWarmthTier::BackCrouchLeeward;
		else if (Out.bBackToFire) Out.Tier = EFireWarmthTier::BackToFire;
		else if (Out.bFacingFire) Out.Tier = EFireWarmthTier::ChestOnly;
		else Out.Tier = EFireWarmthTier::SideOn;
	}
	else if (!bOtherLitNear)
	{
		// 未达到其他火源的 8/s，且没有其他火源：采用 B 火塘实际档位与速率。
		Out.RatePerSec = Rate;
		Out.Tier = Tier;
	}
	// 否则保留 OtherFire 的 8.0/s（两者同时靠近取较高者）。
	return Out;
}

FString DescribeFireWarmthTier(EFireWarmthTier Tier)
{
	switch (Tier)
	{
	case EFireWarmthTier::OtherFire: return TEXT("其他火源");
	case EFireWarmthTier::ChestOnly: return TEXT("仅胸口暖");
	case EFireWarmthTier::SideOn: return TEXT("侧身半暖");
	case EFireWarmthTier::BackToFire: return TEXT("背火回暖");
	case EFireWarmthTier::BackCrouchLeeward: return TEXT("背风蹲伏 · 最暖");
	default: return TEXT("未靠火");
	}
}

FString DescribeFireWarmthRate(float RatePerSec)
{
	if (RatePerSec > 0.05f) return FString::Printf(TEXT("+%.1f/s"), RatePerSec);
	if (RatePerSec < -0.05f) return FString::Printf(TEXT("%.1f/s"), RatePerSec);
	return TEXT("±0.0/s");
}

// ============================================================================
// 纯逻辑自检（-ChaogeFireSelfTest 与人工核对共用）
// ============================================================================

bool RunFireLogicSelfTests(FString& OutReport)
{
	bool bAll = true;
	auto Check = [&](const TCHAR* Name, bool bCond, const FString& Detail = FString())
	{
		OutReport += FString::Printf(TEXT("[%s] %s%s%s\n"), bCond ? TEXT("PASS") : TEXT("FAIL"), Name, Detail.IsEmpty() ? TEXT("") : TEXT(" :: "), *Detail);
		if (!bCond) bAll = false;
	};

	// ---- 1. 拾柴上限与不足 3 捆不能打火 ----
	{
		FFirePlayState S;
		Check(TEXT("logic.need_wood"), S.TryStrike() == EFireStrikeOutcome::NeedMoreWood && S.StrikeCount == 0 && S.FeedbackSerial == 0 && !S.bLit, TEXT("empty hands"));
		Check(TEXT("logic.add_2_still_blocked"), S.AddWood(2) && S.WoodCarried == 2 && S.TryStrike() == EFireStrikeOutcome::NeedMoreWood && S.StrikeCount == 0 && S.WoodCarried == 2);
		Check(TEXT("logic.add_3_caps"), S.AddWood(1) && !S.AddWood(1) && S.WoodCarried == 3 && S.WoodCollected == 3, FString::Printf(TEXT("carried=%d collected=%d"), S.WoodCarried, S.WoodCollected));
	}
	{
		FFirePlayState S;
		S.AddWood(3);
		Check(TEXT("logic.ready_to_strike"), S.CanStrike() && S.GetStrikesRemaining() == 3);
	}

	// ---- 2. 前两次只迸火星、第三次点燃、防重复 ----
	{
		FFirePlayState S;
		S.AddWood(3);
		float Bonus = -1.0f;
		const EFireStrikeOutcome R1 = S.TryStrike(&Bonus);
		Check(TEXT("logic.strike1_spark_only"),
			R1 == EFireStrikeOutcome::SparkOnly && !S.bLit && S.StrikeCount == 1 && S.WoodCarried == 3 && Bonus == 0.0f
			&& S.IsStriking() && S.IsSparking() && S.SparkBurstSerial == 1 && S.FeedbackSerial == 1,
			FString::Printf(TEXT("strike=%d wood=%d cd=%.2f spark=%.2f"), S.StrikeCount, S.WoodCarried, S.StrikeCooldown, S.SparkTimer));

		// 输入锁内连按：完全忽略
		const EFireStrikeOutcome R1b = S.TryStrike(&Bonus);
		Check(TEXT("logic.strike1_double_press_ignored"),
			R1b == EFireStrikeOutcome::Ignored && S.StrikeCount == 1 && S.SparkBurstSerial == 1 && S.FeedbackSerial == 1 && S.WoodCarried == 3);

		// 火星短促：0.46s 后消失，锁 0.62s 后解除
		S.Tick(0.20f);
		Check(TEXT("logic.spark_midflight"), S.IsSparking() && S.IsStriking() && S.GetSpark01() > 0.5f);
		S.Tick(FFirePlayState::SparkSeconds - 0.20f + 0.02f);
		Check(TEXT("logic.spark_short"), !S.IsSparking() && S.IsStriking() && S.TryStrike() == EFireStrikeOutcome::Ignored);
		S.Tick(0.20f);
		Check(TEXT("logic.lock_released"), !S.IsStriking() && S.CanStrike() && S.StrikeCount == 1);

		// 第 2 次
		const EFireStrikeOutcome R2 = S.TryStrike(&Bonus);
		Check(TEXT("logic.strike2_spark_only"),
			R2 == EFireStrikeOutcome::SparkOnly && !S.bLit && S.StrikeCount == 2 && S.WoodCarried == 3 && S.SparkBurstSerial == 2 && S.FeedbackSerial == 2 && !S.IsIgniteTransition());
		S.Tick(FFirePlayState::StrikeLockSeconds + 0.05f);

		// 第 3 次
		const EFireStrikeOutcome R3 = S.TryStrike(&Bonus);
		Check(TEXT("logic.strike3_ignites"),
			R3 == EFireStrikeOutcome::Ignited && S.bLit && S.StrikeCount == 3 && S.WoodCarried == 0 && S.WoodCollected == 3
			&& FMath::IsNearlyEqual(Bonus, FFirePlayState::IgniteWarmthBonus, 0.01f) && S.SparkBurstSerial == 3 && S.FeedbackSerial == 3 && S.IsIgniteTransition(),
			FString::Printf(TEXT("bonus=%.1f ignite01=%.2f"), Bonus, S.GetIgniteBlend01()));

		// 点燃后绝不再触发
		S.Tick(2.0f);
		const int32 SerialBefore = S.FeedbackSerial;
		const EFireStrikeOutcome R4 = S.TryStrike(&Bonus);
		Check(TEXT("logic.lit_never_retriggers"),
			R4 == EFireStrikeOutcome::Ignored && S.StrikeCount == 3 && S.WoodCarried == 0 && S.FeedbackSerial == SerialBefore && !S.IsIgniteTransition()
			&& S.BurnTime > 0.0f && !S.AddWood(1) && !S.CanStrike());
	}

	// ---- 3. 传送瞬态重置不丢进度、不软锁 ----
	{
		FFirePlayState S;
		S.AddWood(3);
		S.TryStrike();
		S.ResetTransient();
		Check(TEXT("logic.teleport_resets_lock_keeps_progress"),
			!S.IsStriking() && !S.IsSparking() && S.StrikeCount == 1 && S.WoodCarried == 3 && S.CanStrike());
		const EFireStrikeOutcome R2 = S.TryStrike();
		Check(TEXT("logic.teleport_can_continue_strike2"), R2 == EFireStrikeOutcome::SparkOnly && S.StrikeCount == 2 && S.FeedbackSerial == 2);
		S.ResetTransient();
		S.TryStrike();
		S.ResetTransient();
		S.TryStrike();
		Check(TEXT("logic.teleport_after_ignite_stays_lit"), S.bLit && S.WoodCarried == 0 && S.StrikeCount == 3 && !S.CanStrike());
		S.ResetAll();
		Check(TEXT("logic.reset_all"), !S.bLit && S.StrikeCount == 0 && S.WoodCarried == 0 && S.SparkBurstSerial == 0);
	}

	// ---- 4. 风向 / 朝向几何 ----
	{
		const FVector2D W = FireWindDir2D();
		const FVector2D F = FireWindFromDir2D();
		Check(TEXT("wind.unit_and_opposite"), FMath::IsNearlyEqual(static_cast<float>(W.Size()), 1.0f, 1.0e-4f) && FMath::IsNearlyEqual(static_cast<float>((W + F).Size()), 0.0f, 1.0e-4f)
			&& FMath::IsNearlyEqual(static_cast<float>(W.X), 0.8f, 1.0e-4f) && FMath::IsNearlyEqual(static_cast<float>(W.Y), 0.6f, 1.0e-4f));

		const FVector Fire(100000.0f, 100000.0f, 2400.0f);
		const FVector Downwind = Fire + FVector(W.X * 260.0f, W.Y * 260.0f, 0.0f);
		const FVector Upwind = Fire - FVector(W.X * 260.0f, W.Y * 260.0f, 0.0f);
		const FVector Crosswind = Fire + FVector(-W.Y * 260.0f, W.X * 260.0f, 0.0f);
		Check(TEXT("wind.leeward_downwind"), IsLeewardOfFire(Downwind, Fire));
		Check(TEXT("wind.windward_not_leeward"), !IsLeewardOfFire(Upwind, Fire));
		Check(TEXT("wind.crosswind_not_leeward"), !IsLeewardOfFire(Crosswind, Fire));
		Check(TEXT("wind.too_close_not_leeward"), !IsLeewardOfFire(Fire + FVector(20.0f, 10.0f, 0.0f), Fire));

		const FVector EastOfFire = Fire + FVector(200.0f, 0.0f, 0.0f);
		const float YawFacing = 180.0f; // 朝 -X，正对火堆
		const float YawBack = 0.0f;     // 朝 +X，背对火堆
		const float YawSide = 90.0f;    // 朝 +Y，侧身
		Check(TEXT("facing.dot_front"), ComputeFacingFireDot(EastOfFire, YawFacing, Fire) > 0.99f);
		Check(TEXT("facing.dot_back"), ComputeFacingFireDot(EastOfFire, YawBack, Fire) < -0.99f);
		Check(TEXT("facing.dot_side"), FMath::Abs(ComputeFacingFireDot(EastOfFire, YawSide, Fire)) < 0.01f);
		Check(TEXT("facing.classify_front"), IsFacingFire(FVector2D(-1.0f, 0.0f), FVector2D(-1.0f, 0.0f)) && !IsBackToFire(FVector2D(-1.0f, 0.0f), FVector2D(-1.0f, 0.0f)));
		Check(TEXT("facing.classify_back"), IsBackToFire(FVector2D(-1.0f, 0.0f), FVector2D(1.0f, 0.0f)) && !IsFacingFire(FVector2D(-1.0f, 0.0f), FVector2D(1.0f, 0.0f)));
	}

	// ---- 5. 靠火回暖档位：面向 < 侧身 < 背火；蹲下 / 背风逐项加速 ----
	{
		const FVector2D ToFire(-1.0f, 0.0f);
		const FVector2D Front(-1.0f, 0.0f);
		const FVector2D Side(0.0f, 1.0f);
		const FVector2D Back(1.0f, 0.0f);

		const FFireWarmthBreakdown FaceStand = EvaluateFireWarmth(true, true, false, ToFire, Front, false, false);
		const FFireWarmthBreakdown SideStand = EvaluateFireWarmth(true, true, false, ToFire, Side, false, false);
		const FFireWarmthBreakdown BackStand = EvaluateFireWarmth(true, true, false, ToFire, Back, false, false);
		const FFireWarmthBreakdown FaceCrouch = EvaluateFireWarmth(true, true, false, ToFire, Front, true, false);
		const FFireWarmthBreakdown FaceLee = EvaluateFireWarmth(true, true, false, ToFire, Front, false, true);
		const FFireWarmthBreakdown BackCrouch = EvaluateFireWarmth(true, true, false, ToFire, Back, true, false);
		const FFireWarmthBreakdown BackLee = EvaluateFireWarmth(true, true, false, ToFire, Back, false, true);
		const FFireWarmthBreakdown BackAll = EvaluateFireWarmth(true, true, false, ToFire, Back, true, true);

		Check(TEXT("warmth.chest_only_standing"),
			FaceStand.bFacingFire && !FaceStand.bBackToFire && FaceStand.Tier == EFireWarmthTier::ChestOnly
			&& FMath::IsNearlyEqual(FaceStand.RatePerSec, FFirePlayState::ChestOnlyRate, 0.01f),
			FString::Printf(TEXT("rate=%.2f"), FaceStand.RatePerSec));
		Check(TEXT("warmth.side_between"), SideStand.Tier == EFireWarmthTier::SideOn && SideStand.RatePerSec > FaceStand.RatePerSec && SideStand.RatePerSec < BackStand.RatePerSec,
			FString::Printf(TEXT("side=%.2f"), SideStand.RatePerSec));
		Check(TEXT("warmth.back_faster"), BackStand.bBackToFire && BackStand.Tier == EFireWarmthTier::BackToFire
			&& FMath::IsNearlyEqual(BackStand.RatePerSec, FFirePlayState::BackToFireRate, 0.01f),
			FString::Printf(TEXT("back=%.2f"), BackStand.RatePerSec));
		Check(TEXT("warmth.crouch_bonus"), FMath::IsNearlyEqual(FaceCrouch.RatePerSec, FaceStand.RatePerSec + FFirePlayState::CrouchBonus, 0.01f)
			&& FMath::IsNearlyEqual(BackCrouch.RatePerSec, BackStand.RatePerSec + FFirePlayState::CrouchBonus, 0.01f),
			FString::Printf(TEXT("faceCrouch=%.2f backCrouch=%.2f"), FaceCrouch.RatePerSec, BackCrouch.RatePerSec));
		Check(TEXT("warmth.leeward_bonus"), FMath::IsNearlyEqual(FaceLee.RatePerSec, FaceStand.RatePerSec + FFirePlayState::LeewardBonus, 0.01f)
			&& FMath::IsNearlyEqual(BackLee.RatePerSec, BackStand.RatePerSec + FFirePlayState::LeewardBonus, 0.01f),
			FString::Printf(TEXT("faceLee=%.2f backLee=%.2f"), FaceLee.RatePerSec, BackLee.RatePerSec));
		Check(TEXT("warmth.back_crouch_leeward_max"),
			BackAll.bBackToFire && BackAll.bCrouched && BackAll.bLeeward && BackAll.Tier == EFireWarmthTier::BackCrouchLeeward
			&& FMath::IsNearlyEqual(BackAll.RatePerSec, FFirePlayState::BackToFireRate + FFirePlayState::CrouchBonus + FFirePlayState::LeewardBonus, 0.01f)
			&& BackAll.RatePerSec <= FFirePlayState::MaxWarmthRate + 0.01f,
			FString::Printf(TEXT("all=%.2f tier=%s"), BackAll.RatePerSec, *DescribeFireWarmthTier(BackAll.Tier)));
		Check(TEXT("warmth.back_crouch_warmer_than_8"), BackCrouch.RatePerSec > FFirePlayState::OtherFireRate);
	}

	// ---- 6. 未点燃 / 其他火源 / 同时靠近 ----
	{
		const FVector2D ToFire(-1.0f, 0.0f);
		const FVector2D Back(1.0f, 0.0f);
		const FFireWarmthBreakdown Unlit = EvaluateFireWarmth(true, false, false, ToFire, Back, true, true);
		Check(TEXT("warmth.unlit_no_bonus"), Unlit.RatePerSec == 0.0f && Unlit.Tier == EFireWarmthTier::None);
		const FFireWarmthBreakdown Other = EvaluateFireWarmth(false, false, true, ToFire, Back, false, false);
		Check(TEXT("warmth.other_fire_legacy"), FMath::IsNearlyEqual(Other.RatePerSec, FFirePlayState::OtherFireRate, 0.01f) && Other.Tier == EFireWarmthTier::OtherFire);
		const FFireWarmthBreakdown UnlitPlusOther = EvaluateFireWarmth(true, false, true, ToFire, Back, false, false);
		Check(TEXT("warmth.unlit_b_plus_other"), FMath::IsNearlyEqual(UnlitPlusOther.RatePerSec, FFirePlayState::OtherFireRate, 0.01f) && UnlitPlusOther.Tier == EFireWarmthTier::OtherFire);
		const FFireWarmthBreakdown BothLow = EvaluateFireWarmth(true, true, true, ToFire, ToFire, false, true); // 面向+背风=5.5 < 8
		Check(TEXT("warmth.both_takes_higher_other"), FMath::IsNearlyEqual(BothLow.RatePerSec, FFirePlayState::OtherFireRate, 0.01f) && BothLow.Tier == EFireWarmthTier::OtherFire,
			FString::Printf(TEXT("rate=%.2f"), BothLow.RatePerSec));
		const FFireWarmthBreakdown BothHigh = EvaluateFireWarmth(true, true, true, ToFire, Back, true, true); // 11.5 > 8
		Check(TEXT("warmth.both_takes_higher_b"), FMath::IsNearlyEqual(BothHigh.RatePerSec, 11.5f, 0.01f) && BothHigh.Tier == EFireWarmthTier::BackCrouchLeeward,
			FString::Printf(TEXT("rate=%.2f"), BothHigh.RatePerSec));
	}

	return bAll;
}
